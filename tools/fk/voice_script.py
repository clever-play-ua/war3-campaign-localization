"""Scripts for actors: one page and one table for each role, in Ukrainian.

    python tools/fk/voice_script.py main                          # all roles -> <voice folder>/script/
    python tools/fk/voice_script.py main --role anya garek
    python tools/fk/voice_script.py main --missing                # only lines no actor has recorded yet, or with other words now
    python tools/fk/voice_script.py main --english                # also copies the English recordings (for work in the studio only:
                                                                  # they belong to Blizzard, do not publish them)

An actor gets <role>.html (to read from) or <role>.csv (Excel). Each line has the name its file must have, what is said just before
it, the text with stress marks where they matter, the emotion, the English text and its length. The finished files, named like this,
go into one folder: voice_import.py takes them.
"""
import argparse, csv, html, os, re, shutil, sys

import common, voice_takes
from voice_plan import lines_of, voices

EMOTION = {"angry": "сердито", "warmly": "тепло", "sad": "сумно", "sarcastic": "з насмішкою", "surprised": "здивовано", "scared": "налякано",
           "menacing": "загрозливо", "coldly": "холодно", "fearful": "налякано", "shouting": "крик", "shouts": "крик", "whispers": "пошепки",
           "whispering": "пошепки", "tired": "втомлено", "excited": "збуджено", "curious": "з цікавістю", "laughs": "сміється",
           "sighs": "зітхає", "weakly": "слабким голосом", "in pain": "від болю", "worried": "стривожено",
           "smugly": "самовдоволено", "growling": "гарчить", "urgent": "квапливо", "urgently": "квапливо", "shocked": "приголомшено",
           "quietly": "тихо", "panicked": "у паніці", "long pause": "з паузами"}
CSS = """body{font:17px/1.5 Georgia,serif;max-width:60rem;margin:2rem auto;padding:0 1rem;color:#1c1b19;background:#fff}
h1{font-size:1.6rem;margin:0}h2{font-size:1.1rem;margin:2.2rem 0 .3rem;border-bottom:2px solid #1c1b19}p.i{margin:.4rem 0;max-width:46rem}
article{padding:.7rem 0;border-bottom:1px solid #ddd;break-inside:avoid}code{font:13px Consolas,monospace;background:#f1efea;padding:.1rem .35rem}
.b{color:#6b675f;font-size:.88rem}.t{font-size:1.25rem;margin:.2rem 0}.e{font-weight:bold;color:#8a2f1d}audio{height:1.8rem;vertical-align:middle}"""


def scene(lid):
    """(scene, number) of a line id: A1M1-C030-010-PUTRESS -> (A1M1-C030, 10)"""
    g = re.match(r"(.+?-[A-Z]+\d+)(?:-(\d+))?", lid)
    return (g.group(1), int(g.group(2) or 0)) if g else (lid, 0)


def spoken(prompt):
    """(emotions in Ukrainian, text)"""
    tags = re.findall(r"\[([^\]]+)\]", prompt)
    return ", ".join(EMOTION.get(t.lower(), t) for t in dict.fromkeys(tags)), re.sub(r"\s+", " ", re.sub(r"\[[^\]]*\]", " ", prompt)).strip()


def titles(camp):
    return {m: " – ".join(camp["menu"].get(m) or ["карта %s" % m]) for m in camp["maps"]}


def rows_of(camp, takes, missing):
    """{role: [row]}; lines with the same words of one role are one row"""
    lines, V, out, seen = lines_of(camp), voices(camp), {}, {}
    order = sorted(range(len(lines)), key=lambda i: (camp["maps"].index(lines[i]["map"]), scene(lines[i]["id"])[0], scene(lines[i]["id"])[1], i))
    before = {}
    for i in order:
        ln = lines[i]
        emotion, text = spoken(ln["prompt"])
        s = scene(ln["id"])
        prev, before[s[0]] = before.get(s[0], ""), "%s: %s" % (V[ln["voice"]]["role"], text)
        key = (ln["voice"], voice_takes.words(ln["prompt"]), emotion)
        if key in seen:
            seen[key]["also"].append(ln["id"])
            continue
        take = takes.get(ln["id"], {})
        if missing and take.get("source") == "actor" and voice_takes.words(take["text"]) == voice_takes.words(ln["prompt"]):
            continue
        orig = voice_takes.folder(camp, "orig", ln["id"] + ".ogg")
        seen[key] = {"id": ln["id"], "map": ln["map"], "before": prev, "text": text, "emotion": emotion, "en": common.plain(ln.get("en")),
                     "sec": voice_takes.ogg_seconds(orig) if os.path.exists(orig) else None, "also": []}
        out.setdefault(ln["voice"], []).append(seen[key])
    return out


