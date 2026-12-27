"""Voice effects of Forsaken Kingdom, measured on the game's own English files, for the Ukrainian voice-over.

  python tools/fk/voice_effects.py <in> <out.mp3|ogg|wav> <effect>      # one file; all lines: voice_mix.py

What the game does (found by averaging the spectrum at f/f0 and the level before / after the speech):
  forsaken  every Forsaken (Leonid, Bernd, Putress, Lexington, guards, townsfolk): a second copy of the voice
            five semitones lower, plus a quiet 1.7 s hall
  tft       banshees and dark rangers: swell before the word, early reflections, tail, doubled voice
  lich      Kel'Thuzad: swell and hall, no second voice
  dk        death knights (Zeliek, Rivendare): a copy two semitones lower, strong swell and hall
  ghost     Ilastar: quiet copies two and five semitones lower, swell, hall
  memory    voices from the past (Landen, Uther): echoes at 36, 43, 74 and 95 ms, hall
  room      Garek: no effect except a short faint hall
goblin, big, demon, lord are made for the actor, not measured: the English actors play these voices themselves.
Living people (Scarlet Crusade, Silver Hand, Rooz) have no effect in the game."""
import subprocess
import sys

import numpy as np
from scipy.signal import butter, fftconvolve, sosfilt

SR = 44100
TFT = dict(taps=[(36.55, 1), (41.0, .75), (45.8, .75), (47.26, -.7), (53.79, .65), (57.82, .6), (62.09, .7), (72.93, .5)],
           rt=.75, wet=.21, swell=.13, swell_rt=.42, low=2.0,
           copies=[(-.28, 11, -7., "preserved"), (.17, 19, -9., "preserved"), (-3., 8, -13., "preserved")])
FX = {
    "tft": TFT,
    "forsaken": dict(pre="treble=g=3.5:f=4000", copies=[(-5, 6, -8., "shifted")], rt=1.7, wet=.075, low=1.5),
    "lich": dict(rt=1.5, wet=.20, swell=.22, swell_rt=.5, low=1.5, taps=[(32.7, .4), (45.5, -.4), (66.0, .3)]),
    "dk": dict(copies=[(-2, 9, -9., "shifted")], rt=1.5, wet=.28, swell=.26, swell_rt=.6, low=1.0),
    "ghost": dict(copies=[(-2, 9, -15., "shifted"), (-5, 6, -13., "shifted")], rt=1.6, wet=.14, swell=.2, swell_rt=.5,
                  taps=[(21.1, .9), (56.0, .3)]),
    "memory": dict(rt=1.3, wet=.22, taps=[(35.6, -.5), (42.7, -.35), (73.8, .4), (95.0, 1.)]),
    "room": dict(rt=1.0, wet=.05),
    "goblin": dict(pre="rubberband=pitch=1.19:formant=shifted:pitchq=quality,equalizer=f=2600:t=q:w=1:g=3"),
    "big": dict(pre="rubberband=pitch=0.80:formant=shifted:pitchq=quality,bass=g=4:f=110", rt=.35, wet=.2),
    "demon": dict(pre="rubberband=pitch=0.88:formant=shifted:pitchq=quality,bass=g=3:f=110,aecho=0.9:0.5:23|37:0.22|0.14"),
    "lord": dict(pre="rubberband=pitch=0.84:formant=shifted:pitchq=quality,bass=g=3:f=110",
                 copies=[(-12, 5, -9., "shifted")], rt=.5, wet=.12, taps=[(100., 1.2)]),
}


def dec(f, af=None):
    c = ["ffmpeg", "-v", "error", "-i", f, "-ac", "1"] + (["-af", af] if af else []) + ["-ar", str(SR), "-f", "f32le", "-"]
    return np.frombuffer(subprocess.run(c, capture_output=True, check=True).stdout, np.float32).astype(float)


def lufs(x):
    p = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af", "ebur128", "-f",
                        "null", "-"], input=x.astype(np.float32).tobytes(), capture_output=True)
    return float(p.stderr.decode(errors="replace").rsplit("I:", 1)[1].split("LUFS")[0])


def noise_ir(rt, start=0, seed=7):
    n = int(rt * 1.2 * SR)
    r = np.random.default_rng(seed).standard_normal(n) * 10 ** (-3 * np.arange(n) / SR / rt)
    r = sosfilt(butter(1, [180, 5200], "band", fs=SR, output="sos"), r)
    return np.r_[np.zeros(start), r / np.sqrt((r ** 2).sum())]


def run(src, effect, level=-15):
    """The voice with the effect, mono 44.1 kHz. All gains are fixed: every line of a character gets the same effect."""
    p = FX[effect] if isinstance(effect, str) else effect
    pre = "aresample=44100,aformat=channel_layouts=mono" + ("," + p["pre"] if p.get("pre") else "")
    x = dec(src, pre)
    # trim the silence ElevenLabs leaves at both ends, then pad: the swell needs room before the first word
    a = np.where(np.abs(x) > .02 * np.abs(x).max())[0]
    s0, s1 = max(a[0] - 200, 0), min(a[-1] + 800, len(x))
    pad, tail = int((.45 if p.get("swell") else .02) * SR), int((min(1.1, p["rt"]) if p.get("rt") else .1) * SR)

    def place(y):
        return np.r_[np.zeros(pad), np.r_[y, np.zeros(max(0, s1 - len(y)))][s0:s1], np.zeros(tail)]
    v = place(x)
    for semitones, ms, db, formant in p.get("copies", ()):
        y = place(dec(src, pre + ",rubberband=pitch=%.6f:formant=%s:pitchq=quality" % (2 ** (semitones / 12), formant)))
        k = int(ms * SR / 1000)
        v = v + 10 ** (db / 20) * np.r_[np.zeros(k), y[:-k]]
    o = v.copy()
    if p.get("rt"):
        wet = fftconvolve(v, noise_ir(p["rt"], int(.012 * SR)))[:len(v)] * .9
        if p.get("taps"):
            t = np.zeros(int(.11 * SR))
            for ms, g in p["taps"]:
                t[int(ms * SR / 1000)] += g * .35
            wet += fftconvolve(v, t)[:len(v)]
        o += p["wet"] * wet
    if p.get("swell"):
        o += p["swell"] * fftconvolve(v[::-1], noise_ir(p["swell_rt"], 0, 11))[:len(v)][::-1]
    if p.get("low"):
        o += (10 ** (p["low"] / 20) - 1) * sosfilt(butter(1, 260, "low", fs=SR, output="sos"), o)
    if p.get("rt"):                                   # no click where the file stops
        n = int(.15 * SR)
        o[-n:] *= np.linspace(1, 0, n)
    return o * 10 ** ((level - lufs(o)) / 20)


def save(o, dst, rate="192k"):
    c = {"mp3": ["-c:a", "libmp3lame", "-b:a", rate], "ogg": ["-c:a", "libvorbis", "-q:a", "6"], "wav": []}[dst.rsplit(".", 1)[1]]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-af",
                    "alimiter=limit=0.84:level=0"] + c + [dst], input=o.astype(np.float32).tobytes(), check=True)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 4 or sys.argv[3] not in FX:
        sys.exit(__doc__ + "\neffects: " + ", ".join(FX))
    save(run(sys.argv[1], sys.argv[3]), sys.argv[2])
