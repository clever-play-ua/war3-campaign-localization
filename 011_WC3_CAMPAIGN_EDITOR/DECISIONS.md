# Easy WC3 Localizations — locked decisions

Status: decisions taken in a `grill-me` session (design-tree interview), 2026-12-08. This complements
[`CONCEPT.md`](CONCEPT.md): it answers its "Open questions" section and sets the scope of a standalone app that opens an
arbitrary `.w3n`. Where `CONCEPT.md` frames the editor as a window onto this repository's data model, this document
locks the **standalone product** "Easy WC3 Localizations" (which is exactly the "second mode" from `CONCEPT.md` §43–45,
promoted to primary).

## What the product is (one line)

A cross-platform desktop app that lets **any non-technical user** open a Warcraft III campaign file, translate it into
any language, and save the translation back into the campaign file — as a separate version or as an added localization.

---

## Locked decisions

### 1. Engine and format
- Target: **Reforged custom campaigns** (`.w3n`, still an MPQ archive). Real cases: **CSW RoA** and **ToD**.
- **FK (Forsaken Kingdom) is excluded** — it's a separate case (Blizzard retail campaign, different loading path).

### 2. What we translate
- **`.wts` only** (`TRIGSTR` strings). Game object-data/resources are out of scope.
- This is correct because in CSW **all translatable text lives in `.wts`**, including unit/hero/building names (they sit
  in `GLOBAL.wts`). Strings are exactly what's meant to be changed.

### 3. Save model (crash-safe, "power-cut proof")
- Work on an **extracted copy**: open archive → pull out what's needed → work autonomously.
- On save: carefully repack everything → **run checks** → and only if everything is OK, **atomically replace** the old
  with the new.
- Never destroy the original by default (corrupting a gigabyte-sized `.w3n` is unacceptable).

### 4. User
- **Non-technical end player** ("Homer Simpson"): sees only text; how and with what the codes get inserted is none of
  their concern.

