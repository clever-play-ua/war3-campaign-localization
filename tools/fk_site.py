"""Forsaken Kingdom: one-page campaign site — mission list, then per mission the dialogue in story order (scenes with
speaker icons) and a Quests tab with every text tied to each quest. Also writes a JSON with all ids (string ids,
recording labels, trigger names) as the base for a later translation editor (pick languages, edit, mark checked, export).

    python tools/fk_site.py --maps <dir with <Map>.files> --lua <dir with <Map>.lua>   (or set FK_WORK to their parent)
        [--campaign 000_The_Last_Days_of_Lordaeron] [--locale enUS] [--game "F:/Games/Warcraft III"] [--icons hd|de]
        [--fragment] [--out FK/site/<campaign>.html] [--data FK/site/<campaign>.json]

--maps: the decrypted maps (war3map.wtg for trigger categories, war3map.w3u for map-only units); --lua: the decompiled
scripts. Both live outside the repo (account-bound data).

Dialogue: conversation.json lines. Story order: HumanRE01 uses fk_clean.ORDER (checked against its script); the other maps
sort transmissions by their recording number (T010, T020, ... are written in story order) and put each cinematic where
its script starts it (ANCHORS, worked out from which trigger queues the cinematic and which transmissions it queues around
it). Lines whose trigger is marked "NOT USED" go to an appendix.
Quests: CreateQuestBJ in the Lua script; a quest's triggers are its World Editor category (war3map.wtg); texts of each
trigger in order (quest messages, quest log changes, leaderboard, timers, dialogue, also of transmission triggers it
queues).
"""
import argparse, collections, glob, json, os, re

from dialogue_page import (Icons, Cast, PHASE_RANK, campaign_document, block_html, merge_objects, name_class, phase_name,
                           quest_cards, quest_defs, quest_status, read_w3u, scan_wtg, trigger_var, ui_text, webp)
from fk_clean import ORDER, REC, blizzard_lines, ordered_lines
from fk_extract import FACE, read_wts
from fk_html import KIND, speakers

WORK = os.environ.get("FK_WORK", "")    # folder holding fk/<Map>.files (decrypted maps) and lua/<Map>.lua

# Cinematic (C/M) positions on the scale of the transmission numbers, from the scripts (see docstring).
ANCHORS = {
    # Intro; Vengeance after the cult camp (T240-T250) is destroyed; Locked Gate starts "The Rot Within" (T260+);
    # Rivendare right after T420 (voices heard); Civilians when all cogwheels are back (T470); Sacrifice after the
    # Rivendare fight (T600-T610); Outro after T670.
    "HumanRE02": {"C010": 5, "M010": 252, "M015": 255, "C020": 425, "M020": 475, "C030": 615, "M030": 680},
    "HumanRE02Interlude": {"M010": 5},
    # Intro; M020 when the cult at the base is defeated (queued before T030); M030 on entering Andorhal (after T280,
    # before T290); M040 = victory over Ras.
    "HumanRE03": {"M010": 5, "M020": 25, "M030": 285, "M040": 999},
    # Intro; M020 (Ras transformation) plays T130-T160 itself; M030 (the Baron) after T620-T640.
    "HumanRE04": {"M010": 5, "M030": 645},
}
T_SCENE = {"HumanRE04": {"T130": "M020", "T140": "M020", "T150": "M020", "T160": "M020"}}   # T lines inside a cutscene
GROUP_POS = {"HumanRE03": [(r"\bCages\b", 65)]}       # cage rescues happen while visiting the points of interest
NOT_USED = re.compile(r"\bNOT[ _]USED\b", re.I)


# ------------------------------------------------------------------------------------------------- dialogue order
def auto_anchors(lua_path):
    """Cinematic code -> position on the transmission scale, read from the script the way ANCHORS were worked out:
    CinematicStudio.CreateCinematic("A1M1C020") blocks name the Cinematic_<X>_Setup/Cleanup triggers; the trigger that
    queues Cinematic_<X>_..Q.. also queues transmissions: the last one before it (+0.5) or the first one after (-0.5);
    else what the cinematic's own triggers start next (-0.5); else the same one level up. Returns ({code: pos}, notes)."""
    L = open(lua_path, encoding="utf-8").read().splitlines()
    funcs, cur = {}, None
    for no, ln in enumerate(L):
        m = re.match(r"function (\w+)\(", ln)
        if m:
            cur = m.group(1)
            funcs[cur] = []
        elif ln == "end":
            cur = None
        elif cur:
            funcs[cur].append(ln.strip())
    by_var = collections.defaultdict(list)
    for f, body in funcs.items():
        m = re.match(r"Trig_(\w+?)_(Actions|Conditions|Func\w+)$", f)
        if m:
            by_var[m.group(1)].extend(body)
    tnum = lambda var: sorted({int(x) for s in by_var.get(var, []) for x in re.findall(r"gg_snd_\w*?_T(\d+)", s)})
    edges = lambda var: [m.group(2) for s in funcs.get("Trig_%s_Actions" % var, [])
                         for m in [re.search(r"(QueuedTriggerAddBJ|TriggerExecute|EnableTrigger)\(gg_trg_(\w+)", s)] if m]

    def reach(var, depth=2, seen=None):
        seen = seen if seen is not None else set()
        out = []
        for t in edges(var):
            if t not in seen:
                seen.add(t)
                out += tnum(t) + (reach(t, depth - 1, seen) if depth > 1 else [])
        return out

    callers = collections.defaultdict(list)                  # var -> [(caller var, index of the call)]
    for var in by_var:
        for i, t in enumerate(edges(var)):
            callers[t].append((var, i))
    starts = [(i, m.group(1)) for i, ln in enumerate(L) for m in [re.search(r'CreateCinematic\("(\w+)"', ln)] if m]
    out, notes = {}, {}
    for k, (i, name) in enumerate(starts):
        code = re.search(r"([CM]\d{3})$", name)
        if not code:
            continue
        code = code.group(1)
        end = starts[k + 1][0] if k + 1 < len(starts) else i + 1500
        bases = {re.sub(r"_(Setup|Cleanup)\w*$", "", m) for ln in L[i:end] for m in re.findall(r"gg_trg_(\w+)", ln)
                 if re.search(r"_(Setup|Cleanup)", m)}
        mine = [v for v in by_var if any(v.startswith(b) for b in bases)]
        qvars = [v for v in mine if not re.search(r"_(Setup|Cleanup)", v)]
        pos = None
        for level in (0, 1):
            sites = [(c, idx) for q in qvars for c, idx in callers.get(q, [])] if level == 0 else \
                    [(c2, idx2) for q in qvars for c, _ in callers.get(q, []) for c2, idx2 in callers.get(c, [])]
            for c, idx in sites:
                if re.match(r"Initi?ali[sz]ation|Init_", c):
                    pos, why = 1, "started at map start"
                    break
                seq = edges(c)
                before = [n for t in seq[:idx] for n in tnum(t)]
                after = [n for t in seq[idx + 1:] for n in tnum(t)]
                if before:
                    pos, why = max(before) + 0.5, "after T%03d (queued by %s)" % (max(before), c)
                elif after:
                    pos, why = min(after) - 0.5, "before T%03d (queued by %s)" % (min(after), c)
                if pos is not None:
                    break
            if pos is None and level == 0:
                nxt = [n for v in mine for n in reach(v)]
                if nxt:
                    pos, why = min(nxt) - 0.5, "before T%03d (started when the cinematic ends)" % min(nxt)
            if pos is not None:
                break
        if pos is not None:
            out[code], notes[code] = pos, why
    return out, notes


