"""Custom local build of a Warcraft III Reforged CASC install: replace files the way the game itself resolves them, so
its read-time check passes (offline play; Battle.net puts the official build back on its next update or repair).

    python tools/casc_custom.py <install> build --backup <dir> "<path>=<file>" ["<path>=<file>" ...]
    python tools/casc_custom.py <install> restore --backup <dir>

How the game finds a file (checked on this install, 2026-12-03): build config vfs-root / vfs-N = TVFS tables; a TVFS
container-file entry is EKey(9) + encoded size(4 BE) + espec index(1) + content size(4 BE) + CKey(16); the EKey is looked
up in the .idx files (bucket = xor of the 9 key bytes, low ^ high nibble) -> data.NNN block (30-byte header + BLTE);
the BLTE must hash to its EKey (MD5 of the chunk-table header), each chunk to its MD5. A changed block is re-downloaded
(that is what undid tools/casc_patch.py). So here every changed file gets new, correct keys:
  1. new content -> CKey = MD5, BLTE with one chunk, EKey = MD5(BLTE header);
  2. its TVFS entry (same length) gets the new EKey/sizes/CKey; every TVFS that references a changed TVFS by EKey is
     updated the same way, up to vfs-root;
  3. all new blocks go into a NEW data file (next number), existing data files are not touched;
  4. one .idx entry per new EKey (the .idx keeps its length; header/entries hashes recomputed: tools/casc_formats.py);
  5. a new build config (old one with the changed vfs-* lines) named by its MD5, and .build.info points to it.
Backup: .build.info, the current .idx files, shmem; restore puts them back and deletes the files this script created.
The game and the Battle.net agent must be closed. Start the game offline, without Battle.net.
"""
import argparse, glob, hashlib, json, os, shutil, struct, sys, time, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from casc import Casc, blte  # noqa: E402
from casc_formats import block_header, bucket, build_idx, ekey_of, idx_entry, parse_idx  # noqa: E402


def make_blte(content, mode=b"N"):
    data = mode + (zlib.compress(content, 9) if mode == b"Z" else content)
    hdr = b"BLTE" + struct.pack(">I", 36) + b"\x0f" + (1).to_bytes(3, "big") + struct.pack(">II", len(data), len(content)) \
        + hashlib.md5(data).digest()
    return hdr + data


def cft_entry(ekey, esize, espec, csize, ckey):
    return ekey[:9] + struct.pack(">I", esize) + bytes([espec]) + struct.pack(">I", csize) + ckey


def current_idx(data_dir):
    best = {}
    for p in glob.glob(os.path.join(data_dir, "*.idx")):
        n = os.path.basename(p)
        if n[:2] not in best or n > best[n[:2]]:
            best[n[:2]] = n
    return {int(k, 16): v for k, v in best.items()}


