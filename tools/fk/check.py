"""Checks a finished campaign file before it goes to the game.

    python tools/fk/check.py [main | prologue | <campaign.w3n>]      # default: main, as build.py left it

Reads the .w3n back from disk, not the build's variables: every member of every map unpacks, war3map.lua compiles in
Lua 5.3, every voice file the script names is in the map (and none lies there unused), every TRIGSTR the script uses
has a text, no word stands anywhere that this translation does not use ("forbidden_words" in config.json), the closing films have picture, sound and captions, in the map and in the campaign file, name and description are short enough for
the campaign list (too long a one empties the whole list in the game). Ends with exit code 1 if anything is wrong. Needs lupa.
"""
import re
import sys

import campaign_file
import common
import patch_interface
import patch_outro
import patch_title
import w3mpq

SOUND = (".ogg", ".mp3", ".wav", ".flac")
FORBIDDEN = common.CONFIG["forbidden_words"]
WORDS = re.compile(r"(%s)\w*" % "|".join(FORBIDDEN), re.I)
SKIP = ("(attributes)", "(signature)")          # names every reader tries; our archives have neither


def films(names, wanted):
    """What the closing films lack in a list of members (lower case)."""
    parts = lambda f: [r"movies\audio\%s.ogg", r"movies\captions\%s.srt", r"_locales\enus.w3mod\movies\captions\%s.srt"] + (
        [r"movies\%s" + w + ".avi" for w in patch_outro.WIDTHS] if f != "OutroRE" else [])
    return ["no such file: " + p % f.lower() for f in wanted for p in parts(f) if p % f.lower() not in names]


def words(name, data):
    """Words that are not allowed in our texts, with the one to use instead: in strings, object names, tooltips and the script."""
    if name.lower().endswith(SOUND + (".avi", ".webm", ".mp4", ".dds", ".blp", ".tga", ".mdx")):
        return []
    text = data.decode("utf-8", "ignore")
    return ["%s: the word «%s», use «%s»" % (name, " ".join(text[max(0, g.start() - 30):g.end()].split()), FORBIDDEN[g.group(1).lower()])
            for g in WORDS.finditer(text)]


def list_of_saves(name, m, header):
    """What is wrong with the name and the picture of a map in the list of saves."""
    key = name[:-4]
    want = next((c["titles"][key] for c in common.CAMPAIGNS.values() if key in c["titles"]), None)
    have = {"war3map.w3i": patch_title.fields(m.read("war3map.w3i"))[1][0].decode("utf-8"),
            "the header": header[8:header.index(b"\0", 8)].decode("utf-8"),
            "the script": "".join(re.findall(r'SetMapName\("([^"]*)"\)', m.read("war3map.lua").decode("utf-8")))}
    faults = ["the name in %s is «%s», not «%s»" % (k, v, want) for k, v in have.items() if v != want]
    return faults + ([] if m.read(patch_title.PREVIEW) else ["no picture for the list of saves"])


def check_map(name, m, compile_lua):
    """(line to print, faults) for one opened map"""
    faults, size = [], 0
    names = {x.lower(): x for x in m.names() if x not in SKIP}
    for x in names.values():
        data = m.read(x)
        if data is None:
            faults.append("does not unpack: " + x)
        else:
            size += len(data)
            faults += words(x, data)
    lua = m.read("war3map.lua").decode("utf-8")
    error = compile_lua(lua)
    if error:
        faults.append("Lua: " + error)
    called = {p.replace("\\\\", "\\").replace("/", "\\").lower()
              for p in re.findall(r'"([^"\n]*FK_UA[^"\n]*\.(?:ogg|wav|flac|mp3))"', lua, re.I)}
    ours = {x for x in names if "fk_ua" in x and x.endswith(SOUND)}
    faults += ["no such file: " + x for x in sorted(called - ours)] + ["never played: " + x for x in sorted(ours - called)]
    if "function FKOutro_Play" in lua:
        faults += films(names, patch_outro.FILMS.values())
    texts = set(re.findall(r"STRING (\d+)", m.read("war3map.wts").decode("utf-8-sig")))
    skin = (m.read(patch_interface.SKIN) or b"").decode("utf-8")
    used = {str(int(t)) for t in re.findall(r"TRIGSTR_(\d+)", lua + skin)}
    faults += ["not in war3mapSkin.txt: " + k for k in common.read_json(patch_interface.TEXTS)["frame_def"] if k + "=TRIGSTR_" not in skin]
    faults += ["no text for TRIGSTR_" + t for t in sorted(used - texts, key=int)]
    return "%-24s %3d files %5.1f MB, %3d voice files, %4d texts" % (name, len(names), size / 1e6, len(ours), len(texts)), faults


def main(path=None):
    path = path or (sys.argv[1] if len(sys.argv) > 1 else "main")
    if path in common.CAMPAIGNS:
        path = common.work("builds", common.CAMPAIGNS[path]["file"])
    from lupa.lua53 import LuaRuntime
    compile_lua = LuaRuntime().eval("function(s) local f, e = load(s, 'war3map.lua', 't'); return not f and e or nil end")
    camp, bad = w3mpq.MpqArchive(path), 0
    for name in sorted(n for n in camp.names() if n not in SKIP):
        if name.lower().endswith(".w3x"):
            m = w3mpq.open_nested(camp, name)
            line, faults = check_map(name, m, compile_lua)
            faults += list_of_saves(name, m, camp.read(name)[:512])
            print(line, "OK" if not faults else "FAULTS %d" % len(faults))
        else:
            data = camp.read(name)
            faults = words(name, data) if data is not None else [name + " does not unpack"]
        for f in faults[:10]:
            print("   ", f)
        bad += len(faults)
    ours = {n.lower() for n in camp.names()}
    if any("fkoutro" in n for n in ours):
        faults = films(ours, patch_outro.FILMS.values())
        print("closing film in the campaign file", "OK" if not faults else faults)
        bad += len(faults)
    texts = campaign_file.list_texts(camp.read("war3campaign.w3f"), camp.read("war3campaign.wts"))
    faults = campaign_file.list_faults(**texts)
    print("campaign list: %s" % ", ".join("%s %d bytes" % (k, len(t.encode("utf-8"))) for k, t in texts.items()), "OK" if not faults else "FAULT")
    for f in faults:
        print("   ", f)
    bad += len(faults)
    print("faults: %d" % bad)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