def story(mission_dir, conv_path, mapname, lua_path=None):
    """(played lines in story order, unplayed lines). Lines: fk_clean.blizzard_lines dicts (+ "scene" override)."""
    if mapname in ORDER:
        return ordered_lines(mission_dir, conv_path)[1], []
    lines = blizzard_lines(conv_path, os.path.join(mission_dir, "war3map.wts"))
    anchors = ANCHORS.get(mapname)
    if anchors is None and lua_path and os.path.exists(lua_path):
        anchors = auto_anchors(lua_path)[0]
    anchors, tscene = dict(anchors or {}), T_SCENE.get(mapname, {})
    # cinematics the script gives no clue for: between the known ones by number, the last ones towards the end
    codes = {"%s%03d" % (m.group(1), int(m.group(2))) for x in lines for m in [REC.match(x["label"])]
             if m and m.group(1) in "CM"}
    max_t = max([int(m.group(2)) for x in lines for m in [REC.match(x["label"])] if m and m.group(1) == "T"] or [0])
    known = sorted((int(c[1:]), p) for c, p in anchors.items() if c in codes)
    missing = sorted(codes - set(anchors), key=lambda c: int(c[1:]))
    estimated = set(missing)
    top = max([int(c[1:]) for c in missing] or [0])
    for c in missing:
        n = int(c[1:])
        same = [p for k, p in known if k == n]
        low = [(k, p) for k, p in known if k < n]
        high = [(k, p) for k, p in known if k > n]
        if same:
            anchors[c] = min(same) - 0.25
        elif low and high:
            (lk, lp), (hk, hp) = low[-1], high[0]
            anchors[c] = lp + (hp - lp) * (n - lk) / (hk - lk)
        elif low:
            lk, lp = low[-1]
            anchors[c] = lp + (max_t + 1 - lp) * (n - lk) / max(top - lk, 1)
        elif high:
            hk, hp = high[0]
            anchors[c] = hp * n / (hk + 1)
        else:
            anchors[c] = (max_t + 1) * n / (top + 1)
    # positions are (place, scene code, line number) so two scenes put at the same place never interleave
    played, unplayed, pos, last = [], [], [], (0.0, "", 0.0)
    for i, x in enumerate(lines):
        if NOT_USED.search(x["group"]):
            unplayed.append(x)
            continue
        m = REC.match(x["label"])
        p = None
        if m:
            series, num, sub = m.group(1), int(m.group(2)), int(m.group(3) or 0)
            code = "%s%03d" % (series, num)
            if series == "T":
                p = (float(num), "", float(sub))
                if code in tscene:
                    x = dict(x, scene=tscene[code])
            elif code in anchors:
                p = (float(anchors[code]), code, float(sub))
                if code in estimated:
                    x = dict(x, estimated=True)
        if p is None:
            for pat, gp in GROUP_POS.get(mapname, []):
                if re.search(pat, x["group"]):
                    p = (float(gp), "", 0.0)
        if p is None:                                 # keep it right after the line before it in Blizzard's list
            p = (last[0], last[1], last[2] + 0.0001 * (i + 1) / len(lines))
        last = p if m else last
        played.append(x)
        pos.append((p, i))
    order = sorted(range(len(played)), key=lambda k: pos[k])
    return [played[k] for k in order], unplayed


def scene_blocks(lines):
    """Blocks: each cinematic/cutscene recording its own block, gameplay transmissions merged."""
    out, key = [], None
    for x in lines:
        if x.get("scene"):
            key = (x["scene"][0], x["scene"])
        else:
            m = REC.match(x["label"])
            if m:
                key = ("T", None) if m.group(1) == "T" else (m.group(1), ("≈ " if x.get("estimated") else "") +
                                                             "%s%03d" % (m.group(1), int(m.group(2))))
            elif key is None:
                key = ("T", None)
        if not out or out[-1]["key"] != key:
            out.append({"key": key, "lines": []})
        out[-1]["lines"].append(x)
    return out


# ----------------------------------------------------------------------------------------------------- Lua quests
class LuaMap:
    """Decompiled war3map.lua of a Blizzard map + its strings/conversation, with the interface dialogue_page.quest_cards
    uses: quests(), quest_steps(q), string(ref), subtitle(snd)."""

    def __init__(self, lua_path, wts, conv_path, wtg_bytes, qi_map=None):
        self.lines = open(lua_path, encoding="utf-8").read().splitlines()
        self.S = wts
        self.qi_map = qi_map                         # position of the map in its chapter (table-driven journal)
        self.funcs, cur = {}, None
        for no, ln in enumerate(self.lines, 1):
            m = re.match(r"function (\w+)\(", ln)
            if m:
                cur = m.group(1)
                self.funcs[cur] = []
            elif ln == "end":
                cur = None
            elif cur:
                self.funcs[cur].append((no, ln.strip()))
        self.wtg = scan_wtg(wtg_bytes)
        self.trig_of_var = {trigger_var(n): n for n in self.wtg}
        self.actions, self.trig_line = {}, {}
        for f, body in self.funcs.items():
            for no, s in body:
                m = re.match(r"TriggerAddAction\(gg_trg_(\w+),\s*(\w+)\)", s)
                if m and m.group(2) in self.funcs:
                    t = self.trig_of_var.get(m.group(1), m.group(1))
                    self.actions[t] = m.group(2)
                    self.trig_line[t] = self.funcs[m.group(2)][0][0] if self.funcs[m.group(2)] else no
        self.sound = {}
        conv = json.load(open(conv_path, encoding="utf-8"))["conversation"]
        for es in conv.values():
            for e in es:
                lab = e.get("animationLabel") or os.path.splitext(os.path.basename(e.get("soundFile") or ""))[0]
                self.sound.setdefault(re.sub(r"\W", "_", lab), e)

    def _assignments(self):
        """udg_ string variables -> [(line, expression)] in file order (main campaign builds quest texts this way:
        udg_MQSecondChanceTitle = StringIdentity("TRIGSTR_3693"), descriptions concatenated with ..)."""
        if not hasattr(self, "_assign"):
            self._assign = collections.defaultdict(list)
            counters = {}                            # udg_X = 5 / udg_X = udg_X + 1, carried on from function to
            for body in self.funcs.values():         # function in file order (QM_Data_Undercity, ..._Villages, ...)
                for no, s in body:
                    m = re.match(r"(udg_\w+)\s*=\s*(-?\d+)$", s)
                    if m:
                        counters[m.group(1)] = int(m.group(2))
                        continue
                    m = re.match(r"(udg_\w+)\s*=\s*\1\s*\+\s*(\d+)$", s)
                    if m and m.group(1) in counters:
                        counters[m.group(1)] += int(m.group(2))
                        continue
                    m = re.match(r"(udg_\w+)\[(udg_\w+)\]\s*=\s*(.+)$", s)
                    if m and m.group(2) in counters:  # array filled through a counter (QM_ExternalizedStrings)
                        self._assign["%s[%d]" % (m.group(1), counters[m.group(2)])].append((no, m.group(3)))
                        continue
                    m = re.match(r'(udg_\w+(?:\[\d+\])?)\s*=\s*(.+)$', s)
                    if m and ('"' in m.group(2) or ".." in m.group(2) or m.group(2).startswith("udg_")):
                        self._assign[m.group(1)].append((no, m.group(2)))
            for v in self._assign.values():
                v.sort()
        return self._assign

    def eval_var(self, var, depth=0):
        """Value of a string variable after all its assignments in file order -> (text, [string ids])."""
        val, ids = "", []
        if depth > 5:
            return val, ids
        for _, expr in self._assignments().get(var, []):
            out, out_ids = "", []
            for part in re.split(r'\s*\.\.\s*(?=(?:[^"]*"[^"]*")*[^"]*$)', expr):
                part = part.strip()
                m = re.fullmatch(r'(?:StringIdentity\(|GetLocalizedString\()?"(TRIGSTR_\d+)"\)?', part)
                if part == var:
                    out, out_ids = out + val, out_ids + ids
                elif m:
                    out += self.S.get(int(m.group(1)[8:]), "")
                    out_ids.append(int(m.group(1)[8:]))
                elif re.fullmatch(r'"(?:[^"\\]|\\.)*"', part):
                    out += part[1:-1].replace("\\n", "\n").replace('\\"', '"').replace("\\\\", "\\")
                elif re.fullmatch(r"udg_\w+(?:\[\d+\])?", part):
                    t, i = self.eval_var(part, depth + 1)
                    out, out_ids = out + t, out_ids + i
                else:
                    out += "…"
            val, ids = out, out_ids
        return val, ids

    def string(self, ref):
        if isinstance(ref, str) and ref.startswith("TRIGSTR_"):
            return int(ref[8:]), self.S.get(int(ref[8:]))
        if isinstance(ref, str) and ref.startswith("udg_"):
            text, ids = self.eval_var(ref)
            return ("+".join(str(i) for i in ids) or None), text
        return None, ref

    def subtitle(self, snd):
        e = self.sound.get(snd[len("gg_snd_"):], {})
        if e.get("trigstr"):
            return self.string(e["name"])[1] or "", self.string(e["text"])[1] or "", self.string(e["text"])[0], "no voice"
        name = self.S.get(e.get("speakerNameId"))
        text = FACE.sub("", self.S.get(e.get("dialogueId"), "")).strip()
        return name or "", text, e.get("dialogueId"), e.get("animationLabel") or ""

    def unit_of(self, snd):
        return self.sound.get(snd[len("gg_snd_"):], {}).get("speakerUnitID")

    def trigger_text(self, trig):
        var = trigger_var(trig)
        return "\n".join(s for f, body in self.funcs.items() if f.startswith("Trig_%s_" % var) for _, s in body)

    def qi_quests(self):
        """Chapter 2 quest journal: Lua table QI_QuestDataByMap = {[1] = {name = "Map 1", quests = {{key = "UC_MQ_01_..",
        questType = .., title = function() return udg_QM_ExternalizedStrings[1] end, icon = "..", requirements = {{text =
        function() return udg_QM_ExternalizedStrings[3] end}, ..}}, ..}}, ..}. Every map of the chapter carries the whole
        table; entry N = the N-th map of the chapter (hub 1, then its areas in order: UC = Undercity hub, FV = villages,
        entry 4 empty = Blackrock Encampment, ...). Progress runs inside the journal code, so no per-trigger texts."""
        text = "\n".join(self.lines)
        i = text.find("QI_QuestDataByMap = {")
        if i < 0 or not self.qi_map:
            return []
        depth, j = 0, text.index("{", i)
        for k in range(j, len(text)):
            depth += {"{": 1, "}": -1}.get(text[k], 0)
            if depth == 0:
                break
        block = text[j:k + 1]
        starts = [(m.start(), int(m.group(1))) for m in re.finditer(r"\[(\d+)\] = \{\s*name = ", block)]
        part = next((block[s:(starts[n + 1][0] if n + 1 < len(starts) else len(block))]
                     for n, (s, idx) in enumerate(starts) if idx == self.qi_map), "")
        block = part
        out = []
        for m in re.finditer(r'key = "([^"]+)"', block):
            nxt = block.find('key = "', m.end())
            body = block[m.start(): nxt if nxt > 0 else len(block)]
            ext = lambda field: (re.search(field + r" = function\(\)\s*return (udg_\w+\[\d+\])", body) or [None, ""])[1]
            req = body[body.find("requirements = {"):] if "requirements = {" in body else ""
            out.append({"var": m.group(1), "key": m.group(1), "line": 0,
                        "type": (re.search(r"questType = (bj_QUESTTYPE_\w+)", body) or [None, "bj_QUESTTYPE_REQ_DISCOVERED"])[1],
                        "title": ext("title"), "desc": ext("description"),
                        "icon": (re.search(r'icon = "([^"]*)"', body) or [None, ""])[1].replace("\\\\", "\\"),
                        "items": [{"var": None, "text": r} for r in
                                  re.findall(r"text = function\(\)\s*return (udg_\w+\[\d+\])", req)]})
        return out

    def quests(self):
        if hasattr(self, "_quests"):
            return self._quests
        out, seen = [], set()
        defs = quest_defs(sorted((no, s) for body in self.funcs.values() for no, s in body))
        if not any(q["title"].startswith(("TRIGSTR_", "udg_")) and "[" not in q["title"] for q in defs):
            defs = self.qi_quests() or defs           # chapter 2: table-driven quests, one generic CreateQuestBJ
        for q in defs:
            if q["icon"].startswith("udg_"):
                q["icon"] = self.eval_var(q["icon"])[0].replace("\\\\", "\\")
            key = self.string(q["title"])[1] or q["title"]
            if key not in seen:                      # some quests are created again by checkpoint/reload triggers
                seen.add(key)
                texts, items = set(), []
                for it in q["items"]:                # ... and so are their requirements
                    t = self.string(it["text"])[1] or it["text"]
                    if t not in texts:
                        texts.add(t)
                        items.append(it)
                q["items"] = items
                out.append(q)
        texts = {t: self.trigger_text(t) for t in self.wtg}
        for q in out:
            if q.get("key"):
                pat = re.compile(re.escape('"%s"' % q["key"]))
            else:
                tokens = [q["var"]] + [it["var"] for it in q["items"] if it["var"]]
                pat = re.compile(r"\b(%s)\b" % "|".join(re.escape(t) for t in tokens if t))
            votes = collections.Counter(self.wtg[t] for t, text in texts.items()
                                        if self.wtg[t] and "CreateQuestBJ" not in text and pat.search(text))
            q["category"] = votes.most_common(1)[0][0] if votes else None
            q["triggers"] = sorted((t for t, c in self.wtg.items() if c == q["category"] and t in self.actions),
                                   key=lambda t: self.trig_line.get(t, 0))
        self._quests = out
        return out

    def events(self, trig, q, depth=0, seen=None):
        seen = seen if seen is not None else set()
        out = []
        for no, s in self.funcs.get(self.actions.get(trig, ""), []):
            m = re.search(r"PlayDialogueFromSpeaker(?:Type)?Ex\(.*?(gg_snd_\w+)", s)
            if m:
                out.append(("line", no, trig, m.group(1), self.unit_of(m.group(1))))
                continue
            m = re.search(r'TransmissionFromUnitWithNameBJ\([^,]+,\s*[^,]+,\s*"(TRIGSTR_\d+)",\s*(\w+),\s*"(TRIGSTR_\d+)"', s)
            if m:
                snd = m.group(2) if m.group(2).startswith("gg_snd_") and m.group(2)[7:] in self.sound else None
                if not snd:
                    snd = "gg_snd_trigstr_" + m.group(3)[8:]
                    self.sound[snd[7:]] = {"trigstr": True, "name": m.group(1), "text": m.group(3)}
                out.append(("line", no, trig, snd, self.unit_of(snd)))
                continue
            ui = ui_text(s)
            if ui:
                sid, text = self.string(ui[1])
                out.append(("ui", no, trig, ui[0], text or "", sid))
                continue
            st = quest_status(s, q, self.string)
            if st:
                out.append(("status", no, trig, st))
                continue
            m = re.search(r"(?:QueuedTriggerAddBJ|TriggerExecute)\(gg_trg_(\w+)", s)
            if m and depth < 1:
                t = self.trig_of_var.get(m.group(1), m.group(1))
                if t not in q["triggers"] and t not in seen:
                    seen.add(t)
                    out.extend(e for e in self.events(t, q, depth + 1, seen) if e[0] in ("line", "ui"))
        return out

    def quest_steps(self, q):
        out = []
        for trig in q["triggers"]:
            if re.search(r"\bDebug\b", trig):           # developers' test triggers
                continue
            evs = [e for e in self.events(trig, q) if not (e[0] == "ui" and not (e[4] or "").strip())]
            # (messages built at run time by the main campaign's quest journal have no static text)
            if any(e[0] in ("line", "ui") for e in evs):
                out.append((trig, phase_name(trig), evs))
        return out


