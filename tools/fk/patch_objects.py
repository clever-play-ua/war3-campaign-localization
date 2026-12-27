"""Heroes, talents, items, abilities, units and buffs in Ukrainian, written into the maps as object data.

These texts are not in the maps: the game takes them from its own string files (CampaignAbilityStrings.txt,
CampaignUnitStrings.txt, ItemStrings.txt), so replacing war3map.wts never touches them. A map may override any text field of a standard
object in its object data, as the World Editor does; Blizzard's own FK maps do it for the model and icon of Garek
([Ugrk] in the "original" table of war3mapSkin.w3u). So nothing in the game folder has to be replaced.

Source: FK/ukUA/001_Forsaken_Kingdom/heroes_uk.json (heroes and talents) and objects_uk.json (everything else that a player
of the main campaign can meet); "@" = own id, "#" = level. The strings go to war3map.wts and the object data refers to them
as TRIGSTR_n, as in every map saved by the editor. Every map gets every text: the heroes carry their items along.
The prologue has its own objects_uk.json with what only its player meets; its "also" lists the ids it takes from the main campaign.

Check of the result against the English texts: check_objects.py.
"""
import glob, json, os, re, struct

from common import HERO_MAPS, MAIN, campaign_of, object_files

AUTO = ("|cffc3dbffКлацніть ПКМ, щоб активувати самочинне накладання.|r",      # right click on an auto-cast ability, as in the
        "|cffc3dbffКлацніть ПКМ, щоб скасувати самочинне накладання.|r")        # Ukrainian text of the base game
LEVELLED = {"w3a", "w3d", "w3q"}                # these carry a level and a data column in every field


def parse(data, ext):
    """-> (version, [table of standard objects, table of custom ones]); object = [old id, new id, [[flag, [field, ...]]]];
    field = [id, type, level, column, raw value bytes, last 4 bytes]. write(parse(x)) == x for every file of the DLC."""
    p, lv = 0, ext in LEVELLED

    def take(n):
        nonlocal p
        p += n
        return data[p - n:p]

    i32 = lambda: struct.unpack("<i", take(4))[0]
    ver, tables = i32(), []
    while p < len(data):
        table = []
        for _ in range(i32()):
            obj = [take(4), take(4), []]
            for _ in range(i32() if ver >= 3 else 1):
                flag, fields = (i32() if ver >= 3 else 0), []
                for _ in range(i32()):
                    fid, typ = take(4), i32()
                    level, col = (i32(), i32()) if lv else (0, 0)
                    raw = take(4) if typ in (0, 1, 2) else take(data.index(b"\0", p) + 1 - p)
                    fields.append([fid, typ, level, col, raw, take(4)])
                obj[2].append([flag, fields])
            table.append(obj)
        tables.append(table)
    return ver, tables


def write(ver, tables, ext):
    lv, o = ext in LEVELLED, [struct.pack("<i", ver)]
    for table in tables:
        o.append(struct.pack("<i", len(table)))
        for old, new, sets in table:
            o.append(old + new)
            if ver >= 3:
                o.append(struct.pack("<i", len(sets)))
            for flag, fields in sets:
                o.append(struct.pack("<ii", flag, len(fields)) if ver >= 3 else struct.pack("<i", len(fields)))
                for fid, typ, level, col, raw, end in fields:
                    o.append(fid + struct.pack("<i", typ) + (struct.pack("<ii", level, col) if lv else b"") + raw + end)
    return b"".join(o)


def fields(campaign=MAIN):
    """{ext: {object id: [(field, level, text)]}} for the maps of a campaign, from its source files."""
    out, also = {"w3a": {}, "w3h": {}, "w3u": {}, "w3t": {}}, []
    for p in object_files(campaign):
        d = json.load(open(p, encoding="utf-8"))
        also += d.pop("also", [])
        for ext, objects in _fields(d).items():
            twice = set(objects) & set(out[ext])
            if twice:
                raise ValueError("described twice: %s" % sorted(twice))
            out[ext].update(objects)
    if also:
        main = fields(MAIN)
        missing = set(also) - {i for objects in main.values() for i in objects}
        if missing:
            raise ValueError("not in the main campaign: %s" % sorted(missing))
        for ext, objects in main.items():
            out[ext].update({i: t for i, t in objects.items() if i in also and i not in out[ext]})
    return out


