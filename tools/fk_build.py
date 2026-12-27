"""Forsaken Kingdom, the older way: loadable plain .w3x maps + UI/CampaignInfoDLC01.txt in the game folder.

The campaign files (.w3n) are built by tools/fk/build.py; this one is only for single loose maps and for fk_swap_wts.py. The patches
are the same ones: tools/fk/patch_paths.py and patch_texts.py.

    python tools/fk_build.py <decrypted_dir> <lua_dir> <out_dir> [--maps HumanRE01 ...] [--tag "UA TEST"] [--uk]
                             [--cache-prefix UA_TEST_] [--install "F:/Games/Warcraft III/_retail_"]

<decrypted_dir>: `<Map>.files/` folders from w3xd-toolkit; <lua_dir>: `<Map>.lua` decompiled from war3map.luac
(`python -m luac53 decompile`). For every map:
  * every war3map.wts (English + 11 `_Locales`) gets "[<tag> in <locale>] " in front of each story string (strings
    without a `//` editor comment in the English file, minus map name/author and speaker names) when --tag is given;
  * war3map.lua replaces war3map.luac (the game refuses compiled Lua outside .w3xd maps);
  * level changes point to the local maps: SetNextLevelBJ paths, the UndeadRE01 hub (udg_ZoneMapPath/udg_ZoneMapExt)
    and the UndeadRE02 hub (FK_TRANSITION_CONFIG.Save MapDirectory/MapExtension);
  * game cache names get --cache-prefix so test runs never mix with the original campaign progress.
CampaignInfoDLC01.txt (read from the game's CASC) gets the menu missions of the built maps redirected.
Maps are written as <out_dir>/CampaignUA/ForsakenKingdom/<Map>_ukUA.w3x, the menu file as <out_dir>/UI/CampaignInfoDLC01.txt.
"""
import argparse, glob, json, os, re, shutil, sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "fk"))
import common, mpq_build, patch_paths  # noqa: E402
from patch_paths import CANON, fix_decompiler  # noqa: E402,F401
from patch_texts import localized_wts  # noqa: E402,F401

GAME = common.GAME
LOCAL_DIR = "CampaignUA\\ForsakenKingdom\\"
SUFFIX = "_ukUA.w3x"
HUMAN = common.PROLOGUE["maps"]


def uk_strings(m):
    """{STRING id: Ukrainian text} from FK/ukUA/<campaign>/<NN>_<Map>_<Title>/dialogue_uk.json, {} if there is none."""
    root = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "FK", "ukUA")
    hits = [p for p in glob.glob(os.path.join(root, "*", "*", "dialogue_uk.json"))
            if os.path.basename(os.path.dirname(p)).split("_", 1)[1].startswith(m + "_")]
    if not hits:
        return {}
    return {int(k): v["uk"] for k, v in json.load(open(hits[0], encoding="utf-8"))["strings"].items()}


def patch_lua(src, built, cache_prefix):
    """Returns (patched source, report dict)."""
    return patch_paths.patch_lua(src, built, cache_prefix, LOCAL_DIR, SUFFIX)


def campaign_info(built):
    from casc import Casc
    txt = Casc(GAME).get("War3.w3mod:UI/CampaignInfoDLC01.txt").decode("utf-8")
    def f(m):
        canon = CANON.get(m.group(1).lower())
        if canon in built:
            return '"' + LOCAL_DIR.replace("\\", "/") + canon + SUFFIX + '"'
        return m.group(0)
    return re.sub(r'"Campaign/ForsakenKingdom/(\w+)\.w3xd"', f, txt)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("decrypted")
    ap.add_argument("lua")
    ap.add_argument("out")
    ap.add_argument("--maps", nargs="*", default=HUMAN)
    ap.add_argument("--tag", default=None, help="mark story strings of maps without a Ukrainian translation")
    ap.add_argument("--uk", action="store_true", help="put FK/ukUA/.../dialogue_uk.json into all locale war3map.wts")
    ap.add_argument("--cache-prefix", default="")
    ap.add_argument("--install", default=None, help="_retail_ folder to copy the result into")
    a = ap.parse_args()
    built = set(a.maps)
    mapdir = os.path.join(a.out, "CampaignUA", "ForsakenKingdom")
    os.makedirs(mapdir, exist_ok=True)
    for m in a.maps:
        files = os.path.join(a.decrypted, m + ".files")
        lua, rep = patch_lua(open(os.path.join(a.lua, m + ".lua"), encoding="utf-8").read(), built, a.cache_prefix)
        put = {"war3map.lua": lua.encode("utf-8")}
        uk = uk_strings(m) if a.uk else {}
        if a.tag or uk:
            put.update(localized_wts(files, a.tag, uk))
        rep["uk_strings"] = len(uk)
        members = mpq_build.collect(files, drop=["war3map.luac"], put=put)
        data = mpq_build.build(members, m)
        open(os.path.join(mapdir, m + SUFFIX.replace(".w3x", "") + ".w3x"), "wb").write(data)
        print("%-20s %8d bytes  %s" % (m, len(data), rep))
    ui = os.path.join(a.out, "UI")
    os.makedirs(ui, exist_ok=True)
    open(os.path.join(ui, "CampaignInfoDLC01.txt"), "w", encoding="utf-8", newline="").write(campaign_info(built))
    if a.install:
        for p in glob.glob(os.path.join(mapdir, "*.w3x")):
            dst = os.path.join(a.install, "CampaignUA", "ForsakenKingdom")
            os.makedirs(dst, exist_ok=True)
            shutil.copyfile(p, os.path.join(dst, os.path.basename(p)))
        shutil.copyfile(os.path.join(ui, "CampaignInfoDLC01.txt"), os.path.join(a.install, "UI", "CampaignInfoDLC01.txt"))
        print("installed into", a.install)


if __name__ == "__main__":
    main()
