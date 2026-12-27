"""Patch 2 of a map script: opens the entries of the campaign menu.

Problem: SetMissionAvailableBJ speaks to the menu of the DLC. A custom campaign opens an entry with ShowCustomCampaignButton
(counted from 1), and winning a map does not open the next one by itself.
"""
import re

from common import ACT1, ACT2, MAPS, MAIN

MENU = list(MAIN["menu"])


def entry_of(m):
    """Menu entry (0-based) a map belongs to: every zone of an act counts as the act."""
    return 0 if m in ACT1 else 1 if m in ACT2 else MENU.index(m)


def menu_buttons(m, lua):
    """Blizzard's SetMissionAvailableBJ(true, bj_MISSION_INDEX_RU0n) opens entry n of the DLC menu; a custom campaign
    needs ShowCustomCampaignButton(true, n + 1). Each map also shows the entries up to its own at the start, so a
    player who comes from a save (or a new version of the file) keeps them."""
    lua, n = re.subn(r"SetMissionAvailableBJ\(true, bj_MISSION_INDEX_RU0(\d)\)",
                     lambda k: "ShowCustomCampaignButton(true, %d)" % (int(k.group(1)) + 1), lua)

    def nxt(k):
        t = k.group(2)
        return k.group(0) if t not in MENU else "%sShowCustomCampaignButton(true, %d)\n%s" % (
            k.group(1), MENU.index(t) + 1, k.group(0))
    lua, n2 = re.subn(r'(?m)^(\s*)SetNextLevelBJ\("(\w+)\.w3x"\)', nxt, lua)
    own = "".join("  ShowCustomCampaignButton(true, %d)\n" % (k + 1) for k in range(entry_of(m) + 1))
    assert "  InitBlizzard()\n" in lua, m
    lua = lua.replace("  InitBlizzard()\n", "  InitBlizzard()\n" + own, 1)
    return lua, {"unlock": n, "next level": n2}


def campaign_buttons(m, lua, maps):
    """Unlocks missions in the custom campaign menu. Winning a map with SetNextLevelBJ + CustomVictoryBJ does not do it
    (2026-12-21: RE01 won, RE02 still locked); CSW calls ShowCustomCampaignButton(true, <1-based menu button>) before
    SetNextLevelBJ, and again at map start for its own and the earlier buttons. FK's SetMissionAvailableBJ(true,
    bj_MISSION_INDEX_RH0x) addresses Blizzard's DLC campaign, not a custom one."""
    n = 0

    def nxt(mm):
        nonlocal n
        target = mm.group(2)
        if target not in maps:
            return mm.group(0)
        n += 1
        return "%sShowCustomCampaignButton(true, %d)\n%s" % (mm.group(1), maps.index(target) + 1, mm.group(0))
    lua = re.sub(r'(?m)^(\s*)SetNextLevelBJ\("(\w+)\.w3x"\)', nxt, lua)
    own = "".join("  ShowCustomCampaignButton(true, %d)\n" % (k + 1) for k in range(maps.index(m) + 1))
    lua = lua.replace("  InitBlizzard()\n", "  InitBlizzard()\n" + own, 1)
    return lua, {"next level": n}


def apply(m, lua, b):
    lua, rep = menu_buttons(m, lua) if m in MAPS else campaign_buttons(m, lua, b.maps)
    return {}, lua, rep
