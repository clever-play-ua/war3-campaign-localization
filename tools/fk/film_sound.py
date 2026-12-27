"""The sound of the closing film: taking the English voice out of its track, mixing ours in. Used by voice_outro.py.

split(): <track>.ogg -> <track>_voice.flac (the English voice alone) and <track>_voice.txt (checksum of the track it was taken from). Kept,
because it takes minutes and another environment (split_voice.py).

mix(): in voice mode 2 loudness alone does not tell whether our voice is understood. That is decided between 1 and 4 kHz, also the best range
of a phone. The banshee's effect makes Sylvanas dull there: 14 dB louder than the English voice at 35 %, but in that range only 1 dB, and the
user heard almost only English. So margins() measures both, and while our line is spoken the English voice and the music go down as far as
that very line needs it. Chosen by the user by ear on 27 December 2026: English 49 % (35 was too little then), 6 and 5 dB above it.

This is for the closing film only. The model cinematics (patch_films.py) and the single lines (voice_mix.py) have the balance that the user
approved in the game: English at 35 %, ours at -15 LUFS. Do not change them along with the film.
"""
import os, re, subprocess, tempfile

import numpy as np

import common, voice_mix

RATE = 48000
# While our line is spoken it has to be so many dB above the English voice (all of it, and 1-4 kHz) and above the music (300-5000 Hz)
OVER_ENGLISH, OVER_ENGLISH_CLEAR, OVER_MUSIC = 6.0, 5.0, 9.0
FILM_ENGLISH = .49                                                    # the English voice in voice mode 2
MUSIC_DOWN, ENGLISH_DOWN, LINE_UP = 12.0, 9.0, 3.0                    # at most
RULES = "2 %g %s" % (FILM_ENGLISH, (OVER_ENGLISH, OVER_ENGLISH_CLEAR, OVER_MUSIC, MUSIC_DOWN, ENGLISH_DOWN, LINE_UP))      # other rules: the film anew. mix() changed: count up


def read(path, channels=2, rate=RATE):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-f", "f32le", "-ac", str(channels), "-ar", str(rate), "-"], capture_output=True, check=True).stdout
    return np.frombuffer(raw, np.float32).astype(float).reshape(-1, channels)


def write(x, path, *codec):
    """x: samples x channels. Another name first, so a broken run leaves no half file; bitexact: the same sound gives the same file."""
    tmp = path + ".tmp" + os.path.splitext(path)[1]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(RATE), "-ac", str(x.shape[1]), "-i", "-", *codec, "-fflags", "+bitexact", tmp],
                   input=x.astype(np.float32).tobytes(), check=True)
    os.replace(tmp, path)


def loudness(x):
    out = subprocess.run(["ffmpeg", "-hide_banner", "-f", "f32le", "-ar", str(RATE), "-ac", str(x.shape[1]), "-i", "-", "-af", "ebur128", "-f", "null", "-"],
                         input=x.astype(np.float32).tobytes(), capture_output=True).stderr.decode(errors="replace")
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", out)[-1])


def voice_files(track):
    return os.path.splitext(track)[0] + "_voice.flac", os.path.splitext(track)[0] + "_voice.txt"


def is_split(track):
    out, state = voice_files(track)
    return os.path.exists(out) and os.path.exists(state) and open(state).read().strip() == voice_mix.md5(track)


def split(track, threads=6):
    """Takes the English voice out of a track, if that was not done with this very track."""
    out, state = voice_files(track)
    if is_split(track):
        return out
    python = common.work("tools", "stems", "venv", "Scripts", "python.exe")
    if not os.path.exists(python):
        raise OSError("%s is new, and there is no %s to take the voice out of it: see split_voice.py" % (os.path.basename(track), python))
    with tempfile.TemporaryDirectory() as d:
        a, b = os.path.join(d, "in.wav"), os.path.join(d, "voice.wav")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", track, "-ar", "44100", "-ac", "2", "-c:a", "pcm_f32le", a], check=True)
        print("taking the voice out of %s, some minutes ..." % os.path.basename(track), flush=True)
        subprocess.run([python, os.path.join(common.HERE, "split_voice.py"), a, b], check=True, stdout=subprocess.DEVNULL,
                       env=dict(os.environ, SPLIT_THREADS=str(threads)))
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", b, "-c:a", "flac", "-sample_fmt", "s32", out], check=True)
    open(state, "w").write(voice_mix.md5(track))
    return out


def english(track):
    """The English voice alone, as long as the track: (track, voice), samples x 2."""
    x, v = read(track), read(split(track))
    return x, np.r_[v, np.zeros((max(0, len(x) - len(v)), 2))][:len(x)]


def level(x, lo=None, hi=None, rate=RATE):
    """dB of the loud parts (pauses do not count) of a sound, or of a band of it, as one loudspeaker gives it."""
    x = x.mean(1)
    if lo:
        f = np.fft.rfft(x)
        q = np.fft.rfftfreq(len(x), 1 / rate)
        f[(q < lo) | (q > hi)] = 0
        x = np.fft.irfft(f, len(x))
    h = rate // 20
    m = np.array([(x[k:k + h] ** 2).mean() for k in range(0, max(1, len(x) - h), h)])
    return 10 * np.log10(m[m >= m.max() * 10 ** -2.5].mean() + 1e-12)


