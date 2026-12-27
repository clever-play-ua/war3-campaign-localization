"""Finds and changes Ukrainian texts in all sources at once, and says which of them are spoken.

    python tools/fk/texts.py find "Гарек"                          # a regular expression; --en searches the English texts
    python tools/fk/texts.py replace "Лексінгтон" "Лексінґтон"     # shows the hits; with --write it changes them
    python tools/fk/texts.py set UndeadRE01 4310 "Новий текст"     # one string of a map
    python tools/fk/texts.py apply <list.json>                     # a filled-in to_translate.json (adopt.py) or any list of {map, id, uk}
    python tools/fk/texts.py export <file.csv> [--maps ...]        # everything for a proofreader (Excel); "apply" takes the .csv back

The texts are in FK/ukUA/001_Forsaken_Kingdom: dialogue_uk.json of every map, heroes_uk.json, objects_uk.json, lua_literals_uk.json, and for
the prologue in 000_The_Last_Days_of_Lordaeron and in the corrections file of config.json. A line
marked "voiced" also has a recording: after a change of its words voice_status.py lists it as out of date. Then: build.py, install.py.

After a round of corrections search for the OLD form with "find": once seven corrections stayed in a list and never reached the game.
"""
import argparse, collections, csv, os, re, sys

import common
from common import plain

CODES = re.compile(r"\|c[0-9a-fA-F]{8}|\|r|\|n|%[ds]|<\w{4},[^>]+>|\n")


def voiced():
    """{(map, string id): line id}"""
    return {(x["map"], x.get("sid")): x["id"] for c in common.CAMPAIGNS.values()
            for x in common.read_json(common.work(c["voice"], "plan.json"), {"lines": []})["lines"]}


def walk(node, path=()):
    """Every text of a json file as (container, key, path)."""
    for k, v in (node.items() if isinstance(node, dict) else enumerate(node)):
        if isinstance(v, str):
            if k not in ("note", "en", "map", "locale", "kind", "view", "string_id"):
                yield node, k, path + (str(k),)
        elif isinstance(v, (dict, list)) and k != "also":          # "also" is a list of ids
            yield from walk(v, path + (str(k),))


def corrections(m):
    """Files that win over the dialogue_uk.json of map m, the last one first (config.json, only the prologue has one)."""
    return [common.work(n) for n in reversed(common.campaign_of(m)["corrections"])]


def sources():
    """(file, short name, its data)"""
    for n in common.PROLOGUE["corrections"]:
        yield common.work(n), "corrections", common.read_json(common.work(n))
    for m in [m for c in common.CAMPAIGNS.values() for m in c["maps"]]:
        p = common.dialogue_file(m)
        if p:
            yield p, m, common.read_json(p)
    for p in common.object_files() + [os.path.join(common.REPO, common.MAIN["texts"], "lua_literals_uk.json")]:
        yield p, ("prologue " if common.PROLOGUE["texts"] in p.replace("\\", "/") else "") + os.path.basename(p)[:-8], common.read_json(p)


def search(rx, english=False):
    for p, name, data in sources():
        for box, key, path in walk(data):
            text = box.get("en", "") if english and isinstance(box, dict) else box[key]
            if rx.search(text):
                yield p, name, data, box, key, path


def same_codes(old, new):
    """Colours, line breaks and places for numbers must be the same ones."""
    a, b = collections.Counter(x.lower() for x in CODES.findall(old)), collections.Counter(x.lower() for x in CODES.findall(new))
    return a == b


