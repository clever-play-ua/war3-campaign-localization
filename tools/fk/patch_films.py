"""Patch 7 of a map script: Ukrainian lines in the model cinematics.

Problem: their English voices are not sounds of the map, they are inside the one sound track of the film. So the film gets silence
at the path of its track, the map plays a copy of the track at the volume of the mode, and our lines at the times of the subtitles.
"""
import math, os, re

from common import PREFIX
from patch_voice import ogg_ms

# --- model cinematics: their English voices are inside the cinematic model (e.g. A0M4C010_ShutUp.mdl); the map's own
# sound handles for those lines (gg_snd_HRE01_C030_...) are never played, so the voice modes cannot swap them ------------
MC_PATH = "Sound\\Dialogue\\FK_UA\\mc\\%s.ogg"        # %s = string id of the subtitle line
# map -> {cinematic: line-id prefix of its subtitle lines in order (takes from <vo>/../uk/<id>.ogg, 0.15 s lead-in),
#         or None = <vo>/../c010_ogg/<string id>.ogg (lead-in trimmed)}
# (HumanRE01 C020: the map plays one take for both «Ґареку»; uk/HRE01-C020-020-LANDEN is a separate shouted take,
#  not in plan.json as the map has no sound of its own for it)
# or "=" = <vo>/../uk/<cinematic>-<string id>.ogg (main campaign, voice_plan.py)
MODEL_CINS = {"HumanRE01": {"C020": "HRE01-C020-", "C030": "HRE01-C030-"}, "HumanRE02": {"C030": "HRE02-C030-"}, "HumanRE04": {"C010": None},
              "UndeadRE01": {"A1M1C010": "=", "A1M1C020": "="}, "UndeadRE01_06": {"A1M6C010": "="}}
# Ukrainian start after the subtitle, per voice mode: VO2 as the mixes (1 s), VO3 right at it; minus the take's lead-in.
# HumanRE04 C010 memories 1402-1414 are close together: VO2 0.3 s there
MC_DELAY = {2: 1.0, 3: 0.15}
MC_SHORT = {"HumanRE04": (1402, 1416, 0.3)}
# The model cinematic's own sound is ONE track (music + effects + English voices), CinematicSounds.slk channel 16: no
# volume group reaches it (SPELLS did nothing, tested in game 2026-12-26). So the map gets silence at its path and
# plays a copy of the track itself (<vo>/../cine/<file>), at this volume per mode; 0.35 = the mixes' level
MC_ENGLISH = {1: 1.0, 2: 0.35, 3: 0.0}
MC_AUDIO = {"C020": "Sound\\Cinematics\\A0M1C020_ArthasArrives\\A0M1C020_ArthasArrives_audio_000.ogg",
            "HumanRE01 C030": "Sound\\Cinematics\\A0M1C030_Uther\\A0M1C030_Uther_audio_000.ogg",
            "HumanRE02 C030": "Sound\\Cinematics\\A0M2C030_CaptainsSacrifice\\A0M2C030_CaptainsSacrifice_Audio_000.ogg",
            "C010": "Sound\\Cinematics\\A0M4C010_ShutUp\\A0M4C010_ShutUp_audio_000.ogg",
            "A1M1C010": "Sound\\Cinematics\\A1M1C010_Rebirth\\A1M1C010_Rebirth_audio_000.ogg",
            "A1M1C020": "Sound\\Cinematics\\A1M1C020_Sylvanas\\A1M1C020_Sylvanas_audio_000.ogg",
            "A1M6C010": "Sound\\Cinematics\\A1M6C010_UthersBook\\A1M6C010_UthersBook_audio_000.ogg"}
