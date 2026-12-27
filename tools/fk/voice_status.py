"""State of the voices of a campaign, for each role: who speaks, what is missing, what no longer fits the text.

    python tools/fk/voice_status.py main
    python tools/fk/voice_status.py main --lines      # also every line that needs something

  actor, ai    lines with a recording of an actor / of ElevenLabs
  none         no recording: in voice mode 2 and 3 the English line is heard
  old text     the text was changed after the recording (takes.json holds the words that were spoken)
  to mix       voice_mix.py has to run
  long         in voice mode 3 more than 1.35 times as long as the English line, plus 1 s
"""
import argparse, collections, os, sys

import common, voice_mix, voice_takes
from voice_plan import lines_of, voices

COLUMNS = ("lines", "actor", "ai", "none", "old text", "to mix", "long")


def state(camp):
    """{role: Counter}, [(what, line, note)]"""
    takes, made, out, todo = voice_takes.load(camp), common.read_json(voice_takes.folder(camp, "made.json"), {}), {}, []
    for ln in {l["id"]: l for l in lines_of(camp)}.values():
        lid, c = ln["id"], out.setdefault(ln["voice"], collections.Counter())
        c["lines"] += 1
        sign = voice_mix.signs(camp, ln, takes)
        if not sign:
            c["none"] += 1
            todo.append(("none", lid, ln["prompt"]))
            continue
        c["actor" if voice_takes.actor_file(camp, lid) else "ai"] += 1
        if voice_takes.words(takes.get(lid, {}).get("text")) != voice_takes.words(ln["prompt"]):
            c["old text"] += 1
            todo.append(("old text", lid, "spoken: %s | now: %s" % (takes.get(lid, {}).get("text"), ln["prompt"])))
        uk, orig = (voice_takes.folder(camp, d, lid + ".ogg") for d in ("uk", "orig"))
        old = made.get(lid, {})
        if not os.path.exists(uk) or any(old.get(k) != sign[k] for k in ("mix", "uk")):
            c["to mix"] += 1
            todo.append(("to mix", lid, ""))
        elif os.path.exists(orig):
            u, e = voice_takes.ogg_seconds(uk), voice_takes.ogg_seconds(orig)
            if u > e * 1.35 + 1:
                c["long"] += 1
                todo.append(("long", lid, "%.1f s, English %.1f s" % (u, e)))
    return out, todo


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--lines", action="store_true")
    a = ap.parse_args()
    camp = common.campaign(a.campaign)
    V, (roles, todo) = voices(camp), state(camp)
    print("%-14s" % "role" + "".join("%9s" % c for c in COLUMNS) + "   voice")
    total = collections.Counter()
    for role, c in sorted(roles.items(), key=lambda kv: -kv[1]["lines"]):
        total.update(c)
        print("%-14s" % role + "".join("%9s" % (c[k] or "") for k in COLUMNS) + "   %s (%s)" % (V[role]["role"], V[role]["name"]))
    print("%-14s" % "all" + "".join("%9s" % (total[k] or "") for k in COLUMNS))
    for what, lid, note in todo:
        if a.lines or what in ("none", "old text"):
            print("  %-9s %-26s %s" % (what, lid, note))
    if total["actor"] and not total["ai"] and camp["voice_made_by"] == "ai":
        print('All lines are spoken by actors: set "voice_made_by" to "actors" in config.json')


if __name__ == "__main__":
    main()
