"""Builds a campaign file (.w3n) from the maps, the texts and the voices. A few seconds.

    python tools/fk/build.py main                  # test build: chat commands "go", log of the saves
    python tools/fk/build.py main --release        # for the players: without both, other name and description
    python tools/fk/build.py prologue

Result: <work>/builds/<file name of the campaign>, with a .log next to it. Then: check.py, install.py.

Every patch counts what it found. If a number is not the one of the last good build (expected.json), the build says so: a patch
that no longer finds its place would otherwise only show in the game. When the new numbers are right: --accept.

    --maps UndeadRE01 ...   only these maps       --out FILE      another place (its name is also the folder of the saves)
    --no-voice              English voices only   --version V     data of another version of the game (default: config.json)
    --no-cache              pack every map again  --jobs N        maps at the same time (default: half of the processor's threads)

All patches run on all maps every time, several maps at once. Only the packing is spared: a map whose files are all, byte for byte, those
of an earlier build is taken from <work>/cache/maps/. That folder can be deleted at any time; the result is the same with and without it.
"""
import argparse, concurrent.futures, glob, hashlib, os, sys, time, zlib

import common
import campaign_file, mpq_build, patch_loading, patch_outro, patch_title, patches

CACHE, KEEP = common.work("cache", "maps"), 4               # packed maps; how many states of one map are kept


def fingerprint(title, members):
    """Everything the packed map depends on: its name, its files, the packer, zlib."""
    h = hashlib.blake2b(digest_size=16)
    for part in (title, open(mpq_build.__file__, "rb").read(), zlib.ZLIB_RUNTIME_VERSION):
        h.update(b"%d\0" % len(part) + (part if isinstance(part, bytes) else part.encode("utf-8")))
    for name, data in members:
        h.update(b"%s\0%d\0" % (name.encode("utf-8"), len(data)))
        h.update(data)
    return h.hexdigest()


def packed(path):
    """A map from the cache, or None if it is not there or was damaged on the disk (its own checksum stands before it)."""
    data = open(path, "rb").read() if os.path.exists(path) else b""
    return data[16:] if data and hashlib.blake2b(data[16:], digest_size=16).digest() == data[:16] else None


def one_map(m, b, cache=True):
    """(file with the packed map, {patch: counts}, was it in the cache?)"""
    put, rep = patches.map_files(m, b)
    members = mpq_build.collect(b.source.files(m), drop=["war3map.luac"], put=put)
    title = patch_title.title(m, b.campaign)
    path = os.path.join(CACHE, "%s-%s.w3x" % (m, fingerprint(title, members)))
    known = cache and packed(path) is not None
    if known:
        os.utime(path)
    else:
        data = mpq_build.build(members, title)
        os.makedirs(CACHE, exist_ok=True)
        with open("%s.%d" % (path, os.getpid()), "wb") as f:     # under another name first: a build that was stopped leaves no half map
            f.write(hashlib.blake2b(data, digest_size=16).digest() + data)
        os.replace(f.name, path)
        old = sorted(glob.glob(os.path.join(CACHE, m + "-*.w3x")), key=os.path.getmtime, reverse=True)
        for p in old[KEEP:]:
            os.remove(p)
    return path, rep, known


def build(campaign, b, release=False, cache=True, jobs=None):
    """(bytes of the .w3n, {map: {patch: counts}}, lines for the log)"""
    members, reports, log = [], {}, []
    with concurrent.futures.ProcessPoolExecutor(min(len(b.maps), jobs or max(1, (os.cpu_count() or 4) // 2))) as pool:
        for m, f in [(m, pool.submit(one_map, m, b, cache)) for m in b.maps]:
            path, rep, known = f.result()
            data = packed(path)
            members.append((m + ".w3x", data))
            reports[m] = rep
            log.append("%-20s %9d bytes  %s%s" % (m, len(data), rep, "  (packed before)" if known else ""))
    text = lambda k: campaign.get(k if release or "test_" + k not in campaign else "test_" + k)
    read = lambda k: open(common.work(campaign[k]), "rb").read()
    w3f, wts = campaign_file.campaign_files(b.maps, text("name"), campaign["menu"], "\n".join(text("description") or []), video=True, preview=True)
    race, suffix = campaign_file.menu_race(b.maps)
    members += [(campaign_file.PREVIEW % suffix, read("preview")), ("war3campaign.w3f", w3f), ("war3campaign.wts", wts),
                (campaign_file.MENU_VIDEO % race.lower(), read("menu_video"))]
    if b.loading:
        members += patch_loading.campaign_loading_textures(b.maps, b.loading)
    members += patch_outro.campaign_members(b)
    # a .w3n is a bare MPQ (no HM3W map header); embedded maps stored uncompressed, as the World Editor does
    return mpq_build.build(members, text("name"), raw=[m + ".w3x" for m in b.maps])[512:], reports, log


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--release", action="store_true")
    ap.add_argument("--accept", action="store_true", help="take the numbers of this build as the right ones")
    ap.add_argument("--maps", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--no-voice", action="store_true")
    ap.add_argument("--version")
    ap.add_argument("--no-cache", action="store_true")
    ap.add_argument("--jobs", type=int)
    a = ap.parse_args()
    camp, t = common.campaign(a.campaign), time.time()
    out = a.out or common.work("builds", camp["file"])
    test = not a.release
    b = patches.Build(camp, a.version, a.maps, os.path.basename(out), go=test, log_saves=test, voice=not a.no_voice)
    if b.source.ready(b.maps):
        sys.exit("not unpacked or not decrypted: %s (docs/FK_MAIN_REFERENCE.md section 2)" % ", ".join(b.source.ready(b.maps)))
    data, reports, log = build(camp, b, a.release, not a.no_cache, a.jobs)
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    try:
        open(out, "wb").write(data)
    except PermissionError:
        sys.exit("cannot write %s: is the game running?" % out)
    open(out + ".log", "w", encoding="utf-8").write("\n".join(log) + "\n")

    expected, n = common.read_json(patches.EXPECTED, {}), 0
    for m, rep in reports.items():
        left_out = ({"voice", "films", "outro"} if a.no_voice else set()) | (set() if test else {"go"})
        for line in patches.differences(m, rep, expected.get(m, {}), (set(rep) | set(expected.get(m, {}))) - left_out):
            print("  %s: %s" % (m, line))
            n += 1
    if a.accept:
        for m in reports:
            reports[m]["names"] = patches.missing(m, b)
        expected.update(reports)
        common.write_json(patches.EXPECTED, expected)
        print("expected.json: %d maps written" % len(reports))
    print("%s: %d maps (%d packed anew), %d bytes, %.1f s, %s" % (out, len(b.maps), sum("(packed before)" not in x for x in log), len(data), time.time() - t,
                                                 "all patches as expected" if not n else "%d NUMBERS DIFFER from the last good build" % n))
    return bool(n) and not a.accept


if __name__ == "__main__":
    sys.exit(main())
