# Forsaken Kingdom, main campaign in Ukrainian: how it works and what can break

The undead campaign of the Blizzard DLC (15 maps, `UndeadRE01` … `UndeadRE03b`) as one custom campaign file, `FK_UA.w3n`:
Ukrainian text, voice-over with three modes, jumps between the maps of an act, saves and checkpoints. State: v0.2, test build.

How a `.w3n` is made at all, the prologue, its voice modes, loading screens and menu video: [FK_W3N.md](FK_W3N.md).
The game's files, CASC, string files: [KNOWLEDGE.md](KNOWLEDGE.md).

Words used below: **hub** = the first map of an act (Undercity); **zone** = a map of an act the player walks to and from;
**jump** = the change from one of these maps to another; **table** = the list of zone files that belong to a playthrough.

## 0. Short answers

| Question | Answer |
|---|---|
| Is it proven in the game? | Not yet. The container, the text route and the voice modes are proven by the prologue, which was played to the end. Jumps, saves and object texts of the main campaign are proven only offline (sections 4, 5). List for the game: section 11 |
| Can a player rename the `.w3n`? | It keeps working for a new game, but the saves of the old name are not found. Tell players not to |
| Do old saves work after we publish a new build? | No. The game compares the map's checksum. Announce every build as "finish your act first" |
| Where are the player's saves? | `Documents\Warcraft III\BattleNet\<id>\Campaigns\Custom\FK_UA\<name>.w3z` |
| Where are the checkpoints? | `…\Custom\FK_UA\CustomSaves\FK_UA\<name>.w3z` (with " (2)" … " (10)") |
| Where are the zones? | the same folder as the checkpoints or its parent, `Blizzard\UA_Zones\z1_02-<n>.w3z` (section 3) |
| How much disk space? | about 10 MB for every jump; old zone files are never deleted by us. A player may delete `UA_Zones` after finishing the campaign |
| How to change a line of text? | edit `dialogue_uk.json` / `heroes_uk.json` / `objects_uk.json` / `lua_literals_uk.json`, or use `texts.py`; then build. Section 10 |
| How to change a voice line? | `voice_import.py` for a recording of an actor, then `voice_mix.py`, `build.py`. Section 10 |
| Why not one file per act? | every custom campaign has a game cache of its own, act 2 would not see the heroes of act 1. Section 2 |

## 1. Contents of the build

| Part | Source | Tool |
|---|---|---|
| Dialogue, quests, hints, menus of the maps | `FK/ukUA/001_Forsaken_Kingdom/<map>/dialogue_uk.json` | `patch_texts.py` (writes every `war3map.wts`, so the client language does not matter) |
| English texts inside the scripts | `lua_literals_uk.json` (`per_map` = another text in one map) | `patch_literals.py` |
| Four lines with no World Editor sound and an English subtitle in the script | `patch_literals.DIALOG_LITERALS` | `patch_literals.py` |
| Heroes, skills, talents, their buffs | `heroes_uk.json` | `patch_objects.py` |
| 228 items, 44 other abilities, 37 units, 1 buff | `objects_uk.json` | `patch_objects.py` |
| Voices | `FK_work/voiceover/main/` (not in the repo) | `voice_*.py`, `patch_voice.py`, `patch_films.py` |
| Loading screens | `FK_work/loading_undead/` (not in the repo) | `loading_draw.py`, `patch_loading.py` |
| Names of the maps in the list of saves | `tools/fk/config.json`, `titles` | `patch_title.py` |
| Panel with the hero's stats | `FK/ukUA/interface_uk.json` | `patch_interface.py` |
| Jumps, saves, menu entries | – | `patch_menu.py`, `patch_saves.py`, `patch_paths.py` |
| Offline test | – | `simulate.py` |

All tools are in [tools/fk/](../tools/fk/README.md), one script for each problem; names, texts and folders of the campaign in `config.json` there.

Build (about 10 s, 258 MB; 63 MB without voices; the closing film is 67 MB of it):

```bash
python tools/fk/build.py main              # -> $W/builds/FK_UA.w3n; says whether every patch found what it found last time
python tools/fk/check.py main              # reads the file back: unpacks, Lua compiles, no voice file missing
python tools/fk/check_objects.py main      # names and tooltips
python tools/fk/install.py main            # into the folder of the game: not while it runs, warns if there are saves, keeps the old file
```

