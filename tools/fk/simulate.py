"""Offline test of the jumps between the maps of the main campaign (docs/FK_MAIN.md section 4, FK_MAIN_REFERENCE.md section 12).

    python tools/fk/simulate.py --voice                           # full: all tests in all modes, about 10 minutes
    python tools/fk/simulate.py --voice --fast                    # only the tests that a change can concern, in modes 1 and 4
    python tools/fk/simulate.py --voice --control                 # does every test notice its own fault? 2 minutes
    python tools/fk/simulate.py --test 1 2 --mode 1 -v            # some of them, with the log
    python tools/fk/simulate.py --version 3.0.2.12345 ...         # with the maps of another version of the game

Runs the real map scripts (patched as in the build) in Lua 5.3 on a small model of the game: triggers, sleeps, timers,
units, groups, game caches and saved games on a "disk". Blizzard.j is translated to Lua, natives that the model does not
know return a neutral value of their type. A saved game is the history of its map (every input and every answer of the
"disk"): the first load goes on with the living Lua state, later ones replay the history into a new one, so a save can be
loaded as often as in the game. Random numbers and pairs() are made repeatable for that.
The path of the save natives inside a custom campaign is not documented, so every test runs in six modes:
1 = all of them add CustomSaves/<campaign>/, 2 = only SaveGame does, 3 = none, 4 = all but RemoveSaveDirectory (what
Blizzard's own second path "CustomSaves/WorldEditTestMap/..." for that native points to), 5 = 4 and CopySaveGame refuses
to overwrite a file, 6 = 4 and the flag MAP_RELOADED stays set in every save made after a jump.

--fast: every passed test is noted in <work>/cache/simulate.json with a fingerprint of all it depends on: the scripts of the maps it opened,
the strings these asked for, the functions of the game, this file. The model leaves nothing to chance, so with the same fingerprint
the result is the same, and the test is not run again. Other texts, pictures or sounds therefore cost nothing, another script costs the tests
that open its map. An interrupted full run goes on with: --fast --mode 1 2 3 4 5 6. Before a release: a full run.

It does not replace the test in the game: no pathing, no fights, no pictures, no real save files.
"""
import argparse, concurrent.futures, hashlib, json, os, re, sys, time
import lupa
from lupa import lua53

import common, patch_go, patch_menu, patch_texts, patches


# ---------------------------------------------------------------- JASS -> Lua
def expr(s):
    out, i = [], 0
    for part in re.split(r'("(?:\\.|[^"\\])*")', s):
        if part.startswith('"'):
            out.append(part)
            continue
        part = re.sub(r"'(.{4})'", r'FourCC("\1")', part)
        part = re.sub(r"\$([0-9A-Fa-f]+)", r"0x\1", part)
        part = part.replace("!=", "~=")
        part = re.sub(r"\bnull\b", "nil", part)
        part = re.sub(r"\bfunction\s+(\w+)", r"\1", part)
        out.append(part)
    return "".join(out)


def strip_comment(line):
    q, i = False, 0
    while i < len(line):
        c = line[i]
        if c == "\\" and q:
            i += 2
            continue
        if c == '"':
            q = not q
        elif not q and line.startswith("//", i):
            return line[:i]
        i += 1
    return line


DEF = {"integer": "0", "real": "0.0", "boolean": "false", "string": '""'}


def jass2lua(text):
    """Blizzard.j / the globals of common.j as Lua source, and {native: return type}."""
    out, nat, glob = [], {}, False
    for raw in text.replace("\r", "").split("\n"):
        l = re.sub(r"\b(end|repeat|until|do|in|while|for|break|goto)\b", r"\1_", strip_comment(raw).strip()) if '"' not in raw \
            else strip_comment(raw).strip()
        if not l:
            continue
        m = re.match(r"(?:constant\s+)?native\s+(\w+)\s+takes\s+(.*?)\s+returns\s+(\w+)", l)
        if m:
            nat[m[1]] = m[3]
        elif l.startswith("type "):
            pass
        elif l == "globals":
            glob = True
        elif l == "endglobals":
            glob = False
        elif glob:
            m = re.match(r"(?:constant\s+)?(\w+)\s+(array\s+)?(\w+)\s*(?:=\s*(.*))?$", l)
            t, arr, n, v = m[1], m[2], m[3], m[4]
            out.append("%s = %s" % (n, "__jarray(%s)" % DEF.get(t, "nil") if arr else expr(v) if v else DEF.get(t, "nil")))
        elif re.match(r"(?:constant\s+)?function\s", l):
            m = re.match(r"(?:constant\s+)?function\s+(\w+)\s+takes\s+(.*?)\s+returns", l)
            a = "" if m[2] == "nothing" else ", ".join(p.split()[-1] for p in m[2].split(","))
            out.append("function %s(%s)" % (m[1], a))
        elif l in ("endfunction", "endif", "endloop"):
            out.append("end")
        elif l == "loop":
            out.append("while true do")
        elif l.startswith("exitwhen"):
            out.append("if %s then break end" % expr(l[8:]))
        elif l.startswith("local "):
            m = re.match(r"local\s+(\w+)\s+(array\s+)?(\w+)\s*(?:=\s*(.*))?$", l)
            out.append("local %s = %s" % (m[3], "__jarray(%s)" % DEF.get(m[1], "nil") if m[2] else expr(m[4]) if m[4] else "nil"))
        elif l.startswith("set "):
            out.append(expr(l[4:]))
        elif l.startswith("call "):
            out.append(expr(l[5:]))
        elif l.startswith("return"):
            out.append("do return %s end" % expr(l[6:]))
        elif re.match(r"(if|elseif)\b", l) or l == "else":
            out.append(expr(l))
        elif l.startswith("debug"):
            pass
        else:
            raise SystemExit("JASS line: " + l)
    return "\n".join(out), nat


