"""Game-free string extractor for Warcraft III campaigns (.w3n) — the engine behind Easy WC3 Localizations.

It produces the same data model as csw_site.build() (campaign name; maps, each with its WTS strings categorized by
`place`/`detail`; and the campaign-wide object strings), but WITHOUT the game's CASC: no icons, no standard names, no
used/unused reachability. Everything it needs is inside the .w3n itself, so it runs on Windows / macOS / Linux with no
Warcraft III installed and no Pillow, in a couple of seconds.

How it stays game-free
    * It reuses the repository's real, tested parsers — the MPQ reader (w3mpq), the trigger walker and WTS/quest/story
      readers (tod_html.Map), and the object-data reader (csw_site.Objects). None of those need the game; only the icon
      code in dialogue_page does, and that is imported lazily, so importing this module never pulls in PIL or casc.
    * The dialogue (`fragments`) and `quests` categorization replays csw_site.mission_page's claim logic exactly.
    * Hero / unit / structure / artifact classification of campaign objects uses object-data heuristics, because the
      precise split needs the game's SLK tables. It is approximate (documented), good enough to translate by, and is
      refined later when a game install is present.

Data shape (identical to CSW-RoA/site/index.json):
    {campaign, source, maps:[{map, label, title, strings:{id:{text,place,detail}}, counts:{...}}],
     campaign_strings:{id:{text,place,detail}}}
"""
import os
import re
import struct

from w3mpq import MpqArchive
from tod_html import Map, read_wts_bytes, mission_titles, scene_label
from csw_site import Objects, Registry, trigstr, DEBUG_RE


# ---------------------------------------------------------------- game-free classification heuristics
def is_hero(oid, base):
    """Hero object ids (and their base ids) are upper-case by Warcraft III convention — no game data needed."""
    return oid[:1].isupper() or (base or "")[:1].isupper()


def is_building(objs, oid):
    """Known only when the campaign itself overrides "Is a Building" (ubdg); without the game's SLK the base unit's
    building flag is unknown, so an un-overridden unit reads as a unit. Approximate by design."""
    return str(objs.get("unit", oid, "ubdg", "0")) == "1"


def item_place(objs, oid):
    """Power-ups and miscellaneous items are map objects; everything else is treated as an artifact. The exact class
    comes from the game's ItemData.slk, so this reads the campaign's own class override when present."""
    cls = objs.get("item", oid, "icla", None)
    return "objects" if cls in ("PowerUp", "Miscellaneous") else "artifacts"


