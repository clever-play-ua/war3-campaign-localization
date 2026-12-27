"""List of all spoken lines of a campaign, read from what the map scripts really play: <voice folder>/plan.json.

    python tools/fk/voice_plan.py main|prologue    # after new texts or a new version of the game; recordings are not touched
    python tools/fk/voice_plan.py main --dry       # only shows the numbers

conversation.json of the maps misses lines, so the plan is made from the scripts:
  * "sound": gg_snd_ sounds with a dialogue key, or given to CinematicStudio.PlayDialog with a string. Sounds that only appear in
    StopSoundBJ or in a Dialogue_Reference trigger (never run) are left out;
  * "path":  files played by path: the race (UndeadRE01_04), four lines without a sound of the World Editor (patch_literals.py);
  * "cin":   subtitle lines of the model cinematics (their English voices are inside the cinematic's own track);
  * "outro": Sylvanas' lines of the closing film (Movies/OutroRE).
Who speaks: voices_main.json, {role: {id, name = voice at ElevenLabs, role, fx = effect, who: ["ACTOR" = end of the file name, "=Speaker"
= name in the map, which wins], lines: [single exceptions]}}. The prompt is the text with the faces of the map as directions.
What is recorded, by whom and with which words is in takes.json (voice_status.py).

The plan of the prologue was completed by hand (docs/FK_W3N.md section 4): there only the words of the lines are brought up to date,
lines that are new in the maps are reported.
"""
import argparse, collections, json, os, re, sys

import common, patch_films, patch_literals, patch_texts, patches, voice_takes

BLOCK = re.compile(r'^  (gg_snd_\w+) = CreateSound\("([^"]+)"(.*)\n((?:  \w+\(\1, .*\n)*)', re.M)
DECL = re.compile(r"\s*gg_snd_\w+ = |\s*SetSound\w+\(gg_snd|\s*SetDialogue\w+\(gg_snd")
MODEL_CINS = {m: list(c) for m, c in patch_films.MODEL_CINS.items() if m in common.MAPS}
OUTRO = ["A3M2_C040_0%d0_SYLVANAS" % k for k in range(1, 6)]
DEFAULT_TONE = {"rivendare": "[menacing]", "dark": "[menacing]", "cult": "[menacing]", "ras": "[coldly]"}
FACE_TAG = {"angry": "[angry]", "happy": "[warmly]", "sad": "[sad]", "squint": "[sarcastic]",
            "surprised": "[surprised]", "scared": "[scared]"}
FACE = re.compile(r'\["(\w+)"[^\]]*\](.*?)\[/"\1"\]', re.S)
# what the text alone does not tell the TTS: the face of the line is another feeling than its usual tag, or a sound
PROMPTS = {"A2MU-C030-040-GAREK": "Стривайте. Чуєте?", "HRE02-C030-080-LANDEN": "[angry] Це наказ, хай йому біс!",
           # closing film: she stops where the film shows something else (voice_outro.py cuts the recordings there)
           "A3M2-C040-040-SYLVANAS": "Так, навколо нас вороги, і живі, і невмерлі. Та, можливо... [long pause] десь є і союзники, яких ми ще не знаємо...",
           "A3M2-C040-050-SYLVANAS": "...і, можливо... [long pause] королівству Відречених... [long pause] не доведеться стояти самотужки."}
SPELL = [("Анія", "А́нія"), ("Анії", "А́нії"), ("Анію", "А́нію"), ("Анією", "А́нією")]    # stress for the TTS


def voices(campaign):
    return common.read_json(os.path.join(common.HERE, campaign["voices"]), {})


def lines_of(campaign):
    return common.read_json(common.work(campaign["voice"], "plan.json"), {"lines": []})["lines"]


def actor_of(path):
    lid = os.path.splitext(os.path.basename(path))[0]
    return re.sub(r"_ALT\d*$", "", lid).rsplit("-", 1)[-1].upper()