# ---------------------------------------------------------------- the model
PRELUDE = r"""
local OPS = 2000000000
print = function() end
local unpack = table.unpack
getmetatable("").__add = function(a, b) return tostring(a) .. tostring(b) end
function __jarray(d) return setmetatable({}, {__index = function() return d end}) end
function FourCC(s) return (string.unpack(">I4", s)) end
SIM = {time = 0.0, queue = {}, seq = 0, errors = {}, id = 0x100000, reloaded = false, saved = {}, loaded = {}, over = false, unknown = {}}
local ctx = {}
local seed = 20261226
function math.random(a, b)
  seed = (seed * 1103515245 + 12345) % 2147483648
  local r = (seed >> 8) / 8388608
  if a == nil then return r end
  if b == nil then a, b = 1, a end
  return a + math.floor(r * (b - a + 1))
end
local HM = {__tostring = function(h) return h.t .. ": 0x" .. string.format("%08x", h.id) end}
local rawtype = type
local function H(t, o) o = o or {}; SIM.id = SIM.id + 1; o.t = t; o.id = SIM.id; return setmetatable(o, HM) end
function type(x) if rawtype(x) == "table" and getmetatable(x) == HM then return "userdata" end return rawtype(x) end
SIM.H = H
-- the order of pairs() depends on addresses: a replay needs always the same one
local rawpairs = pairs
local function rank(k) local t = rawtype(k); if t == "table" then return "z", getmetatable(k) == HM and k.id or 0 end return t, k end
local function before(a, b) local x, i = rank(a); local y, j = rank(b); if x ~= y then return x < y end if x == "boolean" or x == "function" then return false end return i < j end
function pairs(t)
  local m = getmetatable(t); if rawtype(m) == "table" and m.__pairs then return rawpairs(t) end
  local l, n, kind = {}, 0, nil
  for k in next, t do n = n + 1; l[n] = k; local x = rawtype(k); if kind == nil then kind = x elseif kind ~= x then kind = "mixed" end end
  if kind == "number" or kind == "string" then table.sort(l) elseif n > 1 then table.sort(l, before) end
  local i = 0
  return function() while true do i = i + 1; local k = l[i]; if k == nil then return nil end local v = t[k]; if v ~= nil then return k, v end end end, t, nil
end
function SIM.err(where, e) SIM.errors[#SIM.errors + 1] = where .. ": " .. tostring(e) end
local function at(d, f) SIM.seq = SIM.seq + 1; SIM.queue[#SIM.queue + 1] = {t = SIM.time + d, n = SIM.seq, f = f} end
SIM.at = at
local function resume(co, c, name)
  local old = ctx; ctx = c
  debug.sethook(co, function() error("too long: endless loop?", 2) end, "", OPS)
  local ok, d = coroutine.resume(co)
  ctx = old
  if not ok then SIM.err(type(name) == "userdata" and SIM.nameof(name) or name, debug.traceback(co, tostring(d), 0):gsub("\n%s*", " < "):sub(1, 420)) return end
  if coroutine.status(co) ~= "dead" then at(d, function() resume(co, c, name) end) end
end
local function thread(f, c, name) resume(coroutine.create(f), c, name) end
SIM.thread = thread
function SIM.run(sec, limit)
  local stop = SIM.time + sec
  SIM.steps = 0
  while not SIM.over do
    if limit and SIM.steps >= limit then return end
    local b
    for i, e in ipairs(SIM.queue) do if b == nil or e.t < SIM.queue[b].t or e.t == SIM.queue[b].t and e.n < SIM.queue[b].n then b = i end end
    if b == nil or SIM.queue[b].t > stop then break end
    local e = table.remove(SIM.queue, b)
    SIM.time = math.max(SIM.time, e.t)
    SIM.steps = SIM.steps + 1
    e.f()
  end
  if not SIM.over then SIM.time = stop end
end
local function copy(c, more) local o = {}; for k, v in pairs(c) do o[k] = v end; for k, v in pairs(more or {}) do o[k] = v end; return o end
function TriggerSleepAction(d) if coroutine.isyieldable() then coroutine.yield(math.max(d or 0, 0.0)) end end

-- triggers
function CreateTrigger() return H("trigger", {a = {}, c = {}, on = true, ev = 0, ex = 0}) end
function TriggerAddAction(t, f) local a = H("action", {f = f}); t.a[#t.a + 1] = a; return a end
function TriggerRemoveAction(t, a) for i, x in ipairs(t.a) do if x == a then table.remove(t.a, i) return end end end
function TriggerClearActions(t) t.a = {} end
function TriggerAddCondition(t, c) t.c[#t.c + 1] = c; return c end
function TriggerRemoveCondition(t, a) for i, x in ipairs(t.c) do if x == a then table.remove(t.c, i) return end end end
function TriggerClearConditions(t) t.c = {} end
function DestroyTrigger(t) if t then t.on = false; t.a = {}; t.dead = true end end
function EnableTrigger(t) if t then t.on = true end end
function DisableTrigger(t) if t then t.on = false end end
function IsTriggerEnabled(t) return t ~= nil and t.on end
function GetTriggerEvalCount(t) return t.ev end
function GetTriggerExecCount(t) return t.ex end
function ResetTrigger(t) t.ev = 0; t.ex = 0 end
local function bool(f) return H("boolexpr", {f = f}) end
Condition, Filter = bool, bool
function And(a, b) return bool(function() return a.f() and b.f() end) end
function Or(a, b) return bool(function() return a.f() or b.f() end) end
function Not(a) return bool(function() return not a.f() end) end
function DestroyBoolExpr() end DestroyCondition, DestroyFilter = DestroyBoolExpr, DestroyBoolExpr
local function test(e, more)
  if e == nil or e.f == nil then return true end
  local old = ctx; ctx = copy(old, more)
  local ok, r = pcall(e.f); ctx = old
  if not ok then SIM.err("condition", r) return false end
  return r ~= false and r ~= nil
end
function TriggerEvaluate(t)
  if t == nil then return false end
  t.ev = t.ev + 1
  for _, c in ipairs(t.c) do if not test(c, {trig = t}) then return false end end
  return true
end
local function nameof(t)
  for k, v in rawpairs(_G) do if v == t then return k end end
  return "trigger"
end
SIM.nameof = nameof
function TriggerExecute(t)
  if t == nil then return end
  t.ex = t.ex + 1
  local c = copy(ctx, {trig = t})
  for _, a in ipairs({unpack(t.a)}) do thread(a.f, c, t) end
end
function TriggerExecuteWait(t) TriggerExecute(t) end
function SIM.fire(t, more) if t.on and not t.dead then local old = ctx; ctx = copy(old, more); if TriggerEvaluate(t) then TriggerExecute(t) end ctx = old end end
function ExecuteFunc(n) thread(_G[n], copy(ctx), n) end
function GetTriggeringTrigger() return ctx.trig end
EVENTS = {}
local function reg(kind, t) EVENTS[kind] = EVENTS[kind] or {}; local l = EVENTS[kind]; l[#l + 1] = t; return H("event") end
function TriggerRegisterGameEvent(t, e) return reg(e, t) end
CHAT = {}
function TriggerRegisterPlayerChatEvent(t, p, s, exact) CHAT[#CHAT + 1] = {t = t, s = s, exact = exact} return H("event") end
function GetEventPlayerChatString() return ctx.chat or "" end
function SIM.chat(s) for _, c in ipairs(CHAT) do if c.exact and s == c.s or not c.exact and s:find(c.s, 1, true) then SIM.fire(c.t, {chat = s}) end end end
function SIM.event(e) for _, t in ipairs(EVENTS[e] or {}) do SIM.fire(t) end end

-- timers
function CreateTimer() return H("timer", {left = 0}) end
function TimerStart(t, d, per, f)
  t.run = (t.run or 0) + 1; local n = t.run
  t.d = d; t.finish = SIM.time + d; t.on = true
  local function tick()
    if t.run ~= n or t.dead then return end
    if per then t.finish = SIM.time + math.max(d, 0.02); at(math.max(d, 0.02), tick) else t.on = false end
    if f then thread(f, {timer = t}, "timer") end
    for _, tr in ipairs(t.trigs or {}) do SIM.fire(tr, {timer = t}) end
  end
  at(d, tick)
end
function PauseTimer(t) if t then t.run = (t.run or 0) + 1; t.left = math.max(0, (t.finish or 0) - SIM.time); t.on = false end end
function ResumeTimer(t) TimerStart(t, t.left or 0, false, nil) end
function DestroyTimer(t) if t then t.dead = true; t.run = (t.run or 0) + 1 end end
function TimerGetRemaining(t) return t.on and math.max(0.0, t.finish - SIM.time) or 0.0 end
function TimerGetElapsed(t) return (t.d or 0) - TimerGetRemaining(t) end
function TimerGetTimeout(t) return t.d or 0.0 end
function GetExpiredTimer() return ctx.timer end
function TriggerRegisterTimerExpireEvent(t, tm) tm.trigs = tm.trigs or {}; tm.trigs[#tm.trigs + 1] = t; return H("event") end
function TriggerRegisterTimerEvent(t, d, per)
  local function tick() if t.dead then return end SIM.fire(t); if per then at(math.max(d, 0.02), tick) end end
  at(math.max(d, 0.0), tick); return H("event")
end

-- math, strings
function I2R(i) return i + 0.0 end
function R2I(r) return r >= 0 and math.floor(r) or -math.floor(-r) end
function I2S(i) return tostring(math.tointeger(i) or i) end
function R2S(r) return string.format("%.3f", r) end
function R2SW(r, w, p) return string.format("%" .. w .. "." .. p .. "f", r) end
function S2I(s) return math.tointeger(tonumber(s) or 0) or 0 end
function S2R(s) return (tonumber(s) or 0) + 0.0 end
function StringLength(s) return s and #s or 0 end
function SubString(s, a, b) return s and string.sub(s, a + 1, b) or "" end
function StringCase(s, u) return u and string.upper(s) or string.lower(s) end
function StringHash(s) local h = 5381; for i = 1, #(s or "") do h = (h * 33 + s:byte(i)) % 2147483647 end return h end
local TEXT = {}
function GetLocalizedString(s) if s == nil then return nil end local v = TEXT[s] if v == nil then v = HOST.text(s) or s; TEXT[s] = v end return v end
function GetRandomInt(a, b) if b < a then a, b = b, a end return math.random(math.tointeger(a) or a, math.tointeger(b) or b) end
function GetRandomReal(a, b) return a + (b - a) * math.random() end
function Sin(x) return math.sin(x) end function Cos(x) return math.cos(x) end function Tan(x) return math.tan(x) end
function Asin(x) return math.asin(x) end function Acos(x) return math.acos(x) end function Atan(x) return math.atan(x) end
function Atan2(y, x) return math.atan(y, x) end function SquareRoot(x) return x > 0 and math.sqrt(x) or 0.0 end function Pow(a, b) return a ^ b end
function Deg2Rad(x) return math.rad(x) end function Rad2Deg(x) return math.deg(x) end
function MathRound(x) return math.floor(x + 0.5) end
function BlzBitOr(a, b) return a | b end function BlzBitAnd(a, b) return a & b end function BlzBitXor(a, b) return a ~ b end
function GetHandleId(h) return h and h.id or 0 end

-- players, forces
function GetBJMaxPlayers() return 24 end function GetBJMaxPlayerSlots() return 28 end function GetBJPlayerNeutralVictim() return 25 end
function GetBJPlayerNeutralExtra() return 26 end function GetPlayerNeutralPassive() return 27 end function GetPlayerNeutralAggressive() return 24 end
local P = {}
function Player(i) if P[i] == nil then P[i] = H("player", {n = i, st = {}, name = "Player " .. i}) end return P[i] end
function GetPlayerId(p) return p and p.n or -1 end
function GetPlayerState(p, s) return p.st[s] or 0 end
function SetPlayerState(p, s, v) p.st[s] = v end
function AdjustPlayerStateSimpleBJ(p, s, v) SetPlayerState(p, s, GetPlayerState(p, s) + v) end
local me = 1                                   -- the player: the map's config() says which one, 13 in act 3
function SetPlayerController(p, c) if c == MAP_CONTROL_USER then me = p.n end end
function GetLocalPlayer() return Player(me) end
function GetPlayerSlotState(p) return p.n == me and PLAYER_SLOT_STATE_PLAYING or PLAYER_SLOT_STATE_EMPTY end
function GetPlayerController(p) return p.n == me and MAP_CONTROL_USER or MAP_CONTROL_COMPUTER end
function GetPlayerName(p) return p.name end function SetPlayerName(p, n) p.name = n end
SIM.texts = {} function DisplayTimedTextToPlayer(p, x, y, d, s) SIM.texts[#SIM.texts + 1] = s end
function GetTriggerPlayer() return ctx.player or Player(me) end
function CreateForce() return H("force", {l = {}}) end
function ForceAddPlayer(f, p) for _, x in ipairs(f.l) do if x == p then return end end f.l[#f.l + 1] = p end
function ForceRemovePlayer(f, p) for i, x in ipairs(f.l) do if x == p then table.remove(f.l, i) return end end end
function ForceClear(f) f.l = {} end
function BlzForceHasPlayer(f, p) for _, x in ipairs(f.l) do if x == p then return true end end return false end
IsPlayerInForce = function(p, f) return BlzForceHasPlayer(f, p) end
function ForForce(f, fn) if f == nil then return end for _, p in ipairs({unpack(f.l)}) do local old = ctx; ctx = copy(old, {eplayer = p}); fn(); ctx = old end end
function GetEnumPlayer() return ctx.eplayer end function GetFilterPlayer() return ctx.eplayer end
function ForceEnumPlayers(f, b) f.l = {} for i = 0, 27 do if test(b, {eplayer = Player(i)}) then ForceAddPlayer(f, Player(i)) end end end
function ForceEnumAllies(f, p, b) f.l = {p} end function ForceEnumEnemies(f, p, b) f.l = {} end

-- places
function Location(x, y) return H("location", {x = x, y = y}) end
function MoveLocation(l, x, y) l.x, l.y = x, y end function RemoveLocation() end
function GetLocationX(l) return l and l.x or 0.0 end function GetLocationY(l) return l and l.y or 0.0 end
function Rect(a, b, c, d) return H("rect", {a, b, c, d}) end
function RectFromLoc(l, m) return Rect(l.x, l.y, m.x, m.y) end function RemoveRect() end
function SetRect(r, a, b, c, d) r[1], r[2], r[3], r[4] = a, b, c, d end
function MoveRectTo(r, x, y) local w, h = (r[3] - r[1]) / 2, (r[4] - r[2]) / 2; SetRect(r, x - w, y - h, x + w, y + h) end
function GetRectCenterX(r) return (r[1] + r[3]) / 2 end function GetRectCenterY(r) return (r[2] + r[4]) / 2 end
function GetRectMinX(r) return r[1] end function GetRectMinY(r) return r[2] end function GetRectMaxX(r) return r[3] end function GetRectMaxY(r) return r[4] end
local world = Rect(-30000.0, -30000.0, 30000.0, 30000.0) function GetWorldBounds() return world end
SIM.cam = {-29000.0, -29000.0, 29000.0, 29000.0}
function SetCameraBounds(a, b, c, d, e, f, g, h) SIM.cam = {math.min(a, c, e, g), math.min(b, d, f, h), math.max(a, c, e, g), math.max(b, d, f, h)} end
SIM.dialog = {} function DialogClear(d) SIM.dialog = {} end
function DialogAddButton(d, s, k) local b = H("button", {s = s}); SIM.dialog[#SIM.dialog + 1] = b return b end
function GetClickedButton() return ctx.button end
function GetCameraBoundMinX() return -29000.0 end GetCameraBoundMinY = GetCameraBoundMinX
function GetCameraBoundMaxX() return 29000.0 end GetCameraBoundMaxY = GetCameraBoundMaxX

-- units, items
UNITS = {}
local function mk(p, id, x, y, f)
  local u = H("unit", {p = p, id4 = id, x = x or 0.0, y = y or 0.0, f = f or 0.0, life = 500.0, max = 500.0, mana = 200.0, mmax = 200.0, xp = 0, lvl = 1, inv = {}, ab = {}, sp = 0})
  UNITS[#UNITS + 1] = u; return u
end
function CreateUnit(p, id, x, y, f) return mk(p, id, x, y, f) end
function BlzCreateUnitWithSkin(p, id, x, y, f) return mk(p, id, x, y, f) end
function CreateUnitAtLoc(p, id, l, f) return mk(p, id, l.x, l.y, f) end
function CreateUnitByName(p, n, x, y, f) return mk(p, 1, x, y, f) end
function CreateCorpse(p, id, x, y, f) local u = mk(p, id, x, y, f); u.life = 0.0; return u end
function RemoveUnit(u) if u == nil then return end u.gone = true; u.life = 0.0 for i, x in ipairs(UNITS) do if x == u then table.remove(UNITS, i) break end end end
function KillUnit(u) if u then u.life = 0.0 end end
function GetUnitTypeId(u) return u and not u.gone and u.id4 or 0 end
function GetOwningPlayer(u) return u and u.p or Player(0) end
function SetUnitOwner(u, p) if u then u.p = p end end
function GetUnitX(u) return u and u.x or 0.0 end function GetUnitY(u) return u and u.y or 0.0 end
GetWidgetX, GetWidgetY = GetUnitX, GetUnitY
function SetUnitX(u, x) if u then u.x = x end end function SetUnitY(u, y) if u then u.y = y end end
function SetUnitPosition(u, x, y) if u then u.x, u.y = x, y end end
function SetUnitPositionLoc(u, l) if u and l then u.x, u.y = l.x, l.y end end
function GetUnitLoc(u) return Location(GetUnitX(u), GetUnitY(u)) end
function GetUnitFacing(u) return u and u.f or 0.0 end function SetUnitFacing(u, f) if u then u.f = f end end
function GetWidgetLife(u) return u and u.life or 0.0 end function SetWidgetLife(u, v) if u then u.life = v end end
function GetUnitState(u, s) if u == nil then return 0.0 end if s == UNIT_STATE_LIFE then return u.life elseif s == UNIT_STATE_MAX_LIFE then return u.max elseif s == UNIT_STATE_MANA then return u.mana else return u.mmax end end
function SetUnitState(u, s, v) if u == nil then return end if s == UNIT_STATE_LIFE then u.life = math.min(v, u.max) elseif s == UNIT_STATE_MANA then u.mana = math.min(v, u.mmax) end end
function BlzGetUnitMaxHP(u) return u and u.max or 0 end function BlzGetUnitMaxMana(u) return u and u.mmax or 0 end
local function hero(u) return u and u.id4 and (function(c) return c >= 65 and c <= 90 end)(u.id4 >> 24) end
function IsUnitType(u, t) if u == nil then return false end if t == UNIT_TYPE_HERO then return hero(u) elseif t == UNIT_TYPE_DEAD then return u.life <= 0 end return false end
function IsHeroUnitId(i) local c = i >> 24 return c >= 65 and c <= 90 end
function UnitAlive(u) return u ~= nil and not u.gone and u.life > 0 end
function IsUnitOwnedByPlayer(u, p) return u ~= nil and u.p == p end
function IsUnitAlly(u, p) return u ~= nil and u.p == p end function IsUnitEnemy(u, p) return u ~= nil and u.p ~= p end
function GetHeroLevel(u) return u and u.lvl or 0 end function GetUnitLevel(u) return u and u.lvl or 0 end
function SetHeroLevel(u, n) if u then u.lvl = math.max(u.lvl, n); u.xp = u.lvl * 100 end end
function GetHeroXP(u) return u and u.xp or 0 end function SetHeroXP(u, n) if u then u.xp = n end end function AddHeroXP(u, n) if u then u.xp = u.xp + n end end
function GetHeroSkillPoints(u) return u and u.sp or 0 end function UnitModifySkillPoints(u, n) if u then u.sp = u.sp + n end return true end
function UnitAddAbility(u, a) if u == nil or u.ab[a] then return false end u.ab[a] = 1 return true end
function UnitRemoveAbility(u, a) if u == nil or not u.ab[a] then return false end u.ab[a] = nil return true end
function GetUnitAbilityLevel(u, a) return u and u.ab[a] or 0 end function SetUnitAbilityLevel(u, a, n) if u then u.ab[a] = n end return n end
function SelectHeroSkill(u, a) if u then u.ab[a] = (u.ab[a] or 0) + 1 end end
function CreateItem(id, x, y) return H("item", {id4 = id, x = x, y = y, ch = 1}) end
function BlzCreateItemWithSkin(id, x, y) return CreateItem(id, x, y) end
function GetItemTypeId(i) return i and i.id4 or 0 end function GetItemCharges(i) return i and i.ch or 0 end function SetItemCharges(i, n) if i then i.ch = n end end
function RemoveItem(i) if i == nil then return end if i.u then for k, v in pairs(i.u.inv) do if v == i then i.u.inv[k] = nil end end end i.gone = true end
function UnitAddItem(u, i) if u == nil or i == nil then return false end for k = 0, 5 do if u.inv[k] == nil then u.inv[k] = i; i.u = u return true end end return false end
function UnitAddItemById(u, id) local i = CreateItem(id, 0, 0); UnitAddItem(u, i) return i end
function UnitAddItemToSlotById(u, id, s) if u == nil then return false end local i = CreateItem(id, 0, 0); u.inv[s] = i; i.u = u return true end
function UnitRemoveItem(u, i) if u and i then for k, v in pairs(u.inv) do if v == i then u.inv[k] = nil end end i.u = nil end end
function UnitItemInSlot(u, s) return u and u.inv[s] or nil end function UnitInventorySize(u) return 6 end
function UnitHasItem(u, i) if u then for _, v in pairs(u.inv) do if v == i then return true end end end return false end
function GetFilterUnit() return ctx.eu end function GetEnumUnit() return ctx.eu end
function GetTriggerUnit() return ctx.unit end GetEnteringUnit, GetLeavingUnit, GetDyingUnit = GetTriggerUnit, GetTriggerUnit, GetTriggerUnit
function CreateGroup() return H("group", {l = {}}) end function DestroyGroup() end function GroupClear(g) g.l = {} end
function GroupAddUnit(g, u) if g == nil or u == nil then return false end for _, x in ipairs(g.l) do if x == u then return false end end g.l[#g.l + 1] = u return true end
function GroupRemoveUnit(g, u) if g then for i, x in ipairs(g.l) do if x == u then table.remove(g.l, i) return true end end end return false end
function BlzGroupGetSize(g) return g and #g.l or 0 end function BlzGroupUnitAt(g, i) return g.l[i + 1] end
function FirstOfGroup(g) if g == nil then return nil end while g.l[1] and g.l[1].gone do table.remove(g.l, 1) end return g.l[1] end
function IsUnitInGroup(u, g) if g then for _, x in ipairs(g.l) do if x == u then return true end end end return false end
function ForGroup(g, f) if g == nil then return end for _, u in ipairs({unpack(g.l)}) do local old = ctx; ctx = copy(old, {eu = u}); local ok, e = pcall(f); ctx = old; if not ok then error(e, 0) end end end
local function pick(g, l, b) g.l = {}; for i = 1, #l do local u = l[i]; if test(b, {eu = u}) then g.l[#g.l + 1] = u end end end
local function enum(g, ok, b) local l, n = {}, 0; for i = 1, #UNITS do local u = UNITS[i]; if ok(u) then n = n + 1; l[n] = u end end pick(g, l, b) end
function GroupEnumUnitsInRect(g, r, b)
  local l, n = {}, 0
  if r ~= nil then local a, c, d, e = r[1], r[2], r[3], r[4]; for i = 1, #UNITS do local u = UNITS[i]; local x, y = u.x, u.y; if x >= a and x <= d and y >= c and y <= e then n = n + 1; l[n] = u end end end
  pick(g, l, b)
end
function GroupEnumUnitsOfPlayer(g, p, b) enum(g, function(u) return u.p == p end, b) end
function GroupEnumUnitsOfType(g, n, b) enum(g, function(u) return false end, b) end
function GroupEnumUnitsInRange(g, x, y, r, b) enum(g, function(u) return (u.x - x) ^ 2 + (u.y - y) ^ 2 <= r * r end, b) end
function GroupEnumUnitsInRangeOfLoc(g, l, r, b) GroupEnumUnitsInRange(g, l.x, l.y, r, b) end
function GroupEnumUnitsSelected(g, p, b) g.l = {} end

-- quests
function CreateQuest() return H("quest", {items = {}}) end
function QuestSetCompleted(q, b) if q then q.done = b end end function QuestSetFailed(q, b) if q then q.failed = b end end function QuestSetDiscovered(q, b) if q then q.disc = b end end
function IsQuestCompleted(q) return q ~= nil and q.done == true end function IsQuestFailed(q) return q ~= nil and q.failed == true end function IsQuestDiscovered(q) return q ~= nil and q.disc == true end
function QuestSetTitle(q, s) if q then q.title = s end end function QuestSetDescription(q, s) if q then q.desc = s end end
function QuestCreateItem(q) local i = H("questitem") if q then q.items[#q.items + 1] = i end return i end
function QuestItemSetDescription(i, s) if i then i.s = s end end function QuestItemSetCompleted(i, b) if i then i.done = b end end function IsQuestItemCompleted(i) return i ~= nil and i.done == true end

-- hashtables
function InitHashtable() return H("hashtable", {d = {}}) end
local function key(a, b) return tostring(a) .. "/" .. tostring(b) end
for _, k in ipairs({"Integer", "Real", "Boolean", "Str"}) do
  local d = ({Integer = 0, Real = 0.0, Boolean = false, Str = ""})[k]
  _G["Save" .. k] = function(t, a, b, v) t.d[k .. key(a, b)] = v return true end
  _G["Load" .. k] = function(t, a, b) local v = t.d[k .. key(a, b)] if v == nil then return d end return v end
  _G["HaveSaved" .. (k == "Str" and "String" or k)] = function(t, a, b) return t.d[k .. key(a, b)] ~= nil end
  _G["RemoveSaved" .. (k == "Str" and "String" or k)] = function(t, a, b) t.d[k .. key(a, b)] = nil end
end
function HaveSavedHandle(t, a, b) return t.d["h" .. key(a, b)] ~= nil end function RemoveSavedHandle(t, a, b) t.d["h" .. key(a, b)] = nil end
function FlushChildHashtable(t, a) for k in pairs(t.d) do if k:match("^%a+(.-)/") == tostring(a) then t.d[k] = nil end end end
function FlushParentHashtable(t) t.d = {} end

-- game caches: HOST keeps the disk
local caches = {}
function InitGameCache(n) if caches[n] == nil or caches[n].stale then caches[n] = H("gamecache", {n = n, d = {}}); for _, k in ipairs(HOST.cache_keys(n)) do caches[n].d[k] = HOST.cache_get(n, k) end end return caches[n] end
function ReloadGameCachesFromDisk() for _, c in pairs(caches) do c.stale = true end return true end
function SaveGameCache(c) HOST.cache_clear(c.n); for k, v in pairs(c.d) do HOST.cache_set(c.n, k, v) end return true end
function FlushGameCache(c) c.d = {} end
function FlushStoredMission(c, m) for k in pairs(c.d) do if k:match("^%a+:(.-)\1") == m then c.d[k] = nil end end end
local function ck(t, m, k) return t .. ":" .. tostring(m) .. "\1" .. tostring(k) end
for _, k in ipairs({"Integer", "Real", "Boolean", "String"}) do
  local d = ({Integer = 0, Real = 0.0, Boolean = false, String = ""})[k]
  _G["Store" .. k] = function(c, m, n, v) if c == nil then SIM.err("cache", "Store" .. k .. " " .. tostring(n) .. ": no cache") return false end c.d[ck(k, m, n)] = v return true end
  _G["GetStored" .. k] = function(c, m, n) if c == nil then SIM.err("cache", "GetStored" .. k .. " " .. tostring(n) .. ": no cache") return d end local v = c.d[ck(k, m, n)]
    if v == nil then SIM.miss = SIM.miss or {}; SIM.miss[tostring(m) .. " / " .. tostring(n)] = k return d end return v end
  _G["HaveStored" .. k] = function(c, m, n) return c ~= nil and c.d[ck(k, m, n)] ~= nil end
  _G["FlushStored" .. k] = function(c, m, n) c.d[ck(k, m, n)] = nil end
end
function StoreUnit(c, m, n, u)
  if u == nil or u.gone then SIM.err("cache", "StoreUnit " .. tostring(n) .. ": no unit") return false end
  local it, ab = {}, {}
  for i = 0, 5 do it[i + 1] = tostring(GetItemTypeId(u.inv[i])) end
  for a, l in pairs(u.ab) do ab[#ab + 1] = a .. "=" .. l end
  c.d[ck("Unit", m, n)] = u.id4 .. "|" .. u.lvl .. "|" .. math.floor(u.xp) .. "|" .. table.concat(it, ",") .. "|" .. table.concat(ab, ",")
  return true
end
function HaveStoredUnit(c, m, n) return c.d[ck("Unit", m, n)] ~= nil end
function RestoreUnit(c, m, n, p, x, y, f)
  local s = c.d[ck("Unit", m, n)]
  if s == nil then SIM.err("cache", "RestoreUnit " .. tostring(m) .. " / " .. tostring(n) .. ": nothing stored") return nil end
  local id, l, xp, it, ab = s:match("^(%d+)|(%d+)|(%d+)|(.-)|(.*)$")
  local u = mk(p, math.tointeger(tonumber(id)), x, y, f); u.lvl = math.tointeger(tonumber(l)); u.xp = math.tointeger(tonumber(xp))
  local i = 0; for t in it:gmatch("%d+") do if t ~= "0" then UnitAddItemToSlotById(u, math.tointeger(tonumber(t)), i) end i = i + 1 end
  for a, k in ab:gmatch("(%d+)=(%d+)") do u.ab[math.tointeger(tonumber(a))] = math.tointeger(tonumber(k)) end
  return u
end

-- saved games and levels: HOST
function IsMapFlagSet(f) return f == MAP_RELOADED and SIM.reloaded or false end
function SaveGame(p) SIM.base = p:gsub("^.*[\\/]", ""):gsub("%.w3z$", ""); SIM.event(EVENT_GAME_SAVE); HOST.save(p) end
function SaveGameCheckpoint(p) SIM.base = (p:gsub("^.*[\\/]", "")); SIM.event(EVENT_GAME_SAVE); HOST.checkpoint(p) end
function GetSaveBasicFilename() return SIM.base or "" end
function SaveGameExists(p) return HOST.exists(p) end
function LoadGame(p) HOST.next("load", p); SIM.over = true end
function ChangeLevel(p) HOST.next("level", p); SIM.over = true end
function CopySaveGame(a, b) return HOST.copy(a, b) end
function RemoveSaveDirectory(p) return HOST.remove(p) end
function RenameSaveDirectory() return false end
function SetNextLevel(p) SIM.nextlevel = p end
function EndGame() if SIM.nextlevel then HOST.next("level", SIM.nextlevel) else HOST.next("menu", "") end SIM.over = true end
function RemovePlayer() end
function PlayCinematic(name) SIM.film = name end
function SetCustomCampaignButtonVisible(n, b) HOST.button(n, b) end
function BlzGetUnitAnimationDuration() return 1.0 end
function GetSoundDuration() return 1000 end function GetSoundFileDuration() return 1000 end
function GetSoundIsPlaying() return false end function GetSoundIsLoading() return false end
function GetGameSpeed() return MAP_SPEED_NORMAL end function GetGameDifficulty() return MAP_DIFFICULTY_NORMAL end
local tod = 12.0 function SetFloatGameState(s, v) if s == GAME_STATE_TIME_OF_DAY then tod = v end end function GetFloatGameState() return tod end
function GetObjectName(i) return tostring(i) end function GetUnitName(u) return tostring(u and u.id4) end

-- everything else: a neutral value
local MEMO = {}
function SIM.stubs(list)
  local D = {integer = 0, real = 0.0, boolean = false, string = ""}
  for n, t in pairs(list) do
    if rawget(_G, n) == nil then
      if t == "nothing" then _G[n] = function() end
      elseif D[t] ~= nil then local d = D[t]; _G[n] = function() return d end
      elseif n:match("^Convert") or n:match("^Get") or n:match("^Blz.*Get") then
        _G[n] = function(...) local k = n; for i = 1, select("#", ...) do local v = select(i, ...); k = k .. "/" .. tostring(v) end
          if not n:match("^Convert") and (n:match("Trigger") or n:match("Event") or n:match("Killing") or n:match("Spell") or n:match("Attack") or n:match("Manip") or n:match("Click")) then return nil end
          if MEMO[k] == nil then MEMO[k] = H(t) end return MEMO[k] end
      elseif n:match("^Load.*Handle$") then _G[n] = function(h, a, b) return h.d["h" .. key(a, b)] end
      elseif n:match("^TriggerRegister") then _G[n] = function() return H("event") end
      else _G[n] = function() return H(t) end end
    end
  end
  for n, t in pairs(list) do if n:match("^Save.*Handle$") then _G[n] = function(h, a, b, v) h.d["h" .. key(a, b)] = v return true end end end
end
"""