# ------------------------------------------------------------------------------- per-map categorization
def classify_map(mp):
    """Walk one map's triggers/quests/objects and return a Registry whose .place maps each WTS id to (place, detail).
    Mirrors csw_site.mission_page's claim order (first claim wins), minus icons, HTML and game reachability."""
    reg = Registry(mp.S, mp.name)
    j = mp.jass
    mobj = Objects(mp.arc.read, "war3map")
    joined = "\n".join(j.lines)

    def speaker_claims(snd):
        _, _, sid, item = mp.subtitle(snd)
        reg.claim(sid, "fragments")
        it = mp.items.get(item[5:] if item and item.startswith("item ") else "", {})
        reg.claim(trigstr(it.get("utip")), "fragments", "speaker name")

    # ---- fragments: storyline, in played (chronological) order; also recorded as a speaker->line sequence
    try:
        played = mp.story()
    except Exception:
        played = []
    story_seq, seen = [], set()
    frag_no, cur_key = 0, None
    for e in played:
        trig = e[2] if len(e) > 2 else None
        try:
            key = scene_label(mp.category.get(trig, trig)) if trig is not None else None
        except Exception:
            key = None
        if key is not None and key != cur_key:
            frag_no, cur_key = frag_no + 1, key
        frag_title = (key[1] or key[0]) if key else ""
        if e[0] == "caption":
            hit = re.search(r'"TRIGSTR_(\d+)"', j.lines[e[1] - 1]) if 0 <= e[1] - 1 < len(j.lines) else None
            sid = int(hit.group(1)) if hit else None
            if DEBUG_RE.search(e[3] or ""):
                reg.claim(sid, "debug", "caption")
                continue
            reg.claim(sid, "fragments", "caption")
            if sid is not None and sid not in seen:
                seen.add(sid)
                story_seq.append({"sid": sid, "speaker_sid": None, "speaker": "Narration", "kind": "caption",
                                  "frag": frag_no, "frag_title": frag_title})
        elif e[0] == "line":
            name, _text, sid, item = mp.subtitle(e[3])
            reg.claim(sid, "fragments")
            it = mp.items.get(item[5:] if item and item.startswith("item ") else "", {})
            nsid = trigstr(it.get("utip"))
            reg.claim(nsid, "fragments", "speaker name")
            if sid is not None and sid not in seen:
                seen.add(sid)
                story_seq.append({"sid": sid, "speaker_sid": nsid, "speaker": (name or "?").strip() or "?",
                                  "kind": "line", "frag": frag_no, "frag_title": frag_title})

    # ---- quests, kept grouped per quest (title / description / requirements / on-screen messages) like the site
    try:
        quests = mp.quests()
    except Exception:
        quests = []
    quest_struct, in_quest = [], set()

    def qrow(rows, label, sid, kind):
        if sid is not None:
            reg.claim(sid, "quests", label.lower())
            rows.append({"label": label, "sid": sid, "kind": kind})
            in_quest.add(sid)

    for q in quests:
        rows = []
        tsid = mp.string(q["title"])[0]
        qrow(rows, "Title", tsid, "title")
        qrow(rows, "Description", mp.string(q["desc"])[0], "desc")
        for it in q.get("items", []):
            qrow(rows, "Requirement", mp.string(it["text"])[0], "req")
        try:
            steps = mp.quest_steps(q)
        except Exception:
            steps = []
        for trig, _phase, evs in steps:
            for e in evs:
                if e[0] == "line":
                    speaker_claims(e[3])                 # dialogue lines belong to Storyline; shown there, not here
                elif e[0] == "ui":
                    if e[3] == "Secret" or DEBUG_RE.search(e[4] or ""):
                        reg.claim(e[5], "debug", "%s %s" % (e[3], trig))
                    else:
                        qrow(rows, e[3], e[5], "ui")
        quest_struct.append({"title_sid": tsid, "type": "optional" if "_OPT_" in q.get("type", "") else "main",
                             "category": q.get("category") or "", "rows": rows})

    # ---- dialog buttons / leaderboards / player names / messages, from the raw script
    for trig, fn in j.actions.items():
        for _no, s in j.funcs.get(fn, ([], None))[0]:
            m = re.search(r'(DialogSetMessageBJ|DialogAddButtonBJ|DialogAddQuitButton)\([^"]*"TRIGSTR_(\d+)"', s)
            if m:
                if reg.place.get(int(m.group(2))) is None:
                    reg.claim(int(m.group(2)), "buttons")
                continue
            m = re.search(r'(LeaderboardAddItemBJ|LeaderboardSetLabelBJ|CreateLeaderboardBJ|CreateTimerDialogBJ|'
                          r'CreateMultiboardBJ|MultiboardSetItem\w*)\([^"]*"TRIGSTR_(\d+)"', s)
            if m:
                if reg.place.get(int(m.group(2))) is None:
                    reg.claim(int(m.group(2)), "buttons")
                continue
            m = re.search(r'SetPlayerName\([^"]*"TRIGSTR_(\d+)"', s)
            if m:
                reg.claim(int(m.group(1)), "factions")
                continue
            mq = re.search(r'QuestMessageBJ\([^,]+,\s*bj_QUESTMESSAGE_(\w+),\s*"TRIGSTR_(\d+)"', s)
            md = re.search(r'(Display(?:Timed)?TextToForce|CustomDefeatBJ|CustomVictoryBJ)\([^"]*"TRIGSTR_(\d+)"', s)
            if mq or md:
                hit = mq or md
                sid = int(hit.group(2))
                if (mq and mq.group(1) == "SECRET") or DEBUG_RE.search(reg.text(sid)):
                    reg.claim(sid, "debug", "%s %s" % (hit.group(1), trig))
                elif reg.place.get(sid) is None:
                    # QuestMessageBJ is quest progress (stays with the quest); DisplayText/Defeat/Victory is an on-screen
                    # message (hints, reinforcements…) — marked so the app can lift it into HINT & MESSAGES.
                    reg.claim(sid, "quests", "quest message" if mq else "screen message")
    for ln in j.lines:
        m = re.search(r"// Force: TRIGSTR_(\d+)", ln)
        if m:
            reg.claim(int(m.group(1)), "factions")

    # ---- map object fields; text items the scripts read from keep their tooltip/description as storyline
    holders = set(re.findall(r"CreateItem\w*\('(\w{4})'", joined)) | set(re.findall(r"gg_item_(\w{4})_\d+", joined))
    for s, k, i, f, _l in mobj.strings():
        if reg.place.get(s) is not None:
            continue
        if k == "item" and i in holders:
            reg.claim(s, "editor" if f == "unam" else "fragments", "text item %s %s" % (i, f))
        else:
            reg.claim(s, "objects", "%s %s %s" % (k, i, f))

    # ---- strings the scripts still mention (counters, run-time messages): with the quests
    for _fn, (body, sec) in j.funcs.items():
        for _no, s in body:
            for x in re.findall(r"TRIGSTR_(\d+)", s):
                sid = int(x)
                if reg.place.get(sid) is not None or re.search(r"SetMap(Name|Description)", s):
                    continue
                reg.claim(sid, "debug" if DEBUG_RE.search(reg.text(sid)) else "quests", "script %s" % sec)

    # ---- quest-placed strings tied to no single quest (quest messages, hints, run-time text): one "Other" group
    other_rows = []
    for sid, (place, detail) in sorted(reg.place.items()):
        if place == "quests" and sid not in in_quest:
            other_rows.append({"label": (detail or "Message").capitalize(), "sid": sid, "kind": "msg"})
    if other_rows:
        quest_struct.append({"title_sid": None, "type": "other", "category": "", "rows": other_rows})

    # ---- everything left (map name/description, map info, unused)
    for sid in reg.left():
        reg.claim(sid, "other", "")
    return reg, story_seq, quest_struct


