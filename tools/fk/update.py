"""The whole way in one command: from the installed game to a checked campaign file. Stops only where somebody has to decide.

    python tools/fk/update.py                      # after an update by Blizzard, after corrected texts, after new recordings
    python tools/fk/update.py --install            # and puts the campaign into the game
    python tools/fk/update.py prologue             # the other campaign, or: main prologue

It can be started as often as you like: what is done already costs seconds, and after a stop it goes on from there. The steps, each of them
also a script of its own (README.md):

  1 game      is another version installed? Then unpack.py, prepare.py, check_lua.py, compare.py
              STOP if it changed anything we work with: read the report, then --adopt      (to go back: adopt.py <version> --undo)
  2 patches   patches.py. STOP if a patch does not find its place, or finds more or fewer places: look at them, then --accept
  3 texts     takes what was filled in in to_translate.json. STOP while a translation is missing; --later goes on without
  4 voices    voice_plan.py, voice_mix.py; says which lines are to be recorded
  5 build     build.py
  6 checks    check.py, check_objects.py, simulate.py --fast (--full: every test in every mode, for a release) at the same time
  7 install   install.py, with --install. STOP if the game is running or there are saves

Decrypting is for the owner of the game: started in a terminal the script does it, started by another program it stops and says the command.
"""
import argparse, concurrent.futures, os, re, subprocess, sys, time

import common


class Stop(Exception):
    """Somebody has to look: (what happened, what to do)."""


