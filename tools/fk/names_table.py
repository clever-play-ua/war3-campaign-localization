"""docs/FK_MAIN_NAMES.md: every name of the campaign, English and Ukrainian, from the data of the build.

    python tools/fk/names_table.py            # after changes of names in the *_uk.json files or loading_draw.LABELS
"""
import collections, os, pickle

import common, loading_draw
from common import plain, read_json
from fk_heroes import split_levels, unquote

HEAD = """# Forsaken Kingdom: all names, English and Ukrainian

The main campaign first; at the end what only the prologue has.
Made by `python tools/fk/names_table.py` from the data of the build (the `*_uk.json` sources, `loading_draw.LABELS`) and the
game's own English strings. Do not edit by hand: change the source and run the script again. Rules and approved choices:
[FK_MAIN_REFERENCE.md](FK_MAIN_REFERENCE.md), section 13. English names that begin with "Item" are Blizzard's internal ones, the player
never sees them.
"""


def english():
    """{object id: {field: text}} of the game's enUS strings"""
    out = {}
    for (loc, _), sections in pickle.load(open(common.work("main_translation", "gs.pkl"), "rb"))["files"].items():
        if loc == "enUS":
            for k, v in sections.items():
                out.setdefault(k, {}).update({a.lower(): b for a, b in v})
    return out


def cell(t):
    return plain(t).replace("|n", " / ").replace("|", "\\|")


def group(rows):
    """The same name for several ids: one line."""
    d = {}
    for i, a, b in rows:
        d.setdefault((a, b), []).append(i)
    return [(a or "–", b, ", ".join("`%s`" % x for x in ids)) for (a, b), ids in d.items()]


def main():
    en, out = english(), []
    texts = os.path.join(common.REPO, common.MAIN["texts"])
    h, o = (read_json(os.path.join(texts, n)) for n in ("heroes_uk.json", "objects_uk.json"))
    e = lambda i, k: cell(unquote(split_levels(en.get(i, {}).get(k, ""))[0]))

    def table(title, head, rows):
        out.extend(["## " + title, "", "| " + " | ".join(head) + " |", "|" + "---|" * len(head)])
        out.extend("| " + " | ".join(r) + " |" for r in rows)
        out.append("")

    speakers = collections.defaultdict(collections.Counter)
    for m in common.MAPS:
        p = common.dialogue_file(m)
        t = read_json(p)["strings"]
        for l in read_json(p.replace("ukUA", "enUS").replace("dialogue_uk", "dialogue"))["lines"]:
            x = t.get(str(l["speaker_string_id"]))
            if x:
                speakers[x["en"].strip()][x["uk"].strip()] += 1
    ids = ("English", "Ukrainian", "Ids")
    table("Speakers", ids[:2], [(cell(a), ", ".join(b)) for a, b in sorted(speakers.items())])
    table("Places on the loading screens", ids[:2], [(k, " ".join(v[2])) for k, v in loading_draw.LABELS.items()])
    table("Skills of the heroes", ids, group((i, e(i, "name"), cell(x["name"])) for i, x in h["abilities"].items()))
    table("Talents", ("Id", "English", "Ukrainian"), [("`%s`" % i, e(i, "tip") or e(i, "name"), cell(x["name"])) for i, x in h["talents"].items()])
    table("Buffs", ids, group((i, e(i, "bufftip"), cell(x["name"])) for i, x in {**h["buffs"], **o["buffs"]}.items()))
    table("Other abilities", ids, group((i, e(i, "name"), cell(x["name"])) for i, x in o["abilities"].items()))
    both = lambda *names: " / ".join(filter(None, names))
    table("Units: kind or title / own name", ids, group((i, both(e(i, "name"), e(i, "propernames")), cell(both(x["unam"], x.get("upro"))))
                                                       for i, x in {**h["units"], **o["units"]}.items()))
    table("Items", ("Id", "English", "Ukrainian"), sorted((("`%s`" % i, e(i, "name"), cell(x["name"])) for i, x in o["items"].items()), key=lambda r: r[1]))
    q = read_json(os.path.join(common.REPO, common.PROLOGUE["texts"], "objects_uk.json"))
    table("Prologue: skills", ids, group((i, e(i, "name"), cell(x["name"])) for i, x in q["abilities"].items()))
    table("Prologue: talents", ("Id", "English", "Ukrainian"), [("`%s`" % i, e(i, "tip") or e(i, "name"), cell(x["name"])) for i, x in q["talents"].items()])
    table("Prologue: buffs", ids, group((i, e(i, "bufftip"), cell(x["name"])) for i, x in q["buffs"].items()))
    table("Prologue: units", ids, group((i, both(e(i, "name"), e(i, "propernames")), cell(both(x["unam"], x.get("upro")))) for i, x in q["units"].items()))
    table("Prologue: items", ("Id", "English", "Ukrainian"), sorted((("`%s`" % i, e(i, "name"), cell(x["name"])) for i, x in q["items"].items()), key=lambda r: r[1]))
    p = os.path.join(common.REPO, "docs", "FK_MAIN_NAMES.md")
    open(p, "w", encoding="utf-8", newline="\n").write(HEAD + "\n" + "\n".join(out).rstrip() + "\n")
    print(p, len(out), "lines")


if __name__ == "__main__":
    main()
