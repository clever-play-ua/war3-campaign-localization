"""All patches of a map in their order, and the check whether they still find their places in Blizzard's data.

    python tools/fk/patches.py [--version 3.0.2.12345] [--maps UndeadRE01 ...]

Nothing is written. Every patch runs on every map; what it finds is counted and compared with expected.json, the numbers of the last
good build (build.py --accept writes them). Run it on a new version of the game before anything else is built:

    ok        the same numbers as before
    DIFFERS   the patch works, but finds more or fewer places than before: look at them (compare.py shows what Blizzard changed)
    FAILS     the place is gone: the patch must be adapted; its file says what it looks for
    NAMES     our code uses functions or variables that the script no longer has: it would stop in the game
    ENGLISH   texts that were translated from another English text, or are not in the map any more: adopt.py
"""
import argparse, concurrent.futures, traceback, os, re, sys

import common
import patch_films, patch_go, patch_interface, patch_literals, patch_loading, patch_menu, patch_objects, patch_outro, patch_paths, patch_saves, patch_texts, patch_title, patch_voice

# later patches wrap main() and the functions of the earlier ones: keep the order
SCRIPT = [("paths", patch_paths), ("menu", patch_menu), ("saves", patch_saves), ("go", patch_go), ("literals", patch_literals),
          ("voice", patch_voice), ("films", patch_films), ("outro", patch_outro)]
EXPECTED = os.path.join(common.HERE, "expected.json")


class Build:
    """What the patches need to know about the campaign file that is made."""

    def __init__(self, campaign, version=None, maps=None, file=None, go=True, log_saves=True, voice=True, loading=True):
        self.campaign = campaign
        self.source = version if isinstance(version, common.Version) else common.Version(version)
        self.maps = maps or campaign["maps"]
        self.file = file or campaign["file"]
        self.go, self.log_saves = go, log_saves
        self.voice = common.work(campaign["voice"]) if voice is True else voice or None
        self.loading = common.work(campaign["loading"]) if loading is True else loading or None
        self.corrections = patch_texts.corrections(campaign)


def script(m, lua, b, failed=None):
    """({member: bytes}, script, {patch: counts}). With `failed` (a dict) a patch that does not work is noted there and left out."""
    put, rep = {}, {}
    for name, patch in SCRIPT:
        try:
            p, new, r = patch.apply(m, lua, b)
        except (AssertionError, ValueError, AttributeError, KeyError, IndexError, OSError) as e:
            if failed is None:
                raise
            at = traceback.extract_tb(e.__traceback__)[-1]
            at = next((x for x in reversed(traceback.extract_tb(e.__traceback__)) if "patch_" in x.filename), at)
            failed[name] = "%s %s, %s:%d: %s" % (type(e).__name__, " ".join(str(e).split())[:200], os.path.basename(at.filename), at.lineno, at.line[:160])
            continue
        lua = new
        put.update(p)
        if r is not None:
            rep[name] = r
    return put, lua, rep


def map_files(m, b):
    """({member: bytes} to put into the map, {patch: counts})"""
    files = b.source.files(m)
    put, lua, rep = script(m, b.source.script(m), b)
    uk, texts = patch_texts.translation(m, files, b.corrections)
    oput, strings, r = patch_objects.apply(m, files)
    put.update(oput)
    uk.update(strings)
    if r is not None:
        rep["objects"] = r
    iput, strings, rep["interface"] = patch_interface.apply(files, uk)
    put.update(iput)
    uk.update(strings)
    put.update(patch_texts.localized_wts(files, None, uk))
    lput, r = patch_loading.apply(m, files, b.loading)
    put.update(lput)
    if r is not None:
        rep["loading"] = r
    w3i = put.get("war3map.w3i") or open(os.path.join(files, "war3map.w3i"), "rb").read()
    tput, lua, rep["title"] = patch_title.apply(m, w3i, lua, b.campaign)
    put.update(tput)
    put["war3map.lua"] = lua.encode("utf-8")
    rep["texts"] = {k: len(v) if isinstance(v, list) else v for k, v in texts.items()}
    return put, rep


def differences(m, rep, expected, only=None):
    """Lines "patch: what, was n, now n"."""
    out = []
    for patch in sorted((set(rep) | set(expected)) - {"names"}):
        if only and patch not in only:
            continue
        a, b = expected.get(patch, {}), rep.get(patch, {})
        for k in sorted(set(a) | set(b), key=str):
            if a.get(k, 0) != b.get(k, 0):
                out.append("%s: %s, was %s, now %s" % (patch, k, a.get(k, 0), b.get(k, 0)))
    return out


