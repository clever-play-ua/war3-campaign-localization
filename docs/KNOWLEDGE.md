# Project knowledge base

Everything learned while localizing the LoreCraft Designs Warcraft III campaigns (Rise of the Alliance, Tides of
Darkness), written down so nothing depends on anyone's memory. Dates are 2026. Sections: 1 how to work fast,
2 file formats, 3 patching and building campaigns, 4 translation matching, 5 per-language facts, 6 known bugs and
traps, 7 side projects (CASC, StarCraft, BFME), 8 open work.

---------------------------------------------------------------------------------------------------------------

## 1. Fast path: build or rebuild a custom campaign

`python tools/l10n.py <command> <Campaign> [LANG]` (see FORMAT.md). Typical life of a new release:

1. Put the new English `.w3n` path into `<Campaign>/campaign.json` (`source_w3n`, `version`), run `extract`.
2. `index` keeps existing ids (hash match, then >= 90 % near match with the same `<AAAA,DataA1>` placeholders).
3. `check` lists new/stale/broken strings per language; translators edit `<LANG>/strings/...json` (`en` shown, fill `tr`).
4. `build <Campaign> <LANG>` writes `<LANG>/wts/<ver>/...wts` and the localized `.w3n` into `output_dir`.
   No World Editor resave is needed (see 3.2). Loading screens and other replaced files come from `lang.json`.
5. To bring an older translation to a new release: `import-wts <Campaign> <LANG> <translated wts dir> --ref-en <English wts
   dir of that old release>` (hash memory + near match; near matches are marked stale), or `import-db` for flat
   id->text databases. `pairs` stores exact English/translation pairs of an old release for later matching.

To add another campaign: copy a `campaign.json`, list `tasks` (task id <-> map file), set `title_block` and
`description_block` (the TRIGSTR numbers referenced by `war3campaign.w3f`: find them with `re.findall(rb"TRIGSTR_(\d+)", w3f)`).

Campaign files: ToD 2.01 EN `C:\Users\UserM\Desktop\CSW_Tides_Of_Darkness_2_01.w3n` (22 maps + test map), RoA 1.03 EN
`F:\ЗАГРУЗКИ\CSW_Rise_of_the_Alliance_1_03.w3n` (5 maps), ToD 2.0 EN `D:\Games\WarCraft\CSW_Tides_Of_Darkness.w3n`
(the English the Russian 2.0 translation was made from), translated releases: PL/RU ToD on the Desktop, RoA FR/KR/CZ old
builds in `F:\ЗАГРУЗКИ`. (2026-11-12: the ToD 2.01 file is no longer on the Desktop; 2.0 has the same dialogue text as the
2.01 wts in `CSW-ToD/source/2.01` for Act I and Chapter One.)

Dialogue pages (`tools/tod_html.py --maps WC2OrcAct1.w3x WC2Orc01.w3x` -> `CSW-ToD/dialogue/*.html`, shared renderer
`tools/dialogue_page.py`): ToD plays lines with `PlayDialogueFromSpeakerEx`/`PlayDialogueFromSpeakerTypeEx`; the subtitle of
each `gg_snd_*` comes from a "localization item" (`CreateItemLoc('IAL0')` -> `SetDialogueTextKey(snd,
BlzGetItemDescription(..))`), i.e. item `ides` = line, `utip` = speaker, both TRIGSTR in the map wts. conversation.json in
these maps has only sound files (no text/speaker ids). Story order = trigger queue walk with constant `if` flags: Act I sets
`udg_Bool_DebugRendMaimScene=true`, so the long Rend/Maim scene (Blackhands1/2, RendOut triggers, 16 voiced lines) is never
played; a short version plays at the end of the throne room. Custom hero icons (`BTNOrgrim`, `BTNRendBlackhand`, ...) are
not in the .w3n: they are loose files in `F:\Games\Warcraft III\_retail_\ReplaceableTextures\CommandButtons\` from the CSW
V2 asset pack (`_retail_\CSW\` holds its models; AllowLocalFiles). Varok has no icon of his own: he is a plain `Nbbc` (Chaos
Blademaster icon) with the Varok model in every map; the pack has `BTNSaurfang.dds`, which no unit references, so
`tod_html.py` maps him to it (`ICON_FIX`).
Quests tab (`--quests Wolves`, default all): quests come from `CreateQuestBJ(type, title, description, icon)` +
`set udg_X=GetLastCreatedQuestBJ()` and `CreateQuestItemBJ`; the triggers of a quest are its World Editor category,
read from `war3map.wtg` (subversion 7) without parsing ECAs: a trigger record is classifier u32 (8 GUI / 32 text), name,
description, then 6 u32 and the parent category id; a category record is 4, id, name. The category chosen is the one whose
triggers mention the quest variable or its requirement variables most (Chapter One: Main Quest - Landing / Fuel the Fire /
First Blood, Optional Quest - Wolves). Texts collected per trigger: dialogue, QuestMessageBJ (by type), leaderboard rows,
requirement/description changes, timers, quest log status.

## 2. File formats

### 2.1 `.wts` (string table)
```
STRING 3848
// Items: IL01 (WC2Human01Terenas01), Description (Description)
{
Guards, to me!….
}
```
* `\r\n` line endings are mandatory. A file with bare `\n` makes the game show **no** strings at all (not a partial
  failure). Rule used everywhere: read with newline normalization, process with `\n`, convert to `\r\n` only at the final
  write; verify with the first bytes `STRING 1\r\n{\r\n`. A UTF-8 BOM at the start is normal and must be preserved.
* `STRING` numbers are renumbered by World Editor on every save. Never trust a number across versions; match by text.
* The optional `//` comment names the object and field (`Units: hrtt (Elven Ranger), Ubertip (Tooltip - Extended)`,
  `Items: ...`, `Abilities: ...`, `Doodads:`, `Destructibles:`). Present in map wts, absent in the campaign-wide wts
  (`war3campaign.wts`, 3975-6628 blocks of standard unit/ability tooltips). Many strings have no comment at all.
* Tags inside text: `|cffRRGGBB ... |r` colours, `|n` newline (Korean official strings use a real newline instead),
  ability variables `<AUaW,DataA1>`, `<ADpE,DataD1,%>` (4-char ability code, field). A translation must keep the variables
  identical. Rank texts (`DataA1` vs `DataA2`) are the same sentence with a digit changed.
* Typical translator typos found: missing space after a comma, doubled `|r`, `MISE À JOURr` (missing `|`), trailing
  spaces, `Chaptitre`.
* Identical English text appears in several blocks (e.g. "High Elven Manor" x9). Every block must be filled, not only the first.
  Rare context-dependent duplicates (same English, different Polish in two blocks, no editor comment) are told apart by
  STRING number only (`variants` in the language entry).

### 2.2 `.w3n` campaign and `.w3x` map
Both are MPQ v0 archives. A campaign contains: `war3campaign.w3f` (campaign metadata + TRIGSTR references to
`war3campaign.wts`), `war3campaign.wts`, the maps as **embedded raw `.w3x` files**, campaign-level assets
(`_HD.w3mod\...`, `UI\Glues\...`, `replaceabletextures\...`), `(listfile)`, `(attributes)`.
Each map contains `war3map.wts`, `war3map.j` (JASS script; ToD oil-harvest messages are hard-coded strings in it),
`war3map.w3*` object data, models, textures.

### 2.3 Locales
Reforged resolves files for the client language from `_Locales\<loc>.w3mod\...` first (e.g. `_Locales\koKR.w3mod\war3map.wts`,
`_HD.w3mod\_Locales\zhCN.w3mod\UI\...`). So a campaign can carry several languages at once:
* Korean RoA (old): base `war3map.wts` English, `_Locales\koKR.w3mod\war3map.wts` Korean (same STRING numbers), Korean loading
  screens under `_HD.w3mod\_Locales\koKR.w3mod\UI\Glues\LoadingScreen\...`.
* French RoA, Russian/Polish ToD: translation written straight into the base wts (no locale split).
* RoA 1.03 and ToD ship a zhCN locale for loading screens; the Russian ToD file also contains `_Locales\zhCN.w3mod\war3campaign.wts`
  (175 KB), logos, banner and menu video: a Chinese localization exists inside it and has not been extracted yet.
Our builds replace the base files, which works for every client language unless a locale override of that language exists.

### 2.4 Loading screens (important, non-obvious)
* A map's loading screen is a tiny model `_HD.w3mod\UI\Glues\LoadingScreen\WC2Human\WC2Human01LS.mdx` that references a texture
  `UI\Glues\LoadingScreen\WC2Human\WC2Human01.dds` (no `_HD.w3mod` in the reference). The texture is **not** inside the map; the
  replacement goes at **campaign level** under `_HD.w3mod\UI\Glues\LoadingScreen\WC2Human\WC2HUMAN01.dds` (RoA: `WC2HUMAN01..04`,
  `WC2HUMANACT1`) or `UI\Glues\LoadingScreen\WC2ORC\WC2ORC01.dds`, `WC2ORCACT01`, `WC2ORCFINAL` (ToD, 22 files).
* Must be block-compressed DDS (DXT1 with mipmaps, 1 383 240 bytes, or DXT1 without mipmaps 1 036 928, or DXT5 2 073 728, all
  1920x1080). Pillow can read these but only writes uncompressed RGBA, which breaks in game: always supply real DXT files
  and check the header (`data[:4] == b"DDS "`, fourCC at offset 84).
