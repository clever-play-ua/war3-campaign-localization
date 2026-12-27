"""The Ukrainian strings of a map: FK/ukUA/.../dialogue_uk.json into all twelve war3map.wts, so the language of the game does not matter.

The JSON holds plain dialogue; the tags for the faces (["Angry" ...]) come back from the original string. The prologue has a second
source on top, "corrections" in config.json: an export of the site editor without any formatting, so colours and the layout of
the quest messages are put back as well (restore_format, quest_format).
"""
import glob, json, os, re

import common
from common import FACE, wts_strings

COLOR_HEAD = re.compile(r"^(\|c[0-9a-fA-F]{8})(.*?)(\|r)")
HINT_PREFIX = re.compile(r"^(?:ПІДКАЗКА|Підказка)\s*[-—–:]\s*")
# spelling unified across the translation (reviewed): the editor export has a few stray forms
SPELLING = [(re.compile(r"\bГарек"), "Ґарек")]


def base_uk(m):
    p = common.dialogue_file(m)
    return {int(k): v["uk"] for k, v in common.read_json(p)["strings"].items()} if p else {}


def _sentences(t):
    return [s for s in re.split(r"(?<=[.!?…])\s+", t.strip()) if s]


def restore_format(raw, plain):
    """Put the formatting of the original string `raw` back around the editor's plain text. None = can't do it safely."""
    faces = FACE.findall(raw)
    if faces:
        if len(faces) == 1:
            pre, _, _, post = faces[0]
            head = raw[:raw.index(pre)]
            tail = raw[raw.index(post) + len(post):]
            return head + pre + plain.strip() + post + tail
        sents = _sentences(plain)                            # several animated segments: one sentence per segment
        if len(sents) != len(faces):
            return None
        out, pos = [], 0
        for (pre, _, body, post), s in zip(faces, sents):
            i = raw.index(pre + body + post, pos)
            out.append(raw[pos:i] + pre + s + post)
            pos = i + len(pre + body + post)
        return "".join(out) + raw[pos:]
    rl, pl = raw.split("\n"), plain.split("\n")
    if len(rl) != len(pl):
        if "|c" not in raw and not any(r.lstrip().startswith("-") for r in rl):
            return plain.strip()                             # the original only wraps a long sentence
        return None                                          # editor glued strings together (e.g. header + quest body)
    out = []
    for r, p in zip(rl, pl):
        c = COLOR_HEAD.match(r)
        if c and not p.startswith("|c"):
            rest = r[c.end():]
            if c.group(2) == "HINT" and rest.startswith(" - "):
                # "|cff32CD32HINT|r - text": the editor gives the text alone (or with its own "ПІДКАЗКА:" prefix)
                p = c.group(1) + "ПІДКАЗКА" + c.group(3) + " - " + HINT_PREFIX.sub("", p.strip())
            elif not rest:
                p = c.group(1) + p.strip() + c.group(3)          # the whole line is coloured
            else:
                p = p.strip()        # coloured head + more text: the split is unknown, keep the translation whole
                                     # (once this appended the English rest after the translation)
        lead = re.match(r"^\s*", r).group(0)                 # quest bullet indentation ("  - ...")
        if r.lstrip().startswith("-") and p.lstrip().startswith("-"):
            p = lead + p.lstrip()
        out.append(p)
    return "\n".join(out)

UP = "A-ZА-ЯІЇЄҐ"
LOW = "a-zа-яіїєґ'’"
QUEST_HEAD = re.compile(r"^((?:[%s'’]+ ?)+?) ?([%s][%s].*)?$" % (UP, UP, LOW))


def quest_format(raw, plain, titles):
    """A quest message the editor flattened to one line: "ГОЛОВНЕ ЗАВДАННЯВідвоювати околиці- Врятувати ...- ...".
    The original is "|cffffcc00HEADER|r\\nTitle\\n  - item\\n  - item"; rebuild that from the original's layout:
    split the items on " - ", the header (capitals) from the title, and put the colours back. A title the translator
    left out is taken from another message with the same English title (`titles`, English -> Ukrainian).
    None = the shapes don't match."""
    rl = raw.split("\n")
    c = COLOR_HEAD.match(rl[0])
    if not c:
        return None
    items = [r for r in rl[1:] if r.lstrip().startswith("-")]
    title = [r for r in rl[1:] if not r.lstrip().startswith("-")]
    if len(title) > 1 or rl[1:] != title + items:
        return None
    parts = [p.strip() for p in re.split(r"\s*-\s+(?=\S)", plain.strip())]
    head, got = parts[0], parts[1:]
    if len(got) != len(items):
        return None
    h = QUEST_HEAD.match(head)
    en_header = c.group(2).strip()
    if h:
        header, t_uk = h.group(1).strip(), (h.group(2) or "").strip()
        titles.setdefault("|header|" + en_header, header)
    elif title and "|header|" + en_header in titles:          # translator kept only the title
        header, t_uk = titles["|header|" + en_header], head
    else:
        return None
    if title and not t_uk:
        t_uk = titles.get(title[0].strip())
        if not t_uk:
            return None
    if not title and t_uk:
        return None
    out = [c.group(1) + header + c.group(3) + rl[0][c.end():]]
    if title:
        out.append(t_uk)
        titles.setdefault(title[0].strip(), t_uk)
    for r, p in zip(items, got):
        lead = r[:len(r) - len(r.lstrip())] + "- "
        body = r.lstrip()[1:].lstrip()
        ic = re.match(r"^(\|c[0-9a-fA-F]{8}).*(\|r)$", body)     # greyed-out (completed) item
        out.append(lead + (ic.group(1) + p + ic.group(2) if ic else p))
    return "\n".join(out)


