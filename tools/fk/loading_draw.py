"""Draws Ukrainian place names on the loading screens of the main campaign.

    python tools/fk/loading_draw.py [--maps UndeadRE01_04 ...]      # <work>/loading_undead/orig/*.png -> ua/<Map>.png + <Map>.dds

To change a name: LABELS below, run it, look at the .png, build.

The pictures (War3.w3mod, LoadingScreen/Campaign/rebirth/02_undead, 2559x1440) have the English names painted on. Each name is found
by its picture (cut out of one original), painted over from the surroundings and written anew in the same place, size and
colours. Fonts, both with all Ukrainian letters, must be installed: "Azeroth International" (regions, lakes) and the
Friz Quadrata look-alike _BLQ55.ttf (places). 1920x1080 DXT1 for patch_loading.py.

The crest of the Forsaken above the title: the game shows it only with its own pictures, so it is painted into ours (as CSW does).
"""
import argparse, os, shutil

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import common
import dds_bc1

FILES = {
    "UndeadRE01": "Undeadre01_Undercity", "UndeadRE01_02": "Undeadre01-02_CapitalRuins", "UndeadRE01_03": "Undeadre01-03_TirisfalGlades",
    "UndeadRE01_04": "Undeadre01-04_SilverpineSprint", "UndeadRE01_05": "Undeadre01-05_ArcaneSanctuary", "UndeadRE01_06": "Undeadre01-06_Cathedral",
    "UndeadRE02": "Undeadre02_Undercity", "UndeadRE02_01": "UndeadRe02-01_ForgottenHollow", "UndeadRE02_02": "UndeadRe02-02_TirisfalGladesVillages",
    "UndeadRE02_03": "Undeadre02-03_BlackrockEncampment", "UndeadRE02_04": "Undeadre02-04_DawnsWatch", "UndeadRE02_06": "Undeadre02-06_ScarletMonastery",
    "UndeadRE03Interlude": "Undeadre03i_Interlude", "UndeadRE03a": "Undeadre03a_CapitalRuins", "UndeadRE03b": "Undeadre03b_Naxxramas",
}
# name: (map to cut it from, box there, Ukrainian lines, style, letter size)
R, L, P = "region", "lake", "place"
LABELS = {
    "Tirisfal Glades": ("UndeadRE02_06", (345, 290, 645, 498), ["Тірісфальське", "перелісся"], R, 74),
    "Lordamere Lake": ("UndeadRE02_06", (690, 938, 995, 1102), ["ОЗЕРО", "ЛОРДАМЕР"], L, 58),
    "Garren's Haunt": ("UndeadRE02_06", (595, 470, 732, 534), ["ФЕРМА", "ҐАРРЕНА"], P, 28),
    "Brill": ("UndeadRE02_06", (920, 508, 1020, 546), ["БРИЛЛЬ"], P, 32),
    "Scarlet Monastery": ("UndeadRE02_06", (1208, 370, 1426, 446), ["БАГРЯНИЙ", "МОНАСТИР"], P, 35),
    "Old Monastery": ("UndeadRE01_02", (1208, 370, 1426, 446), ["СТАРИЙ", "МОНАСТИР"], P, 35),
    "Blackrock Encampment": ("UndeadRE02_06", (1293, 560, 1499, 624), ["ТАБІР", "ЧОРНОГО", "КАМЕНЮ"], P, 27),
    "Balnir Farmstead": ("UndeadRE02_06", (1228, 735, 1392, 798), ["ФЕРМА", "БАЛНІРІВ"], P, 28),
    "Capital City Ruins": ("UndeadRE02_06", (743, 762, 970, 836), ["РУЇНИ", "СТОЛИЦІ"], P, 35),
    "Alterac Ruins": ("UndeadRE02_06", (1222, 1150, 1358, 1218), ["РУЇНИ", "АЛЬТЕРАКА"], P, 30),
    "Silverpine Forest": ("UndeadRE01_04", (665, 270, 1022, 422), ["Сріблястий", "бір"], R, 74),
    "The Sepulcher": ("UndeadRE01_04", (614, 774, 834, 810), ["ГРОБНИЦЯ"], P, 28),
    "Silverlaine Keep": ("UndeadRE01_04", (726, 1106, 906, 1172), ["ФОРТЕЦЯ", "СІЛЬВЕРЛЕЙНА"], P, 28),
    "Ambermill": ("UndeadRE01_04", (1192, 1016, 1364, 1052), ["БУРШТИНОВИЙ", "МЛИН"], P, 28),
    "Dawn's Watch": ("UndeadRE02_04", (816, 628, 1098, 672), ["ВАРТА СВІТАНКУ"], P, 35),
    "Ogre Camp": ("UndeadRE02_04", (892, 820, 974, 882), ["ТАБІР", "ОҐРІВ"], P, 26),
    "Deathknell": ("UndeadRE02_04", (1224, 1006, 1386, 1042), ["ПОХОРОННИЙ", "ДЗВІН"], P, 28),
    "Whispering Forest": ("UndeadRE02_04", (572, 1124, 926, 1272), ["Шепітливий", "ліс"], R, 74),
}
STYLE = {   # letters, halo around them (colour, blur, strength), line height
    R: dict(fill=(207, 208, 92), halo=(48, 46, 14), blur=5, strength=1.6, step=1.02, gloss=True),
    L: dict(fill=(47, 69, 84), halo=(126, 158, 160), blur=2, strength=.55, step=.98, gloss=False),
    P: dict(fill=(72, 44, 14), halo=(214, 170, 74), blur=3, strength=.75, step=1.1, gloss=False),
}
CREST = "wc3_map_raceicon_forsaken.png"
CREST_HUMAN = "wc3_map_raceicon_human.png"                  # of the prologue; fills its square, therefore smaller
CREST_AT, CREST_SIZE, HUMAN_SIZE = (1492, 306), 460, 425                     # middle and size as in the original, in 1920x1080; the title begins at y 531


