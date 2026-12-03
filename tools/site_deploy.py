"""Assemble the folder of the public site https://war3-localizations.pages.dev (Cloudflare Pages project
war3-localizations) from the repo, then deploy it with wrangler.

    python tools/site_deploy.py <out_dir>            # assemble only
    python tools/site_deploy.py <out_dir> --deploy   # assemble + npx wrangler pages deploy

Layout (every page is generated in the repo first):
    /            site/index.html                          (campaign list)
    /fk/         site/fk/index.html                       (Forsaken Kingdom: prequel / main)
    /prequel/    FK/site/000_The_Last_Days_of_Lordaeron_enUS.html  + its audio/ and l10n/prequel/   (tools/fk_site.py)
    /main/       FK/site/001_Forsaken_Kingdom_enUS.html            + its audio/ and l10n/main/      (tools/fk_site.py)
    /roa/        CSW-RoA/site/ index.html, heroes/, l10n/, audio/                                (tools/csw_site.py)
    /tod/        CSW-ToD/dialogue/WC2OrcAct1_WC2Orc01.html
A Pages deploy replaces the whole site, so everything above goes up every time. <out_dir> must be new or empty and must
not hold a wrangler.jsonc (wrangler would make a Worker of it).
"""
import argparse, os, re, shutil, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
FK_PAGES = {"prequel": "000_The_Last_Days_of_Lordaeron_enUS.html", "main": "001_Forsaken_Kingdom_enUS.html"}
PROJECT = "war3-localizations"


def copy(src, dst):
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    shutil.copyfile(src, dst)


def assemble(out):
    if os.path.exists(out) and os.listdir(out):
        raise SystemExit("%s is not empty" % out)
    n = 0
    for src, dst in (("site/index.html", "index.html"), ("site/fk/index.html", "fk/index.html"),
                     ("CSW-ToD/dialogue/WC2OrcAct1_WC2Orc01.html", "tod/index.html")):
        copy(os.path.join(ROOT, src), os.path.join(out, dst))
        n += 1
    fk = os.path.join(ROOT, "FK", "site")
    for short, page in FK_PAGES.items():
        html_ = open(os.path.join(fk, page), encoding="utf-8").read()
        copy(os.path.join(fk, page), os.path.join(out, short, "index.html"))
        n += 1
        for rel in sorted(set(re.findall(r'data-src="(audio/[^"]+)"', html_))):   # only the audio this page plays
            copy(os.path.join(fk, *rel.split("/")), os.path.join(out, short, *rel.split("/")))
            n += 1
        l10n = os.path.join(fk, "l10n", short)
        for f in sorted(os.listdir(l10n)) if os.path.isdir(l10n) else []:
            copy(os.path.join(l10n, f), os.path.join(out, short, "l10n", short, f))
            n += 1
    roa = os.path.join(ROOT, "CSW-RoA", "site")
    for dirpath, _, files in os.walk(roa):
        for f in files:
            rel = os.path.relpath(os.path.join(dirpath, f), roa)
            if rel == "index.json" or f.startswith("_test"):
                continue
            copy(os.path.join(dirpath, f), os.path.join(out, "roa", rel))
            n += 1
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(out) for f in fs)
    print("assembled %d files, %.1f MB in %s" % (n, size / 1e6, out))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--deploy", action="store_true")
    a = ap.parse_args()
    assemble(a.out)
    if a.deploy:
        cmd = ["npx", "--yes", "wrangler@3", "pages", "deploy", a.out, "--project-name", PROJECT, "--branch", "main",
               "--commit-dirty=true"]
        sys.exit(subprocess.call(cmd, cwd=os.path.dirname(os.path.abspath(a.out)), shell=os.name == "nt"))


if __name__ == "__main__":
    main()