def translation(m, files, tr):
    uk = base_uk(m)
    raw = wts_strings(files)
    rep = {"base": len(uk), "editor": 0, "editor_quest_rebuilt": 0, "editor_kept_base": []}
    faces = [i for i, t in uk.items() if i in raw and FACE.search(raw[i]) and not FACE.search(t)]
    for i in faces:                                      # dialogue_uk.json holds plain text: face-animation tags back
        uk[i] = restore_format(raw[i], uk[i]) or uk[i]
    rep["base_faces"] = len(faces)
    flat, titles = [], {}
    for s in tr:
        if s.get("view", "").lower() != m.lower() or not s.get("uk", "").strip():
            continue
        sid = int(s["string_id"])
        if sid not in raw:
            continue
        u = s["uk"]
        for rx, to in SPELLING:
            u = rx.sub(to, u)
        txt = restore_format(raw[sid], u) if ("|c" in raw[sid] or "[" in raw[sid] or "\n" in raw[sid]
                                              or "\n" in u) else u
        if txt is None:
            flat.append((sid, u))
            continue
        uk[sid] = txt
        rep["editor"] += 1
    # flattened quest messages: those with a title first, so a message missing its title can borrow it
    flat.sort(key=lambda x: quest_format(raw[x[0]], x[1], {}) is None)
    for sid, plain in flat:
        txt = quest_format(raw[sid], plain, titles)
        if txt is None:
            rep["editor_kept_base"].append(sid)
            continue
        uk[sid] = txt
        rep["editor_quest_rebuilt"] += 1
    for sid, t in uk.items():                            # the base translation too
        for rx, to in SPELLING:
            t = rx.sub(to, t)
        uk[sid] = t
    return uk, rep


WTS_ENTRY = re.compile(r"STRING (\d+)(\r?\n)(//[^\r\n]*\r?\n)?\{\r?\n(.*?)(\r?\n\})", re.S)


def story_ids(files):
    base = open(os.path.join(files, "war3map.wts"), encoding="utf-8-sig").read()
    conv = json.load(open(os.path.join(files, "conversation.json"), encoding="utf-8"))["conversation"]
    speakers = {e.get("speakerNameId") for v in conv.values() for e in v}
    skip = {96, 97, 99} | speakers
    return {int(m.group(1)) for m in WTS_ENTRY.finditer(base) if not m.group(3) and m.group(4).strip()} - skip


def localized_wts(files, tag, uk):
    """{member name: bytes} for all war3map.wts of a map: Ukrainian strings put into every locale file; when the map has
    no translation and a tag is given, story strings get the tag instead (shows which locale file the game reads)."""
    ids = story_ids(files) if tag and not uk else set()
    out = {}
    paths = [("enUS", "war3map.wts")] + [
        (os.path.basename(os.path.dirname(p)).split(".")[0], os.path.relpath(p, files).replace("/", "\\"))
        for p in glob.glob(os.path.join(files, "_Locales", "*", "war3map.wts"))]
    for loc, rel in paths:
        raw = open(os.path.join(files, rel.replace("\\", os.sep)), "rb").read()
        bom = raw.startswith(b"\xef\xbb\xbf")
        text = raw.decode("utf-8-sig")
        def f(m):
            i, nl = int(m.group(1)), m.group(2)
            if i in uk:
                body = uk[i].replace("\n", nl)
            elif i in ids and m.group(4).strip():
                body = "[%s in %s] %s" % (tag, loc, m.group(4))
            else:
                return m.group(0)
            return "STRING %s%s%s{%s%s%s" % (m.group(1), nl, m.group(3) or "", nl, body, m.group(5))
        text = WTS_ENTRY.sub(f, text)
        # some Blizzard locale files lack strings (HumanRE02 ptBR: 9 Rivendare lines): append them
        missing = set(uk) - {int(x) for x in re.findall(r"^STRING (\d+)", text, re.M)}
        if missing:
            nl = "\r\n" if "\r\n" in text else "\n"
            text = text.rstrip("\r\n") + nl + "".join(
                nl + "STRING %d%s{%s%s%s}%s" % (i, nl, nl, uk[i].replace("\n", nl), nl, nl) for i in sorted(missing))
        out[rel] = (("\ufeff" if bom else "") + text).encode("utf-8")
    return out


def corrections(campaign):
    return [x for p in campaign["corrections"] for x in json.load(open(common.work(p), encoding="utf-8"))["strings"]]


def compare_english(m, files):
    """Whether this version of the map still has the English texts we translated: (strings the map does not have, strings
    whose English text is another one)."""
    p, en = common.dialogue_file(m), wts_strings(files)
    old = common.read_json(p)["strings"] if p else {}
    gone = sorted(int(k) for k in old if int(k) not in en)
    other = sorted(int(k) for k, v in old.items() if int(k) in en and v.get("en") is not None
                   and common.plain(v["en"]) != common.plain(en[int(k)]))
    return gone, other
