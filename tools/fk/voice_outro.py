"""Sound and captions of the closing film (Movies/OutroRE) for the three voice modes.

    python tools/fk/voice_outro.py            # if a source is another one now; voice_mix.py main does this too
    python tools/fk/voice_outro.py --force

The film is a picture without sound (OutroRE_640/_1280/_1920.avi), one sound track (music, effects and Sylvanas in English) and captions.
The English voice is taken out of the track and ours is mixed in with film_sound.py:

  outro/1.ogg   VO1: the track as it is
  outro/2.ogg   VO2: her English voice at 49 %, the Ukrainian one 1 s later; while ours speaks, hers and the music go down as far as needed
  outro/3.ogg   VO3: her English voice is gone, the Ukrainian one starts where it was
  outro/captions.srt   Ukrainian captions at the times of the English ones, for all modes
  outro/made.json      from what they were made

Before she speaks the track is untouched. Her five lines are lines of plan.json (kind "outro"), recorded and exchanged like all others;
lines 4 and 5 are spoken in parts, because the film shows something else in between: the recording is cut at its longest pauses. Without
such pauses it stays whole. patch_outro.py puts the files into the campaign.
"""
import argparse, os, re, sys, tempfile

import numpy as np

import common, film_sound, patch_texts, voice_effects, voice_mix, voice_takes
from film_sound import RATE, loudness, read, spoken, write
from voice_plan import lines_of

MAP = "UndeadRE03b"
SILENT, SPEECH = -26.0, (33.5, 86.7)         # dB under the loudest place = a pause; where in the film she speaks
# line -> [(when the English words begin, [(number of the English caption, our words)])], one entry for every part of the recording
LINES = {
    "A3M2-C040-010-SYLVANAS": [(34.30, [(1, "Анія розповіла мені про все, що сталося в Наксрамасі.")])],
    "A3M2-C040-020-SYLVANAS": [(40.37, [(2, "Ця битва... і вчинки капітана Бандаріона..."), (3, "змусили мене багато над чим замислитися.")])],
    "A3M2-C040-030-SYLVANAS": [(48.07, [(4, "Якби Ґарек не скористався Світлом,"), (5, "а Сріблястий Світанок не став нам на допомогу,"),
                                        (6, "Відречені могли б зникнути назавжди.")])],
    "A3M2-C040-040-SYLVANAS": [(60.20, [(7, "Так, навколо нас вороги, і живі, і невмерлі.")]), (65.10, [(8, "Та, можливо...")]),
                               (71.00, [(9, "десь є і союзники, яких ми ще не знаємо...")])],
    "A3M2-C040-050-SYLVANAS": [(75.97, [(10, "...і, можливо,")]), (78.37, [(11, "королівству Відречених")]),
                               (83.50, [(12, "не доведеться стояти самотужки.")])],
}
folder = lambda *p: common.work(common.MAIN["voice"], *p)
CINE, OUT = (lambda n: folder("cine", n)), (lambda n: folder("outro", n))


