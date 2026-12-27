"""Proves the way through an update by Blizzard on an artificial one, without touching anything real.

    python tools/fk/test_update.py [--keep]          # about a minute, 1 GB in the temporary folder

Copies the tools, the translation and the unpacked data into a temporary folder, makes a "version 9.9.9" with known changes in 12 of
the 20 maps and goes through it with update.py: it must unpack only what is another file, stop with the report, take the version over
(and give it back with --undo), stop at the two broken patches, stop at the two new texts. The report must name exactly the changes that
were made, no others. Then both campaigns are built and compared with the builds of today.
Run it after every change of update.py, unpack.py, compare.py, script_diff.py, adopt.py, texts.py or patches.py.
"""
import argparse, concurrent.futures, os, re, shutil, struct, subprocess, sys, tempfile

import common, patch_objects, script_diff

NEW = "9.9.9"
# the maps that change() touches; all others are the same files in both versions
OTHER = ["UndeadRE01", "UndeadRE01_02", "UndeadRE01_03", "UndeadRE01_04", "UndeadRE01_06", "UndeadRE02_01", "UndeadRE02_02", "UndeadRE02_03",
         "UndeadRE02_04", "UndeadRE02_06", "UndeadRE03a", "HumanRE02"]
faults = 0


def say(ok, what, more=""):
    global faults
    faults += not ok
    print("%s %s%s" % ("ok   " if ok else "FAULT", what, "" if ok or not more else "\n        " + str(more)[:1500]), flush=True)


class Fake:
    """The new version: a copy whose files are changed here and there."""

    def __init__(self, work):
        self.old, self.dir = common.Version(), os.path.join(work, "versions", NEW)

    def path(self, *p):
        return os.path.join(self.dir, *p)

    def lua(self, m, change):
        p = self.path("lua", m + ".lua")
        t = open(p, encoding="utf-8").read()
        n = change(t)
        assert n != t, "no change in " + m
        open(p, "w", encoding="utf-8", newline="").write(n)

    def wts(self, m, change):
        d = self.path("w3xd", m + ".files")
        for loc in [None] + os.listdir(os.path.join(d, "_Locales")):
            p = os.path.join(d, *(("_Locales", loc) if loc else ()), "war3map.wts")
            if os.path.exists(p):
                t = open(p, encoding="utf-8-sig", newline="").read()
                open(p, "w", encoding="utf-8-sig", newline="").write(change(t, (loc or "enUS.")[:4]))

    def renumber(self, m, plus):
        """Every string gets another number, as after an export from the World Editor."""
        self.wts(m, lambda t, loc: re.sub(r"(?m)^STRING (\d+)", lambda g: "STRING %d" % (int(g.group(1)) + plus), t))
        tag = lambda t, b: re.sub(b"TRIGSTR_(\\d+)" if b else r"TRIGSTR_(\d+)", lambda g: (b"TRIGSTR_%03d" if b else "TRIGSTR_%03d") % (int(g.group(1)) + plus), t)
        self.lua(m, lambda t: re.sub(r"(stringId = )(\d+)", lambda g: g.group(1) + str(int(g.group(2)) + plus), tag(t, False)))
        for d, _, names in os.walk(self.path("w3xd", m + ".files")):
            for n in names:
                if re.search(r"\.(w3u|w3t|w3a|w3h|w3b|w3d|w3q|w3i|txt)$", n):
                    p = os.path.join(d, n)
                    data = open(p, "rb").read()
                    if b"TRIGSTR_" in data:
                        open(p, "wb").write(tag(data, True))

    def replace(self, rel, a, b):
        p = self.path(*rel.split("/"))
        t = open(p, "rb").read()
        assert t.count(a) >= 1, (rel, a)
        open(p, "wb").write(t.replace(a, b, 1))


def one(t, a, b):
    assert t.count(a) == 1, (t.count(a), a)
    return t.replace(a, b)


GLIX = 'SoundWizard.Queue("Glix", data.sound'
WORDS = "What was that? We must hurry, the whole Scourge is coming."
FRESH = "Wait. This elevator was not here yesterday."