def scan(m, b):
    """Every line the map plays: dict(map, id, var, sound, kind, sid, speaker, en, uk)."""
    files, lua = b.source.files(m), b.source.script(m)
    uk, _ = patch_texts.translation(m, files, b.corrections)
    en = common.wts_strings(files)
    literals = patch_literals.literal_ids(m, files)
    # what plays where, and the string PlayDialog shows with a sound
    played, shown, vo, byname, bypath, fn = set(), {}, {}, {}, [], ""
    for t in lua.split("\n"):
        g = re.match(r"\s*(?:local )?function ([\w.:]+)", t)
        if g:
            fn = g.group(1)
        elif "CreateCinematic(" in t:
            fn, vo = t, {}
        g = re.match(r'\s*local (VO_\w+) = (gg_snd_\w+)(?: or "([^"]+)")?', t)
        if g:
            vo[g.group(1)], byname[g.group(2)] = g.group(2), g.group(3)
        g = re.search(r'PlayDialog(?:AndWait)?\([^,]+, GetLocalizedString\("TRIGSTR_(\d+)"\), (\w+)', t)
        if g:
            shown[vo.get(g.group(2), g.group(2))] = int(g.group(1))
        g = re.search(r'PlayDialogueString\([^,]+, GetLocalizedString\("TRIGSTR_(\d+)"\), (\w+)', t)
        if g:                                            # the film before the race
            shown[vo.get(g.group(2), g.group(2))] = int(g.group(1))
        for text, sid in literals.items():
            if json.dumps(text) in t:                    # no sound in the World Editor: the script plays the file by its path
                v = vo[re.search(r", (VO_\w+)", t).group(1)]
                bypath.append((v, byname[v].replace("\\\\", "/"), sid))
        if "gg_snd_" in t and "StopSound" not in t and not DECL.match(t) and "Dialogue_Reference" not in fn:
            played.update(re.findall(r"gg_snd_\w+", t))
    out = []

    def add(**k):
        k["en"], k["uk"] = en.get(k["sid"]), uk.get(k["sid"])
        out.append(dict(map=m, **k))
    for var, path, _, sets in BLOCK.findall(lua):
        key = re.search(r'SetDialogueTextKey\(\w+, "TRIGSTR_(\d+)"', sets)
        sp = re.search(r'SetDialogueSpeakerNameKey\(\w+, "TRIGSTR_(\d+)"', sets)
        sid = int(key.group(1)) if key else shown.get(var)
        lid = os.path.splitext(os.path.basename(path))[0]
        if var[7:] in OUTRO:
            add(id=var[7:].replace("_", "-"), var=var, sound="", kind="outro", sid=sid, speaker="Sylvanas")
        elif sid is not None and var in played:
            add(id=lid, var=var, sound=path, kind="sound", sid=sid, speaker=en.get(int(sp.group(1))) if sp else None)
    for path, sid in re.findall(r'sound = "(Sound\\\\Dialogue\\\\[^"]+)",\s*stringId = (\d+)', lua):
        p = path.replace("\\\\", "/")
        add(id=os.path.splitext(os.path.basename(p))[0], var=None, sound=p, kind="path", sid=int(sid), speaker="Glix")
    for var, p, sid in bypath:
        add(id=os.path.splitext(os.path.basename(p))[0], var=var, sound=p, kind="path", sid=sid, speaker=None)
    for cin in MODEL_CINS.get(m, []):
        i = lua.index('CinematicStudio.CreateCinematic("%s"' % cin)
        for sp, sid in re.findall(r's = GetLocalizedString\("TRIGSTR_(\d+)"\),\s*l = GetLocalizedString\("TRIGSTR_(\d+)"\)',
                                  lua[i:lua.index("CinematicStudio.WaitForModelCinematicPreload", i)]):
            add(id="%s-%s" % (cin, sid), var=None, sound="", kind="cin", sid=int(sid), speaker=en.get(int(sp)))
    return out


def voice_of(ln, VOICES):
    a, s = actor_of(ln["sound"]) if ln["sound"] else "", (ln["speaker"] or "").strip()
    for k, v in VOICES.items():                          # one line whose speaker the map names wrongly
        if ln["id"] in v.get("lines", []):
            return k
    for k, v in VOICES.items():                          # a speaker rule ("=Name") wins over the actor
        if "=" + s in v["who"]:
            return k
    for k, v in VOICES.items():
        if a in v["who"] or s.upper() in v["who"]:
            return k
    return None


