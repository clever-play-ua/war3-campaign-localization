"""Write-side CASC formats for a local Warcraft III Reforged install, each checked against the install itself
(`python tools/casc_formats.py <install> verify` must reproduce Blizzard's own bytes before anything is written).

Sources: CascLib (Ladislav Zezula) CascIndexFiles.cpp / CascReadFile.cpp for the .idx guarded blocks and the data-file
block header checksums; Bob Jenkins' lookup3 for hashlittle / hashlittle2.
"""
import hashlib, os, struct, sys, zlib

M = 0xFFFFFFFF


def _rot(x, k):
    return ((x << k) | (x >> (32 - k))) & M


def hashlittle2(data, pc=0, pb=0):
    """lookup3 hashlittle2 -> (c, b)."""
    length = len(data)
    a = b = c = (0xDEADBEEF + length + pc) & M
    c = (c + pb) & M
    k = 0
    while length > 12:
        a = (a + int.from_bytes(data[k:k + 4], "little")) & M
        b = (b + int.from_bytes(data[k + 4:k + 8], "little")) & M
        c = (c + int.from_bytes(data[k + 8:k + 12], "little")) & M
        a = (a - c) & M; a ^= _rot(c, 4); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 6); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 8); b = (b + a) & M
        a = (a - c) & M; a ^= _rot(c, 16); c = (c + b) & M
        b = (b - a) & M; b ^= _rot(a, 19); a = (a + c) & M
        c = (c - b) & M; c ^= _rot(b, 4); b = (b + a) & M
        length -= 12
        k += 12
    if length == 0:
        return c, b
    tail = data[k:k + length] + b"\0" * (12 - length)
    a = (a + int.from_bytes(tail[0:4], "little")) & M
    b = (b + int.from_bytes(tail[4:8], "little")) & M
    c = (c + int.from_bytes(tail[8:12], "little")) & M
    c ^= b; c = (c - _rot(b, 14)) & M
    a ^= c; a = (a - _rot(c, 11)) & M
    b ^= a; b = (b - _rot(a, 25)) & M
    c ^= b; c = (c - _rot(b, 16)) & M
    a ^= c; a = (a - _rot(c, 4)) & M
    b ^= a; b = (b - _rot(a, 14)) & M
    c ^= b; c = (c - _rot(b, 24)) & M
    return c, b


def hashlittle(data, initval=0):
    return hashlittle2(data, initval, 0)[0]


# ------------------------------------------------------------------ data.NNN block header (30 bytes before BLTE)
TABLE = [0x049396B8, 0x72A82A9B, 0xEE626CCA, 0x9917754F, 0x15DE40B1, 0xF5A8A9B6, 0x421EAC7E, 0xA9D55C9A,
         0x317FD40C, 0x04FAF80D, 0x3D6BE971, 0x52933CFD, 0x27F64B7D, 0xC6F5C11B, 0xD5757E3A, 0x6C388745]


def block_header(ekey, total_size, offset, flags=b"\0\0"):
    """30-byte header for a block of total_size bytes (header included) at offset in its data file."""
    h = bytearray(ekey[:9][::-1].rjust(16, b"\0") + struct.pack("<I", total_size) + flags)
    h += struct.pack("<I", hashlittle(bytes(h), 0x3D6BE971))
    v = (offset + 30) & M
    v = TABLE[v & 0x0F] ^ v
    enc = struct.pack("<I", v)
    hh = [0, 0, 0, 0]
    for i in range(26):
        hh[i & 3] ^= h[i]
    h += bytes(hh[(26 + j) & 3] ^ enc[(26 + j) & 3] for j in range(4))
    return bytes(h)


# ------------------------------------------------------------------ .idx files
def bucket(ekey):
    x = 0
    for b in ekey[:9]:
        x ^= b
    return (x & 0x0F) ^ (x >> 4)


def parse_idx(data):
    """-> dict(header_block, header, entries (list of 18-byte records), entries_pos, tail) for a V2 .idx."""
    hsize, hhash = struct.unpack_from("<II", data, 0)
    header = data[8:8 + hsize]
    pos = (8 + hsize + 15) & ~15
    esize, ehash = struct.unpack_from("<II", data, pos)
    ents = [data[pos + 8 + i:pos + 8 + i + 18] for i in range(0, esize, 18)]
    return {"hsize": hsize, "hhash": hhash, "header": header, "epos": pos, "esize": esize, "ehash": ehash,
            "entries": ents, "length": len(data)}


def entries_hash(ents):
    hi = lo = 0
    for e in ents:
        hi, lo = hashlittle2(e, hi, lo)
    return hi


def build_idx(old, ents):
    """New .idx bytes of the same length as `old` (parsed) with entries `ents` (sorted by key)."""
    out = bytearray(old["length"])
    struct.pack_into("<II", out, 0, old["hsize"], hashlittle(old["header"], 0))
    out[8:8 + old["hsize"]] = old["header"]
    pos = old["epos"]
    blob = b"".join(ents)
    if pos + 8 + len(blob) > len(out):
        raise SystemExit("idx full")
    struct.pack_into("<II", out, pos, len(blob), entries_hash(ents))
    out[pos + 8:pos + 8 + len(blob)] = blob
    return bytes(out)


