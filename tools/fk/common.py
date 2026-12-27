"""What the scripts of this folder share: config.json, the folders, the maps, the texts of a map. Nothing of the translation itself.

config.json is the one place for names, maps, menu entries and folders. The environment variables WC3_GAME and FK_WORK win over
its "game" and "work". A "version" is a folder with the data of one version of the game:

    <version>/w3xd/<Map>.files/   the decrypted map          <version>/api/common.j, Blizzard.j
    <version>/lua/<Map>.lua       its decompiled script      <version>/game/...    tables and strings of the game
    <version>/luac/<Map>.luac     Blizzard's bytecode        <version>/keys.json   content keys of the files we depend on
    <version>/unchanged.json      {map: the version that has it}: maps that Blizzard did not touch are not unpacked a second time

"versions" in config.json names those folders (inside the work folder), "version" is the one the translation is made for.
"""
import glob, json, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
TOOLS = os.path.dirname(HERE)
REPO = os.path.dirname(TOOLS)
for _p in (TOOLS, HERE):                                    # this folder first, then tools/ (casc.py, w3mpq.py, mpq_build.py ...)
    if _p in sys.path:
        sys.path.remove(_p)
    sys.path.insert(0, _p)
if hasattr(sys.stdout, "reconfigure"):                      # Ukrainian names on a Windows console
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

CONFIG_FILE = os.path.join(HERE, "config.json")
CONFIG = json.load(open(CONFIG_FILE, encoding="utf-8"))
GAME = os.environ.get("WC3_GAME") or CONFIG["game"]
WORK = os.environ.get("FK_WORK") or CONFIG["work"]
CAMPAIGNS = CONFIG["campaigns"]
MAIN, PROLOGUE = CAMPAIGNS["main"], CAMPAIGNS["prologue"]
ACT1, ACT2 = MAIN["acts"]
MAPS = MAIN["maps"]
FILMS = ("UndeadRE03Interlude", "HumanRE02Interlude")         # the interludes are films: no hero to look at
HERO_MAPS = [m for c in CAMPAIGNS.values() for m in c["maps"] if m not in FILMS]
PREFIX = "UA_"                                               # our caches and save folder never mix with those of the DLC

WTS = re.compile(r"STRING (\d+)\r?\n(//[^\r\n]*\r?\n)?\{\r?\n(.*?)\r?\n\}", re.S)
FACE = re.compile(r'(\["(\w+)"[^\]]*\])(.*?)(\[/"\2"\])', re.S)


def work(*p):
    return os.path.join(WORK, *p)


def object_files(*campaigns):
    """The files with the names and tooltips of the game's objects: heroes_uk.json, objects_uk.json (all campaigns if none is given)."""
    paths = [os.path.join(REPO, c["texts"], n) for c in campaigns or CAMPAIGNS.values() for n in ("heroes_uk.json", "objects_uk.json")]
    return [p for p in paths if os.path.exists(p)]


def campaign_of(m):
    """The campaign (dict of config.json) a map belongs to."""
    return next(c for c in CAMPAIGNS.values() if m in c["maps"])


def campaign(name):
    if name not in CAMPAIGNS:
        sys.exit("campaign %r? one of: %s" % (name, ", ".join(CAMPAIGNS)))
    return CAMPAIGNS[name]


class Version:
    """The folders of one version of the game."""

    def __init__(self, name=None):
        """`name` = 3.0.1.24371, or the path of a folder made like one"""
        self.spec = name or CONFIG["version"]
        self.name = os.path.basename(self.spec.rstrip("/\\"))
        known = CONFIG["versions"].get(self.spec)
        self.dir = os.path.normpath(work(known if known is not None else os.path.join("versions", self.spec)))
        self.api = os.path.join(self.dir, "api")
        self.game = os.path.join(self.dir, "game")
        self.keys = os.path.join(self.dir, "keys.json")
        p = os.path.join(self.dir, "unchanged.json")
        self.unchanged = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}

    def home(self, m):
        """The folder that holds map m: that of this version, or of the older one it is unchanged from."""
        return Version(self.unchanged[m]).home(m) if m in self.unchanged else self.dir

    def files(self, m):
        return os.path.join(self.home(m), "w3xd", m + ".files")

    def lua(self, m):
        return os.path.join(self.home(m), "lua", m + ".lua")

    def luac(self, m):
        return os.path.join(self.home(m), "luac", m + ".luac")

    def script(self, m):
        return open(self.lua(m), encoding="utf-8").read()

    def ready(self, maps):
        """Maps that are not unpacked, decrypted and decompiled yet."""
        return [m for m in maps if not (os.path.exists(self.lua(m)) and os.path.isdir(self.files(m)))]


def versions():
    """Names of all versions that have a folder."""
    return list(dict.fromkeys(list(CONFIG["versions"]) + [os.path.basename(p) for p in sorted(glob.glob(work("versions", "*"))) if os.path.isdir(p)]))


def newest():
    """The version unpacked last that is not in use yet, or None."""
    d = [p for p in glob.glob(work("versions", "*")) if os.path.isdir(p) and os.path.basename(p) != CONFIG["version"]]
    return os.path.basename(max(d, key=os.path.getmtime)) if d else None


def wts_strings(files, loc="enUS"):
    """{string id: text} of a map folder."""
    p = os.path.join(files, "war3map.wts") if loc == "enUS" else os.path.join(files, "_Locales", loc + ".w3mod", "war3map.wts")
    if not os.path.exists(p):
        return {}
    return {int(m.group(1)): m.group(3) for m in WTS.finditer(open(p, encoding="utf-8-sig").read())}


def dialogue_file(m):
    """FK/ukUA/<campaign>/<NN>_<Map>_<Title>/dialogue_uk.json of a map, or None."""
    hits = [p for p in glob.glob(os.path.join(REPO, "FK", "ukUA", "*", "*", "dialogue_uk.json"))
            if re.fullmatch(r"\d+_%s(_[A-Z]\w*)?" % re.escape(m), os.path.basename(os.path.dirname(p)))]
    return hits[0] if hits else None


def plain(text):
    """A text without the tags for the faces and without colours: what is compared, searched and spoken."""
    t = re.sub(r'\[/?"[^\]]*\]', "", text or "")
    return re.sub(r"\|c[0-9a-fA-F]{8}|\|r", "", t).replace("\r\n", "\n").strip()


def read_json(p, default=None):
    if default is not None and not os.path.exists(p):
        return default
    return json.load(open(p, encoding="utf-8"))


def write_json(p, data, indent=1):
    """Line ends as they are in the file already, so git shows only what changed."""
    old = open(p, "rb").read(4000) if os.path.exists(p) else b""
    t = json.dumps(data, ensure_ascii=False, indent=indent)
    tail = "\n" if not old or open(p, "rb").read().endswith(b"\n") else ""
    os.makedirs(os.path.dirname(os.path.abspath(p)), exist_ok=True)
    open(p, "w", encoding="utf-8", newline="\r\n" if b"\r\n" in old else "\n").write(t + tail)