def _fields(d):
    out = {"w3a": {}, "w3h": {}, "w3u": {}, "w3t": {}}

    def lvl(t, i, n):
        return t.replace("@", i).replace("#", str(n))

    for i, a in d["abilities"].items():
        f = [("anam", 0, a["name"])]
        if "tip" in a or ("uber" in a and not a.get("levels")):
            f.append(("atp1", 1, a.get("tip", a["name"])))
        if "uber" in a and not a.get("levels"):         # one level: no "Level 1" in the title
            f.append(("aub1", 1, lvl(a["uber"], i, 1)))
            if a.get("learn"):
                f += [("aret", 0, "Вивчити «%s»" % a["name"]), ("arut", 0, lvl(a["learn"], i, 1))]
            if a.get("auto"):
                f += [("aut1", 1, AUTO[0]), ("auu1", 1, AUTO[1])]
        for n in range(1, a.get("levels", 0) + 1):
            tip = "Активувати «%s»" % a["name"] if a.get("toggle") else a["name"]
            mark = " - [|cffffcc00Рівень %d|r]" % n
            f += [("atp1", n, tip + mark), ("aub1", n, lvl(a["uber"], i, n))]
            if a.get("toggle"):
                f += [("aut1", n, "Вимкнути «%s»" % a["name"] + mark), ("auu1", n, a["un"])]
        if a.get("levels"):
            rows = a["learn_row"]
            rows = rows if isinstance(rows, list) else [rows] * a["levels"]
            f += [("aret", 0, "Вивчити «%s» - [|cffffcc00Рівень %%d|r]" % a["name"]),
                  ("arut", 0, lvl(a["learn"], i, 1) + "|n|n" + "|n".join(
                      "|cffffcc00Рівень %d|r - %s" % (n, lvl(rows[n - 1], i, n)) for n in range(1, a["levels"] + 1)))]
        out["w3a"][i] = f
    for i, t in d.get("talents", {}).items():
        out["w3a"][i] = [("anam", 0, t["name"]), ("atp1", 1, t["name"]), ("aub1", 1, t["text"])]
    for i, b in d.get("buffs", {}).items():
        out["w3h"][i] = [("ftip", 0, b["name"]), ("fube", 0, b["text"])]
    for i, u in d.get("units", {}).items():
        out["w3u"][i] = [(k, 0, v) for k, v in u.items()]
    for i, t in d.get("items", {}).items():
        out["w3t"][i] = [("unam", 0, t["name"]), ("utip", 0, t["tip"]), ("utub", 0, t["text"]), ("ides", 0, t["desc"])]
    return out


def add(data, ext, want, ref):
    """Put the wanted text fields into one object data file. `ref(text)` -> TRIGSTR_n. A custom object made from one of
    ours (Garek of the last map: U006 <- Ugrk) gets the same texts, unless the map gives it its own."""
    ver, tables = parse(data, ext) if data else (3, [[], []])
    while len(tables) < 2:
        tables.append([])
    n = 0

    def put(obj, texts):
        nonlocal n
        have = {(f[0], f[2]) for _, fs in obj[2] for f in fs}
        own = {f[0] for _, fs in obj[2] for f in fs}
        custom = obj[1] != b"\0\0\0\0"
        new = [[k.encode(), 3, lv, 0, ref(t).encode() + b"\0", b"\0\0\0\0"] for k, lv, t in texts
               if (k.encode(), lv) not in have and not (custom and k.encode() in own)]
        if not new:
            return
        zero = next((s for s in obj[2] if s[0] == 0), None)
        if zero is None:
            zero = [0, []]
            obj[2].append(zero)
        zero[1] += new
        n += len(new)

    for i, texts in want.items():
        obj = next((o for o in tables[0] if o[0] == i.encode()), None)
        if obj is None:
            obj = [i.encode(), b"\0\0\0\0", []]
            tables[0].append(obj)
        put(obj, texts)
        for o in tables[1]:
            if o[0] == i.encode():
                put(o, texts)
    return write(ver, tables, ext), n


def mirror(data, ext, want):
    """The plain file (war3map.w3a) lists the same objects as the Skin file, empty where it has nothing to say: so does
    every map of the DLC (763 abilities, 1309 units, 117 buffs, none in one file only)."""
    ver, tables = parse(data, ext) if data else (3, [[], []])
    have = {o[0] for o in tables[0]}
    tables[0] += [[i.encode(), b"\0\0\0\0", [[0, []]]] for i in want if i.encode() not in have]
    return write(ver, tables, ext)


def hero_texts(files, campaign=MAIN):
    """({member: bytes}, {string id: text}, report) for one map folder. The texts are in the Skin files, as in Blizzard's
    maps (HumanRE04 renames the standard Wind Walk that way: AOwk, atp1/aub1 = TRIGSTR_1354/1357)."""
    want, put, strings, ids, rep = fields(campaign), {}, {}, {}, {}
    used = [int(n) for p in [os.path.join(files, "war3map.wts")] + glob.glob(os.path.join(files, "_Locales", "*", "war3map.wts"))
            for n in re.findall(r"^\ufeff?STRING (\d+)", open(p, encoding="utf-8-sig").read(), re.M)]
    first = max(used, default=0) + 1

    def ref(text):
        if text not in ids:
            ids[text] = first + len(ids)
            strings[ids[text]] = text
        return "TRIGSTR_%03d" % ids[text]

    for ext, objects in want.items():
        old = [open(p, "rb").read() if os.path.exists(p) else b""
               for p in (os.path.join(files, n + ext) for n in ("war3mapSkin.", "war3map."))]
        put["war3mapSkin." + ext], rep[ext] = add(old[0], ext, objects, ref)
        put["war3map." + ext] = mirror(old[1], ext, objects)
    return put, strings, rep


def apply(m, files):
    """({member: bytes}, {string id: text}, report)"""
    return hero_texts(files, campaign_of(m)) if m in HERO_MAPS else ({}, {}, None)
