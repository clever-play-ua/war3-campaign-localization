"""Which recording belongs to a line. Shared by the voice_*.py scripts; nothing to run here.

<voice folder>/actors/<line id>.wav|flac|mp3|ogg   recording of an actor (voice_import.py); wins over
<voice folder>/ua/<line id>.mp3                    recording by ElevenLabs (voice_tts.py)
<voice folder>/takes.json                          {line id: {source: "ai" | "actor", by, text = the words that were spoken, fx, date}}
"""
import os, re, subprocess, time

import common

SOUND = (".wav", ".flac", ".mp3", ".ogg", ".m4a", ".aif", ".aiff")


def folder(campaign, *p):
    return common.work(campaign["voice"], *p)


def actor_file(campaign, lid):
    return next((p for p in (folder(campaign, "actors", lid + e) for e in SOUND) if os.path.exists(p)), None)


def ai_file(campaign, lid):
    p = folder(campaign, "ua", lid + ".mp3")
    return p if os.path.exists(p) else None


def recording(campaign, lid):
    return actor_file(campaign, lid) or ai_file(campaign, lid)


def load(campaign):
    return common.read_json(folder(campaign, "takes.json"), {})


def save(campaign, takes):
    common.write_json(folder(campaign, "takes.json"), dict(sorted(takes.items())))


def note(takes, lid, source, by, text, fx=None):
    takes[lid] = {"source": source, "by": by, "text": text, "date": time.strftime("%Y-%m-%d")}
    if fx is not None:
        takes[lid]["fx"] = fx                              # "" = no effect, although the role has one


def effect(ln, takes):
    """Effect of a line: the one noted with the recording, else that of the role."""
    return takes.get(ln["id"], {}).get("fx", ln.get("fx")) or None


def words(text):
    """What is spoken, without directions, stress marks, punctuation and case."""
    t = re.sub(r"\[[^\]]*\]", " ", text or "").replace("\u0301", "").replace("’", "'").lower()
    return re.sub(r"[^\w']+", " ", t).strip()


def seconds(path):
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path], capture_output=True, text=True)
    return float(out.stdout.strip() or 0)


def ogg_seconds(path):
    """Length of an Ogg Vorbis file, without starting another program."""
    from patch_voice import ogg_ms
    return ogg_ms(open(path, "rb").read()) / 1000


def same_words(campaign):
    """{line id: [ids of all lines of that role with the same words and emotion, itself first in the plan's order]}"""
    from voice_plan import lines_of
    groups, of = {}, {}
    for ln in lines_of(campaign):
        g = groups.setdefault((ln["voice"], ln["prompt"]), [])
        if ln["id"] not in g:
            g.append(ln["id"])
        of[ln["id"]] = g
    return of
