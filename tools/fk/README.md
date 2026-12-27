# Forsaken Kingdom in Ukrainian: the tools

One script for each problem. Everything is set in [config.json](config.json): folders, version of the game, names, maps, menu entries.
Every script explains itself with `--help`. What was done and why: [docs/FK_MAIN_REFERENCE.md](../../docs/FK_MAIN_REFERENCE.md).
Playing, saves, what to test: [docs/FK_MAIN.md](../../docs/FK_MAIN.md).

`main` = the undead campaign (15 maps), `prologue` = «Останні дні Лордерону» (5 maps). Commands are started in the root of the repository.

## One command

```bash
python tools/fk/update.py                 # from the installed game to a checked campaign file
python tools/fk/update.py --install       # and into the game
```
For all three cases: Blizzard has updated the campaign, a text was corrected, there are new recordings. It runs the scripts below in their
order, skips what is done, and stops only where somebody has to decide; then it says what to look at and with which option to go on:

| It stops because | Go on with |
|---|---|
| Blizzard changed things we work with | read `changes/report.md`, then `--adopt`; or stay with the old version: `--stay` |
| a patch does not find its place | adapt it (file and line are named), start again |
| the patches found other numbers of places | look at each one, then `--accept` |
| texts are not translated yet | fill in `to_translate.json`, start again; or `--later` |
| maps are to be decrypted, and it was not started in a terminal | the command it names (the owner of the game) |
| the game is running, or there are saves | close the game; `--install --saves-ok` |

What the report leaves to a person (tooltips, new objects, pictures, code of the saves to read) it repeats each time until `--seen`.
`--until patches` (or `game`, `texts`, `voices`, `build`) ends earlier, `--full` runs the simulator in full. Everything can also be done by hand, step by step:

## Which script

| Problem | Script |
|---|---|
| Everything one after the other | `update.py` |
| Take the data out of the game, also after an update | `unpack.py` |
| Decrypt and decompile the maps | `prepare.py` in the work folder, without Python `prepare.ps1`. **The owner of the game runs it** |
| What did Blizzard change? | `compare.py` (report), `script_diff.py` (two scripts by hand) |
| Do our patches still fit? | `patches.py` |
| Take over a new version, or give it back | `adopt.py <version> --write`, `--undo` |
| Find, replace, export, import texts | `texts.py` |
| Build a campaign | `build.py main`, `build.py prologue` |
| Is the file sound? | `check.py` (file), `check_objects.py` (names, tooltips), `check_lua.py` (decompiler) |
| Do jumps and saves work? | `simulate.py --voice` (everything), `--fast` (what a change can concern) |
| Put it into the game | `install.py main` |
| List of all spoken lines | `voice_plan.py` |
| Who speaks what, what is missing or out of date | `voice_status.py` |
| Scripts for actors | `voice_script.py` |
| How many lines has every role? (Excel, both campaigns) | `voice_table.py` |
| Take the recordings of an actor | `voice_import.py` |
| Recordings by ElevenLabs | `voice_tts.py list`, `voice_tts.py fetch` |
| Effects, mix with the English line | `voice_mix.py` (effects themselves: `voice_effects.py`) |
| Sound and captions of the closing film | `voice_outro.py`; `voice_mix.py main` calls it. The English voice out of its track, ours in: `split_voice.py`, `film_sound.py` |
| Names on the loading screens | `loading_draw.py` |
| Table of all names for people | `names_table.py` |
| Do these tools themselves work? | `test_update.py` (one minute), `test_fast.py` (one minute), `test_voices.py` (15 seconds) |

The patches, one file for each thing we change. `patches.py` calls them in this order; each says in its first lines what the problem was:

| File | Changes |
|---|---|
| `patch_paths.py` | names of the maps, caches and save folder; the one mistake of the decompiler |
| `patch_menu.py` | which missions of the campaign menu are open |
| `patch_saves.py` | saves between the maps of an act (FKSV 2) |
| `patch_go.py` | chat commands of the test build: `go`, `go menu`, `film` |
| `patch_literals.py` | English texts inside the scripts |
| `patch_voice.py` | the three voice modes |
| `patch_films.py` | voices of the model cinematics |
| `patch_outro.py` | the closing film in the voice mode of the player |
| `patch_texts.py` | `war3map.wts` |
| `patch_objects.py` | names and tooltips of heroes, skills, items, units |
| `patch_interface.py` | texts of the game's own interface: the panel with the hero's stats (`FK/ukUA/interface_uk.json`) |
| `patch_loading.py` | loading screens |
| `patch_title.py` | name (`titles` in config.json) and picture of a map in the list of saves |
| `campaign_file.py` | the `.w3n` around the maps: menu, name, description, video |

