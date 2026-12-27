"""Proves the way of an actor's recordings into the campaign, in a temporary folder.

    python tools/fk/test_voices.py            # under half a minute

Takes some recordings of ElevenLabs as if an actor had made them: other names of the files, several takes, a silent one, a clipped one,
a noisy one, one that belongs to no line. Checks what voice_import.py says and takes, what voice_mix.py makes of it, voice_status.py,
voice_script.py, and that --remove brings the old voice back.
"""
import contextlib, io, os, shutil, sys, tempfile, wave

import numpy as np

import common, voice_import, voice_mix, voice_script, voice_status, voice_takes
from voice_plan import lines_of

faults = 0


def say(ok, what, more=""):
    global faults
    faults += not ok
    print("%s %s%s" % ("ok   " if ok else "FAULT", what, "" if ok or not more else "\n        " + str(more)[:1500]), flush=True)


def run(module, *args):
    out, sys.argv = io.StringIO(), [module.__name__] + list(args)
    with contextlib.redirect_stdout(out):
        module.main()
    return out.getvalue()


def wav(path, x):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with wave.open(path, "wb") as f:
        f.setnchannels(1), f.setsampwidth(2), f.setframerate(voice_import.RATE)
        f.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())


def main():
    tmp, real = tempfile.mkdtemp(prefix="fk_voices_"), dict(common.MAIN)
    of, plan = voice_takes.same_words(real), {l["id"]: l for l in lines_of(real)}
    anya = [l["id"] for l in plan.values() if l["voice"] == "anya" and l["kind"] == "sound" and len(of[l["id"]]) == 1]
    twin = next(g for g in of.values() if len(g) > 1 and plan[g[0]]["voice"] == "anya")
    use = anya[:9] + twin
    camp = common.CAMPAIGNS["main"]
    camp["voice"] = os.path.join(tmp, "voice")
    for d, e in (("ua", ".mp3"), ("orig", ".ogg"), ("mix", ".ogg"), ("uk", ".ogg"), ("fx", ".wav")):
        os.makedirs(voice_takes.folder(camp, d))
        for i in use:
            if os.path.exists(voice_takes.folder(real, d, i + e)):
                shutil.copy2(voice_takes.folder(real, d, i + e), voice_takes.folder(camp, d, i + e))
    common.write_json(voice_takes.folder(camp, "plan.json"), {"lines": [plan[i] for i in use]})
    for n in ("takes.json", "made.json"):
        common.write_json(voice_takes.folder(camp, n), {k: v for k, v in common.read_json(voice_takes.folder(real, n)).items() if k in use})
    say("nothing, all up to date" in run(voice_mix, "main"), "voice_mix: nothing to do before")
    x = {i: voice_import.pcm(voice_takes.folder(real, "ua", i + ".mp3")) for i in use}
    x = {i: np.concatenate([np.zeros(12000), v * .7 / np.abs(v).max(), np.zeros(12000)]) for i, v in x.items()}
    rec, noise = os.path.join(tmp, "records"), np.random.default_rng(1)
    wav(os.path.join(rec, "day 1", anya[0].lower() + ".wav"), x[anya[0]])
    wav(os.path.join(rec, anya[1] + ".wav"), x[anya[1]] * .1)
    wav(os.path.join(rec, anya[1] + "_t3.wav"), x[anya[1]])
    wav(os.path.join(rec, anya[1] + " (2).wav"), x[anya[1]] * .1)
    wav(os.path.join(rec, anya[2] + ".wav"), np.zeros(90000))
    wav(os.path.join(rec, anya[3] + ".wav"), x[anya[3]] * 9)
    wav(os.path.join(rec, anya[4] + ".wav"), x[anya[4]] + noise.normal(0, .03, len(x[anya[4]])))
    wav(os.path.join(rec, anya[5] + ".wav"), np.concatenate([x[anya[5]]] * 4))
    wav(os.path.join(rec, "A1M9-T999-ANYA.wav"), x[anya[0]])
    wav(os.path.join(rec, twin[0] + ".wav"), x[twin[0]])
    out = run(voice_import, "main", rec, "--dry")
    say("nothing taken" in out and not os.listdir(voice_takes.folder(camp, "actors")), "voice_import --dry takes nothing", out)
    out = run(voice_import, "main", rec, "--actor", "Test Actor")
    say("FAULT %s" % anya[2] in out and "silent" in out, "a silent file is refused", out)
    say("look  %s" % anya[3] in out and "clipped" in out, "a clipped one is noticed", out)
    say("look  %s" % anya[4] in out and "noise" in out, "a noisy one is noticed", out)
    say("look  %s" % anya[5] in out and "the English line" in out, "one much longer than the English line is noticed", out)
    say(all("look  %s" % i not in out for i in (anya[0], anya[1], twin[0])), "good ones pass without a remark, the last take counts", out)
    say("A1M9-T999-ANYA" in out, "a file of no line is named", out)
    takes = voice_takes.load(camp)
    say(all(takes[i]["source"] == "actor" for i in twin), "one recording serves all lines with the same words", {i: takes[i] for i in twin})
    out = run(voice_mix, "main")
    n = 5 + len(twin)
    say("mix %d, uk %d" % (n, n) in out and "FAILED" not in out, "voice_mix makes these %d lines and no others" % n, out)
    say(run(voice_mix, "main").find("up to date") > 0, "and nothing the second time")
    level = [voice_mix.lufs(voice_takes.folder(camp, "uk", i + ".ogg")) for i in (anya[0], anya[1])]
    say(all(abs(v - voice_mix.UA_LUFS) < 1.5 for v in level), "loudness as in the game (%s LUFS)" % ", ".join("%.1f" % v for v in level))
    out = run(voice_status, "main")
    row = next(l for l in out.split("\n") if l.startswith("anya")).split()
    say(row[1:4] == [str(len(use)), str(n), "4"], "voice_status: %d lines of Anya, %d by the actor, 4 by ElevenLabs" % (len(use), n), out)
    out = run(voice_script, "main", "--role", "anya", "--missing")
    say("4 lines" in out, "voice_script --missing: the other 4 lines", out)
    out = run(voice_import, "main", rec, "--actor", "Test Actor", "--effect", "none")
    say("fx" not in run(voice_mix, "main") and not voice_takes.effect(plan[anya[0]], voice_takes.load(camp)), "--effect none: without the banshee's voice")
    run(voice_import, "main", "--remove", "anya")
    run(voice_mix, "main")
    same = [np.array_equal(*(voice_import.pcm(voice_takes.folder(c, "uk", i + ".ogg")) for c in (camp, real))) for i in use]
    say(voice_takes.load(camp) == {k: v for k, v in common.read_json(voice_takes.folder(real, "takes.json")).items() if k in use} and all(same),
        "--remove: the old voices are back, sample for sample", same)
    shutil.rmtree(tmp, ignore_errors=True)
    print("\n%s" % ("everything as it should be" if not faults else "%d faults" % faults))
    return int(bool(faults))


if __name__ == "__main__":
    sys.exit(main())
