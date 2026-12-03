"""Replace one file inside a local Warcraft III CASC install in place, with a byte-exact backup to undo it.

    python tools/casc_patch.py <install> put "<root path>" <new file> --backup <dir> [--pad-webm]
    python tools/casc_patch.py <install> restore <backup dir>/<name>.json
    python tools/casc_patch.py <install> show "<root path>"

Method (the one proven on StarCraft: Remastered, docs/KNOWLEDGE.md 7.1): find the file's block in data.NNN through
root -> encoding -> .idx, keep the 30-byte block header, the .idx, encoding and root untouched, and write a new BLTE
blob into the same block. The read path checks each BLTE chunk's MD5 (rebuilt here) but not the content hash, so the
new blob only has to fit in the old block; the rest of the block is zero-filled (BLTE ends by its chunk table).
The content keeps the original's decompressed size: a shorter file is padded, and only formats that allow padding are
accepted (--pad-webm: a WebM gets an EBML Void element at the end, which players skip).
Battle.net "Scan and Repair" (or an update) puts the original back; start the game without Battle.net to test.
The game must be closed and the Battle.net agent idle (it may hold the data files).
"""
import argparse, hashlib, json, os, struct, sys, time, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from casc import Casc, blte  # noqa: E402


def locate(c, path):
    ck = c.root()[path]
    ek = c.c2e[bytes.fromhex(ck)]
    arc, off, size = c.idx[ek[:9]]
    return ck, ek, os.path.join(c.data, "data", "data.%03d" % arc), off, size


def read_block(fn, off, size):
    with open(fn, "rb") as f:
        f.seek(off)
        return f.read(size)


def ebml_void(n):
    """An EBML Void element of exactly n bytes (n >= 9): ID 0xEC, 8-byte size, zeros."""
    if n < 9:
        raise SystemExit("need at least 9 bytes for a Void element, have %d" % n)
    return b"\xec" + bytes([0x01]) + (n - 9).to_bytes(7, "big") + b"\0" * (n - 9)


def make_blte(chunks):
    """chunks: [(mode byte, payload)] -> BLTE blob with a chunk table (per-chunk MD5 over mode + payload)."""
    enc = []
    for mode, raw in chunks:
        data = mode + (zlib.compress(raw, 9) if mode == b"Z" else raw)
        enc.append((data, len(raw)))
    hs = 12 + 24 * len(enc)
    out = [b"BLTE", struct.pack(">I", hs), b"\x0f", len(enc).to_bytes(3, "big")]
    for data, raw_len in enc:
        out.append(struct.pack(">II", len(data), raw_len) + hashlib.md5(data).digest())
    out += [d for d, _ in enc]
    return b"".join(out)


def fit_text(new, size):
    """JSON/XML text of exactly `size` bytes: pad with trailing spaces, or drop indentation spaces (whitespace between
    tokens means nothing in either format) until it fits."""
    if len(new) <= size:
        return new + b" " * (size - len(new))
    lines, cut = new.split(b"\n"), len(new) - size
    for i, ln in enumerate(lines):
        if cut == 0:
            break
        lead = len(ln) - len(ln.lstrip(b" "))
        take = min(lead - 1 if lead > 1 else 0, cut)
        lines[i] = ln[take:]
        cut -= take
    if cut:
        raise SystemExit("cannot shorten the text by indentation alone")
    return b"\n".join(lines)


