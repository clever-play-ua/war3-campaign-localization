#!/usr/bin/env python3
"""Build the standalone Easy WC3 Localizations .exe with PyInstaller.

Everything the app needs lives inside this folder (app/):
  easy_wc3_loc.py          — the GUI
  tools/                   — self-contained copy of the parsers (w3strings, w3mpq, tod_html,
                             csw_site, site_tr, dialogue_page, fk_extract)
  assets/NotoSans-Regular.ttf — the bundled UI font

So the build needs nothing from the rest of the repository.

Usage:
    python build.py
Result: dist/EasyWC3Localizations.exe (onefile, windowed).
"""
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
SEP = ";" if os.name == "nt" else ":"          # PyInstaller --add-data separator is OS-specific

# runtime parser modules (lazy-only deps — casc, PIL, fk_heroes, make_badges — are intentionally excluded)
HIDDEN = ["w3strings", "w3mpq", "tod_html", "csw_site", "site_tr", "dialogue_page", "fk_extract"]
EXCLUDE = ["PIL", "numpy", "casc", "casc_custom", "fk_heroes", "make_badges"]


def main():
    tools = os.path.join(HERE, "tools")
    font = os.path.join("assets", "NotoSans-Regular.ttf")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--onefile", "--windowed",
           "--name", "EasyWC3Localizations",
           "--paths", tools,
           "--add-data", "%s%s%s" % (font, SEP, "assets"),
           # ship the parser sources inside the exe under tools/ so the frozen app finds them too
           "--add-data", "%s%s%s" % (tools, SEP, "tools")]
    for m in HIDDEN:
        cmd += ["--hidden-import", m]
    for m in EXCLUDE:
        cmd += ["--exclude-module", m]
    cmd += ["easy_wc3_loc.py"]

    print("building:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=HERE)

    # clean the intermediate build dir and spec; keep dist/
    for p in (os.path.join(HERE, "build"), os.path.join(HERE, "EasyWC3Localizations.spec")):
        try:
            shutil.rmtree(p) if os.path.isdir(p) else os.remove(p)
        except OSError:
            pass
    print("done ->", os.path.join(HERE, "dist", "EasyWC3Localizations.exe"))


if __name__ == "__main__":
    main()