KNOWN = {}


def once(key, make):
    """One process runs many tests and opens the same maps again and again: what does not depend on the test is worked out once."""
    if key not in KNOWN:
        KNOWN[key] = make()
    return KNOWN[key]


def compiled(lua):
    """Bytecode of a script, with its line numbers: loading it takes a fifth of the time of compiling."""
    dump = once("dump", lambda: lua53.LuaRuntime(encoding=None).eval(b"function(s) return string.dump(assert(load(s, '<python>'))) end"))
    return dump(lua.encode("utf-8"))


def api(folder):
    """(globals of common.j, Blizzard.j: both compiled, {native: return type})"""
    read = lambda n: open(os.path.join(folder, n), encoding="utf-8", errors="replace").read()
    (consts, nat), (blizz, _) = jass2lua(read("common.j")), jass2lua(read("Blizzard.j"))
    return compiled(consts), compiled(blizz), nat


class Snap:
    """A saved game: the history of a map up to the save (`n` inputs, then `part`, an input that was not over yet)."""

    def __init__(self, run):
        self.run, self.n, self.part = run, None, None


class Game:
    """The disk and the running map."""

    def __init__(self, a, mode, campaign, official=False, disk=None, breaks=()):
        """`disk` = the name of the .w3n on the player's disk if they renamed it; `breaks` = [(map, old, new)] for --control."""
        self.a, self.mode, self.campaign, self.official = a, mode, campaign, official
        self.disk, self.breaks, self.long = disk or campaign, breaks, set()
        self.fs, self.caches, self.buttons, self.log, self.todo = {}, {}, set(), [], None
        self.fault, self.living, self.replays, self.checkpoint = set(), [], 0, None      # fault: "copy", "save", "cache" = the disk refuses; "crash" = the game dies in the jump
        self.damaged, self.build = set(), 1                    # files that do not open; the version of the campaign (a save of another one does not open)
        self.common, self.blizz, self.nat = once(("api", a.source.api), lambda: api(a.source.api))
        self.cur = None
        self.used, self.read = {}, {}           # what the test depends on, for --fast: {map: digest of its script}, {map: {string: its text}}

    # paths
    def path(self, p, native):
        adds = not self.official and {1: True, 2: native == "save", 3: False}.get(self.mode, native != "remove")
        pre = "CustomSaves/%s/" % self.disk if adds else ""
        if len(self.disk + "\\" + re.sub(r"\.w3z$", "", re.sub(r"^CustomSaves/[^/]*/", "", p))) > 43:
            self.long.add(p)
        return (pre + p).replace("/", "\\").lower()

    def patched(self, m):
        """The script of a map as the build makes it."""
        lua = self.a.source.script(m)
        if self.official:
            return lua
        b = patches.Build(common.MAIN, self.a.source, file=self.campaign + ".w3n", voice=bool(self.a.voice), loading=False)
        _, lua, _ = patches.script(m, lua, b)
        if self.a.voice:
            lua += "function FKVO_Show(sample, after) FKVO_SetMode(FKVO.mode, true) after() end\n"      # the player keeps the mode
        return lua

    def script(self, m):
        """(bytecode, digest) of the script of a map, with the faults of --control in it."""
        key = (self.a.source.dir, self.campaign, self.official, bool(self.a.voice), m)
        lua = once(("lua",) + key, lambda: self.patched(m))

        def make():
            out = lua
            for name, old, new in self.breaks:
                if name in (m, "*"):
                    assert old in out or name == "*", (m, old)
                    out = out.replace(old, new)
            return compiled(out), hashlib.sha256(out.encode("utf-8")).hexdigest()[:16]
        return once(("code", tuple(map(tuple, self.breaks))) + key, make)

    def strings(self, m):
        files = self.a.source.files(m)
        s = common.wts_strings(files)
        if not self.official:
            s.update(patch_texts.translation(m, files, [])[0])
        s = {"TRIGSTR_%d" % k: v for k, v in s.items()}
        s.update({re.sub(r"_(\d+)$", lambda k: "_%03d" % int(k[1]), k): v for k, v in list(s.items())})
        return s

    def boot(self, m, old=None):
        """A map before its first input; `old` = the answers of the disk to give again (a replay)."""
        run = {"map": m, "L": lua53.LuaRuntime(encoding="utf-8", unpack_returned_tuples=True), "hist": [], "rec": [], "old": old, "open": []}
        L = run["L"]

        def ask(name, f):
            def answer(*x):
                if run["old"] is not None:
                    n, r = run["old"][len(run["rec"])] if len(run["rec"]) < len(run["old"]) else ("nothing", None)
                    if n != name:
                        run["bad"] = "asks %s, the first time it was %s" % (name, n)
                else:
                    r = f(*x)
                run["rec"].append((name, r))
                return run["L"].table_from(r) if isinstance(r, list) else r
            return answer

        def tell(f):
            return lambda *x: None if run["old"] is not None else f(*x)
        name = m + (" official" if self.official else "")
        code, self.used[name] = self.script(m)
        strings = once(("strings", self.a.source.dir, self.official, m), lambda: self.strings(m))
        read = self.read.setdefault(name, {})

        def text(s):
            read[s] = strings.get(s)
            return read[s]
        g = L.globals()
        g.HOST = L.table_from({
            "text": text,
            "cache_keys": ask("cache_keys", lambda n: list(self.caches.get(n, {}))), "cache_get": ask("cache_get", lambda n, k: self.caches[n][k]),
            "cache_clear": tell(lambda n: "cache" in self.fault or self.caches.__setitem__(n, {})),
            "cache_set": tell(lambda n, k, v: "cache" in self.fault or self.caches[n].__setitem__(k, v)),
            "save": tell(lambda p: self.save(run, p)), "checkpoint": tell(lambda p: self.save_checkpoint(run, str(p))),
            "exists": ask("exists", lambda p: self.path(p, "exists") in self.fs),
            "copy": ask("copy", self.copy), "remove": ask("remove", self.remove),
            "next": tell(lambda k, p: setattr(self, "todo", self.todo or (k, p))),
            "button": tell(lambda n, b: self.buttons.add(n) if b else self.buttons.discard(n)),
        })
        load = L.eval("function(b) return assert(load(b, 'map', 'b'))() end")
        load(once("prelude", lambda: compiled(PRELUDE)))
        g.SIM.stubs(L.table_from(self.nat))
        for part in (self.common, self.blizz, code):
            load(part)
        self.living.append(run)
        for r in self.living[:-6]:                        # memory: the older maps live on as their history
            if r is not self.cur:
                r["L"] = None
                self.living.remove(r)
        return run

    def do(self, kind, *x, run=None):
        """One input of the running map; the history of the inputs is what a saved game consists of."""
        run = run or self.cur
        run["hist"].append((kind,) + x)
        L = run["L"]
        if kind == "lua":
            L.execute(x[0])
        elif kind == "run":
            L.globals().SIM.run(*x)
        else:
            S = L.globals().SIM
            S.over, S.reloaded = False, x[0]
            L.execute("SIM.event(EVENT_GAME_LOADED)")
        for s in run["open"]:
            s.n = len(run["hist"])
        run["open"].clear()

    def start(self, m):
        self.cur, self.todo = self.boot(m), None
        self.do("lua", 'SIM.thread(function() if config then config() end end, {}, "config") SIM.thread(main, {}, "main")')
        self.log.append("start " + m)
        return self.cur

    # the disk
    def save(self, run, p):
        self.log.append("save " + p)
        if "save" not in self.fault:
            self.fs[self.path(p, "save")] = s = Snap(run)
            s.build = self.build
            self.damaged.discard(self.path(p, "save"))
            run["open"].append(s)

    def save_checkpoint(self, run, name):
        self.log.append("checkpoint " + name)
        s, last = Snap(run), run["hist"][-1]
        s.build = self.build
        if last[0] == "run":
            s.n, s.part = len(run["hist"]) - 1, last[:2] + (run["L"].globals().SIM.steps,)
        else:
            run["open"].append(s)
        self.checkpoint = (s, name)

    def copy(self, a, b):
        a, b = self.path(a, "copy"), self.path(b, "copy")
        if a not in self.fs or "copy" in self.fault or self.mode == 5 and b in self.fs:
            return False
        self.fs[b] = self.fs[a]
        return True

    def remove(self, p):
        p = self.path(p, "remove")
        gone = [f for f in self.fs if f.startswith(p + "\\") or f == p]
        for f in gone:
            del self.fs[f]
        return bool(gone)

    def snap(self):
        """The player's save, now."""
        s = Snap(self.cur)
        s.n = len(self.cur["hist"])
        s.build = self.build
        return s

    def revive(self, s):
        if s.run["L"] is not None and s.part is None and len(s.run["hist"]) == s.n:
            return s.run
        self.replays += 1
        run = self.boot(s.run["map"], s.run["rec"])
        for h in s.run["hist"][:s.n] + ([s.part] if s.part else []):
            self.do(*h, run=run)
        run["old"] = None
        assert "bad" not in run, "the model: replay of %s: %s" % (run["map"], run.get("bad"))
        return run

    def run(self, sec=20.0):
        """Play until the map ends or `sec` pass; follow one jump. Returns the kind of the jump."""
        self.do("run", sec)
        if not self.todo:
            return None
        (kind, p), self.todo = self.todo, None
        if "crash" in self.fault:
            self.log.append("CRASH in %s %s" % (kind, p))
            return "crash"
        if kind == "menu":
            self.log.append("menu")
            return kind
        if kind == "level":
            m = re.sub(r"^.*[\\/]", "", p)
            ext = ".w3xd" if self.official else ".w3x"
            assert m.lower().endswith(ext), "level path " + p
            m = {x.lower(): x for x in common.MAPS}.get(m[:-len(ext)].lower())
            assert m, "no such map: " + p
            if not self.official:
                assert "\\" not in p and "/" not in p, "level path " + p
            self.start(m)
        else:
            f = self.path(p, "load")
            assert f in self.fs, "LoadGame: no save %s (have %s)" % (p, sorted(self.fs))
            if f in self.damaged or self.fs[f].build != self.build:
                self.log.append("DOES NOT OPEN " + p)
                return "broken"
            self.log.append("load " + p)
            self.resume(self.fs[f], True)
        return kind

    def resume(self, s, scripted):
        self.cur, self.todo = self.revive(s), None
        # mode 6: MAP_RELOADED, once set, stays set in the saves made later
        self.do("load", scripted or self.mode == 6 and any(h[0] == "load" and h[1] for h in self.cur["hist"]))

    def lua(self, code):
        self.do("lua", code)

    def ev(self, code):
        """Only for reading: it is not part of the history."""
        return self.cur["L"].eval(code)

    def errors(self):
        S = self.cur["L"].globals().SIM
        e = list(S.errors.values())
        self.cur["L"].execute("SIM.errors = {}")
        return e


