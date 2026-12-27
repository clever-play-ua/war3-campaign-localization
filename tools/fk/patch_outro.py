"""Patch 8 of a map script: the closing film (Movies/OutroRE) in the voice mode of the player, with Ukrainian captions.

The last map itself asks for the film: trigger Next_Level_Prep, at the start of its last scene, calls SetCinematicAvailableBJ, and that
calls PlayCinematic("OutroRE"). The game then takes Movies/OutroRE_<width>.avi (picture only), Movies/Audio/OutroRE.ogg and
Movies/Captions/OutroRE.srt. A film has one sound track, and it cannot be exchanged while the game runs, so there are three films:

  VO2 (the usual mode)   "OutroRE": the picture of the game, our sound and captions at its paths
  VO1, VO3               "FKOutro1", "FKOutro3": films of our own, with a copy of the picture (one copy in the file, whatever its names)

All files are in the last map and in the campaign file: whether the game opens the film before or after it closes the map is not known.
Sound and captions: voice_outro.py. Without voices (build.py --no-voice) nothing is changed.
"""
import glob, os

MAP, CALL = "UndeadRE03b", "  SetCinematicAvailableBJ(true, bj_CINEMATICINDEX_UFE)\n"
FILMS = {1: "FKOutro1", 2: "OutroRE", 3: "FKOutro3"}
PICTURE = "OutroRE_1280.avi"
WIDTHS = ("", "_640", "_1280", "_1920")      # which name the game takes for a film that is not its own is not known either
LUA = r"""
-- FK UA: the closing film in the voice mode of the player
function FKOutro_Play()
  SetEdCinematicAvailable(bj_CAMPAIGN_INDEX_RU, true)
  PlayCinematic(({%s})[FKVO.mode] or "%s")
end
"""


def film_files(b, files):
    """{member: bytes}: the same for the map and for the campaign file."""
    read = lambda *p: open(os.path.join(b.voice, *p), "rb").read()
    picture, captions, put = read("cine", PICTURE), read("outro", "captions.srt"), {}
    locales = [""] + ["_Locales\\%s\\" % n for n in sorted({os.path.basename(os.path.dirname(p)) for p in
                                                            glob.glob(os.path.join(files, "_Locales", "*", "war3map.wts"))} | {"enUS.w3mod"})]
    for mode, name in FILMS.items():
        sound = read("outro", "%d.ogg" % mode)
        for loc in locales:                  # a copy of the game in the folder of a language never wins over ours
            put["%sMovies\\Audio\\%s.ogg" % (loc, name)] = sound
            put["%sMovies\\Captions\\%s.srt" % (loc, name)] = captions
        if name != "OutroRE":
            for w in WIDTHS:
                put["Movies\\%s%s.avi" % (name, w)] = picture
    return put


def campaign_members(b):
    """[(member, bytes)] for the campaign file."""
    return sorted(film_files(b, b.source.files(MAP)).items()) if b.voice and MAP in b.maps else []


def apply(m, lua, b):
    if not b.voice or m != MAP:
        return {}, lua, None
    assert lua.count(CALL) == 1, "the call of the closing film"
    lua = lua.replace(CALL, "  FKOutro_Play()\n") + LUA % (", ".join('"%s"' % FILMS[k] for k in (1, 2, 3)), FILMS[b.campaign["voice_default"]])
    return film_files(b, b.source.files(m)), lua, {"film": 1}