def page(camp, role, name, rows, english):
    T, h, now = titles(camp), html.escape, None
    out = ["<!doctype html><html lang=uk><meta charset=utf-8><meta name=viewport content='width=device-width,initial-scale=1'>",
           "<title>%s</title><style>%s</style><h1>%s</h1>" % (h(name), CSS, h(name)),
           "<p class=i>%d реплік. Кожну запишіть окремим файлом і назвіть його так, як указано біля репліки: <code>%s.wav</code>. "
           "Ще один дубль: <code>%s_t2.wav</code>.</p>" % (len(rows), rows[0]["id"], rows[0]["id"]),
           "<p class=i>Формат: WAV, 44,1 або 48 кГц, моно, без ефектів, музики та обробки. Залиште пів секунди тиші на початку й у кінці. "
           "Довжина англійського запису – орієнтир, а не межа.</p>"]
    for r in rows:
        if r["map"] != now:
            now = r["map"]
            out.append("<h2>%s</h2>" % h(T[now]))
        out.append("<article>%s<div><code>%s</code> %s%s</div><div class=t>%s</div><div class=b>%s%s%s</div></article>" % (
            "<div class=b>перед цим: %s</div>" % h(r["before"]) if r["before"] else "", r["id"],
            "<span class=e>%s</span>" % h(r["emotion"]) if r["emotion"] else "",
            " <audio controls preload=none src='english/%s.ogg'></audio>" % r["id"] if english and r["sec"] else "", h(r["text"]), h(r["en"]),
            " · %.1f с" % r["sec"] if r["sec"] else "", " · звучить ще %d р." % len(r["also"]) if r["also"] else ""))
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campaign", choices=list(common.CAMPAIGNS))
    ap.add_argument("--role", nargs="+")
    ap.add_argument("--missing", action="store_true")
    ap.add_argument("--english", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    camp = common.campaign(a.campaign)
    V, rows, d = voices(camp), rows_of(camp, voice_takes.load(camp), a.missing), a.out or voice_takes.folder(camp, "script")
    if a.role and set(a.role) - set(V):
        sys.exit("no such role: %s. Roles: %s" % (", ".join(set(a.role) - set(V)), ", ".join(V)))
    os.makedirs(d, exist_ok=True)
    for role, x in sorted(rows.items(), key=lambda kv: -len(kv[1])):
        if a.role and role not in a.role:
            continue
        open(os.path.join(d, role + ".html"), "w", encoding="utf-8").write(page(camp, role, V[role]["role"], x, a.english))
        with open(os.path.join(d, role + ".csv"), "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["файл", "карта", "перед цим", "текст", "емоція", "англійською", "секунд", "та сама репліка ще тут"])
            w.writerows([r["id"] + ".wav", titles(camp)[r["map"]], r["before"], r["text"], r["emotion"], r["en"],
                         ("%.1f" % r["sec"]).replace(".", ",") if r["sec"] else "", " ".join(r["also"])] for r in x)
        if a.english:
            os.makedirs(os.path.join(d, "english"), exist_ok=True)
            for r in x:
                if r["sec"]:
                    shutil.copyfile(voice_takes.folder(camp, "orig", r["id"] + ".ogg"), os.path.join(d, "english", r["id"] + ".ogg"))
        print("%-14s %4d lines %6d characters  %s" % (role, len(x), sum(len(r["text"]) for r in x), V[role]["role"]))
    print("->", d)


if __name__ == "__main__":
    main()
