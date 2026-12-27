"""Texts of the game's own interface inside our maps: the panel with the hero's stats ("Health Regeneration", "Lifesteal %"...).

They belong to the game, not to the campaign (UI/FrameDef/GlobalStrings.fdf), so they stay in the language of the game. A map may replace them
in war3mapSkin.txt, section [FrameDef]; Blizzard does so itself (ARMORTIP_HERO in UndeadRE01). As there, the file only names strings of
war3map.wts. The texts: FK/ukUA/interface_uk.json. No file of the game is changed, and other campaigns keep their texts."""
import os, re

import common

TEXTS = os.path.join(common.REPO, "FK", "ukUA", "interface_uk.json")
SKIN, FIRST = "war3mapSkin.txt", 9001              # numbers of our strings: no map of the campaigns goes that far


def apply(files, taken=()):
    """({member: bytes}, {string id: text}, counts)"""
    texts = common.read_json(TEXTS)["frame_def"]
    path = os.path.join(files, SKIN)
    skin = open(path, encoding="utf-8-sig", newline="").read().replace("\r\n", "\n") if os.path.exists(path) else ""
    ids = dict(zip(texts, range(FIRST, FIRST + len(texts))))
    used = (set(common.wts_strings(files)) | set(taken)) & set(ids.values())
    assert not used, "string numbers already in use: %s" % sorted(used)
    double = [k for k in texts if re.search(r"(?m)^%s=" % k, skin)]
    assert not double, "the map sets these itself now: %s" % double
    lines = "".join("%s=TRIGSTR_%d\n" % x for x in ids.items())
    if "[FrameDef]\n" in skin:
        skin = skin.replace("[FrameDef]\n", "[FrameDef]\n" + lines, 1)
    else:
        skin = (skin.rstrip("\n") + "\n\n" if skin.strip() else "") + "[FrameDef]\n" + lines
    return {SKIN: skin.replace("\n", "\r\n").encode("utf-8")}, {i: texts[k]["uk"] for k, i in ids.items()}, {"labels": len(texts)}
