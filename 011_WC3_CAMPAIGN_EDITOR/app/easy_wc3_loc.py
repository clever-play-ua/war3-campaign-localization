"""Easy WC3 Localizations — prototype v0.1

Pure standard library (Tkinter), no external dependencies. Goal of v0.1: wire up the real navigation and data flow
and try it out, not looks.

What it does
    * Opens a real Warcraft III campaign (.w3n) directly, on any platform and with no game installed: tools/w3strings.py
      parses it (a couple of seconds) into campaign name, maps (missions) with their strings categorized by `place`, and
      the campaign-wide object strings (heroes/units/structures/artifacts/objects/other). The parse is cached, so the
      same file reopens instantly. A build()-style JSON (e.g. CSW-RoA/site/index.json) can also be opened directly.
    * Left rail:  General info · Missions · Heroes · Units · Structures · Artifacts · Objects · Other.
    * Missions -> middle column lists the missions (map file + title); each mission expands into its sub-categories:
      Storyline text · Quests · Factions · Buttons · Map objects · Other (with counts).
    * Picking a sub-category (or a home-category entity) shows its strings on the right: English + an editable
      translation field. Edits are kept in memory and can be exported to a JSON.

Not in v0.1 (left for later, by the agreed decisions): in-game icons and audio (need the game's CASC); the exact
heroes/units/structures/artifacts split (needs the game's SLK tables — see w3strings.py); the two save modes writing
back into the archive; placeholder masking.

Run:  python easy_wc3_loc.py
"""
import base64
import json
import os
import queue
import re
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

# make the bundled tools/ (csw_site, w3mpq, …) importable. The app ships its own self-contained copy in app/tools/;
# the repo-wide ../../tools and the frozen _MEIPASS/tools are kept as fallbacks.
_HERE = os.path.dirname(os.path.abspath(__file__))
# listed low→high priority; each insert(0) pushes to the front, so the last (app/tools) ends up searched first
for _cand in (os.path.join(_HERE, "..", "..", "tools"),
              os.path.join(getattr(sys, "_MEIPASS", ""), "tools"),
              os.path.join(_HERE, "tools")):
    if os.path.isdir(_cand):
        sys.path.insert(0, os.path.normpath(_cand))

APP = "EasyW3Loc"
# map a string's `place` to the user-facing mission sub-category; editor/unused/debug fold into "Other"
MISSION_SUBCATS = [("fragments", "Storyline text"), ("quests", "Quests"), ("factions", "Factions"),
                   ("buttons", "Buttons"), ("objects", "Map objects"), ("other", "Other")]
HOME_CATS = [("heroes", "Heroes"), ("units", "Units"), ("structures", "Structures"),
             ("artifacts", "Artifacts"), ("objects", "Objects"), ("other", "Other")]
FOLD_INTO_OTHER = {"editor", "unused", "debug"}
# a stable, readable-on-dark palette; one colour per speaker (assigned in order of appearance), like the site
SPEAKER_COLORS = ["#7fc97f", "#6db7d6", "#d98fd0", "#e0b062", "#c98b6a", "#8fb6e8", "#d6c06d", "#b59be0",
                  "#80cbc4", "#e39aa6", "#a9d47f", "#9fa8da"]


def app_dir():
    """One durable per-user folder for this app (no data/cache split), per the project's I/O decision."""
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA", os.path.expanduser("~"))
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share"))
    d = os.path.join(base, APP)
    os.makedirs(d, exist_ok=True)
    return d


def _font_path():
    for p in (os.path.join(_HERE, "assets", "NotoSans-Regular.ttf"),
              os.path.join(getattr(sys, "_MEIPASS", ""), "assets", "NotoSans-Regular.ttf")):
        if p and os.path.exists(p):
            return p
    return None


def register_bundled_font():
    """Load the bundled Noto Sans for THIS process only (no system install, no admin) so Tk can use it by family name.
    Returns the family name ("Noto Sans") on success, else "" (the UI then falls back to a system font)."""
    path = _font_path()
    if not path:
        return ""
    try:
        if sys.platform == "win32":
            import ctypes
            if ctypes.windll.gdi32.AddFontResourceExW(ctypes.c_wchar_p(path), 0x10, 0):   # FR_PRIVATE
                return "Noto Sans"
        elif sys.platform == "darwin":
            import ctypes
            import ctypes.util
            ct = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreText"))
            cf = ctypes.cdll.LoadLibrary(ctypes.util.find_library("CoreFoundation"))
            cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
            b = path.encode("utf-8")
            url = cf.CFURLCreateFromFileSystemRepresentation(None, b, len(b), False)
            if url and ct.CTFontManagerRegisterFontsForURL(ctypes.c_void_p(url), 1, None):   # scope = process
                return "Noto Sans"
        else:  # Linux: drop into the user font dir so fontconfig (and thus Tk/Xft) picks it up
            dest_dir = os.path.expanduser("~/.local/share/fonts")
            os.makedirs(dest_dir, exist_ok=True)
            dest = os.path.join(dest_dir, "NotoSans-Regular.ttf")
            if not os.path.exists(dest):
                import shutil
                shutil.copyfile(path, dest)
                os.system("fc-cache -f >/dev/null 2>&1")
            return "Noto Sans"
    except Exception:
        return ""
    return ""


def obj_id(detail):
    """'ability A60Y anam' -> 'A60Y'; 'w3f' -> 'w3f'. The 4-char object code groups strings into one entity."""
    parts = (detail or "").split()
    return parts[1] if len(parts) > 1 else (parts[0] if parts else "?")


def is_name_field(detail):
    d = detail or ""
    return d.endswith("nam") or d.endswith("name") or "unam" in d


def load_model(path):
    """Read a build()-JSON file and turn it into the model the UI walks."""
    with open(path, encoding="utf-8") as fh:
        d = json.load(fh)
    m = build_model(d)
    m["path"] = path
    return m