# ---------------------------------------------------------------- the tests
Z1 = {1: "UndeadRE01", 2: "UndeadRE01_02", 3: "UndeadRE01_03", 4: "UndeadRE01_04", 5: "UndeadRE01_05", 6: "UndeadRE01_06"}
Z2 = {1: "UndeadRE02", 2: "UndeadRE02_01", 3: "UndeadRE02_02", 4: "UndeadRE02_03", 5: "UndeadRE02_04", 7: "UndeadRE02_06"}
# What must survive a jump: read in the map that ends, compared in the map that opens. The talent tomes of act 1 are left
# out: UndeadRE01_02 does not read their number on the first visit (Blizzard's omission, the official game has it too).
PROBE = {
    1: """(function() local function h(u) if u == nil or not UnitAlive(u) then return "none" end
          local s = "level " .. u.lvl .. " xp " .. math.floor(u.xp) for i = 0, 5 do s = s .. " " .. GetItemTypeId(u.inv[i]) end return s end
          return "Garek " .. h(udg_Hero_Garek) .. "; Anya " .. h(udg_Hero_Anya) .. "; gold " .. GetPlayerState(Player(1), PLAYER_STATE_RESOURCE_GOLD)
            .. " lumber " .. GetPlayerState(Player(1), PLAYER_STATE_RESOURCE_LUMBER) .. "; bonus points " .. (udg_BonusSkillPointsGiven or 0) end)()""",
    2: """(function() local function h(u) if u == nil or not UnitAlive(u) then return "none" end
          local s = "level " .. u.lvl .. " xp " .. math.floor(u.xp) for i = 0, 5 do s = s .. " " .. GetItemTypeId(u.inv[i]) end return s end
          local q = "" for i = 1, 70 do q = q .. (udg_QJ_Completed[i] and "1" or "0") end
          return "Garek " .. h(udg_PlayerUnits[1]) .. "; Anya " .. h(udg_PlayerUnits[2]) .. "; gold " .. GetPlayerState(Player(1), PLAYER_STATE_RESOURCE_GOLD)
            .. " lumber " .. GetPlayerState(Player(1), PLAYER_STATE_RESOURCE_LUMBER) .. "; quests " .. q end)()""",
}


TWINS = """(function() local n, s = {}, "" for _, u in ipairs(UNITS) do if u.p == Player(1) and (u.id4 == FourCC("Ugrk") or u.id4 == FourCC("Uany"))
        then n[u.id4] = (n[u.id4] or 0) + 1 end end for k, v in pairs(n) do if v > 1 then s = s .. string.pack(">I4", k) .. " x" .. v .. " " end end return s end)()"""


class Fail(Exception):
    pass


class Test:
    def __init__(self, a, mode, campaign, official, disk=None, breaks=(), act=None):
        self.args, self.act = a, act
        self.g, self.official, self.step = Game(a, mode, campaign, official, disk, breaks), official, 0
        self.noise, self.renamed, self.seed, self.steps = {}, bool(disk), a.seed, a.steps
        self.world = {}         # zone map -> the marks it was left with in this playthrough: what its saves on the disk must be
        self.loose = False      # files were damaged: an older state of a zone or a zone from its beginning is right, too

    def acts(self, *parts):
        """The parts (act, ...) of a test that this job has to do: all, or those of one act."""
        return [x for x in parts if self.act in (None, x[0])]

    def play(self, m, sec=12):
        """Open a map from the menu (or as the next level)."""
        self.world = {}
        self.g.start(m)
        self.g.run(sec)
        self.check_errors("start")

    def check_errors(self, where):
        for e in self.g.errors():
            k = (self.g.cur["map"], re.sub(r'\[string "<python>"\]:\d+: ', "", e)[:110])
            if k not in self.noise:
                self.noise[k] = (where, e)

    def change(self, act):
        """The player earns something, so that an old state cannot pass for the new one."""
        self.step += 1
        n, heroes = self.step, ("udg_Hero_Garek", "udg_Hero_Anya") if act == 1 else ("udg_PlayerUnits[1]", "udg_PlayerUnits[2]")
        self.g.lua("QueuedTriggerClearBJ() udg_GameOver = false")
        for i, h in enumerate(heroes):
            self.g.lua("SetHeroLevel(%s, %d) %s.xp = %d %s.inv[%d] = nil UnitAddItemToSlotById(%s, %d, %d)" % (
                h, 3 + n, h, 1000 * n + i, h, n % 6, h, 1000 + 10 * n + i, n % 6))
        self.g.lua("SetPlayerState(Player(1), PLAYER_STATE_RESOURCE_GOLD, %d) SetPlayerState(Player(1), PLAYER_STATE_RESOURCE_LUMBER, %d)" % (100 + n, 200 + n))
        if act == 1:
            self.g.lua("udg_Bool_GarekInParty = true udg_Bool_AnyaInParty = true udg_BonusSkillPointsGiven = %d" % n)
        else:
            self.g.lua("udg_QJ_Completed[%d] = true" % (30 + n % 40))

    def leave(self, act, src, dst, area=1, earn=True, after=""):
        """Order a jump, as the exit of the map does. Returns the state that must arrive; `after` = Lua run once it is read."""
        zones = Z1 if act == 1 else Z2
        assert self.g.cur["map"] == zones[src], (self.g.cur["map"], zones[src])
        if earn and (dst != 4 or act == 2):
            self.change(act)
        else:
            self.g.lua("QueuedTriggerClearBJ() udg_GameOver = false")
        before = self.g.ev(PROBE[act])
        self.left(zones[src])
        self.g.lua("SIM.mark = %d %s" % (self.step, after))
        if act == 1:
            self.g.lua("udg_TransitionTarget = %d udg_TransitionTargetArea = %d QueuedTriggerAddBJ(gg_trg_Zone_Begin_MiniCinematic_Q, true)" % (dst, area))
        else:
            self.g.lua("SIM.thread(function() FK_StopExitDetection() FK_StartTransitionState(FK_FindTransitionBySourceAndTarget(%d, %d)) "
                       "FK_RequestPerformMapTransition() end, {}, 'exit')" % (src, dst))
        return before

    def left(self, m):
        self.step += 1
        self.world[m] = self.world.get(m, ()) + (self.step,)
        return self.step

    def hop(self, act, src, dst, area=1, want=None, **k):
        zones = Z1 if act == 1 else Z2
        return self.arrive(act, zones[dst], self.leave(act, src, dst, area, **k), want, "%s -> %s" % (zones[src], zones[dst]))

    def arrive(self, act, m, before, want, what, sec=12, film=40):
        old = self.g.cur
        kind = self.g.run(film)
        if kind is None:
            raise Fail(what + ": the map did not end; " + "; ".join(map(str, old["L"].globals().SIM.errors.values()))[-600:])
        if want and kind != want:
            raise Fail("%s: expected %s, got %s" % (what, want, kind))
        if self.g.cur["map"] != m:
            raise Fail("%s: opened %s" % (what, self.g.cur["map"]))
        self.same_zone(m, kind, what)
        if self.g.run(sec):
            raise Fail("%s: left again at once, to %s" % (what, self.g.cur["map"]))
        self.check_errors(what)
        if before and m != "UndeadRE01_04":
            self.same_state(act, before, "%s (%s)" % (what, kind))
        return kind

    def same_zone(self, m, kind, what):
        """A zone must open as this very game left it, not from another game and not anew."""
        if m == "UndeadRE01_04":
            return
        mark, marks = self.g.ev("SIM.mark"), self.world.get(m, ())
        if kind == "load" and marks and (mark == marks[-1] or self.loose and mark in marks):
            return
        if kind == "level" and (not marks or self.loose and m not in ("UndeadRE01", "UndeadRE02")):
            self.world.pop(m, None)
            return
        raise Fail("%s: the zone was left with marks %s, opened (%s) with %s" % (what, marks, kind, mark))

    def same_state(self, act, before, what):
        after, twins = self.g.ev(PROBE[act]), self.g.ev(TWINS)
        if after != before:
            raise Fail("%s: state\n      was %s\n      now %s" % (what, before, after))
        if twins and self.g.cur["map"] != "UndeadRE02_06":            # the monastery opens with a film: its actors are such units
            raise Fail("%s: a hero is there twice: %s" % (what, twins))

    def user_save(self, name, **more):
        """The player's own save under a name."""
        self.g.lua('SIM.base = %s SIM.event(EVENT_GAME_SAVE)' % json.dumps(name, ensure_ascii=False))
        self.g.log.append("USER SAVE %s in %s" % (name, self.g.cur["map"]))
        return dict(more, snap=self.g.snap(), name=name, world=dict(self.world))

    def user_load(self, s, sec=5):
        self.g.log.append("USER LOAD %s: %s" % (s["name"], s["snap"].run["map"]))
        self.world = dict(s["world"])
        self.g.resume(s["snap"], False)
        if sec:
            self.g.run(sec)
        self.check_errors("user load")

    def victory(self, act, nxt):
        """The act ends as the script ends it."""
        self.g.lua("QueuedTriggerClearBJ() udg_GameOver = false TriggerExecute(gg_trg_Next_Level_Prep) TriggerExecute(gg_trg_Next_Level_Run)")
        self.g.run(8)
        self.g.lua("SIM.thread(function() CustomVictoryOkBJ() end, {}, 'ok')")
        self.g.run(3)
        self.check_errors("victory act %d" % act)
        if self.g.cur["map"] != nxt:
            raise Fail("after act %d: %s" % (act, self.g.cur["map"]))
        self.world = {}
        self.g.run(12)
        self.check_errors("start after act %d" % act)


def test1(t):
    """act 1: every way between the zones, there and back twice; the second time every map must open from its save"""
    t.play("UndeadRE01", 12)
    for n in (1, 2):
        w = "level" if n == 1 else "load"
        t.hop(1, 1, 2, 1, w), t.hop(1, 2, 1, 1, "load")
        t.hop(1, 1, 3, 1, w), t.hop(1, 3, 1, 2, "load"), t.hop(1, 1, 3, 2, "load")
        t.hop(1, 3, 2, 2, "load"), t.hop(1, 2, 5, 1, w), t.hop(1, 5, 2, 3, "load"), t.hop(1, 2, 3, 3, "load"), t.hop(1, 3, 1, 1, "load")
        t.hop(1, 1, 6, 1, w), t.hop(1, 6, 1, 1, "load")


def test2(t):
    """act 2: the same, then the one-way jump to the monastery"""
    t.play("UndeadRE02", 12)
    for n in (1, 2):
        w = "level" if n == 1 else "load"
        t.hop(2, 1, 2, 1, w), t.hop(2, 2, 1, 1, "load")
        t.hop(2, 1, 3, 1, w), t.hop(2, 3, 4, 1, w), t.hop(2, 4, 3, 1, "load")
        t.hop(2, 3, 5, 1, w), t.hop(2, 5, 3, 1, "load"), t.hop(2, 3, 5, 1, "load"), t.hop(2, 5, 1, 1, "load"), t.hop(2, 1, 3, 1, "load"), t.hop(2, 3, 1, 1, "load")
    t.hop(2, 1, 7, 1, "level")


def test3(t):
    """a player's save (Ukrainian name, dots, quotes) in a zone and in the hub, a new game on top, then load and go on"""
    for act, zones, way in t.acts((1, Z1, ((1, 2), (2, 1), (1, 3))), (2, Z2, ((1, 2), (2, 1), (1, 3)))):
        for name in ("Акт %d. Тірісфальське перелісся «тест»" % act, "a", "Дуже довга назва збереження, яку гравець написав сам. Версія 2.0"):
            t.play(zones[1], 12)
            for a, b in way:
                t.hop(act, a, b)
            old = {k: v for k, v in t.g.fs.items() if "ua_zones" in k}
            s = t.user_save(name)
            t.play(zones[1], 12)                               # a new game: more zone saves on the disk
            t.hop(act, 1, 2), t.hop(act, 2, 1)
            t.user_load(s)
            if not t.official and [k for k, v in old.items() if t.g.fs.get(k) is not v]:
                raise Fail("%s: another game touched the zone saves of this one" % name)
            t.hop(act, 3, 1, 1, "load")
            t.hop(act, 1, 2, 1, "load")
            s = t.user_save(name)                              # the hub and zone 3 belong to this save too
            t.play(zones[1], 12)
            t.user_load(s)
            t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 3, 1, "load")