def put(rows):
    """Writes [{map, id, uk, en?}] into the maps. Returns how many were changed."""
    by, n, voice = collections.defaultdict(list), 0, voiced()
    for r in rows:
        by[r["map"]].append(r)
    for m, rs in by.items():
        for q in corrections(m):
            data = common.read_json(q)
            has = {str(int(s["string_id"])): s for s in data["strings"] if s["view"] == m}
            for r in [r for r in rs if str(int(r["id"])) in has and (r.get("uk") or "").strip()]:
                s, new = has[str(int(r["id"]))], r["uk"].replace("\r\n", "\n")
                rs.remove(r)
                if s["uk"] != new:
                    if (m, int(r["id"])) in voice and plain(s["uk"]) != plain(new):
                        print("  %s %s: voiced, the recording %s says the old words" % (m, r["id"], voice[(m, int(r["id"]))]))
                    s["uk"] = new
                    n += 1
            common.write_json(q, data)
        p = common.dialogue_file(m)
        if not rs:
            continue
        if not p:
            print("no dialogue_uk.json for", m)
            continue
        data, en = common.read_json(p), common.wts_strings(common.Version().files(m))
        for r in rs:
            k, new = str(int(r["id"])), (r.get("uk") or "").replace("\r\n", "\n")
            if not new.strip():
                continue
            was, english = data["strings"].get(k), r.get("en") or en.get(int(k))
            if int(k) not in en:
                print("  %s %s: the map has no such string, left out" % (m, k))
                continue
            if was and was["uk"] == new and was["en"] == english:
                continue
            if not same_codes(common.FACE.sub(r"\3", english or ""), new):
                print("  %s %s: colours, line breaks or numbers are not those of the English text, please look" % (m, k))
            data["strings"][k] = dict(was or {}, en=english, uk=new)
            n += 1
            if (m, int(k)) in voice and (not was or plain(was["uk"]) != plain(new)):
                print("  %s %s: voiced, the recording %s says the old words" % (m, k, voice[(m, int(k))]))
        data["strings"] = dict(sorted(data["strings"].items(), key=lambda x: int(x[0])))
        common.write_json(p, data)
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("find"); s.add_argument("what"); s.add_argument("--en", action="store_true")
    s = sub.add_parser("replace"); s.add_argument("old"); s.add_argument("new"); s.add_argument("--write", action="store_true")
    s = sub.add_parser("set"); s.add_argument("map"); s.add_argument("id"); s.add_argument("uk")
    s = sub.add_parser("apply"); s.add_argument("file")
    s = sub.add_parser("export"); s.add_argument("file"); s.add_argument("--maps", nargs="+")
    a = ap.parse_args()
    if a.cmd in ("find", "replace"):
        rx = re.compile(a.what) if a.cmd == "find" else re.compile(re.escape(a.old))
        voice, changed, n = voiced(), {}, 0
        for p, name, data, box, key, path in search(rx, getattr(a, "en", False)):
            name, sid = (box["view"], box["string_id"]) if name == "corrections" else (name, path[1] if path[0] == "strings" else "")
            line = voice.get((name, int(sid))) if sid else None
            text = box[key]
            if a.cmd == "replace":
                text = text.replace(a.old, a.new)
                if a.write:
                    old_data = changed.setdefault(p, data)
                    if old_data is not data:                         # another hit in the same file: change the same copy
                        for step in path[:-1]:
                            old_data = old_data[int(step) if isinstance(old_data, list) else step]
                        box = old_data
                    box[key] = text
            n += 1
            print("%s %s%s: %s" % (name, sid or ".".join(path), " [voiced %s]" % line if line else "", text.replace("\n", " / ")[:300]))
        for p, data in changed.items():
            common.write_json(p, data)
        print("%d texts%s" % (n, " changed" if changed else "" if a.cmd == "find" else ", nothing written (--write)"))
    elif a.cmd == "set":
        print("%d changed" % put([{"map": a.map, "id": a.id, "uk": a.uk}]))
    elif a.cmd == "apply":
        if a.file.lower().endswith(".csv"):
            rows = [{"map": r["map"], "id": r["id"], "uk": r["uk"]} for r in csv.DictReader(open(a.file, encoding="utf-8-sig", newline=""), delimiter=";")]
        else:
            rows = common.read_json(a.file)
        empty = [r for r in rows if not (r.get("uk") or "").strip()]
        print("%d changed, %d of %d still without a translation" % (put(rows), len(empty), len(rows)))
    else:
        voice = voiced()
        with open(a.file, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["map", "id", "voiced", "en", "ru", "uk"])
            for m in a.maps or common.MAPS:
                ru = common.wts_strings(common.Version().files(m), "ruRU")
                for k, x in common.read_json(common.dialogue_file(m))["strings"].items():
                    w.writerow([m, k, voice.get((m, int(k)), ""), plain(x["en"]), plain(ru.get(int(k), "")), x["uk"]])
        print(a.file)


if __name__ == "__main__":
    main()
