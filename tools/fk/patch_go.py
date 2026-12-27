"""Patch 4 of a map script, only in test builds: chat commands.

  go, go 3   lists the zones, jumps to zone 3; typed in a hub, both also open its lift (see LIFT)
  go menu    opens every entry of the campaign menu, so that a tester can start any act, the interlude or the last map
  film       last map: ends the campaign, with the closing film in the voice mode chosen (patch_outro.py)

The jumps and the end use the map's own way of leaving, so they test the real thing.
"""
from common import ACT1, ACT2, MAIN

# --- test builds: "go 3" in the chat jumps to zone 3, so all ways can be tried in some minutes -------------------------------
GO = r"""
FKGO = {main = main, zones = {%(names)s}}
function FKGO_Say(s)
  DisplayTimedTextToPlayer(Player(1), 0.0, 0.0, 20.0, s)
end
function FKGO_Chat()
  local s = GetEventPlayerChatString()
  if string.find(s, "menu") ~= nil or string.find(s, "меню") ~= nil then
    for i = 1, %(menu)d do ShowCustomCampaignButton(true, i) end
    FKGO_Say("Усі розділи відкрито. Вийдіть у меню кампанії та виберіть потрібний.")
    return
  end
  local n = string.match(s, "(%%d+)%%s*$")
  n = math.tointeger(tonumber(n or "0"))
  FKSV_Note("go", n)
  if QueuedTriggerGetIndex(%(film)s) ~= -1 then FKGO_Say("Перехід уже почався.") return end
%(jump)s
end
function FKGO_Help()
  local t = {}
  for i = 1, 7 do if FKGO.zones[i] ~= nil and i ~= %(own)d then t[#t + 1] = "|cffffcc00go " .. I2S(i) .. "|r " .. FKGO.zones[i] end end
  t[#t + 1] = "|cffffcc00go menu|r відкрити всі розділи в меню кампанії"
%(open)s  FKGO_Say("|cff32CD32Тестова збірка.|r Напишіть у чат:\n" .. table.concat(t, "\n"))          -- "|n" is no new line in a message
end
%(lift)sfunction main()
  FKGO.main()
  local t = CreateTrigger()
  for _, p in ipairs({"go ", "го "}) do TriggerRegisterPlayerChatEvent(t, Player(1), p, false) end
  TriggerAddAction(t, FKGO_Chat)
  local h = CreateTrigger()
  TriggerRegisterPlayerChatEvent(h, Player(1), "go", true)
  TriggerRegisterPlayerChatEvent(h, Player(1), "го", true)
  TriggerAddAction(h, FKGO_Help)
end
"""
# the last map: the end of the campaign at once, as after its last scene
FILM = r"""
FKGO = {main = main}
function main()
  FKGO.main()
  local t = CreateTrigger()
  TriggerRegisterPlayerChatEvent(t, udg_Player14_ThePlayer, "film", true)
  TriggerRegisterPlayerChatEvent(t, udg_Player14_ThePlayer, "фільм", true)
  TriggerAddAction(t, function()
    TriggerExecute(gg_trg_Next_Level_Prep)
    TriggerSleepAction(1.0)
    TriggerExecute(gg_trg_Next_Level_Run)
  end)
end
"""
# act 1: (from, to) = arrival area, as the map's own exits have them
AREAS = {(1, 2): 1, (2, 1): 1, (1, 3): 1, (3, 1): 1, (3, 2): 2, (2, 3): 3, (2, 5): 1, (5, 2): 3, (1, 6): 1, (6, 1): 1, (1, 4): 1}
GO1 = r"""  local area = ({%(areas)s})[n]
  if area == nil then FKGO_Say("Звідси туди не можна. Доступно: go %(list)s") return end
  if udg_Hero_Garek ~= nil and IsUnitAliveBJ(udg_Hero_Garek) then udg_Bool_GarekInParty = true end
  if udg_Hero_Anya ~= nil and IsUnitAliveBJ(udg_Hero_Anya) then udg_Bool_AnyaInParty = true end
  if n == 4 and udg_OQRallyProgression < 2 then udg_OQRallyProgression = 2 end
%(side)s  udg_TransitionTarget = n
  udg_TransitionTargetArea = area
  QueuedTriggerAddBJ(gg_trg_Zone_Begin_MiniCinematic_Q, true)"""
GO2 = r"""  local route = FK_FindTransitionBySourceAndTarget(%(own)d, n)
  if route == nil then FKGO_Say("Звідси туди не можна.") return end
%(side)s  FK_StopExitDetection()
  FK_StartTransitionState(route)
  FK_RequestPerformMapTransition()"""