# ----------------------------------------------------------------------------------------------------------- build
def heroes_section(units, game, style, locale):
    """Hero views (texts from the game's string files, see fk_heroes.py) and their JSON."""
    import fk_heroes
    gs = fk_heroes.GameStrings(game)
    icons = Icons(game, style)
    icon_of = lambda art: (lambda im: webp(im) if im is not None else None)(icons.image(art)) if art else None
    views, data = [], []
    for unit in units:
        h = fk_heroes.hero(gs, unit)
        count = sum(len(f["values"]["enUS"]) if isinstance(f["values"].get("enUS"), list) else 1
                    for s in h["sections"] for f in s["fields"] if "enUS" in f["values"] and "otkey" not in f["key"])
        art = (h["sections"][0]["icon"] if h["sections"] else None) or \
            r"ReplaceableTextures\CommandButtons\BTN%s.blp" % re.sub(r"[^A-Za-z]", "", h["name"] or unit)
        if h["sections"]:
            h["sections"][0]["icon"] = art
        views.append({"slug": "hero-" + unit.lower(), "name": h["name"] or unit, "title": h["title"] or "",
                      "icon": icon_of(art),
                      "cards": fk_heroes.hero_cards(h, gs.ability_data, icon_of, locale), "count": count,
                      "note": "These texts are not in the maps: they come from the game's CampaignUnitStrings.txt and "
                              "CampaignAbilityStrings.txt (one per language). Numbers are filled in from the game's "
                              "ability data; Show IDs gives the raw text with its <AHhs,DataA1> placeholders, which a "
                              "translation must keep."})
        data.append(h)
    return views, data


CONFIG = {
    "000_The_Last_Days_of_Lordaeron": {
        "title_key": "CAMP_HUMANRE_NAME", "eyebrow": "Forsaken Kingdom · Prequel", "heroes": ["Hctl", "Hctr", "Hjsm"],
        "side": "human",
        "intro": "Every mission of the prequel campaign in story order: the spoken lines scene by scene, and each quest "
                 "with all of its texts. Pick a mission to start."},
    "001_Forsaken_Kingdom": {
        "title_key": "CAMP_UNDEADRE_NAME", "eyebrow": "Forsaken Kingdom · Main campaign", "heroes": ["Ugrk", "Uany", "Hleo"],
        "side": "undead",
        "intro": "Every map of the main campaign: the hub of each chapter and the areas it opens, with the spoken lines "
                 "scene by scene and each quest with all of its texts. Pick a map to start."},
}
MAPNAME = re.compile(r"^\d+_((?:HumanRE|UndeadRE)\d+(?:Interlude|a|b)?(?:_\d\d)?)_")