def idx_entry(ekey, archive, offset, size):
    return ekey[:9] + ((archive << 30) | offset).to_bytes(5, "big") + struct.pack("<I", size)


# ------------------------------------------------------------------ BLTE
def blte_header_len(blob):
    hs = struct.unpack_from(">I", blob, 4)[0]
    return hs if hs else len(blob)


def blte_by_spec(content, spec):
    """BLTE following an ESpec the way Blizzard's encoder does: "b:{22=n,95=z,...,*=z}" (block sizes in bytes, K/M
    suffixes, "*" = the rest) or "b:64K*=z:6" (repeat 64 KiB blocks), modes n / z[:level]. Single "z"/"n" = one block."""
    import re
    def mode_of(m):
        return ("Z", int(m.split(":")[1]) if ":" in m else 9) if m.startswith("z") else ("N", None)
    def size_of(s):
        return int(s[:-1]) * {"K": 1024, "M": 1024 * 1024}[s[-1]] if s[-1] in "KM" else int(s)
    parts = []                                         # (size or None for rest, repeat?, mode)
    if spec.startswith("b:"):
        body = spec[2:]
        items = re.findall(r"([^,{}]+)=([^,{}]+)", body[1:-1]) if body.startswith("{") else [tuple(body.split("=", 1))]
        for size, m in items:
            if size == "*":
                parts.append((None, False, mode_of(m)))
            elif size.endswith("*"):
                parts.append((size_of(size[:-1]), True, mode_of(m)))
            else:
                parts.append((size_of(size), False, mode_of(m)))
    else:
        parts.append((None, False, mode_of(spec)))
    chunks, pos = [], 0
    for size, rep, (mode, level) in parts:
        while pos < len(content) or (not chunks and not content):
            n = len(content) - pos if size is None else min(size, len(content) - pos)
            raw = content[pos:pos + n]
            chunks.append((mode, raw, level))
            pos += n
            if not rep:
                break
    if pos != len(content):
        raise ValueError("spec %s does not cover %d bytes" % (spec, len(content)))
    enc = [(m.encode() + (zlib.compress(r, lv) if m == "Z" else r), len(r)) for m, r, lv in chunks]
    hs = 12 + 24 * len(enc)
    out = [b"BLTE", struct.pack(">I", hs), b"\x0f", len(enc).to_bytes(3, "big")]
    out += [struct.pack(">II", len(e), n) + hashlib.md5(e).digest() for e, n in enc]
    return b"".join(out + [e for e, _ in enc])


def ekey_of(blob):
    """EKey of a BLTE blob: MD5 of its header (chunk table) when it has one, else of the whole blob."""
    return hashlib.md5(blob[:blte_header_len(blob)]).digest()