# ------------------------------------------------------------------------- campaign-wide object strings
def classify_campaign(camp, cS):
    creg = Registry(cS, "campaign")
    cobj = Objects(camp.read, "war3campaign")
    for s, k, i, f, _l in cobj.strings():
        if creg.place.get(s) is not None:
            continue
        if k == "unit":
            o = cobj.objects["unit"][i]
            place = "heroes" if is_hero(i, o["base"]) else "structures" if is_building(cobj, i) else "units"
        elif k == "item":
            place = item_place(cobj, i)
        elif k == "doodad":
            place = "editor"
        else:                                           # ability, buff, upgrade, destructable
            place = "objects"
        creg.claim(s, place, "%s %s %s" % (k, i, f))
    for x in re.findall(rb"TRIGSTR_(\d+)", camp.read("war3campaign.w3f") or b""):
        creg.claim(int(x), "other", "w3f")
    for s in creg.left():
        creg.claim(s, "other", "")
    return creg


# ------------------------------------------------------------------------------------ loading screens
def w3f_chapter_titles(camp):
    """From war3campaign.w3f: {map name: (subtitle string id, title string id)} — the chapter's menu/loading labels.
    Same scan as tod_html.mission_titles, but keeps the campaign-WTS string ids so they can be translated."""
    out = {}
    parts = [p.decode("utf-8", "replace") for p in (camp.read("war3campaign.w3f") or b"").split(b"\0")]
    for i, p in enumerate(parts):
        if p.lower().endswith(".w3x") and i >= 2 and parts[i - 2].startswith("TRIGSTR_") and parts[i - 1].startswith("TRIGSTR_"):
            name = os.path.splitext(p)[0]
            if name not in out:
                out[name] = (int(parts[i - 2][8:]), int(parts[i - 1][8:]))
    return out


