"""Compares two versions of a map script by meaning, not by line number. Used by compare.py; alone:

    python tools/fk/script_diff.py <old.lua> <new.lua> [<old map folder> <new map folder>]

What would only be noise is taken out first:
  * string numbers: TRIGSTR_123 is replaced by the English text, so renumbered strings are no change;
  * the small condition functions of the World Editor (Trig_X_Func003C): their numbers shift when an action is put in above
    them, so each one is replaced by what it asks, right where it is called;
  * the order of the functions.
"""
import collections, difflib, hashlib, re, sys

import common

FUNC = re.compile(r"\b(\w+?_Func\d+\w*)\b")
CALL = re.compile(r"([A-Za-z_][\w.:]*)\(")
NUMBER = re.compile(r"(?<![\w.])-?(?:0x[0-9a-fA-F]+|\d+(?:\.\d+)?)(?![\w.])")
STRING = re.compile(r'"(?:\\.|[^"\\])*"|«[^»]*»')
OPEN = r"[{(,]$|\b(?:then|do)$|function\s*\([^)]*\)$"
KEYWORDS = {"if", "while", "elseif", "and", "or", "not", "return", "function", "until"}
# the first one that fits names the subject of a change
SUBJECTS = [
    ("saves and jumps between maps", r"SaveGame|LoadGame|ChangeLevel|SetNextLevel|GameCache|\bStore[A-Z]|GetStored|Zone_(?:Begin|End)|Transition|MAP_RELOADED|LastMissionBJ|MissionAvailable"),
    ("placed units, regions, cameras", r"^Create(?:All|Units|Neutral|Player|Buildings|Regions|Cameras|Item|Destr)|^InitSounds|^InitCustomPlayer"),
    ("quests and hints", r"Quest|\bQM_|Hint|Objective"),
    ("films and dialogue", r"Cinematic|PlayDialog|Transmission|Subtitle|Conversation|gg_snd_|Camera"),
    ("heroes, skills, talents", r"Talent|SkillPoint|SelectHeroSkill|AbilityLevel|BlzSet\w*Ability|HeroXP|HeroLevel|GetHero"),
    ("shops and items", r"Item|Shop|Merchant|PLAYER_STATE_RESOURCE"),
    ("fights and creatures", r"Damage|Create\w*Unit|Issue\w+Order|Boss|Spawn|KillUnit|Attack|Enemy|Creep"),
    ("map and surroundings", r"Region|Rect|Weather|Doodad|Destructable|Terrain|Fog|Elevator|Gate"),
]


def items(source):
    """[(name, lines)] of the top level: functions, tables, assignments, other statements."""
    lines, out, i = source.split("\n"), [], 0
    while i < len(lines):
        l = lines[i]
        if not l.strip():
            i += 1
            continue
        g = re.match(r"(?:local )?function ([\w.:]+)", l)
        a = g or re.match(r"(?:local )?([\w.]+(?:, [\w.]+)*(?:\[[^\]]*\])?)\s*=[^=]", l)
        name = a.group(1) if a else l.strip()[:80]
        j = i
        if l.count("[[") > l.count("]]"):                           # a long string over several lines
            while j + 1 < len(lines) and "]]" not in lines[j + 1]:
                j += 1
            j += 1
        else:
            opens = g and not re.search(r"\bend\)?$", l) or re.search(OPEN, l)
            while opens and j + 1 < len(lines):
                j += 1
                while j < len(lines) - 1 and (not lines[j] or lines[j][0] in " \t|" or not re.match(r"end\b|[})\]]", lines[j])):
                    j += 1
                opens = re.search(OPEN, lines[j])                    # "end, {": the call goes on
        out += parts(("function " if g else "") + name, [x.rstrip() for x in lines[i:j + 1] if x.strip()])
        i = j + 1
    return out


def parts(name, lines):
    """A library is one block of thousands of lines ("if not ALICE_Config then"): cut at the functions inside."""
    if name.startswith("function ") or len(lines) < 100:
        film = re.match(r'CinematicStudio\.CreateCinematic\("(\w+)"', name)
        return [("film " + film.group(1) if film else name, lines)]
    out = [(name, [])]
    for x in lines:
        g = re.match(r"\s{1,6}(?:local )?function ([\w.:]+)\(|\s{1,6}(?:local )?([\w.:]+) = function\(", x)
        if g and len(x) - len(x.lstrip()) <= 4:
            out.append(("function " + (g.group(1) or g.group(2)), []))
        out[-1][1].append(x)
    return out


def readable(source, strings):
    """String numbers -> English texts."""
    def text(sid):
        t = common.plain(strings.get(int(sid), "string %s" % sid)).replace("\n", " | ")
        return "«%s»" % (t if len(t) < 160 else t[:150] + "… #" + hashlib.md5(t.encode()).hexdigest()[:4])
    source = re.sub(r'"TRIGSTR_(\d+)"|\bTRIGSTR_(\d+)(?= = )', lambda m: text(m.group(1) or m.group(2)), source)
    return re.sub(r"\bstringId = (\d+)", lambda m: "stringId = " + text(m.group(1)), source)


