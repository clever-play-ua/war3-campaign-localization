"""What did Blizzard change in the campaign, and what does it mean for the translation? Reads two unpacked versions, writes a report.

    python tools/fk/compare.py                       # the version we translated against the one unpacked last
    python tools/fk/compare.py 3.0.1.24371 3.0.2.12345 [--maps UndeadRE01 ...]

    <work>/versions/<new>/changes/report.md          what is to be done, then every map: logic, texts, sounds, objects, files
    <work>/versions/<new>/changes/<Map>.diff         the changed functions of its script, line by line, without noise
    <work>/versions/<new>/changes/summary.json       the list "what is to be done", for update.py

Maps whose file in the game is the same (unchanged.json, written by unpack.py) are not looked at, that is what makes it quick.
Nothing else is written. The next step is adopt.py. How the scripts are compared: script_diff.py.
"""
import argparse, collections, concurrent.futures, difflib, glob, hashlib, os, re, struct, sys

import common, patches, script_diff
from patch_objects import parse

# member of a map -> what it is; "own" = the build takes it from the new map as it is, nothing to do for us
MEMBERS = [(r"war3map\.(w3e|wpm|shd|mmp|doo)$|war3mapMap", "terrain, paths, trees"), (r"war3mapUnits\.doo", "placed units (see CreateUnits in the script)"),
           (r"war3map\.(w3r|w3c|w3s)", "regions, cameras, sounds (editor)"), (r"war3map\.(wtg|wct|w3grp|imp)", "editor data, not used in the game"),
           (r"war3map\.w3i", "map settings, loading screen"), (r"\.(mdx|mdl|blp|dds|tif|tga|png)$", "models and pictures"),
           (r"\.(ogg|flac|mp3|wav)$", "sounds"), (r"conversation\.json", "list of the dialogue lines"), (r"war3map(Misc|Skin|Extra)\.txt", "game constants of the map")]
OBJECTS = {"w3u": "unit", "w3t": "item", "w3a": "ability", "w3h": "buff", "w3b": "destructible", "w3d": "doodad", "w3q": "upgrade"}


# ---------------------------------------------------------------- texts
def spoken(version, m):
    """{sound file: string id} of the lines of a map"""
    return dict(re.findall(r'(gg_snd_\w+) = CreateSound\("[^"]+".*\n(?:  \w+\(\1, .*\n)*?  SetDialogueTextKey\(\1, "TRIGSTR_(\d+)"', version.script(m)))


def text_changes(m, old, new):
    """What happened to the strings of a map: {"moved": {new id: old id}, "changed": [(id, old, new)], "new": [(id, text)],
    "gone": [(id, text)]}. A text that only got another number is "moved"."""
    a, b = common.wts_strings(old.files(m)), common.wts_strings(new.files(m))
    pa, pb = {k: common.plain(v) for k, v in a.items()}, {k: common.plain(v) for k, v in b.items()}
    ids = collections.defaultdict(list)
    for k, v in pa.items():
        ids[v].append(k)
    out = {"moved": {}, "changed": [], "new": [], "gone": []}
    was, line = spoken(old, m), {int(s): snd for snd, s in spoken(new, m).items()}
    for k, v in pb.items():
        if pa.get(k) == v or not v:
            continue
        if ids.get(v):
            out["moved"][k] = ids[v][0]
        elif was.get(line.get(k)):                  # the line of the same sound, however much of it is new
            out["changed"].append((k, a.get(int(was[line[k]]), ""), b[k]))
        elif k in pa and difflib.SequenceMatcher(None, pa[k], v, autojunk=False).ratio() > .5:
            out["changed"].append((k, a[k], b[k]))
        else:                                       # the number was given to another text, or is new: is it an old text in new words?
            near = difflib.get_close_matches(v, [x for x in pa.values() if abs(len(x) - len(v)) < 60], 1, .8) if len(v) > 25 else []
            old_id = ids[near[0]][0] if near else None
            if old_id is not None and pb.get(old_id) != near[0]:
                out["changed"].append((k, a[old_id], b[k]))
            else:
                out["new"].append((k, b[k]))
    still = set(pb.values()) | {common.plain(o) for _, o, _ in out["changed"]}
    out["gone"] = [(k, a[k]) for k, v in pa.items() if v and v not in still]
    return out


