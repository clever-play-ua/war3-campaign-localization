"""Takes the recordings of an actor into the campaign.

    python tools/fk/voice_import.py main D:/records/anya --actor "Name" --dry     # only checks the files
    python tools/fk/voice_import.py main D:/records/anya --actor "Name"           # takes them
    python tools/fk/voice_import.py main D:/records/anya --actor "Name" --effect none     # without the effect of the role
    python tools/fk/voice_import.py main --remove anya                            # back to the voice of ElevenLabs (a role or line ids)

Files are named as voice_script.py says: <line id>.wav (also flac, mp3, ogg, m4a, aif; sub-folders are searched; capitals do not matter).
Of several takes, <id>_t2.wav, <id>-2.wav, "<id> (2).wav", the highest number wins; to choose another one, delete the later ones.
A recording serves every line of the role with the same words, unless that line has a file of its own.

Every file is listened to by the script: too quiet, clipped, noisy, much longer than the English line, silent. FAULT = not taken;
"look" = taken, but listen to it. Lines the actor has not recorded keep the voice of ElevenLabs, so the campaign can be built at any time.
Then: voice_mix.py, voice_status.py, build.py. When all voices are recorded, set "voice_made_by" in config.json to "actors": the menu
of the voice modes then no longer says that the voices are made by AI.
"""
import argparse, collections, os, re, shutil, subprocess, sys

import numpy as np

import common, voice_effects, voice_mix, voice_takes
from voice_plan import lines_of

RATE = 44100


def pcm(path):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32)


def listen(path, english):
    """(faults, remarks) of one recording; `english` = seconds of the English line or None"""
    x = pcm(path)
    if len(x) < RATE * .15:
        return ["no sound in it"], []
    peak, n = float(np.abs(x).max()), RATE // 20
    level = 20 * np.log10(np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-9)
    loud, floor = np.percentile(level, 95), np.percentile(level, 5)
    if peak < .003 or loud < -55:
        return ["silent"], []
    talk = np.flatnonzero(level > loud - 30)
    sec, look = (talk[-1] - talk[0] + 1) / 20, []
    if loud < -38:
        look.append("very quiet (%.0f dB)" % loud)
    top = np.abs(x) >= max(.985, peak * .999)
    if peak >= .985 and (np.convolve(top, np.ones(4), "valid") >= 4).sum() > 20:
        look.append("clipped")
    if floor > -80 and loud - floor < 25 and len(level) > 20:
        look.append("noise or no pause around the words (only %.0f dB below the voice)" % (loud - floor))
    if english and sec > english * 1.35 + .7:
        look.append("%.1f s, the English line %.1f s" % (sec, english))
    return [], look


def find(folder, ids):
    """({id: (file, take)}, [files of no line])"""
    low, hits, unknown = {i.lower(): i for i in ids}, {}, []
    for d, _, names in os.walk(folder):
        for n in sorted(names):
            stem, ext = os.path.splitext(n)
            if ext.lower() not in voice_takes.SOUND:
                continue
            lid, take, s = low.get(stem.strip().lower()), 1, stem.strip()
            if not lid:
                g = re.fullmatch(r"(.+?)(?:[ _-]*(?:t|take|дубль)[ _-]*(\d+)|[ _]*\((\d+)\)|[ _-](\d{1,2}))", s, re.I)
                lid, take = (low.get(g.group(1).strip().lower()), int(g.group(2) or g.group(3) or g.group(4))) if g else (None, 1)
            if not lid:
                unknown.append(os.path.join(d, n))
            elif lid not in hits or take > hits[lid][1]:
                hits[lid] = (os.path.join(d, n), take)
    return hits, unknown


def set_aside(camp, lid):
    p = voice_takes.actor_file(camp, lid)
    if p:
        os.makedirs(voice_takes.folder(camp, "old"), exist_ok=True)
        shutil.move(p, voice_takes.folder(camp, "old", "%s.%d%s" % (lid, int(os.path.getmtime(p)), os.path.splitext(p)[1])))


def remove(camp, what, takes, lines):
    for ln in lines:
        if ln["id"] in what or ln["voice"] in what:
            if takes.get(ln["id"], {}).get("source") == "actor":
                set_aside(camp, ln["id"])
                was = takes.pop(ln["id"]).get("before")
                if was:
                    takes[ln["id"]] = was
                print("  back to", (was or {}).get("by", "no recording") + ":", ln["id"])


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("folder", nargs="?")
    ap.add_argument("--actor")
    ap.add_argument("--effect", choices=["role", "none"] + sorted(voice_effects.FX), default="role")
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--remove", nargs="+", metavar="ROLE|LINE")
    a = ap.parse_args()
    camp = common.campaign(a.campaign)
    lines, takes = lines_of(camp), voice_takes.load(camp)
    if a.remove:
        remove(camp, set(a.remove), takes, lines)
        voice_takes.save(camp, takes)
        return 0
    if not a.folder or not (a.actor or a.dry):
        ap.error("a folder and --actor are needed")
    of, by = voice_takes.same_words(camp), {l["id"]: l for l in lines}
    hits, unknown = find(a.folder, of)
    if not hits:
        sys.exit("no file in %s is named like a line (voice_script.py gives the names)%s" % (a.folder, "; e.g. %s" % unknown[0] if unknown else ""))
    os.makedirs(voice_takes.folder(camp, "actors"), exist_ok=True)
    count, taken = collections.Counter(), collections.Counter()
    for lid, (path, take) in sorted(hits.items()):
        orig = voice_takes.folder(camp, "orig", lid + ".ogg")
        faults, look = listen(path, voice_takes.ogg_seconds(orig) if os.path.exists(orig) else None)
        for x in faults:
            print("  FAULT %-26s %s" % (lid, x))
        for x in look:
            print("  look  %-26s %s" % (lid, x))
        count.update(fault=bool(faults), look=bool(look))
        if faults:
            continue
        for i in [lid] + [i for i in of[lid] if i not in hits]:
            taken[by[i]["voice"]] += 1
            if a.dry:
                continue
            set_aside(camp, i)
            shutil.copyfile(path, voice_takes.folder(camp, "actors", i + os.path.splitext(path)[1].lower()))
            was = takes.get(i, {})
            voice_takes.note(takes, i, "actor", a.actor, by[i]["prompt"], None if a.effect == "role" else "" if a.effect == "none" else a.effect)
            if was.get("before") or was.get("source") == "ai":
                takes[i]["before"] = was.get("before") or was
    if not a.dry:
        voice_takes.save(camp, takes)
    print("%d files, %d with faults, %d to listen to%s" % (len(hits), count["fault"], count["look"], "; nothing taken (--dry)" if a.dry else ""))
    for role, n in taken.items():
        all_ = [l["id"] for l in lines if l["voice"] == role]
        left = [i for i in all_ if i not in hits and not any(j in hits for j in of[i]) and not voice_takes.actor_file(camp, i)]
        print("  %s: %d of %d lines%s" % (role, n, len(all_), ", still without the actor %d: %s%s" % (len(left), ", ".join(left[:8]), " …" if len(left) > 8 else "") if left else ", complete"))
    for f in unknown:
        print("  no line has this name:", f)
    if not a.dry:
        print("Next: voice_mix.py %s, build.py %s" % (a.campaign, a.campaign))
    return int(bool(count["fault"] or unknown))


if __name__ == "__main__":
    sys.exit(main())