# ---------------------------------------------------------------- names our code needs
OP_GETTABUP, OP_SETTABUP = 6, 8
GLOBAL_SET = re.compile(r"(?m)^(?:function )?([A-Za-z_]\w*)(?:\s*=[^=]|\()")


def globals_of(source):
    """(names read, names written) as globals anywhere in a script, from its bytecode."""
    import check_lua
    read, written = set(), set(GLOBAL_SET.findall(source))
    for line in re.findall(r"(?m)^([A-Za-z_]\w*(?:, [A-Za-z_]\w*)+) = ", source):
        written.update(line.split(", "))

    def walk(f):
        for ins in f["code"]:
            op, a, b, c = ins & 63, ins >> 6 & 255, ins >> 23 & 511, ins >> 14 & 511
            if op == OP_GETTABUP and f["upnames"][b] == b"_ENV" and c > 255 and f["consts"][c - 256][0] == "str":
                read.add(f["consts"][c - 256][1].decode("utf-8", "replace"))
            if op == OP_SETTABUP and f["upnames"][a] == b"_ENV" and b > 255 and f["consts"][b - 256][0] == "str":
                written.add(f["consts"][b - 256][1].decode("utf-8", "replace"))
        for p in f["protos"]:
            walk(p)
    walk(check_lua.parse(check_lua.compile_source(source))["main"])
    return read, written


def missing_names(before, after, api):
    """Names that only the patched script asks for and nobody defines. `api` = names of common.j and Blizzard.j."""
    r0, w0 = globals_of(before)
    r1, w1 = globals_of(after)
    from lupa.lua53 import LuaRuntime
    std = set(LuaRuntime().eval("(function() local t = {} for k in pairs(_G) do t[#t + 1] = k end return table.concat(t, ' ') end)()").split())
    return sorted((r1 - w1 - api - std) - (r0 - w0))


def api_names(folder):
    out = set()
    for n in ("common.j", "Blizzard.j"):
        t = open(os.path.join(folder, n), encoding="utf-8", errors="replace").read()
        out |= set(re.findall(r"(?m)^\s*(?:constant\s+)?(?:native|function)\s+(\w+)", t))
        out |= set(re.findall(r"(?m)^\s*(?:constant\s+)?\w+\s+(?:array\s+)?(\w+)\s*(?:=|$)", t))
    return out | {"FourCC", "__jarray"}


def missing(m, b):
    """missing_names of one map as the build makes it."""
    before = b.source.script(m)
    return missing_names(before, script(m, before, b, {})[1], api_names(b.source.api))


def _check_map(key, m, version):
    v = common.Version(version)
    if v.ready([m]):
        return ["FAILS   not unpacked, or not decrypted yet (docs/FK_MAIN_REFERENCE.md section 2)"]
    b, expected, failed, before = Build(common.CAMPAIGNS[key], v), common.read_json(EXPECTED, {}).get(m, {}), {}, v.script(m)
    _, lua, rep = script(m, before, b, failed)
    lines = ["FAILS   %s: %s" % x for x in failed.items()]
    lines += ["DIFFERS " + d for d in differences(m, rep, expected, [n for n, _ in SCRIPT if n not in failed])]
    # some of our code asks for a variable that only a part of the maps has, and copes without it: "names" of the last good build
    gone = set(missing_names(before, lua, api_names(v.api))) - set(expected.get("names", ()))
    if gone:
        lines.append("NAMES   " + ", ".join(sorted(gone)))
    gone, other = patch_texts.compare_english(m, v.files(m))
    if gone or other:
        lines.append("ENGLISH %d translated texts have another English text now, %d are not in the map" % (len(other), len(gone)))
    return lines


def submit(pool, version=None, maps=None):
    """{map: future of [lines]}"""
    return {m: pool.submit(_check_map, key, m, version) for key, c in common.CAMPAIGNS.items() for m in c["maps"] if maps is None or m in maps}


def check(version=None, maps=None, jobs=None):
    """{map: [lines]}: everything that is not as it was in the last good build."""
    with concurrent.futures.ProcessPoolExecutor(jobs or max(1, (os.cpu_count() or 4) // 2)) as pool:
        return {m: f.result() for m, f in submit(pool, version, maps).items()}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version")
    ap.add_argument("--maps", nargs="+")
    a = ap.parse_args()
    bad = 0
    for m, lines in check(a.version, a.maps).items():
        print("%-20s %s" % (m, "ok" if not lines else ""))
        for x in lines:
            print("    " + x)
        bad += len(lines)
    print("version %s, %d remarks" % (a.version or common.CONFIG["version"], bad))
    return bad > 0


if __name__ == "__main__":
    sys.exit(main())