def crest(im, path, size=CREST_SIZE):
    """The crest with a soft shadow, above the place where the game writes the title (UI/FrameDef/Glue/Loading.fdf)."""
    c = Image.open(path).convert("RGBA").resize((size, size), Image.LANCZOS)
    c = c.crop(c.getchannel("A").getbbox())
    x, y = CREST_AT[0] - c.width // 2, CREST_AT[1] - c.height // 2
    shade = Image.new("L", im.size, 0)
    shade.paste(c.getchannel("A").point(lambda v: v * 45 // 100), (x + 3, y + 6))
    im = Image.composite(Image.new("RGB", im.size, (28, 16, 4)), im, shade.filter(ImageFilter.GaussianBlur(7)))
    im.paste(c, (x, y), c)
    return im


def load(d, m):
    return np.array(Image.open(os.path.join(d, FILES[m] + ".png")).convert("RGB"))


def find(img, cut):
    """Where a name stands in this picture, or None. Compared by edges, the ground under it differs."""
    e = lambda x: cv2.Laplacian(cv2.GaussianBlur(cv2.cvtColor(x, cv2.COLOR_RGB2GRAY), (0, 0), 1.2).astype(np.float32), cv2.CV_32F, ksize=3)
    _, best, _, at = cv2.minMaxLoc(cv2.matchTemplate(e(img), e(cut), cv2.TM_CCOEFF_NORMED))
    return best, at


def letters(cut, style):
    """Mask of the painted letters with their halo."""
    g = cut.astype(np.float32)
    back = np.stack([cv2.medianBlur(cut[..., k], 61 if min(cut.shape[:2]) > 61 else min(cut.shape[:2]) // 2 * 2 - 1) for k in range(3)], -1).astype(np.float32)
    lum = (g - back) @ np.array([.3, .59, .11], np.float32)
    if style == R:
        m = (g[..., 1] - g[..., 2] > 62) & (g[..., 1] > 128)
    else:
        m = lum < (-9 if style == L else -14)
    m = m.astype(np.uint8)
    n, lab, stat, _ = cv2.connectedComponentsWithStats(m, connectivity=8)
    for k in range(1, n):
        if stat[k, cv2.CC_STAT_AREA] < 12:
            m[lab == k] = 0
    r = {R: 9, L: 7, P: 6}[style]
    return cv2.dilate(m, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * r + 1, 2 * r + 1)))


def erase(img, box, style, keep):
    """Paint the name over: colours from around it, grain from the parchment."""
    x0, y0, x1, y1 = box
    p = 46
    X0, Y0, X1, Y1 = max(x0 - p, 0), max(y0 - p, 0), min(x1 + p, img.shape[1]), min(y1 + p, img.shape[0])
    part = img[Y0:Y1, X0:X1].copy()
    m = np.zeros(part.shape[:2], np.uint8)
    m[y0 - Y0:y1 - Y0, x0 - X0:x1 - X0] = letters(img[y0:y1, x0:x1], style)
    red = (part[..., 0].astype(int) - part[..., 1] > 85) & (part[..., 0] > 170)          # the route and the cross stay
    m[cv2.dilate(red.astype(np.uint8), np.ones((9, 9), np.uint8)) > 0] = 0
    img[Y0:Y1, X0:X1] = fill(part, m, x0 * 7 + y0)


def fill(part, m, seed):
    """The picture without what the mask covers."""
    new = cv2.inpaint(cv2.cvtColor(part, cv2.COLOR_RGB2BGR), m, 7, cv2.INPAINT_TELEA)
    new = cv2.cvtColor(new, cv2.COLOR_BGR2RGB).astype(np.float32)
    soft = cv2.GaussianBlur(new, (0, 0), 4)
    grain = part.astype(np.float32) - cv2.GaussianBlur(part.astype(np.float32), (0, 0), 3)
    calm = grain[m == 0].std(0).mean() * .55
    noise = cv2.GaussianBlur(np.random.default_rng(seed).normal(0, 1, m.shape).astype(np.float32), (0, 0), .8)
    a = cv2.GaussianBlur(m.astype(np.float32), (0, 0), 2)[..., None]
    out = part * (1 - a) + (soft + (noise / noise.std() * min(calm, 5))[..., None]) * a
    return np.clip(out, 0, 255).astype(np.uint8)


def spell(d, x, y, text, font, size):
    """Letter by letter, for two faults of the fonts: a hole in front of "л" (its tail counts as width) and a "Ґ" that
    looks like "Г". d = None: only the width."""
    x0 = x
    for i, c in enumerate(text):
        if c == "л" and i:
            x -= size * .12
        if d:
            d.text((x, y), "Г" if c == "Ґ" else c, font=font, fill=255)
            if c == "Ґ":
                b = d.textbbox((x, y), "Г", font=font)
                d.polygon([(b[2] - size * .085, b[1] + size * .08), (b[2] - size * .07, b[1] - size * .12), (b[2], b[1] - size * .12),
                           (b[2], b[1] + size * .08)], fill=255)
        x += font.getlength(c)
    return x - x0


def write(img, centre, top, lines, style, size, fonts, gloss=True):
    st = STYLE[style]
    font = ImageFont.truetype(fonts[style], size)
    h, w = img.shape[:2]
    mask = Image.new("L", (w, h), 0)
    d = ImageDraw.Draw(mask)
    y = top
    for t in lines:
        spell(d, centre - spell(None, 0, 0, t, font, size) / 2, y, t, font, size)
        y += int(size * st["step"])
    m = np.asarray(mask, np.float32) / 255
    halo = np.asarray(mask.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(st["blur"])), np.float32) / 255
    halo = np.clip(halo * st["strength"], 0, .92)[..., None]
    o = img.astype(np.float32)
    o = o * (1 - halo) + np.array(st["halo"], np.float32) * halo
    fill = np.zeros_like(o) + np.array(st["fill"], np.float32)
    if st["gloss"] and gloss:                                         # lighter on top, as the original letters
        yy = (np.arange(h) - top)[:, None, None] % int(size * st["step"]) / (size * st["step"])
        fill = fill * (1.08 - .2 * yy)
    a = m[..., None]
    return np.clip(o * (1 - a) + fill * a, 0, 255).astype(np.uint8)


def save(im, out, m):
    im.save(os.path.join(out, m + ".png"))
    with open(os.path.join(out, m + ".dds"), "wb") as f:
        f.write(dds_bc1.encode(os.path.join(out, m + ".png")))


def dark(part, grow):
    """Mask of dark letters with their light halo."""
    lum = part.astype(np.float32) @ np.array([.3, .59, .11], np.float32)
    return cv2.dilate((lum < cv2.medianBlur(lum.astype(np.uint8), 41) - 28).astype(np.uint8), cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * grow + 1,) * 2))