def prompt_of(text, voice):
    t = re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", text)
    def tag(face):
        face = face.lower()
        if face == "happy" and voice in DEFAULT_TONE:       # a villain's "Happy" face is gloating, not warmth
            return "[smugly]"
        return FACE_TAG.get(face, "")
    t = FACE.sub(lambda m: " %s %s " % (tag(m.group(1)), m.group(2).strip()), t)
    t = re.sub(r"\s+", " ", t).strip()
    if not t.startswith("[") and voice in DEFAULT_TONE:
        t = DEFAULT_TONE[voice] + " " + t
    return t


def make(campaign):
    """(lines, skipped)"""
    b, V = patches.Build(campaign), voices(campaign)
    lines, bad, ids = [], [], {}
    for m in campaign["maps"]:
        for ln in scan(m, b):
            v = voice_of(ln, V)
            if not v or not ln["uk"]:
                bad.append((m, ln["id"], actor_of(ln["sound"]), ln["speaker"], "no voice" if not v else "no text"))
                continue
            if re.fullmatch(r"\s*<[^<>]+>\s*", ln["uk"]):          # <Grunt of pain>: nothing to say, the original stays
                bad.append((m, ln["id"], actor_of(ln["sound"]), ln["speaker"], "a sound, not a line"))
                continue
            p = PROMPTS.get(ln["id"]) or prompt_of(ln["uk"], v)
            for x, y in SPELL:
                p = p.replace(x, y)
            if V[v].get("tone") and not p.startswith("["):
                p = "[%s] %s" % (V[v]["tone"], p)
            if ln["id"] in ids and ids[ln["id"]] != p:   # one unit file, two texts: keep both apart
                ln["id"] += "_" + m
            ids[ln["id"]] = p
            lines.append(dict(ln, voice=v, voice_id=V[v]["id"], fx=V[v].get("fx"), prompt=p))
    return lines, bad


def refresh(campaign):
    """The same for the prologue: its lines stay, with the words and the English text of today."""
    b, bad, found = patches.Build(campaign), [], {}
    for m in campaign["maps"]:
        for ln in scan(m, b):
            found.setdefault(ln["id"], ln)
    lines = []
    for old in lines_of(campaign):
        ln, now = dict(old), found.pop(old["id"], None)
        if now:
            ln.update({k: now[k] for k in ("en", "uk", "speaker", "kind")})
            if old["id"] in PROMPTS:
                ln["prompt"] = PROMPTS[old["id"]]
            elif voice_takes.words(ln["prompt"]) != voice_takes.words(common.plain(now["uk"])):
                ln["prompt"] = prompt_of(now["uk"], ln["voice"])
        else:
            bad.append((ln["map"], ln["id"], "not found in the maps, kept as it is (a line added by hand)"))
        lines.append(ln)
    return lines, bad + [(l["map"], l["id"], l["speaker"], "NEW, give it a voice in plan.json", l["uk"]) for l in found.values()]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--dry", action="store_true")
    a = ap.parse_args()
    camp = common.campaign(a.campaign)
    before = {l["id"]: l for l in lines_of(camp)}
    lines, bad = (make if a.campaign == "main" else refresh)(camp)
    by = collections.defaultdict(set)
    for ln in lines:
        by[ln["voice"]].add(ln["prompt"])
    print("lines %d (%s), different ones %d, characters %d" % (len(lines), dict(collections.Counter(l.get("kind", "by hand") for l in lines)),
                                                              sum(map(len, by.values())), sum(len(p) for v in by.values() for p in v)))
    now = {l["id"]: l for l in lines}
    for what, ids in (("new", set(now) - set(before)), ("gone", set(before) - set(now)),
                      ("other words", {i for i in set(now) & set(before) if now[i]["prompt"] != before[i]["prompt"]}),
                      ("other role", {i for i in set(now) & set(before) if now[i]["voice"] != before[i]["voice"]})):
        if ids:
            print("%s: %d  %s" % (what, len(ids), ", ".join(sorted(ids)[:30]) + (" …" if len(ids) > 30 else "")))
    for b in bad:
        print("  left out:", *b)
    if not a.dry:
        p = common.work(camp["voice"], "plan.json")
        common.write_json(p, dict(common.read_json(p, {}), lines=lines, skipped=bad))
        print("written. Next: voice_status.py " + a.campaign)


if __name__ == "__main__":
    main()
