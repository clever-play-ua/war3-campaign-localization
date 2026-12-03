# Editing Blizzard CASC archives (Warcraft III Reforged, StarCraft: Remastered)

How to put our own files (translations, videos, any asset) INTO the game archives so the game uses them, what
does not work and why, the exact formats, the tools, step-by-step recipes and a troubleshooting table.
Everything here was found and verified on 2026-12-03 on the user's installs (Warcraft III 3.0.1.24371, StarCraft:
Remastered 1.23.10.13515). Short version in `docs/KNOWLEDGE.md` 7.1.

## 1. Result in one table

| Method | Warcraft III Reforged | StarCraft: Remastered | Notes |
|---|---|---|---|
| In-place patch (`tools/casc_patch.py put`): new bytes into the old block | **No** | **No** | The game checks the block on read and repairs it silently (section 4). |
| Custom local build (`tools/casc_custom.py build`) | **Yes** (menu video shown) | **Yes** (UA string shown in Options) | New keys for every changed file, new build config. |
| ...after Battle.net starts | Reverted ("has started an update") | n/a in the offline copy (no Battle.net there) | Battle.net knows only the official build key. |
| Battle.net install, official build key kept, our config under its name (`--keep-build-key`) | not tried | **No** (2026-12-03) | The Agent checks the config file against its name (MD5) at Battle.net start AND at Play, and silently re-downloads it (875 bytes, no visible update). Writing it back after start does not help either. |
| Loose files (Allow Local Files) | Yes for maps, UI txt, unit strings, sounds | not tested | The way to ship a translation to other people. |
| Runtime file hook (samase / own loader) | n/a | samase64 **works**; own loader **stopped** | The game refuses code patches in memory (anti-tamper, `ReleaseAntiCheat` build); we do not bypass it. Full write-up: `StarCraft-Remastered-UA/loader/README.md`. |

So: for personal tests and for the offline SC:R copy, build a custom archive. For a translation other people install,
use loose files / separate maps (Warcraft) — never archive edits, Battle.net undoes them. A game started through
Battle.net cannot use a modified archive at all: everything hangs on the build config, the config is checked against
its MD5 name before every launch, and every block below it is checked against its key by the game (Merkle chain).

## 2. How the games find a file (the chain)

```
.build.info (text, install root)  --"Build Key"-->  Data/config/xx/yy/<build key>   (build config, text)
build config:
  Warcraft III: vfs-root / vfs-1..vfs-110 = TVFS tables (CKey EKey)        -> path -> EKey directly
  StarCraft:R : root = CKey of a plaintext "path|CKey" list                 -> path -> CKey
                encoding = CKey EKey of the ENCODING file                    -> CKey -> EKey
EKey (first 9 bytes) -> Data/data/<bucket><version>.idx -> (data file number, offset, size)
-> Data/data/data.NNN at offset: 30-byte block header + BLTE blob -> decoded content
```

* **CKey** = MD5 of the decoded content. **EKey** = MD5 of the BLTE header (the `BLTE` magic, header size and the
  chunk table, i.e. the first `header size` bytes); for a BLTE without a chunk table, MD5 of the whole blob.
  Verified: 40/40 random blocks of each install.
* Warcraft III resolves paths through **TVFS**; the plaintext `root` is present but NOT what the game uses
  (editing it changes nothing in game). StarCraft: Remastered has **no TVFS**: path -> plaintext root -> encoding.
* Every file referenced by its EKey must have a correct EKey (= MD5 of its BLTE header) and every BLTE chunk must
  match its MD5 in the chunk table; otherwise the game treats it as damaged (section 4).

## 3. Formats (exact)

### 3.1 `.build.info`
Pipe-separated table, first line = column names with types (`Build Key!HEX:16`). The row with `Active` = 1 is used.
Columns we touch: `Build Key` (MD5 of the build config file = its file name). Other columns (CDN Key, Install Key,
Version, Tags...) stay as they are.