def stamp(img, src, shape, by, grow=2):
    """Copy one letter of `src`, cut out along `shape` (its neighbours stay out), into `img`, moved by (x, y)."""
    shape, p = np.array(shape), 30
    (x0, y0), (x1, y1) = shape.min(0), shape.max(0)
    part = src[y0 - p:y1 + p, x0 - p:x1 + p]
    inside = np.zeros(part.shape[:2], np.uint8)
    cv2.fillPoly(inside, [shape - (x0 - p, y0 - p)], 1)
    a = cv2.GaussianBlur((dark(part, grow) * inside).astype(np.float32), (0, 0), 1)[..., None]
    X, Y = x0 - p + by[0], y0 - p + by[1]
    h, w = part.shape[:2]
    img[Y:Y + h, X:X + w] = np.clip(img[Y:Y + h, X:X + w] * (1 - a) + part * a, 0, 255).astype(np.uint8)


def wipe(img, shape, grow):
    """Take everything out of a shape. The letters around it do not colour the new ground."""
    shape, p = np.array(shape), 40
    (x0, y0), (x1, y1) = shape.min(0), shape.max(0)
    part = img[y0 - p:y1 + p, x0 - p:x1 + p].copy()
    inside = np.zeros(part.shape[:2], np.uint8)
    cv2.fillPoly(inside, [shape - (x0 - p, y0 - p)], 1)
    a = cv2.GaussianBlur(inside.astype(np.float32), (0, 0), .8)[..., None]
    new = fill(part, inside | dark(part, grow), int(x0))
    img[y0 - p:y1 + p, x0 - p:x1 + p] = (part * (1 - a) + new * a).astype(np.uint8)