* Other localizable textures: `replaceabletextures\cameramasks\CreditsLogo.dds`, `Lorecraftlogo.dds` (changed in the Polish ToD).

## 3. Patching and building campaigns without the Editor

### 3.1 Why StormLib injection "needed a resave" (solved 2026-11-06)
Not a checksum problem. The game opens embedded maps **in place** as nested MPQs, which only works if the map is stored raw
(block flags `0x80000000`). `SFileAddFileEx` zlib-compresses everything (`0x80000200`), so the map would not start until the
Editor rewrote it. Everything else (the per-file CRC32 in `(attributes)`) StormLib keeps correct.

### 3.2 `tools/w3mpq.py` writes archives exactly like World Editor
Verified byte-for-byte against a real Campaign Editor resave (SHA256 identical) and against a no-op rebuild of the original.
What the Editor save does:
* rewrites the whole archive: 32-byte v0 header, all block data back to back in block-table order, hash table, block table;
* embedded `.w3x/.w3m` stored raw; every other replaced file in 4096-byte sectors, each zlib **level 6**, a `0x02` mask byte
  per sector, stored raw when compression does not shrink it; encrypted/offset-keyed blocks are re-keyed when they move;
* hash table unchanged, `(listfile)` order kept, `(attributes)` = CRC32 of each block's uncompressed data (flags `0x1` only);
* `war3campaign.w3f` integer at offset 4 (save counter) is incremented.
Limits: only replaces files that already exist (cannot add). The Polish ToD adds 19 files (quest-dialog font, fixed models);
they are stored under `CSW-ToD/PL/assets/added/` and are not injected yet. Adding needs hash-table insertion + new blocks
(+ `(listfile)`/`(attributes)` entries).
Nested maps: `open_nested(campaign, "WC2Human01.w3x")` reads a map in place; to change a map, extract its bytes, rebuild it,
put the new bytes into the campaign replacement dict.

### 3.3 StormLib / storm.dll traps (legacy tooling, kept for reference)
* StormLib functions return C++ `bool` (1 byte). Declaring `wintypes.BOOL` reads register garbage, so failures looked like
  success (an `SFileExtractFile` "succeeded" without writing a file). Use `ctypes.c_bool`.
* `SFileFindFirstFile`/`FindNextFile` with a hand-written struct hung even on a 32-file archive; `SFileGetFileInfo(FileIndex)`
  failed with the enum value assumed. Read `(listfile)` instead, or parse the MPQ in Python (what `w3mpq.py` does).
* `SFileCompactArchive` after repeated injections avoids archive bloat; still not Editor-identical.
* Always rebuild from the clean English release, never inject on top of an already modified campaign.
* `SFileVerifyFile(..., 0x02)` (CRC) is a good independent check: result `0x10` = has CRC and OK.

### 3.4 Quick recipe used for every RoA language
extract English -> replace each map's `war3map.wts` (rebuild map) -> replace `war3campaign.wts` (+title/description) -> replace the
five loading-screen DDS at campaign level -> write campaign. 3-16 seconds, output ~1.1 GB (RoA) / 1.7 GB (ToD).
Campaign display name rule: `Rise of the Alliance <campaign ver> <LANG> <translation ver>` and file name
`CSW_Rise_of_the_Alliance_1_03_<LANG>_<ver>.w3n`; the translator credit line is appended to the description string.

## 4. Matching translations (the core method)

* hash = first 10 hex of `sha256(utf-8 text)` on `\n` text. Match by hash first.
* Near match: `difflib.SequenceMatcher` ratio >= 0.90 **and** identical placeholder multiset (`<AAAA,DataA1>`). Prefilter by
  length (+/-20 %) and `real_quick_ratio`/`quick_ratio` or it takes minutes. Near matches are stored with the old hash so they
  are flagged stale.
* Whitespace-insensitive match for carrying ids (trailing `  \n` differences are common in hint strings).
* Do not `strip()` English before hashing: short UI fragments (" Gold") differ only by spaces.
* Speaker names are their own STRING blocks (cinematic speaker labels). Take them from a name table (unit id -> name).
* Fill all blocks with the same hash (a bug in the first RoA scripts translated only the first of 7-9 identical blocks).
* Build resolution: same task first, then any task of the campaign (cross-map memory).
* **Row-shift corruption** (found in ES/PT `GLOBAL`, hero abilities of Uther, Turalyon, Derek Proudmoore, Wilhelm): spreadsheet
  import had shifted translations by several rows; symptom in game: literal `<AUaW,DataA1>` shown. Detect/repair by the
  placeholder signature `tuple(sorted(PH_RE.findall(text)))`: a translation belongs to the English key with the same
  signature. Ambiguous cases were left alone, never guessed. The French `database/frFR` from July had the same corruption.
* Rank translated but sibling rank not: the two English strings differ by one consistent digit substitution; apply the same to
  the translation (`digit_remap`).
* When two sources disagree, the real translated campaign beats the spreadsheet (spreadsheets lag behind editor fixes).
* Old releases: pair the English of that release with the translation by STRING number (numbering inside one release is
  identical), build a hash memory, then apply to the new release. Verify with placeholder equality per pair.
* `import-wts` from a campaign of another release without its English reference only works when numbering still aligns
  (checked by placeholder shape at the same number); prefer `--ref-en`.

## 5. Per-language facts

| Lang | Campaign file / version | Notes |
|---|---|---|
| PL | RoA 0.2 | credit Arkadiusz Grzanka - LitheDude (Discord lithelabs). Uther the Lightbringer = **Uther Światłodzierżca** everywhere (also bare "Uther"). Official quest UI terms in 5.1. |
| ES (esMX) | RoA 0.2 | credit SoyMante (Discord mante1880). |
| PT (ptBR) | RoA 0.2 | credit Hunk (Discord hunk6427). "Changelog 1.03" = "Registro de alterações 1.03". |
| CZ | RoA 0.1 | credit Anton Dragonpride (Discord adragonpride). Only the story was translated (GLOBAL 17 of 573). Loading screens came from the old 1.01 CZ campaign. |
| DE | RoA 0.1 | machine translation by Claude, "(GERMAN AI TRANSLATION V.0.1)". Terms from the German game install via CASC (5.2). |
| FR | RoA 1.01 | credit Thomas FARINA "Whirlwind" (Discord whirlwind0174). Developer's known issues: dialogue volume 10 % twice (audio, not text), typos from Sheets, "chapititre" in the menu (fixed to "Chapitre"), Danath chapter 4 line lacks "capitaine" (text edited to match audio), Khadgar "Yes ?" at chapter 3 start (block 761, translated here). |
| KR (koKR) | RoA 1.0 | credit 메저드 (Discord medjed_8181). Translation lives in the koKR locale of the old campaign. |
| UK (ukUA) | RoA 0.4 | credit "(Переклад українською CLEVER PLAY UA)". Title/file use **UK**, code ukUA. |
| RU | ToD 2.0 | from `CSW_Tides_Of_Darkness_RU_2_0.w3n`; exact pairs in `CSW-ToD/RU/pairs/2.00`. |
| PL | ToD 2.01 | complete translation + translated textures; translator name/version not recorded. |

Credit/title strings differ per language by design (`Traducción al español: ...`). Names with Discord links go on GitHub as
`Name (Discord: nick)` plus `https://discord.com/users/<id>`.

### 5.1 Official Polish quest UI (verified against a real Blizzard PL map)
MAIN QUEST = ZADANIE GŁÓWNE; ... COMPLETED = ZADANIE GŁÓWNE ZAKOŃCZONE SUKCESEM; MAIN QUEST FAILED = MISJA ZAKOŃCZONA
NIEPOWODZENIEM; MAIN QUEST UPDATE = ZADANIE GŁÓWNE – AKTUALIZACJA; OPTIONAL QUEST = ZADANIE DODATKOWE (+ ZAKOŃCZONE SUKCESEM);
HINT = WSKAZÓWKA; per-item markers "(wykonane)"/"(nieudane)". "Landing" = Lądowanie. ("SECRET DISCOVERED" = ODKRYTO SEKRET.)
German: HAUPTQUEST, OPTIONALE QUEST, TIPP, HINWEIS, ... ABGESCHLOSSEN/FEHLGESCHLAGEN/AKTUALISIERT; Prachtmeer (Proudmoore),
Bronzebart, Schwarzfelsklan, Silberne Hand, Uther der Lichtbringer; archaic Ihr/Euch.

### 5.2 Getting official terminology from a game install (CASC)
Reforged stores official campaigns as `Campaign/Reforged/ROC/*.w3x` and `TFT/*.w3x` in CASC; each map has the English
`war3map.wts` plus `_Locales\<loc>.w3mod\war3map.wts` for 13 languages with identical STRING numbers, so EN/xx pairs are exact.
Unit/ability strings: `War3.w3mod:_Locales/deDE.w3mod:Units/*.txt`. Reading CASC (no external tool; used for German):
* `Data/config/<2>/<2>/<hash>` build config -> `root`, `encoding` (ckey ekey), key from `.build.info` (column "Build Key").
* `Data/data/*.idx` (use the newest per bucket): header size, 18-byte entries = 9-byte key, 5-byte big-endian (archive<<30|offset),
  4-byte little-endian size. Blocks live in `data.NNN` with a 30-byte header before the BLTE blob.