# ---------------------------------------------------------------- objects
class Fields:
    """Names of the four-letter fields in the words of the World Editor."""

    def __init__(self, version):
        from fk_heroes import sections, slk_rows
        self.name = {}
        p = os.path.join(version.game, "_Locales", "enUS.w3mod", "UI", "WorldEditStrings.txt")
        words = dict(sections(open(p, encoding="utf-8", errors="replace").read()).get("WorldEditStrings", [])) if os.path.exists(p) else {}
        for p in glob.glob(os.path.join(version.game, "Units", "*MetaData.slk")):
            for k, r in slk_rows(open(p, "rb").read()).items():
                w = words.get(r.get("displayName") or "", "")
                self.name[k] = words.get(w, w).strip('"')

    def __call__(self, f):
        return "%s (%s)" % (self.name[f], f) if self.name.get(f) else f


def objects(files, strings):
    """{(ext, id): {(field, level, column): value}} of the plain and the Skin files of a map"""
    out = {}
    for ext in OBJECTS:
        for n in ("war3map.", "war3mapSkin."):
            p = os.path.join(files, n + ext)
            if not os.path.exists(p):
                continue
            for table in parse(open(p, "rb").read(), ext)[1]:
                for old, own, sets in table:
                    o = out.setdefault((ext, (own if own != b"\0\0\0\0" else old).decode("latin-1")), {})
                    if own != b"\0\0\0\0":
                        o[("made from", 0, 0)] = old.decode("latin-1")
                    for _, fields in sets:
                        for f, typ, lv, col, raw, _ in fields:
                            v = struct.unpack("<i", raw)[0] if typ == 0 else round(struct.unpack("<f", raw)[0], 4) if typ < 3 else raw[:-1].decode("utf-8", "replace")
                            if typ == 3 and v.startswith("TRIGSTR_"):
                                v = common.plain(strings.get(int(v[8:]), v))
                            o[(f.decode("latin-1"), lv, col)] = v
    return out


# ---------------------------------------------------------------- one map
def members(files, strings):
    """{member: fingerprint}; numbers of strings inside are read as their texts, so new numbers alone are no change.
    Not here: what is compared in another way, and the sources of the World Editor (.wtg, .wct), which the game never reads"""
    def text(g):
        return common.plain(strings.get(int(g.group(1)), g.group(0).decode())).encode("utf-8")
    out = {}
    for r, _, fs in os.walk(files):
        for f in fs:
            p = os.path.join(r, f)
            n = os.path.relpath(p, files).replace("\\", "/")
            if not n.startswith("(") and not n.lower().endswith((".wts", ".luac", ".wtg", ".wct", ".w3u", ".w3t", ".w3a", ".w3h", ".w3b", ".w3d", ".w3q")):
                out[n] = hashlib.md5(re.sub(rb"TRIGSTR_(\d+)", text, open(p, "rb").read())).hexdigest()
    return out


NOTHING = {"script": [], "texts": {"moved": {}, "changed": [], "new": [], "gone": []}, "sounds": ([], []), "objects": [], "files": []}


