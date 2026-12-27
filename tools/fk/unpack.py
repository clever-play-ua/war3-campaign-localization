"""Takes everything the translation needs out of the installed game. Files that exist are left alone.

    python tools/fk/unpack.py                      # the parts that belong to a version of the game
    python tools/fk/unpack.py --only loading cine menu      # the pictures and tracks we work on (new PC, or changed by Blizzard)
    python tools/fk/unpack.py --installed          # only says which version is installed and whether its maps are other ones

After an update of the game the new data goes to <work>/versions/<version>/, next to the old one, so compare.py can put the two side
by side. Parts of a version:

  maps     w3xd/<Map>.w3xd        the encrypted maps, only those that are other ones than in a version we have (the rest: unchanged.json);
                                  then the owner of the game runs prepare.py or prepare.ps1 (decrypt, decompile)
  api      api/                   common.j, Blizzard.j: for check_lua.py, patches.py and simulate.py
  game     game/                  tables and strings of the game: heroes, abilities, items, menu
  strings  strings.pkl            the same strings ready for check_objects.py and names_table.py
  keys     keys.json              content keys of all files we depend on, so that a changed recording or film is noticed

Working material, outside the versions (compare.py says when Blizzard has changed it; then --force):

  loading  loading_undead/orig/   the 15 English loading screens and the crest, for loading_draw.py
  cine     voiceover/*/cine/      tracks of the model cinematics of both campaigns, 0.5 s of silence, the closing film (then voice_mix.py)
  menu     campaign_ui/undead/    menu video (VP9 profile 0) and the picture of the campaign list

Not from the game: template_LS.mdx and the recordings. Needs ffmpeg and Pillow for cine and menu. All of it is Blizzard's data: it stays
out of the repository.
"""
import argparse, os, pickle, re, struct, subprocess, sys

import common, patch_films
from casc import Casc

VERSIONED, MATERIAL = ["maps", "api", "game", "strings", "keys"], ["loading", "cine", "menu"]
CINE = {"main": ["Movies/Audio/OutroRE.ogg", "Movies/OutroRE_1280.avi", "_Locales/enUS.w3mod:Movies/Captions/OutroRE.srt"], "prologue": []}
for _c in CINE:
    CINE[_c] += [patch_films.audio_path(m, cin).replace("\\", "/") for m in common.CAMPAIGNS[_c]["maps"] for cin in patch_films.MODEL_CINS.get(m, {})]
# content keys (first 8 digits) of the maps of each version we translated: known even when its data is lost
MAP_KEYS = os.path.join(common.HERE, "map_keys.json")
GAME_FILES = re.compile(r"War3\.w3mod:((Units/[^/]+\.(slk|txt))|Scripts/(common|Blizzard)\.j|UI/(CampaignInfoDLC01|MiscData)\.txt|"
                        r"_Locales/(enUS|ruRU)\.w3mod:(Units/\w+Strings\.txt|UI/(WorldEditStrings\.txt|FrameDef/GlobalStrings\.fdf)))$", re.I)
KEY_FILES = re.compile(r"War3\.w3mod:(Campaign/ForsakenKingdom/|Scripts/|Units/[^/]+$|UI/[^/]+\.txt$|Sound/Cinematics/|Movies/|"
                       r"Sound/Dialogue/\w*RECamp|WebUI/(LoadingScreen/Campaign/rebirth|Webms)/|"
                       r"_Locales/enUS\.w3mod:(Sound/|Units/|Movies/|UI/))", re.I)


def installed():
    """Version of the installed game, e.g. 3.0.1.24371. (FK_INSTALLED: only for test_update.py.)"""
    if os.environ.get("FK_INSTALLED"):
        return os.environ["FK_INSTALLED"]
    rows = [l.split("|") for l in open(os.path.join(common.GAME, ".build.info"), encoding="utf-8").read().splitlines() if l]
    head = [c.split("!")[0] for c in rows[0]]
    row = next((r for r in rows[1:] if dict(zip(head, r)).get("Active") == "1"), rows[1])
    return dict(zip(head, row))["Version"]