def build(install, backup, pairs, dry=False):
    c = Casc(install)
    data_dir = os.path.join(c.data, "data")
    if os.path.exists(os.path.join(backup, "manifest.json")):
        raise SystemExit("a custom build is already installed (restore it first): %s" % backup)
    root = c.root()
    cfg_lines = open(os.path.join(c.data, "config", c.build_key[:2], c.build_key[2:4], c.build_key), encoding="utf8").read()

    # TVFS tables: name -> [ckey hex, ekey hex], content
    vfs = {k: v for k, v in c.cfg.items() if k.startswith("vfs-") and not k.endswith("-size") and len(v) == 2}
    tables = {}
    for name, (ck, ek) in vfs.items():
        if ek not in tables:
            d = c.read_ekey(bytes.fromhex(ek))
            assert hashlib.md5(d).hexdigest() == ck, name
            tables[ek] = {"names": [], "ckey": ck, "data": bytearray(d), "old": bytes(d)}
        tables[ek]["names"].append(name)

    new_blocks = []                                   # (ekey, blte bytes)
    pending = []                                      # (old cft entry bytes, new cft entry bytes, what)
    for path, fn in pairs:
        ck = bytes.fromhex(root[path])
        ek = c.c2e[ck]
        old_blte_size = c.idx[ek[:9]][2] - 30
        old_content = c.get(path)
        content = open(fn, "rb").read()
        b = make_blte(content)
        nek = ekey_of(b)
        new_blocks.append((nek, b))
        hits = [(e, t["data"].find(ek[:9] + struct.pack(">I", old_blte_size))) for e, t in tables.items()]
        hits = [(e, i) for e, i in hits if i >= 0]
        if len(hits) != 1:
            raise SystemExit("%s: its TVFS entry found %d times" % (path, len(hits)))
        e, i = hits[0]
        old = bytes(tables[e]["data"][i:i + 34])
        espec = old[13]
        if old != cft_entry(ek, old_blte_size, espec, len(old_content), ck):
            raise SystemExit("%s: TVFS entry layout differs: %s" % (path, old.hex()))
        tables[e]["data"][i:i + 34] = cft_entry(nek, len(b), espec, len(content), hashlib.md5(content).digest())
        print("%s: %d -> %d bytes, new ekey %s (TVFS %s)" % (path, len(old_content), len(content), nek.hex()[:16],
                                                            "/".join(tables[e]["names"])))

    # changed TVFS tables -> new keys, children before the tables that reference them (up to vfs-root)
    changed = {}                                      # old ekey hex -> (new ckey hex, new ekey hex, csize, esize)
    def refs(t, e):                                   # does table t reference table e (by its old ekey + size)?
        return bytes.fromhex(e)[:9] + struct.pack(">I", int(c.cfg[tables[e]["names"][0] + "-size"][1])) in t["data"]
    while True:
        dirty = [e for e, t in tables.items() if bytes(t["data"]) != t["old"] and e not in changed]
        if not dirty:
            break
        leaves = [e for e in dirty if not any(refs(tables[e], o) for o in dirty if o != e)]
        if not leaves:
            raise SystemExit("TVFS reference cycle")
        for e in leaves:
            t = tables[e]
            content = bytes(t["data"])
            b = make_blte(content, b"Z")
            nek = ekey_of(b)
            new_blocks.append((nek, b))
            changed[e] = (hashlib.md5(content).hexdigest(), nek.hex(), len(content), len(b))
            old_esize = int(c.cfg[t["names"][0] + "-size"][1])
            for t2 in tables.values():
                i = t2["data"].find(bytes.fromhex(e)[:9] + struct.pack(">I", old_esize))
                if i >= 0:
                    old = bytes(t2["data"][i:i + 34])
                    if old != cft_entry(bytes.fromhex(e), old_esize, old[13], len(t["old"]), bytes.fromhex(t["ckey"])):
                        raise SystemExit("TVFS reference layout differs in %s" % t2["names"])
                    t2["data"][i:i + 34] = cft_entry(nek, len(b), old[13], len(content), bytes.fromhex(changed[e][0]))
                    print("  %s references %s: updated" % ("/".join(t2["names"]), "/".join(t["names"])))
            print("TVFS %s: new ckey %s ekey %s" % ("/".join(t["names"]), changed[e][0][:16], changed[e][1][:16]))

    # new data file
    nums = sorted(int(os.path.basename(p)[5:]) for p in glob.glob(os.path.join(data_dir, "data.[0-9][0-9][0-9]")))
    arc = nums[-1] + 1
    data_path = os.path.join(data_dir, "data.%03d" % arc)
    if os.path.exists(data_path):
        raise SystemExit("%s exists" % data_path)
    blob, places = bytearray(), {}
    for ek, b in new_blocks:
        off = len(blob)
        blob += block_header(ek, 30 + len(b), ((arc << 30) | off) & 0xFFFFFFFF) + b
        places[ek] = (off, 30 + len(b))

    if dry:
        print("dry run: %d new blocks (%d bytes) would go to %s; TVFS changed: %s" % (
            len(new_blocks), len(blob), os.path.basename(data_path),
            ", ".join("/".join(tables[e]["names"]) for e in changed)))
        return
    # backup before writing anything
    os.makedirs(backup, exist_ok=True)
    idx_now = current_idx(data_dir)
    for n in list(idx_now.values()) + ["shmem"]:
        shutil.copy2(os.path.join(data_dir, n), os.path.join(backup, n))
    shutil.copy2(os.path.join(install, ".build.info"), os.path.join(backup, ".build.info"))

    # new build config
    out = []
    for ln in cfg_lines.split("\n"):
        k = ln.split(" = ")[0] if " = " in ln else None
        if k in vfs and vfs[k][1] in changed:
            nck, nek, cs, es = changed[vfs[k][1]]
            ln = "%s = %s %s" % (k, nck, nek)
        elif k and k.endswith("-size") and k[:-5] in vfs and vfs[k[:-5]][1] in changed:
            nck, nek, cs, es = changed[vfs[k[:-5]][1]]
            ln = "%s = %d %d" % (k, cs, es)
        out.append(ln)
    new_cfg = "\n".join(out).encode("utf8")
    new_key = hashlib.md5(new_cfg).hexdigest()
    cfg_path = os.path.join(c.data, "config", new_key[:2], new_key[2:4], new_key)
    manifest = {"time": time.strftime("%Y-%m-%d %H:%M:%S"), "old_build_key": c.build_key, "new_build_key": new_key,
                "created": [data_path, cfg_path], "idx": list(idx_now.values()), "replaced": dict(pairs)}

    # write: data file, idx, config, .build.info
    open(data_path, "wb").write(blob)
    by_bucket = {}
    for ek, (off, size) in places.items():
        by_bucket.setdefault(bucket(ek), []).append(idx_entry(ek, arc, off, size))
    for bkt, ents in by_bucket.items():
        p = os.path.join(data_dir, idx_now[bkt])
        ix = parse_idx(open(p, "rb").read())
        open(p, "wb").write(build_idx(ix, sorted(ix["entries"] + ents)))
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    open(cfg_path, "wb").write(new_cfg)
    bi = open(os.path.join(install, ".build.info"), encoding="utf8").read()
    open(os.path.join(install, ".build.info"), "w", encoding="utf8", newline="").write(bi.replace(c.build_key, new_key, 1))
    json.dump(manifest, open(os.path.join(backup, "manifest.json"), "w"), indent=1)

    # read back through the new build, the way the game resolves it
    c2 = Casc(install)
    assert c2.build_key == new_key
    for path, fn in pairs:
        want = open(fn, "rb").read()
        got = c2.read_ekey(ekey_of(make_blte(want)))
        print("read back %s through data.%03d: %s" % (path, arc, "OK" if got == want else "MISMATCH"))
    for e, (nck, nek, cs, es) in changed.items():
        got = c2.read_ekey(bytes.fromhex(nek))
        print("read back TVFS %s: %s" % (nek[:16], "OK" if hashlib.md5(got).hexdigest() == nck else "MISMATCH"))
    print("build key %s -> %s; backup in %s" % (c.build_key, new_key, backup))


