"""Patch 3 of a map script: the saves of the zones (FKSV 2), only for the maps of act 1 and act 2.

Problem: the player walks between the maps of an act, and each map is saved when it is left. Blizzard's scheme loses whole acts
(one lost or damaged file); ours keeps every state in a file of its own. How it works: docs/FK_MAIN_REFERENCE.md section 9,
offline test: simulate.py.
"""
import json, os, re

from common import ACT1, ACT2, PREFIX

FKSV_LUA = r"""
-- FK UA: saves of the zones (maps of an act the player walks between).
-- Blizzard's scheme: one file per zone in Blizzard/Zones, copied to Blizzard/<name of the save>/ with every save of the
-- player and every checkpoint, deleted and copied back when a save is loaded. Players of the official campaign lose acts
-- that way: a file that is not found starts the hub, that is the whole act, anew; a damaged file blocks a lift for good;
-- a crash during a load leaves the folder empty. Here a zone that is left goes to a NEW file each time
-- (Blizzard/UA_Zones/z1_02-<n>.w3z), nothing is copied or deleted, and the map itself remembers which files belong to
-- its playthrough: a save or checkpoint, whatever its name, always finds its own zones.
-- The table travels to the next map in the cache file UA_FKSV.w3v.
FKSV = {dir = "CustomSaves/%(camp)s/", own = "%(map)s", ver = {}, log = {}}
FKSV.zones = {%(zones)s}
FKSV.back = %(back)d
FKSV_Exists, FKSV_Save, FKSV_Load, FKSV_Flag, FKSV_Copy, FKSV_Remove = SaveGameExists, SaveGame, LoadGame, IsMapFlagSet, CopySaveGame, RemoveSaveDirectory
function FKSV_Note(...)
%(note)s
end
-- Whether the natives add CustomSaves/<campaign>/ themselves is not documented: look in both places.
function FKSV_At(p)
  if FKSV_Exists(p) then return p end
  if FKSV_Exists(FKSV.dir .. p) then return FKSV.dir .. p end
  return nil
end
-- "Blizzard\UA_Zones\UndeadRE01_02.w3z" -> "UndeadRE01_02"; nil for any other path
function FKSV_Zone(p)
  return string.match(p, "UA_Zones[\\/](Undead[%%w_]+)%%.w3z$")
end
function FKSV_File(z, n)
  return "Blizzard\\UA_Zones\\z" .. string.sub(z, 10) .. "-" .. I2S(n) .. ".w3z"
end
function FKSV_Cache()
  ReloadGameCachesFromDisk()
  return InitGameCache("UA_FKSV.w3v")
end
-- A file that was to be loaded and never came up (the game fell back to the menu or crashed) is not tried a third time.
function FKSV_Tries(c, z, n)
  return GetStoredInteger(c, "tries", z .. "-" .. I2S(n))
end
-- The newest file of a zone in this playthrough that is there and opens
function FKSV_Newest(z)
  local l = FKSV.ver[z] or {}
  local c = nil
  for i = #l, 1, -1 do
    local f = FKSV_At(FKSV_File(z, l[i]))
    if f ~= nil then
      c = c or FKSV_Cache()
      if FKSV_Tries(c, z, l[i]) < 2 then return f, l[i], i < #l end
    end
  end
  return nil, 0, #l > 0
end
-- A number is never used twice, also when its file was deleted: an old save would open a zone of another playthrough.
function FKSV_Free(z)
  local l, n = FKSV.ver[z] or {}, GetStoredInteger(FKSV_Cache(), "last", z) + 1
  if #l > 0 and l[#l] >= n then n = l[#l] + 1 end
  while n < 5000 and FKSV_At(FKSV_File(z, n)) ~= nil do n = n + 1 end
  return n
end
-- The table for the next map. msg: 0 = nothing, 1 = an older save of the zone was taken, 2 = the zone starts anew,
-- 3 = no way: back where we were
function FKSV_Tell(msg, z, n)
  local c = FKSV_Cache()
  FlushStoredMission(c, "zones")
  for _, k in ipairs(FKSV.zones) do
    StoreString(c, "zones", k, table.concat(FKSV.ver[k] or {}, ","))
  end
  StoreInteger(c, "zones", "there", 1)
  StoreInteger(c, "zones", "msg", msg)
  if FKSV.new ~= nil then
    FlushStoredInteger(c, "tries", FKSV.new)
    StoreInteger(c, "last", FKSV.own, FKSV.ver[FKSV.own][#FKSV.ver[FKSV.own]])
  end
  FKSV.new = nil
  if z ~= nil then
    StoreInteger(c, "tries", z .. "-" .. I2S(n), FKSV_Tries(c, z, n) + 1)
    StoreString(c, "zones", "opens", z .. "-" .. I2S(n))
  end
  SaveGameCache(c)
end
function FKSV_Read()
  local c = FKSV_Cache()
  if GetStoredInteger(c, "zones", "there") ~= 1 then                              -- the file is gone: keep what the map knows
    FKSV_Note("no table")
    return 0
  end
  for _, k in ipairs(FKSV.zones) do
    FKSV.ver[k] = {}
    for n in string.gmatch(GetStoredString(c, "zones", k) or "", "%%d+") do table.insert(FKSV.ver[k], math.tointeger(tonumber(n))) end
  end
  local msg = GetStoredInteger(c, "zones", "msg")
  local z = GetStoredString(c, "zones", "opens")
  if z ~= nil and z ~= "" then FlushStoredInteger(c, "tries", z) end
  FlushStoredString(c, "zones", "opens")
  FlushStoredInteger(c, "zones", "msg")
  SaveGameCache(c)
  FKSV_Note("arrived", msg, z)
  return msg
end
function FKSV_Say(s)
  DisplayTimedTextToPlayer(Player(1), 0.0, 0.0, 40.0, "|cffff4040УВАГА|r: " .. s)
end
FKSV_TEXT = {
  %(texts)s
}
-- Leaving: this zone goes to a new file. FKSV.travel stays true in that file: it tells a jump back from a load by the player.
function FKSV_Out()
  local n = FKSV_Free(FKSV.own)
  FKSV.ver[FKSV.own] = FKSV.ver[FKSV.own] or {}
  table.insert(FKSV.ver[FKSV.own], n)
  while #FKSV.ver[FKSV.own] > 8 do table.remove(FKSV.ver[FKSV.own], 1) end
  FKSV.travel = true
  FKSV.new = FKSV.own .. "-" .. I2S(n)
  return FKSV_File(FKSV.own, n), n
end
function SaveGameExists(p)
  local z = FKSV_Zone(p)
  local f = nil
  if z ~= nil then f = FKSV_Newest(z) else f = FKSV_At(p) end
  FKSV_Note("exists", p, f)
  return f ~= nil
end
function LoadGame(p, scores)
  local z = FKSV_Zone(p)
  if z == nil then return FKSV_Load(FKSV_At(p) or p, scores) end
  local f, n, older = FKSV_Newest(z)
  FKSV_Note("load", p, f)
  if f == nil then
    FKSV_Say(FKSV_TEXT[3])
    return
  end
  FKSV_Tell(older and 1 or 0, z, n)
  FKSV_Load(f, scores)
end
function LoadGameBJ(p, scores)
  LoadGame(p, scores)
end
function SaveAndLoadGameBJ(save, load, scores)
  local z = FKSV_Zone(load)
  local f, n, older = FKSV_Newest(z)
  local own = FKSV_Out()
  FKSV_Note("save+load", own, f)
  FKSV_Tell(older and 1 or 0, z, n)
  FKSV_Save(own)
  FKSV_Load(f, scores)
end
function SaveAndChangeLevelBJ(save, level, scores)
  local z = string.gsub(level, "%%.w3x$", "")
  local own, n = FKSV_Out()
  FKSV_Note("save+level", own, level)
  if z == FKSV.zones[1] then
    -- The hub has been left in every playthrough, so its file is lost. Opened as a level it would begin the act anew
    -- with heroes of the first level: stay here instead, the heroes come back from the cache.
    local c = InitGameCache("%(cache)s")
    StoreInteger(c, "%(key)s", "TransitionTargetArea", 1)
    StoreInteger(c, "%(key)s", "TransitionSource", FKSV.back)
    SaveGameCache(c)
    FKSV_Tell(3, FKSV.own, n)
    FKSV_Save(own)
    FKSV_Load(FKSV_At(own) or own, scores)
    return
  end
  FKSV_Tell(#(FKSV.ver[z] or {}) > 0 and 2 or 0, nil, 0)
  FKSV_Save(own)
  ChangeLevel(level, scores)
end
-- The copies of Blizzard's scheme are not needed
function RemoveSaveDirectory(p)
  if string.find(p, "UA_Zones", 1, true) then return true end
  return FKSV_Remove(p)
end
function RemoveSaveDirectoryBJ(p)
  return RemoveSaveDirectory(p)
end
function CopySaveGame(a, b)
  if string.find(a .. b, "UA_Zones", 1, true) then return true end
  return FKSV_Copy(a, b)
end
function CopySaveGameBJ(a, b)
  return CopySaveGame(a, b)
end
-- The maps tell a jump back from a load by the player only by this flag (act 1). If it stayed set in a save made after a
-- jump, a load by the player would bring the heroes in from the cache a second time.
function IsMapFlagSet(f)
  if f == MAP_RELOADED then return FKSV_Flag(f) and (FKSV.travel == true or FKSV.jumped == true) end
  return FKSV_Flag(f)
end
-- An exit used twice at once (act 1; act 2 has its own lock): the second thread sleeps in the save of the zone, wakes
-- when the player comes back and throws them out again. So one jump at a time, and none without a target. The lock opens
-- after a minute: if a jump comes to nothing, the exits must work again.
FKSV_Queue = QueuedTriggerAddBJ
function FKSV_Unlock()
  FKSV.leaving = false
end
function QueuedTriggerAddBJ(t, check)
  if t ~= nil and t == gg_trg_Zone_Begin_MiniCinematic_Q then
    if FKSV.leaving or udg_TransitionTarget == 0 then
      FKSV_Note("second exit", udg_TransitionTarget)
      return false
    end
    FKSV.leaving = true
    FKSV.lock = FKSV.lock or CreateTimer()
    TimerStart(FKSV.lock, 60.0, false, FKSV_Unlock)
  end
  return FKSV_Queue(t, check)
end
function FKSV_Loaded()
  FKSV.jumped = FKSV_Flag(MAP_RELOADED) and FKSV.travel == true
  FKSV.travel = false
  if FKSV.jumped then
    udg_TransitionTarget = 0
    FKSV_Unlock()
    if FKSV.lock ~= nil then PauseTimer(FKSV.lock) end
  end
  local msg = 0
  if FKSV.jumped then
    msg = FKSV_Read()
    TriggerSleepAction(3.0)
  else
    -- "restart" reads the table from the cache, also when it is pressed right after the load; the race keeps the cache open,
    -- so leave it alone there
    if FKSV.own ~= "UndeadRE01_04" then FKSV_Tell(0, nil, 0) end
    TriggerSleepAction(3.0)
    for _, z in ipairs(FKSV.zones) do
      local l = FKSV.ver[z] or {}
      if z ~= FKSV.own and #l > 0 and FKSV_At(FKSV_File(z, l[#l])) == nil then msg = 4 end
    end
    FKSV_Note("loaded by the player", msg)
  end
  if msg > 0 then FKSV_Say(FKSV_TEXT[msg]) end
end
FKSV_Main = main
function main()
  local t = CreateTrigger()
  TriggerRegisterGameEvent(t, EVENT_GAME_LOADED)
  TriggerAddAction(t, FKSV_Loaded)
  local msg = 0
  if FKSV.own ~= FKSV.zones[1] then msg = FKSV_Read() end
  FKSV_Main()
  if msg > 0 then
    local w = CreateTimer()
    TimerStart(w, 8.0, false, function() FKSV_Say(FKSV_TEXT[msg]) DestroyTimer(w) end)
  end
end
"""
# shown to the player when a zone save fails; 1-4 = FKSV_TEXT
FKSV_TEXTS = [
    "останнє збереження цієї зони не відкрилося, тож узято попереднє. Герої та завдання лишилися при вас.",
    "збереження цієї зони не відкрилося, тож вона починається від початку. Герої та завдання лишилися при вас.",
    "збереження Підмістя не знайдено, тож перехід скасовано. Завантажте попереднє збереження гри.",
    "на диску бракує збережень інших зон цього проходження. Краще завантажте інше збереження.",
]
# <campaign>\Blizzard\UA_Zones\z1_02-1234 must stay within 43 characters (xgm.guru/p/wc3/transitions-tutorial)
MAX_CAMPAIGN = 43 - len("\\Blizzard\\UA_Zones\\z1_02-1234")
# test builds: every call goes to Documents\Warcraft III\CustomMapData\FK_UA\zones_<map>_<n>.txt, so a failed jump can be
# read from the disk afterwards. The number keeps each write in its own file (a rewritten one may be cached).
FKSV_LOG = r"""  local t = {}
  for i = 1, select("#", ...) do t[i] = tostring((select(i, ...))) end
  FKSV.log[#FKSV.log + 1] = table.concat(t, " | ")
  FKSV.n = (FKSV.n or 0) + 1
  PreloadGenClear()
  PreloadGenStart()
  for i = math.max(1, #FKSV.log - 60), #FKSV.log do Preload(string.sub(string.gsub(FKSV.log[i], "\\", "/"), 1, 250)) end
  PreloadGenEnd("FK_UA\\zones_%(map)s_" .. (FKSV.n %% 40) .. ".txt")"""