def map_keys(casc):
    return {k.rsplit("/", 1)[1][:-5]: v[:8] for k, v in casc.root().items()
            if k.lower().startswith("war3.w3mod:campaign/forsakenkingdom/") and k.endswith(".w3xd")}


def unchanged(v, casc):
    """{map: name of the version that has it}: the maps whose file in the game is one we have decrypted already."""
    every = [m for c in common.CAMPAIGNS.values() for m in c["maps"]]
    key = lambda keys, m: next((x for k, x in keys.items() if k.lower().endswith("/" + m.lower() + ".w3xd")), None)
    now, out = {k: x for k, x in casc.root().items() if k.lower().endswith(".w3xd")}, {}
    for name in [common.CONFIG["version"]] + [n for n in common.versions() if n != common.CONFIG["version"]]:
        old = common.Version(name)
        if old.dir == v.dir or not os.path.exists(old.keys):
            continue
        keys = common.read_json(old.keys)
        for m in every:
            if m not in out and key(now, m) and key(keys, m) == key(now, m) and not old.ready([m]):
                home = os.path.normpath(old.home(m))        # the folder that really has it: no chains
                if home != v.dir:
                    out[m] = next(n for n in common.versions() if common.Version(n).dir == home)
    return out


def ffmpeg(*a):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)