def build_root(install, backup, pairs, dry=False, keep_key=False, cfg_only=False):
    """Builds without TVFS (StarCraft: Remastered): path -> plaintext root (path|ckey) -> encoding (ckey -> ekey) ->
    .idx. New content gets new keys; its root line keeps its length (new CKey hex); the encoding file gets the new
    CKey/EKey entries (tools/casc_formats.Encoding, pages keep their size); new root and encoding blocks follow."""
    from casc_formats import Encoding, blte_by_spec
    c = Casc(install)
    data_dir = os.path.join(c.data, "data")
    if not cfg_only and os.path.exists(os.path.join(backup, "manifest.json")):
        raise SystemExit("a custom build is already installed (restore it first): %s" % backup)
    cfg_text = open(os.path.join(c.data, "config", c.build_key[:2], c.build_key[2:4], c.build_key), encoding="utf8").read()
    root_ck = c.cfg["root"][0]
    root = bytearray(c.read_ckey(root_ck))
    enc_ck, enc_ek = c.cfg["encoding"][:2]
    E = Encoding(c.read_ekey(bytes.fromhex(enc_ek)))
    especs = E.d[22:22 + E.espec_size].split(b"\0")
    spec = lambda ek: especs[E.espec_of(ek)].decode()   # pack every block by its own ESpec, like Blizzard's encoder
    new_blocks, wanted = [], {}
    for path, fn in pairs:
        old_ck = bytes.fromhex(c.root()[path])
        content = open(fn, "rb").read()
        ck = hashlib.md5(content).digest()
        b = blte_by_spec(content, spec(c.c2e[old_ck]))
        ek = ekey_of(b)
        line_old = (path + "|").encode("utf8") + c.root()[path].encode("ascii")
        if root.count(line_old) != 1:
            raise SystemExit("%s: root line found %d times" % (path, root.count(line_old)))
        hexed = ck.hex().upper() if c.root()[path].isupper() else ck.hex()
        i = root.find(line_old)
        root[i:i + len(line_old)] = (path + "|").encode("utf8") + hexed.encode("ascii")
        E.add(ck, ek, len(content), E.espec_of(c.c2e[old_ck]), len(b))
        new_blocks.append((ek, b))
        wanted[path] = content
        print("%s: %d bytes, new ckey %s ekey %s" % (path, len(content), ck.hex()[:16], ek.hex()[:16]))
    root = bytes(root)
    rck = hashlib.md5(root).digest()
    rb = blte_by_spec(root, spec(c.c2e[bytes.fromhex(root_ck)]))
    rek = ekey_of(rb)
    E.add(rck, rek, len(root), E.espec_of(c.c2e[bytes.fromhex(root_ck)]), len(rb))
    new_blocks.append((rek, rb))
    enc = E.to_bytes()
    if E.check():
        raise SystemExit("encoding page check failed")
    eb = blte_by_spec(enc, E.tail.decode())          # the encoding file's own ESpec (it is read section by section)
    eek = ekey_of(eb)
    new_blocks.append((eek, eb))
    print("root: new ckey %s | encoding: %d -> %d bytes, new ckey %s ekey %s" % (
        rck.hex()[:16], int(c.cfg["encoding-size"][0]), len(enc), hashlib.md5(enc).hexdigest()[:16], eek.hex()[:16]))

    nums = sorted(int(os.path.basename(p)[5:]) for p in glob.glob(os.path.join(data_dir, "data.[0-9][0-9][0-9]")))
    arc = nums[-1] + 1
    data_path = os.path.join(data_dir, "data.%03d" % arc)
    blob, places = bytearray(), {}
    for ek, b in new_blocks:
        off = len(blob)
        blob += block_header(ek, 30 + len(b), ((arc << 30) | off) & 0xFFFFFFFF) + b
        places[ek] = (off, 30 + len(b))
    out = []
    for ln in cfg_text.split("\n"):
        k = ln.split(" = ")[0] if " = " in ln else None
        if k == "root":
            ln = "root = %s" % rck.hex()
        elif k == "encoding":
            ln = "encoding = %s %s" % (hashlib.md5(enc).hexdigest(), eek.hex())
        elif k == "encoding-size":
            ln = "encoding-size = %d %d" % (len(enc), len(eb))
        out.append(ln)
    new_cfg = "\n".join(out).encode("utf8")
    new_key = hashlib.md5(new_cfg).hexdigest()
    cfg_path = os.path.join(c.data, "config", new_key[:2], new_key[2:4], new_key)
    if keep_key:                                      # our config under the OFFICIAL name; .build.info untouched
        new_key = c.build_key
        cfg_path = os.path.join(c.data, "config", new_key[:2], new_key[2:4], new_key)
    if cfg_only:                                      # same inputs -> same bytes (blte_by_spec is deterministic)
        return new_cfg
    if dry:
        print("dry run: %d new blocks (%d bytes) -> %s; build key %s -> %s%s" % (
            len(new_blocks), len(blob), os.path.basename(data_path), c.build_key, new_key,
            " (config file overwritten in place)" if keep_key else ""))
        return
    if os.path.exists(data_path):
        raise SystemExit("%s exists" % data_path)
    os.makedirs(backup, exist_ok=True)
    idx_now = current_idx(data_dir)
    for n in list(idx_now.values()) + ["shmem"]:
        shutil.copy2(os.path.join(data_dir, n), os.path.join(backup, n))
    shutil.copy2(os.path.join(install, ".build.info"), os.path.join(backup, ".build.info"))
    if keep_key:
        shutil.copy2(cfg_path, os.path.join(backup, "config_" + c.build_key))
    open(data_path, "wb").write(blob)
    by_bucket = {}
    for ek, (off, size) in places.items():
        by_bucket.setdefault(bucket(ek), []).append(idx_entry(ek, arc, off, size))
    for bkt, ents in by_bucket.items():
        p = os.path.join(data_dir, idx_now[bkt])
        ix = parse_idx(open(p, "rb").read())
        open(p, "wb").write(build_idx(ix, sorted(ix["entries"] + ents)))
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    open(cfg_path, "wb").write(new_cfg)
    open(os.path.join(backup, "config_new"), "wb").write(new_cfg)   # for reapply-config
    if not keep_key:
        bi = open(os.path.join(install, ".build.info"), encoding="utf8").read()
        open(os.path.join(install, ".build.info"), "w", encoding="utf8", newline="").write(
            bi.replace(c.build_key, new_key, 1))
    json.dump({"time": time.strftime("%Y-%m-%d %H:%M:%S"), "old_build_key": c.build_key, "new_build_key": new_key,
               "created": [data_path] + ([] if keep_key else [cfg_path]), "idx": list(idx_now.values()),
               "config_overwritten": cfg_path if keep_key else None, "replaced": dict(pairs)},
              open(os.path.join(backup, "manifest.json"), "w"), indent=1)
    c2 = Casc(install)                                # the game's way: path -> root -> encoding -> idx -> block
    for path, content in wanted.items():
        print("read back %s by path: %s" % (path, "OK" if c2.get(path) == content else "MISMATCH"))
    print("build key %s -> %s; backup in %s" % (c.build_key, new_key, backup))