def _storyline_groups(story, strings, fragment_rows):
    """The storyline as collapsible groups, one per fragment, in the map's played order (reads top-down like the site).
    Each row is a card: `label` is the speaker (or Narration), `en` the line. Fragment strings the walk never reached
    go into a trailing group. Shape: [{key, tag, title, kind, rows:[{sid, label, en, italic, accent}]}]."""
    groups, index, covered = [], {}, set()

    def group_for(frag, ftitle):
        if frag not in index:
            g = {"key": "frag%s" % frag, "tag": "FRAGMENT %s" % frag, "title": (ftitle or "").strip(),
                 "kind": "frag", "rows": []}
            index[frag] = g
            groups.append(g)
        return index[frag]

    for e in story:
        sid = str(e.get("sid"))
        if sid not in strings or sid in covered:
            continue
        covered.add(sid)
        g = group_for(e.get("frag", 0), e.get("frag_title", ""))
        cap = e.get("kind") == "caption"
        g["rows"].append({"sid": sid, "en": strings[sid].get("text", ""), "italic": cap,
                          "label": "Narration" if cap else e.get("speaker", ""),
                          "accent": None if cap else e.get("speaker", "")})

    extra = [r for r in fragment_rows if str(r["id"]) not in covered]
    if extra:
        g = {"key": "frag_rest", "tag": "", "title": "Other fragment lines", "kind": "other", "rows": []}
        seen = {}                                            # group identical texts (e.g. repeated hero names)
        for r in extra:
            en = r.get("en", "")
            if en in seen:
                seen[en]["ids"].append(str(r["id"]))
            else:
                row = {"sid": str(r["id"]), "ids": [str(r["id"])], "en": en, "italic": False,
                       "label": "", "accent": None}
                seen[en] = row
                g["rows"].append(row)
        groups.append(g)
    return groups


_QUEST_STEP_DETAILS = {"quest discovered", "quest updated", "quest completed", "quest failed",
                       "title", "description", "requirement"}


def _norm_quest(t):
    """Normalise for quest-title matching: strip colour codes, unify apostrophes, collapse whitespace, lowercase."""
    t = re.sub(r"\|c[0-9a-fA-F]{8}", "", t).replace("|r", "")
    t = t.replace("’", "'").replace("‘", "'")
    return re.sub(r"\s+", " ", t).strip().lower()


def _message_groups(strings, quest_titles):
    """On-screen info messages (HINT · REINFORCEMENT · TECHTREE UNLOCKED · NEW HEROES · WARNING · …) pulled out
    generically by their colour-tag prefix and grouped by tag — works for any campaign, not a hard-coded list.

    Quest PROGRESS stays under Quests, info messages come here. The two are told apart structurally, not by a word
    list: a quest-step message has a step `detail` (quest discovered/updated/completed/failed); and a base quest
    message (detail 'quest message') that embeds a quest's title is progress too. Everything else tagged — including
    hints/reinforcements the game sends through the same quest API but that name no quest — is an info message.
    Returns (groups, set-of-message-sids) so the caller can drop them from the other views."""
    import w3strings
    ntitles = [n for n in (_norm_quest(t) for t in quest_titles) if len(n) >= 4]
    buckets, order, sids = {}, [], set()
    for sid, s in strings.items():
        tag = w3strings.message_tag(s.get("text", ""))
        if not tag:
            continue
        place, det = s.get("place"), s.get("detail", "").lower()
        if place == "editor":
            continue                                     # object-editor names, never a real message
        # "SECRET" quest messages are WC3 hints (shown in the quest log's Hints) — the extractor files them under
        # debug, but a colour-tagged one is a real hint we want here.
        if place == "quests":
            if det in _QUEST_STEP_DETAILS:
                continue                                 # a real quest step → stays under Quests
            if det == "quest message":
                nt = _norm_quest(s.get("text", ""))
                if any(t in nt for t in ntitles):
                    continue                             # names a quest → quest progress, stays under Quests
        sids.add(str(sid))
        if tag not in buckets:
            buckets[tag] = []
            order.append(tag)
        buckets[tag].append((sid, s))
    groups = []
    for tag in order:
        rows = [{"sid": str(sid), "en": s.get("text", ""), "italic": False, "label": "", "accent": None}
                for sid, s in buckets[tag]]
        groups.append({"key": "msg_" + tag, "tag": tag, "title": "(%d)" % len(rows), "kind": "msg", "rows": rows})
    return groups, sids


def _quest_groups(quests, strings):
    """Quests as collapsible groups, one per quest (header = MAIN/OPTIONAL badge + its title). Each row is a card with
    the field name as the centred `label` (Title · Description · Requirement · on-screen messages), English left and a
    translation box right — the same card shape as the dialogue view. Same structure as _storyline_groups."""
    groups = []
    for i, q in enumerate(quests):
        if q.get("type") == "other":
            title, tag = "Quest messages", "OTHER"
        else:
            title = strings.get(str(q.get("title_sid")), {}).get("text", "") or "Quest"
            tag = "OPTIONAL QUEST" if q.get("type") == "optional" else "MAIN QUEST"
        g = {"key": "q%d" % i, "tag": tag, "title": title, "kind": "quest", "rows": []}
        for r in q.get("rows", []):
            key = str(r.get("sid"))
            if key not in strings:
                continue
            g["rows"].append({"sid": key, "en": strings[key].get("text", ""), "italic": False,
                              "label": r.get("label", ""), "accent": None})
        if g["rows"]:
            groups.append(g)
    return groups


def _loading(load, strings, campaign_strings):
    """Resolve a map's loading-screen panel: the picture (base64 PPM thumb) plus the three editable labels — Title and
    Subtitle come from the campaign WTS (the chapter's .w3f labels), the loading Text from the map WTS."""
    def fld(sid, src):
        if sid is None:
            return {"sid": None, "en": "", "wts": None}
        return {"sid": str(sid), "en": src.get(str(sid), {}).get("text", ""), "wts": None}
    title = fld(load.get("title_sid"), campaign_strings)
    sub = fld(load.get("subtitle_sid"), campaign_strings)
    text = fld(load.get("text_sid"), strings)
    title["wts"] = sub["wts"] = "campaign"
    text["wts"] = "map"
    return {"image_dds": load.get("image_dds", ""), "image_mdx": load.get("image_mdx", ""),
            "thumb": load.get("thumb", ""), "title": title, "subtitle": sub, "text": text}