def compare_map(m, old, new):
    old, new = common.Version(old), common.Version(new)
    fa, fb = old.files(m), new.files(m)
    sa, sb = common.wts_strings(fa), common.wts_strings(fb)
    r = {"script": script_diff.compare(script_diff.script(old.script(m), sa), script_diff.script(new.script(m), sb)), "texts": text_changes(m, old, new)}
    sounds = lambda v: set(re.findall(r'CreateSound\("([^"]+)"', v.script(m)))
    r["sounds"] = (sorted(sounds(new) - sounds(old)), sorted(sounds(old) - sounds(new)))
    a, b, field, r["objects"] = objects(fa, sa), objects(fb, sb), Fields(new), []
    for k in sorted(set(a) | set(b)):
        x, y = a.get(k, {}), b.get(k, {})
        if x == y:
            continue
        name = next((str(o[f]) for o in (y, x) for f in [("unam", 0, 0), ("anam", 0, 0), ("ftip", 0, 0), ("bnam", 0, 0), ("dnam", 0, 0)] if o.get(f)), "")
        what = "%s %s%s" % (OBJECTS[k[0]], k[1], " «%s»" % name if name else "")
        if not x or not y:
            r["objects"].append((what, ["is new" if not x else "is gone"]))
            continue
        r["objects"].append((what, ["%s%s: %s → %s" % (field(f[0]), ", level %d" % f[1] if f[1] else "", str(x.get(f, "standard"))[:120], str(y.get(f, "standard"))[:120])
                                    for f in sorted(set(x) | set(y)) if x.get(f) != y.get(f)]))
    a, b = members(fa, sa), members(fb, sb)
    r["files"] = [(n, "new" if n not in a else "gone" if n not in b else "changed") for n in sorted(set(a) | set(b)) if a.get(n) != b.get(n)]
    return r


# ---------------------------------------------------------------- the game outside the maps
def used_ids(version, maps):
    """Ids of units, items and abilities that the maps or our texts name."""
    ids = set()
    for m in maps:
        ids |= set(re.findall(r'FourCC\("(\w{4})"\)', version.script(m)))
        ids |= {i for _, i in objects(version.files(m), {})}
    for p in common.object_files():
        for group in common.read_json(p).values():
            if isinstance(group, dict):
                ids |= set(group)
    return ids


def ours():
    """{id: Ukrainian name} of everything heroes_uk.json and objects_uk.json describe"""
    out = {}
    for p in common.object_files():
        for group in common.read_json(p).values():
            if isinstance(group, dict):
                out.update({i: x.get("name") or x.get("unam") or "" for i, x in group.items() if isinstance(x, dict)})
    return out