def map_labels(mapnames):
    """Map names -> (label, number): HumanRE01 "Mission 1"; UndeadRE01 "Chapter 1" and its areas UndeadRE01_02..
    "Chapter 1 · Area" 1.1, 1.2...; UndeadRE03a/b chapter 3 and its second part; interludes "Interlude"."""
    out, mission, chapter, sub = {}, 0, None, 0
    for m in mapnames:
        if "Interlude" in m:
            out[m] = ("Interlude", "•")
            continue
        g = re.match(r"(HumanRE|UndeadRE)(\d+)([ab])?(?:_(\d\d))?$", m)
        if g.group(1) == "HumanRE":
            mission += 1
            out[m] = ("Mission %d" % mission, str(mission))
            continue
        ch = int(g.group(2))
        if g.group(4) or g.group(3) == "b":
            sub += 1
            out[m] = ("Chapter %d · Area" % ch, "%d.%d" % (ch, sub))
        else:
            chapter, sub = ch, 0
            out[m] = ("Chapter %d" % ch, str(ch))
    return out


def build(campaign, locale, maps_dir, lua_dir, game, style, fragment, heroes=None):
    cfg = CONFIG.get(campaign, CONFIG["000_The_Last_Days_of_Lordaeron"])
    heroes = cfg["heroes"] if heroes is None else heroes
    side = cfg["side"]
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FK")
    folders = sorted(glob.glob(os.path.join(root, "enUS", campaign, "*", "conversation.json")))
    registry, missions, data, report, quest_pairs = {}, [], [], [], []
    camp_title = re.search(r'%s\s+"([^"]*)"' % cfg["title_key"],
                           open(os.path.join(root, locale, "GLOBAL", "GlobalStrings_FK.fdf.txt"), encoding="utf-8").read())
    camp_title = camp_title.group(1) if camp_title else campaign.split("_", 1)[1].replace("_", " ")
    labels = map_labels([MAPNAME.match(os.path.basename(os.path.dirname(c))).group(1) for c in folders])
    for conv in folders:
        folder = os.path.basename(os.path.dirname(conv))
        mapname = MAPNAME.match(folder).group(1)
        mdir = os.path.join(root, locale, campaign, folder)
        en_dir = os.path.join(root, "enUS", campaign, folder)
        title = json.load(open(os.path.join(mdir, "dialogue.json"), encoding="utf-8"))["title"]
        label, number = labels[mapname]
        lua = os.path.join(lua_dir, mapname + ".lua")
        played, unplayed = story(mdir, conv, mapname, lua)
        en_played = played if locale == "enUS" else story(en_dir, conv, mapname, lua)[0]
        names, unit_of, fixed = speakers(played, en_played)
        files = os.path.join(maps_dir, mapname + ".files")
        objects = merge_objects(*[read_w3u(os.path.join(files, f)) for f in ("war3map.w3u", "war3mapSkin.w3u")
                                  if os.path.exists(os.path.join(files, f))])
        icons = Icons(game, style, objects)
        cast = Cast(registry)                        # slugs and icons shared by all missions of the page
        for n in list(names) + [x["speaker"] or "?" for x in unplayed]:
            icon = None
            if n not in registry:
                u = unit_of.get(n) or next((x["unit"] for x in unplayed if x["speaker"] == n), None)
                im, how = icons.lookup(u) if u else (None, "no unit")
                if im is None:                       # no skin data for the unit (Leonid, Hleo): BTN<Name>
                    im = icons.image(r"ReplaceableTextures\CommandButtons\BTN%s.blp" % re.sub(r"[^A-Za-z]", "", n))
                    how = "by name" if im is not None else how
                icon = webp(im) if im is not None else None
                report.append("%-18s %-20s %-5s %s" % (mapname, n, u, how))
            cast.register(n, name_class(unit_of.get(n), side), icon)

        ids = lambda x: "%s · string %s · name %s" % (x["label"], x["string_id"], x["speaker_string_id"])
        blocks, scenes_json = [], []
        for sc in scene_blocks([dict(x, name=n) for x, n in zip(played, names)]):
            series, code = sc["key"]
            blocks.append(block_html(cast, KIND[series], code, series in ("C", "M"),
                                     [(x["name"], x["text"], ids(x)) for x in sc["lines"]]))
            scenes_json.append({"kind": KIND[series], "code": code and code.replace("≈ ", ""),
                                "placement": "estimated" if code and code.startswith("≈") else "script", "lines": [
                {"label": x["label"], "string_id": x["string_id"], "speaker_string_id": x["speaker_string_id"],
                 "unit": x["unit"], "speaker": x["name"], "text": x["text"]} for x in sc["lines"]]})
        dialogue = "\n".join(blocks)
        if unplayed:
            dialogue += ('\n<details class="appendix"><summary>Recorded but not played (%d lines)</summary><p>These '
                         'transmissions are marked "NOT USED" in the map script.</p>\n%s\n</details>' % (
                             len(unplayed), "\n".join(block_html(cast, "Gameplay", None, False, [
                                 (x["speaker"] or "?", x["text"], ids(x)) for x in unplayed], played=False))))

        pairs = []                                   # (title text, has texts, card html, json) per quest of this map
        wtg = os.path.join(files, "war3map.wtg")
        if os.path.exists(lua) and os.path.exists(wtg):
            family = [MAPNAME.match(os.path.basename(os.path.dirname(c))).group(1) for c in folders]
            family = [x for x in family if x.split("_")[0] == mapname.split("_")[0]]
            mp = LuaMap(lua, read_wts(os.path.join(mdir, "war3map.wts")), conv, open(wtg, "rb").read(),
                        qi_map=family.index(mapname) + 1)
            cards = quest_cards(mp, cast, icons, None, lambda u: name_class(u, side))
            for q, card in zip(mp.quests(), cards):
                steps = sorted(mp.quest_steps(q), key=lambda p: PHASE_RANK.get(p[1], 1))
                pairs.append((mp.string(q["title"])[1] or q["title"], bool(steps), card, {
                    "var": q["var"], "type": q["type"], "category": q["category"], "icon": q["icon"],
                    "title_id": mp.string(q["title"])[0], "description_id": mp.string(q["desc"])[0],
                    "requirements": [{"var": it["var"], "string_id": mp.string(it["text"])[0]} for it in q["items"]],
                    "phases": [{"trigger": t, "phase": ph, "steps": [
                        {"type": "line", "sound": e[3], "label": mp.subtitle(e[3])[3], "string_id": mp.subtitle(e[3])[2]}
                        if e[0] == "line" else {"type": "ui", "kind": e[3], "string_id": e[5]} if e[0] == "ui"
                        else {"type": "status", "text": e[3]} for e in evs]} for t, ph, evs in steps]}))
        else:
            report.append("%s: no %s or %s, Quests tab empty" % (mapname, lua, wtg))
        quest_pairs.append(pairs)
        missions.append({"slug": mapname.lower(), "label": label, "number": number, "title": title, "cast": cast,
                         "dialogue": dialogue, "quests": "", "quest_count": 0})
        data.append({"map": mapname, "folder": folder, "label": label, "title": title,
                     "wts": "FK/<locale>/%s/%s/war3map.wts" % (campaign, folder), "scenes": scenes_json,
                     "unplayed": [{"label": x["label"], "string_id": x["string_id"], "speaker_string_id": x["speaker_string_id"],
                                   "group": x["group"]} for x in unplayed],
                     "quests": [], "speaker_fixes": fixed})
    # A chapter's maps all create the same quests and carry the same quest triggers (one quest log for the hub and its
    # areas): show each quest once, in the first map where something happens with it, else the first that creates it.
    home = {}
    for i, pairs in enumerate(quest_pairs):
        for t, has, _, _ in pairs:
            if has and t not in home:
                home[t] = i
    for i, pairs in enumerate(quest_pairs):
        for t, has, _, _ in pairs:
            home.setdefault(t, i)
    for i, (m, d, pairs) in enumerate(zip(missions, data, quest_pairs)):
        keep, shown_once = [], set()
        for t, has, card, js in pairs:
            if home.get(t) == i and t not in shown_once:
                shown_once.add(t)
                js["also_created_in"] = [x["map"] for x, p in zip(data, quest_pairs)
                                         if x is not d and any(tt == t for tt, _, _, _ in p)]
                keep.append((card, js))
        m["quests"] = "\n".join(c for c, _ in keep)
        m["quest_count"] = len(keep)
        d["quests"] = [j for _, j in keep]
    hero_views, hero_data = heroes_section(heroes, game, style, locale) if heroes else ([], [])
    doc = campaign_document(
        lang=locale[:2] + "-" + locale[2:], title="%s Script" % camp_title, eyebrow=cfg["eyebrow"],
        heading=camp_title, fragment=fragment, heroes=hero_views, intro=cfg["intro"],
        description="Warcraft III: Reforged, %s: dialogue, quest and hero texts of every map." % cfg["eyebrow"],
        missions=missions,
        notes=["Order follows the mission scripts. Lines from optional encounters and side events can play in a "
               "different order depending on the player's route. A cinematic marked ≈ has no clear place in the "
               "script; it is put between its neighbours by number.",
               "Warcraft III: Reforged — Forsaken Kingdom. Dialogue, quest texts, character names and icons "
               "© Blizzard Entertainment."])
    return doc, {"campaign": campaign, "title": camp_title, "locale": locale,
                 "note": "Text ids refer to war3map.wts of each mission folder; every locale folder uses the same ids. "
                         "Heroes: sections of the game's string files (see tools/fk_heroes.py), all languages.",
                 "missions": data, "heroes": hero_data}, report