def race_end(t, before, **v):
    t.g.lua("QueuedTriggerClearBJ() " + " ".join("udg_%s = %s" % (k, x) for k, x in v.items()) + " TriggerExecute(gg_trg_EndMap)")
    t.arrive(1, "UndeadRE01", before, "load", "race -> hub %s" % v)
    t.g.run(10)


def test4(t):
    """the race: win, lose, leave early, enter again after the win; a player's save during the race"""
    t.play("UndeadRE01", 12)
    t.hop(1, 1, 2), t.hop(1, 2, 1)
    for quest, v, wish in ((2, dict(QuitEarly="true", ReenteredMap="false"), (3, -1)),
                           (3, dict(QuitEarly="false", ReenteredMap="false", RacingRank="3"), (4, 3)),
                           (4, dict(QuitEarly="false", ReenteredMap="false", RacingRank="1"), (4, 1)),
                           (5, dict(QuitEarly="false", ReenteredMap="true"), (5, 0))):
        t.change(1)
        t.g.lua("udg_OQRallyProgression = %d" % quest)
        before = t.g.ev(PROBE[1])
        t.hop(1, 1, 4, 1, "level")
        race_end(t, before, **v)
        got = (t.g.ev("udg_OQRallyProgression"), t.g.ev("udg_OQRallyRank"))
        if got[1] != wish[1] or got[0] < wish[0]:
            raise Fail("race %s: quest %s, rank %s" % (v, *got))
    t.change(1)
    before = t.g.ev(PROBE[1])
    t.hop(1, 1, 4, 1, "level")
    s = t.user_save("Гонка")
    t.play("UndeadRE01", 12)
    t.user_load(s)
    race_end(t, before, QuitEarly="false", ReenteredMap="false", RacingRank="2")
    t.hop(1, 1, 2, 1, "load")


def test5(t):
    """the menu: which entries are open, the way from act to act with the heroes, act 1 again after act 2"""
    def victory(m, nxt, open_, code=""):
        t.g.lua("QueuedTriggerClearBJ() " + code)
        t.g.run(8)
        t.g.lua("SIM.thread(function() CustomVictoryOkBJ() end, {}, 'ok')")
        t.g.run(3)
        t.check_errors("victory " + m)
        if t.g.cur["map"] != nxt or t.g.buttons != set(open_):
            raise Fail("after %s: %s, menu %s" % (m, t.g.cur["map"], sorted(t.g.buttons)))
        t.world = {}
        t.g.run(12)
        t.check_errors("start after " + m)

    t.play("UndeadRE01", 12)
    if t.g.buttons != {0}:
        raise Fail("new player: menu %s" % sorted(t.g.buttons))
    t.hop(1, 1, 3)
    t.change(1)
    want = t.g.ev(PROBE[1]).split(";")[:2]
    victory("act 1", "UndeadRE02", [0, 1], "TriggerExecute(gg_trg_Next_Level_Prep) TriggerExecute(gg_trg_Next_Level_Run)")
    got = t.g.ev(PROBE[2]).split(";")[:2]
    t.g.log.append("act 1 -> 2: %s | %s" % (want, got))
    t.heroes = (want, got)
    t.hop(2, 1, 3), t.hop(2, 3, 1)
    # act 1 again from the menu; the zone saves of act 2 must not be taken for its own, and act 2 starts clean later
    t.play("UndeadRE01", 12)
    t.hop(1, 1, 2, 1, "level"), t.hop(1, 2, 1, 1, "load")
    if t.g.buttons != {0, 1}:
        raise Fail("menu after the replay: %s" % sorted(t.g.buttons))
    t.play("UndeadRE02", 12)
    t.hop(2, 1, 2, 1, "level"), t.hop(2, 2, 1, 1, "load")
    # every later map opened from the menu shows its own entry and the earlier ones
    for m in ("UndeadRE03Interlude", "UndeadRE03a", "UndeadRE03b"):
        t.g.buttons = set()
        t.play(m, 12)
        if t.g.buttons != set(range(patch_menu.MENU.index(m) + 1)):
            raise Fail("%s: menu %s" % (m, sorted(t.g.buttons)))


# Which heroes the camera cannot reach: the hubs have two halves with camera bounds of their own (1100 = what is seen beyond the bounds)
LOST = """(function() local s, c = "", SIM.cam for n, u in pairs({Garek = %s, Anya = %s}) do if UnitAlive(u) and
  (u.x < c[1] - 1100 or u.y < c[2] - 1100 or u.x > c[3] + 1100 or u.y > c[4] + 1100) then
  s = s .. n .. " at " .. math.floor(u.x) .. ", " .. math.floor(u.y) .. ", camera " .. table.concat(c, ", ") .. "; " end end return s end)()"""


def test6(t):
    """the chat commands of the test build: "go N" from every zone, right after the opening; from the wrong half of a hub, too"""
    def go(act, dst, want, text="go %d"):
        zones, src = (Z1, Z2)[act - 1], t.g.cur["map"]
        t.left(src)
        t.g.lua("QueuedTriggerClearBJ() udg_GameOver = false SIM.mark = %d SIM.chat(%s)" % (t.step, json.dumps(text % dst, ensure_ascii=False)))   # films do not end here
        t.arrive(act, zones[dst], t.g.ev(PROBE[act]) if act == 2 else None, want, "go: %s -> %s" % (src, zones[dst]))
        t.g.log.append(t.g.ev(PROBE[act])[:150])
        lost = t.g.ev(LOST % (("udg_Hero_Garek", "udg_Hero_Anya") if act == 1 else ("udg_PlayerUnits[1]", "udg_PlayerUnits[2]")))
        if lost:
            raise Fail("go: %s -> %s: black map, the camera is locked elsewhere: %s" % (src, zones[dst], lost))

    def half(act, dst):
        """The camera in the half of the hub that the player will not come back to."""
        if act == 1:
            t.g.lua("ConditionalTriggerExecute(gg_trg_Enforce_Camera_Bounds_LC)")
        else:
            t.g.lua("SetCameraBoundsToRectForPlayerBJ(udg_PlayerUser, gg_rct_CamBounds%s)" % ("UCLL" if dst == 2 else "ST"))

    for act, way in t.acts((1, ((2, "level"), (1, "load"), (3, "level"), (2, "load"), (5, "level"), (2, "load"), (3, "load"), (1, "load"), (6, "level"), (1, "load"), (4, "level"))),
                     (2, ((2, "level"), (1, "load"), (3, "level"), (4, "level"), (3, "load"), (5, "level"), (1, "load"), (7, "level")))):
        t.play((Z1, Z2)[act - 1][1], 60)
        t.g.lua("SIM.chat('go') SIM.chat('go 9')")
        if act == 1:                                    # the end of the opening, as after Esc
            t.g.lua("TriggerExecute(gg_trg_Cinematic_01_Cleanup_CS) TriggerExecute(gg_trg_Cinematic_01_Start_Game_Q)")
            t.g.run(1)
        for k, (dst, want) in enumerate(way):
            if k and t.g.cur["map"] == (Z1, Z2)[act - 1][1]:
                half(act, dst)
            go(act, dst, want, "го %d" if k % 2 else "go %d")


def test7(t):
    """saves at awkward moments (in the exit film, in the first seconds of a zone), each loaded later and played on; two jumps ordered at once"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        t.play(zones[1], 12)
        t.hop(act, 1, 2), t.hop(act, 2, 1), t.hop(act, 1, 3)
        # in the exit film: zone 3 -> hub (opens from its save), hub -> zone 2
        # (act 2: 0.41-0.51 s after the order the heroes are in the cache already, a save from there brings back whatever the
        # cache holds when it is loaded; Blizzard's own gap of 0.1 s under a white screen)
        for k, sec in enumerate((0.05, 0.2, 0.3, 0.44)[:4 if act == 1 else 3]):
            for src, dst, area in ((3, 1, 1), (1, 3, 1)):
                before = t.leave(act, src, dst, area)
                if t.g.run(sec):
                    break                                          # too late, the jump is over: no such moment in this act
                s = t.user_save("У дорозі")
                what = "%s -> %s, saved %.2f s after the order" % (zones[src], zones[dst], sec)
                t.arrive(act, zones[dst], before, "load", what)
                back = 1 if dst == 3 else 3
                t.hop(act, dst, back, 1, "load"), t.hop(act, back, dst, 1, "load")
                t.user_load(s, 0)
                t.arrive(act, zones[dst], before, "load", what + ", loaded")
                if src == 1:
                    t.hop(act, 3, 1, 1, "load"), t.hop(act, 1, 3, 1, "load")
            else:
                continue
            t.play(zones[1], 12), t.hop(act, 1, 2), t.hop(act, 2, 1), t.hop(act, 1, 3)
        # the first seconds of a zone, opened as a level and from its save
        for k, sec in enumerate((0.0, 0.3, 0.9, 1.6, 3.0)):
            t.play(zones[1], 12)
            for want in ("level", "load"):
                before = t.leave(act, 1, 2)
                t.arrive(act, zones[2], None, want, "hub -> %s" % zones[2], sec)
                s = t.user_save("Щойно прийшли %d" % k)
                what = "%s (%s), saved %.1f s after the start" % (zones[2], want, sec)
                t.g.run(12)
                t.same_state(act, before, what)
                t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 2, 1, "load")
                t.user_load(s, 12)
                t.same_state(act, before, what + ", loaded")
                t.hop(act, 2, 1, 1, "load")
        if t.official:
            continue
        # "go 2" and at once "go 3", then "go 2" twice: one jump, and the way back must not throw the player out again
        for first, second, sec in ((2, 3, 0.1), (2, 2, 0.0), (3, 2, 0.3), (3, 3, 0.02)):
            t.play(zones[1], 12)
            t.change(act)
            before = t.g.ev(PROBE[act])
            t.g.lua("QueuedTriggerClearBJ() udg_GameOver = false SIM.mark = %d SIM.chat('go %d')" % (t.left(zones[1]), first))
            t.g.run(sec)
            t.g.lua("SIM.chat('go %d')" % second)
            t.arrive(act, zones[first], before, "level", "go %d, go %d" % (first, second))
            t.hop(act, first, 1, 1, "load")
            if t.g.run(60):
                raise Fail("go %d, go %d: back in the hub the second jump began, to %s" % (first, second, t.g.cur["map"]))


def test8(t):
    """saves of two acts and of two playthroughs, all under the same few names, loaded crosswise and more than once"""
    def tour(act, a, b, c):
        t.hop(act, a, b), t.hop(act, b, c)

    def load(s):
        t.user_load(s, 12)
        t.same_state(s["act"], s["probe"], "save %s of act %d" % (s["name"], s["act"]))

    def save(name, act):
        return t.user_save(name, act=act, probe=t.g.ev(PROBE[act]))
    t.play("UndeadRE01", 12)
    tour(1, 1, 2, 1), tour(1, 1, 3, 2)
    a1 = save("Збереження 1", 1)                                 # zone 2 of act 1, first playthrough
    tour(1, 2, 5, 2), tour(1, 2, 1, 6)
    a2 = save("Збереження 2", 1)                                 # zone 6
    t.hop(1, 6, 1)
    t.victory(1, "UndeadRE02")
    tour(2, 1, 3, 5)
    b1 = save("Збереження 1", 2)                                 # overwrites the file of a1: a1 cannot be loaded any more
    tour(2, 5, 3, 4)
    b2 = save("Збереження 3", 2)
    load(a2)                                                     # back to act 1, its cache was overwritten by act 2
    tour(1, 6, 1, 2), tour(1, 2, 5, 2)
    a3 = save("Збереження 4", 1)
    load(b1), tour(2, 5, 1, 2)
    load(b2), tour(2, 4, 3, 5)
    load(a2), t.hop(1, 6, 1, 1, "load"), t.hop(1, 1, 3, 1, "load")
    t.play("UndeadRE01", 12)                                     # second playthrough, act 1 with one zone only
    tour(1, 1, 3, 1)
    c1 = save("Збереження 2", 1)                                 # over a2
    for s, way in ((b1, (5, 3, 1)), (c1, (1, 3, 2)), (a3, (2, 1, 6)), (b2, (4, 3, 1)), (c1, (1, 2, 1)), (b1, (5, 1, 3)), (a3, (2, 5, 2))):
        load(s)
        tour(s["act"], *way)
    # the same save three times in a row, then the next act from it
    for _ in range(3):
        load(a3)
        t.hop(1, 2, 1, 1, "load")
    t.victory(1, "UndeadRE02")
    tour(2, 1, 2, 1), tour(2, 1, 3, 1)
    load(b1), t.hop(2, 5, 1, 1, "load"), t.hop(2, 1, 7, 1, "level")


def test9(t):
    """a dead hero on the way, a hero who is not in the party, no items, full bags; nobody may be lost or come twice"""
    kill = {1: ("udg_Hero_Garek", "udg_Hero_Anya"), 2: ("udg_PlayerUnits[1]", "udg_PlayerUnits[2]")}
    for act, zones in t.acts((1, Z1), (2, Z2)):
        t.play(zones[1], 12)
        for who in kill[act]:
            for a, b in ((1, 2), (2, 1), (1, 3), (3, 1)):
                t.hop(act, a, b, after="SetWidgetLife(%s, 0.0)" % who)       # comes alive, as in the official game
                t.hop(act, b, a), t.hop(act, a, b)
        for n in (0, 6):
            for a, b in ((1, 2), (2, 1)):
                t.change(act)
                t.g.lua(" ".join("for i = 0, 5 do %s.inv[i] = nil %s end" % (h, "UnitAddItemToSlotById(%s, 7000 + i, i)" % h if n else "") for h in kill[act]))
                t.hop(act, a, b, earn=False)
    if t.official:
        return
    # the test build: "go 2" at the very start of an act, before the heroes have met or while the first film runs
    for act, zones in t.acts((1, Z1), (2, Z2)):
        for sec in (0.2, 2, 6, 20, 45):
            t.play(zones[1], sec)
            t.g.lua("QueuedTriggerClearBJ() udg_GameOver = false SIM.mark = %d SIM.chat('go 2')" % t.left(zones[1]))
            t.arrive(act, zones[2], None, "level", "go 2 after %s s" % sec)
            here = t.g.ev(PROBE[act])
            t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 2, 1, "load")
            if "none" in here:
                raise Fail("go 2 after %s s: %s" % (sec, here))


def told(t):
    """The last message about a zone save, by its number in FKSV_TEXT (0 = none)."""
    return t.g.ev("""(function() local r = 0 for _, x in ipairs(SIM.texts) do for i, y in ipairs(FKSV_TEXT) do
        if type(x) == "string" and string.find(x, y, 1, true) then r = i end end end SIM.told = r return r end)()""")


def wipe(t, what="ua_zones"):
    gone = [f for f in t.g.fs if what in f]
    for f in gone:
        del t.g.fs[f]
    t.g.log.append("WIPE %s: %d" % (what, len(gone)))
    return len(gone)


def test10(t):
    """a disk that fails: deleted zone saves, copies refused, saves not written, the cache file gone; the heroes must always arrive"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        hub = "z%d-" % act
        t.play(zones[1], 12)
        t.hop(act, 1, 2), t.hop(act, 2, 1), t.hop(act, 1, 3), t.hop(act, 3, 1)
        # one zone save is deleted: the zone opens anew, the player is told, the heroes keep everything
        assert wipe(t, "\\z%d_%s-" % (act, zones[2][-2:]))
        t.world.pop(zones[2])
        t.hop(act, 1, 2, 1, "level")
        if told(t) != 2:
            raise Fail("the zone opened anew and nobody told the player")
        t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 2, 1, "load"), t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 3, 1, "load")
        # the cache file is deleted: it is written anew before every jump
        for a, b in ((3, 1), (1, 2)):
            t.g.caches.clear()
            t.hop(act, a, b, 1, "load")
        # no copies (a full disk): our scheme has none
        t.g.fault = {"copy"}
        t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 3, 1, "load"), t.hop(act, 3, 1, 1, "load")
        s = t.user_save("Без копій %d" % act)
        t.hop(act, 1, 2, 1, "load")
        t.user_load(s)
        t.hop(act, 1, 2, 1, "load"), t.hop(act, 2, 1, 1, "load")
        t.g.fault = set()
        # all zone saves are deleted, then an older save of the player is loaded: a warning at once, not at the next lift
        s = t.user_save("Перед прибиранням %d" % act)
        assert wipe(t)
        t.user_load(s, 12)
        if told(t) != 4:
            raise Fail("the zone saves are lost and nobody told the player")
        t.world = {}
        t.hop(act, 1, 2, 1, "level"), t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 2, 1, "load")
        # a zone save that is not written: next time the zone opens as it was left the time before
        t.g.fault = {"save"}
        t.hop(act, 2, 1, 1, "load")
        t.g.fault = set()
        t.world[zones[2]] = t.world[zones[2]][:-1]
        t.hop(act, 1, 2, 1, "load")
        if told(t) != 1:
            raise Fail("an older state of the zone opened and nobody told the player")
        t.hop(act, 2, 1, 1, "load")


