"""Flat, editorial-style garment illustrations drawn with Pillow.

Used by `seed_demo` so a fresh install looks finished before the owner uploads real
photography. Flat colour only (no gradients), in the brand palette.
"""
import io
import math
import re

from PIL import Image, ImageDraw

BROWN = (61, 43, 37)


def _rgb(hex_or_tuple):
    if isinstance(hex_or_tuple, tuple):
        return hex_or_tuple
    h = hex_or_tuple.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def shade(color, f):
    """f < 1 darkens, f > 1 lightens toward white."""
    r, g, b = _rgb(color)
    if f <= 1:
        return (int(r * f), int(g * f), int(b * f))
    k = f - 1
    return (int(r + (255 - r) * k), int(g + (255 - g) * k), int(b + (255 - b) * k))


class Canvas:
    """Draws in a 800x1000 design space, supersampled 2x."""

    def __init__(self, size, bg, scale=1.0, ox=0, oy=0):
        self.w, self.h = size
        self.ss = 2
        self.img = Image.new("RGB", (self.w * self.ss, self.h * self.ss), _rgb(bg))
        self.d = ImageDraw.Draw(self.img)
        self.s = scale * self.ss * self.w / 800
        self.ox, self.oy = ox * self.ss, oy * self.ss

    def P(self, x, y):
        return (self.ox + x * self.s, self.oy + y * self.s)

    def poly(self, pts, fill):
        self.d.polygon([self.P(x, y) for x, y in pts], fill=_rgb(fill))

    def ell(self, box, fill=None, outline=None, width=1):
        x0, y0, x1, y1 = box
        self.d.ellipse([*self.P(x0, y0), *self.P(x1, y1)], fill=_rgb(fill) if fill else None,
                       outline=_rgb(outline) if outline else None, width=int(width * self.s))

    def line(self, pts, fill, width=4):
        self.d.line([self.P(x, y) for x, y in pts], fill=_rgb(fill), width=max(1, int(width * self.s)), joint="curve")

    def arc(self, box, a0, a1, fill, width=4):
        x0, y0, x1, y1 = box
        self.d.arc([*self.P(x0, y0), *self.P(x1, y1)], a0, a1, fill=_rgb(fill), width=max(1, int(width * self.s)))

    def rect(self, box, fill):
        x0, y0, x1, y1 = box
        self.d.rectangle([*self.P(x0, y0), *self.P(x1, y1)], fill=_rgb(fill))

    def result(self):
        return self.img.resize((self.w, self.h), Image.LANCZOS)


# --------------------------------------------------------------- pieces
def _hanger(c):
    c.arc((378, 70, 422, 114), 200, 520, BROWN, 5)
    c.line([(400, 112), (400, 140)], BROWN, 5)
    c.line([(400, 140), (250, 232)], BROWN, 5)
    c.line([(400, 140), (550, 232)], BROWN, 5)


def _shadow(c, y=955, w=230, bg=None):
    c.ell((400 - w, y - 14, 400 + w, y + 14), fill=bg)


def _hem(x0, x1, y, amp=14, n=14):
    return [(x0 + (x1 - x0) * i / n, y + math.sin(i / n * math.pi * 3) * amp) for i in range(n + 1)]


def dress(c, col, bg):
    d, l = shade(col, 0.82), shade(col, 1.12)
    _hanger(c)
    c.poly([(310, 232), (350, 232), (340, 300), (300, 330)], d)      # sleeves
    c.poly([(490, 232), (450, 232), (460, 300), (500, 330)], d)
    c.poly([(300, 330), (240, 305), (232, 352), (298, 372)], d)
    c.poly([(500, 330), (560, 305), (568, 352), (502, 372)], d)
    c.poly([(312, 232), (488, 232), (472, 470), (328, 470)], col)    # bodice
    c.poly([(328, 470), (472, 470)] + _hem(618, 182, 905)[:], col)
    c.poly([(360, 232), (440, 232), (400, 318)], bg)                 # neckline
    c.rect((326, 452, 474, 486), d)                                    # waist band
    for i in range(1, 7):                                              # soft pleats
        x_top = 328 + (472 - 328) * i / 7
        x_bot = 182 + (618 - 182) * i / 7
        c.line([(x_top, 488), (x_bot, 900)], l if i % 2 else d, 3)


def top(c, col, bg, sleeves=True):
    d, l = shade(col, 0.82), shade(col, 1.12)
    _hanger(c)
    if sleeves:
        c.ell((196, 238, 330, 392), fill=d)
        c.ell((470, 238, 604, 392), fill=d)
    c.poly([(300, 240), (500, 240), (524, 700), (276, 700)], col)
    c.poly([(352, 240), (448, 240), (400, 330)], bg)
    for i in range(5):
        c.ell((393, 360 + i * 62, 407, 374 + i * 62), fill=l)
    c.line([(400, 330), (400, 700)], d, 3)
    c.rect((276, 680, 524, 700), d)


def coord(c, col, bg):
    d, l = shade(col, 0.82), shade(col, 1.12)
    _hanger(c)
    c.ell((214, 240, 330, 350), fill=d)
    c.ell((470, 240, 586, 350), fill=d)
    c.poly([(300, 240), (500, 240), (516, 520), (284, 520)], col)
    c.poly([(352, 240), (448, 240), (400, 320)], bg)
    c.line([(400, 320), (400, 520)], d, 3)
    c.rect((300, 548, 500, 580), d)
    c.poly([(300, 580), (402, 580), (430, 960), (236, 960)], col)
    c.poly([(398, 580), (500, 580), (564, 960), (370, 960)], col)
    c.line([(352, 590), (336, 955)], l, 3)
    c.line([(448, 590), (468, 955)], l, 3)


