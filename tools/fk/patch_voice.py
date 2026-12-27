"""Patch 6 of a map script: three voices for every line, VO1 English, VO2 English with Ukrainian over it, VO3 Ukrainian.

main:     voice_modes(), every map; UndeadRE01 asks for the mode, the others read it from the cache UA_FKVO.w3v
prologue: HumanRE01 has the three modes and the question (prologue_modes), the other maps the mix alone (prologue_mix)

The files come from <voice folder>/mix and /uk (voice_mix.py), the list of the lines from plan.json (voice_plan.py). Lines without
a recording keep the original in every mode. The lines inside the model cinematics: patch_films.py.
"""
import collections, glob, json, math, os, re, subprocess

from common import MAPS, PREFIX

# --- voice modes (--vo-modes): English / voice-over mix / Ukrainian only, chosen in game -------------------------------
VO_PATH = "Sound\\Dialogue\\FK_UA\\%s\\%s.ogg"          # %s = mix | uk, line id
# map -> the first QueuedTriggerAddBJ of its init trigger: from there on the start queue waits for the player's choice
VO_START = {"HumanRE01": "gg_trg_Cinematic_01_Play_CS_Q"}
VO_SAMPLE = {"HumanRE01": "HRE01-M015-020-GAREK"}   # «Я хочу битися за Лордерон...» (6 s, no spoiler)
VO_BLOCK = re.compile(r'^  (gg_snd_\w+) = CreateSound\("([^"]+)"(.*)\n((?:  \w+\(\1, .*\n)*)', re.M)
FKVO_LUA = r"""
-- FK UA: voice mode (1 = English, 2 = English + Ukrainian voice-over, 3 = Ukrainian only), kept in a game cache
FKVO = {mode = %(mode)d, lines = {}, byId = {}, cine = true}
FKVO_NAMES = {"лише англійська", "закадровий переклад (англійська + ШІ українська)", "лише ШІ українська"}
FKVO_DESC = {"тільки оригінальні аудіо [АНГЛ]", "закадровий переклад [АНГЛ + ШІ УКР]", "тільки українською [ШІ УКР]"}
FKVO_TAG = {"VO1 [ТІЛЬКИ АНГЛ]", "VO2 [АНГЛ + ШІ УКР]", "VO3 [ТІЛЬКИ УКР]"}
FKVO_BUTTON = {"ТІЛЬКИ АНГЛ", "АНГЛ + ШІ УКР", "ТІЛЬКИ УКР"}
-- en, mix, uk: a sound, or a function that makes it when the mode is first used (the main campaign has up to 180 lines a map);
-- en = false: the map has no sound of its own and plays the file by its path
function FKVO_Reg(id, set, en, mix, uk, paths)
  local l = {set, en, mix, uk, paths = paths}
  FKVO.lines[#FKVO.lines + 1] = l
  FKVO.byId[id] = l
  set(FKVO_Get(l, FKVO.mode + 1))
end
function FKVO_Get(l, k)
  if type(l[k]) == "function" then l[k] = l[k]() end
  return l[k] or nil
end
function FKVO_Cache()
  if FKVO.cache == nil then FKVO.cache = InitGameCache("%(cache)s.w3v") end
  return FKVO.cache
end
function FKVO_SetMode(m, save)
  FKVO.mode = m
  for _, l in ipairs(FKVO.lines) do l[1](FKVO_Get(l, m + 1)) end
  if save then
    StoreInteger(FKVO_Cache(), "vo", "mode", m)
    SaveGameCache(FKVO_Cache())
  end
end
function FKVO_Say(text, secs)
  DisplayTimedTextToForce(GetPlayersAll(), secs, text)
end
function FKVO_List()
  local t = "Режими озвучення (напишіть у чат):"
  for m = 1, 3 do
    t = t .. "\n|cffffcc00VO" .. m .. "|r - " .. FKVO_DESC[m] .. (FKVO.mode == m and " |cff32CD32(зараз)|r" or "")
  end
  return t
end
-- the sample line in the current mode; returns its length in seconds (0 if there is none)
-- every call cuts the line still playing (vo1, vo2, vo3 typed fast: each one starts its own mode's take); the start
-- waits a moment, as a sound stopped and started again in the same instant may not restart
function FKVO_PlaySample()
  local l = FKVO.byId[FKVO.sample]
  if not l then return 0 end
  for k = 2, 4 do StopSound(FKVO_Get(l, k), false, false) end
  FKVO.sgen = (FKVO.sgen or 0) + 1
  local my, h = FKVO.sgen, FKVO_Get(l, FKVO.mode + 1)
  TimerStart(CreateTimer(), 0.05, false, function()
    DestroyTimer(GetExpiredTimer())
    if my == FKVO.sgen then StartSound(h) end
  end)
  return GetSoundDuration(h) / 1000.0 + 0.05
end
-- FK cinematics run on the map's own CinematicStudio: the map enters CinematicModeBJ once at init and never leaves it,
-- so bj_cineModeAlreadyIn stays true for the whole mission and tells nothing
function FKVO_InCinematic()
  return (CinematicStudio ~= nil and CinematicStudio.CurrentCinematic ~= nil) or udg_IsInCinematic == true
end
function FKVO_Choose(m)
  FKVO_SetMode(m, true)
  if FKVO.pending then
    FKVO.pending(m)
  else
    FKVO_Say("|cff32CD32Активовано режим:|r " .. FKVO_NAMES[m] .. ".\n" .. FKVO_List(), 15)
    if not FKVO_InCinematic() then FKVO_PlaySample() end
  end
end
function FKVO_Chat()
  local t = CreateTrigger()
  for i = 0, bj_MAX_PLAYERS - 1 do TriggerRegisterPlayerChatEvent(t, Player(i), "", false) end
  TriggerAddAction(t, function()
    local s = string.lower((string.gsub(GetEventPlayerChatString(), "%%s", "")))
    if s == "vo" then
      FKVO_Say(FKVO_List(), 15)
    elseif s == "vo1" or s == "vo2" or s == "vo3" then
      FKVO_Choose(tonumber(string.sub(s, 3)))
    end
  end)
end
function FKVO_HintTrigger()
  local t = CreateTrigger()
  TriggerAddAction(t, function()
    StartSound(bj_questHintSound)
    FKVO_Say("|cff32CD32ПІДКАЗКА|r - Озвучення можна змінити будь-коли, написавши в чат «VO1», «VO2» або «VO3»; «VO» - показати всі режими.\n" .. FKVO_List(), 20)
    PolledWait(udg_Timing_HintDelay or 5)
    QueuedTriggerRemoveBJ(GetTriggeringTrigger())
  end)
  return t
end
function FKVO_Show(sample, after)
  -- as CSW (WC2HumanAct1 CreateDialogChoice): a dialog stays hidden in cinematic mode, so leave it, hide the HUD
  -- (ShowInterface off - the dialog still shows; EnableUserControl keeps the cursor) and black out the world ("the game
  -- has not started yet"); after the choice put everything back as the map's init trigger left it (cinematic mode on,
  -- fog + black mask on). Step 1: pick vo1..vo3; step 2: the sample line plays in that mode, then a dialog titled
  -- with the mode: listen again / switch to one of the other two (plays the sample again) / start the game.
  local fog, mask = IsFogEnabled(), IsFogMaskEnabled()
  -- warm the sample's three takes up: start them muted and stop them before the dialog shows (see FKVO_Ask)
  local ls = FKVO.byId[sample]
  if ls and ls.paths then
    for k = 2, 4 do SetSoundVolume(FKVO_Get(ls, k), 0) StartSound(ls[k]) end
    TimerStart(CreateTimer(), 0.2, false, function()
      DestroyTimer(GetExpiredTimer())
      for k = 2, 4 do StopSound(ls[k], false, false) SetSoundVolume(ls[k], ls.paths.vol or 127) end
    end)
  end
  -- FKVO.cine = false (UndeadRE01): the map is not in cinematic mode here, its first film switches it on
  if FKVO.cine then CinematicModeBJ(false, GetPlayersAll()) end
  ShowInterface(false, 0.0)
  CinematicFadeBJ(bj_CINEFADETYPE_FADEOUT, 0.0, "ReplaceableTextures\\CameraMasks\\Black_mask.blp", 0, 0, 0, 0)
  local d1, d2 = DialogCreate(), DialogCreate()
  DialogSetMessage(d1, "РЕЖИМ ОЗВУЧЕННЯ")
  local b1 = {}
  for m = 1, 3 do b1[m] = DialogAddButton(d1, "VO" .. m .. " " .. FKVO_BUTTON[m], 48 + m) end
  local done, gen = false, 0
  local function show(d)
    if not done then
      ShowInterface(false, 0.0)
      EnableUserControl(true)
      DialogDisplay(GetLocalPlayer(), d, true)
    end
  end
  local function step2(m)
    -- a fresh dialog each time: its message names the mode
    DialogDisplay(GetLocalPlayer(), d1, false)
    DialogDisplay(GetLocalPlayer(), d2, false)
    DialogClear(d2)
    DialogSetMessage(d2, "ОБРАНО " .. FKVO_BUTTON[m])
    FKVO.b_listen = DialogAddButton(d2, "ПРОСЛУХАТИ ЯК ЗВУЧИТЬ", 0)
    FKVO.b_to = {}
    for k = 1, 3 do
      if k ~= m then FKVO.b_to[k] = DialogAddButton(d2, "ЗМІНИТИ НА " .. FKVO_TAG[k], 0) end
    end
    FKVO.b_start = DialogAddButton(d2, "ГРАТИ З " .. FKVO_TAG[m], 0)
    -- the game is paused while a dialog is open: play the sample with no dialog up, then show step 2
    gen = gen + 1
    local my = gen
    local secs = FKVO_PlaySample()
    TimerStart(CreateTimer(), secs + 0.4, false, function()
      DestroyTimer(GetExpiredTimer())
      if my == gen then show(d2) end
    end)
  end
  local t = CreateTrigger()
  FKVO.pending = step2      -- vo1..vo3 typed in chat while the dialogs are up work like the buttons
  TriggerRegisterDialogEvent(t, d1)
  TriggerRegisterDialogEvent(t, d2)
  TriggerAddAction(t, function()
    local c = GetClickedButton()
    for m = 1, 3 do if c == b1[m] then FKVO_Choose(m) return end end
    local l = FKVO.byId[FKVO.sample]
    if l then for k = 2, 4 do StopSound(l[k], false, false) end end
    for k, b in pairs(FKVO.b_to) do if c == b then FKVO_Choose(k) return end end
    if c == FKVO.b_listen then
      step2(FKVO.mode)
    elseif c == FKVO.b_start then
      done = true
      FKVO.pending = nil
      DisableTrigger(t)
      DialogDisplay(GetLocalPlayer(), d2, false)
      if FKVO.cine then CinematicModeBJ(true, GetPlayersAll()) else ShowInterface(true, 0.0) end
      FogEnable(fog)
      FogMaskEnable(mask)
      CinematicFadeBJ(bj_CINEFADETYPE_FADEIN, 0.0, "ReplaceableTextures\\CameraMasks\\Black_mask.blp", 0, 0, 0, 0)
      after()
    end
  end)
  -- CinematicModeBJ(false) fades the HUD in over 0.5 s: show the dialog once that is over (CSW waits too)
  TimerStart(CreateTimer(), 0.6, false, function()
    DestroyTimer(GetExpiredTimer())
    show(d1)
  end)
end
function FKVO_Ask(sample, after)
  FKVO.sample = sample
  -- a sound never played before only loads on its first StartSound and stays silent: preload the sample's three
  -- takes, or the first VO1/VO2/VO3 of each mode would sometimes play nothing
  local l = FKVO.byId[sample]
  if l and l.paths then
    for _, f in ipairs(l.paths) do Preload(f) end
    PreloadEnd(0.5)
  end
  -- never block the mission: any script error here just starts it with the current mode
  local ok, err = pcall(function()
    local m = GetStoredInteger(FKVO_Cache(), "vo", "mode")
    if m >= 1 and m <= 3 then FKVO_SetMode(m, false) end
    FKVO_Chat()
  end)
  if not ok then FKVO_Say("FKVO: " .. tostring(err), 30) end
  -- dialogs do not work at map initialization: create and show it a moment later
  TimerStart(CreateTimer(), 0.5, false, function()
    DestroyTimer(GetExpiredTimer())
    local ok2, err2 = pcall(FKVO_Show, sample, after)
    if not ok2 then
      FKVO_Say("FKVO: " .. tostring(err2), 30)
      if FKVO.cine then CinematicModeBJ(true, GetPlayersAll()) end
      after()
    end
  end)
end
"""


