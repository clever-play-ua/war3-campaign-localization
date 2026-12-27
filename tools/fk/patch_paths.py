"""Patch 1 of a map script: level paths, cache names, save folder, the one mistake of the decompiler.

Problem: Blizzard's scripts name the encrypted DLC maps (Campaign\\ForsakenKingdom\\X.w3xd). In a .w3n the next map is the bare
member name (X.w3x). Caches and the save folder get the prefix UA_, so the progress in the DLC itself is never touched.
Used by tools/fk_build.py too (the older way with loose maps), with other values for `folder` and `suffix`.
"""
import re

import common

CANON = {m.lower(): m for c in common.CAMPAIGNS.values() for m in c["maps"]}
BS2 = r"\\\\"   # regex for the two characters \\ as they appear inside a Lua string literal


# unluac mistake found by check_lua.py (2026-12-02, all 396 World Editor item-drop functions of 18 maps):
# the original `if canDrop and GetChangingUnit() ~= nil then canDrop = (GetChangingUnitPrevOwner() ==
# Player(PLAYER_NEUTRAL_AGGRESSIVE)) end` is decompiled as `canDrop = canDrop and false`, so a creep that changes owner
# (possession, charm) never drops its items. The replacement compiles to the original's instructions.
DROP_BROKEN = re.compile(r"(?m)^(\s*)if GetChangingUnit\(\) ~= nil then\n(\s*)canDrop = canDrop and false\n")
DROP_FIXED = (r"\1if canDrop and GetChangingUnit() ~= nil then\n"
              r"\2canDrop = GetChangingUnitPrevOwner() == Player(PLAYER_NEUTRAL_AGGRESSIVE)\n")


def fix_decompiler(src):
    """Repairs known unluac mistakes. Returns (source, number of repairs)."""
    return DROP_BROKEN.subn(DROP_FIXED, src)


def patch_lua(src, built, cache_prefix, folder="", suffix=".w3x"):
    """Returns (patched source, report dict). `built` = the maps of the campaign file; paths to other maps stay as they are."""
    rep = {}

    def count(name, n):
        rep[name] = rep.get(name, 0) + n

    src, n = fix_decompiler(src)
    count("decompiler_fix_item_drop", n)

    # SetNextLevelBJ("Campaign\\ForsakenKingdom\\X.w3xd") and any other literal full map path
    def full(m):
        canon = CANON.get(m.group(1).lower())
        if canon not in built:
            count("path_left_original:" + m.group(1), 1)
            return m.group(0)
        count("map_path", 1)
        return '"' + folder.replace("\\", "\\\\") + canon + suffix + '"'
    src = re.sub(r'"Campaign' + BS2 + r'forsakenkingdom' + BS2 + r'(\w+)\.w3xd"', full, src, flags=re.I)

    # hub map directory + extension (UndeadRE01: udg_ZoneMapPath/udg_ZoneMapExt; UndeadRE02: MapDirectory/MapExtension)
    local_dir_lit = '"' + folder.replace("\\", "\\\\") + '"'
    src, n = re.subn(r'(udg_ZoneMapPath = |MapDirectory = )"Campaign' + BS2 + r'ForsakenKingdom' + BS2 + '"',
                     lambda m: m.group(1) + local_dir_lit, src, flags=re.I)
    count("hub_dir", n)
    src, n = re.subn(r'(udg_ZoneMapExt = |MapExtension = )"\.w3xd"', lambda m: m.group(1) + '"' + suffix + '"', src)
    count("hub_ext", n)

    if cache_prefix:
        src, n = re.subn(r'((?:udg_Cache_HumanRE|udg_Cache_CampaignName) = )"HumanRE"',
                         lambda m: m.group(1) + '"' + cache_prefix + 'HumanRE"', src)
        count("cache_HumanRE", n)
        src, n = re.subn(r'"Campaigns\.w3v"', '"' + cache_prefix + 'Campaigns.w3v"', src)
        count("cache_Campaigns.w3v", n)
        # "Blizzard\\Zones" alone, after the World Editor test folder, or with a save name (UndeadRE01_04 -> hub)
        src, n = re.subn(r'("(?:CustomSaves/WorldEditTestMap/)?Blizzard' + BS2 + r')Zones(?="|' + BS2 + ')',
                         lambda m: m.group(1) + cache_prefix + 'Zones', src)
        count("zone_save_folder", n)
        src, n = re.subn(r'(udg_ZoneFolder(?:WEBoot)? = (?:udg_BlizzardFolder|\("CustomSaves/WorldEditTestMap/" \.\. udg_BlizzardFolder\)) \.\. )"Zones"',
                         lambda m: m.group(1) + '"' + cache_prefix + 'Zones"', src)
        count("zone_save_folder", n)
    return src, rep


def apply(m, lua, b):
    lua, rep = patch_lua(lua, set(b.maps), common.PREFIX)
    return {}, lua, rep