### 3.2 Build config (`Data/config/<k[0:2]>/<k[2:4]>/<k>`)
Text, `key = value` lines. The file name is the MD5 of the file. Lines we rewrite:
* Warcraft III: `vfs-root`, `vfs-1`, `vfs-N` = `<CKey> <EKey>` and `vfs-…-size` = `<content size> <encoded size>`.
* StarCraft:R: `root = <CKey>`, `encoding = <CKey> <EKey>`, `encoding-size = <content size> <encoded size>`.
Everything else (install, download, size manifests, patch, build-name...) is copied unchanged; the game did not
complain that those manifests do not list our new keys.

### 3.3 TVFS container entry (Warcraft III)
34 bytes: `EKey[9] | encoded size u32 BE | ESpec index u8 | content size u32 BE | CKey[16]`. Example (main menu
video, in `vfs-2`): `ee4086d176b3074f67 00170d3c 0a 00170c5b 943299950cde0346713496166a7e04f6`. Paths are not stored
as plain text (path table fragments), so find the entry by its old `EKey[9] + encoded size`. A changed TVFS table is
itself referenced the same way by its parent (`vfs-2` is referenced by `vfs-root`, which `vfs-1` repeats): update
leaves first, then parents, up to `vfs-root` (`casc_custom.build` does it).

### 3.4 Plaintext root (StarCraft:R)
Lines `path|ckeyhex` (some installs add more `|` fields). Replace the CKey hex of the line: same length, nothing
else moves. 52 498 lines in SC:R 1.23.10.

### 3.5 ENCODING file (StarCraft:R; Warcraft III has one too but we did not need to touch it)
```
header 22 bytes: "EN", version 1, CKey len 16, EKey len 16, CKey page size KiB u16 BE, EKey page size KiB u16 BE,
                 CKey page count u32 BE, EKey page count u32 BE, 0, ESpec block size u32 BE
ESpec block:     NUL-separated strings (the ESpec of each EKey is an index into this list)
CKey page table: per page: first CKey[16] + MD5 of the page[16]
CKey pages:      entries: EKey count u8 | content size 40-bit BE | CKey[16] | EKey[16] * count; zero padding
EKey page table: per page: first EKey[16] + MD5 of the page[16]
EKey pages:      entries: EKey[16] | ESpec index u32 BE | encoded size 40-bit BE (25 bytes)
                 the LAST EKey page ends with a marker: 16 zero bytes, ffffffff, 5 zero bytes; then zeros
tail:            the ESpec of the encoding file itself (SC:R: b:{22=n,95=z,12896=n,1650688=n,8480=n,1085440=n,*=z})
```
SC:R 1.23.10: 403 CKey pages of 4 KiB with 107 entries (30 bytes free), 265 EKey pages packed FULL (163 x 25 bytes,
21 free) + the last with 59. Adding an entry therefore spills: the page that should hold the key gives its last
entries to the next page, and so on until a page has room (`casc_formats.Encoding._insert`); first key and MD5 of
every changed page are recomputed, the file length stays. The client finds keys by binary search over the page
tables (checked: all 43 091 old keys still found after an insert). `Encoding(...).to_bytes()` of an unchanged file
is byte-identical to the original.

### 3.6 BLTE and ESpec (packing) — the thing that broke the first SC:R build
BLTE: `"BLTE" | header size u32 BE | 0x0F | chunk count u24 BE | per chunk: encoded size u32 BE, decoded size u32 BE,
MD5[16] of the encoded chunk` then the chunks, each starting with a mode byte: `N` raw, `Z` zlib.
**Pack every block exactly by its ESpec**, the way Blizzard's encoder does (`casc_formats.blte_by_spec`):
* `b:64K*=z:6` — 64 KiB chunks, zlib level 6 (SC:R root and rez json files);
* `b:{22=n,95=z,12896=n,1650688=n,8480=n,1085440=n,*=z}` — the encoding file: one chunk per section (header, ESpec
  block, CKey table, CKey pages, EKey table, EKey pages, tail). The client reads the encoding section by section;
  a single-chunk encoding gave "bad game data" + `ngdp::tact_error (E_FAILURE)`.