def test11(t):
    """a long random walk through both acts: jumps, saves under five names, loads of old saves and checkpoints, the race, new games"""
    import random
    rnd, saves, act = random.Random(t.seed * 1000 + t.g.mode), {}, 1
    ways = {1: [w for w in patch_go.AREAS.items() if 4 not in w[0]],
            2: [((1, 2), 1), ((2, 1), 1), ((1, 3), 1), ((3, 1), 1), ((3, 4), 1), ((4, 3), 1), ((3, 5), 1), ((5, 3), 1), ((5, 1), 1)]}
    zone_of = {**{m: (1, z) for z, m in Z1.items()}, **{m: (2, z) for z, m in Z2.items()}}

    def checkpoint():
        c = t.g.checkpoint
        if c and c[0].run is t.g.cur:                             # the game keeps one, a player may load it at any time
            saves["checkpoint"] = dict(snap=c[0], name=c[1], world=dict(t.world), act=act, probe=t.g.ev(PROBE[act]))
    t.play("UndeadRE01", 12)
    checkpoint()
    for step in range(t.steps):
        act, zone = zone_of[t.g.cur["map"]]
        x = rnd.random()
        if x < 0.55:
            (a, b), area = rnd.choice([w for w in ways[act] if w[0][0] == zone])
            t.hop(act, a, b, area)
            checkpoint()
        elif x < 0.70:
            name = rnd.choice(("Альфа", "Бета", "Гамма", "Дельта", "швидке збереження"))
            t.g.run(rnd.choice((0.0, 1.0, 7.0)))
            saves[name] = t.user_save(name, act=act, probe=t.g.ev(PROBE[act]))
        elif x < 0.88 and saves:
            s = saves[rnd.choice(sorted(saves))]
            t.user_load(s, rnd.choice((1, 5, 12)))
            act = s["act"]
            t.same_state(act, s["probe"], "loaded %s" % s["name"])
        elif x < 0.92 and act == 1 and zone == 1:
            t.change(1)
            before = t.g.ev(PROBE[1])
            t.hop(1, 1, 4, 1, "level")
            if rnd.random() < 0.5:
                s = t.user_save("Гонка", act=1, probe=None)
                t.user_load(rnd.choice([v for k, v in saves.items()] or [s]))
                t.user_load(s)
            race_end(t, before, QuitEarly="false", ReenteredMap="false", RacingRank="2")
        elif x < 0.95 and act == 1 and zone == 1:
            t.change(1)
            t.victory(1, "UndeadRE02")
        elif x < 0.97:
            act = rnd.choice((1, 2))
            t.play((Z1, Z2)[act - 1][1], 12)
            checkpoint()


# ---- 12-21: what players of the official campaign and of custom campaigns report on Blizzard's forums (docs/FK_W3N.md, 9)
def zone_file(t, m, which=-1):
    """The path on the disk of a zone save of this playthrough, as the running map knows it."""
    n = t.g.ev('(function() local l = FKSV.ver["%s"] or {} return l[#l + 1 + (%d)] end)()' % (m, which))
    f = [k for k in t.g.fs if k.endswith("\\z%s-%s.w3z" % (m.lower()[9:], n))]
    assert len(f) == 1, (m, n, f)
    return f[0]


def jump(t, act, src, dst, area=1):
    """A jump that is expected to fail: what the game answers."""
    t.leave(act, src, dst, area)
    kind = t.g.run(40)
    t.g.log.append("  -> %s" % kind)
    return kind


BACK = """(function() local c = InitGameCache("UA_Campaigns.w3v") local k = udg_TransitionKey or "UndeadRE02Transitions"
  return GetStoredInteger(c, k, "TransitionTargetArea") .. " " .. GetStoredInteger(c, k, "TransitionSource") end)()"""


def stays(t, act, src, dst, area=1):
    """The save of the hub is lost: the player must stay in the zone, with everything they have, and be told why."""
    zones = Z1 if act == 1 else Z2
    before = t.leave(act, src, dst, area)
    t.arrive(act, zones[src], before, "load", "%s -> %s, whose save is lost" % (zones[src], zones[dst]))
    if told(t) != 3:
        raise Fail("the jump was called off and nobody told the player why")
    back = t.g.ev(BACK)                         # the heroes must come in by an entrance of this zone, not of the hub
    want = "1 %d" % (3 if (act, src) == (2, 5) else 1)
    if back != want:
        raise Fail("called off, but the maps' cache says area and source %s, not %s" % (back, want))


def way_back(act, zone):
    """A neighbour with ways in both directions."""
    return {1: {1: 2, 5: 2}, 2: {1: 2, 4: 3, 5: 3}}[act].get(zone, 1)


def test12(t):
    """autosaves: the checkpoint of every zone, on the first visit and later, loaded and played on; older checkpoints, too"""
    ways = {1: ((1, 2, 1), (2, 5, 1), (5, 2, 3), (2, 3, 3), (3, 1, 1), (1, 6, 1), (6, 1, 1), (1, 3, 2), (3, 2, 2), (2, 1, 1)),
            2: ((1, 2, 1), (2, 1, 1), (1, 3, 1), (3, 4, 1), (4, 3, 1), (3, 5, 1), (5, 1, 1), (1, 3, 1), (3, 1, 1))}
    for act, zones in t.acts((1, Z1), (2, Z2)):
        t.play(zones[1], 40)
        kept, seen = [], None
        for k, (a, b, area) in enumerate(ways[act] * 2):
            before = t.leave(act, a, b, area)
            t.arrive(act, zones[b], before, None, "%s -> %s" % (zones[a], zones[b]))
            t.g.run(20)
            c = t.g.checkpoint
            if c and c is not seen and c[0].run is t.g.cur:
                seen = c
                s = dict(snap=c[0], name="автозбереження " + c[1], world=dict(t.world), act=act, probe=before)
                kept.append((s, b))
                t.user_load(s, 12)
                t.same_state(act, before, "checkpoint %s of %s" % (c[1], zones[b]))
        if len(kept) < 5:
            raise Fail("act %d: only %d checkpoints" % (act, len(kept)))
        for s, zone in kept[::3] + kept[:1]:                       # old ones, in the order of the list and the first one again
            t.user_load(s, 12)
            t.same_state(act, s["probe"], "old checkpoint in %s" % zones[zone])
            back = way_back(act, zone)
            t.hop(act, zone, back), t.hop(act, back, zone, 1, "load")


def test13(t):
    """quick saves: one name written over and over in different zones and acts, the last one loaded after more jumps"""
    for act, way in t.acts((1, (1, 2, 5, 2, 3, 1, 6, 1, 3)), (2, (1, 2, 1, 3, 4, 3, 5, 1, 3))):
        zones = Z1 if act == 1 else Z2
        t.play(zones[1], 12)
        area = {(5, 2): 3, (2, 3): 3}
        for i, (a, b) in enumerate(zip(way, way[1:])):
            t.hop(act, a, b, area.get((a, b), 1) if act == 1 else 1)
            s = t.user_save("Швидке збереження", act=act, probe=t.g.ev(PROBE[act]))
            back = way_back(act, b)
            for _ in range(2):                                     # play on, die, load; twice
                t.hop(act, b, back), t.hop(act, back, b, 1, "load")
                t.user_load(s, 3)
                t.same_state(act, s["probe"], "quick save in " + zones[b])


def test14(t):
    """a zone save is damaged (the lift ends in a black screen or the menu, every time): two failures, then the zone opens in an older state or anew"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        for visits in (1, 2):
            t.play(zones[1], 12)
            for _ in range(visits):
                t.hop(act, 1, 2), t.hop(act, 2, 1)
            t.hop(act, 1, 3), t.hop(act, 3, 1)
            s = t.user_save("Перед ліфтом", act=act)
            t.g.damaged = {zone_file(t, zones[2])}
            for n in (1, 2):
                if jump(t, act, 1, 2) != "broken":
                    raise Fail("the damaged file opened")
                t.user_load(s, 12)
                t.hop(act, 1, 3, 1, "load"), t.hop(act, 3, 1, 1, "load")           # the other lifts work meanwhile
                if n == 1:
                    t.user_load(s, 12)
            if visits == 1:
                t.world.pop(zones[2])
            else:
                t.world[zones[2]] = t.world[zones[2]][:-1]
            t.hop(act, 1, 2, 1, "level" if visits == 1 else "load")
            if told(t) != (2 if visits == 1 else 1):
                raise Fail("nobody told the player what became of the zone")
            t.g.damaged = set()
            t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 2, 1, "load"), t.hop(act, 2, 1, 1, "load")
        # the save of the hub itself: the one before it, and if there is none the player stays
        s = t.user_save("У Підмісті", act=act)
        t.hop(act, 1, 2, 1, "load")
        s = t.user_save("У зоні", act=act)
        t.g.damaged = {zone_file(t, zones[1])}
        for _ in (1, 2):
            if jump(t, act, 2, 1) != "broken":
                raise Fail("the damaged file opened")
            t.user_load(s, 12)
        t.world[zones[1]] = t.world[zones[1]][:-1]
        t.hop(act, 2, 1, 1, "load")
        t.play(zones[1], 12), t.hop(act, 1, 2)
        s = t.user_save("У зоні", act=act)
        t.g.damaged = {zone_file(t, zones[1])}
        for _ in (1, 2):
            jump(t, act, 2, 1), t.user_load(s, 12)
        stays(t, act, 2, 1)
        t.g.damaged = set()


def test15(t):
    """the save of the hub is lost (most reported: "the act began anew, heroes of level 1"): the player stays where they are, with everything"""
    far = {1: ((2, 1), (3, 1), (3, 2), (6, 1)), 2: ((2, 1), (3, 1), (5, 1))}
    for act, zones in t.acts((1, Z1), (2, Z2)):
        for src, area in far[act]:
            t.play(zones[1], 12)
            if act == 2 and src == 5:
                t.hop(act, 1, 3), t.hop(act, 3, 5)
            else:
                t.hop(act, 1, src)
            assert wipe(t, "\\z%d-" % act)
            stays(t, act, src, 1, area), stays(t, act, src, 1, area)
            near = {(1, 2): 3, (1, 3): 2, (2, 3): 4, (2, 5): 3}.get((act, src))
            if near:                                               # the rest of the act is still open
                t.hop(act, src, near), t.hop(act, near, src, 1, "load"), stays(t, act, src, 1, area)
    if t.act == 2:
        return
    # the race: it can only return by a load; without the file it says so and does not start anything
    t.play("UndeadRE01", 12)
    t.hop(1, 1, 4, 1, "level")
    s = t.user_save("Гонка")
    keep = dict(t.g.fs)
    wipe(t)
    t.g.lua("QueuedTriggerClearBJ() udg_QuitEarly = false udg_ReenteredMap = false udg_RacingRank = 1 TriggerExecute(gg_trg_EndMap)")
    if t.g.run(40) or told(t) != 3:
        raise Fail("race without the save of the hub: message %s" % told(t))
    t.g.fs = keep
    t.user_load(s)
    race_end(t, None, QuitEarly="false", ReenteredMap="false", RacingRank="1")


def test16(t):
    """the game dies in the middle of a jump (before or after the zone was saved), then the last save or checkpoint is loaded"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        t.play(zones[1], 40)
        t.hop(act, 1, 2), t.hop(act, 2, 1), t.hop(act, 1, 3), t.hop(act, 3, 1)
        for k, (src, dst) in enumerate(((1, 2), (2, 1), (1, 3), (3, 1)) * 2):
            s = t.user_save("Перед стрибком", act=act, probe=t.g.ev(PROBE[act]))
            t.g.fault = {"crash", "save"} if k % 2 else {"crash"}
            files = dict(t.g.fs)
            if jump(t, act, src, dst) != "crash":
                raise Fail("no jump")
            t.g.fault = set()
            if [f for f in files if t.g.fs.get(f) is not files[f]]:
                raise Fail("a jump that failed cost zone saves")
            t.user_load(s, 12)
            t.same_state(act, s["probe"], "after the crash")
            t.hop(act, src, dst, 1, "load")
        # a new act: the very first jump dies, there is no zone save at all yet
        t.play(zones[1], 40)
        s = t.user_save("Початок", act=act, probe=t.g.ev(PROBE[act]))
        t.g.fault = {"crash", "save"}
        jump(t, act, 1, 2)
        t.g.fault = set()
        t.user_load(s, 12), t.hop(act, 1, 2, 1, "level"), t.hop(act, 2, 1, 1, "load")


