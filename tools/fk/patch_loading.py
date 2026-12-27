"""The loading screen of a map: our picture instead of the DLC's, whose place names are English. The pictures: loading_draw.py."""
import os, struct

from w3i_ls import loading_fields

LS_DIR = "UI\\Glues\\LoadingScreen\\FK_UA\\"


def loading_screen(files, m, ls_dir):
    """Custom loading screen instead of the DLC's WebUI picture (campaign background 101..105, English place labels).
    The map gets a plane model (<ls_dir>/template_LS.mdx, its one texture path rewritten to LS_DIR<map>.dds) and the w3i
    points at it with campaign background -1, as the CSW campaigns do; the DDS itself (DXT1 1920x1080, dds_bc1.py)
    goes in at campaign level (campaign_loading_textures). Returns {member: bytes} for the map."""
    w3i = open(os.path.join(files, "war3map.w3i"), "rb").read()
    start, _, old_model, _ = loading_fields(w3i)
    num_at = start - len(old_model.encode("utf-8")) - 1 - 8
    model_path = LS_DIR + m + "LS.mdx"
    w3i = (w3i[:num_at] + struct.pack("<ii", -1, 64) + model_path.encode("utf-8") + b"\0" + w3i[start:])
    mdx = bytearray(open(os.path.join(ls_dir, "template_LS.mdx"), "rb").read())
    i = mdx.index(b"TEXS") + 8 + 4                  # first texture: int replaceable id, char path[260], int flags
    tex = (LS_DIR + m + ".dds").encode("ascii")
    mdx[i:i + 260] = tex + b"\0" * (260 - len(tex))
    return {"war3map.w3i": w3i, "_HD.w3mod\\" + model_path: bytes(mdx), model_path: bytes(mdx)}


def campaign_loading_textures(maps, ls_dir):
    out = []
    for m in maps:
        p = os.path.join(ls_dir, m + ".dds")
        if os.path.exists(p):
            data = open(p, "rb").read()
            out += [("_HD.w3mod\\" + LS_DIR + m + ".dds", data), (LS_DIR + m + ".dds", data)]
    return out


def apply(m, files, folder):
    if not folder or not os.path.exists(os.path.join(folder, m + ".dds")):
        return {}, None
    return loading_screen(files, m, folder), {"picture": 1}