`blte_by_spec` re-encodes Blizzard's own encoding, root and gluAll.json to their official EKeys (byte-identical), so
our blocks differ from Blizzard's only by content. The ESpec of a file = ESpec block string at the index stored in
its EKey page entry (`Encoding.espec_of(ekey)`); the encoding's own ESpec is its tail. (In Warcraft III the TVFS
build still packs new blocks as one chunk and that worked; switch it to `blte_by_spec` if it ever fails.)

### 3.7 Data file block header (30 bytes before each BLTE)
`EKey[9] reversed, left-padded with 7 zero bytes [16] | block size incl. header u32 LE | flags[2] |
ChecksumA u32 LE = hashlittle(first 22 bytes, 0x3D6BE971) | ChecksumB[4]`.
ChecksumB (CascLib): `v = ((archive << 30) | offset) + 30` (32 bits), `v ^= TABLE[v & 15]`, XOR of the first 26
header bytes folded into 4 bytes, `ChecksumB[j] = folded[(26+j)&3] ^ v_bytes[(26+j)&3]` (`casc_formats.TABLE`,
`block_header`). Only ~25 % of Blizzard's own blocks match it and some headers are garbage, so the game does not
check it; we write it correctly anyway.

### 3.8 Local index files (`Data/data/BBVVVVVVVV.idx`)
16 buckets `00..0f`; name = bucket (2 hex) + version (8 hex); the client uses the HIGHEST version per bucket and the
games/Battle.net write new versions (e.g. `0200000038.idx` -> `...39.idx`). V2 layout: guarded block
`size u32 LE | hash u32 LE | header` with hash = `hashlittle(header, 0)`; header: revision 7, bucket, 0, size bytes
4, offset bytes 5, key bytes 9, archive header size 30, max archive size...; then (16-byte aligned) the entries block
`size u32 | hash u32 | entries` with hash = chained `hashlittle2` over every 18-byte entry starting from (0, 0), the
high result; entry = `EKey[9] | (archive << 30 | offset) 40-bit BE | block size u32 LE`, sorted by key. The file
keeps its fixed length (WC3 196 608 bytes, SC:R 131 072) and is zero-padded. Bucket of a key:
`x = k[0]^...^k[8]; bucket = (x & 0xf) ^ (x >> 4)`; a few records (52 per file) sit in bucket+1 (cross references),
ignore. Our rebuild of all 16 files of both installs is byte-identical (`casc_formats.py verify`). Free room per file
on 2026-12-03: WC3 2 775+ entries, SC:R 4 520+ entries.

### 3.9 `shmem`
Free-space / version bookkeeping of the client. We only back it up and restore it; the client rewrites it itself.

## 4. How the games and Battle.net undo edits (observed)

* **Warcraft III, in-place patch:** on start the client noticed the changed block, downloaded the original from the
  CDN into free space of ANOTHER data file (data.006) and, on exit, wrote a new `.idx` version pointing there. The
  patched block was orphaned. Nothing visible in game.
* **StarCraft:R, in-place patch (also the offline copy, it has internet):** on start the client rewrote the original
  block into THE SAME place (data.004), touched shmem and one `.idx`. The unused twin file (gluAll.xml) stayed patched,
  which showed which file the game really reads.
* **Battle.net launcher with a custom build:** "Warcraft III has started an update": `.build.info` back to the
  official key, our config deleted, new `.idx` versions written; our extra data file stays (no index points to it).
  A backup taken before that is stale: do not restore it (its `.idx` are older versions).
* **Battle.net, SC:R, build key kept (`--keep-build-key`, 2026-12-03, `F:\Games\StarCraft`):** build OK, read back
  OK, `.build.info` untouched. Battle.net start (15:31:23): the Agent replaced `Data/config/86/47/<key>` with the
  official one (same 875 bytes, MD5 = name again); no "update" shown, `data.010`, `.idx` and `shmem` left as we wrote
  them, so the official chain was used and the game showed the original text. `reapply-config` while Battle.net was
  open (15:33:37) -> Play (15:33:55): replaced again, original text again. Conclusion: the Agent validates the config
  at start and at every Play. Nothing else was touched, so this attempt leaves only `data.010` + extra `.idx`
  records (harmless; `restore` with Battle.net closed removes them).
* The earlier belief "SC:R does not verify, in-place works" (2026-09) was wrong: that test patched a copy that was not
  the install being run.