def test17(t):
    """days later: three playthroughs one after another, two games played on from one save; every save finds its own zones"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        def tour(*way):
            for a, b in zip(way, way[1:]):
                t.hop(act, a, b)

        def save(name):
            return t.user_save(name, act=act, probe=t.g.ev(PROBE[act]), at=[k for k, z in zones.items() if z == t.g.cur["map"]][0])

        def load(s):
            t.user_load(s, 12)
            t.same_state(act, s["probe"], "save " + s["name"])
        t.play(zones[1], 12)
        tour(1, 2, 1, 3, 1)
        a = save("Гра А")
        tour(1, 2, 1, 3)
        a2 = save("Гра А далі")
        t.play(zones[1], 12)
        tour(1, 3, 1, 2)
        b = save("Гра Б")
        load(a)                                                    # A once more from the same save, another way
        tour(1, 3, 1, 2, 1, 2)
        a3 = save("Гра А інакше")
        t.play(zones[1], 12)
        tour(1, 2, 1, 2, 1, 2, 1, 3)
        c = save("Гра В")
        for s, way in ((a2, (3, 1, 2, 1)), (b, (2, 1, 3, 1)), (a3, (2, 1, 3, 1)), (c, (3, 1, 2, 1)), (a, (1, 2, 1, 3)), (a2, (3, 1, 3)), (a3, (2, 1, 2))):
            load(s)
            tour(*way)
        # the player deletes the old zone files, begins anew and loads a save of the time before: no zone of the new game may open
        assert wipe(t)
        t.play(zones[1], 12)
        tour(1, 2, 1, 3, 1)
        load(a)
        if told(t) != 4:
            raise Fail("the zone files are deleted and nobody told the player")
        t.world = {}
        t.hop(act, 1, 2, 1, "level"), t.hop(act, 2, 1, 1, "load"), t.hop(act, 1, 3, 1, "level")


def test18(t):
    """a new version of the campaign: old saves do not open (the game's own rule), and the new game must not touch the old files"""
    for act, zones in t.acts((1, Z1), (2, Z2)):
        t.play(zones[1], 12)
        for a, b in ((1, 2), (2, 1), (1, 3), (3, 1), (1, 2), (2, 1)):
            t.hop(act, a, b)
        old = dict(t.g.fs)
        t.g.build += 1
        t.play(zones[1], 12)
        for a, b in ((1, 2), (2, 1), (1, 3), (3, 1), (1, 3), (3, 1), (1, 2)):
            first = zones[b] not in t.world
            t.hop(act, a, b, 1, "level" if first else "load")
        if [f for f in old if t.g.fs.get(f) is not old[f]]:
            raise Fail("the new version wrote over files of the old one")


def test19(t):
    """the maps' own exits: a hero walks into the exit, both heroes into two exits, the portal used again and again"""
    def go(act, src, dst, code, what):
        zones = Z1 if act == 1 else Z2
        t.change(act)
        before = t.g.ev(PROBE[act])
        t.left(zones[src])
        t.g.lua("SIM.mark = %d %s" % (t.step, code))
        t.arrive(act, zones[dst], before, None, what)
        if t.g.run(30):
            raise Fail("%s: then a second jump began, to %s" % (what, t.g.cur["map"]))

    def walk(name, hero="Garek"):
        return "SIM.fire(gg_trg_Zone_to_%s, {unit = udg_Hero_%s}) " % (name, hero)
    ex = "TriggerExecute(gg_trg_Zone_to_%s) "
    lift = ex + "TriggerExecute(gg_trg_%s) "
    t.play("UndeadRE01", 12)
    cave, sea = ex % "Wilderness_Caves", ex % "Cathedral_Exit"
    go(1, 1, 3, cave, "the cave of the hub")
    t.g.lua("udg_MQApotSupplyProgression = 3")
    go(1, 3, 1, walk("Undercity_Exit_2_Cave") + walk("Undercity_Exit_2_Cave", "Anya"), "both heroes in one exit")
    go(1, 1, 6, sea + sea + sea, "the exit used three times at once")
    go(1, 6, 1, ex % "Undercity" * 2, "back from the cathedral, twice")
    go(1, 1, 3, cave + cave, "the cave twice")
    go(1, 3, 2, walk("Capital_Ruins_Exit") + walk("Undercity_Exit_1_Elevator", "Anya"), "two heroes in two exits: the first counts")
    t.g.lua("udg_MQApotSupplyProgression = 3")
    go(1, 2, 5, walk("Arcane_Sanctuary_Exit") + walk("Undercity", "Anya"), "two heroes in two exits")
    go(1, 5, 2, walk("Capital_Ruins_Exit") + walk("Capital_Ruins_Exit", "Anya"), "the sanctuary")
    t.g.lua("udg_MQApotSupplyProgression = 3")
    go(1, 2, 1, walk("Undercity", "Anya"), "Anya alone in the exit")
    # act 2: the map looks four times a second whether a hero stands in an exit
    t.play("UndeadRE02", 12)

    def stand(act, src, dst, other=None):
        def put(i, d):
            return ("do local r = FK_GetTransitionExitRegion(FK_FindTransitionBySourceAndTarget(%d, %d)) SetUnitX(udg_PlayerUnits[%d], GetRectCenterX(r)) "
                    "SetUnitY(udg_PlayerUnits[%d], GetRectCenterY(r)) end " % (src, d, i, i))
        return "udg_Transitions_Blocked = false " + put(1, dst) + put(2, other or dst)
    for src, dst, other in ((1, 2, None), (2, 1, None), (1, 3, None), (3, 4, None), (4, 3, None), (3, 5, None), (5, 3, None), (3, 1, None), (1, 3, None)):
        manual = t.g.ev("FK_FindTransitionBySourceAndTarget(%d, %d).ManualOnly == true" % (src, dst))
        if manual:
            t.g.log.append("manual only: %d -> %d" % (src, dst))
            t.hop(2, src, dst)
        else:
            go(2, src, dst, stand(2, src, dst, other), "act 2, exit %d -> %d" % (src, dst))


def dump(t):
    """Every number and truth value of the map's own variables; texts differ by language."""
    return dict(x.split("=", 1) for x in t.g.ev("""(function() local r = {} for k, v in pairs(_G) do if type(k) == "string" and k:sub(1, 4) == "udg_" then
        if type(v) == "number" or type(v) == "boolean" then r[#r + 1] = k .. "=" .. tostring(v)
        elseif type(v) == "table" then for i, w in pairs(v) do if type(w) == "number" or type(w) == "boolean" then r[#r + 1] = k .. "[" .. tostring(i) .. "]=" .. tostring(w) end end end end end
        return table.concat(r, "\\n") end)()""").split("\n"))


def test20(t):
    """the same walk in Blizzard's scripts and in ours: after every jump all variables of the quests and heroes are the same"""
    o = Test(t.args, 3, t.g.campaign, True)
    o.g.used, o.g.read = t.g.used, t.g.read
    ways = {1: ((1, 2, 1), (2, 5, 1), (5, 2, 3), (2, 3, 3), (3, 1, 1), (1, 6, 1), (6, 1, 1), (1, 3, 2), (3, 2, 2), (2, 1, 1), (1, 2, 1)),
            2: ((1, 2, 1), (2, 1, 1), (1, 3, 1), (3, 4, 1), (4, 3, 1), (3, 5, 1), (5, 1, 1), (1, 3, 1), (3, 1, 1), (1, 7, 1))}
    import random
    rnd = random.Random(20)
    for act, zones in t.acts((1, Z1), (2, Z2)):
        for x in (t, o):
            x.play(zones[1], 12)
        names = {}
        for m in zones.values():
            lua = t.args.source.script(m)
            names[m] = sorted(set(re.findall(r"Store(Integer|Boolean)BJ\((udg_\w+), \"(\w+)\", udg_TransitionKey", lua)))
        for k, (a, b, area) in enumerate(ways[act]):
            code = ""
            for kind, v, key in names[zones[a]]:
                if v not in ("udg_TransitionSource", "udg_TransitionTargetArea", "udg_Bool_AnyaInParty", "udg_Bool_GarekInParty", "udg_OQRallyProgression", "udg_BonusSkillPointsGiven"):
                    code += "%s = %s " % (v, rnd.randint(0, 5) if kind == "Integer" else rnd.choice(("true", "false")))
            if act == 2:
                for v in ("udg_QJ_Completed", "udg_QJ_Discovered", "udg_QJ_Enabled"):
                    code += "if %s ~= nil then for i = 1, 40 do %s[i] = (i * %d) %% 7 < 3 end end " % (v, v, rnd.randint(1, 6))
            got = []
            for x in (t, o):
                before = x.leave(act, a, b, area, after=code)
                # act 2: the quests change after `before` was read; dump() compares them
                x.arrive(act, zones[b], before if act == 1 else None, None, "%s -> %s" % (zones[a], zones[b]))
                got.append(dump(x))
            diff = {v: (got[0].get(v), got[1].get(v)) for v in set(got[0]) | set(got[1])
                    if got[0].get(v) != got[1].get(v) and v != "udg_TransitionTarget"}         # ours clears it on arrival
            if diff:
                raise Fail("%s -> %s, ours / Blizzard's: %s" % (zones[a], zones[b], sorted(diff.items())[:12]))
        t.g.log.append("act %d: %d variables compared after each jump" % (act, len(got[0])))


def test21(t):
    """everything at once: a long random walk with crashes, damaged and deleted files, restarts of a map, saves of the race, both acts"""
    import random
    rnd, saves, act, t.loose = random.Random(t.seed * 7919 + t.g.mode), {}, 1, True
    ways = {1: [w for w in patch_go.AREAS.items() if 4 not in w[0]],
            2: [((1, 2), 1), ((2, 1), 1), ((1, 3), 1), ((3, 1), 1), ((3, 4), 1), ((4, 3), 1), ((3, 5), 1), ((5, 3), 1), ((5, 1), 1)]}
    zone_of = {**{m: (1, z) for z, m in Z1.items()}, **{m: (2, z) for z, m in Z2.items()}}
    t.count = {}

    def checkpoint():
        c = t.g.checkpoint
        if c and c[0].run is t.g.cur:
            saves["checkpoint"] = dict(snap=c[0], name=c[1], world=dict(t.world), act=act, probe=None)

    def save(name):
        saves[name] = t.user_save(name, act=act, probe=t.g.ev(PROBE[act]))

    def load(s):
        t.user_load(s, rnd.choice((1, 5, 12)))
        if s["probe"]:
            t.same_state(s["act"], s["probe"], "loaded %s" % s["name"])

    def travel(a, b, area):
        zones = Z1 if act == 1 else Z2
        before = t.leave(act, a, b, area)
        what = "%s -> %s" % (zones[a], zones[b])
        kind = t.g.run(40)
        if kind in ("broken", "crash"):                            # the player starts the game again and loads what they have
            t.count[kind] = t.count.get(kind, 0) + 1
            t.g.fault = set()
            load(saves[rnd.choice(sorted(saves))])
            return
        if kind is None:
            raise Fail(what + ": the map did not end")
        here = t.g.cur["map"]
        if here == zones[a] and b == 1:
            t.count["stayed"] = t.count.get("stayed", 0) + 1
            if told(t) and not wiped[0]:
                raise Fail(what + ": called off although nothing was lost")
        elif here != zones[b]:
            raise Fail("%s: opened %s" % (what, here))
        t.same_zone(here, kind, what)
        if t.g.run(12):
            raise Fail(what + ": left again at once")
        t.check_errors(what)
        t.same_state(act, before, "%s (%s)" % (what, kind))
        checkpoint()
    wiped = [False]
    t.play("UndeadRE01", 12)
    save("Початок")
    for step in range(t.steps):
        act, zone = zone_of[t.g.cur["map"]]
        x = rnd.random()
        files = sorted(f for f in t.g.fs if "ua_zones" in f)
        if x < 0.55:
            (a, b), area = rnd.choice([w for w in ways[act] if w[0][0] == zone])
            if rnd.random() < 0.08:
                t.g.fault = {"crash", "save"} if rnd.random() < 0.5 else {"crash"}
            travel(a, b, area)
            t.g.fault = set()
        elif x < 0.70:
            t.g.run(rnd.choice((0.0, 1.0, 7.0)))
            save(rnd.choice(("Альфа", "Бета", "Гамма", "швидке збереження")))
        elif x < 0.84:
            load(saves[rnd.choice(sorted(saves))])
        elif x < 0.88 and files:
            t.g.damaged.add(rnd.choice(files))
            wiped[0] = True
        elif x < 0.91 and files:
            wipe(t, rnd.choice(files))
            wiped[0] = True
        elif x < 0.94 and act == 1 and zone == 1:
            t.change(1)
            before = t.g.ev(PROBE[1])
            t.hop(1, 1, 4, 1, "level")
            s = t.user_save("Гонка", act=1, probe=None)
            if rnd.random() < 0.5:
                load(saves[rnd.choice(sorted(saves))])
                t.user_load(s)
            race_end(t, before, QuitEarly="false", ReenteredMap="false", RacingRank="2")
        elif x < 0.96 and act == 1 and zone == 1:
            t.change(1)
            t.victory(1, "UndeadRE02")
            act = 2
        elif x < 0.98:
            act = rnd.choice((1, 2))
            t.play((Z1, Z2)[act - 1][1], 12)
        elif t.world.get(t.g.cur["map"]) is None or zone != 1:
            m, world = t.g.cur["map"], dict(t.world)               # "restart" after a defeat: the map begins again, the other zones stay
            if t.g.ev("FKSV.jumped") or t.g.cur["hist"][-1][0] != "load":
                t.g.log.append("RESTART " + m)
                t.g.start(m), t.g.run(12)
                t.world = {k: v for k, v in world.items() if zone != 1}
                t.g.lua("QueuedTriggerClearBJ()")


def test22(t):
    """the voice mode: chosen in one zone, it holds in every other one, after jumps back, loads and in the next act"""
    if not t.g.a.voice:
        return
    def is_mode(m, what):
        t.g.run(3)
        n = t.g.ev("FKVO.mode")
        if n != m:
            raise Fail("%s: voice mode %s instead of %s" % (what, n, m))
        bad = t.g.ev("""(function() local n = 0 for _, l in ipairs(FKVO.lines) do
            if type(l[FKVO.mode + 1]) == "function" or l[FKVO.mode + 1] == nil then n = n + 1 end end return n end)()""")
        if bad:
            raise Fail("%s: %d lines have no sound in mode %d" % (what, bad, n))
    for act, way in ((1, ((1, 2, 1), (2, 1, 1), (1, 3, 1), (3, 2, 2), (2, 1, 1), (1, 6, 1), (6, 1, 1))), (2, ((1, 2, 1), (2, 1, 1), (1, 3, 1), (3, 1, 1)))):
        zones = Z1 if act == 1 else Z2
        t.play(zones[1], 12)
        mode = t.g.ev("FKVO.mode")
        for k, (a, b, area) in enumerate(way):
            mode = k % 3 + 1
            t.g.lua("FKVO_Choose(%d)" % mode)
            is_mode(mode, "chosen in " + zones[a])
            s = t.user_save("озвучка", act=act, probe=None)
            t.hop(act, a, b, area)
            is_mode(mode, "%s -> %s" % (zones[a], zones[b]))
            other = mode % 3 + 1
            t.g.lua("FKVO_Choose(%d)" % other)
            t.user_load(s, 3)                                      # an older save, the mode is the last choice of the player
            is_mode(other, "loaded in " + zones[a])
            t.hop(act, a, b, area)
            is_mode(other, "again %s -> %s" % (zones[a], zones[b]))


def test23(t):
    """the end of the campaign: the closing film in the voice mode of the player; "go menu" opens every entry"""
    names = {1: "FKOutro1", 2: "OutroRE", 3: "FKOutro3"}
    t.play("UndeadRE01", 12)
    t.g.lua("SIM.chat('go menu')")
    t.g.run(2)
    if t.g.buttons != set(range(len(patch_menu.MENU))):
        raise Fail("go menu: %s" % sorted(t.g.buttons))
    for mode in (2, 1, 3) if t.g.a.voice else (2,):
        for how in ("film", "last scene"):
            t.play("UndeadRE03b", 12)
            if t.g.a.voice:
                t.g.lua("FKVO_Choose(%d)" % mode)
                t.g.run(2)
            if t.g.ev("SIM.film") is not None:
                raise Fail("a film at the start: %s" % t.g.ev("SIM.film"))
            t.g.lua("QueuedTriggerClearBJ() " + ("SIM.chat('film')" if how == "film" else "TriggerExecute(gg_trg_Cinematic_05_Setup_CS)"))
            end = t.g.run(5)
            t.check_errors("closing film")
            if t.g.ev("SIM.film") != names[mode]:
                raise Fail("mode %d, %s: the film is %s" % (mode, how, t.g.ev("SIM.film")))
            if how == "film" and end != "menu":
                raise Fail("the map does not end: %s" % end)


def test24(t):
    """the lift of a hub: as the story has it without "go"; after a "go" there and back with it, twice; the help has no "|n" """
    lifts = {1: ("gg_trg_Elevator_StepFromTQ", "udg_Hero_Garek", "gg_trg_FastTravel_BtnClicked_External_Map_Elevator", "udg_DialogueBtn_TravelToWilderness"),
             2: ("gg_trg_Elevator_Dialog", "udg_PlayerUnits[1]", "gg_trg_Elevator_Dialog_Click_FV", "udg_Elevator_Dialog_Button_02")}
    for act, zones in t.acts((1, Z1), (2, Z2)):
        step, hero, click, button = lifts[act]

        def offered():
            t.g.lua("QueuedTriggerClearBJ() udg_GameOver = false SIM.dialog = {} SIM.fire(%s, {unit = %s})" % (step, hero))
            t.g.run(4)
            return t.g.ev("#SIM.dialog")

        def ride(want, ways):
            if offered() != ways:
                raise Fail("act %d: the lift offers %d ways after a go" % (act, t.g.ev("#SIM.dialog")))
            before = t.g.ev(PROBE[act])
            t.g.lua("SIM.mark = %d SIM.fire(%s, {button = %s})" % (t.left(zones[1]), click, button))
            t.arrive(act, zones[3], before, want, "act %d, with the lift to zone 3" % act)

        t.play(zones[1], 12)
        n = offered()                       # act 1: the other half and "stay"; act 2: the lift does not answer before its quest
        if n != (2 if act == 1 else 0):
            raise Fail("act %d: without go the lift offers %d ways" % (act, n))
        t.play(zones[1], 12)
        t.change(act)
        t.g.lua("SIM.texts = {} SIM.chat('go')")
        said = t.g.ev("table.concat(SIM.texts, ' ')")
        if "go 3" not in said or "|n" in said or "\n" not in said:
            raise Fail("the help: " + said)
        ways = 4 if act == 1 else 2         # act 1: the other half, zones 2 and 3, "stay"
        ride("level", ways)
        t.hop(act, 3, 1, 1, "load")
        ride("load", ways)
        # there with "go", back, there with the lift; and a hub that never heard a go: left by its own exit, "go" typed in a zone
        for own in (False, True):
            t.play(zones[1], 12)
            t.change(act)
            if own:
                t.hop(act, 1, 3, 1, "level")
            else:
                t.g.lua("QueuedTriggerClearBJ() SIM.mark = %d SIM.chat('go 3')" % t.left(zones[1]))
                t.arrive(act, zones[3], None, "level", "go 3")
            t.hop(act, 3, 1, 1, "load")
            ride("load", ways - 1 if own and act == 1 else ways)            # only the zone they come from


TESTS = {n: globals()["test%d" % n] for n in range(1, 25)}
# These do the same in both acts, one after the other: here each act is a job of its own. The others need both acts, or have only one
BY_ACT = (3, 6, 7, 9, 10, 12, 13, 14, 15, 16, 17, 18, 20, 24)
# --control: faults put in on purpose; the test named must fail, otherwise it proves nothing
LAST = ("*", 'StoreInteger(c, "last", FKSV.own, FKSV.ver[FKSV.own][#FKSV.ver[FKSV.own]])', "DoNothing()")
FREE = [LAST, ("*", "while n < 5000 and FKSV_At(FKSV_File(z, n)) ~= nil do", "while false do")]
HUB = ("*", "  if z == FKSV.zones[1] then\n    -- The hub", "  if false then\n    -- The hub")
# (tests 22 and 23 need --voice)
TELL = '    if FKSV.own ~= "UndeadRE01_04" then FKSV_Tell(0, nil, 0) end\n'
CONTROL = {
    "the hero has another name in one zone": (1, [("UndeadRE01_03", 'StringIdentity("TRIGSTR_912")', '"Гарек"')]),
    "a zone save is not found": (2, [("UndeadRE02_02", "function SaveGameExists(p)\n", "function SaveGameExists(p)\n  do return false end\n")]),
    "a new game writes over the zone saves of another one": (3, FREE),
    "the race forgets the table of the zones": (4, [("UndeadRE01_04", "  if FKSV.own ~= FKSV.zones[1] then msg = FKSV_Read() end\n", "")]),
    "no menu entry for act 2": (5, [("UndeadRE01_03", "ShowCustomCampaignButton(true, 2)", "DoNothing()"), ("UndeadRE02", "ShowCustomCampaignButton(true, 2)", "DoNothing()")]),
    "a second \"go\" during a jump is not refused": (7, [("*", 'FKGO_Say("Перехід уже почався.") return end', "end")]),
    "act 1: go does not change the half of the hub": (6, [("UndeadRE01", "      ConditionalTriggerExecute(gg_trg_Enforce_Camera_Bounds_TQ)\n      return true", "      return true")]),
    "act 2: go does not change the half of the hub": (6, [("UndeadRE02", "udg_InCaves and gg_rct_CamBoundsST or gg_rct_CamBoundsUCLL", "gg_rct_CamBoundsUCLL")]),
    "act 1: the lift knows nothing of go": (24, [("UndeadRE01", "return FKGO.lift == true or FKGO.been[zone] == true or story()", "return story()")]),
    "act 2: the lift knows nothing of go": (24, [("UndeadRE02", "return FKGO.lift == true\n", "return false\n")]),
    "a loaded save takes the table of the last game": (8, [("*", TELL, "    FKSV_Read()\n")]),
    "a hero stays behind and also goes": (9, [("UndeadRE01", "  RemoveUnit(udg_TransitionHero)\n", "")]),
    "an older state of a zone opens without a word": (10, [("*", "return f, l[i], i < #l end", "return f, l[i], false end")]),
    "the flag of a jump stays set": (11, [("*", "  FKSV.travel = false\n", "")], 6),
    "a checkpoint does not know its zones": (12, [("*", "  local msg = 0\n  if FKSV.jumped then\n", "  local msg = 0\n  if not FKSV.jumped then FKSV.ver = {} end\n  if FKSV.jumped then\n")]),
    "zone saves are used again": (13, FREE + [("*", "if #l > 0 and l[#l] >= n then n = l[#l] + 1 end", "")]),
    "the number of a deleted file is used again": (17, [LAST]),
    "a damaged file is tried for ever": (14, [("*", "if FKSV_Tries(c, z, l[i]) < 2 then", "if true then")]),
    "the act begins anew when the save of the hub is lost": (15, [HUB]),
    "a jump that is called off writes to a cache nobody reads": (15, [("*", 'local c = InitGameCache("UA_Campaigns.w3v")\n    StoreInteger', 'local c = InitGameCache("Campaigns.w3v")\n    StoreInteger')]),
    "one crash and a good file is never opened again": (16, [("*", "if FKSV_Tries(c, z, l[i]) < 2 then", "if FKSV_Tries(c, z, l[i]) < 1 then")]),
    "two games that began with one save share files": (17, FREE),
    "a new version writes over the files of the old one": (18, FREE),
    "two exits at once": (19, [("*", "if FKSV.leaving or udg_TransitionTarget == 0 then", "if false then")]),
    "a quest does not travel": (20, [("UndeadRE01_03", '"QuestGordoProgress"', '"QuestGordoProgres"')]),
    "the voice mode does not reach the next zone": (22, [("*", "  FKVO.mode = FKVO_Stored() or 2\n", "")]),
    "the voice mode of an old save comes back": (22, [("*", "    if m ~= nil and m ~= FKVO.mode then FKVO_SetMode(m, false) end\n", "")]),
    "the closing film does not follow the voice mode": (23, [("UndeadRE03b", "[FKVO.mode] or", "[2] or")]),
    "a restart right after a load takes the table of the last game": (21, [("*", TELL, ""), ("*", '    FKSV_Note("loaded by the player", msg)', TELL)], 2),
}


def job(a, n, mode, disk=None, breaks=(), act=None):
    """One test on its own disk: (failed?, text, {map: (digest of its script, {string it asked for: text})}, seconds)."""
    began = time.time()
    t, res = Test(a, mode, a.campaign, a.official, disk, breaks, act), None
    try:
        TESTS[n](t)
        if t.g.long and not a.official:
            raise Fail("paths over 43 characters: %s" % sorted(t.g.long)[:3])
    except (Fail, AssertionError, lupa.LuaError) as e:
        res = str(e)[:900]
    jumps = sum(1 for x in t.g.log if x.split()[0] in ("start", "load"))
    out = "%s  (%d maps opened, %d saves replayed, %d kinds of script errors)" % ("FAIL " + res if res else "OK", jumps, t.g.replays, len(t.noise))
    if a.v:
        out += "\n   " + "\n   ".join(t.g.log)
    if a.v:
        for (m, _), (where, e) in t.noise.items():
            out += "\n   ! %s [%s] %s" % (m, where, e[:330])
    return bool(res), out, {k: (d, t.g.read[k]) for k, d in t.g.used.items()}, time.time() - began


# ---------------------------------------------------------------- --fast: what is proven already
DONE = common.work("cache", "simulate.json")


def digest(x):
    return hashlib.sha256(json.dumps(x, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def ground(a):
    """What every test depends on: the model and the tests (this file from the imports to the line above), the ways and menu entries
    they read from the patches, the functions of the game."""
    me = open(__file__, encoding="utf-8").read()
    files = [open(os.path.join(a.source.api, n), "rb").read() for n in ("common.j", "Blizzard.j")]
    me = me[me.index("\nimport "):me.index("# ------", me.index("\ndef job("))].encode("utf-8")
    return digest([hashlib.sha256(x).hexdigest() for x in [me] + files]
                  + [sorted(map(repr, patch_go.AREAS.items())), patch_menu.MENU, common.MAPS, lupa.__version__])


def now(a, name):
    """(digest of the script, strings) of a map as they are today; `name` = "UndeadRE01" or "UndeadRE01 official"."""
    m, _, official = name.partition(" ")
    g = Game(a, 4, a.campaign, bool(official))
    return g.script(m)[1], g.strings(m)


class Proven:
    """The passed tests. An entry counts only while everything the test depended on is the same."""

    def __init__(self, a):
        self.a, self.ground, self.data = a, ground(a), common.read_json(DONE, {"passed": {}, "asked": {}})
        self.what = "%s%s%s%s seed %d steps %d" % (a.campaign, " voice" if a.voice else "", " official" if a.official else "", " as " + a.renamed if a.renamed else "", a.seed, a.steps)

    def key(self, name):
        return "%s, %s" % (name, self.what)

    def seconds(self, name):
        return self.data["passed"].get(self.key(name), {}).get("sec", 60)

    def look(self, work, pool):
        """({names of jobs} that are proven, {map: what is another one now})"""
        old = {w: self.data["passed"].get(self.key(w)) for w in work}
        old = {w: x for w, x in old.items() if x and x["ground"] == self.ground}
        names = sorted({n for x in old.values() for n in x["maps"]})
        today = dict(zip(names, pool.map(now, [self.a] * len(names), names)))
        good, other, texts = set(), {}, {}

        def same(name, was):
            script, strings = today[name]
            if was[0] != script:
                other[name] = "script"
                return False
            if (name, was[1]) not in texts:
                texts[name, was[1]] = digest({k: strings.get(k) for k in self.data["asked"][was[1]]})
            if texts[name, was[1]] != was[2]:
                other.setdefault(name, "texts the script reads")
                return False
            return True
        for w, x in old.items():
            if all([same(name, was) for name, was in x["maps"].items()]):
                good.add(w)
        return good, other

    def note(self, name, failed, maps, sec):
        passed = self.data["passed"]
        passed.pop(self.key(name), None)
        if not failed:
            entry = {}
            for m, (script, read) in maps.items():
                asked = sorted(k for k in read if k is not None)
                self.data["asked"][digest(asked)] = asked
                entry[m] = [script, digest(asked), digest({k: read[k] for k in asked})]
            passed[self.key(name)] = {"ground": self.ground, "sec": round(sec, 1), "maps": entry}
        for k in [k for k, x in passed.items() if x["ground"] != self.ground]:
            del passed[k]                                   # these cannot count any more
        used = {x[1] for y in passed.values() for x in y["maps"].values()}
        self.data["asked"] = {k: v for k, v in self.data["asked"].items() if k in used}
        os.makedirs(os.path.dirname(DONE), exist_ok=True)
        with open(DONE + ".new", "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False)
        os.replace(DONE + ".new", DONE)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", help="data of another version of the game (default: config.json)")
    ap.add_argument("--test", type=int, nargs="+", default=sorted(TESTS))
    ap.add_argument("--mode", type=int, nargs="+", help="default: all six, with --fast 1 and 4")
    ap.add_argument("--fast", action="store_true", help="leave out what is proven for exactly these scripts")
    ap.add_argument("--seed", type=int, default=1, help="tests 11, 21: another walk")
    ap.add_argument("--steps", type=int, default=80, help="tests 11, 21: length of the walk")
    ap.add_argument("--campaign", default="FK_UA")
    ap.add_argument("--renamed", metavar="NAME", help="the player renamed the .w3n to NAME")
    ap.add_argument("--official", action="store_true", help="the scripts as Blizzard ships them (to tell our errors from the model's)")
    ap.add_argument("--control", action="store_true", help="put in known faults: every test must notice its own")
    ap.add_argument("--voice", action="store_true", help="the maps with the voice modes built in")
    ap.add_argument("--jobs", type=int, default=max(1, (os.cpu_count() or 4) * 2 // 3))
    ap.add_argument("-v", action="store_true", help="the log of saves and jumps, the script errors")
    a = ap.parse_args()
    a.source = common.Version(a.version)
    began, bad = time.time(), []
    modes = [3] if a.official else a.mode or ([1, 4] if a.fast else [1, 2, 3, 4, 5, 6])
    if a.control:
        work = [(k, n, mode[0] if mode else 4, None, b) for k, (n, b, *mode) in CONTROL.items() if n != 22 or a.voice]
    else:
        work = [("test %d mode %d%s" % (n, mode, " act %d" % act if act else ""), n, mode, a.renamed, (), act)
                for n in a.test for mode in modes for act in ((1, 2) if n in BY_ACT else (None,))]
    with concurrent.futures.ProcessPoolExecutor(a.jobs) as pool:
        proven = Proven(a)
        if a.fast and not a.control:
            good, other = proven.look([w[0] for w in work], pool)
            print("%d of %d are proven already" % (len(good), len(work)) + "".join("\n  changed: %s (%s)" % x for x in sorted(other.items())), flush=True)
            work = [w for w in work if w[0] not in good]
        if not a.control:                                   # the long ones first: nobody waits for a last one
            work.sort(key=lambda w: -proven.seconds(w[0]))
        print("%d tests to run, %d at a time" % (len(work), a.jobs), flush=True)
        run = {pool.submit(job, a, *w[1:]): w for w in work}
        for i, f in enumerate(concurrent.futures.as_completed(run), 1):
            w, (failed, out, maps, sec) = run[f], f.result()
            if failed != a.control:
                bad.append(w[0])
            if not a.control:
                proven.note(w[0], failed, maps, sec)
            print("[%d/%d] %s: %s" % (i, len(run), w[0], ("noticed: " if failed else "NOT NOTICED ") + out[:260] if a.control else out), flush=True)
    print("%s, %.0f s" % ("%d FAILED: %s" % (len(bad), "; ".join(sorted(bad))) if bad else "all %d as they should be" % len(run) if run else "nothing to run", time.time() - began))
    if a.fast and not a.control and len(modes) < 6:
        print("modes %s were not looked at: before a release simulate.py without --fast" % ", ".join(str(m) for m in range(1, 7) if m not in modes))
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