# ------------------------------------------------------------------ encoding file
class Encoding:
    """ENCODING: header, ESpec strings, CKey page table + pages (entry: ekey count, 40-bit content size, CKey,
    EKeys), EKey page table + pages (entry: EKey, ESpec index 4 BE, 40-bit encoded size), own ESpec tail.
    Pages keep their size; add() inserts into the page whose key range holds the key and refreshes that page's
    first key and MD5. to_bytes() of an unchanged file is the original."""

    def __init__(self, d):
        assert d[:2] == b"EN" and d[2] == 1
        self.d = d
        self.ck_len, self.ek_len = d[3], d[4]
        self.cps = struct.unpack_from(">H", d, 5)[0] * 1024
        self.eps = struct.unpack_from(">H", d, 7)[0] * 1024
        self.cpc, self.epc = struct.unpack_from(">II", d, 9)
        self.espec_size = struct.unpack_from(">I", d, 18)[0]
        pos = 22 + self.espec_size
        self.c_index = [(d[pos + i * 32:pos + i * 32 + 16], d[pos + i * 32 + 16:pos + i * 32 + 32]) for i in range(self.cpc)]
        pos += self.cpc * 32
        self.c_pages = [bytearray(d[pos + i * self.cps:pos + (i + 1) * self.cps]) for i in range(self.cpc)]
        pos += self.cpc * self.cps
        self.e_index = [(d[pos + i * 32:pos + i * 32 + 16], d[pos + i * 32 + 16:pos + i * 32 + 32]) for i in range(self.epc)]
        pos += self.epc * 32
        self.e_pages = [bytearray(d[pos + i * self.eps:pos + (i + 1) * self.eps]) for i in range(self.epc)]
        pos += self.epc * self.eps
        self.tail = d[pos:]

    @staticmethod
    def c_entries(pg):
        out, o = [], 0
        while o + 22 <= len(pg) and pg[o]:
            n = pg[o]
            out.append(bytes(pg[o:o + 22 + 16 * n]))
            o += 22 + 16 * n
        return out, o

    @staticmethod
    def e_entries(pg):
        out, o = [], 0
        while o + 25 <= len(pg) and any(pg[o:o + 16]):
            out.append(bytes(pg[o:o + 25]))
            o += 25
        return out, o

    def espec_of(self, ekey):
        for pg in self.e_pages:
            for e in self.e_entries(pg)[0]:
                if e[:16] == ekey:
                    return struct.unpack_from(">I", e, 16)[0]
        raise KeyError(ekey.hex())

    def _insert(self, pages, index, key, entry, parse):
        i = max(0, sum(1 for first, _ in index if first <= key) - 1)
        ents, used = parse(pages[i])
        if any(e[16:32] == key if parse is self.c_entries else e[:16] == key for e in ents):
            raise SystemExit("key %s already in the encoding file" % key.hex())
        keyf = (lambda e: e[6:22]) if parse is self.c_entries else (lambda e: e[:16])
        ents.append(entry)
        ents.sort(key=keyf)
        end = b"\0" * 16 + b"\xff" * 4 + b"\0" * 5     # end marker after the last entry of the last EKey page
        while True:                                    # a full page hands its last entries to the next page
            size = len(pages[i])
            term = end if bytes(pages[i][used:used + 25]) == end else b""
            if any(pages[i][used + len(term):]):
                raise SystemExit("encoding page %d has unknown data after its entries" % i)
            spill = []
            while len(b"".join(ents)) + len(term) > size:
                spill.insert(0, ents.pop())
            pages[i][:] = (b"".join(ents) + term).ljust(size, b"\0")
            index[i] = (keyf(ents[0]), hashlib.md5(bytes(pages[i])).digest())
            if not spill:
                break
            i += 1
            if i >= len(pages):
                raise SystemExit("encoding: last page full")
            ents, used = parse(pages[i])
            ents = spill + ents

    def add(self, ckey, ekey, content_size, espec, encoded_size):
        self._insert(self.c_pages, self.c_index, ckey,
                     bytes([1]) + content_size.to_bytes(5, "big") + ckey + ekey, self.c_entries)
        self._insert(self.e_pages, self.e_index, ekey,
                     ekey + struct.pack(">I", espec) + encoded_size.to_bytes(5, "big"), self.e_entries)

    def to_bytes(self):
        head = self.d[:22 + self.espec_size]
        out = [head]
        out += [f + m for f, m in self.c_index]
        out += [bytes(p) for p in self.c_pages]
        out += [f + m for f, m in self.e_index]
        out += [bytes(p) for p in self.e_pages]
        out.append(self.tail)
        return b"".join(out)

    def check(self):
        """Page table MD5s and first keys of the file as it is."""
        bad = sum(1 for (f, m), p in zip(self.c_index, self.c_pages) if hashlib.md5(bytes(p)).digest() != m
                  or self.c_entries(p)[0][0][6:22] != f)
        bad += sum(1 for (f, m), p in zip(self.e_index, self.e_pages) if hashlib.md5(bytes(p)).digest() != m
                   or self.e_entries(p)[0][0][:16] != f)
        return bad


def verify(install):
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from casc import Casc
    import glob, random
    c = Casc(install)
    ok = True
    # 1. idx hashes + bucket of every entry
    best = {}
    for p in glob.glob(os.path.join(c.data, "data", "*.idx")):
        n = os.path.basename(p)
        if n[:2] not in best or n > best[n[:2]]:
            best[n[:2]] = n
    bad_bucket = 0
    for b, n in sorted(best.items()):
        raw = open(os.path.join(c.data, "data", n), "rb").read()
        ix = parse_idx(raw)
        hh = hashlittle(ix["header"], 0) == ix["hhash"]
        eh = entries_hash(ix["entries"]) == ix["ehash"]
        bad_bucket += sum(1 for e in ix["entries"] if bucket(e) != int(b, 16))
        rebuilt = build_idx(ix, ix["entries"]) == raw
        print("idx %s: header hash %s, entries hash %s, %d entries, rebuilt byte-identical %s"
              % (n, hh, eh, len(ix["entries"]), rebuilt))
        ok &= hh and eh and rebuilt
    print("entries in the wrong bucket:", bad_bucket)
    ok &= bad_bucket == 0
    # 2. block headers + ekeys of random blocks
    keys = random.Random(1).sample(list(c.idx.items()), 40)
    hdr_ok = ek_ok = 0
    for key, (arc, off, size) in keys:
        with open(os.path.join(c.data, "data", "data.%03d" % arc), "rb") as f:
            f.seek(off)
            blk = f.read(size)
        if block_header(key + b"\0" * 7, size, off, blk[20:22]) == blk[:30]:
            hdr_ok += 1
        if ekey_of(blk[30:])[:9] == key:
            ek_ok += 1
    print("block headers reproduced: %d/40, ekey = MD5(BLTE header): %d/40" % (hdr_ok, ek_ok))
    ok &= hdr_ok == 40 and ek_ok == 40
    print("ALL OK" if ok else "MISMATCH: do not write")
    return ok


if __name__ == "__main__" and sys.argv[2:] == ["verify"]:
    sys.exit(0 if verify(sys.argv[1]) else 1)
