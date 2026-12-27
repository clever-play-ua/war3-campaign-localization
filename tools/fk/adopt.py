"""Makes a new version of the game the one that is translated: takes over everything that stayed the same.

    python tools/fk/adopt.py <version>              # only says what would happen
    python tools/fk/adopt.py <version> --write      # does it
    python tools/fk/adopt.py <version> --undo       # everything back as it was before --write

  * dialogue_uk.json of every map: a Ukrainian text follows its English one, also under a new number; texts that are gone are taken out.
    A text in other words keeps the old translation for now, so nothing turns English;
  * <version>/changes/to_translate.json: what a translator must look at, with the old text, the Russian one and the place where it is
    used. Fill in "uk", then: python tools/fk/texts.py apply <that file>;
  * recordings of the lines in the model cinematics, whose file names hold the number of the string, are renamed, in the plan of the voices too;
  * the prologue's file of corrections is written anew with the new numbers;
  * config.json: "version" is the new one from now on.

Before it writes, all these files are copied to <version>/changes/before/. --undo puts them back; what they had become meanwhile is kept
in <version>/changes/undone/, and translations filled into to_translate.json are found again by the next --write.

Run compare.py first and read its report: this script knows nothing about logic. After it: translate, voice_plan.py, build.py, check.py,
simulate.py.
"""
import argparse, collections, os, re, shutil, sys

import common, compare
from common import plain


def places(version, m):
    """{string id: [functions of the script or objects that use it]}"""
    out, fn = collections.defaultdict(list), "script"
    for l in version.script(m).split("\n"):
        g = re.match(r"\s*(?:local )?function ([\w.:]+)|CinematicStudio\.CreateCinematic\(\"(\w+)", l)
        if g:
            fn = g.group(1) or "film " + g.group(2)
        for sid in re.findall(r'TRIGSTR_(\d+)|stringId = (\d+)', l):
            out[int(sid[0] or sid[1])].append(fn)
    files = version.files(m)
    for n in sorted(os.listdir(files)):
        if re.search(r"\.(w3u|w3t|w3a|w3h|w3b|w3d|w3q|w3i)$", n):
            for sid in re.findall(rb"TRIGSTR_(\d+)", open(os.path.join(files, n), "rb").read()):
                out[int(sid)].append(n)
    return {k: list(dict.fromkeys(v))[:4] for k, v in out.items()}


def carry(table, a, b):
    """The translation of a map under the numbers of its new version. `table` = {old id: entry}, `a`, `b` = English strings of the
    old and the new map. Returns ({new id: entry}, {old id: new id})."""
    pa, pb = {k: plain(v) for k, v in a.items()}, {k: plain(v) for k, v in b.items()}
    old, new = collections.defaultdict(list), collections.defaultdict(list)
    for k in sorted(pa):
        old[pa[k]].append(k)
    for k in sorted(pb):
        new[pb[k]].append(k)
    out, way = {}, {}
    for text, ids in old.items():
        if not text:
            for k in ids:
                if k in table and k in pb:
                    out[k], way[k] = table[k], k
            continue
        targets = new.get(text, [])
        stay = [k for k in ids if k in targets]                       # the same number, the same text
        pairs = [(k, k) for k in stay] + list(zip([k for k in ids if k not in stay], [k for k in targets if k not in stay]))
        for k, n in pairs:
            way[k] = n
            if k in table:
                out[n] = table[k]
        first = next((table[k] for k in ids if k in table), None)
        for n in targets[len(ids):]:                                 # one more place with a text we know
            if first is not None and n not in out and pa.get(n) != text:
                out[n] = first
    return out, way


PARTS = ("ua", "actors", "fx", "mix", "uk")                          # folders with files named after a line


def rename(moves):
    """Recordings get other names: [(voice folder, old id, new id)]. In two steps: a new name may be the old one of another line."""
    for part in PARTS:
        step = []
        for folder, x, y in moves:
            for ext in (".mp3", ".wav", ".ogg", ".flac"):
                p = common.work(folder, part, x + ext)
                if os.path.exists(p):
                    os.replace(p, p + ".moving")
                    step.append((p + ".moving", common.work(folder, part, y + ext)))
        for x, y in step:
            os.replace(x, y)


