"""Splits a sound track into the voices and the rest (music, effects) with Demucs, on this computer. 95 s of sound take three minutes.

    <work>/tools/stems/venv/Scripts/python tools/fk/split_voice.py <in.wav, 44.1 kHz> <voices.wav> [<rest.wav>]

It needs an environment of its own (a gigabyte), once:
    python -m venv <work>/tools/stems/venv
    <work>/tools/stems/venv/Scripts/pip install torch --index-url https://download.pytorch.org/whl/cpu
    <work>/tools/stems/venv/Scripts/pip install demucs soundfile

film_sound.py calls it when the closing film was changed by Blizzard. The same input gives the same output.
"""
import os, random, sys


def main(src, voices, rest=None):
    import soundfile, torch
    from demucs.apply import apply_model
    from demucs.pretrained import get_model
    random.seed(0), torch.manual_seed(0), torch.set_num_threads(int(os.environ.get("SPLIT_THREADS", 6)))
    x, rate = soundfile.read(src, dtype="float32", always_2d=True)
    model = get_model("htdemucs_ft")
    model.eval()
    if rate != model.samplerate:
        sys.exit("%d Hz, the model wants %d" % (rate, model.samplerate))
    w = torch.from_numpy(x.T.copy())
    mean, std = w.mean(0).mean(), w.mean(0).std()
    with torch.no_grad():
        parts = apply_model(model, ((w - mean) / std)[None], shifts=1, split=True, overlap=0.25)[0] * std + mean
    v = parts[model.sources.index("vocals")]
    soundfile.write(voices, v.T.numpy(), rate, subtype="FLOAT")
    if rest:
        soundfile.write(rest, (w - v).T.numpy(), rate, subtype="FLOAT")
    print("%.1f s" % (w.shape[1] / rate))


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