MC_LUA = r"""
-- FK UA: model cinematics in the voice mode chosen in HumanRE01 (FKVO, saved in a game cache):
-- VO1 English only, VO2 English at 35 %% + Ukrainian, VO3 Ukrainian only
FKMC = {sounds = {}, tracks = {}, gen = 0}
function FKMC_Mode()
  if FKVO ~= nil and FKVO.mode ~= nil then return FKVO.mode end
  local ok, m = pcall(function() return GetStoredInteger(InitGameCache("%(cache)s.w3v"), "vo", "mode") end)
  if ok and m ~= nil and m >= 1 and m <= 3 then return m end
  return %(mode)d
end
function FKMC_Start(track, english, times)
  FKMC.gen = FKMC.gen + 1
  local my, m = FKMC.gen, FKMC_Mode()
  local tr = FKMC.tracks[track]
  if tr ~= nil and english[m] > 0 then
    SetSoundVolume(tr, math.floor(127 * english[m] + 0.5))
    StartSound(tr)
  end
  if times[m] == nil then return end
  for id, at in pairs(times[m]) do
    local s = FKMC.sounds[id]
    if s ~= nil then
      TimerStart(CreateTimer(), at, false, function()
        DestroyTimer(GetExpiredTimer())
        if my == FKMC.gen then StartSound(s) end
      end)
    end
  end
end
function FKMC_Stop()
  FKMC.gen = FKMC.gen + 1
  for _, s in pairs(FKMC.sounds) do StopSound(s, false, false) end
  for _, s in pairs(FKMC.tracks) do StopSound(s, false, false) end
end
"""


def audio_path(m, cin):
    """The path of the film's own sound track in the game."""
    return MC_AUDIO.get("%s %s" % (m, cin)) or MC_AUDIO[cin]