def script(source, strings):
    """{name: lines} without the noise."""
    raw, seen = items(readable(source, strings)), collections.Counter()
    small = {n[9:]: b for n, b in raw if n.startswith("function ") and "_Func" in n}
    done = {}

    def label(n, depth=0):
        if n not in small or depth > 30:
            return n
        if n not in done:
            done[n] = n
            body = " ".join(x.strip() for x in small[n][1:-1])
            body = FUNC.sub(lambda m: label(m.group(1), depth + 1), body)
            g = re.fullmatch(r"if not \((.*)\) then return false end return true", body) or \
                re.fullmatch(r"if (.*) then return false end return true", body)
            body = ("NOT " if g and not body.startswith("if not") else "") + g.group(1) if g else body
            done[n] = "{%s}" % (body if len(body) < 220 else body[:200] + "… #" + hashlib.md5(body.encode()).hexdigest()[:6])
        return done[n]

    out, used = collections.OrderedDict(), set()
    for n, b in raw:
        if n[9:] in small and n.startswith("function "):
            continue
        body = []
        for x in b:
            used.update(m for m in FUNC.findall(x) if m in small)
            body.append(FUNC.sub(lambda m: label(m.group(1)), x))
        seen[n] += 1
        out[n if seen[n] == 1 else "%s (%d)" % (n, seen[n])] = body
    todo = list(used)
    while todo:                                                      # used by another small function that is used
        for m in {k for x in small[todo.pop()][1:] for k in FUNC.findall(x) if k in small} - used:
            used.add(m)
            todo.append(m)
    for n in sorted(set(small) - used):                              # nobody calls it by name in what we read: show it by itself
        out["function " + n] = [FUNC.sub(lambda m: label(m.group(1)) if m.group(1) != n else n, x) for x in small[n]]
    return out


def feature(name):
    """Trig_Boss_Fight_Actions, InitTrig_Boss_Fight -> Boss Fight"""
    n = re.sub(r"^function ", "", name)
    n = re.sub(r"_Func\d+\w*$", "", n)
    g = re.match(r"(?:Trig|InitTrig)_(.*?)(?:_Actions|_Conditions)?$", n)
    return g.group(1).replace("_", " ") if g else n


def kind(minus, plus):
    """(what sort of change, details)"""
    strip = lambda rows, rx: sorted(re.sub(r"\s+", " ", rx.sub("·", x)).strip() for x in rows)
    a, b = [x for x in minus if x.strip()], [x for x in plus if x.strip()]
    if len(a) == len(b) and strip(a, NUMBER) == strip(b, NUMBER):
        pairs = [(x, y) for p, q in zip(a, b) for x, y in zip(NUMBER.findall(p), NUMBER.findall(q)) if x != y]
        return "numbers", ", ".join("%s → %s" % x for x in pairs[:8]) + (" …" if len(pairs) > 8 else "")
    if len(a) == len(b) and strip(a, STRING) == strip(b, STRING):
        return "texts", ""
    calls = lambda rows: collections.Counter(c for x in rows for c in CALL.findall(STRING.sub('""', x)) if c not in KEYWORDS)
    ca, cb = calls(a), calls(b)
    new, gone = list((cb - ca)), list((ca - cb))
    parts = (["new calls: " + ", ".join(new[:6]) + (" …" if len(new) > 6 else "")] if new else []) + \
            (["calls taken out: " + ", ".join(gone[:6]) + (" …" if len(gone) > 6 else "")] if gone else [])
    return "logic", "; ".join(parts) or "conditions or values"


def subject(name, rows):
    for what, rx in SUBJECTS:
        if re.search(rx, re.sub(r"^function ", "", name)):
            return what
    text = "\n".join(rows)
    for what, rx in SUBJECTS:
        if re.search(rx, text):
            return what
    return "other"


def compare(old, new):
    """[{name, feature, what: added | removed | changed | renamed, kind, details, subject, diff: [lines]}] of two script() results."""
    out = []
    gone, come = [n for n in old if n not in new], [n for n in new if n not in old]
    body = lambda n, b: "\n".join(b).replace(re.sub(r"^function | \(\d+\)$", "", n), "@")
    where = collections.defaultdict(list)
    for n in gone:
        if n.startswith("function "):
            where[body(n, old[n])].append(n)
    for n in list(come):
        same = where.get(body(n, new[n])) if n.startswith("function ") else None
        if same:
            was = same.pop()
            gone.remove(was)
            come.remove(n)
            out.append(dict(name=n, feature=feature(n), what="renamed", kind="-", details="was " + was[9:], subject=subject(n, []), diff=[]))
    for n in come:
        out.append(dict(name=n, feature=feature(n), what="added", kind="logic", details="%d lines" % len(new[n]), subject=subject(n, new[n]),
                        diff=["+" + x for x in new[n]]))
    for n in gone:
        out.append(dict(name=n, feature=feature(n), what="removed", kind="logic", details="%d lines" % len(old[n]), subject=subject(n, old[n]),
                        diff=["-" + x for x in old[n]]))
    for n, b in new.items():
        if n in old and old[n] != b:
            d = [x for x in difflib.unified_diff(old[n], b, lineterm="", n=2)][2:]
            minus, plus = [x[1:] for x in d if x[0] == "-"], [x[1:] for x in d if x[0] == "+"]
            k, details = kind(minus, plus)
            out.append(dict(name=n, feature=feature(n), what="changed", kind=k, details=details, subject=subject(n, minus + plus), diff=d))
    return out


if __name__ == "__main__":
    if len(sys.argv) not in (3, 5):
        sys.exit(__doc__)
    s = [common.wts_strings(p) for p in sys.argv[3:5]] or [{}, {}]
    for c in compare(*(script(open(p, encoding="utf-8").read(), t) for p, t in zip(sys.argv[1:3], s))):
        print("%s %s [%s] %s" % (c["what"], c["name"], c["subject"], c["details"]))
        for x in c["diff"]:
            print("    " + x)