# ------------------------------------------------------------------------------------- voice lines and languages
SHORT = {"000_The_Last_Days_of_Lordaeron": "prequel", "001_Forsaken_Kingdom": "main"}    # site folders (/prequel/, /main/)
LOCALE_CODE = {"deDE": "DE", "esES": "ES", "esMX": "MX", "frFR": "FR", "itIT": "IT", "koKR": "KR", "plPL": "PL",
               "ptBR": "PT", "ruRU": "RU", "zhCN": "CN", "zhTW": "TW", "ukUA": "UK"}
DIALOGUE_SOUNDS = "War3.w3mod:_Locales/enUS.w3mod:Sound/Dialogue/"
UNIT_SOUNDS = "War3.w3mod:_Locales/enUS.w3mod:Units/"
# Pre-rendered cinematics (HRE01 C020/C030, HRE02 C030...) have one mixed track per film, no file per line: no player.


def add_voices(doc, game, site_dir):
    """Mini player next to the speaker name of every line whose recording label (first ids part, e.g.
    HRE02-C010-010-GAREK, or the second for quest lines) is an English dialogue file in CASC
    (Sound/Dialogue/HumanRECamp/Human02re/HRE02-C010-010-GAREK.ogg). Re-encoded like the RoA site: MP3 mono 24 kHz
    48 kbit/s in <site>/audio/<map>/<label>.mp3; files already made are reused. -> (doc, number of lines with audio)."""
    import subprocess
    from casc import Casc
    c = Casc(game)
    index = {}
    for prefix in (DIALOGUE_SOUNDS, UNIT_SOUNDS):   # dialogue wins; unit responses (FootmanWarcry1...) after it
        for k in c.root():
            if k.startswith(prefix) and (prefix == DIALOGUE_SOUNDS or k.endswith(".ogg")):
                index.setdefault(k.rsplit("/", 1)[1].rsplit(".", 1)[0].lower(), k)
    made = {}

    def mp3(label):
        if label in made:
            return made[label]
        key = index[label.lower()]
        g = re.match(r"([A-Za-z0-9]+)-", label)       # HRE02, A1M1... (one folder per mission); unit responses
        folder = g.group(1).lower() if g else "units"
        rel = "audio/%s/%s.mp3" % (folder, label)
        path = os.path.join(site_dir, *rel.split("/"))
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(path), exist_ok=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", "pipe:0", "-ac", "1", "-ar", "24000", "-c:a", "libmp3lame",
                            "-b:a", "48k", path], input=c.get(key), check=True)
        sec = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", path],
                                   capture_output=True, text=True, check=True).stdout.strip() or 0)
        made[label] = (rel, sec)
        return made[label]

    count = [0]

    def player(m):
        label = next((p for p in m.group(5).split(" · ")[:2] if p.lower() in index), None)
        if not label:
            return m.group(0)
        rel, sec = mp3(label)
        count[0] += 1
        t = "%d:%02d" % (int(sec) // 60, round(sec) % 60)
        return (m.group(1) + m.group(2) + '<span class="vo" data-src="%s" data-len="%s"><button class="vo-play" '
                'type="button" aria-label="Play line"></button><span class="vo-t">%s</span></span>' % (rel, t, t)
                + m.group(3) + m.group(4) + '<div class="ids">' + m.group(5) + "</div>")
    doc = re.sub(r'(<div class="name[^"]*">)([^<]*)(</div>)((?:(?!<div class="line").)*?)<div class="ids">([^<]*)</div>',
                 player, doc, flags=re.S)
    return doc, count[0]


def write_translations(doc, data, campaign, site_dir):
    """l10n/<short>/<CODE>.json for every locale folder of FK/ and the Ukrainian dialogue_uk.json files:
    {"<map lower>": {string id: text}, "names": {English speaker name: translated}}, limited to the string ids each
    mission view shows (its ids lines: "string N", "name N", "strings N+M"). -> [(code, number of strings)]."""
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FK")
    views = dict(re.findall(r'<section class="view" data-slug="([^"]*)"(.*?)(?=<section class="view" data-slug=|\Z)',
                            doc, flags=re.S))
    shown, names = {}, {}
    for m in data["missions"]:
        slug = m["map"].lower()
        ids = " ".join(re.findall(r'<div class="ids">([^<]*)</div>', views.get(slug, "")))
        shown[slug] = {int(n) for grp in re.findall(r"\b(?:strings?|name|description|requirements) ([\d+, ]+)", ids)
                       for n in re.split(r"[+, ]+", grp) if n}
        names[slug] = {int(n) for n in re.findall(r"\bname (\d+)", ids)}
    folder_of = {m["map"].lower(): m["folder"] for m in data["missions"]}
    en = {s: read_wts(os.path.join(root, "enUS", campaign, f, "war3map.wts")) for s, f in folder_of.items()}
    out_dir = os.path.join(site_dir, "l10n", SHORT.get(campaign, campaign))
    os.makedirs(out_dir, exist_ok=True)
    langs = []
    for loc, code in sorted(LOCALE_CODE.items(), key=lambda x: x[1]):
        res, votes, n = {}, collections.Counter(), 0
        for slug, folder in folder_of.items():
            if loc == "ukUA":
                tr = {}
                for f in glob.glob(os.path.join(root, "ukUA", campaign, folder, "dialogue_uk.json")):
                    tr = {int(k): v["uk"] for k, v in json.load(open(f, encoding="utf-8"))["strings"].items() if v.get("uk")}
            else:
                p = os.path.join(root, loc, campaign, folder, "war3map.wts")
                tr = read_wts(p) if os.path.exists(p) else {}
            # facial-animation tags (["Angry" type=quad ...]...[/"Angry"]) are cut from the English on the page, so
            # from the translations too; the game files and dialogue_uk.json keep them
            tr = {k: re.sub(r"  +", " ", FACE.sub("", v)).strip() for k, v in tr.items()}
            part = {str(k): tr[k] for k in sorted(shown[slug]) if tr.get(k)}
            if part:
                res[slug] = part
                n += len(part)
            for k in names[slug]:
                if tr.get(k) and en[slug].get(k):
                    votes[en[slug][k].strip(), tr[k].strip()] += 1     # majority: HRE01 2903 "Uther" is Landen's
        if n:
            nm = {}
            for (e, t), _ in votes.most_common():
                nm.setdefault(e, t)
            res["names"] = nm
            json.dump(res, open(os.path.join(out_dir, code + ".json"), "w", encoding="utf-8"), ensure_ascii=False,
                      separators=(",", ":"))
            langs.append((code, n))
    return langs


CAMPAIGN_NAMES = [("prequel", "Prequel"), ("main", "Main campaign")]

# Gameplay scenes in the same framed card as cinematics (unframed, a translation row ran into the next line);
# sticky top bar: campaigns, every mission / hero of this one, previous / next, theme.
FK_CSS = """
.scene .lines{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:6px 16px}
.scene:not(.cin) .line{padding:11px 0}
.scene:not(.cin) .line + .line{border-top-color:var(--line)}
.appendix .scene .lines{background:var(--bg)}
.topnav{position:sticky;top:0;z-index:45;background:var(--bg);border-bottom:1px solid var(--line);
box-shadow:0 2px 10px rgba(0,0,0,.12)}
.tn-in{max-width:1240px;margin:0 auto;position:relative;display:flex;justify-content:flex-end;align-items:center;padding:8px 0;
padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px));
font:500 14px/1.2 "Alegreya Sans",system-ui,sans-serif}
.tn-burger{display:inline-flex;flex-direction:column;justify-content:center;align-items:center;gap:4px;width:46px;height:46px;
padding:0;border:2px solid var(--gold);border-radius:50%;background:radial-gradient(circle at 50% 34%,#2b2118,#14100a);
cursor:pointer;box-shadow:0 2px 8px rgba(0,0,0,.45)}
.tn-burger span{display:block;width:20px;height:2.5px;border-radius:2px;background:var(--gold)}
.tn-burger:hover,.topnav.open .tn-burger{box-shadow:0 0 0 3px rgba(217,180,95,.28),0 2px 10px rgba(0,0,0,.45)}
.tn-menu{display:none;position:absolute;top:calc(100% + 6px);right:max(16px,env(safe-area-inset-right,0px));z-index:70;
width:min(380px,94vw);flex-direction:column;align-items:stretch;gap:10px;padding:14px;border:1px solid var(--line);
border-radius:10px;background:var(--bg);box-shadow:0 14px 36px rgba(0,0,0,.42)}
.topnav.open .tn-menu{display:flex}
.tn-menu > *{width:100%}
.tn-menu .tn-home{color:var(--gold);padding:2px 0}
.tn-menu .tn-camps{display:flex}
.tn-menu .tn-camps a{flex:1;text-align:center}
.tn-nav{display:flex;gap:8px;align-items:center}
.tn-menu .tn-go{flex:1 1 auto}
.tn-menu .tn-lang{display:flex}
.tn-menu .tn-langs{flex:1}
.tn-menu .tn-langs summary{justify-content:space-between}
.tn-menu .tl-pop{left:0;right:0;width:auto}
.tn-menu .tn-theme{width:100%}
.tn-menu .ed-bar{display:flex;flex-wrap:wrap;gap:8px}
.tn-menu .ed-nick{flex:1 1 100%}
.tn-in a{color:var(--gold);text-decoration:none}
.tn-in a:hover{text-decoration:underline}
.tn-camps{display:flex;gap:2px;padding:2px;border:1px solid var(--line);border-radius:7px;background:var(--panel)}
.tn-camps a{padding:4px 9px;border-radius:5px;color:var(--muted)}
.tn-camps a[aria-current="page"]{background:var(--gold);color:var(--bg);text-decoration:none}
.tn-go{flex:1 1 220px;min-width:0;max-width:100%;padding:6px 8px;border:1px solid var(--line);border-radius:6px;
background:var(--panel);color:var(--ink);font:500 15px/1.2 "Alegreya Sans",system-ui,sans-serif}
.tn-step{display:inline-grid;place-items:center;min-width:32px;height:32px;border:1px solid var(--line);border-radius:6px;
background:var(--panel);font-size:18px}
.tn-step[aria-disabled="true"]{opacity:.35;pointer-events:none}
.tn-theme{height:32px;padding:0 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);
color:var(--ink);font:500 13px/1 "Alegreya Sans",system-ui,sans-serif;cursor:pointer;white-space:nowrap}
.tn-theme:hover,.tn-step:hover{border-color:var(--gold)}
.tn-go:focus-visible,.tn-theme:focus-visible,.tn-step:focus-visible,.tn-in a:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.wrap{padding-top:28px}
.tn-lang{display:flex;gap:6px;align-items:center;position:relative}
.tn-langs summary{list-style:none;cursor:pointer;height:32px;display:flex;align-items:center;gap:6px;padding:0 10px;
border:1px solid var(--line);border-radius:6px;background:var(--panel);color:var(--ink);font:600 14px/1 "Alegreya Sans",system-ui,sans-serif;white-space:nowrap}
.tn-langs summary::-webkit-details-marker{display:none}
.tn-langs summary::after{content:"\\25BE";color:var(--muted);font-size:12px}
.tn-langs[open] summary,.tn-langs summary:hover{border-color:var(--gold)}
.tn-langs summary:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.tl-pop{position:absolute;right:0;top:38px;z-index:60;width:270px;max-height:70vh;overflow:auto;padding:10px;border:1px solid var(--line);
border-radius:8px;background:var(--panel);box-shadow:0 10px 30px rgba(0,0,0,.35)}
.tl-note{margin:0 0 8px;color:var(--muted);font:500 13px/1.35 "Alegreya Sans",system-ui,sans-serif}
.tl-opt{display:flex;align-items:center;gap:8px;padding:6px 4px;border-radius:5px;cursor:pointer;color:var(--ink);font:500 15px/1.2 "Alegreya Sans",system-ui,sans-serif}
.tl-opt:hover{background:var(--panel2)}
.tl-opt b{min-width:24px;color:var(--gold)}
.tl-opt input{width:16px;height:16px;accent-color:var(--gold)}
.tl-none{margin-top:6px;padding:5px 10px;border:1px solid var(--line);border-radius:5px;background:transparent;color:var(--muted);cursor:pointer;
font:500 13px/1 "Alegreya Sans",system-ui,sans-serif}
.tr-missing{color:var(--muted);font-style:italic;font-size:.9em}
.tr-line .tl,.tr-step .tl{display:inline-block;margin-right:6px;font:700 10px/1 "Alegreya Sans",system-ui,sans-serif;letter-spacing:.08em;color:var(--gold);vertical-align:1px}
.step > .tr-step + .tr-step{border-top:1px dashed var(--line)}
.quest .step{grid-template-columns:minmax(0,1fr);gap:4px}
.tr-q,.step > .tr-step{display:grid;grid-template-columns:44px minmax(0,1fr);gap:12px;align-items:start}
.tr-q{margin:10px 0 0;padding:0;border-left:0;font-size:inherit}
.req li .tr-q{margin:6px 0 4px}
.tr-q .lang-badge,.step > .tr-step .lang-badge{width:44px;height:44px}
.tr-q .lang-badge b,.step > .tr-step .lang-badge b{font-size:16px}
.tr-q .lang-badge i,.step > .tr-step .lang-badge i{font-size:calc(var(--lbs,8px) * .76);max-width:40px}
.quest-head{grid-template-columns:minmax(0,1fr);row-gap:10px}   /* icon on top, texts under it, at every width */
.quest .step > .step-label,.quest .step > div:not(.step-label):not(.tr-step),.quest .step > .tr-step{grid-column:1/-1}
@media (min-width:701px){
body.tr-cols .line .tr-row.tr-extra{grid-column:1/3;grid-row:auto;margin:0;padding-top:10px;border-top:1px dashed var(--line)}
body.tr-cols .line .tr-row.tr-extra::before{display:none}
body.tr-cols .line .tr-row.tr-main{grid-row:1 / span var(--span,1);align-self:stretch;align-content:start;align-items:start}
body.tr-cols .step > .tr-step.tr-extra{grid-column:1;grid-row:auto;padding-top:6px;border-top:1px dashed var(--line)}
body.tr-cols .step > .tr-step.tr-extra::before{display:none}
body.tr-cols .step > .tr-step.tr-main{grid-row:2 / span var(--span,1);border-top:0}}
.ls-select{max-width:190px;padding:6px 8px;border:1px solid var(--line);border-radius:6px;background:var(--panel);
color:var(--ink);font:600 14px/1.2 "Alegreya Sans",system-ui,sans-serif}
.ls-select:focus-visible,.tn-in .ls-layout:focus-visible{outline:2px solid var(--gold);outline-offset:2px}
.tn-in .ls-layout{height:32px;margin:0;padding:0 10px;border:1px solid var(--line);border-radius:6px;background:var(--panel);
color:var(--muted);font:600 13px/1 "Alegreya Sans",system-ui,sans-serif;cursor:pointer;white-space:nowrap}
.tn-in .ls-layout[aria-pressed="true"]{border-color:var(--gold);color:var(--gold)}
@media (max-width:700px){.tn-home{display:none}.tn-go{flex:1 1 100%;order:5}.tn-lang{order:6;flex:1 1 100%}
.tn-langs{flex:1}.tn-langs summary{justify-content:space-between}.tl-pop{left:0;right:auto;width:auto;min-width:240px}}
"""

FK_NAV_JS = """
(function(){
  var root=document.documentElement,tb=document.querySelector('.tn-theme'),order=['','light','dark'],
      word={'':'Auto','light':'Light','dark':'Dark'},icon={'':'\\u25D0','light':'\\u2600','dark':'\\u263E'};
  function theme(t){if(t)root.setAttribute('data-theme',t);else root.removeAttribute('data-theme');
    try{localStorage.setItem('theme',t)}catch(e){}
    if(tb){tb.textContent=icon[t]+' '+word[t];tb.title='Theme: '+word[t]+' (click to change)'}}
  theme(root.getAttribute('data-theme')||'');
  if(tb)tb.addEventListener('click',function(){theme(order[(order.indexOf(root.getAttribute('data-theme')||'')+1)%3])});
  var sel=document.querySelector('.tn-go'),prev=document.querySelector('.tn-prev'),next=document.querySelector('.tn-next');
  if(!sel)return;
  function step(a,o){if(o){a.href='#'+o.value;a.title=o.text;a.removeAttribute('aria-disabled')}
    else{a.removeAttribute('href');a.setAttribute('aria-disabled','true');a.title=''}}
  function sync(){var h=decodeURIComponent(location.hash.slice(1)).replace(/-quests$/,''),o=[].slice.call(sel.options),
      i=o.map(function(x){return x.value}).indexOf(h);if(i<0)i=0;sel.selectedIndex=i;step(prev,o[i-1]);step(next,o[i+1])}
  sel.addEventListener('change',function(){location.hash=sel.value});
  window.addEventListener('hashchange',sync);sync();
})();
"""

FK_BURGER_JS = """
(function(){var nav=document.querySelector('.topnav');if(!nav)return;
  var b=nav.querySelector('.tn-burger');if(!b)return;
  function close(){nav.classList.remove('open');b.setAttribute('aria-expanded','false')}
  b.addEventListener('click',function(e){e.stopPropagation();
    var o=nav.classList.toggle('open');b.setAttribute('aria-expanded',o?'true':'false')});
  document.addEventListener('click',function(e){if(nav.classList.contains('open')&&!nav.contains(e.target))close()});
  document.addEventListener('keydown',function(e){if(e.key==='Escape')close()});
  var go=nav.querySelector('.tn-go');if(go)go.addEventListener('change',close);
  [].forEach.call(nav.querySelectorAll('.tn-home,.tn-camps a'),function(a){a.addEventListener('click',close)});
})();
"""

MAIN_LANG = "UK"          # the translation being made: always shown, right column in "2 col"


def langs_html(langs, names):
    """Reference-language picker: a drop-down of check boxes (code · name in its own language); English and the main
    language are always on. Plus the two-column toggle (handled by site_tr.TR_JS)."""
    boxes = "".join('<label class="tl-opt"><input type="checkbox" value="%s"><b>%s</b> %s</label>' % (c, c, names.get(c, c))
                    for c, _ in langs if c != MAIN_LANG)
    return ('<details class="tn-langs"><summary title="Reference languages shown between English and %s">'
            '<span class="tl-sum">EN + %s</span></summary><div class="tl-pop" role="group" aria-label="Reference languages">'
            '<p class="tl-note">Always shown: <b>EN</b> English and <b>%s</b> %s. Add languages to compare:</p>%s'
            '<button type="button" class="tl-none">Clear</button></div></details>'
            '<button type="button" class="ls-layout" aria-pressed="false" title="Two columns: English and the reference '
            'languages left, %s right">⇆ 2 col</button>' % (MAIN_LANG, MAIN_LANG, MAIN_LANG,
                                                              names.get(MAIN_LANG, MAIN_LANG), boxes, MAIN_LANG))


# English + reference languages (picked, in list order) + the main language under every text with a string id; the
# main language always, with a "no translation yet" mark where it has none. Rows: stacked. "2 col" (CSS): English and
# references left, main language right, spanning their rows (--span).
FK_TR_JS = """
(function(){
  var body=document.body,BASE=body.dataset.l10n||'l10n/',MAIN='%(main)s',cache={},
      checks=[].slice.call(document.querySelectorAll('.tn-langs input[type=checkbox]')),
      sum=document.querySelector('.tl-sum'),box=document.querySelector('.tn-langs');
  function load(c){if(cache[c])return Promise.resolve(cache[c]);
    return fetch(BASE+c+'.json'+(body.dataset.l10nV?'?v='+body.dataset.l10nV:'')).then(function(r){return r.ok?r.json():{}}).catch(function(){return {}}).then(function(d){cache[c]=d;return d})}
  function esc(t){var e=document.createElement('div');e.textContent=t;return e.innerHTML}
  function wc(t){var h=esc(t).replace(/\\|n|\\r?\\n/g,'<br>');
    h=h.replace(/\\|c[0-9a-fA-F]{2}([0-9a-fA-F]{6})(.*?)(\\|r|$)/g,function(m,c,x){
      var r=parseInt(c.slice(0,2),16),g=parseInt(c.slice(2,4),16),b=parseInt(c.slice(4,6),16),k='';
      if(Math.max(r,g,b)-Math.min(r,g,b)<40)k=' m';else if(g>r&&g>=b)k=' g';else if(r>g*1.6&&r>b)k=' r';
      return '<span class="wc'+k+'">'+x+'</span>'});return h.replace(/\\|r/g,'')}
  function badge(c){return '<span class="lang-badge lb-'+c+'" title="'+c+'"><b>'+c+'</b><i></i></span>'}
  function clear(){document.querySelectorAll('.tr-row,.tr-step,.tr-line,.tr-name').forEach(function(n){n.remove()})}
  function render(codes,ds){clear();
    document.querySelectorAll('.ids').forEach(function(ids){var m=/strings? (\\d+)/.exec(ids.textContent);if(!m)return;
      var v=ids.closest('.view'),slug=v&&v.dataset.slug||'',line=ids.closest('.line'),step=ids.closest('.step'),
          msg=step&&step.querySelector(':scope > div > .msg'),got=[],qh=ids.closest('.quest-head');
      if(qh){var tx=ids.textContent,qsub=qh.querySelector('.quest-sub'),qd=qh.querySelector('.quest-desc'),
          parts=[[m[1],qh.querySelector('h3')]],dm=/description ([\\d+, ]+)/.exec(tx),
          rm=/requirements ([\\d, ]+)/.exec(tx);   /* quest head: title, subtitle(s), description body, each requirement */
        if(dm){var dids=dm[1].split(/[+,\\s]+/).filter(Boolean),
            wcs=qsub?[].slice.call(qsub.querySelectorAll('.wc')):[],
            subEn=qsub?(qsub.textContent||'').trim():'',bodyEn=qd?(qd.textContent||'').trim():'';
          dids.forEach(function(did,i){var body=i===dids.length-1;   /* last id = body text; earlier = leading subtitle(s) */
            parts.push([did,body?qd:(qsub||qd),0,body?bodyEn:((wcs[i]&&(wcs[i].textContent||'').trim())||subEn)])})}
        if(rm){var lis=qh.querySelectorAll('.req li');rm[1].split(/,\\s*/).forEach(function(n,i){if(lis[i])parts.push([n,lis[i],1,(lis[i].textContent||'').trim()])})}
        var cur=null,curA=null;
        parts.forEach(function(pt){
          codes.forEach(function(c,i){var t=(ds[i][slug]||{})[pt[0]];if(!t&&c!==MAIN)return;
            var e=document.createElement('div');e.className='tr-line tr-q'+(c===MAIN?' tr-main':' tr-extra');e.lang=c.toLowerCase();
            e.dataset.sid=pt[0];e.dataset.view=slug;var en=pt[3]!=null?pt[3]:(pt[1]?(pt[1].textContent||'').trim():'');if(en)e.dataset.en=en;
            e.innerHTML=badge(c)+'<div class="tr-text">'+(t?wc(t):'<span class="tr-missing">no '+c+' translation yet</span>')+'</div>';
            if(pt[2]){pt[1].appendChild(e)}else{var base=(curA===pt[1]&&cur)?cur:pt[1];base.after(e);cur=e;curA=pt[1]}})});
        return}
      codes.forEach(function(c,i){var d=ds[i],t=(d[slug]||{})[m[1]];if(!t&&c!==MAIN)return;got.push([c,t,d])});
      var extras=got.length-1,anchor=null;
      got.forEach(function(g){var c=g[0],t=g[1],d=g[2],main=c===MAIN,cls=main?' tr-main':' tr-extra',
          txt=t?wc(t):'<span class="tr-missing">no '+c+' translation yet</span>';
        if(line){var nb=line.querySelector('.name'),en=nb?(nb.childNodes[0]&&nb.childNodes[0].nodeType===3?nb.childNodes[0].textContent:nb.textContent).trim():'',
            row=document.createElement('div');row.className='tr-row'+cls;row.lang=c.toLowerCase();
          row.dataset.sid=m[1];row.dataset.view=slug;var _te=line.querySelector('.text');if(_te)row.dataset.en=(_te.textContent||'').trim();
          if(main)row.style.setProperty('--span',extras+1);
          row.innerHTML=badge(c)+'<div><div class="name tr-who">'+esc((d.names&&d.names[en])||en)+'</div><p class="text tr-text">'+txt+'</p></div>';
          line.appendChild(row);return}
        if(msg){var st=document.createElement('div');st.className='tr-step'+cls;st.lang=c.toLowerCase();
          st.dataset.sid=m[1];st.dataset.view=slug;if(msg)st.dataset.en=(msg.textContent||'').trim();
          if(main)st.style.setProperty('--span',extras+1);
          st.innerHTML=badge(c)+'<p class="msg tr-text">'+txt+'</p>';step.appendChild(st);return}
        var holder=ids.parentNode,el=anchor||holder.querySelector('.msg,.text')||holder.querySelector('h3');if(!el)return;
        var p=document.createElement('p');p.className='tr-line'+cls;p.lang=c.toLowerCase();
        p.dataset.sid=m[1];p.dataset.view=slug;if(el)p.dataset.en=(el.textContent||'').trim();
        p.innerHTML='<span class="tl">'+c+'</span>'+txt;el.after(p);anchor=p})});
    var md=ds[codes.length-1];
    document.querySelectorAll('.chip').forEach(function(n){var nm=n.textContent.trim().replace(/\\s*\\d+$/,''),
      t=md.names&&md.names[nm];if(!t||t===nm)return;var s=document.createElement('span');s.className='tr-name';s.textContent=t;
      var sm=n.querySelector('small');if(sm)n.insertBefore(s,sm);else n.appendChild(s)});
    if(window.__afterTrRender)window.__afterTrRender()}
  function chosen(){return checks.filter(function(x){return x.checked}).map(function(x){return x.value})}
  function apply(save){var codes=chosen();
    if(sum)sum.textContent=['EN'].concat(codes).join(' · ')+' + '+MAIN;
    if(save)try{localStorage.setItem('fk-extra',codes.join(','))}catch(e){}
    codes=codes.concat([MAIN]);
    Promise.all(codes.map(load)).then(function(ds){render(codes,ds)})}
  try{var keep=(localStorage.getItem('fk-extra')||'').split(',');checks.forEach(function(x){x.checked=keep.indexOf(x.value)>=0})}catch(e){}
  checks.forEach(function(x){x.addEventListener('change',function(){apply(true)})});
  var none=document.querySelector('.tl-none');
  if(none)none.addEventListener('click',function(){checks.forEach(function(x){x.checked=false});apply(true)});
  document.addEventListener('click',function(e){if(box&&box.open&&!box.contains(e.target))box.open=false});
  apply(false);
})();
""" % {"main": MAIN_LANG}

THEME_HEAD = ('<script>try{var t=localStorage.getItem("theme");if(t)document.documentElement.setAttribute("data-theme",t)}'
              'catch(e){}</script>')


def nav_html(doc, data, campaign, langs):
    """Top bar: all campaigns, this campaign's overview + missions (grouped by chapter) + heroes, prev/next, language
    drop-down + two-column toggle (site_tr.select_html), theme."""
    from site_tr import LANG_NAMES
    esc = lambda t: t.replace("&", "&amp;").replace("<", "&lt;").replace('"', "&quot;")
    me = SHORT.get(campaign, campaign)
    camps = "".join('<a href="../%s/"%s>%s</a>' % (s, ' aria-current="page"' if s == me else "", n)
                    for s, n in CAMPAIGN_NAMES)
    groups, cur = [], None
    for m in data["missions"]:
        head = m["label"].split(" · ")[0] if m["label"].startswith("Chapter") else "Missions"
        if head != cur:
            groups.append((head, []))
            cur = head
        groups[-1][1].append('<option value="%s">%s · %s</option>' % (m["map"].lower(), esc(m["label"]), esc(m["title"])))
    heroes = re.findall(r'<section class="view" data-slug="(hero-[^"]+)" hidden>.*?<h1>(.*?)</h1>', doc, flags=re.S)
    if heroes:
        groups.append(("Heroes", ['<option value="%s">%s</option>' % (s, n) for s, n in heroes]))
    opts = '<option value="">Overview · all missions</option>' + "".join(
        '<optgroup label="%s">%s</optgroup>' % (esc(h), "".join(o)) for h, o in groups)
    from site_editor import toolbar_html
    bar, _modal = toolbar_html(MAIN_LANG)
    # everything lives inside .tn-menu, collapsed behind the burger so the top bar stays out of the way
    return ('<nav class="topnav" aria-label="Site"><div class="tn-in">'
            '<button type="button" class="tn-burger" aria-label="Menu" aria-expanded="false" aria-controls="tnMenu">'
            '<span></span><span></span><span></span></button>'
            '<div class="tn-menu" id="tnMenu">'
            '<a class="tn-home" href="../">&lsaquo; All campaigns</a>'
            '<span class="tn-camps">%s</span>'
            '<div class="tn-nav"><a class="tn-step tn-prev" aria-label="Previous">&lsaquo;</a>'
            '<select class="tn-go" aria-label="Go to mission">%s</select>'
            '<a class="tn-step tn-next" aria-label="Next">&rsaquo;</a></div>'
            '<span class="tn-lang">%s</span><button type="button" class="tn-theme">Auto</button>%s'
            '</div></div></nav>'
            % (camps, opts, langs_html(langs, LANG_NAMES), bar))


def site_extras(doc, data, campaign, site_dir, game):
    """Voice lines, translation switch (rows or two columns) and light-theme colours of the shared site_tr module;
    gameplay scenes framed like cinematics; top navigation bar with a theme switch."""
    from site_tr import LIGHT_RULES, TR_CSS, TR_JS, lang_badge_css, light_css
    from site_editor import EDITOR_CSS, editor_js, toolbar_html
    doc, voiced = add_voices(doc, game, site_dir)
    langs = write_translations(doc, data, campaign, site_dir)
    doc = doc.replace("</style>", "\n%s\n%s\n%s\n%s</style>" % (
        TR_CSS.strip(), light_css(LIGHT_RULES), FK_CSS.strip(), EDITOR_CSS.strip()), 1)
    # editor_js last: it defines window.__afterTrRender, which FK_TR_JS calls after it renders
    doc = doc.replace("</script>", "\n%s\n%s\n%s\n%s\n%s</script>" % (
        TR_JS.strip(), FK_NAV_JS.strip(), FK_BURGER_JS.strip(), FK_TR_JS.strip(), editor_js(MAIN_LANG).strip()), 1)
    _bar, _modal = toolbar_html(MAIN_LANG)
    import hashlib                                   # new version tag when a translation file changes (phone caches)
    l10n_dir = os.path.join(site_dir, "l10n", SHORT.get(campaign, campaign))
    ver = hashlib.sha1(b"".join(open(os.path.join(l10n_dir, f), "rb").read() for f in sorted(os.listdir(l10n_dir)))
                       ).hexdigest()[:10]
    # nav + reset dialog go at the top of <body>, i.e. BEFORE the script block, so the editor finds #edModal on init
    doc = doc.replace("<body>", '<body data-ls-key="fk" data-l10n="l10n/%s/" data-l10n-v="%s">\n%s\n%s' % (
        SHORT.get(campaign, campaign), ver, nav_html(doc, data, campaign, langs), _modal), 1)
    # MAIN_LANG (UK) is always shown by the editor even when the campaign has no UK data yet, so its badge must be styled
    badge_codes = [c for c, _ in langs] + ([MAIN_LANG] if MAIN_LANG not in [c for c, _ in langs] else [])
    doc = doc.replace("</head>", "<style>%s</style>\n</head>" % lang_badge_css(badge_codes), 1)
    doc = doc.replace("</head>", THEME_HEAD + "\n</head>", 1)    # before paint: no flash of the other theme
    return doc, voiced, langs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--campaign", default="000_The_Last_Days_of_Lordaeron")
    ap.add_argument("--locale", default="enUS")
    ap.add_argument("--maps", default=os.path.join(WORK, "fk") if WORK else None, required=not WORK,
                    help="folder with <Map>.files (decrypted maps); default $FK_WORK/fk")
    ap.add_argument("--lua", default=os.path.join(WORK, "lua") if WORK else None, required=not WORK,
                    help="folder with <Map>.lua (decompiled scripts); default $FK_WORK/lua")
    ap.add_argument("--game", default=r"F:\Games\Warcraft III")
    ap.add_argument("--icons", choices=("de", "hd"), default="hd")
    ap.add_argument("--heroes", nargs="*", default=None,
                    help="hero unit ids for the Heroes section; default: the campaign's playable heroes (CONFIG)")
    ap.add_argument("--fragment", action="store_true")
    ap.add_argument("--no-extras", action="store_true",
                    help="without voice lines (needs ffmpeg + the game's CASC) and the translation switch")
    ap.add_argument("--out", default=None)
    ap.add_argument("--data", default=None)
    a = ap.parse_args()
    doc, data, report = build(a.campaign, a.locale, a.maps, a.lua, a.game, a.icons, a.fragment, a.heroes)
    site = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "FK", "site")
    out = a.out or os.path.join(site, "%s_%s.html" % (a.campaign, a.locale))
    dat = a.data or os.path.join(site, "%s_%s.json" % (a.campaign, a.locale))
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    if not a.fragment and not a.no_extras:
        doc, voiced, langs = site_extras(doc, data, a.campaign, os.path.dirname(os.path.abspath(out)), a.game)
        print("voice lines: %d, translations: %s" % (voiced, langs))
    open(out, "w", encoding="utf-8", newline="\n").write(doc)
    if not a.fragment:
        json.dump(data, open(dat, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print("wrote %s" % os.path.normpath(dat))
    print("wrote %s (%d KB)" % (os.path.normpath(out), len(doc.encode()) // 1024))
    for m in data["missions"]:
        print("  %-20s %3d scenes %4d lines %2d unplayed %2d quests" % (
            m["map"], len(m["scenes"]), sum(len(s["lines"]) for s in m["scenes"]), len(m["unplayed"]), len(m["quests"])))
    print("speakers:\n  " + "\n  ".join(report))


if __name__ == "__main__":
    main()
