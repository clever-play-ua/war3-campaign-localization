# Easy WC3 Localizations — prototype v0.1

Pure standard library (Tkinter). No `pip install` needed. Goal of v0.1: wire the real navigation and data flow and
try it out — not looks.

## Run
```
python 011_WC3_CAMPAIGN_EDITOR/app/easy_wc3_loc.py
```
Then **File → Open campaign (.w3n)…** and pick a campaign, or **File → Open RoA sample** (bundled/repo `index.json`).

## What works
- **Opens a real `.w3n` directly, on any OS, with no Warcraft III installed.** `tools/w3strings.py` parses the archive
  itself (WTS + object data + triggers) in a couple of seconds; the result is cached, so the same file reopens in a
  fraction of a second. A `build()`-style JSON (e.g. `CSW-RoA/site/index.json`) also opens directly.
- Left rail: **General info · Missions · Heroes · Units · Structures · Artifacts · Objects · Other** (with counts).
- **Missions** → middle column lists the missions by **file name only** (`WC2Human01.w3x`; cinematics are flagged
  `🎬 cinematic`); each expands into its sub-categories: **Storyline text · Quests · Factions · Buttons · Map objects ·
  Other · Loading screen** (with counts). A cinematic shows only Storyline text + Buttons.
- **Storyline text** opens the dialogue view (chronological, coloured speaker + line, grouped by fragment); **Quests**
  are grouped into cards (Title · Description · Requirement · messages). Dialog and quest groups start **collapsed** —
  click a group header (▾/▸) to open one, or use the collapse/expand-all control. "HINT & MESSAGES" starts expanded.
- The UI is **English**, and a **Noto Sans** font is bundled (`assets/NotoSans-Regular.ttf`) and registered for this
  process only (no system install, no admin) so every locale's glyphs render identically on Windows/macOS/Linux.
- **Loading screen** shows the chapter's loading **picture** (decoded from the campaign's `.dds` in-app — no Pillow)
  plus editable **Title / Subtitle** (campaign `.w3f` labels) and **Loading text** (map `war3map.w3i`). Image
  replacement + re-conversion to DDS is a later step.
- Picking a sub-category (or a home-category entity) → right column lists its strings: **English + an editable
  translation** field. Save to memory (Ctrl+Enter), then **File → Export translation (JSON)**.

## Layout — everything is self-contained in this folder
```
app/
  easy_wc3_loc.py          the Tkinter GUI (single file)
  build.py                 one-command PyInstaller build → dist/EasyWC3Localizations.exe
  README.md                this file
  assets/
    NotoSans-Regular.ttf   bundled UI font (registered per-process, no install)
  tools/                   self-contained copy of the parsers the app needs:
    w3strings.py  w3mpq.py  tod_html.py  csw_site.py
    site_tr.py    dialogue_page.py  fk_extract.py
  dist/
    EasyWC3Localizations.exe   the built standalone app
```
The app needs **nothing** from the rest of the repository: at runtime it adds `app/tools/` to `sys.path`
first (falling back to the repo-wide `../../tools/` only if present, e.g. during development). The icon/CASC/
Pillow code those parsers *can* use is imported lazily and is excluded from the build.

### Build the .exe
```
python build.py
```
Onefile, windowed; bundles `assets/` and `tools/`; excludes PIL/numpy/casc/fk_heroes. Result in `dist/`.

## The extractor (`tools/w3strings.py`)
Game-free. It reuses the repository's real parsers — the MPQ reader, the trigger/quest/story walker (`tod_html.Map`),
and the object-data reader (`csw_site.Objects`) — so parsing is not duplicated, and imports the icon code (PIL / the
game CASC) lazily, so nothing drags in Pillow or the game. It reproduces the same data model as `csw_site.build()`
(`{campaign, source, maps:[…], campaign_strings:{…}}`) with each string carrying its `place` + `detail` anchor.

Run it directly:
```
python tools/w3strings.py some_campaign.w3n [out.json]
```

## Known v0.1 limits (next steps)
- **Home entity split is approximate without the game.** Map-level categories (Storyline/Quests/Factions/Buttons)
  match the site almost exactly. But the campaign **Heroes/Units/Structures/Artifacts** split needs the game's SLK
  tables: in particular **Structures is currently empty** (buildings fall under Units unless the campaign itself set
  "Is a Building"). Fix planned: bake a tiny standard-flags table (isbldg / race / item class) into the app so the
  split is exact everywhere with no game. Used/unused reachability is also skipped for now.
- **No in-game icons/audio** — Tkinter (stdlib) can't render BLP/TGA unit icons; those arrive with the HTML/Tauri UI.
  (The loading-screen DDS *is* shown — it's DXT1, decoded to a small PPM in-app.)
- Edits are in memory; export to JSON only (no write-back into the archive yet).
- `.exe` bundling is handled by `build.py`, which ships the self-contained `app/tools/` package (`w3strings`,
  `tod_html`, `dialogue_page`, `csw_site`, `w3mpq`, `site_tr`, `fk_extract`) — rebuild before shipping.