def preview(video, out):
    """1024x1024 picture for the campaign list: a square of the frame at 1 s. Uncompressed 32-bit TGA, rows bottom-up, with the
    footer, as the CSW campaigns have it (other layouts are not tested)."""
    from PIL import Image
    png = out + ".png"
    ffmpeg("-ss", "1", "-i", video, "-frames:v", "1", png)
    im = Image.open(png).convert("RGB").crop((60, 100, 960, 1000)).resize((1024, 1024), Image.LANCZOS).convert("RGBA")
    os.remove(png)
    r, g, b, a = im.split()
    px = Image.merge("RGBA", (b, g, r, a)).transpose(Image.FLIP_TOP_BOTTOM).tobytes()
    open(out, "wb").write(struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, 1024, 1024, 32, 8) + px
                          + struct.pack("<II", 0, 0) + b"TRUEVISION-XFILE.\0")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", choices=VERSIONED + MATERIAL, default=VERSIONED)
    ap.add_argument("--force", action="store_true", help="write over files that exist")
    ap.add_argument("--installed", action="store_true")
    a = ap.parse_args()
    casc, have = Casc(common.GAME), installed()
    known, now = common.read_json(MAP_KEYS, {}), map_keys(casc)
    ours = known.get(common.CONFIG["version"], {})
    print("installed: %s, translated: %s" % (have, common.CONFIG["version"]))
    print("maps that are not the translated ones:", ", ".join(m for m in sorted(set(ours) | set(now)) if ours.get(m) != now.get(m)) or "none")
    if a.installed:
        return
    v, low = common.Version(have), {k.lower(): k for k in casc.root()}
    n = {"written": 0, "existed": 0}

    def todo(base, *rel):
        p = os.path.join(base, *rel)
        if os.path.exists(p) and not a.force:
            n["existed"] += 1
            return None
        os.makedirs(os.path.dirname(p), exist_ok=True)
        n["written"] += 1
        return p

    def get(key, base, *rel):
        p = todo(base, *rel)
        if p:
            open(p, "wb").write(casc.get(low[key.lower()]))

    if "maps" in a.only:
        same = {} if a.force else unchanged(v, casc)
        same = {m: x for m, x in same.items() if not os.path.isdir(os.path.join(v.dir, "w3xd", m + ".files"))}
        if same:
            common.write_json(os.path.join(v.dir, "unchanged.json"), same)
            print("%d maps are the ones we have, %d are to be decrypted" % (len(same), len(now) - len(same)))
        elif v.unchanged:
            os.remove(os.path.join(v.dir, "unchanged.json"))
        v = common.Version(have)
        for k in sorted(low):
            if k.startswith("war3.w3mod:campaign/forsakenkingdom/") and k.endswith(".w3xd"):
                name = low[k].rsplit("/", 1)[1]
                if name[:-5] not in same:
                    get(k, v.dir, "w3xd", name)
    if "api" in a.only:
        for x in ("common.j", "Blizzard.j"):
            get("War3.w3mod:Scripts/" + x, v.dir, "api", x)
    if "game" in a.only:
        for k in sorted(casc.root()):
            if GAME_FILES.match(k):
                try:
                    get(k, v.dir, "game", *k[len("War3.w3mod:"):].replace(":", "/").split("/"))
                except KeyError:                            # a language that is not installed
                    n["written"] -= 1
    if "keys" in a.only:
        p = todo(v.dir, "keys.json")
        if p:
            common.write_json(p, {k: x for k, x in sorted(casc.root().items()) if KEY_FILES.match(k)}, 0)
    if "strings" in a.only and not (have == common.CONFIG["version"] and os.path.exists(common.work("main_translation", "gs.pkl"))):
        p = todo(v.dir, "strings.pkl")
        if p:
            from fk_heroes import GameStrings
            g = GameStrings(common.GAME)
            pickle.dump({"files": g.files, "ua": g.ua, "ad": g.ability_data, "ua_ab": g.unit_abilities, "art": g.art}, open(p, "wb"))
            print("languages not installed:", ", ".join(sorted(g.missing)) or "none")

    W = common.WORK
    if "loading" in a.only:
        for k in sorted(low):
            if "/rebirth/02_undead/" in k or k.endswith("/crests/wc3_map_raceicon_forsaken.png"):
                get(k, W, "loading_undead", "orig", low[k].rsplit("/", 1)[1])
            if k.endswith("/crests/wc3_map_raceicon_human.png"):
                get(k, W, "loading_ua", "orig", low[k].rsplit("/", 1)[1])
    if "cine" in a.only:
        for name, keys in CINE.items():
            d = (W, common.CAMPAIGNS[name]["voice"], "cine")
            for k in keys:
                get("War3.w3mod:" + k, *d, k.rsplit("/", 1)[1])
            p = todo(*d, "silence.ogg")
            if p:
                ffmpeg("-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo", "-t", "0.5", "-c:a", "libvorbis", p)
    if "menu" in a.only:
        d = (W, "campaign_ui", "undead")
        src = os.path.join(*d, "fk_undead_orig.webm")
        get("War3.w3mod:WebUI/Webms/fk_undead.webm", *d, "fk_undead_orig.webm")
        p = todo(*d, "fk_undead.webm")
        if p:       # the original is 10-bit profile 3; the menu of a custom campaign plays profile 0
            ffmpeg("-i", src, "-an", "-c:v", "libvpx-vp9", "-profile:v", "0", "-pix_fmt", "yuv420p", "-b:v", "1100k", "-row-mt", "1",
                   "-cpu-used", "2", p)
        p = todo(*d, "preview.tga")
        if p:
            preview(src, p)
    if have not in known:
        known[have] = now
        common.write_json(MAP_KEYS, known)
    print("%s: %d files written, %d were there" % (v.dir, n["written"], n["existed"]))
    left = v.ready([m for c in common.CAMPAIGNS.values() for m in c["maps"]])
    if left:
        own = v.dir != os.path.normpath(W)
        print("next, by the owner of the game (%d maps to decrypt and decompile):" % len(left))
        print('  python "%s"%s' % (os.path.normpath(common.work("prepare.py")), " --version " + have if own else ""))
        print('  without Python:  powershell -ExecutionPolicy Bypass -File "%s"%s' % (os.path.normpath(common.work("prepare.ps1")), " -Version " + have if own else ""))
    elif have != common.CONFIG["version"]:
        print("next: python tools/fk/check_lua.py all --version %s --seeds 5 --fix, then python tools/fk/compare.py" % have)


if __name__ == "__main__":
    main()