* BLTE: `BLTE` + header size + chunk table; chunk modes `N` raw, `Z` zlib, `F` nested.
* `encoding` file (`EN` magic) maps content keys to encoded keys. Root for WC3 is a plaintext manifest
  `War3.w3mod:path|ckey_hex||` (21 MB). WC3 install: `F:\Games\Warcraft III` (build 3.0.1.24371, German text installed).

## 6. Traps and lessons

* Windows console is cp1251: printing Hangul/accents raises `UnicodeEncodeError`. Run `python -X utf8`, or write to a file.
* Backslash handling in quoting layers (shell heredocs, JSON written through tools) halves or eats `\`; write path-heavy JSON/
  Python through a file tool and prefer forward slashes in JSON.
* Don't generate DDS with Pillow (2.4). Verify DXT by header.
* Never inject into a campaign someone is testing/has open; build to another name.
* Archive rebuild writes a `.tmp` then replaces: if the target is open in the game the replace fails (`PermissionError`).
* Czech localization only covers the story; GLOBAL tooltips of CZ/DE remain English by design. Standard units/abilities can be
  taken from the official localization for languages that have one (DE, FR, ES, PL, PT, KO, RU...).
* Do not trust the first translation DB row numbers (`STRING NUMBER` column) except as a last resort after hash/fuzzy fail.
* Existing per-language GitHub repos (`CSW-RoA-XX`) are published snapshots; their scripts now call `tools/l10n.py`.

## 7. Side projects

### 7.1 CASC archive editing (StarCraft: Remastered, Warcraft III Reforged)
**Current method and all details: `docs/CASC_EDITING.md`.** In short: in-place patching never survives (both games
check blocks and self-heal); a custom local build (`tools/casc_custom.py`) works in both games; Battle.net reverts it.
History below.

#### 2026-09 in-place experiment (its conclusion was wrong, see 2026-12-03 below)
Goal: prove read -> decode BLTE -> edit -> re-encode -> write back at the same offset, without samase. CASC read path does not
re-verify content hashes; BLTE per-chunk checksums and the 30-byte block header checks are verified, so keep the new BLTE
blob within the old block size and leave the header, `.idx`, encoding and root untouched (new blob padded in place; BLTE
self-terminates by chunk accounting). Test: `locales\enUS\Assets\rez\RC3.json` copyright "1998" -> "3333" and `webui/dist/
CreditsPanel/CreditsPanel.js` credits. Battle.net Agent "Scan and Repair" would revert patches; ProductAgentService can rewrite
`.idx` versions (the user must stop services manually). **Root cause of "nothing shows"**: the patched copy
(`F:\ЗАГРУЗКИ\starcraft_remastered_razor\...`) was never the install Battle.net launches (`F:\Games\StarCraft`, found in
`C:\ProgramData\Battle.net\Setup\s1_2\Logs\battle.net-launcher-*.log`). Encoding format is documented on wowdev.wiki `/TACT`
(not `/Encoding`); the SC:R root is also a plaintext `path|ckey` list. Locale lookup must skip locales not installed.
Scripts (not in this repo): `casc_common.py`, `blte.py`, `encoding_file.py`, `casc_patch.py` in `sc_rem_test_inject`.
SC:R offline copy (2026-12-03): `F:\ЗАГРУЗКИ\starcraft_remastered_razor\StarCraft Remastered` has the SAME build as the
Battle.net install `F:\Games\StarCraft` (1.23.10.13515, build key 864772b9…, same CASC data, identical StarCraft.exe,
no TVFS); it differs only outside the archives: `x86_64\ClientSdk.dll` replaced (original kept as `1911.dll`), own
small `StarCraft Launcher.exe`, `language.changer.exe`, more locales. "IGR 2" and the white logo in the main-menu news
panel come from that replaced DLL, not from game files (not edited by us). Ukrainian test: `rez/gluAll.json` and
`gluAll.xml` of ruRU, key `bnet119_optionsPanel_game_language_description` -> "Для зміни мови потрібно перезапустити
гру." (78 bytes, same as the Russian), patched in place with `tools/casc_patch.py put … --pad-text` (JSON/XML keep their
size by whitespace); backup `F:\ЗАГРУЗКИ\starcraft_remastered_razor\ua_work\casc_backup`. **Result: SC:R 1.23.10 also
self-heals** (the 2026-09 "in-place works" conclusion was never checked on the install that ran): on start the game
rewrote the original gluAll.json block into the same place in data.004 (10:35, shmem and one .idx touched); the
unused gluAll.xml stayed patched (restored by us). The game reads `rez/gluAll.json`, not the .xml. SC:R has no TVFS:
path -> plaintext root -> encoding -> .idx, so a custom build there needs a new root AND a rebuilt encoding file.
`casc_custom.py build` picks this mode itself when the build config has no vfs-*. Encoding (`casc_formats.Encoding`,
round trip byte-identical, page MD5 + first key per page): CKey pages hold 107 entries (38 bytes with one EKey), EKey
pages are packed full (163 x 25 bytes), the last EKey page ends with a marker (16 zero bytes, ffffffff, 5 zero bytes);
an insert spills the last entries of each full page into the next, so pages from the insert point on change (file
length stays). First build (2026-12-03): ruRU gluAll.json with the Ukrainian phrase, new data.011 (root + encoding +
json, 4 MB), build key 864772b9… -> 20e8527255cc15a8…; backup/restore in `ua_work\casc_custom_backup`. **In game:
"StarCraft encountered bad game data that must be repaired"**, crash report `ngdp::tact_error (E_FAILURE)` in
`%TEMP%\BlizzardError\<time>\Report.txt` (restored). The encoding content itself was fine (all 43 091 keys found by
page-table binary search); difference to Blizzard: every block was ONE chunk, while Blizzard packs by each file's
ESpec — encoding by its own tail spec `b:{22=n,95=z,12896=n,1650688=n,8480=n,1085440=n,*=z}` (header, ESpec block,
page tables and pages as separate chunks: the client reads it section by section), root and rez json `b:64K*=z:6`.
`casc_formats.blte_by_spec` reproduces Blizzard's BLTE byte-exactly (re-encoded encoding/root/gluAll.json give their
official EKeys). Second build packs every block by its ESpec: build key -> 1128e727…; **verified in game by the user
(2026-12-03): the Ukrainian phrase is shown.** Full write-up with formats, tools, recipes and troubleshooting:
**`docs/CASC_EDITING.md`** (read it before any archive work).
Warcraft III Reforged (2026-12-03, user's own test install, game started without Battle.net): `tools/casc_patch.py`
does the same in this repo (`put` with a byte-exact backup of the block, `restore`, `show`). Content keeps the original
decompressed size: a shorter WebM gets an EBML Void element at the end (`--pad-webm`, stored as a zlib chunk so it costs
almost nothing). First test: `War3.w3mod:WebUI/Webms/mainmenu_fk.webm` (main menu background, 1 510 491 bytes,
data.049) replaced by `fk_human.webm` re-encoded to VP9 profile 0 yuv420p 1100 kbit/s (1 374 927 bytes; the original is
profile 0, `fk_human` itself is profile 3 10-bit, too big). Backup: `F:\Games\Warcraft III\FK_work\casc_backup\`;
undo: `python tools/casc_patch.py "F:/Games/Warcraft III" restore "F:/Games/Warcraft III/FK_work/casc_backup/War3.w3mod_WebUI_Webms_mainmenu_fk.webm.json"`
(or Battle.net Scan and Repair).
**Result: in-place CASC patching does NOT work in Reforged.** Unlike SC:R, the Reforged client checks a block when it
reads it: on the first start it saw the changed block, downloaded the original from Blizzard's CDN into free space of
another data file (data.006, 2 minutes after start), and on exit rewrote that .idx bucket (`0200000038.idx`) to point
there; the patched block in data.049 was simply orphaned (restored afterwards with `casc_patch.py restore`, which now
handles a moved file). This is why earlier archive edits "never showed": the game silently self-heals. Working around
it would mean new root/encoding/build config, which Battle.net replaces on the next start; not worth it.
**Custom local build (2026-12-03): `tools/casc_custom.py`** (formats checked against the install by
`tools/casc_formats.py verify`). Reforged resolves paths through **TVFS** (build config `vfs-root`, `vfs-1..vfs-110`), not
the plaintext root: a TVFS container entry = EKey(9) + encoded size(4 BE) + espec index(1) + content size(4 BE) +
CKey(16); `mainmenu_fk.webm` is in `vfs-2`, which `vfs-root`/`vfs-1` reference the same way. EKey = MD5 of the BLTE
chunk-table header (40/40). .idx: V2 guarded blocks, header = hashlittle(header, 0), entries = chained hashlittle2 over
18-byte records (rebuilt byte-identical, 16/16); bucket = xor of 9 key bytes, low ^ high nibble (832 records sit in
bucket+1: cross references, 52 per file). Block header: 9 key bytes reversed in 16, size, flags, hashlittle(22 bytes,
0x3D6BE971), then a checksum from (archive<<30|offset)+30 and a 16-entry table; the game does not check it (only
~25% of Blizzard's own blocks match it, some headers are garbage, as CascLib notes). The build puts new blocks into a
NEW data file (data.052), adds .idx entries, writes a new build config (named by its MD5) and changes `Build Key` in
`.build.info`; backup + restore in `FK_work\casc_custom_backup` (`restore --backup <dir>`). First build:
mainmenu_fk.webm = prequel video, build key dd5e630e… -> 19fec6b8…; **verified in game by the user: the main menu showed
the new video** (game started directly, without Battle.net). Starting Battle.net afterwards: it saw the unknown build
key, "started an update", put the official `.build.info`, deleted the custom config and wrote new .idx versions; only
the extra data.052 stayed (no .idx entry points to it any more; delete it while Battle.net is closed). So a custom
build lives until the next Battle.net start: fine for personal tests, not for a translation other people install.
After such a repair the backup is stale (its .idx are older versions): do not restore it.
Use loose files instead (Allow Local Files is on). The WebUI asks for `../webui/Webms/mainmenu_fk.webm` (glueManager.js:
`FK_MainMenu:"Webms/mainmenu_fk.webm"`, ROC `mainmenu_1.webm`, TFT `mainmenu_tft.webm`, SD variants `_sd`); test
2026-12-03: `_retail_\webui\Webms\mainmenu_fk.webm` and `_retail_\war3.w3mod\webui\webms\mainmenu_fk.webm` (VP9 profile 0,
no size limit), in-game result pending.

### 7.1a Forsaken Kingdom (Blizzard DLC, Reforged 3.0.1), verified 2026-11-12
* Maps live only in CASC: `War3.w3mod:Campaign/ForsakenKingdom/*.w3xd` (20 files). Read with `tools/casc.py` (own reader:
  `.build.info` -> build config -> encoding -> `.idx` -> BLTE; root is a plaintext `path|ckey` list).
* `.w3xd` = xorshift32 XOR + AES-256-CCM around a normal MPQ, bound to the account license. Decrypt with the community
  [w3xd-toolkit](https://github.com/mythic-p/w3xd-toolkit) (MIT; `python -m w3xd batch DIR -x`). Never publish the decrypted
  maps or the license. `tools/w3xd_pack.py` re-encrypts byte-identically, BUT the game rejects any modified `.w3xd`
  (one byte flipped in the MPQ `NGIS` signature or in the 20-byte trailer digest -> mission does not even start).
* Each map has `war3map.wts` (English) + `_Locales\<loc>.w3mod\war3map.wts` for deDE esES esMX frFR itIT koKR plPL ptBR ruRU
  zhCN zhTW, same STRING numbers. The game reads the one of the client's TEXT language (this install: text frFR, speech enUS,
  stored in `.product.db`), so always patch every locale file. Dialogue: `conversation.json` (speaker/text STRING ids, ogg path,
  ids like `HRE01-C010-020-GAREK`: C = cinematic, M = in-engine cutscene, T = gameplay transmission).
* Mission list: `War3.w3mod:UI/CampaignInfoDLC01.txt` (HumanRe: RE01, RE02, RE02Interlude, RE03, RE04; UndeadRe: RE01, RE02,
  RE03Interlude, RE03a; the `_0x` maps and RE03b are sub-maps loaded by the missions).
* **What works (Allow Local Files):** `_retail_\UI\CampaignInfoDLC01.txt` with a mission pointing to a local plain map, e.g.
  `CampaignUA/ForsakenKingdom/HumanRE01_ukUA.w3x`. A plain `.w3x` may not contain compiled Lua ("compiled lua bytecode module
  '%s' is not allowed for non-.w3xd maps" -> "map is unavailable or corrupted"), so `war3map.luac` is decompiled with unluac
  (`python -m luac53 decompile`, UNLUAC_JAR) to `war3map.lua` and the map is rebuilt with `tools/mpq_build.py` (HM3W header,
  fresh MPQ v1, no attributes/signature). Verified in game: HumanRE01 loads and shows the patched strings.
* **What does not work:** loose files next to the map (`_retail_\Campaign\...\HumanRE01.w3x\war3map.wts` or
  `_retail_\war3.w3mod\Campaign\...\HumanRE01.w3x\...`) are ignored for map strings. Loose files DO work for global assets
  (French fan dub puts audio in `_retail_\war3.w3mod\_locales\frfr.w3mod\sound\dialogue\`).
* **Hero and ability texts (names, titles, ability tooltips per level, buffs) are NOT in the maps.** They are game
  string files in CASC: `War3.w3mod:_Locales/<loc>.w3mod:Units/CampaignUnitStrings.txt` (`[Hctl]` Landen: `Name=Guard
  Captain` = title, `Propernames=Landen`, `Revivetip`, `Awakentip`, `Hotkey`) and `.../CampaignAbilityStrings.txt`
  (`[AHhs]`: `Name`, `Tip` and `UberTip` = one quoted value per level separated by commas, `Researchtip` with `%d`,
  `Researchubertip`, `Hotkey`; buffs `[BHic]`: `Bufftip`, `Buffubertip`). Which abilities a hero has:
  `Units/UnitAbilities.slk` `heroAbilList` (Hctl: AHhs Heroic Slash, AHen Apprehend, AHic Inspire Courage, AHct Raise the
  Banner; Hctr Garek: AHsw, AHbd, AHch, AHwc). Numbers for `<AHhs,DataA1>` / `<AHhs,DataB1,%>` (x100) / `<AHen,Dur1>`:
  `Units/AbilityData.slk`; its rows keep leftover BuffID/UnitID columns of the base ability beyond `levels` (AHct level 4:
  BOwd, osp3): ignore them. AHct's tooltip borrows numbers from Aaxr and Aasc and summons `hcta` "Lordaeron Banner".
  Prequel heroes the player controls: Landen `Hctl` (missions 1-2, then restored to a neutral player in Siege), Garek
  `Hctr` (all missions; Siege adds the shop ability Asud "Sell Units" via uabi), Ilastar `Hjsm` "Cleric" (joins in Siege,
  stored with Garek to the game cache for Vengeance; AHas, AHsf, AHmc, AHsl). Found from `CreateUnitsForPlayerN` /
  `Create_TheHero|TheCaptain|TheCleric` triggers / `StoreUnitBJ` in the Lua; maps do not override their hero abilities.
  Only installed languages have data in CASC (this copy: no itIT, zhCN, zhTW).
* **How these get translated in game (the working route, confirmed by the user 2026-11-12):** a loose file replaces the
  whole string file. The installed Ukrainian base-game localization (04.12.2025) uses
  `F:\Games\Warcraft III\_retail_\_Units\campaignabilitystrings.txt` and `campaignunitstrings.txt` (plus the other
  `*strings.txt` there, `_UI\` for UI). These files predate Forsaken Kingdom and have no `[Hctl]`/`[AHhs]`... sections, so
  a FK build must ADD the translated FK sections to these files (keep every existing section), not ship separate files.
* **Mission chaining (why "after victory the original English map starts").** `CampaignInfo*.txt` only drives the menu. The
  next mission is hard-coded in each map script: `SetNextLevelBJ("Campaign\\ForsakenKingdom\\HumanRE02.w3xd")` (17 calls in
  the 20 scripts, path case varies: `forsakenkingdom`, `undeadre03interlude`). Hubs build paths at run time:
  UndeadRE01 `udg_ZoneMapPath .. udg_ZoneMaps[i] .. udg_ZoneMapExt` (`"Campaign\\ForsakenKingdom\\"`, `".w3xd"`), UndeadRE02
  and its sub-maps `FK_TRANSITION_CONFIG.Save.MapDirectory .. MapName .. MapExtension`; both use `SaveAndChangeLevelBJ`
  with zone saves in `Blizzard\Zones` (`.w3z`). With the decompiled Lua these are plain strings and are rewritten to
  `CampaignUA\\ForsakenKingdom\\<Map>_ukUA.w3x` (`tools/fk_build.py`). The same applied to the earlier Ukrainian prologue
  test: its next-level path still pointed to the original map.
* **Carry-over of heroes/items/gold** is game cache, keyed by constant strings, not by file name: Human uses cache
  `udg_Cache_HumanRE = "HumanRE"` (`udg_Cache_CampaignName` in the Interlude), mission keys `"HumanRE01"`..`"HumanRE04"`,
  `StoreUnitBJ("Garek"/"Landen")` + `PlayerGold`/`PlayerLumber` at the end, `RestoreUnitLocFacingPointBJ` in the next map.
  Undead uses `"Campaigns.w3v"` (31 calls) + `FKTC.Save.GameCacheFile` and `GameCacheMissionKey`. Test builds rename the
  caches and the zone save folder with a prefix (`UA_TEST_HumanRE`, `UA_TEST_Campaigns.w3v`, `Blizzard\UA_TEST_Zones`) so they
  never mix with the original progress. Carry-over across our maps is not yet verified in game.
* Strings the scripts show come from the map WTS (`StringIdentity("TRIGSTR_1670")` etc.), so translating the WTS is enough
  for map text; menu names are `CAMP_*` in `_Locales\<loc>.w3mod:UI/FrameDef/GlobalStrings.fdf` (saved in `FK/enUS/GLOBAL`).
* Tools: `tools/fk_extract.py` (decrypted maps -> `FK/<locale>/<campaign>/<NN_Map_Title>/` wts + dialogue.json, conversation.json
  in enUS), `tools/fk_clean.py` (`dialogue_clean.json` = speaker/text/metadata for proofreading, all missions and languages;
  Blizzard's conversation.json order, which the user accepted; HumanRE01 has a story order worked out from its script:
  cinematics are queued by `Cinematic_NN_Play_CS_Q` triggers from gameplay events, T numbers are story order),
  `tools/fk_html.py` (one-file `dialogue.html` per mission for the website: same order, speaker icon + name + line;
  icon = conversation.json `speakerUnitID` -> map `uico` or `Units/UnitSkin.txt` `Art:hd`/`Art` -> `.dds` from CASC, embedded as
  WebP; `--icons de` (default) = `_DE` first, `--icons hd` = `_HD` first. `_DE` = classic-style icons redrawn at 256px
  (same picture as the 64px base), `_HD` = Reforged art; every FK speaker has a `_DE` icon; Landen/Garek/City Guard/
  cultists have no `_HD` at all (base 64px + `_DE` 256px of one picture); Uther and Arthas `_HD` == `_DE`; map-only units like `nvfa` need `--map-files` to find their base in war3map.w3u;
  Blizzard data bug: HumanRE01 `M030-010-LANDEN` has Uther's speakerNameId, so the game shows "Uther", the page shows Landen),
  `tools/fk_site.py` (one-page campaign site `FK/site/<campaign>_<locale>.html`: mission list, per mission Dialogue +
  Quests tabs, hash routes `#humanre01`, `#humanre01-quests`; plus `FK/site/<campaign>_<locale>.json` with every id for a
  future translation editor. Needs the decrypted maps (war3map.wtg/w3u) and decompiled Lua from the scratchpad. Story order
  for HumanRE02-04: transmissions by recording number (T010.. are in story order), cinematics anchored where the script
  queues them (`ANCHORS`: e.g. HRE02 C020 right after T420, M030 after T670; HRE03 M020 before T030, M030 after T280;
  HRE04 M030 after T640; HRE04 M020 = Ras cutscene that plays T130-T160 itself). Cinematics are defined in Lua as
  `CinematicStudio.CreateCinematic("C010", ...)` blocks that execute `gg_trg_Cinematic_<Name>_Setup_CS`, which maps names
  to codes. HRE04 has 9 lines in triggers named "... Q NOT USED" (appendix). Quests in the Lua: `CreateQuestBJ` +
  `udg_X = GetLastCreatedQuestBJ()`; categories "Main Quest - Homecoming" etc. via `dialogue_page.scan_wtg` (record-shape
  scan, no names needed). Quests are created again by checkpoint triggers (HRE02 "The Sewers" twice) and requirements are
  re-created after `QuestItemSetDescriptionBJ` reuses an item for a new goal: both are de-duplicated by text. The shared
  renderer and quest logic are in `tools/dialogue_page.py` (also used by `tod_html.py`). Main campaign
  (`--campaign 001_Forsaken_Kingdom`, CONFIG in fk_site): cinematics are anchored automatically (`auto_anchors`: the
  trigger queueing Cinematic_<X>_Q also queues transmissions; checked against the prequel's hand-made ANCHORS), the rest
  are estimated by number and marked ≈. Three quest systems: prequel = CreateQuestBJ with "TRIGSTR_n"; chapter 1 =
  CreateQuestBJ with string variables (`udg_MQSecondChanceTitle = StringIdentity("TRIGSTR_3693")`, descriptions built
  with `..`; `LuaMap.eval_var` replays the assignments); chapter 2 = Lua table `QI_QuestDataByMap` (entry N = N-th map of
  the chapter, texts `udg_QM_ExternalizedStrings[i]` filled through a counter that continues across the QM_Data_*
  functions); its progress runs inside the journal code, so chapter 2 quest cards show the quest log only. Every map of a
  chapter re-creates the chapter's quests; each quest is shown once (first map with texts). Playable heroes: Garek Ugrk
  (Ugr2 from chapter 2, same texts), Anya Uany, Leonid Hleo (no UnitSkin section; icon BTNLeonid by name).),
  Public site: https://war3-localizations.pages.dev (Cloudflare Pages project `war3-localizations`, same account as
  aor-uk-localization; login wall planned by the user). Since 2026-12-02 the whole deploy folder is assembled from the
  repo by `python tools/site_deploy.py <empty dir> [--deploy]` (layout in its docstring: `/` and `/fk/` = `site/`,
  `/prequel/` `/main/` = `FK/site/`, `/roa/` = `CSW-RoA/site/`, `/tod/` = `CSW-ToD/dialogue/WC2OrcAct1_WC2Orc01.html`).
  A Pages deploy replaces the whole site, so never deploy a partial folder. wrangler 3 (`npx --yes wrangler@3 pages
  deploy <dir> --project-name war3-localizations --branch main`), run from a folder WITHOUT wrangler.jsonc (new wrangler
  otherwise turns it into a Worker; the first try created a Worker `war3-localizations` on workers.dev). curl on this PC
  needs `--ssl-no-revoke`.
  FK pages since 2026-12-02 (`fk_site.py`, default on; `--no-extras` off): English voice line player next to each
  speaker (CASC `_Locales/enUS.w3mod:Sound/Dialogue/HumanRECamp|...` `<label>.ogg`, label = first ids part, e.g.
  `HRE02-C010-010-GAREK` / `A1M1-C020-040-SYLVANAS`; unit responses from `_Locales/enUS.w3mod:Units/`), MP3 like RoA in
  `FK/site/audio/<label prefix>/` (prequel 390 of 412 lines, main 939; pre-rendered cinematic lines have one mixed
  track per film, so no player). Translation switch + "2 col" from `tools/site_tr.py` (shared with csw_site): 11 Blizzard
  locales (CN DE ES FR IT KR MX PL PT=ptBR RU TW) from `FK/<loc>/.../war3map.wts` + UK from `dialogue_uk.json`, in
  `FK/site/l10n/<prequel|main>/<CODE>.json` (`<body data-l10n>`; localStorage keys `fk-lang`/`fk-cols`).
  Translations are shown without facial-animation tags (`FACE` cut, as in English; the game files keep them); speaker
  names map English -> translation by majority (HRE01 name 2903 "Uther" is the one Landen line, see 7.1b). Sticky top
  bar (`nav_html`, `FK_CSS`, `FK_NAV_JS`): All campaigns, Prequel | Main campaign, a select of overview + missions
  (grouped by chapter) + heroes, previous/next, theme Auto/Light/Dark (localStorage `theme`, set in <head> before
  paint). Gameplay scenes use the cinematic card frame.
  Languages on FK pages (2026-12-02, groundwork for the planned in-page editor like aor-uk-localization.pages.dev:
  edit without login, browser storage, JSON export with string ids): English and UK (`MAIN_LANG`) always shown, UK
  with "no UK translation yet" where missing; reference languages picked with check boxes in the top bar
  (`langs_html`, `FK_TR_JS`, localStorage `fk-extra`), order EN, picked (list order), UK. "2 col": EN + references
  left (reference rows carry the language badge instead of the portrait), UK right spanning them (`--span`).
  RoA keeps the one-language buttons of `site_tr.TR_JS`.
  Light theme (2026-12-02): translation rows, language bar, players, RoA faction panels and the RoA per-speaker colours
  (`site_tr.speaker_css`: darkened per hue to 4.5:1 on #fffaf0) were dark-page-only; `site_tr.LIGHT_RULES`.
  RoA section (2026-11-16): `/roa/` = `tools/csw_site.py` (from `F:\ЗАГРУЗКИ\CSW_Rise_of_the_Alliance.w3n`, 5 maps:
  Act I cinematic + Chapters One-Four; map wts comments are in Russian in this build) -> `CSW-RoA/site/index.html` +
  `index.json` (every string id of every wts with its place). Every string is claimed once: object data fields (campaign
  and map w3u/w3t/w3a/w3h/w3q/w3b/w3d incl. Skin, with levels) -> Heroes/Units/Structures (UnitBalance.slk isbldg)/
  Artifacts/Objects (ItemData.slk class PowerUp/Miscellaneous, destructables, doodads folded as editor-only) / Other
  (upgrades, buffs, abilities on no unit, w3f, unreferenced); script -> Fragments (dialogue via text items, captions),
  Quests (Text/Dialogues/Hints per quest + other messages + other script texts), Factions (SetPlayerName, // Force:),
  Buttons (dialogs, leaderboards, timers, multiboards); text item names (unam, e.g. WC2Human01Terenas01) are editor-only.
  Unused objects (2026-11-16): reachability from the maps (ids in war3map.j/.lua, every 4-byte window of
  war3mapUnits.doo / war3map.doo / war3map.w3i) closed over object fields + standard defaults (UnitAbilities.slk, ItemData
  abilList, AbilityData BuffID/EfctID/UnitID, *UnitFunc.txt Trains/Builds/Researches/Upgrade/Sellitems/Sellunits/Makeitems);
  map w3u/w3t copies are not usage. RoA: 1785 of 3207 campaign objects reachable (future-chapter heroes like Alleria,
  Deathwing, Gul'dan, Dark Portal are not); the rest is folded per tab as "Not used in any mission", strings place "unused".
  Enemy heroes' inventory items count (player can select the hero and read the tooltip), e.g. Doomsaw on Dal'Rend (WC2Human03).
  Heroes: one page per proper name (`#heroes/<slug>`, short link `/roa/heroes/<slug>/` stub), shared texts once.
  Level texts: per field, levels whose text is the same once the level number is replaced by `{L}` (in `<Id,DataX1>`,
  `<Id,Dur1>`, unit ids like `<hPH1,realHP>`, and "Level 1"; edge whitespace ignored) are shown as one row; JSON marks
  every member with `same_as` (first string id) and `template`. RoA: 465 level strings -> 160 texts. A translation of the
  template expands per level by replacing `{L}` (keep each string's own trailing whitespace).
  RoA only (`--enemy-races orc`, the default): the player is the Alliance, Horde units are only ever clicked to read the
  name, so a Horde unit (race from `urac` or UnitData.slk) shows as a name-only card; its tooltips and abilities are
  folded into "Not used" (strings place `unused`). Heroes and structures are not affected.
  Voice lines: dialogue sound `gg_snd_X` -> `CreateSound("Sound/Dialogue/<Map>/X.mp3")` in war3map.j; the file sits in
  the campaign archive (all 401 RoA lines are MP3). The site re-encodes them with ffmpeg to MP3 mono 24 kHz 48 kbit/s
  (`site/audio/<map>/<X>.mp3`, RoA: 403 files, ~17 MB, ~11 KB per line) and precomputes a 32-bar waveform; one shared
  `Audio()` plays them (click a bar to seek). MP3, not Ogg/Opus: plays on every browser incl. older iOS Safari.
  Structures show their researches (`ures`, else *UnitFunc.txt Researches) with every upgrade level.
  `tools/fk_heroes.py` (hero texts, see "Hero and ability texts" below; `FK/heroes/<unit>_<name>.json`, also shown in the
  site's Heroes section),
  `tools/fk_build.py` (decrypted maps + decompiled Lua -> `CampaignUA/ForsakenKingdom/<Map>_ukUA.w3x` + `UI/CampaignInfoDLC01.txt`,
  `--tag "UA TEST"` marks story strings in all 12 locales, `--cache-prefix UA_TEST_`, `--install <_retail_>`, `--uk` puts
  `FK/ukUA` translations in), `tools/fk_swap_wts.py` (rebuild built `_ukUA.w3x` with new wts, no decryption; 7.1b).
* **Ukrainian story subtitles (2026-12-02):** HumanRE01/02 dialogue + speaker names in
  `FK/ukUA/<campaign>/<NN_Map_Title>/dialogue_uk.json` (`{STRING id: {en, uk, kind}}`, facial tags `["Angry" ...]` kept).
  `fk_build.py --uk` writes them into all 12 wts; `--tag` then only marks maps without a translation. HumanRE02 ptBR lacks
  9 Rivendare strings (2693..2783), they are appended. **conversation.json is incomplete** (HRE01 misses Terenas
  "What are you doing, my son?" 3389, Arthas 3387, T490 Necromancer, Fudge; HRE02 T620 Rivendare): the full list of
  subtitle strings is every `SetDialogueTextKey`/`SetDialogueSpeakerNameKey` "TRIGSTR_n" in the map Lua. Speaker of HRE01 2902 fixed to Landen (STRING 2903). The repo
  `FK/<loc>/.../war3map.wts` are byte-identical to the decrypted originals, so a rebuild can take an installed `_ukUA.w3x`
  (decompiled Lua already patched) and swap only the wts when the decryption toolkit cannot be run.
* Decompiled scripts: 20 files, 0.4-5.2 MB each; unluac output has no error markers, a few `goto` (UndeadRE01: 29). A full
  playthrough of the decompiled scripts is not verified yet (2026-11-12: Human 1 loads and shows the patched strings).

### 7.1b Forsaken Kingdom Ukrainian test build: principle, current state, how to repeat (2026-12-02)

**Principle (why we never re-encrypt).** The game refuses any modified `.w3xd` (signature + trailer digest), so Blizzard's
encrypted maps stay untouched in CASC. We decrypt once only to READ them, then ship a separate copy of each map:
* plain `.w3x` in `_retail_\CampaignUA\ForsakenKingdom\<Map>_ukUA.w3x`, needs `Allow Local Files` (`_retail_\AllowLocalFiles.reg`);
* `war3map.luac` decompiled to `war3map.lua` (compiled Lua is allowed only inside `.w3xd`);
* every `war3map.wts` (English + 11 `_Locales`) carries the Ukrainian text, so the client text language does not matter;
* next-level paths in the Lua point to our copies (otherwise victory starts Blizzard's English map);
* test cache names `UA_TEST_HumanRE` / `UA_TEST_Campaigns.w3v` / `Blizzard\UA_TEST_Zones` keep test progress apart;
* `_retail_\UI\CampaignInfoDLC01.txt` (menu) points the missions to our copies.
Decrypted maps, decompiled Lua and built maps are license-bound: never commit or publish them.

**State on 2026-12-02 (game build 3.0.1.24371, unchanged since 2026-11-06).**
* Installed: `HumanRE01_ukUA.w3x`, `HumanRE02_ukUA.w3x` with Ukrainian story subtitles (all 198 / 204 dialogue text and
  speaker keys of the scripts, checked in all 12 wts); `HumanRE02Interlude`, `HumanRE03`, `HumanRE04` = 2026-11-12 test
  build, English with `[UA TEST in xxXX]` on story strings. Undead missions still point to Blizzard's `.w3xd`.
  These five still had the unluac item-drop mistake (7.1c); replaced on 2026-12-02 evening by the Route A build from
  `FK_work\build\` (item drops fixed). Same day: HumanRE01/02 quest texts translated (`kind: "quest"` in
  `dialogue_uk.json`: titles, descriptions, requirements, every quest message; HRE01 48, HRE02 36 strings) and
  installed; checked in all 12 wts. Quest style follows RoA/ToD UK: ГОЛОВНЕ/ДОДАТКОВЕ ЗАВДАННЯ, ОНОВЛЕНО, ЗАВЕРШЕНО,
  ПРОВАЛЕНО, "(Завершено)", goals as plural imperatives, "X має вижити"; terms as in the subtitles (стоки,
  шестерні, ворота/лебідка, сектанти, поганище, матка виводку, ліч). Colour codes, line breaks and leading spaces of
  each string must equal the English (the HRE02 cogwheel counter is two strings around a number: "…шестерні (" + n +
  " з 3 здобуто)").
* Chain and cache checked in the built Lua: HumanRE01 end stores Garek, Landen, PlayerGold, PlayerLumber, VillagersSaved
  in cache `UA_TEST_HumanRE`, mission key `HumanRE01`, then `SetNextLevelBJ("CampaignUA\\ForsakenKingdom\\HumanRE02_ukUA.w3x")`;
  HumanRE02 restores Garek/Landen/gold from key `HumanRE01`, stores under `HumanRE02`, next = `HumanRE02Interlude_ukUA.w3x`.
  No `UA_TEST_*` cache existed before the test (the cache only appears after a mission is won). Starting mission 2 from
  the menu without winning mission 1 has no carried-over heroes. In-game playthrough 1 -> 2: pending (user test).
* Not translated yet: quests, hints, unit/item names in the maps, map titles (`CAMP_*` menu names are in GlobalStrings.fdf),
  hero/ability texts (`_retail_\_Units\*strings.txt`, see above).
* Translation source of truth: `FK/ukUA/000_The_Last_Days_of_Lordaeron/0N_<Map>_<Title>/dialogue_uk.json`.
  Terms follow the installed Ukrainian base-game localization and RoA UK: Лордерон, Нортренд, Стратгольм, Андорал, Плеть,
  Культ проклятих, Утер Світлоносець, Король-Ліч, гуль, поганище, вартові (City Guard = Міський вартовий), сектанти,
  барон Рівендер, Бандаріон.

**Backups (outside the repo).** `F:\Games\Warcraft III\FK_local_maps_backup\2026-11-12_tagged\` = the five 2026-11-12
`_ukUA.w3x` (decompiled + patched Lua, tagged strings) + the menu file. These are valid sources for route B below, and so
is any later installed `_ukUA.w3x` once copied out of the game folder. The scratchpad copies (decrypted `.files`, Lua,
unluac, w3xd-toolkit) were wiped by cleanup between sessions; do not rely on the scratchpad.

**Route A: fresh, from CASC (needed after a game patch).**
1. `python tools/casc.py "F:/Games/Warcraft III" get "War3.w3mod:Campaign/ForsakenKingdom/HumanRE01.w3xd" <dir>/HumanRE01.w3xd`
   (or loop in Python with `casc.Casc(...).get`, as done 2026-12-02 for the five human maps).
2. Decrypt: `git clone https://github.com/mythic-p/w3xd-toolkit`, then `python -m w3xd batch <dir> -x` -> `<Map>.files/`.
   With `python -I` the module is not found from the cwd; run it via `runpy` with the clone on `sys.path`.
3. Decompile: unluac needs Java + `scripts/get-unluac.ps1` (or `UNLUAC_JAR`), then
   `python -m luac53 decompile <Map>.files/war3map.luac -o <lua_dir>/<Map>.lua`.
4. If the game patched: re-run `tools/fk_extract.py` so `FK/<locale>/...` wts match the new maps, and check that every
   STRING id in `dialogue_uk.json` still has the same English (`en` field).
5. `python tools/fk_build.py <dir> <lua_dir> <out> --uk --tag "UA TEST" --cache-prefix UA_TEST_ --install "F:/Games/Warcraft III/_retail_"`
   (default `--maps` = the 5 human maps; build all of them so the chain and the cache work).
NOTE: since 2026-12-02 Claude Code's auto-mode permission classifier refuses step 2 (running the decryption) even with the
user's consent in chat. Either the user runs steps 2-3 or adds a permission rule; everything after that Claude can do.

**Route B: new strings only, no decryption (used 2026-12-02).** The repo `FK/<loc>/.../war3map.wts` are byte-identical
to Blizzard's originals, and the Lua in a built map is already patched, so only the wts need replacing:
`python tools/fk_swap_wts.py "F:/Games/Warcraft III/FK_local_maps_backup/2026-11-12_tagged" --install "F:/Games/Warcraft III/_retail_"`
(`--maps` default HumanRE01 HumanRE02; only maps with a `dialogue_uk.json`; `--out <dir>` to build without installing).
Deterministic: the 2026-12-02 result equals the installed maps byte for byte. Do not use the game folder as the source
(it is overwritten).

**Checks before handing a build to the user.**
* Every `SetDialogueTextKey` / `SetDialogueSpeakerNameKey` "TRIGSTR_n" of the map Lua has a Ukrainian text in all 12 wts.
  `conversation.json` / `dialogue_clean.json` are NOT complete (5 lines were missed this way, incl. Terenas "my son").
* Facial tags `["Angry" ...]...[/"Angry"]` survive (in `dialogue_uk.json` they are written in full).
* `SetNextLevelBJ` and `udg_Cache_HumanRE` in the built Lua (local path, `UA_TEST_` prefix).
* The game must be fully closed: a running Warcraft III locks the `.w3x` (PermissionError on write). Ask the user to
  restart the game fully before each test.

### 7.1c Forsaken Kingdom: durable work folder and checks of the decompiled Lua (2026-12-02)

**Work folder (never in the scratchpad again):** `F:\Games\Warcraft III\FK_work\` (outside `_retail_`, outside the repo;
license-bound). Layout in its `README.txt`: `w3xd\` 20 encrypted maps from CASC, `api\` common.j + Blizzard.j,
`tools\` w3xd-toolkit clone (commit 428148b) + `run_mod.py` + `mutation_test.py`, `prepare.ps1`. The user runs
`prepare.ps1` (decrypt + extract, download unluac.jar from SourceForge, decompile all, copy original `war3map.luac` to
`luac\`), because the auto-mode classifier refuses decryption and running a downloaded jar. No JDK on this PC (JRE 1.8
only), so unluac comes as a ready jar, not built from source. Note: Blizzard's Lua build has 4-byte integers (int32)
and 4-byte numbers (float32); everything else is stock Lua 5.3. Since 2026-12-27 `prepare.py` does this (only maps that are not done, several at
once); `prepare.ps1` starts it on a PC without Python. Details: FK_MAIN_REFERENCE.md section 2.2.

**`tools/fk/check_lua.py` (needs `pip install lupa`, Lua 5.3 inside Python):**
* Level 2 `structure`: own Lua 5.3 bytecode parser (any header widths; Blizzard 4/4 converted to stock 8/8 by `to_stock`).
  The decompiled source is compiled again and compared with the original function by function in source order:
  params, vararg, upvalue count + names, nested function count, constant set (float32/int32 normalized) = hard errors;
  plus a register-free instruction stream (`tokens`: opcodes, EQ/LT/LE and TEST flags, constants, call arg counts;
  MOVE/JMP/LOADNIL dropped) = "instructions equal in N/M functions" with the worst differing functions listed.
* Level 3 `diff`: original (stock-converted bytecode) and decompiled source run in two Lua states with every common.j
  native and Blizzard.j function as a recording stub (deterministic returns from seed + trace position + name; handles
  are proxies with ids; JASS constants with literal values are real). Steps: chunk, config(), main(), MarkGameStarted()
  (the maps' init library hooks it; the game calls it from a timer, without this step most triggers never exist), then
  every function passed to a native (trigger actions/conditions, timers, ForGroup...), once each, in order of first
  appearance, incl. ones registered by callbacks; 20000 native calls per step. GC is stopped during a run (Lua 5.3
  closure cache is cleared by GC, which made function identity timing-dependent). Traces must be identical.
* `selftest` (source vs its own bytecode): HumanRE01 3236 functions / 22652 structure checks / 1270 callbacks / ~24000
  trace lines per seed, all equal. Coverage HumanRE01: 597 of 607 TriggerAddAction calls run.
* Mutation test (`FK_work\tools\mutation_test.py`, HumanRE02Interlude): the run catches dropped calls 8/8, changed
  constants 7/8, swapped calls 6/8, but flipped conditions only 1-3/8 (branches depend on library state, not on natives);
  the instruction stream catches flipped `==`, `and`/`or`, `<`/`<=` 20/20 each. So: hard structure errors or trace
  differences = real problems; instruction differences = places to read by hand (unluac may write equivalent code
  differently; how often is measured on the real data).
* Commands: `python tools/fk/check_lua.py all <luac_dir> <lua_dir> --api <FK_work/api> --seeds 5 --report <json>`;
  `--fix` checks the source after `patch_paths.fix_decompiler`, i.e. what the build ships.

**Result on the real data (2026-12-02, all 20 maps, unluac latest from SourceForge, ~60 000 functions).**
* Raw unluac output: 396 hard errors, all ONE pattern, in the World Editor item-drop functions
  (`ItemTable…_DropItems`, `Unit…_DropItems`) of 18 maps. Original:
  `if canDrop and GetChangingUnit() ~= nil then canDrop = (GetChangingUnitPrevOwner() == Player(PLAYER_NEUTRAL_AGGRESSIVE)) end`;
  unluac writes `if GetChangingUnit() ~= nil then canDrop = canDrop and false end`. In game: a creep that changes owner
  (possession, charm) would not drop its items. Every other function was instruction-identical.
* Fix: `fix_decompiler` in `tools/fk/patch_paths.py` (exact regex; applied first in `patch_lua`, counted as `decompiler_fix_item_drop`).
  With `--fix`: 0 structure errors, instructions equal in all functions of all 20 maps; traces EQUAL in 92 of 100 runs.
* The 8 remaining trace differences (UndeadRE01_04, UndeadRE02, UndeadRE02_01) are harness noise: Blizzard's original
  bytecode run against ITSELF differs in the same steps (order of `pairs()` depends on Lua's per-state random string
  hash seed). Not a decompiler problem.
* Route A rebuild of the 5 human maps from these data = the previously installed maps except exactly the item-drop lines
  (all wts, paths, cache names, menu file byte-identical), so the 2026-11-12 Lua was the same unluac output.

### 7.1d Forsaken Kingdom as one custom campaign file with Ukrainian voice-over (2026-12-20)

The prologue (5 maps) as `FK_Last_Days_of_Lordaeron_UK_0_2.w3n` in `Documents\Warcraft III\Campaigns`: no game file
replaced (also meant for Mac). Contains Ukrainian text, AI voice-over (закадровий переклад) for all 311 voiced lines,
localized loading screens, the FK menu video, and in HumanRE01 a voice mode choice (VO1 English / VO2 voice-over / VO3
Ukrainian only, chat commands `VO`, `VO1`..`VO3`), confirmed in game. Tools: [tools/fk/](../tools/fk/README.md).
Everything (rebuild command, voices, mix values, Lua traps of dialogs in cinematic mode) is in
[FK_W3N.md](FK_W3N.md).

### 7.1e Forsaken Kingdom, main campaign (15 maps) as `FK_UA.w3n` (2026-12-27)

Text, voices (938 lines, three modes), item and hero texts as object data, jumps between the maps of an act with a save scheme of our own,
offline test of the jumps. Not yet played in the game. Everything is in [FK_MAIN.md](FK_MAIN.md) and
[FK_MAIN_REFERENCE.md](FK_MAIN_REFERENCE.md), the tools in [tools/fk/](../tools/fk/README.md). Useful beyond this campaign:

* **Texts from the game's string files can be overridden by a map**: write them into the "original" table of `war3mapSkin.w3a/.w3h/.w3u/.w3t`
  as `TRIGSTR_n` (`tools/fk/patch_objects.py`). No file in the player's game folder is needed, unlike the loose files of 7.1b.
* **Zone saves of a custom campaign**: `Documents\Warcraft III\BattleNet\<id>\Campaigns\Custom\<campaign>\CustomSaves\<campaign>\…`; the player's
  own saves lie two folders higher. Every new build of a `.w3n` makes the old saves unloadable (checksum of the map).
* **`tools/fk/simulate.py`** runs real map scripts offline, with saves, loads, caches and faults of the disk.
* **`tools/fk/compare.py`, `script_diff.py`** compare two versions of a map by meaning: string numbers read as texts, the renumbered helper functions
  of the World Editor put back into their place. Of use for any map after an update.

### 7.2 BFME1 Ukrainian localization (separate repo)
Community patch 2.22 at `F:\BFME1`. CSF/font/subtitle files can only come from `lang\english.big`; patch archives
`_patchNNN.big` can override `data\...` paths only. `.big` headers: base archives `BIG4`, patches `BIGF`; a wrong header makes the
engine ignore the archive silently. The subtitle ini path is case-sensitive: `Data\English\Movies\<Name>.ini`; otherwise
`INI::load` crashes once `HasSubtitles = Yes`. A full base-game reinstall resets `lang\english.big` to stock. Font:
`albertusmt_ua.otf` under the registered name "Albertus MT". Release tip: verify the packaged paths actually exist
(`locales/1.06/lang/FR/englishaudio.big`).

### 7.3 Retired web tool (history)
The first system (June-July 2026) was a static GitHub Pages tool (index/update/build html + vanilla JS) with JSON databases
`{meta, strings: {id: {hash, string_number, type, unit, source, wts_source}}}`, `manifest.json`, timestamps in file names.
It was replaced by `tools/l10n.py`; its data is in `archive/`.

## 8. Open work

* Inject files that a translation adds (Polish ToD quest dialog font and fixed models) in `w3mpq.py`.
* Import ToD global strings for non-Polish languages (old CSV/JSON in `archive/tod-prototype`).
* Extract the Chinese localization found inside the Russian ToD file.
* Translator names/versions for PL ToD and the other ToD languages; RU ToD campaign build (RU-only changed files: `war3campaign.w3f`,
  2.0 skin files).
* ES/PT/UK/FR: a few tooltips whose placeholders differ from English (`check` shows them).
* FORMAT.md known limits; consider promoting `variants` handling to context ids.
* Forsaken Kingdom UA (7.1b): user playthrough HumanRE01 -> HumanRE02 (subtitles, carry-over); then quests/hints of
  missions 1-2, missions 3-5, menu names (`CAMP_*`), hero/ability texts, undead campaign; a release build without the
  `UA_TEST_` cache prefix.
* Forsaken Kingdom `.w3n` (7.1d): voice modes in missions 2-5, text fixes, see FK_W3N.md section 8.

## Italian (IT) for RoA (2026-11-17)

* Official names: Warcraft III Reforged itIT strings (CASC `War3.w3mod:_Locales/itIT.w3mod:*`; the locale must be
  downloaded in Battle.net first, until then the files are listed but unreadable) paired with enUS by section/key give
  ~18.5k EN/IT pairs; names missing there come from it.wowhead.com (wowhead MCP: search in English, then open the page
  with `/it/` in the URL). Glossary with the source of every form: `CSW-RoA/IT/glossary.json`.
* Work file per mission: `CSW-RoA/IT/work/<task>_tr.json` (STRING number -> Italian, speaker names by English text).
  `tools/l10n_pack.py CSW-RoA IT WC2Human01 A01_M01` writes `IT/strings/{story,quests,other}` (canonical ids by hash),
  `IT/review/<task>_IT.json` (site order, EN next to IT) and checks colour codes / line breaks / placeholders, quest
  integrity (every objective line of a quest message equals one of the quest's objectives, title line = quest title)
  and glossary forms. Chapter One: 184 strings + 79 speaker names, 0 problems.
* Heroes / units / structures / artifacts / Chapter One map objects (2026-11-18): scope = every text the French
  translation covers on those site tabs + FR-translated `strings/global` ids the site hides (menu chapter names, unused
  artifacts); Horde heroes (faction section + Orgrim, Gul'dan, Zul'jin, Eitrigg, Nekros, Deathwing, Garona, Rend)
  name and rank only, their abilities stay English. Work file `IT/work/global_tr.json` {English hash: Italian};
  `tools/l10n_pack.py CSW-RoA IT --global` writes every `IT/strings/global/**` file (empty tr where untranslated) and
  merges map-file hits into `IT/strings/<group>/`, then runs the same checks. 1042 texts, 0 problems; `l10n.py check`:
  global 525/570 (rest = Horde abilities), 0 stale, 0 broken tags. `IT/lang.json`: version 0.1, no loading screens.
* Act I cinematic (A01_CNMC1): `IT/work/A01_CNMC1_tr.json`, 80 dialogue lines + 16 speakers + captions, act title and
  visible objects; pack it with `l10n_pack.py CSW-RoA IT WC2HumanAct1 A01_CNMC1` BEFORE `--global` (the mission pack
  rewrites its other/ file, the global pack merges into it). Dialog buttons (Skip Everything ...) are map strings, now in
  global_tr.json.
* Chapters 2-4 (2026-11-18): `IT/work/A01_M0{2,3,4}_tr.json`, dialogue + quests + visible map texts; the Italian
  quest texts are made consistent where the English is not (one quest title, objectives word for word, no stray
  periods). Order: every mission pack first, `--global` last. `l10n.py check`: story 414/414, quests 436/436.
  Canonical names checked in Reforged pairs first, then it.wowhead.com (Riva del Sud, Mulino di Tarren, Genn
  Mantogrigio, Zuluhed l'Esausto, Teron Malacarne, L'assedio di Dalaran); own choices are marked "choice" in the glossary.

## Polish RoA: reuse of the Polish ToD (2026-11-18)

* The Polish ToD (native translator) shares much object data with RoA: 1387 RoA texts had an exact English match
  (hash) there and were copied verbatim into `CSW-RoA/PL/work/global_tr.json`; 1 rejected (ToD dropped a `|n`).
* Polish Reforged (CASC `_Locales/plPL.w3mod`, pairs like the Italian ones) added only ~12 visible texts, and its style
  differs from ToD (`Budowa X` / `Szkolenie X`, capitalised names vs ToD `Zbuduj X` / `Wyszkol X`, lowercase). The
  existing Polish RoA follows ToD, so ToD wins; Reforged is only a reference for terms ToD lacks.
* The other ~620 visible texts were translated in ToD style: `X — [|cffffcc00poziom N|r]`,
  `Naucz się X(gen.) — [|cffffcc00poziom %d|r]`, `Ożywienie X`, `Wyszkol X`, `Działa przez N sek.`,
  `Atakuje jednostki naziemne.`, ToD names (Rwij/Szarp Czarnoręki, Zgładziciel, Krwawy Bies, Zguba Trolli).
  Left English on purpose: internal Dummy*/Marker names and map file ids, credits name lists and links.