def model_cin_voiceover(m, lua, b):
    """Ukrainian for the subtitle lines of the model cinematics in MODEL_CINS[m]. Three variants like the voice modes of
    HumanRE01 (FKVO): VO1 the original track; VO2 the track at 35 % + each Ukrainian line at its subtitle time + 1 s;
    VO3 no track (it holds the music too) + Ukrainian at the subtitle time. A line never starts over the previous Ukrainian one (queued
    after it). Sounds are created and preloaded at map init: a sound never played before can stay silent on its first
    StartSound. Started right after BlzPlayModelCinematicGameAtPosition, stopped in the cinematic's onEnd (skip)."""
    base = b.voice
    put, rep = {}, {}
    for cin, prefix in MODEL_CINS.get(m, {}).items():
        i = lua.index('CinematicStudio.CreateCinematic("%s"' % cin)
        j = lua.index("CinematicStudio.WaitForModelCinematicPreload", i)
        subs = [(float(t), sid) for t, sid in re.findall(
            r't = ([\d.]+),\s*d = [\d.]+,\s*s = GetLocalizedString\("TRIGSTR_\d+"\),\s*l = GetLocalizedString\("TRIGSTR_(\d+)"\)',
            lua[i:j])]
        if prefix is None:
            src, lead = {sid: os.path.join(base, "c010_ogg", sid + ".ogg") for _, sid in subs}, 0.0
        elif prefix == "=":
            src, lead = {sid: os.path.join(base, "uk", "%s-%s.ogg" % (cin, sid)) for _, sid in subs}, 0.15
            late = re.search(r"CinematicStudio\.Wait\(subtitle\.t \+ ([\d.]+)\)", lua[j:lua.index("onEnd = function", j)])
            subs = [(t + (float(late.group(1)) if late else 0.0), sid) for t, sid in subs]
        else:
            ids = sorted(f[:-4] for f in os.listdir(os.path.join(base, "uk")) if f.startswith(prefix) and f.endswith(".ogg"))
            assert len(ids) == len(subs), "%s %s: %d subtitles, %d takes" % (m, cin, len(subs), len(ids))
            src, lead = {sid: os.path.join(base, "uk", lid + ".ogg") for (_, sid), lid in zip(subs, ids)}, 0.15
        lens, file = {}, {}
        for k, (t, sid) in enumerate(subs):
            if os.path.exists(src[sid]):
                put[MC_PATH % sid] = open(src[sid], "rb").read()
                n = list(file.values()).count(sid)          # a line that comes twice («Ґареку!» in Uther's book): a second sound of the same file
                key = "%s_%d" % (sid, n + 1) if n else sid
                file[key], lens[key], subs[k] = sid, ogg_ms(put[MC_PATH % sid]) / 1000.0, (t, key)
        if not lens:
            continue
        times = {2: {}, 3: {}}
        lo, hi, short = MC_SHORT.get(m, (0, 0, 0))
        for mode, delay in MC_DELAY.items():
            free = 0.0
            for t, sid in subs:
                if sid in lens:
                    d = short if (mode == 2 and lo <= int(file[sid]) < hi) else delay
                    at = max(t + max(d - lead, 0.0), free)
                    free = at + lens[sid] + 0.2
                    times[mode][sid] = at
        rep[cin] = {sid: "VO2 %.2f s, VO3 %.2f s" % (times[2][sid], times[3][sid]) for sid in lens}
        pre = re.search(r'(?m)^ *CinematicStudio\.PreloadModelCinematic\("[^"]+", "%s"\)\n' % cin, lua)
        assert pre, "%s %s preload not found" % (m, cin)
        init = "".join(
            '  FKMC.sounds["%s"] = CreateSound("%s", false, false, false, 10, 10, "")\n'
            '  SetSoundChannel(FKMC.sounds["%s"], 0)\n  SetSoundVolume(FKMC.sounds["%s"], 127)\n'
            '  Preload("%s")\n' % (sid, p, sid, sid, p)
            for sid, p in ((s, (MC_PATH % f).replace("\\", "/")) for s, f in file.items()))
        audio = audio_path(m, cin)
        en = MC_PATH % ("track_" + cin)
        put[audio] = open(os.path.join(base, "cine", "silence.ogg"), "rb").read()
        put[en] = open(os.path.join(base, "cine", audio.split("\\")[-1]), "rb").read()
        init += ('  FKMC.tracks["%s"] = CreateSound("%s", false, false, false, 10, 10, "")\n'
                 '  SetSoundChannel(FKMC.tracks["%s"], 0)\n  Preload("%s")\n'
                 % (cin, en.replace("\\", "/"), cin, en.replace("\\", "/")))
        lua = lua[:pre.end()] + init + lua[pre.end():]
        i = lua.index('CinematicStudio.CreateCinematic("%s"' % cin)
        # the model cinematic starts right before the subtitle forks: set the English level and start the timers there
        play = re.compile(r'(?m)^( *)BlzPlayModelCinematicGameAtPosition\(.*\)\n').search(lua, i)
        assert play, "%s %s play not found" % (m, cin)
        lua_t = lambda tt: "{" + ", ".join('["%s"] = %.2f' % (sid, at) for sid, at in tt.items()) + "}"
        call = '%sFKMC_Start("%s", {%s}, {[2] = %s, [3] = %s})\n' % (play.group(1), cin, ", ".join(
            "%g" % MC_ENGLISH[k] for k in (1, 2, 3)), lua_t(times[2]), lua_t(times[3]))
        lua = lua[:play.end()] + call + lua[play.end():]
        # skipped or over: no Ukrainian left playing or still to come, English level back
        end = re.compile(r'(?m)^( *)onEnd = function\(\)\n').search(lua, play.end())
        assert end, "%s %s onEnd not found" % (m, cin)
        lua = lua[:end.end()] + end.group(1) + "  FKMC_Stop()\n" + lua[end.end():]
    if not rep:
        return {}, lua, {}
    return put, lua + MC_LUA % {"cache": PREFIX + "FKVO", "mode": b.campaign["voice_default"]}, {cin: len(x) for cin, x in rep.items()}


def apply(m, lua, b):
    if not b.voice or m not in MODEL_CINS:
        return {}, lua, None
    return model_cin_voiceover(m, lua, b)