def written():
    """{name in the backup: path} of every file --write may change, apart from the names of recordings"""
    out = {"repo/" + os.path.relpath(p, common.REPO).replace("\\", "/"): p for c in common.CAMPAIGNS.values() for m in c["maps"] for p in [common.dialogue_file(m)] if p}
    out["config.json"] = common.CONFIG_FILE
    for c in common.CAMPAIGNS.values():
        out.update({"work/%s/%s" % (c["voice"], n): common.work(c["voice"], n) for n in ("plan.json", "takes.json", "made.json")})
    return {k: p for k, p in out.items() if os.path.exists(p)}


def keep(folder, moves):
    if os.path.exists(folder):
        shutil.rmtree(folder)
    files = written()
    for k, p in files.items():
        os.makedirs(os.path.dirname(os.path.join(folder, k)), exist_ok=True)
        shutil.copy2(p, os.path.join(folder, k))
    common.write_json(os.path.join(folder, "list.json"), {"files": files, "renamed": moves})


def undo(new):
    folder = os.path.join(new.dir, "changes", "before")
    if not os.path.exists(os.path.join(folder, "list.json")):
        sys.exit("nothing to undo: %s was not taken over (no %s)" % (new.name, folder))
    if common.CONFIG["version"] != new.name:
        sys.exit("nothing to undo: the version in use is %s" % common.CONFIG["version"])
    past = common.read_json(os.path.join(folder, "list.json"))
    keep(os.path.join(new.dir, "changes", "undone"), [])
    rename([(f, y, x) for f, x, y in past["renamed"]])
    for k, p in past["files"].items():
        shutil.copy2(os.path.join(folder, k), p)
    print("as it was before %s was taken over: %d files, %d names of recordings" % (new.name, len(past["files"]), len(past["renamed"])))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("version")
    ap.add_argument("--write", action="store_true")
    ap.add_argument("--undo", action="store_true")
    a = ap.parse_args()
    old, new = common.Version(), common.Version(a.version)
    if a.undo:
        return undo(new)
    if old.dir == new.dir:
        sys.exit("%s is the version in use" % new.name)
    maps = [m for c in common.CAMPAIGNS.values() for m in c["maps"]]
    if new.ready(maps):
        sys.exit("not decrypted yet: " + ", ".join(new.ready(maps)))
    known = {}                                                      # English text -> Ukrainian, from all maps
    for m in maps:
        p = common.dialogue_file(m)
        for x in (common.read_json(p)["strings"].values() if p else ()):
            known.setdefault(plain(x["en"]), x["uk"])
    fixes = {}
    for name in common.PROLOGUE["corrections"]:
        for x in common.read_json(common.work(name))["strings"]:
            fixes[(x["view"], int(x["string_id"]))] = x
    todo, files, ways, corrected, n = [], {}, {}, [], collections.Counter()
    for m in maps:
        en, now, ru = common.wts_strings(old.files(m)), common.wts_strings(new.files(m)), common.wts_strings(new.files(m), "ruRU")
        p = common.dialogue_file(m)
        data = common.read_json(p) if p else {"strings": {}}
        table = {int(k): v for k, v in data["strings"].items()}
        fix = {k: x for (view, k), x in fixes.items() if view == m}
        out, way = carry(table, en, now)
        out_fix, _ = carry(fix, en, now)
        ways[m] = way
        t, where = compare.text_changes(m, old, new), places(new, m)
        speaks = {int(y): plain(now.get(int(x), "")) for y, x in re.findall(r'SetDialogueTextKey\((?:\w+), "TRIGSTR_(\d+)"\)\n\s*SetDialogueSpeakerNameKey\(\w+, "TRIGSTR_(\d+)"', new.script(m))}
        for k, was, text in t["changed"]:
            src = next((i for i, v in en.items() if v == was and (i in table or i in fix)), None)
            if src is None:
                n["changed, but never shown to the player"] += 1
                continue
            if src in table:
                out[k] = table[src]
            if src in fix:
                out_fix[k] = fix[src]
            todo.append({"map": m, "id": k, "why": "other words", "en": text, "uk": "", "en_old": was, "uk_old": (fix.get(src) or table.get(src))["uk"],
                         "ru": plain(ru.get(k, "")), "speaker": speaks.get(k, ""), "used in": where.get(k, [])})
        for k, text in t["new"]:
            if k not in where:
                n["new, but used nowhere"] += 1
                continue
            todo.append({"map": m, "id": k, "why": "new", "en": text, "uk": known.get(plain(text), ""), "ru": plain(ru.get(k, "")),
                         "speaker": speaks.get(k, ""), "used in": where.get(k, [])})
        n["taken over"] += len(set(out) | set(out_fix))
        n["under another number"] += sum(x != y for x, y in way.items() if x in table or x in fix)
        n["gone"] += len([k for k in set(table) | set(fix) if k not in way and not any(x["map"] == m and x.get("en_old") == en.get(k) for x in todo)])
        if p:
            data["strings"] = {str(k): out[k] for k in (sorted(out) if list(table) == sorted(table) else out)}
            files[p] = data
        corrected += [dict(x, string_id=str(k)) for k, x in out_fix.items()]
    print("%d texts taken over (%d under another number), %d gone, %d to translate" % (n["taken over"], n["under another number"], n["gone"], len(todo)))
    for k in ("changed, but never shown to the player", "new, but used nowhere"):
        if n[k]:
            print("%d %s: left out" % (n[k], k))
    # recordings named after a string id
    moves = []
    for c in common.CAMPAIGNS.values():
        for ln in common.read_json(common.work(c["voice"], "plan.json"), {"lines": []})["lines"]:
            to = ways.get(ln["map"], {}).get(ln.get("sid"))
            if ln.get("kind") == "cin" and to not in (None, ln["sid"]):
                moves.append((c["voice"], ln["id"], ln["id"].replace("-%d" % ln["sid"], "-%d" % to)))
    if moves:
        print("%d recordings of film lines get other names" % len(moves))
    if not a.write:
        print("nothing written; to do it: --write")
        return
    keep(os.path.join(new.dir, "changes", "before"), moves)
    for p, data in files.items():
        common.write_json(p, data)
    if corrected:
        name = "fk-uk-prologue-%s.json" % new.name
        common.write_json(common.work(name), {"strings": corrected})
    lists = os.path.join(new.dir, "changes", "to_translate.json")
    for p in (lists, lists.replace("to_translate", "translated")):    # filled in before an --undo
        done = {(x["map"], x["en"]): x["uk"] for x in common.read_json(p, []) if x["uk"].strip()}
        for x in todo:
            x["uk"] = x["uk"] or done.get((x["map"], x["en"]), "")
    common.write_json(lists, todo)
    rename(moves)
    for folder in {f for f, _, _ in moves}:
        names = {x: y for f, x, y in moves if f == folder}
        p = common.work(folder, "plan.json")
        plan = common.read_json(p)
        for ln in plan["lines"]:
            ln["id"] = names.get(ln["id"], ln["id"])
            if ln.get("sid") is not None:
                ln["sid"] = ways.get(ln["map"], {}).get(ln["sid"], ln["sid"])
        common.write_json(p, plan)
        for p, indent in ((common.work(folder, "takes.json"), 1), (common.work(folder, "made.json"), 0)):
            if os.path.exists(p):
                common.write_json(p, {names.get(k, k): v for k, v in common.read_json(p).items()}, indent)
    t = open(common.CONFIG_FILE, encoding="utf-8").read()
    rel = os.path.relpath(new.dir, common.WORK).replace("\\", "/")
    t = re.sub(r'"version": "[^"]*"', '"version": "%s"' % new.name, t, 1)
    if new.name not in common.CONFIG["versions"]:
        t = re.sub(r'("versions": \{[^}]*)\}', lambda k: '%s, "%s": "%s"}' % (k.group(1), new.name, rel), t, 1)
    if corrected:
        t = re.sub(r'"corrections": \[[^\]]+\]', '"corrections": ["%s"]' % name, t, 1)
    open(common.CONFIG_FILE, "w", encoding="utf-8", newline="\n").write(t)
    print("written: %d maps, config.json: version %s" % (len(files), new.name))
    if todo:
        print("to translate: %s\nthen: python tools/fk/texts.py apply \"%s\"" % (lists, lists))
    print("next: update.py goes on by itself; one by one: patches.py, voice_plan.py main, voice_mix.py main, build.py main, check.py, simulate.py")


if __name__ == "__main__":
    main()