## 5. Tools (repo `tools/`)

| Tool | What it does |
|---|---|
| `casc.py` | Reader: `.build.info` -> config -> idx -> encoding -> root; `get <path> <out>`, `list <substring>`; `Casc.build_key`. Works for both games (WC3 via plaintext root for listing; the game itself uses TVFS). |
| `casc_formats.py` | Write-side formats: `hashlittle/hashlittle2`, `block_header`, `bucket`, `parse_idx/build_idx/idx_entry`, `ekey_of`, `blte_by_spec`, `Encoding` (parse, `add`, `to_bytes`, `check`, `espec_of`). `python tools/casc_formats.py <install> verify` reproduces the install's own idx/EKeys; expected output: 16 idx OK, EKeys 40/40, "block headers 0-3/40" (ChecksumB, harmless) and therefore the final word MISMATCH — that line is about ChecksumB only. |
| `casc_custom.py` | **The working method.** `build "<path>=<file>" ... --backup <dir> [--dry]` and `restore --backup <dir>`. Picks TVFS mode (WC3) or root+encoding mode (SC:R) from the build config. Writes only: a NEW data file, `.idx` entries, a new config, `.build.info`. |
| `casc_patch.py` | In-place patch with byte-exact backup (`put`, `restore`, `show`; `--pad-webm`, `--pad-text`). Kept for history and for experiments; does NOT survive in either game. `restore` also handles a block the game moved. |