* This is the **test build**: chat commands `go` (list), `go 3` (jump to zone 3), `go menu` (opens all entries of the campaign menu), in the
  last map `film` (ends the campaign, with the closing film), and every save call is written to
  `Documents\Warcraft III\CustomMapData\FK_UA\zones_<map>_<n>.txt`. **For players: `build.py main --release`**, without both.
* The game must be closed when the file in `Documents\Warcraft III\Campaigns` is replaced.
* The file name must stay `FK_UA.w3n` (at most 14 latin characters, section 3).
* Menu of the campaign: video `Webms/fk_undead.webm` of the DLC (Garek in the Undercity) re-encoded to VP9 profile 0, picture for the
  campaign list cut from it, ambient sound `UndeadGlueScreenLoop1`. `race` in `config.json` picks human or undead by the first map; the
  file names differ from the prologue's, so the two campaigns cannot show each other's picture.
* The description of a campaign must stay short: 953 bytes emptied the whole campaign list, 961 hung the game, 296 work. Build, check and install
  refuse a longer one ([FK_W3N.md](FK_W3N.md) section 3).

## 2. Maps and ways

Menu: 5 entries for 15 maps, because the zones of an act are not missions: `UndeadRE01`, `UndeadRE02`, `UndeadRE03Interlude`,
`UndeadRE03a`, `UndeadRE03b`. More than five entries are not needed, and players report trouble with more than five in custom
campaigns. Blizzard opens the entries with `SetMissionAvailableBJ`, which speaks to the DLC's menu; ours calls
`ShowCustomCampaignButton`. Every map also opens the entries up to its own when it starts.

| Act 1 (hub `UndeadRE01` = 1) | Act 2 (hub `UndeadRE02` = 1) |
|---|---|
| 1 ↔ 2 `_02` Capital ruins | 1 ↔ 2 `_01` Forgotten Hollow |
| 1 ↔ 3 `_03` Tirisfal Glades | 1 ↔ 3 `_02` Tirisfal villages |
| 1 → 4 `_04` race, always opened as a level | 3 ↔ 4 `_03` Blackrock camp |
| 2 ↔ 3, 2 ↔ 5 `_05` Arcane Sanctuary | 3 ↔ 5 `_04` Dawn's Watch, 5 → 1 (1 → 5 does not exist) |
| 1 ↔ 6 `_06` Cathedral | 1 → 7 `_06` Scarlet Monastery, one way |

How a jump goes:
* **Act 1.** The exit sets `udg_TransitionTarget` / `…Area`, queues `gg_trg_Zone_Begin_MiniCinematic_Q`; after the fade
  `Trig_Transition` → `Perform_Map_Transition`. That one looks at `udg_ZoneSaves[target]` first (never visited: open as a level), then
  at `SaveGameExists`.
* **Act 2.** The `FK_*` library with its own table of ways and its own lock; mission key `UndeadRE02Transitions`.
* **Race.** Always opened as a level, comes back with `LoadGameBJ`.
* Heroes, items, gold and quests travel in the game cache `UA_Campaigns.w3v`, not in the zone's save. The zone's save holds the map as
  it was left. So a lost zone file costs the state of one map and never the heroes.

**One file and not one per act.** Each custom campaign has its own cache (`Campaigns/Custom/<file name>/Campaigns.w3v`). A second file
would not see the heroes of the first. Talents are abilities (`UT…` Garek, `AT…` Anya, `BT…` Leonid) that no native can choose, so
after a transfer through a text file the player would have to pick them again. The jumps inside an act stay the same either way.

## 3. Saves: Blizzard's scheme, its faults and ours (FKSV 2)

### 3.1 Blizzard's scheme
One file per zone in `Blizzard/Zones`. With every save of the player and every checkpoint the whole folder is copied to
`Blizzard/<name of the save>/`; when a save is loaded, the folder is deleted and copied back.

What goes wrong there, as players report it:

| Report | Cause in the scripts | Ours |
|---|---|---|
| After a jump the act starts from the intro, heroes of level 1 (the most frequent one) | the hub's file is not found, so the hub is opened as a level | the jump is called off, the player stays where they are with everything (message 3) |
| Lift or portal → black screen, `L:UNDEFINED`, "failed to load the save"; the same every time | a damaged zone file, opened again and again; cured by deleting the file by hand | a file that did not come up twice is skipped: the previous state of the zone (message 1) or the zone anew (message 2) |
| A crash during a load loses all zones | the folder was already deleted, not yet copied back | nothing is ever deleted or copied |
| Saves "revert" or belong to another playthrough | all playthroughs share one folder | the map itself remembers its files |
| Saves do not load after a patch | the game's own rule (checksum of the map) | cannot be changed; section 0 |

### 3.2 Ours
* Leaving a zone writes a **new** file: `Blizzard\UA_Zones\z1_02-<n>.w3z` (`z1-<n>` = hub of act 1, `z2_03-<n>` = zone of act 2).
* The table `FKSV.ver[zone] = {numbers}` (at most 8 per zone) is a variable of the map, so it is inside every save and checkpoint,
  whatever its name. It goes to the next map in the cache file `UA_FKSV.w3v`.
* `CopySaveGame` / `RemoveSaveDirectory` for `UA_Zones` do nothing.
* Where the save natives look inside a custom campaign is not documented. `FKSV_At` looks in the plain path and in
  `CustomSaves/<campaign>/`.
* A counter `tries` in the cache goes up before a file is opened and is cleared on arrival. Two failures = the file is left alone.
* Messages to the player: 1 previous state of the zone taken; 2 the zone starts anew; 3 the hub's file is missing, jump called off;
  4 (after loading a save) files of other zones are missing.
* Path limit of 43 characters for `<campaign>\Blizzard\UA_Zones\z1_02-1234`: hence at most 14 characters for the name of the `.w3n`.

* A number is never used twice: the highest one is kept in the cache (`last`). So a player may delete zone files; old saves then get
  message 4 and never a zone of another playthrough.

### 3.3 Bugs of our own that the offline test found
1. **The exit used twice.** Two heroes in the exit, or the portal clicked again during the fade, started a second thread. It slept
   inside the zone's save, woke when the player came back and threw them out again. Act 2 has a lock against this, act 1 has none.
   Now one jump at a time; the lock opens again after 60 s.
2. **Restart right after a load.** "Restart" reads the table from the cache. For three seconds after a load the cache still held the
   table of the *other* playthrough. Now the table is written before the wait.
3. **The flag `MAP_RELOADED`.** Act 1 tells a jump back from a load by the player only by this flag. If it stays set in a later save,
   loading that save brings the heroes in from the cache a second time. Now it counts only together with `FKSV.travel`.

4. **Numbers of deleted files were used again** (found by a long random walk). Zone files deleted, a new game begun, an old save loaded:
   its table pointed to a file of the new game. Now see 3.2, last point.
5. **A called-off jump wrote the way back into a cache nobody reads** (`Campaigns.w3v` instead of `UA_Campaigns.w3v`). It did no harm only
   because both acts fall back to the first entrance.

### 3.4 Checkpoints
`SaveGameCheckPointBJ` in every zone. The name of the checkpoint is a text of the map and may be Ukrainian (Cyrillic file names were
seen working on disk). Checkpoints carry the table like any other save. `UndeadRE01_06` has a wrong name for its checkpoint in English;
ours is corrected (`lua_literals_uk.json`, `per_map`).

