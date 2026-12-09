# Campaign translation editor: concept

Status: concept and layout mockups only, no code yet (2026-12-07). Started in the BFME repository next to Easy CSF Editor
(a `.csf` / `.str` / `.big` editor for BFME) and moved here so Warcraft and BFME work stay apart.

## Goal

A desktop program for translating Warcraft III custom campaigns, as comfortable as a good text editor:

* the user always sees **which campaign** (and file), **which task** (map) and **which string** is open;
* **no tabs**: switching campaign / task / string is done with lists, a tree or breadcrumbs that stay in view;
* the text is shown the way the game shows it (`|cffRRGGBB … |r` colours, `|n` line breaks), so a translator sees
  broken tags at once;
* nothing typed is ever lost (unsaved work survives closing and a power cut, as in Easy CSF Editor 0.5).

## What the program works on

The structure of the game files: a campaign `.w3n` is an MPQ archive that contains the maps (`.w3x`, embedded raw) and
`war3campaign.wts`; every map contains its own `war3map.wts` (see `docs/KNOWLEDGE.md` 2.1 and 2.2).

In this repository the translation does **not** live in `.wts`. The source of truth is the data model of `FORMAT.md`,
and the editor should be a window onto it, not a second system:

| Editor concept | In this repository |
|---|---|
| campaign (the open "file") | `<Campaign>/campaign.json` + one language `<Campaign>/<LANG>/` (e.g. `CSW-RoA` + `UK`) |
| task (mission) | an entry of `tasks` in `campaign.json`: `A01_M03` = `WC2Human03.w3x`; `GLOBAL` = `war3campaign.wts` |
| groups inside a task | `strings/story` (VO in scene order, with `speaker`), `strings/quests` (objectives, hints, messages, screen texts), `strings/global` (heroes, units, buildings, artifacts, menu), `strings/other` (editor names, standard tooltips, not for review) |
| string | an id such as `RoA_A01_M03_VO_S011_002` with `en`, `hash`, `type`, `speaker`; the translation file has `tr` and the `hash` it was made for |
| status | no `tr` = not translated; `hash` differs from canonical = **stale** (English changed); reviewed / not reviewed (the flag the site editor already exports, `tools/site_editor.py`) |
| save | write `tr` + `hash` into `<LANG>/strings/...json`, keeping key order and formatting |
| check, build | `tools/l10n.py check` / `build` (call them, or port the same rules) |

Consequences for the design:

* the mockups label strings `STRING 33`; in the real program the main label is the id
  (`RoA_A01_M03_VO_S011_002`), the STRING number is secondary (it changes on every World Editor save);
* a fourth status is needed besides done / draft / not translated: **stale** (the English changed since the translation);
* `story` files are in scene order with speakers, so the "script" view (variant 5) fits them naturally;
* `other/` is hidden by default (not for review) and reachable through search or a filter;
* `variants` (one English text translated differently in two places) must be visible and editable.

A second mode can come later: open any `.w3n` / `.w3x` directly (like Easy CSF Editor opens a `.big`), list the maps,
edit `war3map.wts` and write the archive back the way `tools/w3mpq.py` does. Useful for campaigns that are not in this
repository; not the first step.

## Rules the editor must keep (from `docs/KNOWLEDGE.md`)

* `.wts` written with `\r\n` only; a file with bare `\n` makes the game show no strings at all; keep the UTF-8 BOM.
* Placeholders `<AUaW,DataA1>` must stay identical; colour tags must be balanced (`check` already reports both). The
  editor should show the problem while typing, not only at build time.
* Never trust STRING numbers across versions; match by text hash.
* The same English text in several blocks: every block gets the translation (the hash model already does this).

## Layout mockups

`KONCEPTY/` holds ten layouts as static HTML with the same invented campaign ("Тіні Півночі", 7 maps, a fake
`war3map.wts`) so they differ only in layout. All use the dark theme of Easy CSF Editor (Sublime / Monokai colours).
`KONCEPTY/index.html` shows all screenshots on one page; `python KONCEPTY/shoot.py` remakes the screenshots with headless
Edge (no window appears).