def kurta(c, col, bg, printed=False):
    d, l = shade(col, 0.84), shade(col, 1.16)
    _hanger(c)
    c.poly([(300, 240), (230, 300), (246, 640), (292, 640), (300, 380)], d)
    c.poly([(500, 240), (570, 300), (554, 640), (508, 640), (500, 380)], d)
    c.poly([(300, 240), (500, 240), (546, 900), (254, 900)], col)
    c.ell((358, 212, 442, 290), fill=bg)
    c.line([(400, 290), (400, 470)], d, 4)
    for i in range(4):
        c.ell((394, 320 + i * 38, 406, 332 + i * 38), fill=l)
    c.rect((254, 850, 546, 900), d)
    c.poly([(254, 900), (300, 900), (268, 760)], bg)                   # side slits
    c.poly([(546, 900), (500, 900), (532, 760)], bg)
    if printed:
        for row in range(7):
            for k in range(6):
                x = 318 + k * 32 + (16 if row % 2 else 0)
                y = 500 + row * 48
                c.ell((x - 6, y - 6, x + 6, y + 6), fill=l)


def scarf(c, col, bg):
    d, l = shade(col, 0.82), shade(col, 1.15)
    c.poly([(400, 150), (660, 500), (400, 850), (140, 500)], col)
    c.poly([(400, 215), (595, 500), (400, 785), (205, 500)], l)
    c.poly([(400, 280), (530, 500), (400, 720), (270, 500)], col)
    c.ell((360, 460, 440, 540), fill=d)
    c.line([(400, 150), (400, 850)], d, 2)
    c.line([(140, 500), (660, 500)], d, 2)


def tote(c, col, bg):
    d, l = shade(col, 0.8), shade(col, 1.12)
    c.arc((270, 170, 530, 560), 180, 360, d, 18)
    c.poly([(210, 420), (590, 420), (620, 880), (180, 880)], col)
    for i in range(1, 12):
        y = 420 + i * 38
        c.line([(205 - i * 1.8, y), (595 + i * 1.8, y)], d if i % 2 else l, 4)
    c.rect((200, 400, 600, 440), d)


def earrings(c, col, bg):
    gold = (201, 169, 106)
    for cx in (290, 510):
        c.ell((cx - 10, 220, cx + 10, 240), fill=gold)
        c.line([(cx, 238), (cx, 330)], gold, 5)
        c.ell((cx - 52, 330, cx + 52, 434), fill=col)
        c.ell((cx - 28, 348, cx - 8, 368), fill=shade(col, 1.35))
        c.ell((cx - 36, 450, cx + 36, 522), fill=gold)


KINDS = [
    (r"kurta", "kurta"), (r"palazzo|co-ord|set", "coord"), (r"dress", "dress"), (r"scarf", "scarf"),
    (r"tote|bag", "tote"), (r"earring", "earrings"), (r"cami", "cami"),
]


def kind_for(name):
    n = name.lower()
    for pattern, kind in KINDS:
        if re.search(pattern, n):
            return kind
    return "top"


def _draw(kind, c, col, bg, printed=False):
    if kind == "dress":
        dress(c, col, bg)
    elif kind == "coord":
        coord(c, col, bg)
    elif kind == "kurta":
        kurta(c, col, bg, printed)
    elif kind == "scarf":
        scarf(c, col, bg)
    elif kind == "tote":
        tote(c, col, bg)
    elif kind == "earrings":
        earrings(c, col, bg)
    elif kind == "cami":
        top(c, col, bg, sleeves=False)
    else:
        top(c, col, bg)


def product_image(name, color_hex, bg_hex, variant=0, size=(800, 1000)):
    """Return JPEG bytes. variant 1 is a closer crop on a deeper background."""
    kind = kind_for(name)
    bg = bg_hex if variant == 0 else shade(bg_hex, 0.94)
    c = Canvas(size, bg)
    if kind not in ("scarf", "tote", "earrings"):
        c.ell((170, 940, 630, 975), fill=shade(bg, 0.93))
    _draw(kind, c, _rgb(color_hex), _rgb(bg), printed="print" in name.lower())
    img = c.result()
    if variant:
        w, h = img.size
        img = img.crop((int(w * 0.1), int(h * 0.08), int(w * 0.9), int(h * 0.88))).resize((w, h), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=90)
    return buf.getvalue()


def banner_image(bg_hex, pieces, size=(1000, 1200)):
    """pieces: list of (kind, colour, scale, x_offset, y_offset) in a 1000x1200 frame."""
    c = Canvas(size, bg_hex)
    c.ell((120, 1085, 880, 1130), fill=shade(bg_hex, 0.94))
    for kind, col, scale, ox, oy in pieces:
        sub = Canvas.__new__(Canvas)
        sub.__dict__.update(c.__dict__)
        sub.s = scale * c.ss * size[0] / 800
        sub.ox, sub.oy = ox * c.ss, oy * c.ss
        _draw(kind, sub, _rgb(col), _rgb(bg_hex))
    buf = io.BytesIO()
    c.result().save(buf, "JPEG", quality=90)
    return buf.getvalue()