# The hubs have two halves, far apart, each with its own camera bounds, and the way back always ends in the half where the real exit is:
# act 1 the upper city; act 2 the tunnels for zone 2, else the city. A "go" from the other half (act 1: right after the opening)
# saved the wrong bounds, and on the way back the camera was locked in the other half: a black map, the heroes out of reach.
# So the half is changed where the zone is left, under the mask, before it is saved.
SIDE1 = r"""  FKGO.lift = true
  if FKGO.side == nil then
    FKGO.side = TriggerAddCondition(gg_trg_Transition, Condition(function()
      udg_Bool_PartyInLC = false
      udg_Bool_PartyInTQ = true
      ConditionalTriggerExecute(gg_trg_Enforce_Camera_Bounds_TQ)
      return true
    end))
  end
"""
SIDE2 = r"""  FKGO.lift = true
  if FKGO.side == nil then
    FKGO.side = TriggerAddCondition(FK_TRANSITION_TRIGGERS.Transition, Condition(function()
      udg_InCaves = FK_GetActiveTransition().TargetZone == 2
      SetCameraBoundsToRectForPlayerBJ(udg_PlayerUser, udg_InCaves and gg_rct_CamBoundsST or gg_rct_CamBoundsUCLL)
      return true
    end))
  end
"""
# The lift of a hub offers a zone only when the story has come so far, and a "go" does not move the story: who jumped out and came back
# could not ride out again. After a "go" in the hub, or back from such a zone, the lift takes the player there; the quests stay as they are.
# These functions are asked by name each time, only Trig_Elevator_Dialog_Conditions is taken once, inside main().
OPEN = r"""  FKGO.lift = true
  t[#t + 1] = "Підйомник тепер возить і без завдань. Якщо ви на ньому, зійдіть і зайдіть знову."
"""
LIFT1 = r"""FKGO.been = {}
function FKGO_Lift(zone, story)
  return function()
    if udg_TransitionSource == zone then FKGO.been[zone] = true end
    return FKGO.lift == true or FKGO.been[zone] == true or story()
  end
end
Trig_Elevator_StepFromLC_Func013C = FKGO_Lift(2, Trig_Elevator_StepFromLC_Func013C)
Trig_Elevator_StepFromTQ_Func013C = FKGO_Lift(2, Trig_Elevator_StepFromTQ_Func013C)
Trig_Elevator_StepFromLC_Func015C = FKGO_Lift(3, Trig_Elevator_StepFromLC_Func015C)
Trig_Elevator_StepFromTQ_Func015C = FKGO_Lift(3, Trig_Elevator_StepFromTQ_Func015C)
"""
LIFT2 = r"""function FKGO_Lift()
  local z = FK_TRANSITION_STATE.SourceZone
  if z == 3 or z == 4 or z == 5 then FKGO.lift = true end
  return FKGO.lift == true
end
FKGO.story, FKGO.step = Trig_Elevator_Show_Dialog_Func006C, Trig_Elevator_Dialog_Conditions
function Trig_Elevator_Show_Dialog_Func006C() return FKGO_Lift() or FKGO.story() end
function Trig_Elevator_Dialog_Conditions() return FKGO.step() or FKGO_Lift() and Trig_Elevator_Dialog_Func033C() end
"""
ZONES = {
    1: ({1: "Підмісто", 2: "Руїни Столиці", 3: "Тірісфальське перелісся", 4: "Сріблястий заїзд", 5: "Святилище", 6: "Собор"},
        {"UndeadRE01": 1, "UndeadRE01_02": 2, "UndeadRE01_03": 3, "UndeadRE01_04": 4, "UndeadRE01_05": 5, "UndeadRE01_06": 6}),
    2: ({1: "Підмісто", 2: "Забута лощина", 3: "Селища Тірісфалю", 4: "Табір Чорного Каменю", 5: "Варта Світанку", 7: "Багряний монастир"},
        {"UndeadRE02": 1, "UndeadRE02_01": 2, "UndeadRE02_02": 3, "UndeadRE02_03": 4, "UndeadRE02_04": 5, "UndeadRE02_06": 7}),
}


def go_commands(m, lua):
    """Test builds only."""
    for act, (names, own) in ZONES.items():
        if m in own and m != "UndeadRE01_04":
            me = own[m]
            ways = {b: k for (a, b), k in AREAS.items() if a == me}
            jump = (GO1 % {"areas": ", ".join("[%d] = %d" % w for w in sorted(ways.items())), "list": ", ".join(map(str, sorted(ways))),
                           "side": SIDE1 if me == 1 else ""} if act == 1 else GO2 % {"own": me, "side": SIDE2 if me == 1 else ""})
            show = names if act == 2 else {k: x for k, x in names.items() if k in ways}
            return lua + GO % {"names": ", ".join('[%d] = "%s"' % x for x in show.items()), "jump": jump, "own": me, "menu": len(MAIN["menu"]),
                              "film": "gg_trg_Zone_Begin_MiniCinematic_Q" if act == 1 else "FK_TRANSITION_BEGIN_TRIGGER",
                              "open": OPEN if me == 1 else "", "lift": (LIFT1 if act == 1 else LIFT2) if me == 1 else ""}, {"go": 1}
    return lua, None


def apply(m, lua, b):
    if b.go and m == MAIN["maps"][-1]:
        return {}, lua + FILM, {"film": 1}
    if not b.go or m not in ACT1 + ACT2:
        return {}, lua, None
    lua, rep = go_commands(m, lua)
    return {}, lua, rep
