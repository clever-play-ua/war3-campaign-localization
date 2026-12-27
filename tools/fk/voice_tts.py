"""Recordings by ElevenLabs: which lines still need one, and taking finished ones into ua/.

    python tools/fk/voice_tts.py main list                       # lines to generate, in groups of 20 of one voice, with the characters
    python tools/fk/voice_tts.py main list --maps UndeadRE02 --out lists.json
    python tools/fk/voice_tts.py main fetch <answer.json> [...]  # answers of the ElevenLabs connector (or a folder with them)
    python tools/fk/voice_tts.py main fetch <answer.json> --replace A1M5-T080-ANYA

"list" names lines without any recording and lines whose text was changed since (takes.json); a line an actor has recorded is never
listed. Lines with the same words of one voice are generated once. Generating costs credits, so this script does not do it: it is done
through the ElevenLabs connector (model eleven_v4, one flow, a list node of 20 prompts for each voice; docs/FK_MAIN_REFERENCE.md
section 10). About 1000 generations a day are allowed. Never send a request again because an answer is missing: look at the flow first.

"fetch" understands the answers of creative_get_flow_run_status ("media" and "generations"). A recording is matched by voice and
prompt. An existing recording is only replaced if its text is out of date or the line is named after --replace; the old one goes to old/.
"""
import argparse, collections, json, os, shutil, sys, urllib.request

import common, voice_takes
from voice_plan import lines_of, voices


def wanted(camp, maps=None):
    takes, out = voice_takes.load(camp), collections.OrderedDict()
    for ln in lines_of(camp):
        lid = ln["id"]
        if (maps and ln["map"] not in maps) or voice_takes.actor_file(camp, lid):
            continue
        if voice_takes.ai_file(camp, lid) and voice_takes.words(takes.get(lid, {}).get("text")) == voice_takes.words(ln["prompt"]):
            continue
        out.setdefault((ln["voice"], ln["voice_id"]), collections.OrderedDict()).setdefault(ln["prompt"], []).append(lid)
    return out


def cmd_list(camp, a):
    data, n, chars = [], 0, 0
    for (voice, vid), x in sorted(wanted(camp, a.maps).items(), key=lambda kv: -len(kv[1])):
        items = list(x.items())
        for i in range(0, len(items), 20):
            part = items[i:i + 20]
            data.append({"voice": voice, "voice_id": vid, "prompts": [p for p, _ in part], "ids": [ids for _, ids in part]})
            print("## %s, voice %s, %d lines" % (voice, vid, len(part)))
            for p, ids in part:
                n, chars = n + 1, chars + len(p)
                print("  %-26s %s" % (ids[0] + (" +%d" % (len(ids) - 1) if len(ids) > 1 else ""), p))
    print("%d recordings to make, %d characters (= credits, roughly)" % (n, chars))
    if a.out:
        common.write_json(a.out, data)


def answers(paths):
    for p in paths:
        for f in sorted(os.path.join(p, x) for x in os.listdir(p) if x.endswith((".json", ".txt"))) if os.path.isdir(p) else [p]:
            try:
                yield json.load(open(f, encoding="utf-8"))
            except ValueError:
                print("  not an answer:", f)


def cmd_fetch(camp, a):
    plan, takes, V, want, only = lines_of(camp), voice_takes.load(camp), voices(camp), {}, {}
    for ln in plan:
        want.setdefault((ln["voice_id"], ln["prompt"]), []).append(ln)
    for (_, prompt), x in want.items():
        only.setdefault(prompt, []).append(x)
    os.makedirs(voice_takes.folder(camp, "ua"), exist_ok=True)
    os.makedirs(voice_takes.folder(camp, "old"), exist_ok=True)
    got, unknown = [], 0
    for st in answers(a.answer):
        # "media" carries the voice but is capped at 40 entries; "generations" lists every item with its content_url but no
        # voice, so there the prompt decides if it is unique in the plan
        entries = [((g.get("voice") or {}).get("voice_id"), g.get("prompt"), g.get("url")) for g in st.get("media", [])]
        entries += [(None, g.get("prompt"), g.get("content_url")) for g in st.get("generations", []) if g.get("status") == "completed"]
        for vid, prompt, url in entries:
            group = want.get((vid, prompt)) or (only[prompt][0] if vid is None and len(only.get(prompt, ())) == 1 else None)
            if not group or not url:
                unknown += not group
                continue
            data = None
            for ln in group:
                lid, p = ln["id"], voice_takes.folder(camp, "ua", ln["id"] + ".mp3")
                same = voice_takes.words(takes.get(lid, {}).get("text")) == voice_takes.words(prompt)
                if lid in got or (os.path.exists(p) and same and lid not in a.replace):
                    continue
                data = data or urllib.request.urlopen(url, timeout=60).read()
                if os.path.exists(p):
                    shutil.move(p, voice_takes.folder(camp, "old", "%s.%d.mp3" % (lid, int(os.path.getmtime(p)))))
                open(p, "wb").write(data)
                if not voice_takes.actor_file(camp, lid):
                    voice_takes.note(takes, lid, "ai", V.get(ln["voice"], {}).get("name", ln["voice"]), prompt)
                got.append(lid)
    voice_takes.save(camp, takes)
    print("saved %d; answers that belong to no line: %d; still to make: %d" % (len(got), unknown, sum(map(len, wanted(camp).values()))))
    if got:
        print("Next: voice_mix.py, build.py")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list")
    p.add_argument("--maps", nargs="+")
    p.add_argument("--out")
    p = sub.add_parser("fetch")
    p.add_argument("answer", nargs="+")
    p.add_argument("--replace", nargs="+", default=[], metavar="LINE")
    a = ap.parse_args()
    (cmd_list if a.cmd == "list" else cmd_fetch)(common.campaign(a.campaign), a)


if __name__ == "__main__":
    sys.exit(main())