def parts(path, n):
    """The recording cut into n parts at its longest pauses: [mono samples], or the whole one if it has no such pauses."""
    x, h = read(path, 1)[:, 0], RATE // 100
    level = np.array([20 * np.log10(np.sqrt((x[k:k + h] ** 2).mean()) + 1e-6) for k in range(0, len(x) - h, h)])
    loud = np.where(level > level.max() + SILENT)[0]
    gaps = sorted(((b - a, a, b) for a, b in zip(loud, loud[1:]) if b - a > 25), reverse=True)[:n - 1]
    if len(gaps) < n - 1:
        return [x]
    cuts = [0] + sorted((a + b) // 2 * h for _, a, b in gaps) + [len(x)]
    return [x[a:b] for a, b in zip(cuts, cuts[1:])]


def voice(ln, takes, n):
    """[(sound with the effect of the role, seconds before the first word)] of the parts of one line, in the balance they were spoken in."""
    path, fx = voice_takes.recording(common.MAIN, ln["id"]), voice_takes.effect(ln, takes)
    cut, out = parts(path, n), []
    whole = loudness(np.concatenate(cut)[:, None])
    for x in cut:
        with tempfile.TemporaryDirectory() as d:
            p, q = os.path.join(d, "part.wav"), os.path.join(d, "fx.wav")
            write(x[:, None], p)
            level = -15 + max(-6.0, min(6.0, loudness(x[:, None]) - whole))
            voice_effects.save(voice_effects.run(p, fx or {}, level), q)
            y = read(q, 1)[:, 0]
        lead = .45 if fx and voice_effects.FX[fx].get("swell") else .02
        out.append((y, lead))
    return out


def captions(uk):
    """Our words at the times of the English captions. If a text was changed and the parts above do not say the same, the line stays whole."""
    srt = open(CINE("OutroRE.srt"), encoding="utf-8-sig").read().replace("\r\n", "\n")
    times = {int(n): t for n, t in re.findall(r"(?m)^(\d+)\n(\d\d:\d\d:\d\d,\d{3} --> \d\d:\d\d:\d\d,\d{3})", srt)}
    out, same = [], voice_takes.words
    for lid, cuts in LINES.items():
        rows = [row for _, x in cuts for row in x]
        if same(" ".join(t for _, t in rows)) != same(uk[lid]):
            print("  %s: the text is another one now, the caption is not divided (LINES in voice_outro.py)" % lid)
            rows = [(rows[0][0], common.plain(uk[lid]), rows[-1][0])]
        for n, text, *last in rows:
            out.append((times[n].split(" --> ")[0], times[last[0] if last else n].split(" --> ")[1], text))
    return "\ufeff" + "\r\n".join("%d\r\n%s --> %s\r\n%s\r\n" % ((k + 1,) + x) for k, x in enumerate(out))


def sources():
    """What the files are made from: {name: checksum or text}."""
    plan, takes = {ln["id"]: ln for ln in lines_of(common.MAIN)}, voice_takes.load(common.MAIN)
    uk = patch_texts.translation(MAP, common.Version().files(MAP), patch_texts.corrections(common.MAIN))[0]
    s = {"track": voice_mix.md5(CINE("OutroRE.ogg")), "captions": voice_mix.md5(CINE("OutroRE.srt")), "script": voice_mix.md5(__file__), "rules": film_sound.RULES}
    for lid in LINES:
        s[lid] = "%s %s | %s" % (voice_mix.signs(common.MAIN, plan[lid], takes)["fx"], plan[lid]["sid"], common.plain(uk[plan[lid]["sid"]]))
    return s, plan, takes, {lid: uk[plan[lid]["sid"]] for lid in LINES}


def make(force=False):
    if not os.path.exists(CINE("OutroRE.ogg")):
        print("closing film: not here, unpack.py --only cine")
        return
    now, plan, takes, uk = sources()
    files = [OUT(n) for n in ("1.ogg", "2.ogg", "3.ogg", "captions.srt")]
    if not force and all(map(os.path.exists, files)) and common.read_json(OUT("made.json"), {}) == now:
        print("closing film: up to date")
        return
    os.makedirs(folder("outro"), exist_ok=True)
    track, english = film_sound.english(CINE("OutroRE.ogg"))
    level = loudness(english[int(SPEECH[0] * RATE):int(SPEECH[1] * RATE)])            # ours will be as loud in the film as hers
    said = {lid: voice(plan[lid], takes, len(cuts)) for lid, cuts in LINES.items()}
    every = np.concatenate([y for x in said.values() for y, _ in x])
    gain = 10 ** ((level - loudness(np.c_[every, every])) / 20)
    open(OUT("1.ogg"), "wb").write(open(CINE("OutroRE.ogg"), "rb").read())
    for mode, keep, later in ((2, film_sound.FILM_ENGLISH, voice_mix.LATER / 1000), (3, 0.0, 0.0)):
        lines, free = [], 0.0
        for lid, cuts in LINES.items():
            for (at, _), (y, lead) in zip(cuts, said[lid]):
                t = max(at + later, free)
                lines.append((lid, int((t - lead) * RATE), gain * y[:len(track) - int((t - lead) * RATE)]))
                free = t - lead + spoken(y)[1] / RATE + .1
            if len(said[lid]) < len(cuts):
                print("  VO%d %s: no pauses in the recording, not cut" % (mode, lid))
        mix, report = film_sound.mix(track, english, [SPEECH], lines, keep)
        rows, good = film_sound.show(report, keep)
        down, limited = film_sound.save(mix, OUT("%d.ogg" % mode), RATE, 7)
        print("  closing film VO%d: %.1f s, %.1f LUFS (the track %.1f), quieter by %.1f dB, peaks cut %.1f dB\n%s" % (
            mode, len(mix) / RATE, loudness(mix) + down, loudness(track), -down, limited, rows))
        if not good:
            raise OSError("a line of ours is too quiet in the closing film")
    open(OUT("captions.srt"), "w", encoding="utf-8", newline="").write(captions(uk))
    common.write_json(OUT("made.json"), now)
    print("closing film: made")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--force", action="store_true")
    make(ap.parse_args().force)


if __name__ == "__main__":
    sys.exit(main())