### 5.1 `casc_custom.py build` step by step (what the code does)
1. Reads the current build. Refuses if `<backup>/manifest.json` exists (a custom build is installed).
2. For each `<path>=<file>`: CKey = MD5(file), BLTE (SC:R: by the old file's ESpec; WC3: one chunk), EKey.
   * WC3: replaces the 34-byte TVFS entry; changed TVFS tables get new keys, leaves before parents, up to vfs-root.
   * SC:R: replaces the CKey hex in the root line; adds CKey/EKey entries to the encoding; new root (its ESpec),
     new encoding (its tail ESpec) with their entries.
3. All new blocks go into `data.<last+1>` with correct 30-byte headers.
4. Backup into `<backup>`: current `.idx` of every bucket, `shmem`, `.build.info`.
5. Adds one `.idx` record per new EKey (bucket by formula), rebuilds those `.idx` files (same length).
6. New build config (MD5 name), `.build.info` Build Key replaced, `manifest.json` written.
7. Reads every replaced path back through the new chain (by path, the game's way) and prints OK / MISMATCH.

`reapply-config --backup <dir>` (keep-build-key builds only): writes the saved `config_new` back over the
official config and reads the paths back. It was the test for "does the Agent check only at start" — it does not
(section 4); kept for future experiments.

### 5.2 `restore`
Copies back `.build.info`, the backed-up `.idx`, `shmem`; deletes `.idx` versions newer than the backed-up ones
(they contain our records); deletes the data file and config the build created; renames `manifest.json` to
`manifest.restored.<time>.json`. Do NOT restore after Battle.net already repaired the install (section 4).

## 6. Recipes

### 6.1 Ukrainian text into the offline StarCraft:R copy (done 2026-12-03, works)
Install: `F:\ЗАГРУЗКИ\starcraft_remastered_razor\StarCraft Remastered` (same build and archives as the Battle.net
install `F:\Games\StarCraft`; it differs only outside the archives: `x86_64\ClientSdk.dll` replaced, original kept
as `1911.dll`, own launcher, `language.changer.exe`. "IGR 2" and the white logo in the main-menu news panel come from
that DLL, not from game files; we do not edit it). Work folder: `F:\ЗАГРУЗКИ\starcraft_remastered_razor\ua_work`.
1. Find the string: UI texts of a language are in `locales/<lang>/Assets/rez/*.json` (the game reads the `.json`;
   the `.xml`/`.txt` twins are not used). Example key `bnet119_optionsPanel_game_language_description` in
   `locales/ruRU/Assets/rez/gluAll.json`. Search: decode every `locales/ruRU/...` text file and look for the phrase.
2. Extract with `python tools/casc.py <install> get "<path>" <file>`, edit (keep UTF-8 BOM and JSON valid; check
   with `json.loads(text.decode("utf-8-sig"))`), save in the work folder. The size may change.
3. Close the game. `python tools/casc_custom.py "<install>" build "<path>=<edited file>" --backup "<work>/casc_custom_backup" --dry`
   then the same without `--dry`. Several files: several `path=file` pairs in ONE build (each build replaces the
   config; to add files later, restore first, then build with all files together).
4. Start the game. The phrase is shown (verified: Options -> Game, under Language).
Current state: build key `1128e7278243d3ec0d9d049bd94bb335` (official `864772b9ff94f6d372aa4ee90ee2f8ab`), new
`data.011`, backup `ua_work\casc_custom_backup` (manifest present = build installed).

### 6.2 Replace a file in Warcraft III Reforged for a personal test (done, works offline)
1. Close Battle.net completely (tray -> Exit; no `Battle.net.exe`, no `Agent.exe`), disconnect the internet.
2. `python tools/casc_custom.py "F:/Games/Warcraft III" build "War3.w3mod:WebUI/Webms/mainmenu_fk.webm=<file>" --backup "F:/Games/Warcraft III/FK_work/casc_custom_backup"`.
3. Start `_retail_\x86_64\Warcraft III.exe` directly. Test.
4. Restore BEFORE opening Battle.net (`restore --backup ...`). If Battle.net was opened first, it has already put the
   official build back; then only delete the leftover data file (`data.052` was left on 2026-12-03) while Battle.net
   is closed.
Main-menu videos (WebUI/glueManager.js): ROC `Webms/mainmenu_1.webm`, TFT `mainmenu_tft.webm`, Forsaken Kingdom
`mainmenu_fk.webm`, SD variants `_sd`; campaign backgrounds `fk_human.webm`, `fk_undead.webm`, `roc_*`, `tft_*`.
Use VP9 profile 0 yuv420p WebM (the game's own are profile 0; `fk_human.webm` itself is profile 3 10-bit).

### 6.3 Before any write (checklist)
* Game closed (`tasklist | grep -i starcraft.exe` / `warcraft`); for WC3 also Battle.net and Agent closed.
* `python tools/casc_formats.py <install> verify`: 16 idx OK and EKeys 40/40.
* `--dry` first; read its list of changed tables/blocks.
* After the build: "read back ... OK" for every path; `verify` again shows 16 idx OK.

## 7. Troubleshooting

| Symptom | Cause | What to do |
|---|---|---|
| Edit "does nothing" | In-place patch healed by the client (section 4), or WC3 plaintext root edited instead of TVFS, or the twin file edited (`.xml` instead of `.json`), or another install launched | Use `casc_custom.py`. Check which install runs (`%TEMP%\BlizzardError\...\Report.txt` `<Process.Path>`, or the process path). |
| "StarCraft encountered bad game data that must be repaired" | A block not packed by its ESpec (first SC:R build: single-chunk encoding) or a wrong key | Press Close (not Repair), `restore`, read `%TEMP%\BlizzardError\<time>\Report.txt` (`ngdp::tact_error (E_FAILURE)`), check packing with `blte_by_spec` round trip. |
| "Warcraft III has started an update" | Battle.net saw the custom build key | Expected; it reverts everything except the extra data file. Restore before opening Battle.net next time. |
| `encoding page N is full` / `idx full` | Page/file without room | Encoding spills automatically now; idx files have thousands of free records. |
| Which file does the game read? | Twins (`.json`/`.xml`), locales | Patch both in place once: the one the game reverts is the one it reads. |
| What did the game write? | Self-heal | `ls -la --time-style=full-iso Data/data` (data.NNN, .idx, shmem times) after a start. |

## 8. Sources
CascLib by Ladislav Zezula (`CascIndexFiles.cpp`, `CascReadFile.cpp`, `CascOpenStorage.cpp`, raw files on GitHub) for
the idx guarded blocks and the block header checksums; Bob Jenkins' lookup3 for hashlittle/hashlittle2. wowdev.wiki
refuses automated fetches (403). Everything else was derived from and checked against the two installs.