### 3.5 If a player reports a lost zone
Ask for `Documents\Warcraft III\BattleNet\<id>\Campaigns\Custom\FK_UA\` (names and sizes of the files are enough) and, from a test build,
`CustomMapData\FK_UA\zones_*.txt`. Lines of the log: `exists | path | file found`, `save+load`, `save+level`, `load`, `arrived`,
`loaded by the player | message`, `second exit`, `no table`.

## 4. Offline test (`tools/fk/simulate.py`)

Runs the real, patched map scripts in Lua 5.3 on a model of the game: triggers, sleeps, timers, units, caches, saved games on a "disk".
A save is the history of its map and can be loaded again and again. It knows no paths, fights, pictures or real save files.

```bash
python tools/fk/simulate.py --voice              # full: all tests, all modes
python tools/fk/simulate.py --voice --fast       # only what a change can concern, in modes 1 and 4 (update.py does this)
python tools/fk/simulate.py --control --voice    # faults put in on purpose
python tools/fk/simulate.py --renamed NAME | --seed 7 | --test 21 --steps 200 | --official | -v
```

Six modes, because the natives are not documented: 1 all of them add `CustomSaves/<campaign>/`; 2 only `SaveGame`; 3 none; 4 all but
`RemoveSaveDirectory`; 5 = 4 and `CopySaveGame` refuses to overwrite; 6 `MAP_RELOADED` stays set in later saves.

| Test | What it does |
|---|---|
| 1, 2 | every way of act 1 / act 2, there and back twice; the monastery |
| 3 | player's saves with Ukrainian, long and odd names; a new game on top, then load |
| 4 | the race: win, lose, leave early, enter again, save during the race |
| 5 | menu entries, from act to act with the heroes, act 1 again after act 2 |
| 6 | the `go` commands, also right after the opening and from the other half of a hub; the camera reaches the heroes on the way back |
| 7 | saves in the exit film and in the first seconds of a zone; two jumps ordered at once |
| 8 | saves of two acts and two playthroughs under the same names, loaded crosswise |
| 9 | dead hero, absent hero, empty and full bags |
| 10 | failing disk: deleted files, refused copies, no cache file |
| 11 | long random walk |
| 12 | every checkpoint, also older ones |
| 13 | one save name written over and over |
| 14 | damaged zone file |
| 15 | the hub's file is lost |
| 16 | the game dies in the middle of a jump |
| 17 | three playthroughs one after another, two games from one save; zone files deleted, then a new game and an old save |
| 18 | a new version of the campaign must not touch the files of the old one |
| 19 | the maps' own exits: walking in, both heroes in two exits, portal spam |
| 20 | the same walk in Blizzard's scripts and in ours: all variables of quests and heroes are equal |
| 21 | everything at once: random walk with crashes, damaged files, restarts, races |
| 22 | the voice mode holds through jumps, loads and acts (needs `--voice`) |
| 23 | the closing film in every voice mode, `go menu` (needs `--voice`) |
| 24 | the lift of a hub without `go`, after a `go`, and back from a zone; the help of `go` |

Controls: 24 known faults, one after another; each must be noticed by its test, otherwise that test proves nothing.

"N kinds of script errors" behind an OK is noise of the model, not a fault of the build: the crowd simulation of RE02 and the minimap
and path finding of the mini-game in RE02_01 need the real terrain and frames. Blizzard's own bytecode does the same in the harness
([KNOWLEDGE.md](KNOWLEDGE.md) 7.1c). `-v` lists them; a new kind after a change of ours is worth a look.

Results of 2026-12-26/27: all runs of the 23 tests in 6 modes passed with the voice modes in the
scripts; 60 long walks (tests 11 and 21, seeds 2027, 3, 4, 5, 6, 160 steps, 6 modes) passed; all 25 controls were noticed. Before the last
two fixes (section 3.3) seed 2027 had failed in two modes. Since 27 December 2026 13 of the tests run once for each act instead of
both acts in one go (216 jobs instead of 138), and what is proven for the scripts of today is remembered: reference section 12.

## 5. Texts that are not in the maps: object data

Names and tooltips of heroes, talents, items and most units come from the game's own string files (`_Locales\<loc>\Units\*Strings.txt`),
not from `war3map.wts`. A map may override every text field of a standard object in the "original" table of its object data; Blizzard's
own FK maps do the same. So nothing in the player's game folder is replaced.

* `patch_objects.py` writes `war3mapSkin.w3a/.w3h/.w3u/.w3t` (texts as `TRIGSTR_n`, strings go to `war3map.wts`) and lists the same objects,
  empty, in the plain `war3map.*`: in all DLC maps both files hold the same objects.
* Fields: abilities `anam` name, `atp1`/`aub1` title/text per level, `aut1`/`auu1` right-click or switch-off text, `aret`/`arut` learn;
  buffs `ftip`/`fube`; units `unam`, `upro` proper name, `utip` button, `utub` tooltip, `utpr`/`uawt` revive; items `unam`, `utip`, `utub`,
  `ides`.
* `<AIi5,DataB1>`, `<AHbd,DataA2,%>` are filled in by the game. Never replace them with numbers.
* Every map gets every text, because the heroes carry their items along. A custom object made from one of ours inherits the text unless the
  map gives it its own.
* A map that had no `.w3t`/`.w3h` (`UndeadRE02_03`, `_04`, …) gets a new one, format version 3 as in the others.
* `check_objects.py` compares every text with the English one as the player reads it: the same numbers, no foreign letters, nothing left
  out, and every map really contains it. Known remarks that are Blizzard's own: `AUi3` (30 missing in the English learn text), `AHh2` level 4
  (40), three names that one map sets itself.
* `UndeadRE03Interlude` is skipped: a film, no hero to look at.
* Standard items and units of the base game (Potion of Healing, Footman …) stay in the language of the client. They are Ukrainian if the
  player has our base-game files in `_retail_\_Units`.
* Which objects a player can meet is computed from the maps (placed units, scripts, shops, drop tables), never picked by hand:
  `main_translation/rest_objects.py`. 340 had no Ukrainian text; 310 are translated, 29 names of item abilities and one dummy unit are
  never shown.

## 6. Voice-over

938 places in the scripts, 935 different lines (three are used twice): 877 sounds of the maps, 28 in model cinematics, 28 played by path
(race co-driver and four lines without a World Editor sound), 5 of the closing film. **All are voiced** (2026-12-27). One more sound is not
a line (`A2MU-C030-050-GAREK`, a grunt) and stays original.

### 6.1 Steps
```bash
python tools/fk/voice_plan.py main                       # plan.json from what the scripts really play
python tools/fk/voice_tts.py main list                   # what has to be recorded; generate in ElevenLabs (6.3), then:
python tools/fk/voice_tts.py main fetch <answers>        # or voice_import.py for the recordings of actors
python tools/fk/voice_mix.py main                        # effect, mix with the English line, Ukrainian alone
python tools/fk/voice_status.py main                     # who speaks what, what is missing or out of date
```
`plan.json` is read from the scripts, because `conversation.json` misses lines. Voices: `tools/fk/voices_main.json` (speaker's name first,
then the actor suffix of the sound file). «Анія» is written «А́нія» in the prompt, otherwise the stress is wrong.

### 6.2 Effects (`tools/fk/voice_effects.py`)
Measured on the English files, not guessed: `forsaken` (second voice five semitones lower, quiet hall), `tft` (banshees, dark rangers:
swell before the word, early reflections, doubled voice), `lich`, `dk`, `ghost`, `memory` (voices from the past), `room` (Garek).
`goblin`, `big`, `demon`, `lord` are made for the actor: the English actors play these voices themselves. Living people have no effect.

### 6.3 ElevenLabs: what to know before generating
* Model `eleven_v4`, about 0.5 credit per character. The whole campaign is about 26,000 credits.
* One flow; per voice a text list (at most 20 items) and a TTS node connected to it; run with `generations_count` 1.
* `creative_add_flow_node` with `connect_from` answers with a schema error, **but the node exists**. Do not create it twice.
* About 40 generations may wait at once; more gives 429, those were not started and cost nothing.
* There is a **limit of generations per day**, apart from the credits (`daily_generation_limit_reached`): reached on 2026-12-26 at
  23:03 UTC after roughly 1,000 generations in three hours. It does not reset at once at midnight UTC but lets a few runs through every
  ten to twenty minutes (at 00:00 five runs, at 00:11 one, at 00:30 five, at 00:40 the last two). Plan at most 900 lines a day, and
  for a rest of some lines simply ask again later. Refused calls cost nothing.
* A status answer has links only for the first 20 generations. Ask when the run is surely finished. Links live about a day.
* Never run a node again to "retry": it is charged again.
* The voice "Dmytro UA" is not to be used.

### 6.4 The three modes in the maps
VO1 original, VO2 original at 35 % with Ukrainian from 1.0 s on (−15 LUFS), VO3 only Ukrainian (0.15 s lead-in). The choice is asked at the
start of `UndeadRE01`; the other maps read it from the cache `UA_FKVO.w3v` at the start and one second after a load. In the chat: `VO`,
`VO1`, `VO2`, `VO3`. A line without a take stays English in every mode.

* A sound is made when it is first played, not at the start of the map (900 lines × 3).
* `SetSoundDuration` = length of the new file. The scripts wait for this number, not for the file; without it long lines are cut.
* The race calls its co-driver by file path: `FKVO_Path(data.sound)`.
* Model cinematics (`A1M1C010`, `A1M1C020`, `A1M6C010`): the English voices are inside the cinematic's own track. The track is replaced
  by silence and played by our script at 100 / 35 / 0 %, the Ukrainian lines on top at the time of the subtitle.
* Closing film: the last map calls `PlayCinematic("OutroRE")`. It has our captions and a sound track of its own for each mode, with the music
  in all three (`voice_outro.py`, `patch_outro.py`; reference section 10.8). **Not proven in the game yet**, section 11 point 9.

## 6a. Loading screens (`tools/fk/loading_draw.py`)

15 pictures, 13 with English place names painted on. The tool finds each name by its picture, paints it over from the surroundings and
writes the Ukrainian one in the same place, in the same two typefaces. Names and sizes are in `LABELS`; one run takes 90 s.

```bash
python tools/fk/loading_draw.py         # .png to look at, .dds for the build (the folder also needs template_LS.mdx)
```
* Fonts: "Azeroth International" (regions, lake) and `_BLQ55.ttf` (places), installed for the user, not in the repo. The second one draws
  Ґ like Г, so the tool adds the tick itself.
* The crest of the Forsaken stands above the title: `CREST_AT`, `CREST_SIZE`. Only the pictures change with it, no map, so no save is lost.
* "Old Monastery" and "Scarlet Monastery" share a word: a match under 0.8 is not a match.
* How such a picture gets into a map: [FK_W3N.md](FK_W3N.md) section 6.
* Not in the dictionary, chosen here and approved: Бурштиновий Млин (Ambermill), Гробниця (The Sepulcher), Фортеця Сільверлейна (Silverlaine Keep),
  Шепітливий ліс (Whispering Forest).

## 7. Blizzard's own bugs seen on the way

Not repaired unless noted, so that our scripts stay comparable with the originals:
* `UndeadRE01_02` forgets the number of talent tomes on the first visit.
* `UndeadRE02_06` stores whether Garithos lives under the key `UndeadRE02`; `UndeadRE03a` reads it under `Act2Data`.
* `UndeadRE02_04`: a sound is called `gg_snd_A2M2_C010_013_TYROSUS`, the script plays `gg_snd_A2M4_C010_013_TYROSUS`. **Repaired** (our line
  plays), as are the four English subtitles in the scripts.
* `UndeadRE01_06`: wrong name of the checkpoint. **Repaired.**
* English quest text "Morgath" for Morkath; ours is Моркат.
* The learn text of Avatar of Light (`AHal`) names two values in the wrong order; ours follows the ability.
* Some speakers in the data are wrong (`A1M1-T530-GAREK` is labelled Anya).

## 8. What players of the official campaign report

Read in December 2026; used for tests 12 to 21. Not all of it can happen in our file, and what the game itself does wrong we cannot repair.

* The act begins anew, level 1 heroes: [bug report thread](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdoms-bug-report-thread/38539).
* Lift → `L:UNDEFINED`, black screen, damaged zone file:
  [38826](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdom-act-1-elevator-leads-to-lundefined/38826),
  [39279](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdoms-lundefined-bug-stuck-in-act-1/39279),
  [38690](https://us.forums.blizzard.com/en/warcraft3/t/ctd-when-i-attempt-to-go-back-to-undercity/38690),
  [38780](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-act-1-assets-dont-load-after-using-the-elevator/38780).
* Crash after the mini-game of act 2, save gone, interface gone:
  [38933](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdom-act-2-%E2%80%93-crash-after-minigame-deletes-save/38933),
  [39508](https://us.forums.blizzard.com/en/warcraft3/t/game-breaking-bug-in-forsaken-kingdom-act-2-ui-disappearance/39508).
* Saves disappear or go back a day: [39055](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdom-campaign-saves-disappearing/39055).
* Saves do not open after a patch: [39624](https://us.forums.blizzard.com/en/warcraft3/t/forsaken-kingdom-campaign-saves-cant-be-loaded/39624),
  tool [forsaken-save-repair](https://github.com/XPlay1990/forsaken-save-repair).
* Custom campaigns in general: [200 saves](https://us.forums.blizzard.com/en/warcraft3/t/200-savegame-bug-still-existing-in-custom-campaign-mode/34400),
  [crash when saving or loading](https://us.forums.blizzard.com/en/warcraft3/t/game-crashes-when-attempting-to-save-or-load-a-game/34603).
  Also reported: special characters in names, a `Documents` folder kept in OneDrive.
* Rules of the game, not of the saves: hero values after a jump, no experience after the Arcane Sanctuary, items lost or doubled, slow Garek,
  a crash with Deathbringer's Boots. We neither cause nor cure these.

## 9. Language decisions

Dictionary: [WarCraft Ukrainian terms](https://github.com/warcraft-in-ua/WarCraft---Ukranian-Terms-Vocabulary). Decided by the user: Анія
(also as a form of address; «з Анією»), Ґарек, Сільвана, Гнилій (Putress), Білогрива (Whitemane), Багряний орден, Піснесвіт (Songbreeze),
Товстун Ґордо. English G is Ґ. Not in the dictionary, approved by the user on 2026-12-27: Прокляття Затьмарених (Curse of the
Darkfallen), Борелґор Огрядний, врикули, квалдири, Рунотк (Runeweaver), Тіньові землі (Shadowlands), Гелія, and the four names of section 6a.

Ти / ви: Garek ↔ Anya ти; Sylvanas to Garek alone ти, to both ви; both to Sylvanas ви; Varimathras, Keever, Lexington, Glix, Putress to both
ви, back ти; Garek → Bernd ти, Bernd → Garek ти in act 1 and ви from act 2; Francis ви; villagers and officials to Garek ви; to Tyrosus ви;
quests, hints, tooltips and merchants always ви.

Skill names have no entry in the dictionary and were chosen here (`heroes_uk.json`, `objects_uk.json`). The mark of a level is
«Рівень 1», a unit is «одиниця» (never «юніт»), seconds are «с».

## 10. Changing things later

**After every one of these changes: `python tools/fk/update.py --install`.** It mixes, builds, checks and installs, and says if something is
missing. "Build" in the table means this command. Courses with all single commands: [tools/fk/README.md](../tools/fk/README.md). In short:

| Change | Do |
|---|---|
| A line of dialogue, a quest, a hint | `texts.py find`, `replace` or `set` (keeps the face tags `["Angry"]…`), build |
| Many texts, a proofreader | `texts.py export all.csv` → Excel → `texts.py apply all.csv`, build |
| A skill, talent, item, unit | the same (`heroes_uk.json`, `objects_uk.json`), build, `check_objects.py` |
| The text of a voiced line | text → `voice_plan.py` → `voice_status.py` shows it as "old text" → record → `voice_mix.py`, build |
| Real actors | `voice_script.py` (pages for them) → `voice_import.py` → `voice_mix.py`, build |
| Another voice of ElevenLabs for a role | `voices_main.json` → `voice_plan.py` → move the role's files from `ua/` to `old/` → `voice_tts.py list` |
| An effect | `voice_effects.FX` or `fx` in `voices_main.json` → `voice_plan.py`, `voice_mix.py`, build |
| Blizzard has updated the campaign | `update.py`; it stops at the report and says how to go on. Reference section 2.3 |

After every new build: old saves do not open (section 0).

## 11. Still to be tested in the game

1. Start act 1: the voice dialog appears, the sample plays, the mission starts.
2. `go`, `go 2`, `go 1`, `go 3`; then the real exits. Look for black screens and for messages 1 to 4.
3. Save in a zone, load it, jump on. A checkpoint, the same. Leave the game completely, start it, load, jump.
4. The race: win, come back; lose, come back.
5. VO1, VO2, VO3 in the chat; does the choice hold in the next zone?
6. Hero screen: talents; bag: names and tooltips of the items; a shop.
7. `allyourbasearebelongtous` ends the act: does act 2 open with the same heroes?
8. Then read `CustomMapData\FK_UA\zones_*.txt` and the save folders.
9. The closing film, three minutes: `go menu` in act 1, leave to the campaign menu, start «Акт третій, фінал», choose a mode, after the first scene
   type `film`. Once in each mode. Expected: the film with Ukrainian captions; VO1 English, VO2 both voices, VO3 only Ukrainian. If VO2
   works and VO1 or VO3 shows nothing, films of our own do not work: reference section 10.8 says what to do then.

## 12. Not done

* Release build (`build.py main --release`).
