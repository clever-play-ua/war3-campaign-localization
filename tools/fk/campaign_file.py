"""The campaign itself: war3campaign.w3f and .wts with the menu, its video, picture and texts."""
import re, struct


def w3s(t):
    return t.encode("utf-8") + b"\0"

MENU_VIDEO = "UI\\Glues\\FK_UA\\fk_%s.webm"           # % race: "human" (prologue) or "undead" (main campaign)
PREVIEW = "UI\\Glues\\FK_UA_BannerSquare%s.tga"   # % "" or "_undead"; as CSW: UI\\Glues\\CSW_ROA_BannerSquare.tga, 1024x1024 32-bit
# Too long a text here and the game shows NO custom campaign at all, neither ours nor any other, or hangs: a description of 953 bytes on
# 21 December 2026, one of 961 on the 27th. Where exactly the limit lies is not known, so these are the longest that were seen working in the
# game (bytes in UTF-8, a Cyrillic letter has 2, a line break 2). Raise them only after a look at the campaign list in the game.
LONGEST = {"name": 86, "description": 296}


def list_faults(**texts):
    """What is wrong with the texts of the campaign list: name=..., description=... (build.py and check.py refuse such a campaign)."""
    out = []
    for k, t in texts.items():
        n = len(re.sub(r"\r?\n", "\r\n", t or "").encode("utf-8"))
        if not n:
            out.append("the campaign has no %s (config.json)" % k)
        elif n > LONGEST[k]:
            out.append("the %s of the campaign is too long: %d bytes, at most %d. The game would show no custom campaign at all" % (k, n, LONGEST[k]))
    return out


def list_texts(w3f, wts):
    """{"name", "description"} as a finished war3campaign.w3f and .wts hold them."""
    strings = {int(n): t for n, t in re.findall(r"STRING (\d+)\s*\{\r?\n(.*?)\r?\n\}", wts.decode("utf-8-sig"), re.S)}
    fields = [x.decode("utf-8") for x in w3f[12:].split(b"\0")[:4]]                                       # name, difficulty, author, description
    real = [strings.get(int(x[8:]), "") if x.startswith("TRIGSTR_") else x for x in fields]
    return {"name": real[0], "description": real[3]}


def menu_race(maps):
    """The campaign menu of the DLC has two looks: Human for the prologue, Undead for the main campaign."""
    return ("Undead", "_undead") if maps[0].startswith("Undead") else ("Human", "")


def campaign_files(maps, name, titles, description, video=False, preview=False):
    """(war3campaign.w3f, war3campaign.wts) bytes. Layout v3 checked against a current World Editor campaign.
    `titles`: {map: (header, title)}, the maps that are menu entries."""
    faults = list_faults(name=name, description=description)
    if faults:
        raise SystemExit("not built: " + "; ".join(faults))
    menu = [m for m in maps if m in titles]
    strings, ids = [], {}

    def ref(text):
        n = len(strings) + 1
        strings.append((n, text))
        return "TRIGSTR_%03d" % n

    f = struct.pack("<iii", 3, 1, 7003)
    f += w3s(ref(name)) + w3s(ref("Нормальна")) + w3s(ref("Blizzard Entertainment"))
    f += w3s(ref(description))
    f += struct.pack("<ii", 3, -1)                                       # difficulty flags, custom background
    # custom backdrop: a .webm makes the WebUI play it (campaignBgVideo -> "campaign-background-video/<campaign>"),
    # as the DLC's own menu does with Webms/fk_human.webm; else the DLC's 3D backdrop model
    race, suffix = menu_race(maps)
    f += w3s(MENU_VIDEO % race.lower() if video else "UI\\Glues\\SinglePlayer\\%sRECampaign3D\\%sRECampaign3D.mdx" % (race, race))
    f += w3s(PREVIEW % suffix if preview else "")     # "minimap" picture = the image of the custom campaign list (WebUI
                                             # "campaign-preview/<file>")
    f += struct.pack("<i", -1) + w3s("Sound\\Ambient\\%sGlueScreenLoop1.flac" % race)           # custom ambient sound
    f += struct.pack("<i", -1) + b"\0" * 48                              # fog / UI race block (as WE writes it)
    f += struct.pack("<i", len(menu))
    for i, m in enumerate(menu):
        head, title = titles.get(m) or (m, m)
        # only the first mission visible, as WE/CSW write it; the maps unlock the next ones (patch_menu.py)
        f += struct.pack("<i", 3 if i == 0 else 0) + w3s(ref(head)) + w3s(ref(title)) + w3s(m + ".w3x")
    f += struct.pack("<i", len(maps)) + b"".join(w3s("") + w3s(m + ".w3x") for m in maps)
    # line breaks inside a string as CRLF, as the World Editor and CSW write them. (What made the game drop the whole
    # custom campaign list was the description's length, see LONGEST, not the line breaks.)
    wts = "\ufeff" + "".join("STRING %d\r\n{\r\n%s\r\n}\r\n\r\n" % (n, re.sub(r"\r?\n", "\r\n", t))
                              for n, t in strings)
    return f, wts.encode("utf-8")