* `l10n_pack.py --global` keeps translations already present in `<LANG>/strings/global` (the work file only fills
  gaps); glossary checks run only for languages in `GLOSSARIES` (IT). `l10n.py check CSW-RoA PL`: story 414/414,
  quests 436/436, global 570/570.
* Workflow `.github/workflows/build-roa-pl.yml` -> clever-play-ua/CSW-RoA-PL@RoA_PL_LATEST, release title
  "CSW: RoA 1.03 PL 1.01" (set on every run), file name from `PL/lang.json` (CSW_Rise_of_the_Alliance_1_03_PL_1_03.w3n).

## RoC_TFT reference database (2026-11-18)

* `RoC_TFT/<lang>.json`: English Warcraft III strings (Reforged enUS from CASC) next to one translation, keyed by the
  same `sha256(English)[:10]` hash as the campaign string files; each entry has `en`, `tr`, `refs` (string file|id|field,
  fdf|key, map#STRING) and `variants`. Built and searched with `tools/war3_ref.py` (`build <lang> --folder|--casc`,
  `search <lang> <text>`). Format in `RoC_TFT/README.md`.
* `cz.json`: from "Warcraft III Reforged čeština 0.9" (F:\ЗАГРУЗКИ), 18,051 texts (12,207 unit/ability refs,
  4,186 UI, 13,305 campaign map lines). The package keeps most names in English (Uther Lightbringer, Arthas,
  Lordaeron); level lines are `X - [|cffffcc00N. úroveň|r]`, learn lines `Naučit se X(acc.) - [|cffffcc00%d. úroveň|r]`.
  Prologue03-05 have no Reforged English counterpart. One known package error: "Increases the armor of all friendly
  units in an area..." carries the text of a heal/mana item.
