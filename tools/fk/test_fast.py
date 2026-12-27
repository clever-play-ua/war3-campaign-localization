"""Proves that simulate.py --fast leaves out exactly what a change cannot concern. Half a minute, nothing real is touched.

    python tools/fk/test_fast.py

With a copy of the tools and texts in a temporary folder: test 4 (opens the first map, its neighbour and the race) and test 5 (opens all acts)
pass; then things are changed, and each time only the right one of them may run again. Run it after every change of simulate.py outside the tests.
"""
import os, re, shutil, subprocess, sys, tempfile

import common

LATE, RACE = "UndeadRE03b", "UndeadRE01_04"                 # only test 5 opens the first, only test 4 the second
faults = 0


def say(ok, what, more=""):
    global faults
    faults += not ok
    print("%s %s%s" % ("ok   " if ok else "FAULT", what, "" if ok else "\n        " + str(more)[-1500:]), flush=True)


def main():
    tmp = tempfile.mkdtemp(prefix="fk_fast_")
    repo, work, old = os.path.join(tmp, "repo"), os.path.join(tmp, "work"), common.Version()
    skip = shutil.ignore_patterns("__pycache__")
    shutil.copytree(common.HERE, os.path.join(repo, "tools", "fk"), ignore=skip)
    for n in os.listdir(common.TOOLS):
        if n.endswith(".py"):
            shutil.copyfile(os.path.join(common.TOOLS, n), os.path.join(repo, "tools", n))
    texts = os.path.relpath(os.path.join(common.REPO, common.MAIN["texts"]), common.REPO)
    shutil.copytree(os.path.join(common.REPO, texts), os.path.join(repo, texts))
    # one map is a copy that can be changed, the others are read where they are
    shutil.copytree(old.api, os.path.join(work, "api"))
    shutil.copytree(old.files(LATE), os.path.join(work, "w3xd", LATE + ".files"))
    os.makedirs(os.path.join(work, "lua"))
    lua = os.path.join(work, "lua", LATE + ".lua")
    shutil.copyfile(old.lua(LATE), lua)
    common.write_json(os.path.join(work, "unchanged.json"), {m: old.home(m) for m in common.MAPS if m != LATE})
    config = os.path.join(repo, "tools", "fk", "config.json")
    c = common.read_json(config)
    c["versions"] = {c["version"]: "."}
    c["campaigns"]["main"].update({k: common.work(common.MAIN[k]) for k in ("voice", "loading")})
    common.write_json(config, c)
    env = dict(os.environ, FK_WORK=work, WC3_GAME=common.GAME, PYTHONIOENCODING="utf-8")

    def run(name, *args):
        r = subprocess.run([sys.executable, os.path.join(repo, "tools", "fk", name + ".py"), *args], env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        return r.returncode, r.stdout.decode("utf-8", "replace").replace("\r\n", "\n")

    def fast(want, what, code=0, reason=""):
        got, out = run("simulate", "--voice", "--fast", "--test", "4", "5", "--mode", "4")
        ran = sorted(int(x) for x in re.findall(r"(?m)^\[\d+/\d+\] test (\d+) mode 4: ", out))
        say(ran == want and got == code and reason in out, "%s: %s" % (what, "test " + " and ".join(map(str, want)) if want else "nothing to run"), out)

    def change(p, f):
        t = open(p, encoding="utf-8", newline="").read()
        assert f(t) != t
        open(p, "w", encoding="utf-8", newline="").write(f(t))

    fast([4, 5], "the first time")
    fast([], "nothing changed")
    asked = common.read_json(os.path.join(work, "cache", "simulate.json"))
    seen = {k for x in asked["passed"].values() for m, y in x["maps"].items() if m == RACE for k in asked["asked"][y[1]]}
    strings = common.read_json(os.path.join(repo, os.path.relpath(common.dialogue_file(RACE), common.REPO)))["strings"]
    read = next(k for k in strings if "TRIGSTR_%03d" % int(k) in seen)
    other = next(k for k in strings if "TRIGSTR_%03d" % int(k) not in seen and "TRIGSTR_%d" % int(k) not in seen)
    run("texts", "set", RACE, other, "Інший текст.")
    fast([], "a text that is only shown")
    run("texts", "set", RACE, read, "Інше ім'я")
    fast([4], "a text that the script of the race reads", reason="changed: %s (texts the script reads)" % RACE)
    whole = open(lua, encoding="utf-8", newline="").read()
    change(lua, lambda t: t + "\nfunction FK_Harmless()\nend\n")
    fast([5], "the script of the last map", reason="changed: %s (script)" % LATE)
    change(lua, lambda t: t.replace("function main()", "function main()\n  error('broken')", 1))
    fast([5], "a script that is broken now", code=1)
    fast([5], "a failed test is not taken for passed", code=1)
    open(lua, "w", encoding="utf-8", newline="").write(whole)
    fast([5], "repaired")
    change(os.path.join(repo, "tools", "fk", "simulate.py"), lambda t: t.replace("SIM = {time = 0.0,", "SIM = {time = 0.0 ,", 1))
    fast([4, 5], "the model itself")
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("everything as it should be" if not faults else "%d faults" % faults))
    return int(bool(faults))


if __name__ == "__main__":
    sys.exit(main())