def spoken(y):
    """(first, last) sample of the words in a line, without the echo that dies away."""
    w = np.where(np.abs(y) > .05 * np.abs(y).max())[0]
    return w[0], w[-1]


def above(ours, voice, rate=RATE):
    """dB of our line above the English voice: (all, 1-4 kHz)."""
    return level(ours, rate=rate) - level(voice, rate=rate), level(ours, 1000, 4000, rate) - level(voice, 1000, 4000, rate)


def english_down(both, clear):
    """dB by which the English voice has to go down while our line is spoken (0 or less)."""
    return -min(ENGLISH_DOWN, max(0.0, OVER_ENGLISH - both, OVER_ENGLISH_CLEAR - clear))


def margins(voice, music, ours):
    """dB of our line above the English voice (all, 1-4 kHz) and above the music (300-5000 Hz)."""
    return above(ours, voice) + (level(ours, 300, 5000) - level(music, 300, 5000),)


def curve(n, spans, rate=RATE, ramp=(.15, .4)):
    """dB for every sample: 0, and in each span (first, last, dB) its value, with a ramp before and after it. The lowest one counts."""
    out = np.zeros(n)
    for a, b, db in spans:
        i, j = max(0, a - int(ramp[0] * rate)), min(n, b + int(ramp[1] * rate))
        out[i:j] = np.minimum(out[i:j], np.interp(np.arange(i, j), [a - ramp[0] * rate, a, b, b + ramp[1] * rate], [0, db, db, 0]))
    return out[:, None]


def mix(track, voice, zones, lines, keep):
    """The sound of a film with our lines: (samples x 2, [(name, start, end, margins, dB of music, English, our line)]).

    zones  [(from, to)] seconds in which somebody speaks English; outside of them the track is left as it is
    lines  [(name, first sample, mono samples)], as loud as they shall be
    keep   how much of the English voice stays: FILM_ENGLISH in voice mode 2, 0 in mode 3"""
    n = max([len(track)] + [k + len(y) for _, k, y in lines])
    track, voice = (np.r_[x, np.zeros((n - len(x), 2))] for x in (track, voice))
    here = np.zeros(n)
    for a, b in zones:
        i, j = max(0, int((a - .25) * RATE)), min(n, int((b + .5) * RATE))
        here[i:j] = np.maximum(here[i:j], np.interp(np.arange(i, j), [(a - .25) * RATE, a * RATE, b * RATE, (b + .5) * RATE], [0, 1, 1, 0]))
    voice = voice * here[:, None]
    music, english, ours, report, down = track - voice, keep * voice, np.zeros((n, 2)), [], ([], [])
    for name, k, y in lines:
        a, b = (k + int(x) for x in spoken(y))
        one = lambda x: x[a:b]
        both, clear, over = margins(one(english), one(music), y[a - k:b - k, None])
        e = english_down(both, clear) if keep else 0.0
        m = -min(MUSIC_DOWN, max(0.0, OVER_MUSIC - over))
        up = min(LINE_UP, max(0.0, OVER_MUSIC - over + m))
        down[0].append((a, b, m)), down[1].append((a, b, e))
        ours[k:k + len(y)] += 10 ** (up / 20) * y[:, None]
        report.append((name, a, b, m, e, up))
    music, english = music * 10 ** (curve(n, down[0]) / 20), english * 10 ** (curve(n, down[1]) / 20)
    out = [(name, a / RATE, b / RATE, margins(english[a:b] + 1e-9, music[a:b], ours[a:b]), m, e, up) for name, a, b, m, e, up in report]
    return music + english + ours, out


def show(report, keep):
    """The report of mix() as lines of text; the last value says whether every line has what it needs."""
    rows, good = [], True
    for name, a, b, (both, clear, over), m, e, up in report:
        ok = over > OVER_MUSIC - 3.5 and (not keep or (both > OVER_ENGLISH - 1 and clear > OVER_ENGLISH_CLEAR - 2.5))
        good &= ok
        rows.append("    %-26s %6.2f - %6.2f s  above music %5.1f dB%s   (music %.1f%s%s)%s" % (
            name, a, b, over, ", above English %5.1f, clear %5.1f" % (both, clear) if keep else "", m, ", English %.1f" % e if keep else "",
            ", line +%.1f" % up if up else "", "" if ok else "   TOO QUIET"))
    return "\n".join(rows), bool(good)


def save(x, path, rate=RATE, quality=6):
    """As stereo Vorbis; if the peaks do not fit, the whole sound gets quieter by up to 3 dB, the limiter takes the rest. Returns both in dB."""
    peak = 20 * np.log10(np.abs(x).max() + 1e-9)
    down = -min(3.0, max(0.0, peak + .5))
    write(x * 10 ** (down / 20), path, "-af", "alimiter=limit=0.95:level=false", "-ar", str(rate), "-c:a", "libvorbis", "-q:a", str(quality))
    return down, max(0.0, peak + down + .45)