def change(v):
    """The artificial update. Returns {what: [texts the report must have]}"""
    want = {}
    # 1 a helper function is inserted: the numbers of all later ones move, and one line is new
    def moved(t):
        t = re.sub(r"(Trig_Init_08_Forsaken_Func)(\d{3})", lambda g: "%s%03d" % (g.group(1), int(g.group(2)) + 1), t)
        return one(t, "function Trig_Init_08_Forsaken_Actions()\n", "function Trig_Init_08_Forsaken_Actions()\n  SetTimeOfDay(6.5)\n")
    v.lua("UndeadRE01_02", moved)
    want["an inserted action"] = [r"\* `Init 08 Forsaken` changed \(logic\)"]
    # 2 a number, a new function, code of the saves
    def number(t):
        g = re.search(r"(function (Trig_\w+)_Actions\(\)\n(?:  [^\n]*\n)*?  (?:PolledWait|TriggerSleepAction)\()([\d.]+)\)", t)
        want["a changed number"] = [r"\* `%s` changed \(numbers\)" % re.escape(script_diff.feature("function %s_Actions" % g.group(2)))]
        return t[:g.end(1)] + "7.77)" + t[g.end():]
    v.lua("UndeadRE02_02", number)
    v.lua("UndeadRE02_02", lambda t: t + "\nfunction FK_FixElevator(u)\n  SetUnitPathing(u, false)\n  ShowUnit(u, true)\nend\n")
    want["a new function"] = [r"FK_FixElevator` added"]
    v.lua("UndeadRE02_01", lambda t: one(t, "function FK_SaveTransitionCache(cache)\n", "function FK_SaveTransitionCache(cache)\n  FlushStoredMissionBJ(\"Old\", cache)\n"))
    want["code of the saves"] = [r"Code of the saves and jumps was changed in [^\n]*UndeadRE02_01", r"FK_SaveTransitionCache` changed \(logic\)"]
    # 3 other numbers for all strings; one voiced line in other words; one new line with a sound
    v.renumber("UndeadRE01_03", 1000)
    v.renumber("HumanRE02", 500)
    v.renumber("UndeadRE01_06", 7)
    v.wts("UndeadRE01", lambda t, loc: re.sub(r"(STRING 3627\r?\n(?://[^\n]*\n)?\{\r?\n).*?(\r?\n\})", lambda g: g.group(1) + WORDS + g.group(2), t, 1, re.S))
    want["a voiced line in other words"] = [r"3627 \(voiced: A1M1-T020-ANYA\) other words: [^\n]*whole Scourge is coming", r"1 voiced lines have another text: A1M1-T020-ANYA\."]
    v.wts("UndeadRE02_03", lambda t, loc: t.rstrip() + "\r\n\r\nSTRING 99001\r\n{\r\n%s\r\n}\r\n" % FRESH)
    def line(t):
        name, block = "gg_snd_A2M3_T010_ANYA_OrcsTheyveBeen", None
        block = re.search(r"  %s = CreateSound\(.*\n(?:  \w+\(%s, .*\n)*" % (name, name), t).group(0)
        call = re.search(r".*PlayDialogueFromSpeakerEx\(.*%s.*\n" % name, t).group(0)
        fresh = lambda s: s.replace(name, "gg_snd_A2M3_T999_ANYA").replace("A2M3-T010-ANYA", "A2M3-T999-ANYA").replace("TRIGSTR_39", "TRIGSTR_99001")
        return one(one(t, block, block + fresh(block)), call, call + fresh(call))
    v.lua("UndeadRE02_03", line)
    want["a new line with its sound"] = [r"99001 new: " + re.escape(FRESH), r"new: [^\n]*A2M3-T999-ANYA\.ogg"]
    # 4 places our patches need
    v.lua("UndeadRE01_04", lambda t: one(t, GLIX, 'SoundWizard.QueueLine("Glix", data.sound'))
    want["the place of a patch is gone"] = [r"patches do not find their place any more\*\* \([^)]*UndeadRE01_04", r"UndeadRE01_04: FAILS"]
    v.lua("UndeadRE02_06", lambda t: t.replace("FK_StartTransitionState", "FK_BeginTransitionState"))
    want["a function our code calls has another name"] = [r"UndeadRE02_06: (?:FAILS|NAMES)[^\n]*"]
    # 5 a value of an object of a map, terrain
    p = v.path("w3xd", "UndeadRE02_04.files", "war3map.w3u")
    data = open(p, "rb").read()
    i = next(g.start() for g in re.finditer(rb"uhpm\0\0\0\0", data))
    hp = struct.unpack_from("<i", data, i + 8)[0]
    open(p, "wb").write(data[:i + 8] + struct.pack("<i", hp + 137) + data[i + 12:])
    want["hit points of a unit"] = [r"%d → %d" % (hp, hp + 137)]
    p = v.path("w3xd", "UndeadRE03a.files", "war3map.w3e")
    data = bytearray(open(p, "rb").read())
    data[-20] ^= 1
    open(p, "wb").write(data)
    want["terrain"] = [r"war3map\.w3e"]
    # 6 the game itself
    heroes = common.read_json(os.path.join(common.REPO, common.MAIN["texts"], "heroes_uk.json"))
    strings = v.path("game", *next(r for r in rels(v.path("game")) if r.endswith("CampaignAbilityStrings.txt") and "enUS" in r).split("/"))
    t = open(strings, encoding="utf-8", newline="").read()
    aid = next(i for i in heroes["abilities"] if re.search(r"(?mi)^\[%s\]\r?\n(?:[^\[]*\n)??name=" % i, t))
    t2 = re.sub(r"(?mi)(^\[%s\]\r?\n(?:[^\[]*\n)??name=)[^\r\n]*" % aid, r"\1Reworked Skill", t, 1)
    open(strings, "w", encoding="utf-8", newline="").write(t2)
    want["a tooltip we translated"] = [r"`%s` name 1: [^\n]*Reworked Skill" % aid, r"1 English tooltips"]
    api = open(v.path("api", "common.j"), encoding="utf-8", errors="surrogateescape", newline="").read()
    api = re.sub(r"(native SetTimeOfDayScale\s+takes real r)", r"\1, boolean smooth", api, 1)
    open(v.path("api", "common.j"), "w", encoding="utf-8", errors="surrogateescape", newline="").write(api)
    for r in rels(v.path("game")):
        if r.endswith("common.j"):
            open(v.path("game", *r.split("/")), "w", encoding="utf-8", errors="surrogateescape", newline="").write(api)
    want["a function of the game"] = [r"SetTimeOfDayScale: takes real r [^\n]*boolean smooth"]
    keys = common.read_json(v.path("keys.json"))
    k = next(k for k in keys if "enus" in k.lower() and k.lower().endswith("a1m2-t010-anya.ogg"))
    keys[k] = "0" * 32
    common.write_json(v.path("keys.json"), keys, None)
    want["another English recording"] = [r"A1M2-T010-ANYA \(another recording\)"]
    return want