def put(c, path, new_file, backup, pad_webm, pad_text=False):
    ck, ek, fn, off, size = locate(c, path)
    block = read_block(fn, off, size)
    old = blte(block[30:])
    new = open(new_file, "rb").read()
    if pad_text:
        new = fit_text(new, len(old))
    if len(new) > len(old):
        raise SystemExit("new file %d bytes > original %d: re-encode it smaller" % (len(new), len(old)))
    chunks = [(b"Z" if pad_text else b"N", new)]
    if len(new) < len(old):
        if not pad_webm:
            raise SystemExit("new file is shorter (%d < %d); padding is only supported for WebM (--pad-webm)"
                             % (len(new), len(old)))
        chunks.append((b"Z", ebml_void(len(old) - len(new))))
    blob = make_blte(chunks)
    room = size - 30
    if len(blob) > room:
        raise SystemExit("new BLTE %d bytes > block room %d" % (len(blob), room))
    if blte(blob) != new + (ebml_void(len(old) - len(new)) if len(new) < len(old) else b""):
        raise SystemExit("BLTE self-check failed")
    os.makedirs(backup, exist_ok=True)
    name = path.replace(":", "_").replace("/", "_")
    meta = {"path": path, "ckey": ck, "ekey": ek.hex(), "data_file": os.path.basename(fn), "offset": off,
            "size": size, "sha1": hashlib.sha1(block).hexdigest(), "replaced_with": os.path.abspath(new_file),
            "time": time.strftime("%Y-%m-%d %H:%M:%S")}
    bin_path = os.path.join(backup, name + ".bin")
    if not os.path.exists(bin_path):                   # never overwrite the first (original) backup
        open(bin_path, "wb").write(block)
        json.dump(meta, open(os.path.join(backup, name + ".json"), "w"), indent=1)
    with open(fn, "r+b") as f:
        f.seek(off + 30)
        f.write(blob + b"\0" * (room - len(blob)))
    back = Casc(c.install).get(path)
    ok = back[:len(new)] == new and len(back) == len(old)
    print("%s: wrote %d-byte BLTE into %s @%d (room %d); read back %s; backup %s"
          % (path, len(blob), os.path.basename(fn), off, room, "OK" if ok else "MISMATCH", bin_path))
    if not ok:
        raise SystemExit("read-back mismatch: restore with  restore %s" % bin_path.replace(".bin", ".json"))


def restore(c, meta_path):
    meta = json.load(open(meta_path))
    block = open(meta_path[:-5] + ".bin", "rb").read()
    if hashlib.sha1(block).hexdigest() != meta["sha1"] or len(block) != meta["size"]:
        raise SystemExit("backup damaged")
    ck, ek, fn, off, size = locate(c, meta["path"])
    if (os.path.basename(fn), off, size) != (meta["data_file"], meta["offset"], meta["size"]):
        # Reforged re-downloads a block that fails its check and moves the file elsewhere: the patched block is
        # orphaned. Put the original bytes back there only if it still holds our patch (nothing reused the space).
        fn = os.path.join(os.path.dirname(fn), meta["data_file"])
        off, size = meta["offset"], meta["size"]
        cur = read_block(fn, off, size)
        try:
            ours = cur[:30] == block[:30] and blte(cur[30:])[:len(open(meta["replaced_with"], "rb").read())] == \
                open(meta["replaced_with"], "rb").read()
        except Exception:
            ours = False
        if not ours:
            raise SystemExit("the file moved (%s) and its old block no longer holds the patch; nothing written"
                             % meta["path"])
        print("the game moved the file to a re-downloaded copy; restoring the orphaned old block")
    with open(fn, "r+b") as f:
        f.seek(off)
        f.write(block)
    print("%s restored (%s)" % (meta["path"], "OK" if read_block(fn, off, size) == block else "MISMATCH"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("install")
    ap.add_argument("cmd", choices=["put", "restore", "show"])
    ap.add_argument("a")
    ap.add_argument("b", nargs="?")
    ap.add_argument("--backup")
    ap.add_argument("--pad-webm", action="store_true")
    ap.add_argument("--pad-text", action="store_true", help="JSON/XML: keep the size with whitespace")
    a = ap.parse_args()
    c = Casc(a.install)
    if a.cmd == "show":
        ck, ek, fn, off, size = locate(c, a.a)
        print("ckey %s ekey %s %s @%d block %d content %d" % (ck, ek.hex(), os.path.basename(fn), off, size,
                                                             len(blte(read_block(fn, off, size)[30:]))))
    elif a.cmd == "put":
        if not a.b or not a.backup:
            raise SystemExit("put needs <new file> and --backup <dir>")
        put(c, a.a, a.b, a.backup, a.pad_webm, a.pad_text)
    else:
        restore(c, a.a)


if __name__ == "__main__":
    main()