def loading_from_w3i(arc):
    """(loading-screen resource path, map-level loading-text string id or None) from war3map.w3i. Robust to the exact
    w3i version: the custom loading screen is a printable path (…LoadingScreen….mdx / .blp / .dds / …), and the
    loading text/title/subtitle are the null-terminated strings right after it (TRIGSTR refs or empty)."""
    data = arc.read("war3map.w3i") or b""
    m = re.search(rb"[ -~]*LoadingScreen[ -~]*\.\w{2,4}", data) or re.search(rb"[ -~]+\.(?:mdx|blp|dds|tga|png)", data)
    if not m:
        return "", None
    img = m.group(0).decode("latin1")
    p = data.index(b"\0", m.start()) + 1                      # after the path string
    tsid = None
    for _ in range(3):                                       # text, title, subtitle
        e = data.index(b"\0", p)
        hit = re.fullmatch(rb"TRIGSTR_(\d+)", data[p:e])
        if hit and tsid is None:
            tsid = int(hit.group(1))
        p = e + 1
    return img, tsid


def find_loading_dds(camp_files, mdx):
    """The real loading-screen image is a .dds in the campaign archive (the .mdx just wraps it). From the .mdx name
    (…\\WC2Human01LS.mdx) find the matching .dds (…\\WC2HUMAN01.dds), ignoring the per-locale copies."""
    if not mdx:
        return ""
    cand = re.sub(r"ls$", "", os.path.splitext(os.path.basename(mdx))[0], flags=re.I).lower()
    for low, orig in camp_files:
        if low.endswith(".dds") and "loadingscreen" in low and "_locales" not in low and cand and cand in low:
            return orig
    return ""


