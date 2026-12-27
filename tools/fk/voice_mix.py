"""Makes the sound files of the build from the recordings: effect, mix with the English line, Ukrainian line alone.

    python tools/fk/voice_mix.py main                       # everything that is missing or older than its sources
    python tools/fk/voice_mix.py main --only A1M1-T020-ANYA # single lines
    python tools/fk/voice_mix.py main --refresh-originals   # the English lines again from the game (after an update by Blizzard)

  orig/<id>.ogg   the English line from the game
  fx/<id>.wav     the recording with the effect of its role (voice_effects.py), if it has one
  mix/<id>.ogg    voice mode 2: English at 35 %, the Ukrainian line 1 s later at -15 LUFS
  uk/<id>.ogg     voice mode 3: the Ukrainian line alone, after 0.15 s

A recording of an actor (actors/) wins over the one by ElevenLabs (ua/). made.json remembers from what each file was made, so another
recording, another effect or other settings are noticed. The prologue has no effects; c010/ are its lines of the last film.
At the end voice_outro.py looks whether the closing film of the main campaign has to be made again.
"""
import argparse, concurrent.futures, glob, hashlib, json, os, re, subprocess, sys

import common, voice_effects, voice_takes
from voice_plan import lines_of

ENGLISH, LATER, ALONE = .35, 1000, 150                      # volume of the English line; ms before the Ukrainian one in mix/ and uk/
UA_LUFS = -15.0     # the game's English lines sit at about -15 LUFS (median of orig/, spread under 1 dB)


def lufs(path):
    """Integrated loudness (EBU R128) of an audio file."""
    e = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", path, "-af", "ebur128", "-f", "null", "-"],
                       capture_output=True, text=True, errors="replace").stderr
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", e)[-1])


def ua_gain(path):
    """Filter that brings a Ukrainian take to UA_LUFS: ElevenLabs takes differ by up to ~20 dB between lines;
    a limiter catches the peaks of the quiet ones raised a lot."""
    return "volume=%.2fdB,alimiter=limit=0.95:level=false" % (UA_LUFS - lufs(path))


def take_filter(path, delay):
    return ("aresample=44100,aformat=channel_layouts=mono,silenceremove=start_periods=1:start_threshold=-50dB,%s%s"
            % (ua_gain(path), ",adelay=%d" % delay if delay else ""))


def encode(args, out):
    """Written under another name first: a broken run leaves no half file. bitexact: the same recording gives the same file."""
    tmp = out + ".tmp.ogg"
    subprocess.check_call(["ffmpeg", "-v", "error", "-y"] + args + ["-ac", "1", "-ar", "44100", "-c:a", "libvorbis", "-q:a", "4",
                           "-fflags", "+bitexact", tmp])
    os.replace(tmp, out)


def md5(p):
    return hashlib.md5(open(p, "rb").read()).hexdigest()[:12] if p and os.path.exists(p) else "-"


def signs(camp, ln, takes):
    """What each file of a line is made from: {fx, uk, mix}, or None without a recording."""
    rec = voice_takes.recording(camp, ln["id"])
    if not rec:
        return None
    fx = voice_takes.effect(ln, takes)
    s = {"fx": "%s %s %s" % (md5(rec), fx, hashlib.md5(json.dumps(voice_effects.FX[fx], sort_keys=True).encode()).hexdigest()[:6] if fx else "-")}
    s["uk"] = "%s %d %g" % (s["fx"], ALONE, UA_LUFS)
    s["mix"] = "%s %s %g %d %g" % (s["fx"], md5(voice_takes.folder(camp, "orig", ln["id"] + ".ogg")), ENGLISH, LATER, UA_LUFS)
    return s