`expected.json` holds what each patch found in each map in the last good build. A build whose numbers differ says so.

## Blizzard has updated the campaign

`update.py` does all of this. By hand:

```bash
python tools/fk/unpack.py                 # new data goes to <work>/versions/<version>/, the old stays; only maps that are other files
# the owner of the game:  python "<work>/prepare.py" --version <version>
#      without Python:    powershell -ExecutionPolicy Bypass -File "<work>\prepare.ps1" -Version <version>
python tools/fk/check_lua.py all --version <version> --seeds 5 --fix      # is the decompiled script Blizzard's script?
python tools/fk/compare.py                # -> <work>/versions/<version>/changes/report.md and one .diff for each map
```
`unpack.py --installed` says first whether any map is another one at all. Read the report from the top: "What is to be done" is a list in the right order. Then:

```bash
python tools/fk/adopt.py <version>            # what would happen
python tools/fk/adopt.py <version> --write    # translations follow their texts, config.json gets the new version
# fill in "uk" in <work>/versions/<version>/changes/to_translate.json
python tools/fk/texts.py apply "<work>/versions/<version>/changes/to_translate.json"
python tools/fk/patches.py                    # FAILS or NAMES: adapt that patch; the line of code stands there
python tools/fk/voice_plan.py main; python tools/fk/voice_status.py main
python tools/fk/voice_mix.py main --refresh-originals
python tools/fk/build.py main                 # look at each number that differs, then once with --accept
python tools/fk/check.py main; python tools/fk/check_objects.py main; python tools/fk/simulate.py --voice --fast
python tools/fk/install.py main
```
New logic of Blizzard comes along by itself: the build starts from the new scripts and puts our patches into them. Work is needed only where
a patch does not find its place, and for new texts and lines. To go back: `adopt.py <version> --undo`.

## A text is to be corrected

```bash
python tools/fk/texts.py find "Лексінгтон"                       # regular expression; says which lines are voiced
python tools/fk/texts.py replace "Лексінгтон" "Лексінґтон"       # shows; with --write it does it
python tools/fk/texts.py set UndeadRE01 3627 "Новий текст"
python tools/fk/texts.py export all.csv; python tools/fk/texts.py apply all.csv    # table for a proofreader and back
python tools/fk/update.py --install        # or: build.py main, check_objects.py main, install.py main
```
For both campaigns: the prologue's corrections (`FK_work/fk-uk-….json`, named in config.json) are searched and changed too.

If a voiced line was changed: `voice_plan.py main`, then `voice_status.py main` names it under "old text".

## Actors record the voices

```bash
python tools/fk/voice_script.py main --role anya          # page and table for the actor in <work>/voiceover/main/script/
python tools/fk/voice_import.py main "D:/records/anya" --actor "Name" --dry      # listens to the files, takes nothing
python tools/fk/voice_import.py main "D:/records/anya" --actor "Name"
python tools/fk/voice_status.py main; python tools/fk/update.py --install       # or: voice_mix.py main, build.py main, install.py main
```
Role by role: lines without an actor keep the voice of ElevenLabs, so the campaign can be built at any time. The recordings of ElevenLabs are
kept, `voice_import.py main --remove anya` brings them back. Anya and other undead get their effect from us; if the studio has made one, `--effect none`.
When every line is an actor's, set `"voice_made_by": "actors"` in config.json: the menu of the voice modes then no longer says «ШІ».

## A new PC

[docs/FK_MAIN_REFERENCE.md](../../docs/FK_MAIN_REFERENCE.md) section 2: programs to install, then `unpack.py`, `prepare.py`,
`unpack.py --only loading cine menu`, and the folders marked "keep" from the backup.

## Release

`build.py main --release`: without `go`, without the log of the saves, with the name and description for players. List: FK_MAIN_REFERENCE.md section 18.

## Changing the tools

* Same data, same file: after a change that should alter nothing, `sha256sum` of the build must stay the same.
* After a change of update, unpack, compare, script_diff, adopt, texts or patches: `test_update.py`. Of the voice scripts: `test_voices.py`.
  Of simulate.py outside the model and the tests: `test_fast.py`. All three work in a temporary folder.
* `<work>/cache/` can be deleted at any time: packed maps (`build.py --no-cache` does not use them) and the list of passed simulator tests.
* After a change of `patch_saves.py`, `patch_menu.py`, `patch_go.py`, `patch_paths.py` or `patch_voice.py`: `simulate.py --voice` in full, and `--control`.
* Maps, scripts, sounds and builds belong to Blizzard and stay in the work folder, never in the repository.