def build_model(d):
    """Turn the build() data dict into the model the UI walks."""
    sub_by_place = dict(MISSION_SUBCATS)

    missions = []
    for m in d.get("maps", []):
        strings = m.get("strings", {})
        cats = {label: [] for _, label in MISSION_SUBCATS}
        for sid, s in strings.items():
            label = sub_by_place.get(s.get("place"), "Other")
            cats[label].append({"id": sid, "en": s.get("text", ""), "detail": s.get("detail", ""),
                                "place": s.get("place", "")})
        questcards = _quest_groups(m.get("quests", []), strings)
        quest_titles = [g.get("title", "") for g in questcards if g.get("kind") == "quest"]
        messages, msg_sids = _message_groups(strings, quest_titles)
        # info messages live ONLY under "HINT & MESSAGES": drop them from the grids and from the quest groups
        if msg_sids:
            for label in cats:
                cats[label] = [r for r in cats[label] if r.get("id") not in msg_sids]
            for g in questcards:
                g["rows"] = [r for r in g["rows"] if r.get("sid") not in msg_sids]
            questcards = [g for g in questcards if g["rows"]]
        missions.append({"map": m.get("map", ""), "label": m.get("label", ""), "title": m.get("title", ""),
                         "counts": m.get("counts", {}), "cats": cats, "cinematic": m.get("cinematic", False),
                         "storyline": _storyline_groups(m.get("story", []), strings, cats["Storyline text"]),
                         "questcards": questcards, "messages": messages,
                         "loading": _loading(m.get("loading", {}), strings, d.get("campaign_strings", {}))})

    # home categories: campaign_strings grouped by place, then by object id into entities
    home = {place: {} for place, _ in HOME_CATS}
    for sid, s in d.get("campaign_strings", {}).items():
        place = s.get("place", "other")
        if place in FOLD_INTO_OTHER:
            continue
        if place not in home:
            place = "other"
        eid = obj_id(s.get("detail"))
        ent = home[place].setdefault(eid, {"id": eid, "title": eid, "fields": []})
        ent["fields"].append({"id": sid, "en": s.get("text", ""), "detail": s.get("detail", ""), "place": place})
        if is_name_field(s.get("detail")) and s.get("text"):
            ent["title"] = s["text"]

    return {"name": d.get("campaign", "—"), "source": d.get("source", "—"),
            "path": "", "missions": missions, "home": home}


# ---- cache (parse a .w3n once, reopen instantly) ----
def cache_path(w3n):
    """A stable per-file cache name (name + size) inside the app folder."""
    cdir = os.path.join(app_dir(), "cache")
    os.makedirs(cdir, exist_ok=True)
    try:
        size = os.path.getsize(w3n)
    except OSError:
        size = 0
    safe = "".join(c if c.isalnum() or c in "-_." else "_" for c in os.path.basename(w3n))
    return os.path.join(cdir, "%s.%d.v7.json" % (safe, size))     # v7: quest msgs vs on-screen messages split