def restore(install, backup):
    m = json.load(open(os.path.join(backup, "manifest.json")))
    data_dir = os.path.join(install, "Data", "data")
    # the client reads the highest version of each bucket's .idx: drop versions written after the backup (they hold
    # our entries), or the restored files would be ignored
    kept = {n[:2]: n for n in m["idx"]}
    for p in glob.glob(os.path.join(data_dir, "*.idx")):
        n = os.path.basename(p)
        if n[:2] in kept and n > kept[n[:2]]:
            os.remove(p)
            print("removed newer index version %s" % n)
    for n in m["idx"] + ["shmem"]:
        shutil.copy2(os.path.join(backup, n), os.path.join(data_dir, n))
    shutil.copy2(os.path.join(backup, ".build.info"), os.path.join(install, ".build.info"))
    if m.get("config_overwritten"):                   # keep-build-key build: put the official config back
        shutil.copy2(os.path.join(backup, "config_" + m["old_build_key"]), m["config_overwritten"])
    for p in m["created"]:
        if os.path.exists(p):
            os.remove(p)
    os.rename(os.path.join(backup, "manifest.json"), os.path.join(backup, "manifest.restored.%d.json" % time.time()))
    print("restored build %s; removed %s" % (m["old_build_key"], ", ".join(os.path.basename(p) for p in m["created"])))