### 5. Implementation language
- **Python for now** — to avoid drowning and to excavate all the logic first.
- **Rust + Tauri is the later goal**, not now. (This refines `CONCEPT.md`'s lean toward Tauri: Python first.)

### 6. Two output modes (choice offered at save time, in plain words)
Workflow: **translate first**, then at save time offer the choice:
- **"Separate version that works on any localization"** → a separate standalone `.w3n` where the target language sits in
  the root `war3map.wts` (English replaced). Guaranteed to display for everyone.
- **"Add localization to the existing file"** → `_Locales\<locale>.w3mod\war3map.wts` inside the same `.w3n`. Warn
  honestly: **only players whose game client is set to that language will see it.** (For custom `.w3n`, `_Locales` is
  unreliable — so the first option is the safe default.)

### 7. Unit of work — no aggregation
- In a monstrous campaign a single combined list would drown the user.
- So: open campaign → **pick a specific `.wts`** to edit: **GLOBAL** or a specific level's `.wts`.
- (This deliberately overrides the "one combined list for the whole campaign" idea.)

### 8. Loading screens — both actions
- **Text**: replace / add text on the **standard** loading screen (`war3map.w3i` fields).
- **Image**: replace / add the loading-screen image (BLP/TGA; Reforged also DDS).
- Reuse the logic already in `tools/l10n.py` (`set_loading_text`, `loading_screen_files`).
- Full custom `LoadingScreen.mdx` is **out of scope** (that's modding, not localization).

### 9. JSON export/import — "unbreakable" for Homer
Two environments, one protection:
- **Inside the app**: a plain-text field + a live **"this is how it looks in the game"** preview + silent **code
  validation on save** (broken tags → block the save, show what's wrong).
- **External JSON** (translating in a neural net / notepad, no preview): **masking** of game codes (`|cAARRGGBB…|r`,
  `|n`, facial-animation tags) into simple placeholders + **hard validation on import**. Outside the app it's the
  user's responsibility, backed by masking and validation.
- JSON is the way to store everything as "small-volume soup"; Blizzard's FK files are the model of convenience (one file
  per language, identical ids, parallel structure).

### 10. Translation anchor — NOT the string number
- The **string number (`TRIGSTR_n`) is the worst key** (it gets renumbered when the map is re-saved in the World Editor;
  this caused a lot of pain). Never used as a key.
- **Trigger anchor** for trigger-driven text (story / dialogue / quests): read the triggers in `war3map.j`, see the text
  and which string the trigger references. This is the main focus.
- **Object-field anchor** for GLOBAL strings (units/heroes/buildings/artifacts/menu) that no trigger references: the
  anchor is the object field. Both are more stable than the raw number.

### 11. Sync — the core of the product (the biggest problem)
- Scenario: the developer takes a **new campaign version** → opens the program → clicks **"import localization into the
  new version"** → picks the old version **or** a JSON → "whoosh", magic.
- Mechanics: match by the **trigger/object anchor** (not by number). Classify every string of the new version:
  **unchanged / English changed / brand-new / removed**. Carry finished translations over automatically; touch only the
  changed and new ones.
- **Brand-new strings**: tell the user and offer: (a) translate with a neural net and insert now, or (b) wait for the
  developer's translation and release without them for now.

### 12. Machine translation — offline only, no built-in key
- No built-in API key.
- The app **exports a small JSON of just the new/untranslated strings**; the user runs it through any neural net
  themselves (offline, free, private) and imports it back.

### 13. Build and distribution
- **GitHub Actions matrix** (`windows-latest` / `macos-latest` / `ubuntu-latest`) + **PyInstaller `--onefile`** → a
  self-contained executable per OS; the user needs no Python.
- **macOS**: **no notarization for now** (the $99/year is deliberately deferred) — ship a "right-click → Open"
  instruction to get past Gatekeeper; add notarization if a Mac audience shows up.
- **Linux**: target the main desktop distros: **Ubuntu + Mint + Fedora**. (Mint is Ubuntu-based — covered by the same
  build; Fedora probably needs its own build or an AppImage; build on the oldest supported Ubuntu because of glibc.)

### 14. In-game icons next to each entry
- Next to each **character / ability / building**, show its **in-game icon**, exactly like on the site. This greatly
  eases the work — a visual anchor matters a lot.
- **Reuse the site's existing icon-finding logic** (`tools/dialogue_page.py` class `Icons`; `tools/csw_site.py`
  `icon_for` / `icon_of`). Finding the icon is **not obvious** — it is a cascade, not one lookup:

  **How an icon is found (resolution order):**
  1. **Object-data art field** of the entry → the icon path. Field per kind: `uico` (unit), `iico` (item), `aart`
     (ability), `fart`, `gar1` (upgrade). Take the first non-empty one; the value is a texture path.
  2. **Resolve that path to an actual image** across, in order: the **map** archive, the **campaign** archive, the loose
     files, then the game's **CASC**. For each source try the `_HD.w3mod\` variant and both `.dds` and `.blp`
     extensions. Style controls the prefix order: `de` = classic 256px art first (`_DE.w3mod:`), `hd` = Reforged art
     first (`_HD.w3mod:`).
  3. **Unit with no custom icon of its own** → fall back to the **standard icon** of the unit, or of its **base unit**
     (from `Units/UnitSkin.txt`, the `Art` / `Art:hd` fields).
  4. **Ability / item / destructable / upgrade with no icon** → the **base object's** standard icon.
  5. **Speaker portraits** are special: one speaker can talk through several units across different maps. Pick the
     **best** icon over all maps, scored: **custom hero icon > custom icon > standard hero icon > standard icon**.

- **Nothing found → use the question-mark icon.** The fallback is Blizzard's red "?" :
  `ReplaceableTextures\CommandButtons\BTNSelectHeroOn`. Always show something; never block the workflow on a missing
  icon. (Some icons are easy to extract, some hard, some don't exist at all — this is expected.)
- **Narration / story lines with no speaker** (story told without a speaker, e.g. *"Southshore, one month after the fall
  of Stormwind Keep."*) also use that same red "?" icon, labelled **"Narration"**.

### 15. Audio extraction and playback
- When the user works with a campaign file, **extract the audio** (as the site does) and let them **listen inline** —
  a per-line play button with duration, like the site's dialogue view (`0:04`, `0:05`…).
- This gives the translator the voice-over context while translating a line.

### 16. Working directory & I/O (refines §3)
- Extract into one folder under the OS **per-user app-data directory** (via `platformdirs` `user_data_dir` in Python;
  `app_data_dir()` in Tauri later). **Never** next to the campaign file (it may be on a flash drive, a read-only path,
  or a cloud-synced folder like OneDrive/Dropbox), and **never** in the system temp (`/tmp`, `%TEMP%`) — the OS
  auto-clears it, so a power cut would lose unsaved work, which breaks the §3 "power-cut proof" promise.
- **One folder holds everything** — no data/cache split (like CASC tools that unpack everything into a single folder):
  the extracted source + the editable translation model with unsaved/recovery state + extracted icons + extracted audio
  all live together.
- **Extract only what's needed**, then close the archive immediately: `war3map.wts` (all of them), `war3map.w3i`,
  `war3map.j` (triggers), and icons/audio on demand. Never unpack the whole ~1.1 GB archive.
- Keep a manifest with the original archive path + a **fingerprint (size + mtime + hash)** so a change made to the
  original underneath the app can be detected on save.
- **Atomic save**: build the new archive into a temp file **in the same directory as the target**, run the checks on it,
  then atomically rename (`os.replace`) over the target / onto the new language filename. The temp file must be on the
  same filesystem as the target (so the rename is atomic, not a cross-drive copy). Optionally keep a `.bak` until the
  user confirms.
- **Lifecycle**: keep the folder while unsaved edits exist (offer "resume unfinished session" on next launch); remove it
  on a clean close after a successful save.

---

## What this closes in `CONCEPT.md` "Open questions"
- #2 (data source: this repo's JSON only, or raw `.w3n` right away) → **open an arbitrary `.w3n` directly** — that is
  the product.
- #5 (Rust or Python for the first version) → **Python first**, Rust + Tauri later.
- Left for later (not decided in this interview): #1 (which layout to build first), #3 (whether the editor carries the
  reviewed flag and nicknames), #4 (interface language).

## v1 boundaries (from the decisions above)
Minimum of the first (Python) release: open `.w3n` → pick a `.wts` (GLOBAL/level) → export/import the protected JSON →
sync by the trigger/object anchor → save in the two output modes. Plus loading screens (text + image), in-game icons
next to entries, and audio extraction + inline playback. Packaging "for Homer" via GitHub Actions on three OSes.

## Grounding facts (from research; links are in the session history)
- Reforged `.w3n` is still MPQ (CASC applies only to the game's own data, not to custom maps).
- `_Locales\<locale>.w3mod\war3map.wts` is selected by the **client locale**; there is no in-game language picker, and
  for custom `.w3n` it is often not honored → hence "separate file" as the safe default.
- Writing MPQ from Rust is possible without a C dependency (`ceres-mpq`, `wow-mpq`); for the Python stage, writing is
  already done by `tools/w3mpq.py` / `tools/l10n.py`.
- Loading screen: standard (text in `war3map.w3i`) vs full custom (`LoadingScreen.mdx` + `FullScreen.blp`).
- Icons and audio: the site already has extraction logic to reuse; coverage is partial (some assets are hard or absent).
