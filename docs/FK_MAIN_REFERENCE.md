# Forsaken Kingdom, main campaign in Ukrainian: complete reference

Everything that was made for the 15 undead maps, how it was made, why it was made that way, and how to make it again. Written so that
nobody has to start from zero: a new PC, a patch of the game, another language or another person should be able to go on from here.

State: 27 December 2026, test build v0.2, not yet played in the real game.

| You want to | Read |
|---|---|
| build, install, change a line, test in the game | [FK_MAIN.md](FK_MAIN.md), the short manual. Start there |
| know a name, a skill, an item in both languages | [FK_MAIN_NAMES.md](FK_MAIN_NAMES.md), about 450 names |
| understand the container `.w3n`, the prologue, how the voice modes were found out | [FK_W3N.md](FK_W3N.md) |
| read the game's files, decrypt, decompile, check the decompiler | [KNOWLEDGE.md](KNOWLEDGE.md) 7.1a to 7.1e |
| anything else | this file |

Contents: [1 Result](#1-the-result-in-numbers) · [2 From zero](#2-from-zero-a-new-pc-or-a-patch-of-the-game) ·
[3 Tools](#3-the-tools-in-the-repository) · [4 Work folder](#4-the-work-folder) · [5 Maps](#5-the-maps) ·
[6 Build](#6-what-the-build-does-step-by-step) · [7 Text](#7-text) · [8 Object data](#8-names-and-tooltips-object-data) ·
[9 Saves](#9-saves-between-the-maps-fksv-2) · [10 Voices](#10-voice-over) · [11 Pictures](#11-loading-screens-and-campaign-menu) ·
[12 Simulator](#12-the-simulator) · [13 Language](#13-language) · [14 History](#14-history-and-decisions) ·
[15 Traps](#15-traps) · [16 Checks and limits](#16-checks-known-limits-open-points) · [17 Ideas](#17-ideas-with-numbers) ·
[18 Release](#18-release-checklist)

`$W` is the work folder, on this PC `F:/Games/Warcraft III/FK_work`. Commands are for Git Bash, started in the repository.

## 1. The result in numbers

| What | How much |
|---|---|
| Campaign file | `FK_UA.w3n`, 258 MB, 15 maps, 5 entries in the campaign menu |
| Texts of the maps | 4815 strings in 15 `dialogue_uk.json` (dialogue, quests, hints, shops, names, loading screens) |
| English texts inside the scripts | quest headers, 8 literals, 9 names, 4 subtitles |
| Heroes | 5 units, 51 abilities (14 skills with their talent variants), 54 talents, 11 buffs |
| Other objects | 228 items, 44 abilities, 37 units, 1 buff |
| Voices | 938 places, 935 different lines, 52,894 characters, 38 roles; all recorded |
| Loading screens | 15 pictures, 18 place names redrawn |
| Menu | video, picture of the campaign list, sound, description |
| Saves between the maps | an own scheme, 5 faults of Blizzard's scheme removed |
| Closing film | Ukrainian captions, three sound tracks |
| Offline test | 24 tests in 6 modes, 29 control faults |

## 2. From zero: a new PC or a patch of the game

### 2.1 What must be installed

| Program | Version used | For |
|---|---|---|
| Warcraft III Reforged with the DLC Forsaken Kingdom | 3.0.1.24371 | source of all original data |
| Python | 3.10.7 | everything |
| lupa | 2.8 | Lua 5.3 inside Python: `check`, `simulate`, `check_lua`, `patches` |
| numpy, scipy | 2.1.2, 1.15.3 | voice effects, pictures |
| Pillow, opencv-python-headless | 11.0.0, 5.1.0.95 | loading screens, menu picture |
| ffmpeg with rubberband, libvorbis, libvpx | 7.1 essentials | sound, menu video |
| Java | 8 | unluac (decompiler) |
| Fonts `Azeroth International .ttf` (with the space) and `_BLQ55.ttf` | – | loading screens only; not in the repository, licence unknown |

`pip install lupa==2.8 numpy scipy pillow opencv-python-headless`. A build alone needs only Python: sounds and pictures are ready files.

### 2.2 Steps

1. **Take the data out of the game** (6 seconds):
   ```bash
   python tools/fk/unpack.py                              # maps, API, tables and strings of the game, content keys
   python tools/fk/unpack.py --only loading cine menu     # loading screens, film tracks, menu video
   ```
   Files that exist are not touched (`--force` does). Tried on 2026-12-27 against the folder made by hand: 45 of 47 files byte for byte the
   same, the other two (re-encoded video, silence) differ only in what the encoder writes into the file.
2. **Decrypt and decompile. The owner of the game runs this**, because the maps are bound to the licence of the account
   (Claude Code's permission check refuses it, and rightly so):
   ```powershell
   python "F:\Games\Warcraft III\FK_work\prepare.py"
   python "F:\Games\Warcraft III\FK_work\prepare.py" --version 3.0.2.25000          # data of an update; --check only looks
   # a PC without Python: the same with
   powershell -ExecutionPolicy Bypass -File "F:\Games\Warcraft III\FK_work\prepare.ps1" -Version 3.0.2.25000
   ```
   `prepare.py` does only the maps that are not done, several at once (half of the processor's threads). A result gets its name when it is
   complete, so a run that was stopped is simply started again. It needs `tools\w3xd-toolkit` (<https://github.com/mythic-p/w3xd-toolkit>,
   commit 428148b), `tools\run_mod.py` and Java; unluac it downloads itself. Result: `w3xd\<Map>.files\`, `lua\<Map>.lua`, `luac\<Map>.luac`.
   `prepare.ps1` only finds a Python and starts `prepare.py`; if there is none (the "python" of a fresh Windows, which opens the Store, does not
   count), it puts the portable one of python.org into `tools\python`, 10 MB, checked by its SHA-256, nothing is installed.
   Trap: `luac53 decompile` writes through one fixed file in the temporary folder; two at once would mix up their maps. `--keep` gives each its own.
   Both were tested on 27 December 2026 with a stand-in for the toolkit (8 maps, a broken one, a stopped run, a PC without Python); with real
   maps they have not run yet, the 20 maps of today were made by the older `prepare.ps1` (`old_tools_2026-12/prepare_before.ps1`).
3. **Check the decompiler**: `python tools/fk/check_lua.py all "$W/luac" "$W/lua" --api "$W/api" --seeds 5 --fix`. Expected: 0 structure
   errors. Differences in the traces of `UndeadRE01_04`, `UndeadRE02`, `UndeadRE02_01` are noise (KNOWLEDGE.md 7.1c).
4. **Copy back what cannot be made again**: the folders marked "keep" in section 4.
5. **Set the folders** in `tools/fk/config.json` (`game`, `work`, `install`), or with the variables `WC3_GAME` and `FK_WORK`.
6. **Build and check**: `python tools/fk/build.py main`. It compares its numbers with `expected.json` and says "all patches as expected".

### 2.3 After an update of the game

`python tools/fk/update.py` goes the whole way and stops where somebody has to decide. All commands one by one: [tools/fk/README.md](../tools/fk/README.md),
"Blizzard has updated the campaign". Here is how it works.

Our `.w3n` holds its own copies of the maps, so an update does not change it. It can still break it in three ways: another version of the
script API, another campaign menu, or a changed rule for saves. And Blizzard may have repaired something in the maps that we want too.

* **A version is a folder.** `unpack.py` writes a new one to `$W/versions/<version>/` and never touches the old one, so the two can always be
  compared. Which one is used stands in `config.json` (`version`, `versions`).
* **A map that is the same file is not unpacked again.** `unpack.py` compares the content keys and writes `unchanged.json` into the new folder:
  `{map: the version that has it}`. `common.Version` looks there first, so every script finds the map in the older folder. Therefore: **do not delete
  the folder of an older version** (for the first one that is `$W` itself). `compare.py`, `check_lua.py` and `prepare.py` look only at the others.
* **Whether anything changed** is known without decrypting: the content keys of the 20 maps are in `map_keys.json` (`unpack.py --installed`).
* **`compare.py` compares by meaning.** Scripts: string numbers are read as their English texts, the numbered helper functions of the World
  Editor (`Trig_X_Func003C`, all renumbered when one action is inserted) are put back into the place where they are called, order does not
  count. What remains is sorted by subject (saves and jumps, quests, films, heroes, shops, fights, map) and by kind (logic, numbers only, texts
  only). Object data field by field with the names of the World Editor. Texts: moved, in other words, new, gone; a line keeps its identity by
  its sound file, however much of it was rewritten. The game around the maps: balance tables of objects the campaign uses, tooltips we
  translated, functions of `common.j` and `Blizzard.j`, campaign menu, recordings, films, pictures. Not compared: the sources of the World Editor
  inside the maps (`.wtg`, `.wct`), which the game never reads.
* **Our patches are tried on the new scripts** in the same run. FAILS = the place is gone (file and line of the patch are named), NAMES = our code
  calls a function or variable that no longer exists, DIFFERS = another count than in `expected.json`.
* **`adopt.py`** carries every translation to the new number of its string, renames the recordings that are named after such numbers, and writes
  what is left to `to_translate.json`, with the Russian text, the speaker and the place where it is used. Before it writes it copies every file it will
  touch to `<version>/changes/before/`; `--undo` puts them back. That matters because these files are not committed yet.
* **`to_translate.json` is taken over once.** `update.py` moves what it applied to `translated.json`. Applying the same list a second time would write
  the first translation over a later correction.
* **New logic needs no work of ours**: the build always starts from Blizzard's script of that version.

Proven on an artificial update (`test_update.py`): 13 kinds of changes in 12 maps, three maps with all strings renumbered. The report names every
one of them and nothing else; `update.py` stops at the report, at the two broken patches and at the two new texts, and nowhere else; `--undo` brings every
file back; both campaigns build, and their scripts differ from today's only where the update changed something.
Not proven: a real update. The maps have not changed since they were translated.

## 3. The tools in the repository

### 3.1 Made for this campaign: `tools/fk/`

One script for each problem, one file for each patch. The full table is in [tools/fk/README.md](../tools/fk/README.md); in short:

| Part | Files |
|---|---|
| Settings and shared code | `config.json`, `common.py`, `expected.json`, `map_keys.json`, `voices_main.json`, `voices_prologue.json`, `voice_takes.py` |
| From the game | `unpack.py` |
| The whole way | `update.py` |
| Update of the game | `compare.py`, `script_diff.py`, `adopt.py`, `patches.py` |
| Patches | `patch_paths`, `patch_menu`, `patch_saves`, `patch_go`, `patch_literals`, `patch_voice`, `patch_films`, `patch_texts`, `patch_objects`, `patch_interface`, `patch_loading`, `patch_title`, `campaign_file` |
| Build | `build.py`, `install.py` |
| Texts | `texts.py`, `names_table.py` |
| Voices | `voice_plan`, `voice_status`, `voice_script`, `voice_import`, `voice_tts`, `voice_effects`, `voice_mix`; closing film: `voice_outro`, `film_sound`, `split_voice` |
| Pictures | `loading_draw.py` |
| Checks | `check.py`, `check_objects.py`, `check_lua.py`, `simulate.py`, `test_update.py`, `test_voices.py`, `test_fast.py` |

Until 27 December 2026 this was eleven scripts `tools/fk_*.py` (`fk_w3n`, `fk_main`, `fk_vo` …). They were cut into the files above without a change
in what they do: the main campaign came out bit for bit the same (the prologue: section 2 of FK_W3N.md). The old ones are in `$W/old_tools_2026-12`; notes older than that date name them.

### 3.2 Used by them

`casc.py` (reads the game's storage), `mpq_build.py` (writes MPQ archives; new here: files stored uncompressed, equal files share a block),
`w3mpq.py` (reads them), `fk_heroes.py` (`GameStrings`: the game's string files), `csw_site.py` (`reachable`: which objects a player can meet), `dds_bc1.py` (pictures to DXT1),
`w3i_ls.py` (loading screen fields of a map), `fk_extract.py` (English and other languages into `FK/<locale>/`).

### 3.3 Data in the repository

`FK/ukUA/001_Forsaken_Kingdom/`: 15 folders with `dialogue_uk.json`, plus `heroes_uk.json`, `objects_uk.json`, `lua_literals_uk.json`.
**These files are the truth.** Everything the player reads comes from them, and only from them.
`FK/enUS/001_…` and `FK/ruRU/001_…` hold the originals (`war3map.wts`, `dialogue.json`, in enUS also `conversation.json`).

## 4. The work folder

Outside the repository, because it holds Blizzard's data and paid recordings. Never commit or upload it. "Keep" = cannot be made again
without work or money; the rest comes back with the command in the last column.

| Folder in `$W` | Size | Keep? | What, and how to get it again |
|---|---|---|---|
| `voiceover/main/ua` | 82 MB, 935 files | **keep** | the recordings as they came from ElevenLabs; about 26,000 credits |
| `voiceover/main/plan.json`, `got.json` | 2 MB | **keep** | list of lines; links and prompts of the recordings. `plan.json` can be made again with `voice_plan.py` |
| `voiceover/main/fx`, `mix`, `uk` | 493 MB | no | `voice_mix.py` makes all three |
| `voiceover/main/orig`, `cine` | 107 MB | no | `voice_mix.py` takes `orig`, `unpack.py --only cine`; `cine/OutroRE_voice.flac`: `film_sound.py`, three minutes. The `_voice.flac` of the other tracks are not used, see 17 |
| `voiceover/main/cast` … `cast4`, `preview`, `ref` | 134 MB | no | samples from the choice of voices; only history |
| `voiceover/prologue` | 99 MB | **keep** | the same for the prologue, with recordings that are in no plan (`c010/`, one shouted «Ґареку») |
| `loading_undead/ua` | 62 MB | keep `template_LS.mdx` | pictures: `loading_draw.py`, 90 s. The model is a plane from a CSW campaign (`WC2Human01LS.mdx`) with its texture path changed |
| `loading_undead/orig` | 67 MB | no | `unpack.py --only loading` |
| `loading_ua` | 21 MB | **keep** | loading screens of the prologue, drawn by the user |
| `campaign_ui` | 38 MB | keep `*.txt`, `preview.tga` | menu video and pictures; `undead/`: `unpack.py --only menu` |
| `main_translation` | 28 MB | **keep** | the way from the originals to the JSON files (section 7.4); `gs.pkl`: `unpack.py --only strings` |
| `w3xd`, `lua`, `luac`, `api` | 406 MB | no | section 2.2 |
| `versions/<version>` | – | no | the same for later versions of the game, only maps that changed. Do not delete while a newer version refers to it (`unchanged.json`) |
| `cache` | up to 1 GB | no | `maps`: packed maps of the last builds, four states of each; `simulate.json`: passed tests. Can be deleted at any time |
| `tools` | 2 MB | **keep** | w3xd-toolkit, unluac, `run_mod.py`, `mutation_test.py` |
| `tools/stems` | 1.5 GB | no | environment of `split_voice.py` (its first lines say how to make it) |
| `voiceover/main/outro` | 10 MB | no | sound and captions of the closing film: `voice_outro.py`; `preview/` = the film to look at outside the game |
| `glossary_warcraft-in-ua` | 1 MB | no | clone of the dictionary, state 5f1d354 of 22 July 2026 |
| `build_main` | 386 MB | no | builds and the logs of the tests; `new/FK_UA.w3n` = the installed file |
| `parked/fk_bridge.py` | – | keep | idea not used: heroes carried between separate files (14.2) |
| `prepare.py`, `prepare.ps1`, `README.txt`, `HANDOFF_main_v0.1.md`, `fk-uk-*.json`, `fk_human_menu.webm` | 2 MB | **keep** | the prologue's texts are only in `fk-uk-from-build-2026-12-21.json` |

**Backup.** What is marked "keep" is about 330 MB together and exists once, on one disk. Copy at least `voiceover/main/ua`,
`voiceover/prologue`, `loading_ua` and `main_translation` to a second one. The changes in the repository are a second single copy until they are
committed.

## 5. The maps

Names of the folders in `FK/<locale>/001_Forsaken_Kingdom/`. "Voice files" is what `check.py` must print; another number means that a patch
no longer finds its place.

| Map | Folder | What it is | Strings | Lines | Voice files | MB |
|---|---|---|---|---|---|---|
| `UndeadRE01` | `01_…City_of_the_Dead` | act 1, hub: the Undercity | 743 | 191 | 367 | 30.6 |
| `UndeadRE01_02` | `02_…Capital_Ruins` | act 1, zone 2 | 297 | 49 | 98 | 7.7 |
| `UndeadRE01_03` | `03_…Tirisfal_Glades` | act 1, zone 3 | 326 | 65 | 130 | 13.4 |
| `UndeadRE01_04` | `04_…Silverpine_Sprint` | act 1, zone 4: the race | 209 | 28 | 56 | 13.4 |
| `UndeadRE01_05` | `05_…Arcane_Sanctuary` | act 1, zone 5 | 215 | 12 | 24 | 3.3 |
| `UndeadRE01_06` | `06_…Cathedral` | act 1, zone 6 | 196 | 22 | 33 | 7.0 |
| `UndeadRE02` | `07_…A_Scarlet_Flame` | act 2, hub: the Undercity | 637 | 134 | 266 | 18.4 |
| `UndeadRE02_01` | `08_…Forgotten_Hollow` | act 2, zone 2: mini-game | 144 | 4 | 8 | 4.3 |
| `UndeadRE02_02` | `09_…Tirisfal_Glades_Villages` | act 2, zone 3 | 460 | 112 | 224 | 16.3 |
| `UndeadRE02_03` | `10_…Blackrock_Encampment` | act 2, zone 4 | 154 | 9 | 18 | 2.6 |
| `UndeadRE02_04` | `11_…Dawns_Watch` | act 2, zone 5 | 226 | 29 | 58 | 5.1 |
| `UndeadRE02_06` | `12_…Scarlet_Monastery` | act 2, zone 7: the end of the act | 332 | 69 | 138 | 9.5 |
| `UndeadRE03Interlude` | `13_…A_Looming_Shadow` | a film | 18 | 5 | 10 | 1.3 |
| `UndeadRE03a` | `14_…War_of_the_Damned` | act 3 | 364 | 51 | 102 | 8.1 |
| `UndeadRE03b` | `15_…Naxxramas` | act 3, finale | 494 | 158 | 306 | 30.6 |

Voice files = two per line (mix and Ukrainian alone). Exceptions: a line inside a model cinematic is one file, each such cinematic adds its
English track (`UndeadRE01`: 17 lines, 2 tracks; `UndeadRE01_06`: 11 places with 10 lines, 1 track); two lines of `UndeadRE02` are used
twice; the 5 lines of the closing film are in its sound track (section 10.8), whose files are in `UndeadRE03b` and in the `.w3n`.

In act 2 the number of a zone is the map's number plus one (`_01` = 2, …, `_06` = 7); there is no zone 6. In act 1 both are the same.

## 6. What the build does, step by step

`build.py` through `patches.py`, for each map, in this order. The order matters: every later part wraps `main()` of the one before.

### 6.1 The script `war3map.lua`

| Step | Function | What |
|---|---|---|
| 1 | `patch_paths.fix_decompiler` | the one mistake of unluac: item drops of creeps that change their owner |
| 2 | `patch_paths.patch_lua` | `"Campaign\\ForsakenKingdom\\X.w3xd"` → `"X.w3x"`; the maps' directory → empty; caches and the save folder get the prefix `UA_` (`UA_Campaigns.w3v`, `UA_Zones`), so the DLC's own progress is never touched |
| 3 | `patch_menu` | opens the menu entries of a custom campaign; every map also opens those up to its own |
| 4 | `patch_saves` | the save scheme (section 9), only maps of act 1 and act 2 |
| 5 | `patch_go` | not with `--release`: chat commands to jump |
| 6 | `patch_literals` | English texts that stand in the script |
| 7 | `patch_voice` | three sounds for each line; in `UndeadRE01` also the dialog |
| 8 | `patch_films` | lines in the three model cinematics |

Then the files: `patch_objects.hero_texts` (section 8), `patch_texts.localized_wts` (the Ukrainian text goes into **every** `war3map.wts`, English and all
eleven `_Locales`, so the language of the client does not matter), `loading_screen`, and `mpq_build` packs the map without `war3map.luac`.

Campaign level: `war3campaign.w3f` (format 3), `war3campaign.wts`, menu video, list picture, the 15 loading pictures (each as
`UI\Glues\LoadingScreen\FK_UA\<Map>.dds` and once more under `_HD.w3mod\`). A `.w3n` is a bare MPQ; the maps lie in it uncompressed.

### 6.2 What the patches rely on

If Blizzard changes one of these places, the build must be adapted. Marked ✓: the build stops with an error. The others only show as another
number in the build log.

| Place in Blizzard's script | Used by | |
|---|---|---|
| `InitBlizzard()` once in `main()` | menu entries | ✓ |
| `SetMissionAvailableBJ(true, bj_MISSION_INDEX_RU0n)`, `SetNextLevelBJ("…")` | menu entries | log `unlock n, next level n` |
| `SaveAndLoadGameBJ` / `LoadGameBJ` in every zone, exactly one cache `…Campaigns.w3v` | saves | ✓ |
| `udg_TransitionTarget`, `udg_TransitionKey`, `gg_trg_Zone_Begin_MiniCinematic_Q` (act 1); `FK_FindTransitionBySourceAndTarget`, `FK_StartTransitionState` (act 2) | saves, `go` | simulator |
| tables `A1QuestFormats` / `QM_QuestFormats` | quest headers | log `quest_formats: 72` |
| four English subtitles in `CinematicStudio.PlayDialog` | literals | ✓ |
| blocks `gg_snd_x = CreateSound("…")` with their `SetSound…` lines | voices | log `sounds: n` |
| `SoundWizard.Queue("Glix", data.sound, …)` once | race | ✓ |
| `Trig_Initialization_Actions` with `QueuedTriggerAddBJ(gg_trg_Cinematic_01_Play_Q_CS, true)` | voice dialog | ✓ |
| `CinematicStudio.CreateCinematic` / `PreloadModelCinematic`, `BlzPlayModelCinematicGameAtPosition`, `onEnd` | model cinematics | ✓ |

### 6.3 Names that reach the player's disk

| Name | What |
|---|---|
| `UA_Campaigns.w3v` | the maps' own cache: heroes, items, gold, quests |
| `UA_FKSV.w3v` | which zone files belong to this playthrough |
| `UA_FKVO.w3v` | voice mode, mission `vo`, key `mode`, 1 to 3 |
| `Blizzard\UA_Zones\z1_02-<n>.w3z` | a zone as it was left |
| `CustomMapData\FK_UA\zones_<map>_<0–39>.txt` | log, not with `--release` |

## 7. Text

### 7.1 Where a text comes from

| The player sees | File | Key |
|---|---|---|
| dialogue, quests, hints, shops, names given by the map, text of the loading screen | `<map>/dialogue_uk.json` | number of the string in `war3map.wts` |
| heroes, skills, talents | `heroes_uk.json` | object id |
| items, other abilities and units | `objects_uk.json` | object id |
| quest headers, "Loading...", names set by the script | `lua_literals_uk.json` | the English text |
| menu entries, campaign name | `config.json`: `menu`, `name` | – |
| messages about saves, `go`, voice modes | `patch_saves.FKSV_TEXTS`, `patch_go.GO*`, `patch_voice.FKVO_LUA` | – |
| names on the loading screens | `loading_draw.LABELS` | – |

### 7.2 Formats

`dialogue_uk.json`: `{"map", "locale", "note", "strings": {"3726": {"en": "…", "uk": "…"}}}`. `en` is the text we translated from; `--compare`
uses it. In a dialogue line the face tags (`["Angry" type=…]…[/"Angry"]`) may be left out, the build puts them back from the original. Colours
`|cffrrggbb…|r`, line breaks `|n`, places for numbers `%d` and `<id,Field1>` must stay as they are.

`lua_literals_uk.json`: `quest_formats` (`main`, `optional`, `2` updated, `3` completed, `completed`, `dash`), `literals`, `per_map` (another text in
one map), `names` (only as an argument of `BlzSetUnitName` / `BlzSetHeroProperName`, because the script uses the same words as identifiers).

### 7.3 How the translation was made

1. An older draft in Ukrainian existed (`main_translation/old_draft`). It was not good enough and was replaced.
2. New translation from **Russian and English side by side**: Blizzard's Russian text is close in grammar, the English one decides the meaning.
   Names and terms from the dictionary, names already used in the prologue from `prologue_tm.json`, base-game terms from the Ukrainian
   base-game files (`tm.py`).
3. Only what a player can see was translated by hand. `visible.py` / `unreach.py` compute it from the maps (placed units, scripts, shops, drop
   tables); `debug.py` finds strings of the developers' test mode; `dst*.py` and `loc.py` find objects that cannot be selected.
4. Mechanical checks: the same codes, numbers, line breaks and spaces as in English; list of forbidden forms (`check.py`).
5. Proofreading of every text once more, English and Russian next to it (`final/all_00.txt` … `all_14.txt`, `c_all.txt`).
6. The user decided the disputed names (section 13).

### 7.4 The scripts in `$W/main_translation`

They made the JSON files. They are kept as history and as a pattern for another language.

> **Do not run `merge.py`, `apply.py` or `pravki.py` again.** They write `dialogue_uk.json` from the lists `tr00.txt` … `tr14.txt`, and those
> are older than the JSON files (13 lines differ, among them corrected names). `gen_items.py` and `gen_rest.py` still give exactly today's
> `objects_uk.json` (checked in a copy on 2026-12-27), but the JSON is the place to edit.

| Script | Makes |
|---|---|
| `common.py`, `src.py` | read the strings of a map in three languages; which file of the map uses a string |
| `visible.py`, `unreach.py` → `todo.json` | list of texts to translate: `[English, Russian, [[map index, string, place, object], …]]` |
| `debug.py`, `dst.py`, `dst2.py`, `loc.py` → `debug.json`, `dst_hidden.json`, `locust.json` | what no player sees |
| `calls.py`, `ctx.py`, `conc.py` | in which function a string is shown; how a word was translated elsewhere |
| `gl.py`, `tm.py` → `gloss.json`, `tm_units.json` | dictionary; pairs from the base game |
| `names.py`, `fixnames.py`, `check.py` | speakers; replacement and check of name forms |
| `dump.py` → `m00.txt` … `m14.txt`, `auto.json` | texts to work on; texts already known |
| `tr00.txt` … `tr14.txt`, `vis_*.txt` | the translations: `string id\|text`, `index in todo.json\|text` |
| `merge.py`, `apply.py` | into the JSON files; also `vychitka.html`, a page for proofreading, whose edits `pravki.py` takes back |
| `rest_objects.py`, `rest_list.py`, `rest_parts.py`, `items_effects.py` | which objects still have no Ukrainian text; effect lines of the items as templates |
| `items_names.txt`, `items_effects_uk.txt`, `gen_items.py`, `gen_rest.py` | names and templates → `objects_uk.json` |
| `tal_src.txt`, `tal_v3.txt` | sources for the talents |
| `final/dump_all.py`, `final/show.py`, `final/fixes.py`, `final/fixes2.py` | last proofreading and its corrections |
| `names_doc.py` | replaced by `tools/fk/names_table.py`, which writes [FK_MAIN_NAMES.md](FK_MAIN_NAMES.md). Run that after every change of names: a wrong old form stands out there at once |

## 8. Names and tooltips: object data

### 8.1 Why object data

The names of heroes, skills, talents and items are not in the maps. The game takes them from `_Locales\<loc>\Units\*Strings.txt`. Loose files in
the game folder can replace those (KNOWLEDGE.md 7.1b), but then every player has to install files and allow local files. A map may instead
override every text field of a standard object, which Blizzard's own maps do too. So the campaign stays one file.

### 8.2 How it is written

* Fields go into the "original" table of `war3mapSkin.w3a` (abilities), `.w3h` (buffs), `.w3u` (units), `.w3t` (items), each as `TRIGSTR_n`; the
  strings are appended to `war3map.wts` (about 1625 per map, log line "appended … missing STRING ids").
* The plain `war3map.w3a` … list the same objects without fields. In all DLC maps both files hold the same objects; we do not know what the game
  does otherwise, so we keep the rule.
* Format of the files: version 3, two tables; object = old id, new id, sets; field = id, type (3 = string), for `.w3a` also level and column,
  value, end mark. `patch_objects.parse` and `write` give back every file of the DLC byte for byte.
* A custom object made from one of ours (`U006` in the last map is a copy of `Ugrk`) gets the same texts, unless the map gives it its own.

### 8.3 The source files

In `heroes_uk.json` and `objects_uk.json`: `@` = the id of the ability itself, `#` = the level.

| Key | Meaning |
|---|---|
| `name`, `uber`, `tip` | name, tooltip, title of the tooltip if it is not the name |
| `levels`, `learn`, `learn_row` | number of levels; text in the learn menu; its line for one level (one text, or a list) |
| `toggle`, `un` | skill that is switched on and off; the text for off |
| `auto` | right click switches automatic casting |
| talents: `name`, `text` | |
| units: `unam`, `upro`, `utip`, `utub`, `utpr`, `uawt` | kind or title, own name, button, tooltip, revive at the altar and at the tavern |
| items: `name`, `tip`, `text`, `desc` | name with its colour, "buy" button, tooltip, short text |

`<AIs1,DataC1>`, `<AHbd,DataA2,%>` are filled in by the game from its ability data. Never write the numbers themselves: Blizzard balances them.

A skill has up to four ids: `AUsw` is the skill, `AUs1` to `AUs3` are the forms that a talent puts in its place.

### 8.4 The check

`python tools/fk/check_objects.py main` → `14 maps, 2074 texts, 5 remarks`. The five are known:
two English learn texts that lack a number (`AUi3`, `AHh2` level 4) and three names that a map sets itself (`fvil`, `fvlw`, `Scth`).
`check_objects.py prologue` → `4 maps, 684 texts, 1 remarks`: `AHa2` level 2, where the English tooltip shows the number of level 3.
It also refuses objects that are not in the game's tables: the game has texts for a few that it never made.

## 9. Saves between the maps (FKSV 2)

Why: FK_MAIN.md section 3. Here is how it is built, for whoever has to change it. Source: `patch_saves.FKSV_LUA`, appended to the script of every map
of act 1 and act 2.

### 9.1 Data

| Name | Meaning |
|---|---|
| `FKSV.own`, `FKSV.zones` | this map; all maps of the act, the hub first |
| `FKSV.ver[zone]` | numbers of the files of a zone, the newest last, at most 8. A variable of the map, therefore part of every save |
| `FKSV.travel` | true only inside a file written by a jump: tells a jump back from a load by the player |
| `FKSV.jumped` | this session of the map began with a jump back |
| `FKSV.new` | the file being written; its `tries` are cleared |
| `FKSV.leaving`, `FKSV.lock` | a jump has begun; opens again after 60 s |
| `FKSV.back` | arrival place for a jump that is called off: 1, in `UndeadRE02_04` 3 |

Cache `UA_FKSV.w3v`:

| Mission | Key | Value |
|---|---|---|
| `zones` | `<zone>` | its numbers, "3,5,8" |
| `zones` | `there` | 1 = the table exists |
| `zones` | `msg` | message for the next map, 0 to 3 |
| `zones` | `opens` | `<zone>-<n>`, the file being opened |
| `tries` | `<zone>-<n>` | how often it was opened without arriving |
| `last` | `<zone>` | highest number ever used |

### 9.2 Functions

| Function | Does |
|---|---|
| `FKSV_At(p)` | the path if the file is there: plain, then below `CustomSaves/<campaign>/` |
| `FKSV_Zone(p)`, `FKSV_File(z, n)` | path of Blizzard → zone; zone and number → our path (`UndeadRE01_02` → `z1_02`) |
| `FKSV_Newest(z)` | newest file that is there and failed less than twice; also whether it is not the newest of all |
| `FKSV_Free(z)` | next free number: above `last`, above the table, no file with it, below 5000 |
| `FKSV_Out()` | a new number for this map when it is left |
| `FKSV_Tell(msg, z, n)` | writes the table for the next map and counts a try |
| `FKSV_Read()` | the next map reads it, clears the try, returns the message |
| `FKSV_Loaded()` | runs after every load: jump back or load by the player? |

Overridden natives and Blizzard functions: `SaveGameExists`, `LoadGame`, `LoadGameBJ`, `SaveAndLoadGameBJ`, `SaveAndChangeLevelBJ`,
`RemoveSaveDirectory(BJ)`, `CopySaveGame(BJ)`, `IsMapFlagSet`, `QueuedTriggerAddBJ`, `main`. Paths without `UA_Zones` go through unchanged.

### 9.3 The course of a jump

1. An exit queues `gg_trg_Zone_Begin_MiniCinematic_Q`. A second one within 60 s, or one without a target, is refused.
2. The map stores heroes and quests in `UA_Campaigns.w3v` (Blizzard's code) and asks `SaveGameExists`.
3. There is a file → `SaveAndLoadGameBJ`: save this map under a new number, write the table, open the newest file of the target.
   There is none → `SaveAndChangeLevelBJ`: save, write the table, open the target as a level.
   The target is the hub and has no file → the jump is called off: the map loads the file it has just written, message 3.
4. The target reads the table (`main` for a level, `FKSV_Loaded` for a file), clears `tries` and shows the message.

### 9.4 Limits

* `<campaign>\Blizzard\UA_Zones\z1_02-1234` must stay within 43 characters (reported in the
  [XGM tutorial](https://xgm.guru/p/wc3/transitions-tutorial)). So the name of the `.w3n` has at most 14 Latin characters; the build refuses more.
* Files are never deleted: about 10 MB for each jump.
* A save made by an older build does not open (the game compares the map's checksum). The new build does not touch the old files.

### 9.5 The texts the player may see

1. останнє збереження цієї зони не відкрилося, тож узято попереднє. Герої та завдання лишилися при вас.
2. збереження цієї зони не відкрилося, тож вона починається від початку. Герої та завдання лишилися при вас.
3. збереження Підмістя не знайдено, тож перехід скасовано. Завантажте попереднє збереження гри.
4. на диску бракує збережень інших зон цього проходження. Краще завантажте інше збереження.

### 9.6 Test commands

`go` lists the zones, `go 3` jumps (also «го»). They use the map's own way of leaving, so they test the real thing. In act 1 they put both heroes
into the party and open the race. Not in the race itself. Ways of act 1 with their arrival places: `patch_go.AREAS`.

The hubs have two halves with camera bounds of their own: act 1 lower city (the game begins there) and upper city (all exits and arrivals);
act 2 city and tunnels (the way to and from zone 2). The bounds are part of the saved game. The real exits lie in the half where the player comes
back, a `go` may be typed in the other one, so it changes the bounds where the zone is left (`patch_go.SIDE1`, `SIDE2`), before the save.

**How the player travels from a hub in the real game.** By lift; the menu opens when a hero steps onto it, so after a return: step off and on again.
Act 1: Capital Ruins are offered from the quest «Врятуйте Відречених» on, Tirisfal after the talk with Putress in «Припаси для Аптекаріуму». The menu
has a place for the Arcane Sanctuary, too, but only a debug command of Blizzard's opens it. The cave in the north-west of the upper city leads to Tirisfal
without a condition of its own; bridges on the way are restored by quests. Act 2: the lift works after quest 2, offers Tirisfal after quest 3.
A `go` does not move the story, so in the test build the lift also takes the player out after a `go` typed in the hub, or back from such a zone
(`patch_go.LIFT1`, `LIFT2`; no quest is touched). In messages of the chat `|n` is no new line, `\n` is.

## 10. Voice-over

### 10.1 The list of lines

`voice_plan.py main` reads the scripts, not `conversation.json`, which misses lines. A line counts if the script really plays its sound: sounds that
only occur in `StopSound` or in triggers named `Dialogue_Reference` are left out.

| Kind | Lines | How it plays |
|---|---|---|
| `sound` | 877 | a sound of the World Editor with a subtitle |
| `path` | 28 | by file path: 24 of the race, 4 without a sound of the World Editor |
| `cin` | 28 | inside the model cinematics `A1M1C010` Rebirth, `A1M1C020` Sylvanas, `A1M6C010` Uther's book |
| `outro` | 5 | in the sound track of the closing film, section 10.8 |

An entry of `plan.json`: `map`, `id` (file name), `var` (variable in the script), `sound`, `kind`, `sid` (string), `speaker`, `en`, `uk`, `voice`,
`voice_id`, `fx`, `prompt`. Skipped: `A2MU-C030-050-GAREK`, a grunt. Used twice: `A1M6C010-532`, `A2MU-T130-GAREK`, `A2MU-T590-GAREK`.

The prompt is the text with the face tags as directions (`["Angry"]` → `[angry]`, happy → `[warmly]`, sad, `[sarcastic]`, surprised, scared).
«Анія» gets a stress mark, «А́нія», otherwise it is read wrongly. A few prompts are written by hand (`PROMPTS`), for both campaigns.

### 10.2 The voices

The ids are in `tools/fk/voices_main.json`. Speaker rules (`=Name`) win over the actor in the file name (`-GAREK`), and `lines` over both: one line
of Garek is labelled Ilastar in the map.

| Key | Role | Voice | Effect | Speaks for | Lines | Characters |
|---|---|---|---|---|---|---|
| `garek` | Ґарек | Stanislav | room | Garek | 246 | 12,961 |
| `anya` | Анія | Yaryna Lisova | tft | Anya | 228 | 13,224 |
| `leonid` | Леонід | Father Teodor | forsaken | Leonid | 70 | 4,953 |
| `sylvanas` | Сільвана | Katerina Boyko | tft | Sylvanas | 52 | 3,908 |
| `glix` | Ґлікс | Illia | goblin | Glix | 44 | 1,920 |
| `putress` | Гнилій | Alex Nekrasov | forsaken | Putress | 28 | 1,624 |
| `bernd` | Бернд | Mykola (Christmas) | forsaken | Bernd | 27 | 1,850 |
| `varimathras` | Варіматрас | Ostap | demon | Varimathras | 17 | 1,128 |
| `ilastar` | Іластар Піснесвіт | Evgeniy Shevchenko | ghost | Ilastar | 15 | 1,003 |
| `landen` | Ланден | Hector Surovy | memory | Memories of Landen | 13 | 298 |
| `lexington` | Лексінґтон | Nestor Lipich | forsaken | Lexington | 12 | 807 |
| `mograine` | Багряний командир Моґрейн | Serhii | – | Scarlet Commander Mograine | 12 | 473 |
| `calston` | Седрік Калстон | Pavlo Lysenko | forsaken | Sedrick Calston | 12 | 876 |
| `deathguard` | Страж смерті | Taras Vovk | forsaken | Deathguard | 12 | 584 |
| `silver` | Солдати Срібної Десниці й Світанку | Taras Vovk | – | footmen, paladins, rifleman, priest, Lucian Lightforged | 12 | 337 |
| `monsters` | Чудовиська й орки | Roman | big | Gordo, abominations, Gokrus, Garithos, orcs, Crafty Ghoul | 11 | 248 |
| `scarlet` | Солдати Багряного ордену | Virusebe | – | crusaders, captains, inquisitors, marksmen | 11 | 414 |
| `whitemane` | Верховна інквізиторка Білогрива | Veselyna | – | High Inquisitor Whitemane, Sally | 10 | 377 |
| `banshees` | Банші та привиди | Anna Stepanenko | tft | Marya, Alexsia, Kaelystia, Tome Wraith | 10 | 356 |
| `kelthuzad` | Кел'Тузад | Casanova | lich | Kel'Thuzad | 9 | 525 |
| `keever` | Ківер | Casanova | forsaken | Keever | 8 | 622 |
| `cult` | Культ Проклятих | Pavlo | – | acolyte, fanatic, necromancers, assassin | 8 | 364 |
| `guard` | Вартовий-Відречений | Yevhen | forsaken | Forsaken Guard | 6 | 210 |
| `tyrosus` | Лорд Тайрос | Danylo | – | Lord Tyrosus | 6 | 498 |
| `francis` | Лорд Френсіс | Volodymyr Solodchuk | – | Lord Francis | 5 | 334 |
| `rooz` | Руз Умілець | Andriy Tkachenko | goblin | Rooz the Crafty | 5 | 292 |
| `rivendare` | Барон Рівендер | Serhii | dk | Baron Rivendare | 5 | 372 |
| `uther` | Утер | Did Vishchun | memory | Memories of Uther | 5 | 170 |
| `people` | Мешканці й бандити | Oleksii Safin | – | laborer, citizen, Faranell, Bandit Lord | 5 | 316 |
| `edric` | Едрік | Ihor Sydoreko | forsaken | Edric | 4 | 269 |
| `damien` | Брат Даміан | Yosyfovych | – | Brother Damien | 4 | 275 |
| `sevren` | Мировий суддя Севрен | Yevhenii Pro UA | forsaken | Magistrate Sevren | 4 | 275 |
| `olson` | Олсон | Adrian H. | forsaken | Olson | 4 | 150 |
| `andre` | Андре | Микола | forsaken | Andre | 4 | 159 |
| `lords` | Темні володарі | Hector Surovy | lord | Death Knight, Lich, Crypt Lord | 4 | 68 |
| `rangers` | Відречені жінки | Oksana Pomohailo | tft | Melisara, Forsaken Ranger | 4 | 192 |
| `arren` | Екзекутор Аррен | Pavlo | forsaken | Executor Arren | 3 | 269 |
| `zeliek` | Сір Зелік | Viacheslav Skoryk | dk | Sir Zeliek | 3 | 193 |

Chosen by the user: all but Whitemane, monsters, rangers and Andre, which were left to Claude. Kept from the prologue: Garek, Landen, Ilastar,
Uther, Rivendare, cult, soldiers of the Silver Hand, people. The same first name can be two different voices; only the id counts. Not to be used:
"Dmytro UA".

**What worked for the choice.** Pages with ready samples of the voice library did not help the user to decide. Pages with **real lines of the
role, with the role's effect**, next to the English original, did. 5 candidates per role, picked by the median pitch of the English actor
(`f0.py`), one female or male library list each.

### 10.3 The effects

`python tools/fk/voice_effects.py <in> <out> <effect>`. Found by comparing the spectra of the English files with the pitch of the voice and the level
before and after the speech (`fxana.py`, `fxratio.py`, `fxfit.py` in `$W/voiceover/main`).

| Effect | What it does | Measured? |
|---|---|---|
| `tft` | swell before the word, early reflections, tail, doubled voice (copies −0.28, +0.17, −3 semitones) | yes, banshees and dark rangers |
| `forsaken` | copy 5 semitones lower at −8 dB, treble +3.5 dB at 4 kHz, hall 1.7 s at 0.075 | yes |
| `lich` | swell, hall 1.5 s at 0.20, three reflections | yes |
| `dk` | copy 2 semitones lower, swell, hall 1.5 s at 0.28 | yes |
| `ghost` | copies 2 and 5 semitones lower, swell, hall 1.6 s at 0.14 | yes |
| `memory` | echoes at 36, 43, 74, 95 ms, hall 1.3 s at 0.22 | yes |
| `room` | hall 1.0 s at 0.05 | yes, Garek |
| `goblin` | pitch × 1.19 | no: the English actor speaks so himself |
| `big`, `demon`, `lord` | pitch × 0.80, 0.88, 0.84 with bass; demon has an echo, lord a copy one octave lower | no, the same |

Every effect ends at −15 LUFS with a limiter. All gains are fixed, so all lines of a role sound alike.

### 10.4 Recording with ElevenLabs

Limits and traps: FK_MAIN.md section 6.3. The course, with the tools of the ElevenLabs connector:

1. `voice_plan.py main` prints lines and characters. Credits needed ≈ half the characters. Ask for the balance first (`account_get_usage`).
2. `voice_tts.py main list` prints the lines that have no recording, or one with other words, in lists of 20 for one voice.
3. One flow (`creative_create_flow`). For each list: `creative_add_flow_list_node` with the texts, `creative_add_flow_node` for speech with the
   voice, model `eleven_v4`, connected to the list. The second call answers with a schema error although the node is there.
4. `creative_run_flow_nodes`, one node at a time, `generations_count` 1. At most about 40 lines waiting.
5. `creative_get_flow_run_status` when the run is surely finished. Links are given for the first 20 lines only; the others come from
   `creative_get_generations`.
6. Save the answers as files and run `voice_tts.py main fetch <answer.json> …`. It finds the line by voice and prompt, saves `ua/<id>.mp3` and
   notes in `takes.json` which words were spoken. The recording that was there goes to `old/`.
7. `voice_mix.py main`, `voice_status.py main`, `build.py main`.

For the 935 lines of 2026-12-26 the answers were read out of the log of one Claude Code session by `collect.py` in `$W/voiceover/main` (`P` in
its first lines is the path of that session, `flows.json` the flows it accepts).

Used: about 70,225 of 86,014 credits of the month, casting, prologue changes and the repairs of 27 December included.

### 10.5 Mixing

| | VO1 | VO2 | VO3 |
|---|---|---|---|
| English | 100 % | 35 % | – |
| Ukrainian | – | from 1.0 s, −15 LUFS | from 0.15 s, −15 LUFS |
| file | the game's own | `mix/<id>.ogg` | `uk/<id>.ogg` |

Mono, 44.1 kHz, Vorbis quality 4. A line for which the game has no English file is Ukrainian alone in VO2. The numbers are those that the user
approved by ear in the prologue.

Do not change this balance together with that of the closing film (10.8), which has its own. On 27 December 2026 it was done for an hour, for single
lines and model cinematics, and taken back: the user had meant the film only. `builds/confirmed/` holds the prologue as it was approved.

`voice_mix.py` makes only what is out of date: `made.json` remembers from which recording, effect and settings each file was made. After replacing a
recording just run it; for all lines anew `--force`.

### 10.5a Recordings of actors

Course and commands: [tools/fk/README.md](../tools/fk/README.md), "Actors record the voices". How it works:

* A recording in `actors/<id>.*` wins over `ua/<id>.mp3`. Nothing is deleted: without the actor's file the voice of ElevenLabs is there again.
* `takes.json` knows for every line who speaks it, which words, which effect and when. `voice_status.py` compares the words with today's text (capitals,
  punctuation, stress marks and directions do not count), so a line whose text was corrected after the recording is always found.
* 935 lines are 925 different ones: a line that comes twice is recorded once and used twice.
* `voice_import.py` measures every file. Refused: empty or silent. Remarked: very quiet, clipped, noise less than 25 dB below the voice, more than 1.35
  times the English length plus 0.7 s. Loudness needs no care of the actor, the mix brings every line to −15 LUFS.
* The lengths are taken from the finished files, so scenes wait for a slower actor by themselves.

### 10.6 In the map

* `FKVO_Reg(id, set, english, mix, ukrainian, paths)` registers a line. The two new sounds are functions and are created when their mode is first
  needed: 900 lines × 3 at the start of a map would be too much.
* `FKVO_SetMode(m, save)` puts the right sound into every `gg_snd_…` variable. All uses read the variable at the moment of playing.
* `UndeadRE01` asks before its first film (`FKVO_Ask`). All maps read the mode from the cache at the start and one second after a load, so a mode
  changed in one zone holds in the others and in old saves.
* Chat, any case, spaces ignored: `VO` lists the modes, `VO1`, `VO2`, `VO3` switch.
* Race: `SoundWizard.Queue("Glix", FKVO_Path(data.sound), …)`.
* Model cinematics: the English voices are part of the cinematic's one sound track. The map gets half a second of silence under the name of the
  track and plays a copy of the track itself (100, 35, 0 %), with the Ukrainian lines at the times of the subtitles (+1.0 s in VO2, +0.15 s in
  VO3, never over the previous line). VO3 therefore has no music there. A line that comes twice («Ґареку!» in Uther's book) was played only the
  second time until 27 December 2026, now both times.

### 10.7 Lengths

899 lines have an English original: English 5180 s, Ukrainian alone 4768 s, mixes 5754 s. The scripts wait for `SetSoundDuration`, which the
build sets to the new length, so nothing is cut; scenes only get longer.

| | longer by more than 1 s | 2 s | 3 s |
|---|---|---|---|
| VO3 | 35 | 0 | 0 |
| VO2 | – | 21 | 0 |
| VO2, only the 180 lines in films | 35 | 2 | 0 |

The three longest (`A2M4-T010-LEONID` +2.7 s, `A1M4-T010-GLIX` +2.3, `A3M2-T050-LEONID` +2.2) got shorter texts and new recordings on 2026-12-27:
now −0.1, +0.6 and −0.5 s. The longest today is `A1M2-T320-ANYA`, +1.8. Speed of speech 2.8 to 12.9 letters a
second, no gap over 2 s, no recording too quiet.

### 10.8 The closing film

`Movies/OutroRE`, 95 s, Sylvanas speaks from 0:34 to 1:26. Found in the script on 2026-12-27: not the menu of the DLC plays it but the last map.
Trigger `Next_Level_Prep`, at the start of the last scene, calls `SetCinematicAvailableBJ(true, bj_CINEMATICINDEX_UFE)`, and `Blizzard.j`
makes of it `PlayCinematic("OutroRE")`. That call stands before the scene and the end of the map, so the game probably keeps the film until the map is over.

* **Files of the game**: `Movies/OutroRE_640.avi`, `_1280`, `_1920` (VP9, picture only), `Movies/Audio/OutroRE.ogg`, `Movies/Captions/OutroRE.srt`
  (in `_Locales/enUS.w3mod`).
* **Sound** (`voice_outro.py`). `split_voice.py` (Demucs, model `htdemucs_ft`) takes the English voice out of the track; what is left of it in
  the result is 38 dB quieter than it was. VO1 = the track as it is; VO2 = music, English 49 %, Ukrainian 1.0 s later; VO3 = music and
  Ukrainian at the times of the English words. Before and after her speech the track is untouched.
* **Balance in VO2** (`film_sound.py`), chosen by the user by ear from previews on 27 December 2026. In the first version (35 %, nothing goes down) the user
  heard almost only English, although ours was 14 dB louder. Words are understood between 1 and 4 kHz, nearly all that a phone gives, and there the
  banshee's effect left only 1 dB. Now both are measured for every line, all of the voice and 1 to 4 kHz, and while ours is spoken the English voice
  goes down as far as that line needs to be 6 dB louder and 5 dB clearer, the music until ours is 9 dB above it. English starts at 49 %: with 35 it was hardly heard.
  `voice_outro.py --force` prints the numbers of each line and refuses one that is too quiet.
* **Lines 4 and 5 are spoken in parts**, as in English, because the film shows the envoys of the Horde in between: two new recordings with
  `[long pause]`; the tool cuts them at the longest pauses. Every part gets the effect by itself, so no echo is cut off. An actor who
  makes pauses of a quarter of a second at the same places is cut the same way; without them the line stays whole.
* **Captions**: ours at the times of the English ones, the same for all modes. If a text is changed in `UndeadRE03b`, the caption follows.
* **Three films** (`patch_outro.py`). A film has one sound track and it cannot be exchanged while the game runs. VO2, the usual mode, plays
  `OutroRE`: the game's picture with our sound and captions at its paths. VO1 and VO3 play `FKOutro1` and `FKOutro3`: names of our own with a copy of the
  1280 picture. All files are in the map and in the `.w3n`, because it is not known when the game looks for them.
* **What is proven and what not.** Known: files of the map win over the game's own at the same path (the tracks of the model cinematics, tested in the
  game). Films of one's own inside a map are reported to work since patch 1.30.1, as `Movies\<Name>.avi`, `Movies\Audio\<Name>.mp3`, VP9 in AVI
  (https://www.hiveworkshop.com/threads/custom-movie-tutorial-patch-1-30-1.309692/). Not known: whether that holds for 3.0.1, inside a campaign, with `.ogg`,
  and for the game's own film. Test: FK_MAIN.md section 11 point 9.
* **If the test fails.** VO1/VO3 show no film: set all three `FILMS` to `OutroRE` (every mode hears the VO2 track) and take the avi files out, the campaign is
  47 MB smaller. The film stays English in VO2 too: the game reads it only from its own data; the user's client can take loose files in
  `_retail_/Movies/` as it does for the captions of the other films, players without them see the English film. If it works, find out which of the two
  places is read and take the files out of the other one: 34 MB.

## 11. Loading screens and campaign menu

### 11.1 Loading screens

Blizzard's pictures: `War3.w3mod:WebUI/LoadingScreen/Campaign/rebirth/02_undead/*.png`, 2559×1440, with the names painted on. Two show the
Undercity and have none. `loading_draw.py`: cut each name out of one picture (`LABELS`, box in pixels), find it in all pictures (match of at
least 0.8), paint it over from the surroundings (OpenCV), write the Ukrainian name in the same place with halo and gloss (`STYLE`), save as
1920×1080 DXT1 with 11 mips (1,383,240 bytes each).

Three kinds of letters: `R` region, green, Azeroth International; `L` lake, blue, the same font; `P` place, brown, `_BLQ55`. A name with two lines
where the English one had one grows downwards, because the icon is above. To change a name: `LABELS`, run, look at the `.png`, build.

In the map (`patch_loading.py`): campaign background −1 and a model path in `war3map.w3i`; the model is `template_LS.mdx` with its only
texture path replaced. Title, subtitle and story text are drawn by the game over the picture; they are strings of the map.

**The crest.** With its own pictures the game shows a crest above the title (`WebUI/LoadingScreen/Campaign/crests/wc3_map_raceicon_forsaken.png`, a
box of 460 pixels). With a picture of our own it does not, so `loading_draw.py` paints it in; the CSW campaigns do the same. The title begins at
49 % of the height (`UI/FrameDef/Glue/Loading.fdf`: 0.295 of 0.6). Where its middle lies on a wide screen is not certain: by the file 1428 or 1551 of
1920, depending on how the game widens the frame. The crest stands at 1492, as in the pictures of CSW. A screenshot of the game settles it.
The prologue: `loading_draw.py --prologue` puts the crest of the Alliance on copies of the user's pictures (`loading_ua/` → `loading_ua/crest/`)
and corrects four names (`correct_names`) to the dictionary and the main campaign: Тірісфальське перелісся, Брилль, руїни Альтерака, руїни Стратгольма.
The letters are cut from the same pictures, only the first name is written in the font of the main campaign.

### 11.1a List of saves

Blizzard's maps have technical names ("UndeadRE01_02"), which its own campaigns never show. In a custom campaign the list of saves does.
`patch_title.py` writes the name from `titles` (config.json) into `war3map.w3i`, `SetMapName` in the script and the HM3W header; which of them the list
reads was not tested one by one. `check.py` compares all three. The picture beside the save comes from the game as `map-preview/<map>`; usually it is the
minimap. We add `war3mapPreview.tga` (256×256, the picture of the campaign). The name is derived from the exe, where `Preview.tga` stands beside
`Map.tga`. **Not proven until seen in the game.** `war3mapMap.blp` stays as it is: it is the minimap during play.

The user wants digits there: «Акт 1. Руїни Столиці», also in the names of the checkpoint saves (texts of the maps and `lua_literals_uk.json`), because
they stand in the same list. Campaign menu and loading screens keep «Акт перший».

### 11.1b Interface of the game

The panel with the hero's stats (`AS01_LABEL` … `AS11_LABEL`) takes its words from `UI/FrameDef/GlobalStrings.fdf` of the installed language. A map may
replace them in `war3mapSkin.txt`, `[FrameDef]`: Blizzard does it with `ARMORTIP_HERO`. `patch_interface.py` adds our lines as strings 9001 and up of
`war3map.wts`. A label is 0.1 wide with letters of 0.006, about 30 letters. The same way works for other strings of that file.

### 11.2 Menu

| Part | Value |
|---|---|
| Entries | `UndeadRE01` «Акт перший. Місто мерців», `UndeadRE02` «Акт другий. Багряне полум'я», `UndeadRE03Interlude` «Інтерлюдія. Зловісна тінь», `UndeadRE03a` «Акт третій. Війна проклятих», `UndeadRE03b` «Акт третій, фінал. Наксрамас» |
| Name | `Forsaken Kingdom - Кампанія Відречених [v.0.2]` |
| Video | `UI\Glues\FK_UA\fk_undead.webm`, from the DLC's `fk_undead.webm`, VP9 profile 0, 1100 kbit/s, 10 s, 1.95 MB. The original is 10-bit profile 3 |
| List picture | `UI\Glues\FK_UA_BannerSquare_undead.tga`, 1024×1024, 32 bit, uncompressed, rows from the bottom, with footer; second 1 of the video |
| Sound | `Sound\Ambient\UndeadGlueScreenLoop1.flac` of the game |
| Description | `$W/build_main/description.txt`, 184 bytes |

`UndeadRE03b` is an entry of its own although Blizzard starts it only from `UndeadRE03a`: who quits in between would have to win `UndeadRE03a`
again.

## 12. The simulator

How to run it and what each test does: FK_MAIN.md section 4. This is for changing it.

* **Idea.** Not a copy of our scheme but the real scripts, patched exactly as in the build, on a model of the game. `Blizzard.j` is translated to
  Lua (`jass2lua`). Natives the model does not know return a neutral value of their type.
* **A saved game** (`Snap`) is the history of the map: every input and every answer of the "disk". The first load goes on with the living Lua
  state, a second one replays the history into a new state. Therefore random numbers and `pairs()` are made repeatable.
* **`Game`** = disk and running map: `start`, `run(seconds)`, `save`, `copy`, `remove`, `revive`, `lua(code)`, `ev(code)`.
* **`Test`** = the player: `play`, `hop(act, from, to)`, `leave`, `arrive`, `user_save`, `user_load`, `victory`. `change` gives heroes, bag, gold and
  quests new values before every jump, so an old state cannot pass for the new one; `same_state` compares them after it; `same_zone` checks by
  marks that the zone is the one this playthrough left; `TWINS` looks for a hero who is there twice.
* **Six modes**, because nobody documented where the natives look inside a custom campaign.
* **A new test**: a function `test23(t)` with a docstring, the range in `TESTS`, and **a fault in `CONTROL`** that it must notice:
  `"what is broken": (23, [("map or *", "old code", "new code")])`. A test without a control proves nothing; two of ours at first noticed nothing.
* **What it cannot know**: paths, fights, pictures, sound, speed, real save files. An "OK" is no promise for the game.

* **Full and fast.** Full = all tests in all modes; 13 of the tests do the same in both acts, there each act is a job of its own, 216 jobs together.
  `--fast` runs only what a change can concern, in modes 1 and 4. Every passed job is noted in `$W/cache/simulate.json` with a fingerprint of
  everything it depended on: the patched script of each map it opened, the strings these scripts asked for (`GetLocalizedString`: 70 to 220 of a map,
  mostly names), `common.j`, `Blizzard.j`, the model and the tests themselves. The model leaves nothing to chance, so the same fingerprint means the
  same result. A failed test is never noted. An interrupted full run goes on with `--fast --mode 1 2 3 4 5 6`.
* **What that means**: another text, picture or sound: nothing to run. A changed script of the last act: one test. Of a map in the middle of an act
  (`UndeadRE01_02`): most tests of that act. A change of `patch_saves.py` or of the model: everything. **Before a release always the full run.**
* **Speed.** What does not depend on the test (Blizzard.j as Lua, the patched scripts, their bytecode, the strings) is made once in each process.
  A quarter of the rest is Blizzard's own `InitPathingMap`, which every opened map runs.

## 13. Language

All names in both languages: [FK_MAIN_NAMES.md](FK_MAIN_NAMES.md).

### 13.1 Order of the sources

1. What the user decided. 2. [The dictionary](https://github.com/warcraft-in-ua/WarCraft---Ukranian-Terms-Vocabulary). 3. The prologue.
4. The Ukrainian base game. 5. Own translation, in the style of these.

### 13.2 Decided by the user

* **Анія**, also as a form of address, «з Анією». Never «Аня», «Аніє». Pronounced А́нія.
* **English G is Ґ** in names: Ґарек, Ґлікс, Моґрейн, Ґарітос, Ґордо, Лексінґтон, Арґус. Names that the dictionary writes with Г keep it
  (Стратгольм).
* **Сільвана**, **Гнилій** (Putress), **Білогрива** (Whitemane), **Багряний орден** (Scarlet Crusade; not «Похід», not «Алый»), **Піснесвіт**
  (Songbreeze), **Товстун Ґордо**.
* **Темний слідопит** (Dark Ranger, masculine for Anya too), «слідопит-Відречений», «Генерал слідопитів»; never «єгер», «єгерка» (this wins over the
  dictionary). A unit is **одиниця**; the word «юніт» is forbidden. Both words stand in `config.json`, "forbidden_words": `check.py` refuses a file that has them.
* Approved, not in the dictionary: Прокляття Затьмарених, Борелґор Огрядний, врикули, квалдири, Рунотк, Тіньові землі, Гелія; on the loading
  screens Гробниця, Фортеця Сільверлейна, Бурштиновий Млин, Шепітливий ліс.

### 13.3 Other words in use

Відречені, Скара, невмерлі (not «нежить»), Срібна Десниця, Сріблястий Світанок, Варта Світанку, Багряний монастир, Культ Проклятих, клани Чорного
Каменю, Розтрощеного Хребта, Палаючого Клинка, Гнилошкури, Мерзоплавці, Підмісто, Тірісфальське перелісся, Сріблястий бір («у Сріблястому
бору»), Похоронний Дзвін, Брилль, ферма Балнірів, ферма Ґаррена, Аптекаріум, Святилище потаємних знань, Наксрамас, труповоз, ревенант, слизняк,
страж смерті, темний слідопит, слідопит-Відречений, володар склепу, матка виводку, поганище, вурдалак (ghoul), МЕГА.

Tooltips: «одиниця», «шкода», «здібність», «рівень», «броня», «с» for seconds, decimal comma in running text. Quests: ГОЛОВНЕ ЗАВДАННЯ, ДОДАТКОВЕ
ЗАВДАННЯ, ПІДКАЗКА, УВАГА, «(Завершено)». Names of skills are in «…» inside a sentence.

### 13.4 Ти and ви

| Who | To whom | |
|---|---|---|
| Garek, Anya, Leonid among each other | | ти |
| Sylvanas | Garek alone / Garek and Anya | ти / ви |
| Garek, Anya | Sylvanas | ви |
| Varimathras, Keever, Lexington, Glix, Putress | Garek and Anya | ви |
| Glix, Putress | Garek alone | ти |
| Garek, Anya | Varimathras, Keever, Lexington, Glix, Putress | ти |
| Garek | Bernd | ти |
| Bernd | Garek | ти in act 1, ви from act 2 (Garek is an officer then) |
| Damien, everyone | Francis, Tyrosus | ви |
| villagers, officials | Garek | ви |
| quests, hints, tooltips, merchants | the player | ви |

## 14. History and decisions

### 14.1 Course

| Date | What |
|---|---|
| 12 Nov 2026 | texts of the DLC extracted; first maps with Ukrainian text run in the game through a changed `CampaignInfoDLC01.txt` |
| 2 Dec | permanent work folder; all 20 decompiled scripts checked against Blizzard's bytecode, one kind of mistake found and repaired |
| 20 Dec | the prologue as one `.w3n` with voice-over |
| 21 Dec | menu entries, description, list picture, hints; the voice modes corrected from what the game showed |
| 26 Dec, midday | the user has played the whole prologue: accepted |
| 26 Dec, evening | main campaign: translation, saves, simulator, choice of voices, object texts, recording |
| 27 Dec | last recordings, loading screens, menu; v0.1 installed; disputed names approved; seven corrections of the first proofreading put in that had been written down but never applied |
| 27 Dec, morning | tools split into one script for each problem; closing film with captions and Sylvana's voice (10.8); three over-long lines shortened; prologue brought to the terms of the main campaign, its skills, talents and items translated |
| 27 Dec, night | both campaigns named v0.2 on the user's word: `[v.0.2]` in the names, prologue file `…_UK_0_2.w3n`; maps the same as in the last v0.1, which is kept in `builds/v0.1/`. The version stands only in `config.json` (names, test description, prologue file name); the old prologue file must be taken out of the game's folder by hand |

### 14.2 Ways that were tried or considered and given up

| Way | Why not |
|---|---|
| Change Blizzard's `.w3xd` | the game refuses every changed file |
| Loose maps and `CampaignInfoDLC01.txt` in `_retail_` | works, but every player must copy files and allow local files, not on a Mac |
| Loose `*Strings.txt` for heroes and items | the same; object data does it inside the maps |
| One file per act | act 2 would not see the heroes: each campaign file has a cache of its own |
| Carry the heroes in a text file between the acts (`parked/fk_bridge.py`) | talents cannot be chosen by a script, the player would have to choose them again |
| Blizzard's save scheme with corrected paths (our first version) | keeps the faults that players report: one missing file and the act begins anew |
| Repair Blizzard's own small bugs in the scripts | only where our text or voice needs it; otherwise the scripts stay comparable with the originals |
| All 15 maps as menu entries | the zones of an act are not missions; more than five entries are reported to cause trouble |
| One general "banshee" effect | replaced by effects measured for each kind of character |
| English names as a stopgap | allowed by the user for a prototype, was not needed |

## 15. Traps

| What you see | Cause | Remedy |
|---|---|---|
| "Map is unavailable or corrupted" | compiled Lua in a plain map | `war3map.lua` instead of `war3map.luac` |
| The list of custom campaigns is empty, all of them | description too long (953 bytes) | short text; 283 bytes work |
| No custom campaign is shown at all, or the game hangs at the list | name or description of one campaign too long (953 and 961 bytes) | at most 296 bytes, now enforced by build, check and install (`campaign_file.LONGEST`). Quick proof: take the file out of `Campaigns` and the list is back |
| Next mission stays locked after a victory | `SetMissionAvailableBJ` speaks to the DLC's menu | `ShowCustomCampaignButton(true, n)`, counted from 1 |
| Dialog does not appear, mission hangs | a dialog is invisible in cinematic mode, and cannot be made while the map loads | leave the mode, start from a timer |
| Whole minimap visible | cinematic mode switched the fog off | store and restore fog and mask |
| No mouse pointer on the black screen | `ShowInterface(false)` hides it | `EnableUserControl(true)` |
| A line is cut off | the scripts wait for `SetSoundDuration`, not for the file | set it to the new length |
| A sound is silent the first time | it is loaded at its first start | preload it, start it once muted |
| English still heard in a film | the voices are in the film's track, which no volume group reaches | silence under its name, play a copy |
| Ukrainian is 10 dB louder and still not understood | LUFS says nothing about 1 to 4 kHz, where the effects make a voice dull | measure that range too, English down while ours speaks: 10.8 |
| Every footman speaks the new line | a unit's sound is used as dialogue | change only this one sound variable, not the file |
| Heroes stand there twice after a load | `MAP_RELOADED` remains set in later saves | `IsMapFlagSet` is overridden |
| `.w3n` cannot be written | the game is running | close it; or build elsewhere and copy later |
| Saves gone after a new build | checksum of the map | tell the players; ask before installing while somebody plays |
| Ґ looks like Г on a loading screen | `_BLQ55` has the wrong shape | the tool draws the tick |
| `UnicodeEncodeError` in the console | Windows code page | `export PYTHONIOENCODING=utf-8` |
| git: "LF will be replaced by CRLF" | setting of git on Windows | harmless |
| After `go` from a hub and the way back the map is black and the heroes are out of the map (reported 2026-12-27; only with the test command) | the hub was saved with the camera bounds of its other half; the camera stayed locked there | 9.6: `go` sets the bounds of the half where the player arrives; simulate.py test 6 checks that the camera can reach the heroes |
| Heroes do not answer when clicked, their skills make no sound | loose tables of another campaign (`_retail_/UI/SoundInfo/*.slk`, older than Forsaken Kingdom) hide the game's own ones; a fault of that PC, not of the campaign | add the missing rows: `<work>/soundinfo_fix/merge_sound_tables.py <folder>`; the saves are not concerned |
| A correction is written down but not in the game | the list had no script that applied it | after each round search the JSON files for the **old** form; run `names_table.py` and look through the table |

## 16. Checks, known limits, open points

### 16.1 State of the checks (27 December 2026)

| Check | Result |
|---|---|
| `check.py` | 15 maps, 0 faults; prologue 5 maps, 0 faults |
| `check_objects.py` | 14 maps, 2074 texts, 5 known remarks; prologue 4 maps, 684 texts, 1 known remark |
| `unpack.py --installed` | no map changed since the translation |
| `patches.py` | 20 maps, 0 remarks |
| `test_update.py`, `test_voices.py`, `test_fast.py` | everything as it should be |
| `simulate.py`, all tests, all modes, with voices | 216 of 216 (23 tests in 6 modes, 13 of them once for each act) |
| long walks, seeds 2027, 3, 4, 5, 6, 160 steps | 60 of 60 (before the closing film was added; it changes one call at the very end) |
| controls | 29 of 29 noticed |
| recordings | none missing; 935 lines measured for length, speed, gaps, loudness. **Not listened to one by one** |
| installed build of 27 Dec 06:58 against the one of 06:03 | one sound differs (`A2M4-C010-013-TYROSUS` in VO2) |
| sounds against the build the user played (prologue, 26 Dec) and the first v0.1 | the same samples everywhere, except the re-recorded lines of 10.7, `A1M5-T080-ANYA`, `HRE02-C030-080-LANDEN`, `HRE02I-M010-040-UTHER` |
| the real game | **nothing yet**. List: FK_MAIN.md section 11 |

### 16.2 Not Ukrainian

* The answers of units when clicked, about 130 files. Standard items and units of the base game follow the client's language.
* Names of item abilities and dummy units that nobody sees.

### 16.3 Small open points

* `A2M4-C010-013-TYROSUS`: until 27 December VO2 played this line without the English voice, because the file is found only
  under another spelling of its folder. Repaired.
* «Треба прибрати жар» (`A1M1-T940-ANYA`): «загасити» would be the better verb; subtitle and voice agree as they are.
* If saving in the real game behaves in a seventh way that the six modes do not cover, `zones_*.txt` will show it.

## 17. Ideas, with numbers

Declined by the user for now (27 December 2026), listed so that nobody has to work them out again.

| Idea | Size | Remark |
|---|---|---|
| Answers of units in Ukrainian | Anya 20 files, Garek undead 19 and as a man 19, Leonid 19, forsaken ranger 18, apothecary 17, deathguard 16, villager 4; prologue: Garek 17 + 17. About 2,000 credits | unproven whether a map can replace these files by the same path; the voice modes would not reach them. Try one hero first |
| Listen to all lines by machine | speech recognition on this PC (openai-whisper, faster-whisper installed; 8 GB graphics card), compare with the prompt | finds wrong words, not wrong tone |
| Music in the model cinematics in VO3 | made once on 27 December 2026 and taken back: scripts in `<work>/parked/films_premixed_2026-12-27`, English voices already taken out (`cine/*_voice.flac`) | today VO3 has only the Ukrainian lines there. The balance of VO2 stays as approved |
| A second human reader | a page with original, translation and sound for each line | `vychitka.html` is a beginning |

### 17.1 Faster: done on 27 December 2026

Measured on this PC (6 cores, 12 threads). "Update" = 2 maps changed, the usual size of a repair.

| Step | Before | Now | How |
|---|---|---|---|
| `unpack.py` | 20 s the first time | 5.5 s for everything once Windows has the game's files in memory | of the maps only those with another content key (`unchanged.json`) |
| Decrypt and decompile, 20 maps | 146 s, one after the other | not measured, see below | `prepare.py`: only what is missing, 6 at once |
| `check_lua.py all`, 20 maps, 5 seeds | one after the other | 10 s | 6 at once |
| `compare.py`, update | 7 s | 1.0 s | only the changed maps; 12 changed maps 5 s |
| `build.py main` | 10.5 s | 2.8 s; everything packed anew 4.2 s | 6 maps at once; a packed map is kept under a fingerprint of all its files |
| `simulate.py`, full | 16 minutes | 9 minutes | 8 at once, nothing worked out twice, each act a job of its own |
| `simulate.py --fast` | – | texts, sounds, pictures: 2 s; last act: about 7 s; a zone at the edge: 30 to 60 s; a hub: 90 to 130 s (computed from the times of the single tests) | section 12 |
| `simulate.py --control` | 2 minutes and more | 32 s | the same |
| All commands by hand | the longest wait of all | `update.py`: 14 s when nothing or only a text changed | stops only at decisions |

The time of `prepare.py` is unknown until the owner of the game runs it: about 7 s of work for each map, six maps at a time. `python prepare.py --force` measures it on the
maps of today (it makes them again; the scripts must come out the same, `check_lua.py` proves it).

What was made sure of: both campaigns come out byte for byte as before, with the cache, without it, and after a file of the cache was damaged on purpose; the simulator
writes the same log as before for tests 1, 5, 8, 14, 20, 22; `test_fast.py` proves that `--fast` runs again exactly what a change concerns.

What does not get faster by programming: reading new texts, listening, playing the maps, ElevenLabs (about 1,000 lines a day, 40 at once).

Advised against: lip movements (they belong to the models' animations), repairing Blizzard's game bugs.

**Another language** needs: a folder `FK/<locale>/` with the same four kinds of JSON files, a campaign of its own in `config.json` (texts, names, menu, voices), the paths in
`patch_literals.py` and `patch_objects.py`, own `FKSV_TEXTS`, `LABELS` and a prefix other than `UA_`. The scripts and the simulator stay as they are.

## 18. Release checklist

1. The list in FK_MAIN.md section 11 is done in the game and the logs show no surprise.
2. `build.py main --release`: no `go`, no log of the saves, name and description without «тест».
3. `check.py main`, `check_objects.py main`; `simulate.py --voice` (the full run), or all in one: `update.py --full`.
4. File name still `FK_UA.w3n`. Another name would be another campaign with empty saves.
5. Text for the players: put the file into `Documents\Warcraft III\Campaigns`, do not rename it; about 10 MB of disk for each change of map;
   finish the act before installing a new version; voice with `VO1`, `VO2`, `VO3` in the chat; AI voices.
6. Think about the rights before publishing: the file contains Blizzard's maps and sounds.
7. Commit the repository; keep a copy of the published `.w3n` and of the "keep" folders of section 4.
