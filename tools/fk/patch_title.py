"""Name and picture of a map in the list of saves. Blizzard's maps are called "UndeadRE01_02" there, and beside the save stands the minimap.

The names come from "titles" in config.json and go to the three places that hold the name of a map: war3map.w3i, SetMapName() in the script,
and the header of the .w3x (build.py). The picture is the one of the campaign, made smaller: war3mapPreview.tga, the name under which the
World Editor and the lists of the game look for the picture of a map. The minimap (war3mapMap.blp) is not touched: the game itself uses it."""
import functools, io, os, re, struct

import common

PREVIEW, SIZE = "war3mapPreview.tga", 256
NAME = re.compile(r'SetMapName\("[^"\n]*"\)')


@functools.lru_cache
def picture(path):
    """The picture as the World Editor writes it: 256 x 256, 32 bits, not compressed, first line at the bottom."""
    from PIL import Image
    out = io.BytesIO()
    Image.open(path).convert("RGBA").resize((SIZE, SIZE), Image.LANCZOS).save(out, "TGA", compression=None, orientation=-1)
    data = out.getvalue()
    assert data[2] == 2 and struct.unpack_from("<HH", data, 12) == (SIZE, SIZE) and data[16:18] == b"\x20\x08", data[:18].hex()
    return data[:18 + SIZE * SIZE * 4]


def fields(w3i):
    """(offset of the name, [name, author, description, players]) as they stand in war3map.w3i"""
    version = struct.unpack_from("<i", w3i)[0]
    start = at = 4 + (8 if version >= 16 else 0) + (16 if version >= 27 else 0)
    out = []
    for _ in range(4):
        end = w3i.index(b"\0", at)
        out.append(w3i[at:end])
        at = end + 1
    return start, out


def title(m, campaign):
    return campaign["titles"][m]


def apply(m, w3i, lua, campaign):
    """({member: bytes}, script, counts). w3i: as the loading screen patch left it."""
    name = title(m, campaign)
    start, old = fields(w3i)
    new = [name.encode("utf-8")] + old[1:]
    w3i = w3i[:start] + b"\0".join(new) + w3i[start + len(b"\0".join(old)):]
    lua, n = NAME.subn(lambda _: 'SetMapName("%s")' % name, lua)
    assert n == 1, "SetMapName: %d times" % n
    return {"war3map.w3i": w3i, PREVIEW: picture(common.work(campaign["preview"]))}, lua, {"name": n, "picture": 1}
