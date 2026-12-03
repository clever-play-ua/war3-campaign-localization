"""Forsaken Kingdom: rebuild already built local maps with new strings, without decrypting anything again.

    python tools/fk_swap_wts.py <src_dir> [--maps HumanRE01 HumanRE02] [--install "F:/Games/Warcraft III/_retail_"]
                                [--out <dir>]

<src_dir> holds earlier fk_build.py results `<Map>_ukUA.w3x` (decompiled Lua already patched: local next-level paths,
test cache names). Keep a copy of them OUTSIDE the game folder (a backup), because the result overwrites the game copy.
For every map:
  * all members are taken from the old map as they are (war3map.lua and the rest),
  * every war3map.wts (English + 11 `_Locales`) is replaced by the Blizzard original from FK/<locale>/<campaign>/<map>/
    (byte-identical to the decrypted maps, so old test tags disappear),
  * FK/ukUA/.../dialogue_uk.json is written into all 12 files (fk_build.localized_wts; strings missing in a locale
    file are appended),
  * the map is packed again with mpq_build (plain MPQ, no signature).
Maps without a FK/ukUA translation are rejected: there is nothing to swap. The game must be closed (it locks the files).
"""
import argparse, glob, os, shutil, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fk_build, mpq_build, w3mpq  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def map_dir(locale, m):
    hits = [p for p in glob.glob(os.path.join(REPO, "FK", locale, "*", "*"))
            if os.path.isdir(p) and os.path.basename(p).split("_", 1)[1].startswith(m + "_")]
    if not hits:
        raise SystemExit("no FK/%s folder for %s" % (locale, m))
    return hits[0]


def swap(src_map, m, work):
    uk = fk_build.uk_strings(m)
    if not uk:
        raise SystemExit("%s: no FK/ukUA/.../dialogue_uk.json" % m)
    files = os.path.join(work, m + ".files")
    shutil.rmtree(files, ignore_errors=True)
    a = w3mpq.MpqArchive(src_map)
    for name in a.names():
        if name in ("(listfile)", "(attributes)", "(signature)"):
            continue
        data = a.read(name)
        if data is None:
            raise SystemExit("%s: cannot read %s" % (src_map, name))
        if name.lower().endswith("war3map.wts"):
            loc = "enUS" if name.lower() == "war3map.wts" else name.split("\\")[1].split(".")[0]
            data = open(os.path.join(map_dir(loc, m), "war3map.wts"), "rb").read()
        elif name.lower() == "war3map.lua":  # builds before 2026-12-02 still carry the unluac item-drop mistake
            src, n = fk_build.fix_decompiler(data.decode("utf-8"))
            if n:
                print("%-12s repaired %d item-drop functions" % (m, n))
            data = src.encode("utf-8")
        p = os.path.join(files, *name.split("\\"))
        os.makedirs(os.path.dirname(p), exist_ok=True)
        open(p, "wb").write(data)
    put = fk_build.localized_wts(files, None, uk)
    members = mpq_build.collect(files, put=put)
    print("%-12s members %d, Ukrainian strings %d, wts files %d" % (m, len(members), len(uk), len(put)))
    return mpq_build.build(members, m)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--maps", nargs="*", default=["HumanRE01", "HumanRE02"])
    ap.add_argument("--install", default=None, help="_retail_ folder; writes CampaignUA/ForsakenKingdom/<Map>_ukUA.w3x")
    ap.add_argument("--out", default=None, help="folder for the result instead of / besides --install")
    ap.add_argument("--work", default=os.path.join(os.environ.get("TEMP", "."), "fk_swap_wts"))
    a = ap.parse_args()
    if not a.install and not a.out:
        raise SystemExit("give --install and/or --out")
    for m in a.maps:
        data = swap(os.path.join(a.src, m + fk_build.SUFFIX), m, a.work)
        for d in filter(None, [a.out, a.install and os.path.join(a.install, "CampaignUA", "ForsakenKingdom")]):
            if os.path.abspath(d) == os.path.abspath(a.src):
                raise SystemExit("src and destination are the same folder: keep the source as a backup elsewhere")
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, m + fk_build.SUFFIX), "wb").write(data)
            print("  ->", os.path.join(d, m + fk_build.SUFFIX), len(data), "bytes")


if __name__ == "__main__":
    main()