def game_changes(old, new, maps):
    """{"numbers": [...], "tooltips": [(id, field, old, new, ours?)], "unnamed": [(id, name)], "api": [...], "menu": [...], "files": [...]}"""
    from fk_heroes import sections, slk_rows, split_levels
    out, ids, mine = collections.defaultdict(list), used_ids(new, maps), ours()
    load = lambda v, p: open(os.path.join(v.game, p), "rb").read() if os.path.exists(os.path.join(v.game, p)) else None
    rel = sorted({os.path.relpath(p, v.game).replace("\\", "/") for v in (old, new) for p in glob.glob(os.path.join(v.game, "**", "*"), recursive=True) if os.path.isfile(p)})
    if not os.path.isdir(old.game) or not os.path.isdir(new.game):
        out["files"].append("the tables of the game were not compared: unpack.py --only game was not run for both versions")
        return out
    for p in rel:
        a, b = load(old, p), load(new, p)
        if a == b:
            continue
        if a is None or b is None:
            out["files"].append("%s is %s" % (p, "new" if a is None else "gone"))
        elif p.endswith(".slk"):
            x, y = slk_rows(a), slk_rows(b)
            for i in sorted((set(x) | set(y)) & ids):
                d = ["%s %s → %s" % (k, x.get(i, {}).get(k), y.get(i, {}).get(k)) for k in sorted(set(x.get(i, {})) | set(y.get(i, {})), key=str)
                     if x.get(i, {}).get(k) != y.get(i, {}).get(k)]
                if d:
                    out["numbers"].append("%s in %s: %s" % (i + (" «%s»" % mine[i] if mine.get(i) else ""), os.path.basename(p), "; ".join(d[:12])))
        elif "enUS" in p and p.endswith("Strings.txt") and "/Units/" in p:
            x, y = sections(a.decode("utf-8", "replace")), sections(b.decode("utf-8", "replace"))
            for i in sorted((set(x) | set(y)) & ids):
                u, v = {k.lower(): t for k, t in x.get(i, [])}, {k.lower(): t for k, t in y.get(i, [])}
                for k in sorted(set(u) | set(v)):
                    if u.get(k) != v.get(k) and "editorsuffix" not in k and "hotkey" not in k:
                        for n, (s, t) in enumerate(zip_long(split_levels(u.get(k, "")), split_levels(v.get(k, ""))), 1):
                            if s != t:
                                out["tooltips"].append((i, "%s %d" % (k, n), s, t, mine.get(i)))
                if i not in x and i not in mine:
                    out["unnamed"].append((i, v.get("name", "")))
        elif p.endswith(".j"):
            rx = r"(?m)^\s*(?:constant\s+)?(?:native|function)\s+(\w+)\s+(takes[^\n]*)"
            x, y = dict(re.findall(rx, a.decode("utf-8", "replace"))), dict(re.findall(rx, b.decode("utf-8", "replace")))
            for n in sorted(set(x) | set(y)):
                if x.get(n) != y.get(n):
                    out["api"].append("%s: %s" % (n, "new" if n not in x else "GONE" if n not in y else "%s → %s" % (x[n].strip(), y[n].strip())))
            body = r"(?ms)^\s*function\s+(\w+)\s+takes(.*?)^\s*endfunction"
            u, v = dict(re.findall(body, a.decode("utf-8", "replace"))), dict(re.findall(body, b.decode("utf-8", "replace")))
            inner = [n for n in sorted(set(u) & set(v)) if u[n] != v[n] and x.get(n) == y.get(n)]
            if inner:
                out["api"].append("%s works differently: %s" % (os.path.basename(p), ", ".join(inner[:40])))
        elif "CampaignInfo" in p or "GlobalStrings" in p:
            d = [l for l in difflib.unified_diff(a.decode("utf-8", "replace").splitlines(), b.decode("utf-8", "replace").splitlines(), lineterm="", n=0)][2:]
            d = [l for l in d if l[0] in "+-" and ("GlobalStrings" not in p or re.search(r"UNDEADRE|HUMANRE|_CIN_", l))]
            if d and "ruRU" not in p:
                out["menu"] += ["%s: %s" % (os.path.basename(p), l[:200]) for l in d[:40]]
        elif "ruRU" not in p:
            out["files"].append("%s changed" % p)
    return out


def zip_long(a, b):
    n = max(len(a), len(b))
    return zip(a + [""] * (n - len(a)), b + [""] * (n - len(b)))


def key_changes(old, new):
    """(recordings of our lines that are other files now, [other files we work with])"""
    a, b = common.read_json(old.keys, {}), common.read_json(new.keys, {})
    if not a or not b:
        return [], ["recordings, films and pictures were not compared: keys.json is missing for one of the versions"]
    lowa, lowb = {k.lower(): v for k, v in a.items()}, {k.lower(): v for k, v in b.items()}
    lines, seen = [], set()
    for key, c in common.CAMPAIGNS.items():
        for ln in common.read_json(common.work(c["voice"], "plan.json"), {"lines": []})["lines"]:
            for s in {ln["sound"], os.path.splitext(ln["sound"])[0] + ".ogg"} - {".ogg"}:
                for pre in ("war3.w3mod:_locales/enus.w3mod:", "war3.w3mod:"):
                    k = (pre + s).lower()
                    if lowa.get(k) != lowb.get(k) and ln["id"] not in seen:
                        seen.add(ln["id"])
                        lines.append((ln["map"], ln["id"], "gone" if k not in lowb else "new" if k not in lowa else "another recording"))
    rx = re.compile(r"sound/cinematics/a\dm|webui/loadingscreen/campaign/rebirth|webui/webms/fk_|outrore", re.I)
    files = ["%s: %s" % (k.split(":", 1)[1], "new" if k not in lowa else "gone" if k not in lowb else "changed")
             for k in sorted(set(lowa) | set(lowb)) if rx.search(k) and lowa.get(k) != lowb.get(k)]
    return lines, files


