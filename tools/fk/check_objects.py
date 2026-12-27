"""Compares names and tooltips in a finished campaign with the English ones: numbers, foreign letters, forgotten fields.

    python tools/fk/check_objects.py [campaign.w3n]

Known and harmless on 27 December 2026: 5 remarks (docs/FK_MAIN_REFERENCE.md section 8.4).
"""
import os, pickle, re, struct, sys, tempfile

import common
from common import HERO_MAPS
from patch_objects import fields, parse

# where the game says which objects exist; it has texts for some that it never made, and a map must not change those
TABLES = {"w3a": "AbilityData.slk", "w3h": "AbilityBuffData.slk", "w3u": "UnitData.slk", "w3t": "ItemData.slk"}
VALUE = re.compile(r"<(\w{4}),([A-Za-z]+?)(\d+)((?:,[^>]*)?)>")


def shown(text, data):
    """The text as the game prints it: numbers from AbilityData.slk in place of <id,Field1>, <id,Field1,%> (x100)."""
    def rep(m):
        v = data.get(m.group(1), {}).get(m.group(2) + m.group(3))
        if v in (None, "", "-", "_"):
            return "?%s?" % m.group(0)
        x = float(v) * (100 if "%" in m.group(4) else 1)
        return ("%.2f" % x).rstrip("0").rstrip(".")
    return VALUE.sub(rep, text)


def check(built, pickle_file):
    """Every hero text of every map in the finished campaign, compared with the English text of the game."""
    g = pickle.load(open(pickle_file, "rb"))
    en, num = {}, g["ability_data"] if "ability_data" in g else g["ad"]
    for (loc, _), secs in g["files"].items():
        if loc == "enUS":
            for k, v in secs.items():
                en.setdefault(k, {a.lower(): b for a, b in v})
    from fk_heroes import split_levels
    names = {"anam": "name", "atp1": "tip", "aub1": "ubertip", "aut1": "untip", "auu1": "unubertip", "aret": "researchtip",
             "arut": "researchubertip", "ftip": "bufftip", "fube": "buffubertip", "unam": "name", "upro": "propernames",
             "utip": "tip", "utpr": "revivetip", "uawt": "awakentip", "utub": "ubertip", "ides": "description"}
    from w3mpq import MpqArchive
    camp = MpqArchive(built)
    inside = [m for m in re.findall(r"[^\r\n]+\.w3x", camp.read("(listfile)").decode("utf-8")) if m[:-4] in HERO_MAPS]
    want, bad, rows = fields(common.campaign_of(inside[0][:-4])), [], {}
    for ext, objects in want.items():
        table = open(os.path.join(common.Version().game, "Units", TABLES[ext]), encoding="utf-8", errors="replace").read()
        known = set(re.findall(r'(?m)^C;(?:Y\d+;)?X1;(?:Y\d+;)?K"(\w{4})"', table))
        bad += [(i, ext, 0, "no such object in the game") for i in objects if i not in known]
        for i, texts in objects.items():
            for f, lv, t in texts:
                src = en[i].get(names[f])
                if src is None:
                    bad.append((i, f, lv, "no such text in English"))
                    continue
                e = split_levels(src)[lv - 1] if lv and len(split_levels(src)) >= lv else src
                a, b = shown(e, num), shown(t, num)
                rows[(i, f, lv)] = (a, b)
                clean = lambda x: re.sub(r"\|c[0-9a-fA-F]{8}|\|r|\|n|%d", " ", x)
                na = sorted(set(re.findall(r"\d+(?:\.\d+)?", clean(a))), key=float)
                nb = sorted(set(re.findall(r"\d+(?:\.\d+)?", re.sub(r"(\d),(\d)", r"\1.\2", clean(b)))), key=float)
                if na != nb:
                    bad.append((i, f, lv, "numbers differ: only English %s, only Ukrainian %s" % (
                        sorted(set(na) - set(nb)), sorted(set(nb) - set(na)))))
                if "?<" in b:
                    bad.append((i, f, lv, "the game has no such number: " + b))
                if re.search(r"[A-Za-z]{3,}|[ыэъё]", clean(b)):
                    bad.append((i, f, lv, "foreign letters: " + b))
            # a field that the game shows and we left in the game's language
            for f, k in names.items():
                at = {"a": ("w3a",), "f": ("w3h",), "u": ("w3u", "w3t"), "i": ("w3t",)}[f[0]]
                if ext in at and en[i].get(k, "").strip('"') and not any(x[0] == f for x in texts):
                    bad.append((i, f, 0, "not translated: " + en[i][k][:60]))
    maps = 0
    for m in inside:
        with tempfile.TemporaryDirectory() as tmp:
            p = os.path.join(tmp, "m.w3x")
            open(p, "wb").write(camp.read(m))
            mp = MpqArchive(p)
            try:
                wts = mp.read("war3map.wts").decode("utf-8-sig")
                none = struct.pack("<iii", 3, 0, 0)         # a file that is not in the map: nothing written
                got = {n: parse(mp.read("war3mapSkin." + n) or none, n) for n in want}
                plain = {n: parse(mp.read("war3map." + n) or none, n) for n in want}
            finally:
                getattr(mp, "close", lambda: None)()
                del mp
        table = {int(a): b for a, b in re.findall(r"^STRING (\d+)[^\{]*\{\r?\n(.*?)\r?\n\}", wts, re.M | re.S)}
        maps += 1
        for ext, objects in want.items():
            obj = {o[0].decode(): {(f[0].decode(), f[2]): f[4][:-1].decode("utf-8", "replace") for _, fs in o[2] for f in fs}
                   for o in got[ext][1][0]}
            if {o[0] for o in got[ext][1][0]} != {o[0] for o in plain[ext][1][0]}:
                bad.append((m, ext, 0, "the Skin file and the plain file list different objects"))
            for i, texts in objects.items():
                for f, lv, t in texts:
                    r = obj.get(i, {}).get((f, lv), "")
                    if not r.startswith("TRIGSTR_") or table.get(int(r[8:]), "").replace("\r\n", "\n") != t:
                        bad.append((m, i, f, "level %d: the map says %r" % (lv, table.get(int(r[8:])) if r else r)))
    return maps, rows, bad


def strings_file(version=None):
    """The game's own strings, made by unpack.py; the first version has them in main_translation/."""
    p = os.path.join(common.Version(version).dir, "strings.pkl")
    return p if os.path.exists(p) else common.work("main_translation", "gs.pkl")


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        sys.exit(__doc__)
    path = sys.argv[1] if len(sys.argv) > 1 else "main"
    if path in common.CAMPAIGNS:
        path = common.work("builds", common.CAMPAIGNS[path]["file"])
    maps, rows, bad = check(path, strings_file())
    for b in bad:
        print("  ", *b)
    print("%d maps, %d texts, %d remarks" % (maps, len(rows), len(bad)))