def script(name, *args):
    """(exit code, output) of one of our scripts"""
    r = subprocess.run([sys.executable, os.path.join(common.HERE, name + ".py"), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    return r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n").strip()


def watched(name, *args):
    """The same for a script that can take minutes: how far it is stands on the screen."""
    p = subprocess.Popen([sys.executable, os.path.join(common.HERE, name + ".py"), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    out, shown, began = [], time.time(), time.time()
    for l in p.stdout:
        out.append(l.decode("utf-8", "replace").rstrip())
        g = re.match(r"\[(\d+)/(\d+)\]", out[-1])
        if not g and re.match(r"  changed: |\d+ tests to run", out[-1]):
            say("", "%s.py: %s" % (name, out[-1].strip()))
        if g and time.time() - shown > 20:
            shown = time.time()
            say("", "%s.py: %s of %s, %.0f s" % ((name,) + g.groups() + (shown - began,)))
    return p.wait(), "\n".join(out)


def last(text):
    return text.split("\n")[-1]


def say(step, what, began=None, more=()):
    print("%-10s%s%s" % (step, what, "  (%.1f s)" % (time.time() - began) if began else ""), flush=True)
    for x in more:
        print("          " + x, flush=True)


def need(step, name, *args):
    """The output of a script that must not fail."""
    code, out = script(name, *args)
    if code:
        raise Stop("%s: %s.py %s failed\n%s" % (step, name, " ".join(args), out[-2500:]), "")
    return out


# ---------------------------------------------------------------- 1
def by_a_person():
    """Does somebody sit at a console window? isatty() is not enough: on Windows it says yes to the empty input (NUL) of a program, too."""
    if os.name != "nt":
        return sys.stdin is not None and sys.stdin.isatty() and sys.stdout.isatty()
    import ctypes
    from ctypes import wintypes
    k, mode = ctypes.WinDLL("kernel32"), wintypes.DWORD()
    k.GetStdHandle.restype, k.GetConsoleMode.argtypes = wintypes.HANDLE, (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    return all(k.GetConsoleMode(k.GetStdHandle(n), ctypes.byref(mode)) for n in (-10, -11))           # input and output


def prepare(v, left):
    command = [sys.executable, os.path.normpath(common.work("prepare.py"))] + (["--version", v.name] if v.dir != os.path.normpath(common.WORK) else [])
    if not by_a_person():
        raise Stop("game: %d maps are to be decrypted and decompiled: %s" % (len(left), ", ".join(left)),
                   "the owner of the game runs:  python %s\nthen this script again" % " ".join('"%s"' % x if " " in x else x for x in command[1:]))
    if subprocess.run(command).returncode or v.ready(left):
        raise Stop("game: not all maps could be decrypted and decompiled", "see the messages of prepare.py above")


def new_version(have, adopt, names):
    """Everything up to the new version being the one in use. True if this script has to start again with it."""
    used, maps, began = common.CONFIG["version"], [m for c in common.CAMPAIGNS.values() for m in c["maps"]], time.time()
    say("game", "%s is installed, %s is translated: unpacking" % (have, used))
    need("game", "unpack")
    v = common.Version(have)
    left = v.ready(maps)
    if left:
        prepare(v, left)
        v = common.Version(have)
    say("", "unpacked: %d maps are other ones" % len([m for m in maps if v.home(m) == v.dir]), began)
    began = time.time()
    with concurrent.futures.ThreadPoolExecutor(2) as pool:
        lua, comp = pool.submit(script, "check_lua", "all", "--version", have, "--seeds", "2", "--fix"), pool.submit(script, "compare", used, have)
        (code, out), (failed, text) = lua.result(), comp.result()
    if code:
        raise Stop("game: a decompiled script is not what Blizzard's bytecode says\n" + out[-2500:], "docs/FK_MAIN_REFERENCE.md section 2.3")
    if failed:
        raise Stop("game: compare.py failed\n" + text[-2500:], "")
    steps = common.read_json(os.path.join(v.dir, "changes", "summary.json"))["steps"]
    say("", "compared", began, ["%d. %s" % (i, s["text"]) for i, s in enumerate(steps, 1)] or ["no difference that concerns us"])
    if [s for s in steps if s["kind"] not in ("nothing", "english")] and not adopt:
        raise Stop("game: Blizzard changed things we work with. Read " + os.path.join(v.dir, "changes", "report.md"),
                   "take the new version over:  python tools/fk/update.py --adopt     (the old state is kept; back: adopt.py %s --undo)\n"
                   "stay with the old one:      python tools/fk/update.py --stay" % have)
    say("", need("game", "adopt", have, "--write").split("\n")[0])
    for c, camp in common.CAMPAIGNS.items():
        if c not in names and [m for m in camp["maps"] if v.home(m) == v.dir]:
            say("", "maps of the other campaign are other ones, too. When you want to build it:  python tools/fk/update.py " + c)


def by_hand(seen):
    """What the report of the version in use leaves to a person: said every time until --seen."""
    path = os.path.join(common.Version().dir, "changes", "summary.json")
    report = common.read_json(path, {"steps": []})
    left = [s["text"] for s in report["steps"] if s["kind"] in ("saves", "tooltips", "unnamed", "art")]
    if left and seen:
        common.write_json(path, dict(report, seen=True))
    elif left and not report.get("seen"):
        say("", "by hand, from the report of this version (done? then once --seen):", more=left)


# ---------------------------------------------------------------- 2 ... 7
def check_patches(names, accept):
    began, maps = time.time(), [m for c in names for m in common.CAMPAIGNS[c]["maps"]]
    code, out = script("patches", "--maps", *maps)
    lines, m = [], ""
    for l in out.split("\n")[:-1]:
        m = m if l.startswith(" ") else l.split(" ")[0]
        if l.startswith("    "):
            lines.append("%s: %s" % (m, l.strip()))
    if code and not lines:
        raise Stop("patches: patches.py failed\n" + out[-2500:], "")
    broken = [x for x in lines if re.search(r": (FAILS|NAMES) ", x)]
    if broken:
        raise Stop("patches: %d do not fit the scripts any more\n  %s" % (len(broken), "\n  ".join(broken)), "adapt them (the file and line are named above), then this script again")
    if [x for x in lines if ": DIFFERS " in x] and not accept:
        raise Stop("patches: they work, but find other numbers of places\n  " + "\n  ".join(lines), "look at each one; if they are right:  python tools/fk/update.py --accept")
    say("patches", "%d maps, %s" % (len(maps), "accepted:" if lines else "as in the last good build"), began, lines)


def take_texts(later):
    folder = os.path.join(common.Version().dir, "changes")
    path, done = os.path.join(folder, "to_translate.json"), os.path.join(folder, "translated.json")
    rows = common.read_json(path, [])
    ready, empty = [r for r in rows if r["uk"].strip()], [r for r in rows if not r["uk"].strip()]
    if ready:
        out = need("texts", "texts", "apply", path)
        # what is in the maps now is changed there from here on: applying it once more would undo later corrections
        common.write_json(done, common.read_json(done, []) + ready)
        common.write_json(path, empty)
        say("texts", "%d translations taken over" % len(ready), more=[x.strip() for x in out.split("\n")[:-1]])
    if empty and not later:
        raise Stop("texts: %d are not translated yet: %s" % (len(empty), path), 'fill in "uk" there, then this script again; or go on with the old or English texts:  --later')
    if not ready:
        say("texts", "%d are still to be translated" % len(empty) if empty else "nothing waits for a translation")


def make_voices(c):
    began = time.time()
    plan = [x for x in need("voices", "voice_plan", c).split("\n") if re.match(r"(new|gone|other words|other role): ", x)]
    out = need("voices", "voice_mix", c, "--refresh-originals")
    import voice_status
    todo = voice_status.state(common.CAMPAIGNS[c])[1]
    n = {k: len([x for x in todo if x[0] == k]) for k in ("none", "old text")}
    if n["none"] or n["old text"]:
        plan.append("to be recorded: %d lines without a recording, %d with other words now (voice_status.py %s --lines); until then they are English or say the old words" % (n["none"], n["old text"], c))
    say("voices", "%s: %s" % (c, last(out)), began, plan)


def make_build(c, accept):
    began = time.time()
    code, out = script("build", c, *(["--accept"] if accept else []))
    if code:
        what = "it is built, but the patches found other numbers of places" if "NUMBERS DIFFER" in out else "build.py failed"
        raise Stop("build %s: %s\n%s" % (c, what, out[-2500:]), "look at each one; if they are right:  python tools/fk/update.py --accept" if "DIFFER" in out else "")
    say("build", re.sub(r"^.*[\\/]", "", last(out)), began)


def check_all(names, full):
    began = time.time()
    jobs = [("check.py " + c, "check", c) for c in names]
    jobs += [("check_objects.py " + c, "check_objects", c) for c in names]
    if "main" in names:
        jobs += [("simulate.py", "simulate", "--voice", *(() if full else ("--fast",)))]
    bad = []
    with concurrent.futures.ThreadPoolExecutor(len(jobs)) as pool:
        run = {pool.submit(watched if j[1] == "simulate" else script, *j[1:]): j[0] for j in jobs}
        for f in concurrent.futures.as_completed(run):
            code, out = f.result()
            rows = out.split("\n")
            if code:
                bad.append("%s\n%s" % (run[f], "\n".join(x for x in rows if not x.endswith(" OK") and ": OK " not in x)[-2500:]))
            elif run[f] == "simulate.py":
                say("checks", "simulate.py: " + "; ".join(x.strip() for x in rows if not re.match(r"\[|  changed: |\d+ tests to run", x)), began)
            else:
                say("checks", "%s: %s" % (run[f], last(out)), began)
    if bad:
        raise Stop("checks: " + "\n".join(bad), "")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", nargs="*", help="main (default), prologue or both")
    ap.add_argument("--adopt", action="store_true", help="the report was read: take the new version of the game over")
    ap.add_argument("--stay", action="store_true", help="go on with the version in config.json although another one is installed")
    ap.add_argument("--accept", action="store_true", help="the numbers of the patches were looked at and are right")
    ap.add_argument("--seen", action="store_true", help="what the report leaves to be done by hand is done")
    ap.add_argument("--later", action="store_true", help="go on although texts are not translated yet")
    ap.add_argument("--until", choices=["game", "patches", "texts", "voices", "build"], help="stop after this step")
    ap.add_argument("--full", action="store_true", help="simulate.py in full")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--saves-ok", action="store_true", help="install although there are saves (they will not open any more)")
    a = ap.parse_args()
    names, began = a.campaign or ["main"], time.time()
    for c in names:
        common.campaign(c)
    try:
        import unpack
        have = unpack.installed()
        if have != common.CONFIG["version"] and not a.stay:
            new_version(have, a.adopt, names)
            print(flush=True)
            return subprocess.run([sys.executable, os.path.abspath(__file__)] + [x for x in sys.argv[1:] if x != "--adopt"]).returncode     # config.json is another one now
        say("game", "%s%s" % (common.CONFIG["version"], " (%s is installed)" % have if have != common.CONFIG["version"] else " is installed and translated"))
        for step, work in (("game", lambda: by_hand(a.seen)), ("patches", lambda: check_patches(names, a.accept)), ("texts", lambda: take_texts(a.later)),
                           ("voices", lambda: [make_voices(c) for c in names]), ("build", lambda: [make_build(c, a.accept) for c in names])):
            work()
            if a.until == step:
                return print("\ndone up to: %s, %.0f s" % (step, time.time() - began))
        check_all(names, a.full)
        for c in names:
            if a.install:
                code, out = script("install", c, *(["--saves-ok"] if a.saves_ok else []))
                if code:
                    raise Stop("install: " + "\n".join(x for x in out.split("\n") if not x.endswith(" OK")), "")
                say("install", last(out))
            else:
                say("install", "not asked for:  python tools/fk/install.py " + c)
    except Stop as e:
        print("\nSTOP  %s%s" % (e.args[0], "\n\n" + e.args[1] if e.args[1] else ""))
        return 1
    print("\ndone, %.0f s" % (time.time() - began))


if __name__ == "__main__":
    sys.exit(main())