def dialog_lua(b):
    """FKVO_LUA for this campaign: the mode of a new player, and "ШІ" in the names of the modes as long as the voices are made by AI."""
    t = FKVO_LUA % {"cache": PREFIX + "FKVO", "mode": b.campaign["voice_default"]}
    return t if b.campaign["voice_made_by"] == "ai" else t.replace("ШІ українськ", "українськ").replace("ШІ УКР", "УКР")


def ogg_ms(data):
    """Length of an Ogg Vorbis file in milliseconds: granule position of its last page / rate."""
    rate = int.from_bytes(data[data.index(b"\x01vorbis") + 12:][:4], "little")
    i = data.rindex(b"OggS")
    return -(-int.from_bytes(data[i + 6:i + 14], "little") * 1000 // rate)


# --- main campaign ---------------------------------------------------------------------------------------------------------
BLOCK = re.compile(r'^  (gg_snd_\w+) = CreateSound\("([^"]+)"(.*)\n((?:  \w+\(\1, .*\n)*)', re.M)
# UndeadRE01 asks for the mode as HumanRE01 does (FKVO_LUA); the other maps read it from the cache when they start and
# after every load, so a mode changed in one zone holds in all. Sounds are made when a mode is first used.
SAMPLE = "A1M1-T020-ANYA"
START = "gg_trg_Cinematic_01_Play_Q_CS"
VO_LUA = r"""
FKVO.cine = false
FKVO.paths = {%(paths)s}
function FKVO_Stored()
  FKVO.cache = nil                                  -- a loaded save knows the cache as it was then
  local m = GetStoredInteger(FKVO_Cache(), "vo", "mode")
  return m >= 1 and m <= 3 and m or nil
end
-- a file the script plays by its path, in the mode of now
function FKVO_Path(p)
  local l = FKVO.paths[p]
  return l and l[FKVO.mode] or p
end
function FKVO_NewSound(path, ms)
  local s = CreateSound(path, false, false, false, 10, 10, "DefaultEAXON")
  SetSoundChannel(s, 0)
  SetSoundVolume(s, 127)
  SetSoundDuration(s, ms)
  return s
end
FKVO_Main = main
function main()
  FKVO.mode = FKVO_Stored() or %(mode)d
  FKVO_Main()
%(late)s  local t = CreateTrigger()
  TriggerRegisterGameEvent(t, EVENT_GAME_LOADED)
  TriggerAddAction(t, function()
    TriggerSleepAction(1.0)                         -- after FKSV_Loaded, which reads the caches from the disk again
    local m = FKVO_Stored()
    if m ~= nil and m ~= FKVO.mode then FKVO_SetMode(m, false) end
  end)
%(chat)send
"""


def voice_modes(m, lua, b):
    """({member: bytes}, patched lua, report): every line of plan.json that has a take gets three variants (VO1 the
    original, VO2 mix/, VO3 uk/). Lines without a take keep the original in every mode."""
    work = b.voice
    lines = [l for l in json.load(open(os.path.join(work, "plan.json"), encoding="utf-8"))["lines"] if l["map"] == m]
    put, rep, late, paths = {}, collections.Counter(), "", []
    lit = lambda p: '"%s"' % p.replace("\\", "/")

    def takes(ln):
        out = []
        for kind in ("mix", "uk"):
            p = os.path.join(work, kind, ln["id"] + ".ogg")
            if not os.path.exists(p):
                rep["no take"] += 1
                return None
            rel, data = VO_PATH % (kind, ln["id"]), open(p, "rb").read()
            put[rel] = data
            out.append((rel, ogg_ms(data)))
        return out
    by_var = {l["var"]: l for l in lines if l["kind"] == "sound"}

    def block(k):
        var, path, rest, sets = k.groups()
        t = takes(by_var[var]) if var in by_var else None
        if not t:
            return k.group(0)
        make = []
        for rel, ms in t:
            copy = re.sub(r"(SetSoundDuration\(FKVO_S, )\d+\)", lambda d: "%s%d)" % (d.group(1), ms), sets.replace(var + ",", "FKVO_S,"))
            make.append("function()\n  local FKVO_S = CreateSound(%s%s\n%s  return FKVO_S end" % (lit(rel), rest, copy))
        vol = re.search(r"SetSoundVolume\(\w+, (\d+)\)", sets)
        rep["sounds"] += 1
        return k.group(0) + '  FKVO_Reg("%s", function(h) %s = h end, %s, %s, {"%s", %s, %s, vol = %s})\n' % (
            by_var[var]["id"], var, var, ", ".join(make), path, lit(t[0][0]), lit(t[1][0]), vol.group(1) if vol else "127")
    lua = BLOCK.sub(block, lua)
    for ln in lines:
        if ln["kind"] != "path":
            continue
        t = takes(ln)
        if not t:
            continue
        rep["by path"] += 1
        if ln["var"]:                                   # `local VO_x = gg_snd_x or "path"`, and the map has no gg_snd_x
            late += '  FKVO_Reg("%s", function(h) %s = h end, false, %s)\n' % (ln["id"], ln["var"], ", ".join(
                "function() return FKVO_NewSound(%s, %d) end" % (lit(rel), ms) for rel, ms in t))
        else:
            p = ln["sound"].replace("/", "\\\\")
            assert '"%s"' % p in lua, p
            paths.append('["%s"] = {false, %s, %s}' % (p, lit(t[0][0]), lit(t[1][0])))
            late += "".join("  Preload(%s)\n" % lit(rel) for rel, _ in t)
    if paths:
        lua, n = re.subn(r'SoundWizard\.Queue\("Glix", data\.sound,', 'SoundWizard.Queue("Glix", FKVO_Path(data.sound),', lua)
        assert n == 1
    chat = "  FKVO_Chat()\n"
    if m == "UndeadRE01" and SAMPLE in {l["id"] for l in lines}:
        a = "  QueuedTriggerAddBJ(%s, true)\n" % START
        i = j = lua.index(a, lua.index("function Trig_Initialization_Actions()"))
        while lua.startswith("  QueuedTriggerAddBJ(", j):
            j = lua.index("\n", j) + 1
        lua = (lua[:i] + '  FKVO_Ask("%s", function()\n' % SAMPLE + lua[i:j] +
               "  QueuedTriggerAddBJ(FKVO_HintTrigger(), true)\n  end)\n" + lua[j:])
        chat = ""                                       # FKVO_Ask listens to the chat itself
        rep["asks"] = 1
    lua += dialog_lua(b)
    lua += VO_LUA % {"paths": ",\n  ".join(paths), "late": late, "chat": chat, "mode": b.campaign["voice_default"]}
    return put, lua, dict(rep)


# --- prologue --------------------------------------------------------------------------------------------------------------

def prologue_mix(files, lua, vo_dir):
    """Replacement voice lines: <vo_dir>/<line id>.ogg (e.g. HRE01-C010-020-GAREK.ogg).
    Returns ({member: bytes}, patched lua, report). Each file goes in at the original sound path - found in the map's
    CreateSound call - and under every _Locales/<loc>.w3mod/ of the map, so a locale copy of the original in the game
    data never wins. The line's SetSoundDuration gets the new file's length: FK cinematics (CinematicStudio.PlayDialog)
    and PlayDialogueFromSpeakerEx wait for that hard-coded number, not for the file, and stop the previous line when the
    next starts - a longer voice-over would be cut off otherwise."""
    put, rep = {}, {}
    # the map's own locale folders + enUS (the map keeps English at its root, but the game data has an enUS voice copy)
    locs = sorted({os.path.basename(os.path.dirname(p)) for p in glob.glob(os.path.join(files, "_Locales", "*", "war3map.wts"))}
                  | {"enUS.w3mod"})
    for p in sorted(glob.glob(os.path.join(vo_dir, "*.ogg"))):
        lid = os.path.splitext(os.path.basename(p))[0]
        var = "gg_snd_" + lid.replace("-", "_")
        m = re.search(r'%s = CreateSound\("([^"]+)"' % re.escape(var), lua)
        if not m:
            continue                                     # a line of another map
        data, ms = open(p, "rb").read(), ogg_ms(open(p, "rb").read())
        rel = m.group(1).replace("/", "\\")
        if rel.lower().startswith("sound\\dialogue\\"):
            put[rel] = data
            for loc in locs:
                put["_Locales\\%s\\%s" % (loc, rel)] = data
        else:
            # a unit's own sound used as a dialogue line (Units/Human/Footman/FootmanWarcry1.flac ...): every footman
            # of the map plays that file, so only this sound handle is pointed at a file of ours
            rel = VO_PATH % ("mix", lid)
            put[rel] = data
            lua = lua.replace('%s = CreateSound("%s"' % (var, m.group(1)),
                              '%s = CreateSound("%s"' % (var, rel.replace("\\", "/")), 1)
        lua, n = re.subn(r"(SetSoundDuration\(%s, )(\d+)\)" % re.escape(var), lambda mm: "%s%d)" % (mm.group(1), ms), lua)
        rep[lid] = "%d ms%s" % (ms, "" if n else " (no SetSoundDuration found!)")
    no = [k for k, v in rep.items() if "!" in v]
    assert not no, "no SetSoundDuration: %s" % no
    return put, lua, {"sounds": len(rep)}


def prologue_modes(m, lua, vo_dir, b):
    """Three variants per voiced line, switchable in game: the original sound (English, unchanged CreateSound), the
    voice-over mix (<vo_dir>/<id>.ogg) and the Ukrainian take alone (<vo_dir>/../uk/<id>.ogg), each its own sound handle
    with its own SetSoundDuration. All uses read the gg_snd_ globals at call time (cinematics: `local VO_x = gg_snd_x`,
    PlayDialogueFromSpeakerEx ...), so a mode switch just reassigns the globals (FKVO_SetMode). The start queue of the
    init trigger waits for the choice dialog; a hint about the chat commands is queued after it."""
    uk_dir = os.path.join(os.path.dirname(os.path.abspath(vo_dir)), "uk")
    put, n = {}, 0

    def block(mm):
        nonlocal n
        var, path, rest, sets = mm.groups()
        lid = os.path.splitext(os.path.basename(path))[0]
        mix, uk = os.path.join(vo_dir, lid + ".ogg"), os.path.join(uk_dir, lid + ".ogg")
        if not (os.path.exists(mix) and os.path.exists(uk)):
            return mm.group(0)
        out = mm.group(0)
        for kind, f, tmp in (("mix", mix, "FKVO_M"), ("uk", uk, "FKVO_U")):
            rel = VO_PATH % (kind, lid)
            put[rel] = open(f, "rb").read()
            copy = sets.replace(var + ",", tmp + ",")
            copy = re.sub(r"(SetSoundDuration\(%s, )\d+\)" % tmp, lambda d: "%s%d)" % (d.group(1), ogg_ms(open(f, "rb").read())), copy)
            out += '  %s = CreateSound("%s"%s\n%s' % (tmp, rel.replace("\\", "/"), rest, copy)
        vol = re.search(r"SetSoundVolume\(%s, (\d+)\)" % re.escape(var), sets)
        out += '  FKVO_Reg("%s", function(h) %s = h end, %s, FKVO_M, FKVO_U, {"%s", "%s", "%s", vol = %s})\n' % (
            lid, var, var, path, (VO_PATH % ("mix", lid)).replace("\\", "/"), (VO_PATH % ("uk", lid)).replace("\\", "/"),
            vol.group(1) if vol else "127")
        n += 1
        return out

    lua = VO_BLOCK.sub(block, lua)
    start = "  QueuedTriggerAddBJ(%s, true)\n" % VO_START[m]
    i = lua.index(start)
    j = i
    while lua.startswith("  QueuedTriggerAddBJ(", j):
        j = lua.index("\n", j) + 1
    lua = (lua[:i] + '  FKVO_Ask("%s", function()\n' % VO_SAMPLE[m] + lua[i:j]
           + "  QueuedTriggerAddBJ(FKVO_HintTrigger(), true)\n  end)\n" + lua[j:])
    lua += dialog_lua(b)
    return put, lua, {"sounds": n, "asks": 1}


def apply(m, lua, b):
    if not b.voice:
        return {}, lua, None
    if m in MAPS:
        return voice_modes(m, lua, b)
    return prologue_modes(m, lua, os.path.join(b.voice, "mix"), b) if m in VO_START else prologue_mix(b.source.files(m), lua, os.path.join(b.voice, "mix"))