| # | Layout | How "where am I" is shown | Strong side | Weak side |
|---|---|---|---|---|
| 1 | Three columns: tasks · strings · editor | context band on top: campaign, path, task in large gold letters, campaign progress | familiar, everything visible | three columns get narrow on small screens |
| 2 | One tree: campaign › maps › groups › strings; large editor | breadcrumbs above the editor, open branch in the tree | one place to navigate | deep tree is long to scroll |
| 3 | Campaign path on top (tasks as points on a line, like the mission screen) | the current task is the large highlighted point | very clear campaign overview | takes ~190 px of height |
| 4 | Full-width table, narrow rail of maps; editing inside the table row | header with task title and `map › war3map.wts` | fast for many short strings | long texts make rows tall |
| 5 | Script: lines read like a play (speaker, English, translation), checks + glossary on the right | serif task title, task list on the left | best for dialogue (`story`) | weak for tooltips and object names |
| 6 | Editor docked at the bottom, full width (like an IDE console) | one breadcrumb line | wide fields for long texts | list area is short |
| 7 | Focus: one string large, queue of untranslated strings | three pickers "Campaign › Task › String" with drop-down lists, Ctrl+P | no distraction, fast translating | little overview (second screenshot: task list open) |
| 8 | Finder columns: campaign › map groups › strings › editor | path of segments on top | every step is visible | many columns, little room for text |
| 9 | Campaign dashboard: campaign card with total progress, chapters, collapsible groups, inspector with previews | the large campaign card | good overview + work in one screen | busy |
| 10 | Search and filters across the whole campaign (maps, status, type) | every result says which task it is from | terminology work, consistency | not a reading order |

### Recommendation (to decide)

A hybrid: the base of **1** (or **9** with the campaign card) + the **script view of 5** as a second way to show the
strings of a `story` task + the **campaign-wide search of 10** as its own window (Ctrl+Shift+F) + the **breadcrumbs of 2**
above the editor + optionally the **focus mode of 7** for long translation sessions. Every variant keeps the "As in the
game" preview (cinematic subtitle, quest log, tooltip) and the visible but dimmed `|c…|r` / `|n` codes in the
translation field.

## Technology (lessons from Easy CSF Editor 0.5)

* Tauri 2 + Rust: one design on Windows, macOS, Ubuntu; ~4 MB `.exe`; no PyInstaller (it gave antivirus false alarms).
  Builds need the MSVC toolchain (`stable-x86_64-pc-windows-msvc`) and Visual Studio Build Tools; the GNU toolchain fails.
  The iced GUI library is ruled out (garbled text, high CPU).
* Page → Rust calls go through one queue (otherwise a fast typist's older text can overwrite newer text), and any
  "unsaved changes?" question waits for that queue first.
* Hot exit like Sublime Text: a recovery copy 1.5 s after a change; closing never asks.
* Tests run the real program with a hidden window and a test script inside the page; they never wait on a dialog.
* Alternative to weigh: since `tools/l10n.py` is Python, a first version could reuse it as a library; the Rust route
  means porting the JSON reading / writing and the checks (small) and calling `l10n.py build` for the archive.

## Open questions

1. Which layout (or hybrid) to build first.
2. Data source: only this repository's JSON at first, or also raw `.w3n` / `.w3x` right away.
3. Does the editor also handle the reviewed flag and nicknames (as the site editor does), or only translation?
4. Interface language: Ukrainian, English, or several like Easy CSF Editor (13 languages)?
5. Rust (Tauri) or Python for the first version.

## Files

* `CONCEPT.md`: this document.
* `KONCEPTY/v01.html` … `v10.html`: the layouts; `common.css`, `data.js`: shared colours, invented data, helpers
  (`wc3()` renders `|c` / `|n` like the game).
* `KONCEPTY/znimky/`: screenshots (`v07_menu.png` = variant 7 with the task list open).
* `KONCEPTY/shoot.py`: makes the screenshots (`python shoot.py`, or `python shoot.py v03 v07#menu`).