def _dds_decode_full(data):
    """Decode a DXT1/3/5 .dds to (w, h, full RGB bytes) with real per-texel colours — stdlib only (no Pillow).
    Returns (0, 0, b"") if the data is not a supported .dds."""
    if not data or data[:4] != b"DDS ":
        return 0, 0, b""
    h, w = struct.unpack_from("<II", data, 12)
    fourcc = data[84:88]
    if fourcc == b"DXT1":
        bs, coff = 8, 0
    elif fourcc in (b"DXT3", b"DXT5"):
        bs, coff = 16, 8
    else:
        return 0, 0, b""
    if not w or not h:
        return 0, 0, b""
    bw, bh = (w + 3) // 4, (h + 3) // 4
    full = bytearray(w * h * 3)
    unpack = struct.unpack_from
    o = 128

    def c565(c):
        r, g, b = (c >> 11) & 31, (c >> 5) & 63, c & 31
        return (r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)

    for by in range(bh):
        for bx in range(bw):
            co = o + coff
            c0, c1 = unpack("<HH", data, co)
            bits = unpack("<I", data, co + 4)[0]
            o += bs
            r0, g0, b0 = c565(c0)
            r1, g1, b1 = c565(c1)
            if c0 > c1:
                pal = ((r0, g0, b0), (r1, g1, b1),
                       ((2 * r0 + r1) // 3, (2 * g0 + g1) // 3, (2 * b0 + b1) // 3),
                       ((r0 + 2 * r1) // 3, (g0 + 2 * g1) // 3, (b0 + 2 * b1) // 3))
            else:
                pal = ((r0, g0, b0), (r1, g1, b1),
                       ((r0 + r1) // 2, (g0 + g1) // 2, (b0 + b1) // 2), (0, 0, 0))
            x0, y0 = bx * 4, by * 4
            for t in range(16):
                px, py = x0 + (t & 3), y0 + (t >> 2)
                if px < w and py < h:
                    r, g, b = pal[(bits >> (2 * t)) & 3]
                    i = (py * w + px) * 3
                    full[i], full[i + 1], full[i + 2] = r, g, b
    return w, h, full


def box_resize_rgb(w, h, full, target_w):
    """Box-filter downscale a raw RGB image to about `target_w` wide, aspect kept: each output pixel is the AVERAGE of
    the source pixels under it, so text stays crisp (not the jagged nearest-pixel look). Returns (ow, oh, rgb bytes).
    If target_w >= w the source is returned unchanged."""
    ow = max(1, min(int(target_w), w))
    oh = max(1, round(h * ow / w))
    if ow == w and oh == h:
        return w, h, bytes(full)
    out = bytearray(ow * oh * 3)
    xspan = [(ox * w // ow, max(ox * w // ow + 1, (ox + 1) * w // ow)) for ox in range(ow)]
    for oy in range(oh):
        y0 = oy * h // oh
        y1 = max(y0 + 1, (oy + 1) * h // oh)
        for ox in range(ow):
            x0, x1 = xspan[ox]
            r = g = b = cnt = 0
            for yy in range(y0, y1):
                base = (yy * w + x0) * 3
                for _ in range(x0, x1):
                    r += full[base]
                    g += full[base + 1]
                    b += full[base + 2]
                    base += 3
                    cnt += 1
            oi = (oy * ow + ox) * 3
            out[oi], out[oi + 1], out[oi + 2] = r // cnt, g // cnt, b // cnt
    return ow, oh, bytes(out)


def rgb_to_ppm(w, h, rgb):
    return b"P6\n%d %d\n255\n" % (w, h) + bytes(rgb)


def png_encode(w, h, rgb):
    """A minimal PNG (8-bit RGB, no interlace, filter 0 on every row) — stdlib zlib only, no Pillow."""
    import zlib

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff)

    raw = bytearray()
    row = w * 3
    for y in range(h):
        raw.append(0)                                        # filter type 0 (None) — keeps png_decode trivial
        raw += rgb[y * row:(y + 1) * row]
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def png_decode(data):
    """Decode a PNG written by png_encode (8-bit RGB, filter 0). Returns (w, h, rgb bytes), or (0, 0, b"") if it is not
    that simple form. Not a general PNG reader — only for our own cache files."""
    import zlib
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return 0, 0, b""
    w = h = None
    idat = bytearray()
    i = 8
    while i + 8 <= len(data):
        ln = struct.unpack_from(">I", data, i)[0]
        tag = data[i + 4:i + 8]
        body = data[i + 8:i + 8 + ln]
        if tag == b"IHDR":
            w, h, depth, ctype = struct.unpack_from(">IIBB", body, 0)
            if depth != 8 or ctype != 2:
                return 0, 0, b""
        elif tag == b"IDAT":
            idat += body
        elif tag == b"IEND":
            break
        i += 12 + ln
    if not w:
        return 0, 0, b""
    raw = zlib.decompress(bytes(idat))
    row = w * 3
    out = bytearray(w * h * 3)
    for y in range(h):
        src = y * (row + 1)
        if raw[src] != 0:                                    # a filtered row — not our format
            return 0, 0, b""
        out[y * row:(y + 1) * row] = raw[src + 1:src + 1 + row]
    return w, h, bytes(out)


def dds_image_ppm(data, target_w=820):
    """Decode a DXT1/3/5 .dds and box-filter downscale to about `target_w` wide, returning a PPM (raw bytes). Stdlib
    only (no Pillow). Returns b"" if the data is not a supported .dds."""
    w, h, full = _dds_decode_full(data)
    if not w:
        return b""
    ow, oh, rgb = box_resize_rgb(w, h, full, target_w)
    return rgb_to_ppm(ow, oh, rgb)


MSG_TAG_RE = re.compile(r"^\s*\|c[0-9a-fA-F]{8}([A-Z][A-Z0-9 '!/.\-]{1,30}?)\|r")


def message_tag(text):
    """The label of a colour-coded on-screen message, generically: '|cff32cd32HINT|r Kurdran…' -> 'HINT',
    '|cff87ceebREINFORCEMENT|r …' -> 'REINFORCEMENT', '|cffffcc00TECHTREE UNLOCKED|r …' -> 'TECHTREE UNLOCKED'.
    Works for any campaign (any |cAARRGGBB<CAPS>|r prefix); returns '' when the text is not a tagged message."""
    m = MSG_TAG_RE.match(text or "")
    return m.group(1).strip() if m else ""


# ----------------------------------------------------------------------------------------- public API
def _str_entry(reg, S):
    return {str(i): {"text": S[i], "place": reg.place.get(i, ("other", ""))[0],
                     "detail": reg.place.get(i, ("", ""))[1]} for i in sorted(S)}


def extract(w3n, progress=None):
    """Read a .w3n and return the data model. `progress(done, total, label)` is called as each map is parsed."""
    camp = MpqArchive(w3n)
    camp_name, titles = mission_titles(camp)
    cS = read_wts_bytes(camp.read("war3campaign.wts"))
    if progress:
        progress(0, 0, "Campaign strings")
    creg = classify_campaign(camp, cS)

    chapters = w3f_chapter_titles(camp)                      # {map: (subtitle sid, title sid)} in campaign WTS
    camp_files = [(f.lower(), f) for f in (camp.read("(listfile)") or b"").decode("latin1").replace("\r", "\n").split("\n") if f.strip()]

    maps = [m for m in titles if m != "TestMap"]
    data_maps = []
    for idx, name in enumerate(maps):
        if progress:
            progress(idx, len(maps), name)
        try:
            mp = Map(camp, name + ".w3x")
        except Exception:
            continue
        reg, story, quests = classify_map(mp)
        pair = tuple(titles.get(name, ("", name))) + ("", "")
        small, big = pair[0], pair[1]
        counts = dict(reg.counts())
        # a cinematic map (cutscene): no quests, but it does play a storyline — only Storyline text + skip Buttons matter
        cinematic = counts.get("quests", 0) == 0 and counts.get("fragments", 0) > 0
        # loading screen: title/subtitle live in the campaign .w3f (campaign WTS), the loading text in war3map.w3i
        # (map WTS); the picture is a .dds inside the campaign archive, previewed as a tiny base64 PPM.
        img_mdx, text_sid = loading_from_w3i(mp.arc)
        dds = find_loading_dds(camp_files, img_mdx)
        sub_sid, title_sid = chapters.get(name, (None, None))
        # the picture is decoded on demand from `image_dds` (at the panel's width), so it is not baked into the cache
        loading = {"image_mdx": img_mdx, "image_dds": dds,
                   "title_sid": title_sid, "subtitle_sid": sub_sid, "text_sid": text_sid}
        data_maps.append({"map": name, "label": small or name, "title": big or name,
                          "strings": _str_entry(reg, mp.S), "counts": counts, "cinematic": cinematic,
                          "story": story, "quests": quests, "loading": loading})
    if progress:
        progress(len(maps), len(maps), "done")
    return {"campaign": camp_name, "source": os.path.basename(w3n), "maps": data_maps,
            "campaign_strings": _str_entry(creg, cS)}


if __name__ == "__main__":
    import json
    import sys
    import time
    t = time.time()
    data = extract(sys.argv[1], progress=lambda d, n, lbl: print("  [%d/%d] %s" % (d, n, lbl), file=sys.stderr))
    out = sys.argv[2] if len(sys.argv) > 2 else None
    txt = json.dumps(data, ensure_ascii=False, indent=1)
    if out:
        open(out, "w", encoding="utf-8").write(txt)
    print("%s · %d maps · %d campaign strings · %.1fs"
          % (data["campaign"], len(data["maps"]), len(data["campaign_strings"]), time.time() - t), file=sys.stderr)