def reapply_config(install, backup, pairs):
    """keep-build-key builds: the Battle.net Agent checks the build config against its name (MD5) at start and
    silently downloads the official one again (seen 2026-12-03, SC:R). The new blocks and .idx entries stay, so only
    our config has to go back. Run after the Agent has done its start-up check, before pressing Play."""
    m = json.load(open(os.path.join(backup, "manifest.json")))
    if not m.get("config_overwritten"):
        raise SystemExit("not a --keep-build-key build")
    saved = os.path.join(backup, "config_new")
    if not os.path.exists(saved):                     # builds made before config_new was saved: recompute
        cfg = build_root(install, backup, pairs or list(m["replaced"].items()), cfg_only=True, keep_key=True)
        open(saved, "wb").write(cfg)
    cfg = open(saved, "rb").read()
    cur = open(m["config_overwritten"], "rb").read()
    print("config now: %s" % ("ours already" if cur == cfg else "official" if hashlib.md5(cur).hexdigest() ==
                              m["old_build_key"] else "unknown (md5 %s)" % hashlib.md5(cur).hexdigest()))
    open(m["config_overwritten"], "wb").write(cfg)
    c2 = Casc(install)
    for path, fn in m["replaced"].items():
        print("read back %s by path: %s" % (path, "OK" if c2.get(path) == open(fn, "rb").read() else "MISMATCH"))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("install")
    ap.add_argument("cmd", choices=["build", "restore", "reapply-config"])
    ap.add_argument("pairs", nargs="*")
    ap.add_argument("--backup", required=True)
    ap.add_argument("--dry", action="store_true")
    ap.add_argument("--keep-build-key", action="store_true",
                    help="root/encoding mode: write the new config under the official build key, leave .build.info")
    a = ap.parse_args()
    if a.cmd == "build":
        pairs = [tuple(p.split("=", 1)) for p in a.pairs]
        if any(k.startswith("vfs-") for k in Casc(a.install).cfg):
            build(a.install, a.backup, pairs, a.dry)
        else:
            build_root(a.install, a.backup, pairs, a.dry, a.keep_build_key)
    elif a.cmd == "reapply-config":
        reapply_config(a.install, a.backup, [tuple(p.split("=", 1)) for p in a.pairs])
    else:
        restore(a.install, a.backup)


if __name__ == "__main__":
    main()