def box(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def correct_names(m, img, region):
    """Four names on the user's pictures that are otherwise in the dictionary and in the main campaign. The letters come from the same pictures."""
    old = img.copy()
    if m in ("HumanRE01", "HumanRE02"):
        # «Тирисфальські галявини»: the font of the main campaign
        erase(img, (222, 222, 594, 354), R, None)
        img = write(img, 408, 226, ["Тірісфальське", "перелісся"], R, 57, {R: region}, gloss=False)
        # «Альтераку» -> «Альтерака»
        wipe(img, box(1032, 894, 1058, 925), 5)
        stamp(img, old, [(996, 895), (1006, 895), (1012, 913), (1012, 922), (990, 922), (990, 916), (995, 908)], (42, 0))
        # «Брілл» -> «Брилль»: И from «руїни», Ь from «Альтераку»
        wipe(img, box(681, 377, 774, 404), 5)
        for shape, by in ((box(683, 377, 702, 404), (-15, 0)), (box(702, 377, 720, 404), (-15, 0)), (box(988, 866, 1011, 893), (-283, -489)),
                          (box(729, 377, 750, 404), (-2, 0)), (box(729, 377, 750, 404), (19, 0)),
                          ([(924, 896), (937, 896), (937, 905), (943, 908), (943, 923), (924, 923)], (-155, -519))):
            stamp(img, old, shape, by)
    if m == "HumanRE04":
        # «Стратгольму» -> «Стратгольма», with the tail of the «у»
        wipe(img, [(829, 392), (829, 408), (831, 430), (839, 442), (840, 451), (766, 451), (766, 448), (754, 448), (748, 451), (748, 502), (884, 502), (884, 392)], 7)
        stamp(img, old, [(567, 396), (582, 396), (590, 412), (598, 442), (598, 453), (549, 453), (549, 441), (561, 425)], (285, 0), 4)
    return img


def prologue(region):
    """The user's own pictures (<work>/loading_ua/*.png, never changed) with four names corrected and the crest of the Alliance -> loading_ua/crest/"""
    c = common.CAMPAIGNS["prologue"]
    src, out = common.work("loading_ua"), common.work(c["loading"])
    os.makedirs(out, exist_ok=True)
    shutil.copy(os.path.join(src, "template_LS.mdx"), out)
    for m in c["maps"]:
        img = correct_names(m, np.array(Image.open(os.path.join(src, m + ".png")).convert("RGB")), region)
        save(crest(Image.fromarray(img), os.path.join(src, "orig", CREST_HUMAN), HUMAN_SIZE), out, m)
        print(m, "| names, crest" if m in ("HumanRE01", "HumanRE02", "HumanRE04") else "| crest")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--orig", default=common.work("loading_undead", "orig"))
    ap.add_argument("--out", default=common.work(common.MAIN["loading"]))
    ap.add_argument("--fonts", default=os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\Windows\Fonts"))
    ap.add_argument("--maps", nargs="+", default=list(FILES))
    ap.add_argument("--prologue", action="store_true", help="only the pictures of the prologue: names and crest")
    a = ap.parse_args()
    region = os.path.join(a.fonts, "Azeroth International .ttf")
    if a.prologue:
        return prologue(region)
    fonts = {R: region, L: region, P: os.path.join(a.fonts, "_BLQ55.ttf")}
    os.makedirs(a.out, exist_ok=True)
    cuts = {}
    for name, (m, box, *_rest) in LABELS.items():
        x0, y0, x1, y1 = box
        cuts[name] = load(a.orig, m)[y0:y1, x0:x1]
    for m in a.maps:
        img, seen, todo = load(a.orig, m), [], []
        clean = img.copy()
        for name, (_, box, lines, style, size) in LABELS.items():
            best, (x, y) = find(img, cuts[name])
            if best < .8:                                   # "Old" and "Scarlet Monastery" share a word: .6
                continue
            h, w = cuts[name].shape[:2]
            seen.append("%s %.2f" % (name, best))
            todo.append(((x, y, x + w, y + h), lines, style, size))
        for box, lines, style, size in todo:
            erase(clean, box, style, None)
        for (x0, y0, x1, y1), lines, style, size in todo:
            height = size * STYLE[style]["step"] * len(lines)
            top = (y0 + y1) / 2 - height / 2 - size * .04
            if height > (y1 - y0) * 1.3:                    # two lines where one was: downwards, the icon is above
                top = y0 + size * .1
            clean = write(clean, (x0 + x1) / 2, int(top), lines, style, size, fonts)
        im = Image.fromarray(clean).resize((1920, 1080), Image.LANCZOS)
        im = crest(im, os.path.join(a.orig, CREST))
        save(im, a.out, m)
        print(m, "|", "; ".join(seen) or "no names")


if __name__ == "__main__":
    main()