def make(camp, ln, takes, made, force=False):
    """The files of one line. Returns (id, new entry for made.json, [what was made])."""
    lid, done, sign = ln["id"], [], signs(camp, ln, takes)
    if not sign:
        return lid, None, done
    path = lambda d, e: voice_takes.folder(camp, d, lid + e)
    rec, fx, old = voice_takes.recording(camp, lid), voice_takes.effect(ln, takes), made.get(lid, {})
    orig, wav, mix, uk = path("orig", ".ogg"), path("fx", ".wav"), path("mix", ".ogg"), path("uk", ".ogg")

    def fresh(kind, out, *src):
        if force or not os.path.exists(out):
            return False
        if kind in old:
            return old[kind] == sign[kind]
        return all(os.path.getmtime(out) > os.path.getmtime(s) for s in src if os.path.exists(s))      # made before made.json existed

    src = wav if fx else rec
    need_mix, need_uk = not fresh("mix", mix, rec, orig), not fresh("uk", uk, rec)
    if fx and (not fresh("fx", wav, rec) or not os.path.exists(wav)):
        voice_effects.save(voice_effects.run(rec, fx), wav)
        done.append("fx")
        need_mix = need_uk = True
    if need_mix:
        if os.path.exists(orig):
            encode(["-i", orig, "-i", src, "-filter_complex", "[0:a]volume=%g[o];[1:a]%s[u];[o][u]amix=inputs=2:duration=longest:normalize=0[m]"
                    % (ENGLISH, take_filter(src, LATER)), "-map", "[m]"], mix)
        else:           # the game never shipped this line (subtitle only): Ukrainian alone, same 1 s offset
            encode(["-i", src, "-filter_complex", "[0:a]%s[m]" % take_filter(src, LATER), "-map", "[m]"], mix)
        done.append("mix")
    if need_uk:
        encode(["-i", src, "-af", take_filter(src, ALONE)], uk)
        done.append("uk")
    return lid, sign, done


def originals(camp, lines, refresh):
    from casc import Casc
    want = [ln for ln in lines if ln["sound"] and (refresh or not os.path.exists(voice_takes.folder(camp, "orig", ln["id"] + ".ogg")))]
    if not want:
        return
    c, n, absent = Casc(common.GAME), 0, []
    low = {k.lower(): k for k in c.root()}
    for ln in want:
        # unit sounds: maps name the SD .flac, the game ships the voice as a locale .ogg
        names = (ln["sound"], os.path.splitext(ln["sound"])[0] + ".ogg")
        key = next((low[k] for pre in ("War3.w3mod:_Locales/enUS.w3mod:", "War3.w3mod:") for k in ((pre + s).lower() for s in names) if k in low), None)
        p = voice_takes.folder(camp, "orig", ln["id"] + ".ogg")
        if not key:     # the map names a file the game never shipped
            absent.append(ln["id"])
            continue
        data = c.get(key)
        if not os.path.exists(p) or open(p, "rb").read() != data:
            open(p, "wb").write(data)
            n += 1
    print("English lines: %d new, %d without a file in the game" % (n, len(absent)))


def last_film(camp):
    """c010/<string id>-<SPEAKER>.mp3 -> c010_ogg/<string id>.ogg: the last film of the prologue has its English voices inside the
    model cinematic, not as sounds: nothing to mix with, patch_films.py plays these next to the subtitles."""
    os.makedirs(voice_takes.folder(camp, "c010_ogg"), exist_ok=True)
    for u in sorted(glob.glob(voice_takes.folder(camp, "c010", "*.mp3"))):
        out = voice_takes.folder(camp, "c010_ogg", os.path.basename(u).split("-")[0] + ".ogg")
        if not os.path.exists(out) or os.path.getmtime(out) < os.path.getmtime(u):
            encode(["-i", u, "-af", take_filter(u, 0)], out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--only", nargs="+")
    ap.add_argument("--refresh-originals", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--jobs", type=int, default=5)
    a = ap.parse_args()
    camp = common.campaign(a.campaign)
    lines = list({ln["id"]: ln for ln in lines_of(camp) if not a.only or ln["id"] in a.only}.values())
    for d in ("orig", "fx", "mix", "uk"):
        os.makedirs(voice_takes.folder(camp, d), exist_ok=True)
    originals(camp, lines, a.refresh_originals)
    takes, state = voice_takes.load(camp), voice_takes.folder(camp, "made.json")
    made, count, none, bad = common.read_json(state, {}), {}, [], []
    with concurrent.futures.ProcessPoolExecutor(a.jobs) as pool:
        for ln, f in [(ln, pool.submit(make, camp, ln, takes, {ln["id"]: made.get(ln["id"], {})}, a.force)) for ln in lines]:
            try:
                lid, sign, done = f.result()
            except Exception as e:                                       # one broken recording must not stop the others
                bad.append("%s: %s" % (ln["id"], str(e)[:200]))
                continue
            if sign:
                made[lid] = sign
            else:
                none.append(lid)
            for d in done:
                count[d] = count.get(d, 0) + 1
    common.write_json(state, dict(sorted(made.items())), 0)
    if a.campaign == "prologue":
        last_film(camp)
    elif not a.only:
        import voice_outro
        try:
            voice_outro.make()
        except (OSError, subprocess.CalledProcessError) as e:
            bad.append("closing film: %s" % str(e)[:300])
    print("%d lines; made: %s; without a recording: %d" % (len(lines), ", ".join("%s %d" % x for x in sorted(count.items())) or "nothing, all up to date", len(none)))
    for x in bad:
        print("  FAILED", x)
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