# ---------------------------------------------------------------- the report
def cut(t, n=220):
    t = common.plain(str(t)).replace("\n", " / ").replace("|", "/")
    return t if len(t) <= n else t[:n - 1] + "…"


def report(old, new, res, game, lines, art, check):
    out, p = [], lambda s="": out.append(s)
    voiced = {}
    for c in common.CAMPAIGNS.values():
        for ln in common.read_json(common.work(c["voice"], "plan.json"), {"lines": []})["lines"]:
            voiced.setdefault((ln["map"], ln.get("sid")), ln["id"])
    uk = {m: common.read_json(common.dialogue_file(m))["strings"] if common.dialogue_file(m) else {} for m in res}
    ntext = {m: ([x for x in r["texts"]["changed"]], r["texts"]["new"]) for m, r in res.items()}
    changed = sum(len(a) for a, _ in ntext.values())
    added = sum(len(b) for _, b in ntext.values())
    respoken = sorted({voiced[(m, k)] for m, (a, _) in ntext.items() for k, _, _ in a if (m, k) in voiced})
    fails = {m: [x for x in l if x.startswith("FAILS")] for m, l in check.items()}
    names = {m: [x for x in l if x.startswith("NAMES")] for m, l in check.items()}
    differs = {m: [x for x in l if x.startswith("DIFFERS")] for m, l in check.items()}
    count = lambda d: sum(len(x) for x in d.values())
    logic = {m: [c for c in r["script"] if c["kind"] == "logic"] for m, r in res.items()}

    p("# Changes from %s to %s" % (old.name, new.name))
    p()
    p("Made by `tools/fk/compare.py`. Changes that make no difference in the game (string numbers, numbers of the editor's helper functions, order) are left out.")
    p()
    p("## What is to be done")
    p()
    steps = []
    def step(kind, cond, text):
        if cond:
            steps.append({"kind": kind, "text": text.replace("**", "")})
            p("%d. %s" % (len(steps), text))
    step("patches", count(fails), "**%d patches do not find their place any more** (%s). Adapt them first, see \"Our patches\" below." % (count(fails), ", ".join(m for m in fails if fails[m])))
    step("names", count(names), "**Our code uses names that the script no longer has** in %s: see \"Our patches\"." % ", ".join(m for m in names if names[m]))
    step("numbers", count(differs), "%d numbers of the patches differ: look at each one, then `build.py main --accept`." % count(differs))
    touched = [m for m in res if any(c["subject"].startswith("saves") for c in logic[m])]
    step("saves", touched, "Code of the saves and jumps was changed in %s: read these changes, then run `simulate.py` in full." % ", ".join(touched))
    step("texts", changed + added, "%d texts in other words, %d new ones: `adopt.py %s --write` takes over everything that stayed and writes the list to translate." % (changed, added, new.name))
    step("voice", respoken, "%d voiced lines have another text: %s." % (len(respoken), ", ".join(respoken[:20]) + (" …" if len(respoken) > 20 else "")))
    step("english", lines, "%d English recordings are new: `voice_mix.py main` makes the mixes again after `--refresh-originals`." % len(lines))
    step("tooltips", [t for t in game["tooltips"] if t[4]], "%d English tooltips of heroes, items or abilities have changed that we translated: heroes_uk.json, objects_uk.json." % len([t for t in game["tooltips"] if t[4]]))
    step("unnamed", game["unnamed"], "%d objects are new and have no Ukrainian name yet." % len(game["unnamed"]))
    step("art", art, "%d films, tracks or pictures changed: `unpack.py --only loading cine menu --force`, then loading_draw.py and `voice_mix.py main` (closing film)." % len(art))
    step("nothing", not steps and any(r["script"] or r["files"] or r["objects"] for r in res.values()), "Nothing by hand: the build takes the changes from the new maps by itself. `adopt.py %s --write`, build, check, simulate." % new.name)
    if not steps:
        p("Nothing: no difference between the two versions.")
    p()
    p("## Overview")
    p()
    p("| Map | Logic | Numbers only | Texts only | Added | Taken out | Strings changed / new / gone | Objects | Files |")
    p("|---|---|---|---|---|---|---|---|---|")
    for m, r in res.items():
        s, t = r["script"], r["texts"]
        c = lambda **k: sum(all(x[a] == b for a, b in k.items()) for x in s)
        p("| %s | %d | %d | %d | %d | %d | %d / %d / %d | %d | %d |" % (m, c(what="changed", kind="logic"), c(kind="numbers"), c(kind="texts"), c(what="added"), c(what="removed"),
                                                                    len(t["changed"]), len(t["new"]), len(t["gone"]), len(r["objects"]), len(r["files"])))
    p()
    p("## Our patches on the new version")
    p()
    if not any(check.values()):
        p("All of them find their places, with the same numbers as before.")
    else:
        p("Found with the translation of today. After `adopt.py %s --write` run `patches.py` again: what came only from other string numbers (ENGLISH, some DIFFERS) is gone then." % new.name)
        p()
    for m, l in check.items():
        for x in l:
            p("* %s: %s" % (m, x))
    p()
    if any(game.values()) or art or lines:
        p("## The game outside the maps")
        p()
        for title, k in (("Balance and data of units, items, abilities that the campaign uses", "numbers"), ("Functions of the game", "api"), ("Campaign menu", "menu"), ("Other files", "files")):
            if game[k]:
                p("**%s**" % title)
                p()
                out.extend("* " + cut(x, 400) for x in game[k][:80])
                if len(game[k]) > 80:
                    p("* … and %d more" % (len(game[k]) - 80))
                p()
        if game["tooltips"]:
            p("**English names and tooltips** (bold: we have a translation that must follow)")
            p()
            for i, k, a, b, mine in game["tooltips"][:120]:
                p("* %s `%s` %s: %s → %s" % ("**%s**" % (mine or i) if mine else i, i, k, cut(a, 160) or "–", cut(b, 160) or "–"))
            p()
        if game["unnamed"]:
            p("**New objects without a Ukrainian name**: " + ", ".join("`%s` %s" % x for x in game["unnamed"]))
            p()
        if art:
            p("**Films, tracks, pictures**")
            p()
            out.extend("* " + x for x in art)
            p()
        if lines:
            p("**English recordings**: " + ", ".join("%s (%s)" % (i, w) for _, i, w in lines))
            p()
    for m, r in res.items():
        if not (r["script"] or r["texts"]["changed"] or r["texts"]["new"] or r["texts"]["gone"] or r["objects"] or r["files"] or any(r["sounds"])):
            continue
        p("## %s" % m)
        p()
        by = collections.defaultdict(lambda: collections.defaultdict(list))
        for c in r["script"]:
            by[c["subject"]][c["feature"]].append(c)
        if by:
            p("**Script** (line by line: [%s.diff](%s.diff))" % (m, m))
            p()
        order = [s for s, _ in script_diff.SUBJECTS] + ["other"]
        for s in sorted(by, key=order.index):
            p("*%s*" % (s[0].upper() + s[1:]))
            p()
            for f, cs in sorted(by[s].items()):
                marks = ["%s%s%s" % (c["what"], " (%s)" % c["kind"] if c["what"] == "changed" else "", ": " + cut(c["details"], 260) if c["details"] else "") for c in cs]
                p("* `%s` %s" % (f, "; ".join(dict.fromkeys(marks))))
            p()
        t = r["texts"]
        if t["changed"] or t["new"] or t["gone"]:
            p("**Texts**")
            p()
            for k, a, b in t["changed"]:
                p("* %d%s other words: %s → %s" % (k, " (voiced: %s)" % voiced[(m, k)] if (m, k) in voiced else "", cut(a), cut(b)))
            out.extend("* %d new: %s" % (k, cut(b)) for k, b in t["new"])
            out.extend("* %d gone%s: %s" % (k, "" if str(k) in uk[m] else " (never shown)", cut(a, 120)) for k, a in t["gone"])
            p()
        if any(r["sounds"]):
            p("**Sounds** new: %s; no longer used: %s" % (", ".join(map(os.path.basename, r["sounds"][0])) or "–", ", ".join(map(os.path.basename, r["sounds"][1])) or "–"))
            p()
        if r["objects"]:
            p("**Units, items, abilities of the map**")
            p()
            out.extend("* %s: %s" % (cut(w, 120), cut("; ".join(d), 500)) for w, d in r["objects"][:100])
            p()
        if r["files"]:
            p("**Other files of the map** (taken over by the build as they are)")
            p()
            kinds = collections.defaultdict(list)
            for f, w in r["files"]:
                kinds[next((k for rx, k in MEMBERS if re.search(rx, f, re.I)), "other")].append("%s %s" % (f, w))
            out.extend("* %s: %s" % (k, cut(", ".join(x), 400)) for k, x in kinds.items())
            p()
    return "\n".join(out).rstrip() + "\n", steps


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("old", nargs="?")
    ap.add_argument("new", nargs="?")
    ap.add_argument("--maps", nargs="+")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) // 2))
    a = ap.parse_args()
    if a.old and not a.new:
        a.old, a.new = None, a.old
    old, name = common.Version(a.old), a.new or common.newest()
    if not name:
        sys.exit("only %s is unpacked. After an update of the game: python tools/fk/unpack.py" % old.name)
    new = common.Version(name)
    maps = a.maps or [m for c in common.CAMPAIGNS.values() for m in c["maps"]]
    for v in (old, new):
        if v.ready(maps):
            sys.exit("%s: not decrypted yet: %s\nThe owner of the game runs prepare.py (docs/FK_MAIN_REFERENCE.md section 2)" % (v.name, ", ".join(v.ready(maps))))
    other = [m for m in maps if old.home(m) != new.home(m)]
    print("%d of %d maps are other files: %s" % (len(other), len(maps), ", ".join(other) or "none"), flush=True)
    api = lambda v: [open(os.path.join(v.api, n), "rb").read() for n in ("common.j", "Blizzard.j")]
    with concurrent.futures.ProcessPoolExecutor(a.jobs) as pool:
        run = {m: pool.submit(compare_map, m, old.spec, new.spec) for m in other}
        # the patches of an unchanged map can only fail if the functions of the game are other ones
        check = patches.submit(pool, new.spec, maps if api(old) != api(new) else other)
        game, (lines, art) = game_changes(old, new, maps), key_changes(old, new)
        res = {m: run[m].result() if m in run else NOTHING for m in maps}
        check = {m: check[m].result() if m in check else [] for m in maps}
    out = os.path.join(new.dir, "changes")
    os.makedirs(out, exist_ok=True)
    for p in glob.glob(os.path.join(out, "*.diff")):
        os.remove(p)
    for m, r in res.items():
        if r["script"]:
            with open(os.path.join(out, m + ".diff"), "w", encoding="utf-8") as f:
                for c in sorted(r["script"], key=lambda c: (c["subject"], c["feature"])):
                    f.write("=== %s %s   [%s] %s\n%s\n\n" % (c["what"], c["name"], c["subject"], c["details"], "\n".join(c["diff"])))
    text, steps = report(old, new, res, game, lines, art, check)
    common.write_json(os.path.join(out, "summary.json"), {"old": old.name, "new": new.name, "maps": other, "steps": steps})      # for update.py
    open(os.path.join(out, "report.md"), "w", encoding="utf-8").write(text)
    print(text[:text.index("## Our patches")].split("\n", 4)[4].strip())
    print("\n" + os.path.join(out, "report.md"))


if __name__ == "__main__":
    main()
