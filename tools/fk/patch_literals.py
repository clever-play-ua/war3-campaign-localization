"""Patch 5 of a map script: English texts written into the script itself (FK/ukUA/001_Forsaken_Kingdom/lua_literals_uk.json)."""
import json, os, re

from common import MAIN, MAPS, REPO, plain, wts_strings

LITERALS = os.path.join(REPO, MAIN["texts"], "lua_literals_uk.json")

# subtitle lines written into the script in English although the map has the string: without a sound of the World Editor
# (these four have none) CinematicStudio.PlayDialog shows the literal
DIALOG_LITERALS = {
    "UndeadRE02": ["We're under attack! Deathguards, to arms!"],
    "UndeadRE02_04": ["Lord Tyrosus! These Forsaken are under my protection.",
                      "Leonid, thank the Light you've returned! Then these undead...",
                      "It's our war as well. The Scarlet Crusade is sure to strike the Undercity again."],
}


def literal_ids(m, files):
    """{English literal: string id with the same text in the map}: looked up, so renumbered strings do no harm."""
    same = lambda t: plain(t).replace("’", "'")
    ids = {same(t): i for i, t in sorted(wts_strings(files).items(), reverse=True)}
    out = {t: ids.get(same(t)) for t in DIALOG_LITERALS.get(m, [])}
    assert None not in out.values(), "%s: no string for %s" % (m, [t for t, i in out.items() if i is None])
    return out


def lua_literals(m, lua, files):
    """English texts written into the script: quest headers chosen by the game locale (every locale entry gets the
    Ukrainian values, the client language does not matter), a few messages, unit names set by the script."""
    data, rep = json.load(open(LITERALS, encoding="utf-8")), {}
    q = data["quest_formats"]
    lit = lambda s: json.dumps(s, ensure_ascii=False)

    def table(k):
        body = k.group(2)
        for key in ("main", "optional", "completed", "dash"):
            body, a = re.subn(r'(?m)^(\s+%s = )"[^"\n]*"' % key, lambda x: x.group(1) + lit(q[key]), body)
            rep["quest_formats"] = rep.get("quest_formats", 0) + a
        for key in ("2", "3"):
            body, a = re.subn(r'(?m)^(\s+\[%s\] = )"[^"\n]*"' % key, lambda x: x.group(1) + lit(q[key]), body)
            rep["quest_formats"] = rep.get("quest_formats", 0) + a
        return k.group(1) + body + k.group(3)
    lua = re.sub(r"(?ms)^(local (?:A1QuestFormats|QM_QuestFormats) = \{\n)(.*?)(^\}\n)", table, lua)
    for en, uk in {**data["literals"], **data.get("per_map", {}).get(m, {})}.items():
        n = lua.count(lit(en))
        if n:
            lua = lua.replace(lit(en), lit(uk))
            rep[en.strip()] = n
    for en, sid in literal_ids(m, files).items():
        assert lua.count("%s, VO_" % lit(en)) == 1, (m, en)
        lua = lua.replace("%s, VO_" % lit(en), 'GetLocalizedString("TRIGSTR_%d"), VO_' % sid)
        rep["dialog"] = rep.get("dialog", 0) + 1
    for en, uk in data["names"].items():
        lua, n = re.subn(r'(Blz(?:SetUnitName|SetHeroProperName)\([^\n]*?, )%s\)' % re.escape(lit(en)),
                         lambda k: k.group(1) + lit(uk) + ")", lua)
        if n:
            rep[en] = n
    return lua, rep


def apply(m, lua, b):
    if m not in MAPS:
        return {}, lua, None
    lua, rep = lua_literals(m, lua, b.source.files(m))
    return {}, lua, rep