class App:
    def __init__(self, root):
        self.root = root
        self.model = None
        self.edits = {}           # (scope_key, string_id) -> translation
        self.cur_strings = []     # strings shown on the right now
        self.cur_scope = ""
        self.story_boxes = []     # dialogue view: [(string_id, Text widget)]
        self._wrap_labels = []    # dialogue view: English labels to re-wrap on resize
        self._story_width = 0
        self.FAM = register_bundled_font() or "Segoe UI"       # bundled Noto Sans, else a system fallback
        root.title("Easy WC3 Localizations — v0.1")
        root.geometry("1280x800")
        self._theme()
        self._menu()
        self._layout()
        self._status("File → Open campaign (.w3n)…  — works with no game installed, on any OS")

    # ---- dark theme (matches the site: ink panels, gold accents, small-caps feel) ----
    def _theme(self):
        self.C = C = {"bg": "#0e1013", "panel": "#161a20", "fg": "#e9e3d5", "gold": "#d9b45f", "sub": "#b9922f",
                      "sel": "#2b3242", "border": "#2b3038", "dim": "#8d8678", "head": "#1b2029", "enbg": "#12161c",
                      "narr": "#c98b6a"}
        self.root.configure(bg=C["bg"])
        import tkinter.font as tkfont
        for named in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont", "TkCaptionFont",
                      "TkSmallCaptionFont", "TkIconFont", "TkTooltipFont"):
            try:
                tkfont.nametofont(named).configure(family=self.FAM)     # bundled font everywhere ttk/tk defaults apply
            except Exception:
                pass
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure(".", background=C["panel"], foreground=C["fg"], fieldbackground=C["panel"],
                     bordercolor=C["border"], lightcolor=C["panel"], darkcolor=C["panel"], insertcolor=C["fg"])
        st.configure("TFrame", background=C["bg"])
        st.configure("TLabel", background=C["bg"], foreground=C["fg"])
        st.configure("Head.TLabel", background=C["bg"], foreground=C["gold"])
        st.configure("Dim.TLabel", background=C["bg"], foreground=C["dim"])
        st.configure("TPanedwindow", background=C["bg"])
        st.configure("TButton", background=C["panel"], foreground=C["fg"], bordercolor=C["border"], focuscolor=C["bg"])
        st.map("TButton", background=[("active", C["sel"])])
        st.configure("Treeview", background=C["panel"], fieldbackground=C["panel"], foreground=C["fg"], rowheight=25,
                     bordercolor=C["border"])
        st.map("Treeview", background=[("selected", C["sel"])], foreground=[("selected", C["gold"])])
        st.configure("Treeview.Heading", background=C["head"], foreground=C["gold"], relief="flat")
        st.map("Treeview.Heading", background=[("active", C["sel"])])
        st.configure("Horizontal.TProgressbar", background=C["gold"], troughcolor=C["panel"], bordercolor=C["border"])

    # ---- chrome ----
    def _menu(self):
        m = tk.Menu(self.root)
        fm = tk.Menu(m, tearoff=0)
        fm.add_command(label="Open campaign (.w3n)…", command=self.open_dialog, accelerator="Ctrl+O")
        fm.add_command(label="Open RoA sample", command=self.open_sample)
        fm.add_separator()
        fm.add_command(label="Export translation (JSON)…", command=self.export_edits)
        fm.add_separator()
        fm.add_command(label="Exit", command=self.root.destroy)
        m.add_cascade(label="File", menu=fm)
        self.root.config(menu=m)
        self.root.bind("<Control-o>", lambda e: self.open_dialog())

    def _layout(self):
        pan = ttk.PanedWindow(self.root, orient="horizontal")
        pan.pack(fill="both", expand=True)

        C = self.C
        # column 1 — rail
        f1 = ttk.Frame(pan, width=230)
        ttk.Label(f1, text="CAMPAIGN", style="Head.TLabel").pack(anchor="w", padx=10, pady=(8, 2))
        self.rail = ttk.Treeview(f1, show="tree", selectmode="browse")
        self.rail.pack(fill="both", expand=True, padx=6, pady=4)
        self.rail.bind("<<TreeviewSelect>>", self.on_rail)
        pan.add(f1, weight=0)

        # column 2 — context (missions -> subcats, or entities)
        f2 = ttk.Frame(pan, width=360)
        self.col2_title = ttk.Label(f2, text="", style="Head.TLabel")
        self.col2_title.pack(anchor="w", padx=10, pady=(8, 2))
        self.col2 = ttk.Treeview(f2, show="tree", selectmode="browse")
        self.col2.pack(fill="both", expand=True, padx=6, pady=4)
        self.col2.bind("<<TreeviewSelect>>", self.on_col2)
        pan.add(f2, weight=0)

        # column 3 — two interchangeable bodies: the table+editor (grid_frame) and the dialogue view (story_frame)
        f3 = ttk.Frame(pan)
        self.col3_host = f3
        self.col3_title = ttk.Label(f3, text="", style="Head.TLabel")
        self.col3_title.pack(anchor="w", padx=10, pady=(8, 2))

        # -- grid view (default) --
        self.grid_frame = ttk.Frame(f3)
        cols = ("st", "id", "speaker", "en", "tr")
        self.grid = ttk.Treeview(self.grid_frame, columns=cols, show="headings", selectmode="browse")
        for c, t, w in (("st", "·", 28), ("id", "id", 60), ("speaker", "Speaker", 150),
                        ("en", "English", 380), ("tr", "Translation", 320)):
            self.grid.heading(c, text=t)
            self.grid.column(c, width=w, anchor="w")
        self.grid.tag_configure("name", foreground=C["gold"])          # speaker name (translate once)
        self.grid.tag_configure("narr", foreground=C["narr"])          # narration / caption
        self.grid.tag_configure("leftover", foreground=C["dim"])       # fragment text not in the played order
        self.grid.tag_configure("quest", foreground=C["gold"], background=C["head"])   # quest card header (not editable)
        self.grid.pack(fill="both", expand=True, padx=6, pady=4)
        self.grid.bind("<<TreeviewSelect>>", self.on_grid)

        ed = ttk.Frame(self.grid_frame)
        ed.pack(fill="x", padx=8, pady=(0, 8))
        ttk.Label(ed, text="Original (English)").pack(anchor="w")
        self.en_box = tk.Text(ed, height=2, wrap="word", state="disabled", background=C["enbg"],
                              foreground=C["fg"], relief="flat", highlightthickness=1, highlightbackground=C["border"])
        self.en_box.pack(fill="x")
        ttk.Label(ed, text="Translation").pack(anchor="w", pady=(6, 0))
        self.tr_box = tk.Text(ed, height=2, wrap="word", background=C["panel"], foreground=C["fg"],
                              insertbackground=C["fg"], relief="flat", highlightthickness=1,
                              highlightbackground=C["border"], highlightcolor=C["gold"])
        self.tr_box.pack(fill="x")
        ttk.Button(ed, text="Save row (Ctrl+Enter)", command=self.save_row).pack(anchor="e", pady=4)
        self.tr_box.bind("<Control-Return>", lambda e: self.save_row())
        self.grid_frame.pack(fill="both", expand=True)

        # -- cards view: scrollable collapsible groups of two-column cards (English | translation) — dialogue & quests --
        self.story_frame = ttk.Frame(f3)
        bar = ttk.Frame(self.story_frame)
        bar.pack(side="top", fill="x", padx=12, pady=(6, 2))
        ttk.Button(bar, text="⊟ Collapse all", command=lambda: self._collapse_all(True)).pack(side="left")
        ttk.Button(bar, text="⊞ Expand all", command=lambda: self._collapse_all(False)).pack(side="left", padx=6)
        body = ttk.Frame(self.story_frame)
        body.pack(side="top", fill="both", expand=True)
        self.story_canvas = tk.Canvas(body, bg=C["bg"], highlightthickness=0)
        sb = ttk.Scrollbar(body, orient="vertical", command=self.story_canvas.yview)
        self.story_canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.story_canvas.pack(side="left", fill="both", expand=True)
        self.story_inner = ttk.Frame(self.story_canvas)
        self._story_win = self.story_canvas.create_window((0, 0), window=self.story_inner, anchor="nw")
        self.story_inner.bind("<Configure>",
                              lambda e: self.story_canvas.configure(scrollregion=self.story_canvas.bbox("all")))
        self.story_canvas.bind("<Configure>", self._on_story_configure)
        self.story_canvas.bind("<Enter>", lambda e: self.story_canvas.bind_all("<MouseWheel>", self._on_wheel))
        self.story_canvas.bind("<Leave>", lambda e: self.story_canvas.unbind_all("<MouseWheel>"))

        # -- loading-screen view: scrollable (picture + editable Title / Subtitle / Text) --
        self.load_frame = ttk.Frame(f3)
        self.load_canvas = tk.Canvas(self.load_frame, bg=C["bg"], highlightthickness=0)
        lsb = ttk.Scrollbar(self.load_frame, orient="vertical", command=self.load_canvas.yview)
        self.load_canvas.configure(yscrollcommand=lsb.set)
        lsb.pack(side="right", fill="y")
        self.load_canvas.pack(side="left", fill="both", expand=True)
        self.load_inner = ttk.Frame(self.load_canvas)
        self._load_win = self.load_canvas.create_window((0, 0), window=self.load_inner, anchor="nw")
        self.load_inner.bind("<Configure>",
                             lambda e: self.load_canvas.configure(scrollregion=self.load_canvas.bbox("all")))
        self.load_canvas.bind("<Configure>", self._on_load_resize)
        self.load_canvas.bind("<Enter>", lambda e: self.load_canvas.bind_all("<MouseWheel>", self._on_load_wheel))
        self.load_canvas.bind("<Leave>", lambda e: self.load_canvas.unbind_all("<MouseWheel>"))

        self.load_img = tk.Label(self.load_inner, bg=C["bg"], fg=C["dim"], text="", bd=1, relief="solid")
        self.load_img.pack(anchor="center", pady=(8, 4))          # picture always centred in the panel
        self.load_path = ttk.Label(self.load_inner, text="", style="Dim.TLabel", wraplength=720, justify="center",
                                   anchor="center")
        self.load_path.pack(fill="x", padx=10)
        self.load_fields = {}        # key -> tk.Text (translation); EN label kept beside it
        self.load_en = {}
        for key, cap in (("title", "Title"), ("subtitle", "Subtitle"), ("text", "Loading text")):
            blk = ttk.Frame(self.load_inner)
            blk.pack(fill="x", padx=10, pady=(8, 0))
            ttk.Label(blk, text=cap, style="Head.TLabel").pack(anchor="w")
            en = ttk.Label(blk, text="—", style="Dim.TLabel", wraplength=720, justify="left")
            en.pack(anchor="w")
            tr = tk.Text(blk, height=2, wrap="word", background=C["panel"], foreground=C["fg"],
                         insertbackground=C["fg"], relief="flat", highlightthickness=1,
                         highlightbackground=C["border"], highlightcolor=C["gold"])
            tr.pack(fill="x", pady=(2, 0))
            tr.bind("<FocusOut>", lambda e, k=key: self._save_load(k))
            tr.bind("<Control-Return>", lambda e, k=key: (self._save_load(k), "break")[1])
            self.load_fields[key] = tr
            self.load_en[key] = en
        ttk.Label(self.load_inner, text="Image replacement + DDS conversion coming next.",
                  style="Dim.TLabel").pack(anchor="w", padx=10, pady=(12, 10))

        pan.add(f3, weight=1)

        self.statusbar = ttk.Label(self.root, text="", anchor="w", relief="sunken")
        self.statusbar.pack(fill="x", side="bottom")

    def _status(self, msg):
        self.statusbar.config(text=msg)

    # ---- open ----
    def open_dialog(self):
        p = filedialog.askopenfilename(title="Open a Warcraft III campaign",
                                       filetypes=[("Warcraft III campaign", "*.w3n"),
                                                  ("Campaign data JSON", "*.json"), ("All files", "*.*")])
        if not p:
            return
        if p.lower().endswith(".w3n"):
            self.open_w3n(p)
        else:
            self.load_json(p)

    def open_sample(self):
        here = os.path.dirname(os.path.abspath(__file__))
        candidates = [
            os.path.join(getattr(sys, "_MEIPASS", here), "index.json"),        # bundled inside the .exe
            os.path.normpath(os.path.join(here, "..", "..", "CSW-RoA", "site", "index.json")),  # repo tree
        ]
        for p in candidates:
            if os.path.exists(p):
                self.load_json(p)
                return
        messagebox.showwarning("No sample", "index.json not found (neither in the .exe nor in the repository).")

    # open a real .w3n: parse once in a background thread (no game, any OS), cache, reopen instantly
    def open_w3n(self, path):
        cache = cache_path(path)
        if os.path.exists(cache) and os.path.getmtime(cache) >= os.path.getmtime(path):
            self.load_json(cache, src=path)
            self._status("Opened from cache: %s" % os.path.basename(path))
            return

        dlg = tk.Toplevel(self.root)
        dlg.title("Opening campaign")
        dlg.transient(self.root)
        dlg.resizable(False, False)
        ttk.Label(dlg, text="Parsing %s" % os.path.basename(path)).pack(padx=24, pady=(18, 4))
        msg = ttk.Label(dlg, text="(first time: a few seconds; then instant from cache)", foreground="#888")
        msg.pack(padx=24)
        bar = ttk.Progressbar(dlg, mode="indeterminate", length=340)
        bar.pack(padx=24, pady=16)
        bar.start(12)
        dlg.update_idletasks()
        dlg.grab_set()

        q = queue.Queue()

        def work():
            try:
                import w3strings
                data = w3strings.extract(path, progress=lambda d, n, lbl: q.put(("prog", d, n, lbl)))
                q.put(("ok", data))
            except Exception:
                import traceback
                q.put(("err", traceback.format_exc()))

        threading.Thread(target=work, daemon=True).start()

        def poll():
            try:
                item = q.get_nowait()
            except queue.Empty:
                self.root.after(100, poll)
                return
            if item[0] == "prog":
                _, d, n, lbl = item
                msg.config(text=("Map %d/%d: %s" % (d, n, lbl)) if n else str(lbl))
                self.root.after(100, poll)
                return
            bar.stop()
            dlg.destroy()
            if item[0] == "ok":
                data = item[1]
                try:
                    with open(cache, "w", encoding="utf-8") as fh:
                        json.dump(data, fh, ensure_ascii=False)
                except Exception:
                    pass
                self._apply_model(build_model(data), path)
            else:
                messagebox.showerror("Failed to parse campaign", item[1][-1500:])

        self.root.after(120, poll)

    def load_json(self, path, src=None):
        try:
            self.model = load_model(path)
        except Exception as e:
            messagebox.showerror("Open error", str(e))
            return
        self._apply_model(self.model, src or path)

    def _apply_model(self, model, path):
        self.model = model
        self.model["path"] = path
        self.edits.clear()
        self._fill_rail()
        self._clear_col2()
        self._clear_grid()
        self._status("Opened: %s · %d missions · %s" % (model["name"], len(model["missions"]), os.path.basename(path)))

    # ---- rail ----
    def _fill_rail(self):
        self.rail.delete(*self.rail.get_children())
        self.rail.insert("", "end", iid="general", text="  General info")
        self.rail.insert("", "end", iid="missions", text="  Missions  (%d)" % len(self.model["missions"]))
        for place, label in HOME_CATS:
            n = len(self.model["home"].get(place, {}))
            self.rail.insert("", "end", iid="home:" + place, text="  %s  (%d)" % (label, n))

    def on_rail(self, _):
        sel = self.rail.selection()
        if not sel:
            return
        key = sel[0]
        self._show_grid_view()
        self._clear_grid()
        if key == "general":
            self._show_general()
        elif key == "missions":
            self._show_missions()
        elif key.startswith("home:"):
            self._show_home(key.split(":", 1)[1])

    def _show_general(self):
        self.col2_title.config(text="General info")
        self.col2.delete(*self.col2.get_children())
        m = self.model
        self.col2.insert("", "end", text="Name:  %s" % m["name"])
        self.col2.insert("", "end", text="File:  %s" % m["source"])
        self.col2.insert("", "end", text="Missions:  %d" % len(m["missions"]))
        tot = sum(len(f) for mi in m["missions"] for f in mi["cats"].values())
        self.col2.insert("", "end", text="Lines in missions:  %d" % tot)
        self.col2.insert("", "end", text="[ campaign image — not rendered in v0.1 ]")
        self.col3_title.config(text="")

    def _show_missions(self):
        self.col2_title.config(text="Missions")
        self.col2.delete(*self.col2.get_children())
        for i, mi in enumerate(self.model["missions"]):
            label_txt = mi["map"] + ".w3x"                      # just the file name
            if mi.get("cinematic"):
                label_txt += "   · 🎬 cinematic"
            node = self.col2.insert("", "end", iid="m%d" % i, text=label_txt, open=False)
            # a cinematic (cutscene) can only hold storyline and skip buttons — hide the gameplay categories
            subcats = [(p, l) for p, l in MISSION_SUBCATS if l in ("Storyline text", "Buttons")] \
                if mi.get("cinematic") else MISSION_SUBCATS
            for place, label in subcats:
                n = len(mi["cats"].get(label, []))
                self.col2.insert(node, "end", iid="m%d:%s" % (i, label), text="%s  (%d)" % (label, n))
            nmsg = sum(len(g["rows"]) for g in mi.get("messages", []))
            if nmsg:
                self.col2.insert(node, "end", iid="m%d:%s" % (i, "HINT & MESSAGES"),
                                 text="HINT & MESSAGES  (%d)" % nmsg)
            self.col2.insert(node, "end", iid="m%d:%s" % (i, "Loading screen"), text="Loading screen")

    def _show_home(self, place):
        self.col2_title.config(text=dict(HOME_CATS).get(place, place))
        self.col2.delete(*self.col2.get_children())
        ents = self.model["home"].get(place, {})
        for eid, ent in sorted(ents.items(), key=lambda kv: kv[1]["title"].lower()):
            self.col2.insert("", "end", iid="e:%s:%s" % (place, eid),
                             text="%s   (%d)" % (ent["title"], len(ent["fields"])))

    # ---- col2 ----
    def on_col2(self, _):
        sel = self.col2.selection()
        if not sel:
            return
        key = sel[0]
        if key.startswith("m") and ":" in key and not key.startswith("e:"):
            mi_i, label = key[1:].split(":", 1)
            mi = self.model["missions"][int(mi_i)]
            head = "%s.w3x · %s" % (mi["map"], label)
            scope = ("mission", mi["map"], label)
            if label == "Storyline text":
                self._show_cards(head, scope, mi["storyline"], mode="story")
            elif label == "Quests":
                self._show_cards(head, scope, mi["questcards"], mode="quest")
            elif label == "HINT & MESSAGES":
                self._show_cards(head, scope, mi.get("messages", []), mode="msg")
            elif label == "Loading screen":
                self._show_loading(head, scope, mi.get("loading", {}))
            else:
                self._show_strings(head, scope, mi["cats"].get(label, []), "Field",
                                   group_dupes=(label == "Map objects"))
        elif key.startswith("e:"):
            _, place, eid = key.split(":", 2)
            ent = self.model["home"][place][eid]
            self._show_strings("%s · %s" % (dict(HOME_CATS).get(place, place), ent["title"]),
                               ("home", place, eid), ent["fields"], "Field")

    # ---- col3: view switching (grid / dialogue / loading screen) ----
    def _show_body(self, which):
        bodies = {"grid": self.grid_frame, "story": self.story_frame, "load": self.load_frame}
        for name, fr in bodies.items():
            if name != which:
                fr.pack_forget()
        bodies[which].pack(fill="both", expand=True)

    def _show_grid_view(self):
        self._show_body("grid")

    def _show_story_view(self):
        self._show_body("story")

    # ---- col3: loading-screen panel (picture + Title / Subtitle / Text) ----
    def _show_loading(self, title, scope, load):
        self.col3_title.config(text=title)
        self.cur_scope = scope
        self._load_dds = load.get("image_dds", "")
        self.load_path.config(text=("Image: " + (self._load_dds or load.get("image_mdx", "")))
                              if (self._load_dds or load.get("image_mdx")) else "Image not found")
        self._load_fieldinfo = {}      # key -> (sid, wts) for save-back
        for key in ("title", "subtitle", "text"):
            f = load.get(key, {}) or {}
            self._load_fieldinfo[key] = (f.get("sid"), f.get("wts"))
            self.load_en[key].config(text=f.get("en", "") or "—")
            box = self.load_fields[key]
            box.config(state="normal")
            box.delete("1.0", "end")
            box.insert("1.0", self.edits.get((scope, "ls:" + key), ""))
            if f.get("sid") is None:        # no such label in this chapter — nothing to translate
                box.config(state="disabled")
                self.load_en[key].config(text="— (not present in this chapter)")
        self._show_body("load")
        self.load_canvas.yview_moveto(0)
        self.root.after_idle(self._render_load_image)   # decode once the panel has its real size

    def _save_load(self, key):
        box = self.load_fields.get(key)
        if not box or str(box.cget("state")) == "disabled":
            return
        tr = box.get("1.0", "end").strip()
        k = (self.cur_scope, "ls:" + key)
        if tr:
            self.edits[k] = tr
        else:
            self.edits.pop(k, None)

    def _panel_width(self):
        self.load_canvas.update_idletasks()
        w = self.load_canvas.winfo_width()
        return (w if w > 50 else 820) - 24        # minus padding

    def _on_load_wheel(self, e):
        self.load_canvas.yview_scroll(int(-e.delta / 120), "units")

    def _ls_png_path(self, src, dds):
        import hashlib
        cdir = os.path.join(app_dir(), "cache")
        os.makedirs(cdir, exist_ok=True)
        h = hashlib.md5(("%s|%s" % (src, dds)).encode("utf-8", "replace")).hexdigest()[:16]
        return os.path.join(cdir, "ls_%s.png" % h)

    def _render_load_image(self):
        """Show the loading-screen picture, sharp (box-filtered) and centred. The .dds is decoded only ONCE: the full
        image is cached as a PNG on disk (and kept in memory for the session), so later views just reload that and
        rescale — fast, and no game / Pillow. The height is capped (~⅔ of the panel) so the fields stay in view, and
        the decode/rescale runs in a background thread so the UI never freezes."""
        pw = self._panel_width()
        ph = self.load_canvas.winfo_height() or 700
        max_h = max(260, int(ph * 0.66))          # keep room for the fields below the picture
        target = min(pw, 1600)
        if target * 9 / 16 > max_h:               # source is 16:9 — shrink so the picture isn't taller than the cap
            target = int(max_h * 16 / 9)
        self._load_w = target = max(360, target)
        dds = getattr(self, "_load_dds", "")
        src = self.model.get("path", "") if self.model else ""
        if not (dds and src.lower().endswith(".w3n") and os.path.exists(src)):
            self._load_photo = None
            self.load_img.config(image="", text="[ image unavailable — open a campaign (.w3n) ]",
                                 width=48, height=12)
            return
        token = getattr(self, "_load_token", 0) + 1               # so a stale decode (map switched) is discarded
        self._load_token = token
        if getattr(self, "_load_photo", None) is None:
            self.load_img.config(text="[ rendering image… ]", width=48, height=12)

        q = queue.Queue()
        pngpath = self._ls_png_path(src, dds)
        mem = getattr(self, "_ls_mem", None)
        if mem is None:
            mem = self._ls_mem = {}

        def work():
            try:
                import w3strings
                full = mem.get(dds)                           # (w, h, rgb) — decode the .dds at most once ever
                if full is None and os.path.exists(pngpath):
                    with open(pngpath, "rb") as fh:
                        w, h, rgb = w3strings.png_decode(fh.read())
                    if w:
                        full = (w, h, rgb)
                if full is None:
                    import w3mpq
                    arc = getattr(self, "_arc", None)
                    if arc is None or getattr(self, "_arc_path", "") != src:
                        arc = w3mpq.MpqArchive(src)
                        self._arc, self._arc_path = arc, src
                    w, h, rgb = w3strings._dds_decode_full(arc.read(dds))
                    if not w:
                        raise ValueError("not DDS / unsupported format")
                    full = (w, h, rgb)
                    try:
                        with open(pngpath, "wb") as fh:
                            fh.write(w3strings.png_encode(w, h, rgb))
                    except Exception:
                        pass
                mem[dds] = full
                w, h, rgb = full
                ow, oh, out = w3strings.box_resize_rgb(w, h, rgb, target)
                q.put((token, w3strings.rgb_to_ppm(ow, oh, out), ""))
            except Exception as ex:
                q.put((token, None, str(ex)))

        threading.Thread(target=work, daemon=True).start()
        self._poll_load(q)

    def _poll_load(self, q):
        try:
            token, ppm, err = q.get_nowait()
        except queue.Empty:
            self.root.after(80, lambda: self._poll_load(q))
            return
        self._apply_load_image(ppm, token, err)

    def _apply_load_image(self, ppm, token, err=""):
        if token != getattr(self, "_load_token", 0):
            return                                                # a newer decode superseded this one
        if not ppm:
            self._load_photo = None
            self.load_img.config(image="", text="[ could not display: %s ]" % (err or "format"),
                                 width=48, height=12)
            return
        try:
            tmp = os.path.join(app_dir(), "cache", "_ls_preview.ppm")
            with open(tmp, "wb") as fh:
                fh.write(ppm)
            self._load_photo = tk.PhotoImage(file=tmp)
            self.load_img.config(image=self._load_photo, text="", width=0, height=0)
        except Exception as e:
            self._load_photo = None
            self.load_img.config(image="", text="[ could not display: %s ]" % e, width=48, height=12)

    def _on_load_resize(self, e):
        if not hasattr(self, "load_path"):
            return
        self.load_canvas.itemconfigure(self._load_win, width=e.width)     # inner fills the canvas width
        w = max(200, e.width - 40)
        self.load_path.configure(wraplength=w)
        for en in getattr(self, "load_en", {}).values():
            en.configure(wraplength=w)
        # re-decode at the new width, debounced, and only when it changed enough to matter
        if getattr(self, "_load_photo", None) is None and not getattr(self, "_load_dds", ""):
            return
        if abs(e.width - 24 - getattr(self, "_load_w", 0)) < 40:
            return
        if getattr(self, "_load_resize_job", None):
            self.root.after_cancel(self._load_resize_job)
        self._load_resize_job = self.root.after(250, self._render_load_image)

    def _on_wheel(self, e):
        self.story_canvas.yview_scroll(int(-e.delta / 120), "units")

    def _on_story_configure(self, e):
        self._story_width = e.width
        self.story_canvas.itemconfigure(self._story_win, width=e.width)
        w = max(200, e.width // 2 - 70)
        for lb in self._wrap_labels:
            try:
                lb.configure(wraplength=w)
            except tk.TclError:
                pass

    # ---- col3: collapsible two-column cards, grouped (dialogue by fragment, quests by quest) ----
    def _save_inline(self, sid, widget):
        ids = sid if isinstance(sid, (list, tuple)) else [sid]   # one card can stand for several identical strings
        tr = widget.get("1.0", "end").strip()
        for one in ids:
            if tr:
                self.edits[(self.cur_scope, one)] = tr
            else:
                self.edits.pop((self.cur_scope, one), None)

    def _color_for(self, name):
        if not name or name == "Narration":
            return self.C["dim"]
        if name not in self._spk_colors:
            self._spk_colors[name] = SPEAKER_COLORS[len(self._spk_colors) % len(SPEAKER_COLORS)]
        return self._spk_colors[name]

    def _group_toggle(self, body, chev):
        if body.winfo_manager():
            body.pack_forget()
            chev.config(text="▸")
        else:
            body.pack(fill="x")
            chev.config(text="▾")
        self.story_canvas.configure(scrollregion=self.story_canvas.bbox("all"))

    def _collapse_all(self, collapse):
        for body, chev in getattr(self, "_card_groups", []):
            shown = bool(body.winfo_manager())
            if collapse and shown:
                body.pack_forget()
                chev.config(text="▸")
            elif not collapse and not shown:
                body.pack(fill="x")
                chev.config(text="▾")
        self.story_canvas.yview_moveto(0)
        self.story_canvas.configure(scrollregion=self.story_canvas.bbox("all"))

    def _show_cards(self, title, scope, groups, mode="story"):
        """Render `groups` (from _storyline_groups / _quest_groups) as collapsible sections of two-column cards:
        a clickable header per group (▾/▸), and inside it one card per row — centred label, English left, translation
        box right. `mode` tunes the label: 'story' colours the speaker, 'quest' shows the field name in gold."""
        C = self.C
        self.col3_title.config(text=title)
        self.cur_scope = scope
        self._show_story_view()
        for w in self.story_inner.winfo_children():
            w.destroy()
        self.story_boxes, self._wrap_labels, self._card_groups = [], [], []
        self._card_collapsed = []
        self._spk_colors = {}
        wrap = max(200, (self._story_width or 900) // 2 - 70)
        rows_total = 0

        for g in groups:
            gf = tk.Frame(self.story_inner, bg=C["bg"])
            gf.pack(fill="x", pady=(10, 0))
            header = tk.Frame(gf, bg=C["head"], cursor="hand2")
            header.pack(fill="x", padx=12)
            chev = tk.Label(header, text="▾", bg=C["head"], fg=C["gold"], font=(self.FAM, 11, "bold"))
            chev.pack(side="left", padx=(8, 6), pady=6)
            tag = (g.get("tag") or "").strip()
            ttl = (g.get("title") or "").strip()
            htxt = ("%s · %s" % (tag, ttl)) if (tag and ttl) else (tag or ttl or "—")
            hlbl = tk.Label(header, text=htxt.upper(), bg=C["head"], fg=C["gold"], anchor="w", cursor="hand2",
                            font=(self.FAM, 10, "bold"))
            hlbl.pack(side="left", pady=6)
            body = tk.Frame(gf, bg=C["bg"])
            body.pack(fill="x")
            for lbl in (header, chev, hlbl):
                lbl.bind("<Button-1>", lambda e, b=body, c=chev: self._group_toggle(b, c))
            self._card_groups.append((body, chev))
            if mode in ("story", "quest"):            # dialogs & quests start collapsed; messages stay open
                self._card_collapsed.append((body, chev))

            for r in g.get("rows", []):
                rows_total += 1
                sid, cap = r.get("sid"), r.get("italic")
                card = tk.Frame(body, bg=C["panel"], highlightthickness=1, highlightbackground=C["border"])
                card.pack(fill="x", padx=12, pady=5)
                card.columnconfigure(0, weight=1, uniform="c")
                card.columnconfigure(1, weight=1, uniform="c")
                ids = r.get("ids", [sid])                      # a deduped row (e.g. repeated hero name) → write to all
                label = r.get("label", "")
                crow = 0
                if mode == "msg":
                    crow = 0                                  # messages: group header already shows the tag — no label
                else:
                    if mode == "quest":
                        lt, lc, lf = (label or "—"), C["gold"], (self.FAM, 10, "bold")
                    elif cap:
                        lt, lc, lf = "Narration", C["dim"], (self.FAM, 10, "italic")
                    elif label:
                        lt, lc, lf = label, self._color_for(r.get("accent") or label), (self.FAM, 11, "bold")
                    elif len(ids) > 1:
                        lt, lc, lf = "× %d copies" % len(ids), C["dim"], (self.FAM, 10, "italic")
                    else:
                        lt, lc, lf = "—", C["dim"], (self.FAM, 10)
                    tk.Label(card, text=lt, bg=C["panel"], fg=lc, font=lf).grid(row=0, column=0, columnspan=2,
                                                                                pady=(8, 5))
                    crow = 1
                en = tk.Label(card, text=r.get("en", ""), bg=C["panel"], fg=C["fg"], justify="left", wraplength=wrap,
                              font=(self.FAM, 11, "italic") if cap else (self.FAM, 11), anchor="w")
                en.grid(row=crow, column=0, sticky="nwe", padx=12, pady=(8 if crow == 0 else 0, 10))
                self._wrap_labels.append(en)
                tb = tk.Text(card, height=2, wrap="word", bg=C["enbg"], fg=C["fg"], insertbackground=C["fg"],
                             relief="flat", highlightthickness=1, highlightbackground=C["border"],
                             highlightcolor=C["gold"], font=(self.FAM, 11))
                tb.grid(row=crow, column=1, sticky="nwe", padx=12, pady=(8 if crow == 0 else 0, 10))
                existing = self.edits.get((scope, sid), "")
                if existing:
                    tb.insert("1.0", existing)
                tb.bind("<FocusOut>", lambda e, i=ids, w=tb: self._save_inline(i, w))
                tb.bind("<Control-Return>", lambda e, i=ids, w=tb: (self._save_inline(i, w), "break")[1])
                self.story_boxes.append((sid, tb))

        for body, chev in self._card_collapsed:        # collapse dialogs/quests by default
            body.pack_forget()
            chev.config(text="▸")
        self.story_canvas.yview_moveto(0)
        self.story_canvas.configure(scrollregion=self.story_canvas.bbox("all"))
        word = {"quest": "quests", "msg": "messages"}.get(mode, "lines")
        self._status("%d %s · %d groups · click a group header to collapse/expand (Ctrl+Enter to save)"
                     % (rows_total, word, len(groups)))

    # ---- col3: strings + editor ----
    TAG_BY_KIND = {"name": ("name",), "caption": ("narr",), "other": ("leftover",), "quest": ("quest",)}

    def _show_strings(self, title, scope, strings, mid="Speaker", group_dupes=False):
        self._show_grid_view()
        self.col3_title.config(text=title)
        self.grid.heading("speaker", text="× copies" if group_dupes else mid)
        self.cur_scope = scope
        rows = list(strings)
        if group_dupes:                                  # collapse identical English into one row (edit once → all ids)
            seen, grouped = {}, []
            for s in rows:
                if s.get("id") is None:
                    grouped.append(s)
                    continue
                key = s.get("en", "")
                if key in seen:
                    seen[key]["ids"].append(s["id"])
                else:
                    e = dict(s, ids=[s["id"]])
                    seen[key] = e
                    grouped.append(e)
            rows = grouped
        self.cur_strings = rows
        self._clear_grid(keep_title=True)
        for i, s in enumerate(self.cur_strings):
            iid = "r%d" % i
            tags = self.TAG_BY_KIND.get(s.get("kind"), ())
            if s.get("id") is None:                      # a group header (quest card) — shown, not editable
                self.grid.insert("", "end", iid=iid, tags=tags,
                                 values=("", "", s.get("speaker", ""), s.get("en", "").replace("\n", " "), ""))
                continue
            tr = self.edits.get((scope, s["id"]), "")
            st = "●" if tr else "○"
            cnt = len(s.get("ids", [s["id"]]))
            mid_col = ("× %d" % cnt) if (group_dupes and cnt > 1) else s.get("speaker", "")
            self.grid.insert("", "end", iid=iid, tags=tags,
                             values=(st, s["id"], mid_col, s["en"].replace("\n", " "),
                                     tr.replace("\n", " ")))

    def _row_at(self, iid):
        try:
            s = self.cur_strings[int(iid[1:])]
        except (ValueError, IndexError):
            return None
        return s if s.get("id") is not None else None

    def on_grid(self, _):
        sel = self.grid.selection()
        s = self._row_at(sel[0]) if sel else None
        self.en_box.config(state="normal")
        self.en_box.delete("1.0", "end")
        if s:
            self.en_box.insert("1.0", s["en"])
        self.en_box.config(state="disabled")
        self.tr_box.delete("1.0", "end")
        if s:
            self.tr_box.insert("1.0", self.edits.get((self.cur_scope, s["id"]), ""))

    def save_row(self):
        sel = self.grid.selection()
        s = self._row_at(sel[0]) if sel else None
        if not s:
            return
        iid, sid = sel[0], s["id"]
        ids = s.get("ids", [sid])                          # a deduped row writes the same translation to every copy
        tr = self.tr_box.get("1.0", "end").strip()
        for one in ids:
            if tr:
                self.edits[(self.cur_scope, one)] = tr
            else:
                self.edits.pop((self.cur_scope, one), None)
        self.grid.set(iid, "tr", tr.replace("\n", " "))
        self.grid.set(iid, "st", "●" if tr else "○")
        extra = (" ×%d copies" % len(ids)) if len(ids) > 1 else ""
        self._status("Saved to memory: %s%s  (total edits: %d)" % (sid, extra, len(self.edits)))

    def export_edits(self):
        if not self.edits:
            messagebox.showinfo("No edits", "Nothing has been translated yet.")
            return
        out = {}
        for (scope, sid), tr in self.edits.items():
            out.setdefault(" / ".join(scope), {})[sid] = tr
        p = filedialog.asksaveasfilename(defaultextension=".json", initialdir=app_dir(),
                                         initialfile="translation_uk.json", filetypes=[("JSON", "*.json")])
        if p:
            json.dump(out, open(p, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            self._status("Exported %d edits → %s" % (len(self.edits), p))

    # ---- helpers ----
    def _clear_col2(self):
        self.col2_title.config(text="")
        self.col2.delete(*self.col2.get_children())

    def _clear_grid(self, keep_title=False):
        if not keep_title:
            self.col3_title.config(text="")
        self.grid.delete(*self.grid.get_children())
        self.en_box.config(state="normal")
        self.en_box.delete("1.0", "end")
        self.en_box.config(state="disabled")
        self.tr_box.delete("1.0", "end")


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