def rels(folder):
    return [os.path.relpath(os.path.join(d, n), folder).replace("\\", "/") for d, _, ns in os.walk(folder) for n in sorted(ns)]


def contents(path):
    """{map: (readable script, {other member: bytes})} of a built campaign file"""
    import w3mpq
    a, out = w3mpq.MpqArchive(path), {}
    for n in a.names():
        if n.endswith(".w3x"):
            z = w3mpq.open_nested(a, n)
            files = {k: z.read(k) for k in z.names()}
            text = files.get("_Locales\\enUS.w3mod\\war3map.wts") or files["war3map.wts"]
            s = {int(g.group(1)): g.group(3) for g in common.WTS.finditer(text.decode("utf-8-sig"))}
            lua = files["war3map.lua"].decode("utf-8")
            if "FKMC.sounds" in lua:                                 # our sounds of the film lines carry the number of the string
                text = lambda g: g.group(1) + common.plain(s.get(int(g.group(2)), "?"))[:60] + g.group(3)
                lua = re.sub(r'(\[")(\d+)((?:_\d+)?"\])', text, lua)
                lua = re.sub(r"(/mc/)(\d+)(\.ogg)", text, lua)
            out[os.path.basename(n)[:-4]] = (script_diff.script(lua, s), files)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--keep", action="store_true", help="leave the temporary folder for a look at the report")
    a = ap.parse_args()
    tmp = tempfile.mkdtemp(prefix="fk_update_")
    repo, work, old = os.path.join(tmp, "repo"), os.path.join(tmp, "work"), common.Version()
    skip = shutil.ignore_patterns("__pycache__")
    shutil.copytree(common.TOOLS, os.path.join(repo, "tools"), ignore=skip)
    shutil.copytree(os.path.join(common.REPO, "FK"), os.path.join(repo, "FK"), ignore=skip)
    pool, copies = concurrent.futures.ThreadPoolExecutor(6), []
    for base in (work, os.path.join(work, "versions", NEW)):
        maps = common.MAPS + common.PROLOGUE["maps"] if base == work else OTHER
        copies += [(os.path.join(old.dir, d), os.path.join(base, d)) for d in ("api", "game")]
        copies += [(old.files(m), os.path.join(base, "w3xd", m + ".files")) for m in maps]
        os.makedirs(os.path.join(base, "lua"), exist_ok=True)
        for m in maps:                                               # no bytecode: the changed scripts would not fit it
            shutil.copyfile(old.lua(m), os.path.join(base, "lua", m + ".lua"))
        shutil.copyfile(old.keys, os.path.join(base, "keys.json"))
    need = [c["corrections"][0] for c in common.CAMPAIGNS.values() if c["corrections"]] + ["main_translation/gs.pkl"]
    for c in common.CAMPAIGNS.values():
        need += [c["menu_video"], c["preview"]] + [c["voice"] + "/" + n for n in ("plan.json", "takes.json", "made.json")]
        for d in (c["loading"], c["voice"] + "/mix", c["voice"] + "/uk"):
            copies.append((common.work(d), os.path.join(work, d)))
        for d in ("c010_ogg", "cine", "outro"):
            if os.path.isdir(common.work(c["voice"], d)):
                copies.append((common.work(c["voice"], d), os.path.join(work, c["voice"], d)))
    list(pool.map(lambda x: shutil.copytree(*x), copies))
    for n in need:
        if os.path.exists(common.work(n)):
            os.makedirs(os.path.dirname(os.path.join(work, n)), exist_ok=True)
            shutil.copyfile(common.work(n), os.path.join(work, n))
    shutil.copyfile(common.work("main_translation", "gs.pkl"), os.path.join(work, "versions", NEW, "strings.pkl"))
    for c in common.CAMPAIGNS.values():                              # the recordings themselves are not needed, only that they exist
        os.makedirs(os.path.join(work, c["voice"], "ua"))
        for n in os.listdir(common.work(c["voice"], "ua")):
            open(os.path.join(work, c["voice"], "ua", n), "wb").close()
    env = dict(os.environ, FK_WORK=work, WC3_GAME=common.GAME, PYTHONIOENCODING="utf-8", FK_INSTALLED=NEW)

    def run(name, *args, code=0):
        r = subprocess.run([sys.executable, os.path.join(repo, "tools", "fk", name + ".py"), *args], env=env, capture_output=True, text=True, encoding="utf-8", errors="replace")
        text = r.stdout + r.stderr
        if code is not None:
            say(r.returncode == code, "%s %s" % (name, " ".join(args)), text[-1500:])
        return text

    first = {c: pool.submit(run, "build", c, "--out", os.path.join(tmp, "before", camp["file"])) for c, camp in common.CAMPAIGNS.items()}
    v = Fake(work)                                                   # the builds before the update are made meanwhile
    want = change(v)
    print("\n%d changes made; update.py" % len(want), flush=True)
    for f in first.values():
        f.result()

    def stops(where, *args):
        """update.py has to stop here, for this reason."""
        out = run("update", *args, code=1)
        stop = out[out.index("STOP"):] if "STOP" in out else ""
        say(re.search(where, stop) is not None, "it stops: " + where, out[-1500:])
    same = sorted(set(common.MAPS + common.PROLOGUE["maps"]) - set(OTHER))
    stops("STOP  game: Blizzard changed things we work with")
    say(sorted(common.read_json(v.path("unchanged.json"), {})) == same, "unpack.py: the %d maps that are the same files are not unpacked again" % len(same), common.read_json(v.path("unchanged.json"), {}))
    say(not [m for m in same if os.path.exists(v.path("w3xd", m + ".w3xd"))], "unpack.py: nothing of them in the new folder")
    say("%d of 20 maps are other files" % len(OTHER) in run("compare"), "compare.py looks only at the others")
    report = open(os.path.join(v.dir, "changes", "report.md"), encoding="utf-8").read()
    for what, rxs in want.items():
        for rx in rxs:
            say(re.search(rx, report) is not None, "reported: " + what, "not in the report: " + rx)
    rows = {g.group(1): [x.strip() for x in g.group(2).split("|")] for g in re.finditer(r"(?m)^\| ((?:Undead|Human)RE\w+) \|(.*)\|$", report)}
    real = {"UndeadRE01", "UndeadRE01_02", "UndeadRE01_04", "UndeadRE02_01", "UndeadRE02_02", "UndeadRE02_03", "UndeadRE02_04", "UndeadRE02_06", "UndeadRE03a"}
    loud = {m: r for m, r in rows.items() if m not in real and any(x not in ("0", "0 / 0 / 0") for x in r)}
    say(not loud, "nothing else reported: maps without changes, or only with other string numbers, are quiet", loud)
    print("\ntaking it over", flush=True)

    def state():
        """All files that adopt.py may write, and the names of the recordings."""
        out = {}
        for d in (os.path.join(repo, "FK"), os.path.join(repo, "tools", "fk")):
            out.update({os.path.join(d, r): open(os.path.join(d, r), "rb").read() for r in rels(d) if r.endswith(".json")})
        for c in common.CAMPAIGNS.values():
            d = os.path.join(work, c["voice"])
            out.update({os.path.join(d, n): open(os.path.join(d, n), "rb").read() for n in ("plan.json", "takes.json", "made.json") if os.path.exists(os.path.join(d, n))})
            out.update({os.path.join(d, part, n): b"" for part in ("ua", "mix", "uk") for n in os.listdir(os.path.join(d, part))})
        return out
    was = state()
    stops(r"STOP  patches: \d+ do not fit the scripts any more[^$]*UndeadRE01_04: FAILS[^$]*UndeadRE02_06: (FAILS|NAMES)", "--adopt")
    say(state() != was, "the new version is in use")
    run("adopt", NEW, "--undo")
    now = state()
    say(now == was, "adopt.py --undo: every file is as it was", [p for p in set(was) | set(now) if was.get(p) != now.get(p)][:5])
    run("adopt", NEW, "--write")
    todo_file = os.path.join(v.dir, "changes", "to_translate.json")
    todo = common.read_json(todo_file, [])
    say([(x["map"], x["id"], x["why"]) for x in todo] == [("UndeadRE01", 3627, "other words"), ("UndeadRE02_03", 99001, "new")], "to translate: exactly the two lines", todo)
    for x in todo:
        x["uk"] = "Переклад оновлення %s." % x["id"]
    # the patches are adapted: here simply the old names again
    v.lua("UndeadRE01_04", lambda t: t.replace('SoundWizard.QueueLine("Glix", data.sound', GLIX))
    v.lua("UndeadRE02_06", lambda t: t.replace("FK_BeginTransitionState", "FK_StartTransitionState"))
    stops("STOP  texts: 2 are not translated yet", "--until", "texts", "--accept")
    common.write_json(todo_file, todo)
    out = run("update", "--until", "game")
    say("by hand" in out and "English tooltips" in out and "Code of the saves" in out, "it reminds of what is left to a person", out)
    run("update", "--until", "game", "--seen")
    say("by hand" not in run("update", "--until", "game"), "until --seen")
    out = run("update", "--until", "texts", "--accept")
    say("2 translations taken over" in out and common.read_json(todo_file) == [], "update.py takes the two translations in", out)
    run("texts", "set", "UndeadRE01", "3627", "Виправлено пізніше.")
    say("nothing waits for a translation" in run("update", "--until", "texts", "--accept"), "started again it does not take them a second time")
    say("Виправлено пізніше." in run("texts", "find", "Виправлено пізніше"), "so a later correction stays")
    out = run("voice_plan", "main")
    say("new: 1  A2M3-T999-ANYA" in out and "other words: 1  A1M1-T020-ANYA" in out, "voice_plan: one new line, one in other words", out)
    out = run("voice_tts", "main", "list")
    say("A2M3-T999-ANYA" in out and "A1M1-T020-ANYA" in out and re.search(r"(?m)^[23] recordings to make", out) is not None, "voice_tts list: these two are to be recorded", out[-600:])
    print("\nbuilds from the new version", flush=True)
    allowed = {"UndeadRE01", "UndeadRE01_02", "UndeadRE02_01", "UndeadRE02_02", "UndeadRE02_03"}
    path_of = lambda when, c: os.path.join(tmp, when, common.CAMPAIGNS[c]["file"])
    second = {c: pool.submit(run, "build", c, "--out", path_of("after", c), code=None) for c in common.CAMPAIGNS}
    checks = {c: pool.submit(lambda c: second[c].result() and run("check", path_of("after", c), code=None), c) for c in common.CAMPAIGNS}
    for c in common.CAMPAIGNS:
        path, out = path_of("after", c), second[c].result()
        for x in re.findall(r"(?m)^.*(?:was \d+, now|DIFFERS|FAILS).*$", out)[:14]:
            print("      ", x.strip()[:200])
        say(os.path.exists(path), "build %s from the new version: %s" % (c, out.strip().split("\n")[-1][-120:]), out[-1500:])
        if not os.path.exists(path):
            continue
        say("\nfaults: 0" in checks[c].result(), "check.py: no faults in it", checks[c].result()[-800:])
        before = contents(path_of("before", c))
        for m, (script, files) in contents(path).items():
            d = script_diff.compare(before[m][0], script)
            names = [x["feature"] for x in d]
            say(bool(d) == (m in allowed), "%s: %s" % (m, ("changes in the built script: " + ", ".join(dict.fromkeys(names))[:200]) if d else "the same script, all texts Ukrainian as before"),
                [x["diff"][:6] for x in d[:4]])
    if a.keep:
        print("\n" + os.path.join(v.dir, "changes", "report.md"))
    else:
        shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("everything as it should be" if not faults else "%d faults" % faults))
    return int(bool(faults))


if __name__ == "__main__":
    sys.exit(main())
