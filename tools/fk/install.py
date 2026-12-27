"""Puts a finished campaign file into the folder of the game, after the checks that are easy to forget.

    python tools/fk/install.py main            # or prologue

1. check.py finds no fault;  2. the game is not running (it locks the file);  3. there are no saves of this campaign: a new build makes
them useless, the game compares the checksum of the map. With --saves-ok it goes on. The file that was there goes to <work>/builds/previous/.
"""
import argparse, glob, hashlib, os, shutil, subprocess, sys

import check, common


def saves(name):
    """Folders of the campaign that hold saves or caches (Documents/Warcraft III/BattleNet/<id>/...)."""
    base = os.path.dirname(os.path.expanduser(common.CONFIG["install"]).rstrip("/\\"))
    out = []
    for pattern in ("*", "*/*", "*/*/*", "*/*/*/*"):
        for d in glob.glob(os.path.join(base, "BattleNet", *pattern.split("/"), name)):
            files = [p for p in glob.glob(os.path.join(d, "**", "*"), recursive=True) if p.lower().endswith((".w3z", ".w3v"))]
            if files:
                out.append((d, len(files)))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--saves-ok", action="store_true")
    a = ap.parse_args()
    name = common.campaign(a.campaign)["file"]
    src, dst = common.work("builds", name), os.path.join(os.path.expanduser(common.CONFIG["install"]), name)
    digest = lambda p: hashlib.sha256(open(p, "rb").read()).hexdigest()
    if not os.path.exists(src):
        sys.exit("no build yet: python tools/fk/build.py " + a.campaign)
    if os.path.exists(dst) and digest(src) == digest(dst):
        print("this build is installed already")
        return
    if check.main(src):
        sys.exit("not installed: the file has faults")
    if "Warcraft III.exe" in subprocess.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout:
        sys.exit("not installed: close the game first")
    found = saves(os.path.splitext(name)[0])
    for d, n in found:
        print("saves of this campaign: %d files in %s" % (n, d))
    if found and not a.saves_ok:
        sys.exit("not installed: these saves will not open with the new build. If that is all right: --saves-ok")
    if os.path.exists(dst):
        old = common.work("builds", "previous", name)
        os.makedirs(os.path.dirname(old), exist_ok=True)
        shutil.copy2(dst, old)
        print("the file before is kept as", old)
    shutil.copyfile(src, dst)
    assert digest(src) == digest(dst)
    print("installed:", dst)


if __name__ == "__main__":
    main()
