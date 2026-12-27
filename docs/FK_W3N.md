# Forsaken Kingdom as a custom campaign (.w3n) with Ukrainian voice-over

Work of 2026-12-20. The Forsaken Kingdom prologue ("Останні дні Лордерону", HumanRE01, HumanRE02, HumanRE02Interlude,
HumanRE03, HumanRE04) is built as **one custom campaign file** with Ukrainian text, Ukrainian AI voice-over, localized
loading screens and an in-game voice mode choice.

The player drops the file into `Documents\Warcraft III\Campaigns` and plays it from *Custom Campaign*. No game file is
replaced: no `_retail_\UI\CampaignInfoDLC01.txt`, no loose files, no Allow Local Files. So the same file should also work
on Mac. That was the reason for the route; it is the alternative to the override route of KNOWLEDGE.md 7.1b.

File: `Documents\Warcraft III\Campaigns\FK_Last_Days_of_Lordaeron_UK_0_2.w3n` (48.6 MB).

Tools: [tools/fk/](../tools/fk/README.md) since 27 December 2026. Before that `fk_w3n.py` (build), `fk_vo.py` (voices) and `fk_build.py` (first
patches) did the same; this file tells how things were found out, so some old names are left in the older parts.

Licence: decrypted maps, decompiled Lua, original voice files and built campaigns are Blizzard's. They stay in
`F:\Games\Warcraft III\FK_work\` (outside the repo) and are never committed or published. Only the tools are in the repo.

## 1. Status (2026-12-27): finished, played to the end by the user

| Part | State |
|---|---|
| 5 prologue maps in one `.w3n`, Ukrainian text, chain to the next mission | **confirmed in game** |
| Voice-over (закадровий переклад), 346 lines | **confirmed in game** |
| Voice modes VO1 / VO2 / VO3 in all maps; start dialog in HumanRE01, chat commands, hint | **confirmed in game** |
| Model cinematics: the English voices follow the voice mode | repaired after the last full play (too loud in VO2); the repair itself was not reported on |
| Loading screens (4 pictures, 5 maps), menu video, picture in the campaign list | built, no complaint |

## 2. Rebuild in one go

Inputs, all on this PC:
* `F:\Games\Warcraft III\FK_work\w3xd\<Map>.files\`: decrypted maps (the user runs the decryption, see KNOWLEDGE 7.1c);
* `F:\Games\Warcraft III\FK_work\lua\<Map>.lua`: decompiled scripts;
* translation: `F:\Games\Warcraft III\FK_work\fk-uk-from-build-2026-12-21.json`, every translated string of the
  build installed on 2026-12-21 (the site export on the Desktop it came from was deleted). Recovered from that build's
  war3map.wts: CRLF turned to LF and the facial tags (`["Angry" type=...]`) stripped, as the build puts both back; a
  rebuild gives byte-identical wts. Later fixes: one more `--tr` file after it (a later file wins);
* campaign list picture `F:\Games\Warcraft III\FK_work\campaign_ui\preview.tga` (section 7);
* voice-over work folder `F:\Games\Warcraft III\FK_work\voiceover\prologue\` (section 4);
* loading screens `F:\Games\Warcraft III\FK_work\loading_ua\` (section 6);
* menu video `F:\Games\Warcraft III\FK_work\fk_human_menu.webm` (section 7).

```bash
python tools/fk/build.py prologue            # -> $W/builds/FK_Last_Days_of_Lordaeron_UK_0_2.w3n
python tools/fk/check.py prologue
python tools/fk/install.py prologue          # asks for --saves-ok if there are saves: a new build makes them useless
```
All settings are in `tools/fk/config.json` under `prologue`. The installed file is older than this code: a build of today differs from it by
the length of some 14 lines (3 to 8 ms, now read from the sound file itself instead of ffprobe). No reason to replace it.

The game must be closed: a running Warcraft III locks the `.w3n` (PermissionError / "Device or resource busy").
To build while the game is open, write to another path and copy the file later.

## 3. The campaign file (`patches.py`, `campaign_file.py`)

* A `.w3n` is a bare MPQ (no HM3W header). The embedded maps are stored **uncompressed**, as the World Editor and CSW
  do (`mpq_build.build(raw=...)`).
* `war3campaign.w3f` format v3, layout checked against a current World Editor campaign; `war3campaign.wts` holds the
  menu texts.
* Menu entries: «Розділ I» «Повернення додому», «Розділ II» «Віроломство», «Інтерлюдія» «Світлоносець», «Розділ III»
  «Облога», «Розділ IV» «Відплата» (`menu` in config.json).
* Per map (`patch_paths.py`, `patch_texts.py`):
  * `war3map.lua` replaces `war3map.luac` (decompiler fix applied);
  * `SetNextLevelBJ("X.w3x")` with the **bare member name**: inside a `.w3n` the next level is named like that;
  * game cache names get the prefix `UA_`, so progress and hero carry-over never mix with Blizzard's DLC campaign;
  * the Ukrainian text goes into every `war3map.wts` (root + all `_Locales`), so the client language does not matter.
* Translation: `FK/ukUA/.../dialogue_uk.json` as the base, the editor export(s) override it. The export strips
  formatting, so `patch_texts.py` puts back the face-animation tags `["Angry"]...[/"Angry"]`, `|c...|r` colour codes and the
  quest-message layout from the original string.
* Spelling rules applied to the whole text (`SPELLING`): always «Ґарек» (the export had stray «Гарек»).
* Hints: the prologue has 37 `|cff32CD32HINT|r - ...` strings (HumanRE01 13, HumanRE02 1, Interlude 0, HumanRE03 20,
  HumanRE04 3). The user reviewed them in `fk-uk-hints-2026-12-21.json` (fields en / ru / uk; uk is the text alone).
  `restore_format` writes `|cff32CD32ПІДКАЗКА|r - <text>` (strips a «ПІДКАЗКА:» the translator may have typed).
  Bug fixed 2026-12-21: a coloured head with more text after it ("HINT|r - ...") used
  to get the whole translation inside the colour and the English rest appended.
* Campaign name «Останні дні Лордерону» (official: The Last Days of Lordaeron, header "Prologue Campaign"; ru
  «Последние дни Лордерона», «Пролог»), description in config.json.
* **Names and tooltips of heroes, skills, talents, buffs, items** (since 2026-12-27, `patch_objects.py`): 89 abilities and talents, 20 buffs,
  13 units, 32 items, from `FK/ukUA/000_The_Last_Days_of_Lordaeron/objects_uk.json`. What the main campaign describes already is only named
  there (`also`) and taken from its files, so a skill has one name everywhere. Same way into the maps as in the main campaign
  ([FK_MAIN_REFERENCE.md](FK_MAIN_REFERENCE.md) section 8); all names: end of [FK_MAIN_NAMES.md](FK_MAIN_NAMES.md). The game has texts for three
  objects it never made (`AHe1`, `BHs1`, `BHm1`): they must not be written into a map, `check_objects.py` looks for such ids.
* Loading-screen texts (chapter, title, story text of each map) are in `fk-uk-fixes-2026-12-20.json`, reviewed by the
  user: «невеликий загін воїнів», «до брами Стратгольма», chapter names as above.
* **Cities take the genitive in -а**, as in the dictionary: до Андорала, Стратгольма, Альтерака (user, 2026-12-27; 13 places changed and 6 lines
  recorded again). The dative and locative stay in -у: «не дамо Андоралу впасти», «по всьому Стратгольму».
* `mpq_build` shares one block between identical members, so duplicate copies cost no space.
* Campaign list entry (user-approved 2026-12-21): name `Forsaken Kingdom - Приквел «Останні дні Лордерону» [v.0.2]`
  (`name` in config.json), author `Blizzard Entertainment`, description there too, ends with «Переклад: Clever Play UA».
* **Description length breaks the list.** A 953-byte description made the game drop the *whole* custom campaign list
  (no campaign shown at all); 283 and 296 bytes work. Keep it to a few short lines. The wts strings use CRLF line breaks, as the
  World Editor writes them, but the line breaks were not the cause.
  **It happened a second time on 2026-12-27** (961 bytes, the game hung): when the tools were split, `config.json` had no description for the prologue,
  and the build silently took the old long one that still stood in the code. Since then there is no text to fall back on, and `campaign_file.LONGEST`
  (name 86, description 296 bytes, the longest seen working) is enforced: `build.py` does not build a longer or missing one, `check.py` and with it
  `install.py` refuse the file. Raise a limit only after a look at the campaign list in the game.
* **Unlocking missions in the menu.** Only the first map entry is visible (flag 3, the rest 0, as WE/CSW write it).
  Winning a map with `SetNextLevelBJ` + `CustomVictoryBJ` does **not** unlock the next one (2026-12-21: RE01 won, RE02
  still locked). CSW calls `ShowCustomCampaignButton(true, <1-based menu button>)` before `SetNextLevelBJ`, and again
  at map start for its own and the earlier buttons; `campaign_buttons()` adds the same to every map. The FK scripts'
  `SetMissionAvailableBJ(true, bj_MISSION_INDEX_RH0x)` address Blizzard's DLC campaign, not a custom one.

## 4. Voice-over pipeline (`voice_*.py`)

Work folder `F:\Games\Warcraft III\FK_work\voiceover\prologue\`:

| Item | Content |
|---|---|
| `plan.json` | 346 lines: map, line id (sound file name), original path, voice, ElevenLabs prompt |
| `orig/<id>.ogg` | original English lines from the game's CASC (`voice_mix.py` takes it) |
| `ua/<id>.mp3` | ElevenLabs takes (`voice_tts.py prologue fetch`) |
| `mix/<id>.ogg` | закадровий переклад (`voice_mix.py`) |
| `uk/<id>.ogg` | Ukrainian only, for mode VO3 (`voice_mix.py`) |
| `old_voices/` | replaced takes (old Uther, old guard voice) |

Commands:
```bash
python tools/fk/voice_plan.py prologue       # brings the words of the plan up to date; lines are never dropped from it
python tools/fk/voice_status.py prologue     # what is missing or was recorded with other words
python tools/fk/voice_tts.py prologue list   # what to generate;  fetch <answers>  takes it
python tools/fk/voice_mix.py prologue        # mix/, uk/ and c010/*.mp3 -> c010_ogg/<string id>.ogg
```
Actors: `voice_script.py prologue`, `voice_import.py prologue <folder> --actor …`, as for the main campaign.

**Lines the first plan missed** (found 2026-12-21 by scanning every `CreateSound` with a `SetDialogueTextKey`):
* Lines missing from conversation.json (Terenas / Arthas in HumanRE01 M015, HRE01-T490, HRE02-T620, citizens in
  HumanRE04 ...) were added to `plan.json` by hand.
* **Unit sounds used as dialogue** (`gg_snd_FootmanWarcry1` = `Units/Human/Footman/FootmanWarcry1.flac` with a
  subtitle «За Лордерон!»): 22 lines, plan ids = the file's base name, `"unit": true`. `orig` finds them as the locale
  `.ogg` (the map names the SD `.flac`). The map's other units play the same file, so `patch_voice.py` never replaces it:
  only that sound handle is pointed at `Sound\Dialogue\FK_UA\mix\<id>.ogg`. HumanRE03's `PeasantHelp` is a file of
  the map (`war3mapImported`), copied to `orig/` by hand.
* **Model cinematics** (`MODEL_CINS`): HumanRE01 C030 (Uther, `A0M1C030_Uther.mdl`), HumanRE02 C030 (the captain's
  sacrifice) and HumanRE04 C010 («Нехай звершиться» ... the memories). Their English voices are inside the cinematic
  model, not sounds: the map's `gg_snd_HRE0x_C0x0_*` sounds are never played, so swapping them does nothing (this is
  why Uther stayed English in VO2). RE01/RE02 C030 take `uk/<line id>.ogg` (subtitle lines in order = line ids in
  order); C010 takes `c010/<string id>-<SPEAKER>.mp3` → `voice_mix.py` (−15 LUFS, no mix) → `c010_ogg/`. HumanRE01 C020 (two «Ґареку»)
  too: its second, shouted line has its own take `uk/HRE01-C020-020-LANDEN.ogg` (not in plan.json). `patch_films.py` creates and preloads one sound per subtitle line at
  map init. When the model cinematic starts, `FKMC_Start` reads FKVO.mode in HumanRE01, otherwise the voice mode saved by HumanRE01 (game cache
  `UA_FKVO.w3v`, default VO2). The cinematic's own sound is one track `Sound\Cinematics\<cin>\<cin>_audio_000.ogg`
  (music + effects + English voices; `CinematicSounds.slk`, channel 16): no volume group reaches it (lowering SPELLS
  did nothing, found in game 2026-12-26). So each map gets `cine/silence.ogg` at that path and a copy of the track
  (`<work>/cine/`, extracted from CASC) as `FK_UA\mc\track_<cin>.ogg`, started by `FKMC_Start` with the
  Ukrainian lines: VO1 the track at full volume; VO2 the track at 35 % + each Ukrainian line at subtitle time + 1 s
  (C010 memories 1402–1414: + 0.3 s); VO3 no track (it holds the music too) + Ukrainian at + 0.15 s. Never over the
  previous Ukrainian line (queued). `onEnd` (also on skip) stops all of them.

**Voices** (ElevenLabs `eleven_v4`, table `voices_prologue.json`). The voice comes from the actor suffix of the sound
file (`...-GAREK.ogg`), not from the speaker name: the data has a few mislabeled speakers.
* Garek = Stanislav, Landen = Hector Surovy (chosen by the user from 5 candidates each).
* Uther = Did Vishchun, the voice of the mortar team (the first pick, Taras Boyko, sounded too young).
* The voice "Dmytro UA" is **blacklisted**. All guards (GUARD1-3, GUARDSMAN, PRISONERM, THRONEROOMGUARD) and the
  priests use the footman/soldier voice Taras Vovk.
* Prompts: the Ukrainian line with its face tags turned into ElevenLabs audio tags (`["Angry"]` → `[angry]`).

**Mix (VO2), user-approved values:**
* The original English line at **35 %** volume (was 15 %, then 25 %; raised at the user's request because the English
  was barely audible).
* The Ukrainian take starts **exactly 1.0 s** after the original: leading silence removed, then `adelay=1000`.
* Every Ukrainian take is brought to **−15 LUFS** first (`ua_gain`: volume + limiter). The raw ElevenLabs takes ranged
  from −34 to −13 LUFS (stdev 4.6 dB), so some lines sounded much louder than others. The game's English lines are
  steady at about −15 LUFS (stdev 0.8 dB). Result: the mixes sit at −15.3…−15.8 LUFS; the Ukrainian voice is about 9 dB
  above the English.
* Format: mono 44.1 kHz, Vorbis q4.
* Lines the game shipped without audio (subtitle only, e.g. HRE01-C020-010, the C030 outros) are mixed as Ukrainian
  alone, with the same 1 s offset.

**Ukrainian only (VO3):** same −15 LUFS gain, leading silence removed, 0.15 s lead-in.

**Sound length.** FK cinematics (`CinematicStudio.PlayDialog`) and `PlayDialogueFromSpeakerEx` wait for the
**hard-coded** `SetSoundDuration(ms)` of each sound, not for the file, and stop the previous line when the next one
starts. So every replaced sound gets `SetSoundDuration` = the new file's length. Otherwise a longer
Ukrainian line is cut off.

**Re-voicing a line.** Change the text → `voice_plan.py prologue` (without it `voice_tts.py prologue list` still
knows the old words and says "0 recordings to make") → generate in ElevenLabs → `voice_tts fetch` → `voice_mix` → build. `fetch`
matches generations by (voice, prompt). When a line is re-voiced with an identical prompt, pass only the new status
file (otherwise an old take may be matched).

**ElevenLabs connector notes:**
* Generations spend credits: never repeat a generation call to retry.
* Work through one flow: a list node (≤ 20 texts) → a TTS node per voice → run with `generations_count` 1 → poll.
  `creative_add_flow_node` with `connect_from` reports an output-schema error, but the node is created and wired.
* About 60 items queued in one run hit HTTP 429; flow-status `media` lists at most 40 entries per call.

**Review folder for the user:** `Desktop\FK_Prologue_VO_UA\NNN_ACTOR\` (33 actors). It still holds the mixes made
before the loudness normalization and the 35 % change.

## 5. Voice modes VO1 / VO2 / VO3 (confirmed in game)

`patch_voice.py`. HumanRE01 asks for the mode, the other maps read it from the cache `UA_FKVO.w3v`.

| Mode | Plays |
|---|---|
| VO1 [ТІЛЬКИ АНГЛ] | the original English (the game's own file, path untouched) |
| VO2 [АНГЛ + ШІ УКР] | the mix, `Sound\Dialogue\FK_UA\mix\<id>.ogg` inside the map |
| VO3 [ТІЛЬКИ УКР] | Ukrainian only, `Sound\Dialogue\FK_UA\uk\<id>.ogg` inside the map |

**How it works in the script.**
* Every voiced line gets three sound handles, each with its own `SetSoundDuration`. The original `CreateSound` block is
  kept for VO1; two copies with the new file path and length are added.
* Every use of a line reads its `gg_snd_` global at call time: the cinematics (`local VO_x = gg_snd_x or "path"`),
  `PlayDialogueFromSpeakerEx` and `TransmissionFromUnitWithNameBJ`. No table keeps the handles from init. So a mode
  switch just reassigns the globals (`FKVO_SetMode`), also in the middle of the mission.
* The Lua module `FKVO` is appended to `war3map.lua`. The mode is stored in its own game cache `UA_FKVO.w3v`
  (`StoreInteger` + `SaveGameCache`).

**Start of the mission.**
* The map's init trigger queues the intro (`QueuedTriggerAddBJ(gg_trg_Cinematic_01_Play_CS_Q, ...)` and the next 4).
  These lines are wrapped in `FKVO_Ask(...)`: the queue starts only after the choice. Any script error there starts
  the mission anyway and shows `FKVO: <error>` (never a hang).
* Step 1 dialog «РЕЖИМ ОЗВУЧЕННЯ»: «VO1 ТІЛЬКИ АНГЛ», «VO2 АНГЛ + ШІ УКР», «VO3 ТІЛЬКИ УКР» (keys 1-3).
* After a choice the sample line plays in that mode: Garek, HRE01-M015-020 «Я хочу битися за Лордерон. Хочу відчути
  азарт бою і славу перемоги.» (6 s). The dialog is hidden meanwhile, because an open dialog pauses the single-player
  game.
* Step 2 dialog «ОБРАНО АНГЛ + ШІ УКР»: «ПРОСЛУХАТИ ЯК ЗВУЧИТЬ», «ЗМІНИТИ НА VO1 [ТІЛЬКИ АНГЛ]», «ЗМІНИТИ НА VO3 [ТІЛЬКИ УКР]», «ГРАТИ З VO2 [АНГЛ
  + ШІ УКР]». Changing plays the sample again in the new mode.
* During the dialogs the screen is black, the HUD and minimap are hidden, the cursor is visible.

**Chat commands** (any case, spaces ignored):
* `VO` lists the modes, one per line, the current one marked «(зараз)»;
* `VO1` / `VO2` / `VO3` switch the mode, show «Активовано режим: …» with the list, and play the sample line in the new
  mode. Each command cuts the sample still playing (fast VO1 → VO2 → VO3 works). No sample during a cinematic.
* Typed while the start dialogs are open, they act like the buttons.

**Hint.** Queued after the last start trigger (`Palace_Start_Q`), 20 s, with the hint sound: «ПІДКАЗКА - Озвучення
можна змінити будь-коли, написавши в чат «VO1», «VO2» або «VO3»; «VO» - показати всі режими.» + the list.

**Traps found in game (all fixed):**
1. **A dialog is invisible in cinematic mode.** The map enters `CinematicModeBJ(true)` at init, so the first build
   showed nothing and the mission hung on the map view. CSW (WC2HumanAct1, trigger `CreateDialogChoice`) shows its
   start dialog outside cinematic mode with the interface hidden. Now: `CinematicModeBJ(false)` → `ShowInterface(false)`
   → black fade → dialog; after «Почати гру» cinematic mode is entered again.
2. **The whole minimap was revealed.** Entering cinematic mode turns fog and black mask off. The map itself turns them
   on again right after (`FogEnableOn`, `FogMaskEnableOn` in its init), so after the dialog they must be restored too
   (`FogEnable` / `FogMaskEnable` with the values saved before).
3. **No cursor on the black screen.** `ShowInterface(false)` also takes the cursor; `EnableUserControl(true)` brings it
   back (CSW does the same with `SetUserControlForceOn`).
4. **The sample never played after a chat command.** FK cinematics run on the map's own `CinematicStudio`. The map
   enters `CinematicModeBJ` once and never leaves it, so `bj_cineModeAlreadyIn` is true for the whole mission. "In a
   cinematic" is now `CinematicStudio.CurrentCinematic ~= nil or udg_IsInCinematic`.
5. **A command sometimes played nothing the first time.** A sound that never played before only loads on its first
   `StartSound`. The sample's three takes are now preloaded (`Preload`) and played muted once on the black screen.
   A stopped sound restarted in the same instant may not restart either, so the start waits 0.05 s.
6. Dialogs must not be created or shown at map initialization: everything starts from a 0.5 s timer.

**Tests outside the game.** The built script compiles with lupa (Lua inside Python). The FKVO module was run with
stub natives through the whole flow: dialogs, samples, mode change, chat commands, hint, cinematic check, preload.

## 6. Loading screens

* FK maps do not use the classic loading screen. The w3i field "campaign background" 101..105 makes the WebUI
  (`WebUI/glueManager.js`, CSS `CampaignBackground-N`) show a picture from
  `LoadingScreen/Campaign/rebirth/01_human/` (undead: `02_undead/`), with English place names drawn on it.
* Localized pictures go in the CSW way (`patch_loading.py`):
  * the w3i gets campaign background −1, loading screen number 64 and a model path
    `UI\Glues\LoadingScreen\FK_UA\<Map>LS.mdx`;
  * the model is a plane: `template_LS.mdx` (copied from CSW `WC2Human01LS.mdx`) with its one texture path (TEXS entry:
    int replaceable id + char[260] path + int flags) rewritten to `UI\Glues\LoadingScreen\FK_UA\<Map>.dds`;
  * the DDS is DXT1 1920x1080 with 11 mips (1 383 240 bytes, `tools/dds_bc1.py`), at campaign level, plain and under
    `_HD.w3mod\`.
* The game still draws the map's title, subtitle and story text over the picture.
* Pictures from the user (`Desktop\FK_Loading_Screens`, 1672x941, upscaled to 1920x1080): "01 02" → HumanRE01 and
  HumanRE02, "03I" → Interlude, "03" → HumanRE03, "04" → HumanRE04.
* For the artist: `Desktop\FK_Loading_Screens\clean\` (original pictures without labels), `numbered\` (the same with
  numbers), `places_UA.txt` (25 places with the canonical Ukrainian names). Open question: «Тирисфаль» (FK) or
  «Тірісфаль» (CSW).

## 7. Campaign menu background

The WebUI supports, for a custom campaign, a background picture (`campaignBgLoadingId`), a custom video
(`campaignBgVideo`, played from `campaign-background-video/<campaign file>`), a custom model (`campaignBgMDL`) or a
predefined backdrop (`campaignBgClassName`). `menu_video` in config.json is embedded as `UI\Glues\FK_UA\fk_human.webm` and
writes that path as the w3f custom backdrop. The file is the DLC's `Webms/fk_human.webm` (paladin with a sword)
re-encoded to VP9 profile 0 (1 374 927 bytes; the original is 10-bit profile 3, see CASC_EDITING.md). Without
it the backdrop is the DLC's 3D model `HumanRECampaign3D.mdx`.

## 7a. Campaign list picture

The custom campaign list shows `campaign-preview/<campaign file>` (WebUI `ImgDetails`). `preview` in config.json is embedded as
`UI\Glues\FK_UA_BannerSquare.tga` and its path goes into the w3f string after the backdrop path (the "minimap picture" of the World
Editor's campaign properties). 1024x1024, 32-bit uncompressed TGA, cut from the menu video.

## 8. Open

* The film sound after the last repair (2026-12-26): listen once in VO2 to the three model cinematics.
* Build of 2026-12-27, not seen in the game yet: the names and tooltips of the skills (section 2). If the hero panel shows something wrong or a map does
  not load, the build before it is in `FK_work/builds/previous/`.

Done on 2026-12-27: the prologue uses the names of the main campaign (Вурдалак, Чумоткач, Піснесвіт, наплічник, очко талантів, «до Вогнедолу»);
two lines were recorded again, `HRE02-C030-080-LANDEN` («хай йому біс», as the subtitle) and `HRE02I-M010-040-UTHER` («до Вогнедолу»).

## 9. The main (undead) campaign: 15 maps, jumps between zones

Everything about it is in [FK_MAIN.md](FK_MAIN.md): build, ways between the maps, the save scheme, the offline test, object texts, voices,
Blizzard's bugs, what players report, how to change texts and voices, what is still to be tested.