def zone_saves(m, lua, campaign, log=False):
    """The saves of the zones; `campaign` = file name of the .w3n without extension. Only maps that travel."""
    if m not in ACT1 + ACT2:
        return lua, None
    assert re.search(r'SaveAndLoadGameBJ|LoadGameBJ', lua), m
    assert len(campaign) <= MAX_CAMPAIGN and re.fullmatch(r"[A-Za-z0-9_-]+", campaign), (
        "the file name of the campaign becomes a folder of the zone saves: latin letters, at most %d characters" % MAX_CAMPAIGN)
    lua, n = re.subn(r'"CustomSaves/WorldEditTestMap/', '"CustomSaves/%s/' % campaign, lua)
    act = ACT1 if m in ACT1 else ACT2
    lit = lambda x: json.dumps(x, ensure_ascii=False)
    key = re.search(r'(?:udg_TransitionKey = |GameCacheMissionKey = )"(\w+)"', lua)
    cache = set(re.findall(r'"(\w*Campaigns\.w3v)"', lua))         # the maps' own cache, with the prefix of the build
    assert len(cache) == 1, (m, cache)
    lua += FKSV_LUA % {"camp": campaign, "map": m, "cache": cache.pop(), "zones": ", ".join(lit(z) for z in act), "key": key.group(1) if key else "-",
                       "back": 3 if m == "UndeadRE02_04" else 1,        # the zone whose arrival place serves a jump that is called off
                       "texts": ",\n  ".join(map(lit, FKSV_TEXTS)), "note": FKSV_LOG % {"map": m} if log else "  -- (log off)"}
    return lua, {"editor path": n}


def apply(m, lua, b):
    if m not in ACT1 + ACT2:
        return {}, lua, None
    lua, rep = zone_saves(m, lua, os.path.splitext(b.file)[0], b.log_saves)
    return {}, lua, rep