* Czech RoA 0.2: Chapter One quest block realigned (same -3 shift as ES/PT), 137 texts taken from the package
  (exact, same text with other ability codes, level lines) in `CSW-RoA/CZ/work/global_tr.json`.

## Loading screen text from the map instead of the picture (2026-11-19, tested in game)

* RoA prints its loading screen text into the DDS pictures; the maps' w3i loading screen text/title/subtitle are empty.
  Reforged draws those w3i fields over a custom loading screen model too (tested on WC2HumanAct1): **title = small line
  on top, subtitle = large line**, text = body at the right; the field order in w3i is text, title, subtitle.
* w3i layout up to these fields (`tools/w3i_ls.py`): version, saves, editor, 4 x game version, 4 strings, 8 floats,
  4 ints, w, h, flags, char ground type, **int campaign background (-1), int loading screen number (64)**, model path,
  then text, title, subtitle (sequential format, longer strings are fine).
* Build: `<LANG>/loading_screens.json` {map: {title, subtitle, text, _en}} -> `l10n.py build` appends three STRINGs to
  that map's wts and sets the w3i fields (`loading_screen_files`). Clean pictures (no text) in
  `CSW-RoA/assets/loading_screens_clean/` (PNG source + DDS from `tools/dds_bc1.py`: DXT1, full mips, same size as the
  originals), wired per language in `lang.json` campaign_files (`../assets/loading_screens_clean/X.dds`).
* All five clean pictures exist (Act I + Chapters 1-4). IT 0.2 and DE use them with `loading_screens.json` texts
  translated from the OCR English (IT terms: Riva del Sud, Mulino di Tarren, Alture di Colletorto, Consiglio Violaceo,
  Martelfato; DE terms as the DE campaign: Süderstade, Tarrens Mühle, Vorgebirge des Hügellands, Violetter Rat,
  Schicksalshammer, Trollbann). The map pictures keep their English place labels (part of the art).
