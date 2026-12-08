"""🖼 Rasmli «art» dizaynlar — videodagidek: 💗 Yumshoq 3D, 🍷 Qirmizi (duo), 🔥 Epik.

Uch daraja:
  start   — toza art fon (foto + panel)
  pro     — o'sha dizayn, lekin noyob bezak (10 xil naqsh), gradient chegarali va shisha panellar
  premium — 3D: hajmli panellar, qiyshaygan 3D foto-kartalar, suzuvchi 3D shakllar (shar, halqa, kub), podium
Har bir oila 10 xil rangda (hue aylantirish) → 3 × 10 = 30 ta shablon har darajada.

Bu modul faqat fon rasmlarini (PIL) yig'adi. Matn — autogen.ArtDeck'da python-pptx bilan (tahrirlanadi).
Foto bo'lmasa — chiroyli protsedural rasm.
"""
import colorsys
import io
import math
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H = 1920, 1080
PPI = 144  # piksel / dyuym (13.333 × 7.5 dyuym slayd)
FONTS = Path(__file__).parent / "fonts"

STYLES = {
    "soft3d": {"name": {"uz": "Yumshoq 3D", "ru": "Нежный 3D", "en": "Soft 3D"}, "icon": "💗", "png": True,
               "fam": {"uz": "Yumshoq", "ru": "Нежный", "en": "Soft"}},
    "crimson": {"name": {"uz": "Qirmizi", "ru": "Багровый", "en": "Crimson"}, "icon": "🍷", "png": False,
                "fam": {"uz": "Duo", "ru": "Дуо", "en": "Duo"}},
    "epic": {"name": {"uz": "Epik", "ru": "Эпичный", "en": "Epic"}, "icon": "🔥", "png": False,
             "fam": {"uz": "Epik", "ru": "Эпик", "en": "Epic"}},
}
ORDER = ["soft3d", "crimson", "epic"]

# asosiy palitralar (hue = 0); boshqa ranglar — hue aylantirib olinadi
BASE_PAL = {
    "soft3d": {"bg0": "FFDCEA", "bg1": "FFF6F9", "bg2": "F1E4FF", "b1": "FFB3D1", "b2": "E9C6FF", "b3": "FFD6E5",
               "tx": "2A1A33", "mu": "6E5A78", "a1": "D81B60", "a2": "8E44AD", "s1": "FF8FB8", "s2": "C2185B",
               "sh": "5A1E46", "num": "B07A9A", "card": "FFFFFF", "body": "6E5A78", "head": "2A1A33", "dot": "D81B60",
               "tag": "FFFFFF", "tagtx": "2A1A33"},
    "crimson": {"bg0": "3A0820", "bg1": "7A1240", "bg2": "A3174F", "b1": "E0306E", "dd": "2A0412", "dm": "B3163F",
                "dl": "FF9C7A", "tag": "FAD4E2", "tagtx": "3B0A1E", "tx": "FFF1F5", "mu": "F4BFD0", "a1": "FAD4E2",
                "a2": "FF8A65", "num": "FAD4E2", "s1": "FF9C7A", "s2": "B3163F", "sh": "14020A", "head": "FFFFFF",
                "body": "F4BFD0", "dot": "FF8A65"},
    "epic": {"t0": "FFB347", "t1": "FF6A3D", "t2": "8A1446", "k0": "2A0B3D", "k1": "B3164F", "k2": "FF7A3D",
             "k3": "FFC26B", "sun": "FFE6A8", "glow": "FF9A4D", "m0": "7A1638", "m1": "4E0E2E", "m2": "2A0718",
             "z0": "14030C", "z1": "3A0A24", "cpanel": "B0215E", "panel": "2A0619", "tx": "FFFFFF", "mu": "FFE3D0",
             "a1": "FFB45C", "a2": "E0306E", "num": "FFE3D0", "s1": "FFB45C", "s2": "B0215E", "sh": "12020A",
             "head": "FFB45C", "body": "FFF3EA", "dot": "E0306E", "tag": "B0215E", "tagtx": "FFFFFF"},
}
# har oila uchun 10 rang: (hue siljishi, uz, ru, en)
HUES = {
    "soft3d": [(0, "Pushti", "Розовый", "Pink"), (27, "Marjon", "Коралл", "Coral"), (67, "Oltin", "Золото", "Gold"),
               (120, "Yashil", "Зелёный", "Green"), (172, "Yalpiz", "Мята", "Mint"), (202, "Firuza", "Бирюза", "Aqua"),
               (227, "Moviy", "Лазурь", "Sky"), (252, "Ko'k", "Синий", "Blue"), (287, "Lavanda", "Лаванда", "Lavender"),
               (322, "Orxideya", "Орхидея", "Orchid")],
    "crimson": [(0, "Qirmizi", "Багровый", "Crimson"), (15, "Malina", "Малина", "Raspberry"), (40, "Zang", "Ржавчина", "Rust"),
                (60, "Kahrabo", "Янтарь", "Amber"), (165, "O'rmon", "Лес", "Forest"), (205, "Firuza", "Бирюза", "Teal"),
                (240, "Dengiz", "Море", "Navy"), (265, "Indigo", "Индиго", "Indigo"), (300, "Binafsha", "Фиолет", "Purple"),
                (325, "Olxo'ri", "Слива", "Plum")],
    "epic": [(0, "Shafaq", "Закат", "Sunset"), (18, "Olov", "Пламя", "Flame"), (335, "Atirgul", "Роза", "Rose"),
             (300, "Afsona", "Легенда", "Myth"), (260, "Tun", "Ночь", "Night"), (230, "Kosmos", "Космос", "Cosmos"),
             (200, "Muz", "Лёд", "Ice"), (160, "Okean", "Океан", "Ocean"), (110, "Changalzor", "Джунгли", "Jungle"),
             (40, "Oltin", "Золото", "Gold")],
}
DECOS = ["dots", "rings", "lines", "waves", "frame", "orbs", "tris", "arcs", "stars", "plus"]

# yo'nalish → tavsiya qilinadigan art dizaynlar
FIELD_ART = {"aniq": ["soft3d", "crimson"], "ijt": ["epic", "crimson"], "til": ["crimson", "soft3d"], "boshqa": ["epic", "soft3d"]}
# preview uchun fan → inglizcha Wikimedia qidiruvi
SUBJ_QUERY = {
    "tarix": "medieval fortress sunset", "geografiya": "mountain landscape", "biologiya": "human brain model",
    "kimyo": "laboratory glassware", "fizika": "tesla coil", "matematika": "geometric sculpture",
    "informatika": "computer motherboard", "iqtisodiyot": "stock exchange", "adabiyot": "old books library",
    "huquq": "lady justice statue", "tibbiyot": "anatomical heart model", "pedagogika": "classroom",
    "sanat": "oil painting palette", "sport": "stadium", "ekologiya": "green forest",
}


def var_of(style, tier="start", hue=0, deco=0) -> dict:
    return {"fam": style, "tier": tier if tier in ("start", "pro", "premium") else "start", "hue": hue, "deco": deco}


def label(key: str, lang: str = "uz") -> str:
    st = STYLES[key]
    return f"{st['icon']} Art — {st['name'].get(lang) or st['name']['uz']}"


def find(text: str):
    """Matnda art dizayn nomi bo'lsa — kaliti (uslub yorlig'i barcha tillarda)."""
    t = (text or "").lower()
    if "art" not in t and "арт" not in t:
        return None
    for k, st in STYLES.items():
        if any(n.lower() in t for n in st["name"].values()):
            return k
    return None


# ------------------------------------------------------------------ rang
def rot(hx: str, deg: float) -> str:
    if not deg:
        return hx
    r, g, b = (int(hx[i:i + 2], 16) / 255 for i in (0, 2, 4))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    r, g, b = colorsys.hls_to_rgb((h + deg / 360) % 1, l, s)
    return "%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def palette(var) -> dict:
    return {k: rot(v, var.get("hue", 0)) for k, v in BASE_PAL[var["fam"]].items()}


def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _dim(hx, k):
    return "%02X%02X%02X" % tuple(int(c * k) for c in _rgb(hx))


# ------------------------------------------------------------------ yordamchilar
def _grad(w, h, stops, angle=90):
    """Ko'p nuqtali chiziqli gradient (numpy). angle=90 — yuqoridan pastga, 0 — chapdan o'ngga."""
    a = math.radians(angle)
    dx, dy = math.cos(a), math.sin(a)
    ys, xs = np.mgrid[0:h:4, 0:w:4].astype(np.float32)
    proj = xs * dx + ys * dy
    t = (proj - proj.min()) / max(float(proj.max() - proj.min()), 1.0)
    ps = np.array([p for p, _ in stops], dtype=np.float32)
    cs = np.array([_rgb(c) for _, c in stops], dtype=np.float32)
    out = np.stack([np.interp(t, ps, cs[:, j]) for j in range(3)], -1).astype(np.uint8)
    return Image.fromarray(out, "RGB").resize((w, h), Image.BICUBIC)


def _blob(base, cx, cy, r, color, alpha=120, blur=None):
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse((cx - r, cy - r, cx + r, cy + r), fill=_rgb(color) + (alpha,))
    lay = lay.filter(ImageFilter.GaussianBlur(blur or r * 0.6))
    base.alpha_composite(lay)


def _shadow(base, box, r, blur=40, alpha=70, color=(90, 30, 70), dy=18, dx=0):
    x0, y0, x1, y1 = box
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle((x0 + dx, y0 + dy, x1 + dx, y1 + dy), r, fill=tuple(color) + (alpha,))
    base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur)))


def _panel(base, box, r, color, alpha):
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle(box, r, fill=_rgb(color) + (alpha,))
    base.alpha_composite(lay)


def _outline(base, box, r, c1, c2, width=4, alpha=230):
    """Gradient chegara (Pro)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    g = _grad(x1 - x0 + 1, y1 - y0 + 1, [(0, c1), (1, c2)], 30).convert("RGBA")
    m = Image.new("L", g.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, g.width - 1, g.height - 1), r, outline=alpha, width=width)
    g.putalpha(m)
    base.alpha_composite(g, (x0, y0))


def _glass(base, box, r, color, alpha=150, blur=22):
    """Shisha panel: orqasi xiralashgan (Pro)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    crop = base.crop((x0, y0, x1, y1)).filter(ImageFilter.GaussianBlur(blur))
    m = Image.new("L", crop.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, crop.width - 1, crop.height - 1), r, fill=255)
    base.paste(crop, (x0, y0), m)
    _panel(base, box, r, color, alpha)
    hl = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle((x0, y0, x1, y1), r, outline=(255, 255, 255, 70), width=2)
    base.alpha_composite(hl)


def _panel3d(base, box, r, color, alpha=255, depth=22, shade=0.55, sh=(0, 0, 0)):
    """Hajmli (3D) panel: pastki-o'ng qalinligi, yuqorida yaltiroq qirra, chuqur soya (Premium)."""
    x0, y0, x1, y1 = [int(v) for v in box]
    _shadow(base, (x0, y0, x1, y1), r, 44, 120, sh, dy=depth + 24, dx=depth // 2)
    dark = _rgb(_dim(color, shade))
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for i in range(depth, 0, -2):
        d.rounded_rectangle((x0 + i * 0.5, y0 + i, x1 + i * 0.5, y1 + i), r, fill=dark + (alpha,))
    base.alpha_composite(lay)
    top = _grad(x1 - x0, y1 - y0, [(0, color), (1, _dim(color, 0.88))], 90).convert("RGBA")
    m = Image.new("L", top.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, top.width - 1, top.height - 1), r, fill=alpha)
    top.putalpha(m)
    base.alpha_composite(top, (x0, y0))
    hl = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle((x0 + 2, y0 + 2, x1 - 2, y1 - 2), r, outline=(255, 255, 255, 110), width=3)
    base.alpha_composite(hl)
    gl = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(gl).rounded_rectangle((x0 + 20, y0 + 10, x1 - 20, y0 + int((y1 - y0) * 0.22)), r, fill=(255, 255, 255, 26))
    base.alpha_composite(gl.filter(ImageFilter.GaussianBlur(10)))


def load(img):
    """img: {"bytes", "png"} yoki None → RGBA rasm yoki None."""
    if not img or not img.get("bytes"):
        return None
    try:
        im = Image.open(io.BytesIO(img["bytes"]))
        im.load()
        im = ImageOps.exif_transpose(im).convert("RGBA")
        if max(im.size) > 2000:
            im.thumbnail((2000, 2000), Image.LANCZOS)
        return im
    except Exception:
        return None


def has_cutout(im) -> bool:
    """PNG haqiqatan fonsiz (shaffof qirralar) bo'lsa — 3D obyekt sifatida qo'yamiz."""
    if im is None:
        return False
    a = im.getchannel("A")
    w, h = a.size
    edge = [a.getpixel((x, y)) for x, y in ((0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1), (w // 2, 0), (0, h // 2))]
    return sum(1 for v in edge if v < 30) >= 4


def cover_crop(im, w, h, fy=0.4):
    tw = w / h
    if im.width / im.height > tw:
        nw = int(im.height * tw); left = (im.width - nw) // 2
        im = im.crop((left, 0, left + nw, im.height))
    else:
        nh = int(im.width / tw); top = int((im.height - nh) * fy)
        im = im.crop((0, top, im.width, top + nh))
    return im.resize((w, h), Image.LANCZOS)


def _trim(im):
    bb = im.getchannel("A").point(lambda v: 255 if v > 20 else 0).getbbox()
    return im.crop(bb) if bb else im


def duotone(im, dark, light, mid=None):
    g = ImageOps.autocontrast(im.convert("L"), cutoff=2)
    if mid:
        return ImageOps.colorize(g, _rgb(dark), _rgb(light), _rgb(mid)).convert("RGBA")
    return ImageOps.colorize(g, _rgb(dark), _rgb(light)).convert("RGBA")


def warm_grade(im, p):
    """Epik «kino» rangi: kontrast + palitra tusi."""
    rgb = im.convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(1.18)
    rgb = ImageEnhance.Color(rgb).enhance(1.25)
    tint = _grad(rgb.width, rgb.height, [(0, p["t0"]), (0.55, p["t1"]), (1, p["t2"])], 90)
    out = ImageChops.soft_light(rgb, tint)
    out = Image.blend(rgb, out, 0.75)
    return out.convert("RGBA")


def _fade(im, left=0, right=0, top=0, bottom=0):
    """Rasm qirralarini shaffof qilib fonga singdiradi (piksel o'lchamda)."""
    w, h = im.size
    kx = np.ones(w, dtype=np.float32)
    ky = np.ones(h, dtype=np.float32)
    if left:
        kx[:left] = np.minimum(kx[:left], np.linspace(0, 1, left))
    if right:
        kx[w - right:] = np.minimum(kx[w - right:], np.linspace(1, 0, right))
    if top:
        ky[:top] = np.minimum(ky[:top], np.linspace(0, 1, top))
    if bottom:
        ky[h - bottom:] = np.minimum(ky[h - bottom:], np.linspace(1, 0, bottom))
    m = (np.outer(ky, kx) ** 1.4 * 255).astype("uint8")
    im = im.copy()
    im.putalpha(ImageChops.multiply(im.getchannel("A"), Image.fromarray(m, "L")))
    return im


# ------------------------------------------------------------------ 3D shakllar (numpy soyalash)
_L = np.array([-0.45, -0.62, 0.64]); _L = _L / np.linalg.norm(_L)


def _shade(nx, ny, nz, c1, c2, mask, spec=0.55):
    """Lambert + yaltiroq nuqta; c1 — yorug', c2 — soyadagi rang."""
    lam = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0, 1)
    hx, hy, hz = _L[0], _L[1], _L[2] + 1
    hn = math.sqrt(hx * hx + hy * hy + hz * hz)
    sp = np.clip((nx * hx + ny * hy + nz * hz) / hn, 0, 1) ** 40 * spec
    a, b = np.array(_rgb(c1), np.float32), np.array(_rgb(c2), np.float32)
    k = (0.25 + 0.75 * lam)[..., None]
    col = b + (a - b) * k + sp[..., None] * 255
    rim = np.clip(1 - nz, 0, 1)[..., None] ** 3 * 60  # chekka yorug'lik
    col = np.clip(col + rim, 0, 255).astype(np.uint8)
    alpha = (np.clip(mask, 0, 1) * 255).astype(np.uint8)
    return Image.fromarray(np.dstack([col, alpha]), "RGBA")


@lru_cache(maxsize=48)
def sphere3d(d, c1, c2):
    s = d * 2
    ys, xs = np.mgrid[0:s, 0:s].astype(np.float32)
    x, y = (xs - s / 2) / (s / 2), (ys - s / 2) / (s / 2)
    r2 = x * x + y * y
    mask = np.clip((1 - r2) * s / 4, 0, 1)
    nz = np.sqrt(np.clip(1 - r2, 0, 1))
    return _shade(x, y, nz, c1, c2, mask).resize((d, d), Image.LANCZOS)


@lru_cache(maxsize=48)
def torus3d(d, c1, c2, tilt=0.5):
    s = d * 2
    ys, xs = np.mgrid[0:s, 0:s].astype(np.float32)
    x, y = (xs - s / 2) / (s / 2), (ys - s / 2) / (s / 2)
    y = y / tilt  # qiyshiq ko'rinish
    R, r = 0.66, 0.3
    dist = np.sqrt(x * x + y * y) + 1e-6
    u = (dist - R) / r
    inside = np.abs(u) < 1
    nz = np.sqrt(np.clip(1 - u * u, 0, 1))
    nx, ny = x / dist * u, y / dist * u * tilt
    mask = np.clip((1 - np.abs(u)) * s / 6, 0, 1) * inside
    return _shade(nx, ny, nz, c1, c2, mask).resize((d, d), Image.LANCZOS)


@lru_cache(maxsize=48)
def cube3d(d, c1, c2):
    s = d * 2
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    dr = ImageDraw.Draw(im)
    cx, top, a = s / 2, s * 0.06, s * 0.42
    h = a * 0.58
    T = [(cx, top), (cx + a, top + h), (cx, top + 2 * h), (cx - a, top + h)]
    Lf = [(cx - a, top + h), (cx, top + 2 * h), (cx, top + 2 * h + a * 1.05), (cx - a, top + h + a * 1.05)]
    Rf = [(cx + a, top + h), (cx, top + 2 * h), (cx, top + 2 * h + a * 1.05), (cx + a, top + h + a * 1.05)]
    A, B = _rgb(c1), _rgb(c2)
    mix = lambda k: tuple(int(B[i] + (A[i] - B[i]) * k) for i in range(3))
    dr.polygon(Lf, fill=mix(0.62)); dr.polygon(Rf, fill=mix(0.22)); dr.polygon(T, fill=mix(1.0))
    dr.line(T + [T[0]], fill=(255, 255, 255, 160), width=max(2, s // 110))
    dr.line([Lf[1], Lf[2]], fill=(255, 255, 255, 90), width=max(2, s // 150))
    return im.resize((d, d), Image.LANCZOS)


@lru_cache(maxsize=16)
def podium3d(w, c1, c2):
    """Silindr podium (obyekt ustida turadi)."""
    h = int(w * 0.3)
    eh = int(w * 0.22)
    im = Image.new("RGBA", (w, h + eh), (0, 0, 0, 0))
    body = _grad(w, h + eh, [(0, c2), (0.32, c1), (0.75, c2), (1, _dim(c2, 0.7))], 0).convert("RGBA")
    m = Image.new("L", (w, h + eh), 0)
    md = ImageDraw.Draw(m)
    md.rectangle((0, eh // 2, w - 1, h), fill=255)
    md.ellipse((0, h - eh // 2, w - 1, h + eh // 2 - 1), fill=255)
    body.putalpha(m)
    im.alpha_composite(body)
    top = _grad(w, eh, [(0, "FFFFFF"), (1, c1)], 90).convert("RGBA")
    tm = Image.new("L", (w, eh), 0)
    ImageDraw.Draw(tm).ellipse((0, 0, w - 1, eh - 1), fill=255)
    top.putalpha(tm)
    im.alpha_composite(top, (0, 0))
    rim = Image.new("RGBA", (w, eh), (0, 0, 0, 0))
    ImageDraw.Draw(rim).ellipse((2, 2, w - 3, eh - 3), outline=(255, 255, 255, 150), width=3)
    im.alpha_composite(rim, (0, 0))
    return im


def _find_coeffs(dst, src):
    A = []
    for (x, y), (X, Y) in zip(dst, src):
        A.append([x, y, 1, 0, 0, 0, -X * x, -X * y]); A.append([0, 0, 0, x, y, 1, -Y * x, -Y * y])
    A = np.array(A, dtype=np.float64)
    B = np.array(src, dtype=np.float64).reshape(8)
    return np.linalg.solve(A, B).tolist()


def card3d(im, w, h, side="right", k=0.13, depth=16, radius=34):
    """Foto → perspektivada qiyshaygan 3D karta (qalinligi + yaltirash). side — uzoqlashgan tomon."""
    ph = cover_crop(im, w, h, 0.38).convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), radius, fill=255)
    ph.putalpha(m)
    gl = _grad(w, h, [(0, "FFFFFF"), (0.45, "808080"), (1, "000000")], 25).convert("L").point(lambda v: int(v * 0.22))
    white = Image.new("RGBA", (w, h), (255, 255, 255, 0)); white.putalpha(ImageChops.multiply(gl, m))
    ph.alpha_composite(white)
    pad = int(w * 0.04) + depth * 3
    OW, OH = w + pad * 2, h + pad * 2
    dy = h * k / 2
    if side == "right":
        dst = [(pad, pad), (pad + w * 0.9, pad + dy), (pad + w * 0.9, pad + h - dy), (pad, pad + h)]
    else:
        dst = [(pad + w * 0.1, pad + dy), (pad + w, pad), (pad + w, pad + h), (pad + w * 0.1, pad + h - dy)]
    src = [(0, 0), (w, 0), (w, h), (0, h)]
    co = _find_coeffs(dst, src)
    canvas = Image.new("RGBA", (OW, OH), (0, 0, 0, 0))
    warped = ph.transform((OW, OH), Image.PERSPECTIVE, co, Image.BICUBIC)
    a = warped.getchannel("A")
    ddx = depth if side == "left" else -depth
    sh = Image.new("RGBA", (OW, OH), (0, 0, 0, 0))
    s2 = Image.new("RGBA", (OW, OH), (0, 0, 0, 170)); s2.putalpha(a.point(lambda v: int(v * 0.6)))
    sh.alpha_composite(s2, (int(ddx * 1.4), int(depth * 2.4)))
    canvas.alpha_composite(sh.filter(ImageFilter.GaussianBlur(26)))
    for i in range(depth, 0, -2):  # qalinlik (qirra)
        layer = Image.new("RGBA", (OW, OH), (245, 245, 250, 0) if i <= 4 else (70, 60, 72, 0))
        layer.putalpha(a)
        canvas.alpha_composite(layer, (int(ddx * i / depth * 0.45), int(i * 0.7)))
    canvas.alpha_composite(warped)
    return canvas, pad


# ------------------------------------------------------------------ protsedural rasmlar (foto bo'lmasa)
def _sunset(w, h, p, seed=0):
    rnd = random.Random(seed)
    im = _grad(w, h, [(0, p["k0"]), (0.42, p["k1"]), (0.7, p["k2"]), (1, p["k3"])], 90).convert("RGBA")
    _blob(im, int(w * 0.68), int(h * 0.62), int(h * 0.16), p["sun"], 255, int(h * 0.05))
    _blob(im, int(w * 0.68), int(h * 0.62), int(h * 0.45), p["glow"], 150)
    for i, (col, base, amp) in enumerate(((p["m0"], 0.70, 0.14), (p["m1"], 0.80, 0.12), (p["m2"], 0.90, 0.09))):
        pts = [(0, h)]
        x = 0
        while x <= w:
            pts.append((x, int(h * (base - amp * abs(math.sin(x / w * (3 + i) + rnd.random() * 2))) + rnd.randint(-12, 12))))
            x += w // 24
        pts.append((w, h))
        ImageDraw.Draw(im).polygon(pts, fill=_rgb(col) + (255,))
    d = ImageDraw.Draw(im)
    for _ in range(7):
        bx, by, s = rnd.randint(int(w * 0.45), int(w * 0.92)), rnd.randint(int(h * 0.12), int(h * 0.4)), rnd.randint(8, 16)
        d.line([(bx - s, by - s // 2), (bx, by), (bx + s, by - s // 2)], fill=_rgb(p["m2"]) + (230,), width=3)
    return im


def _rays(w, h, p, seed=0):
    rnd = random.Random(seed)
    im = _grad(w, h, [(0, p["dd"]), (0.6, p["bg1"]), (1, p["b1"])], 35).convert("RGBA")
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for i in range(6):
        x = rnd.randint(-w // 4, w)
        d.polygon([(x, 0), (x + 70, 0), (x + 420, h), (x + 260, h)], fill=_rgb(p["dl"]) + (34,))
    im.alpha_composite(lay.filter(ImageFilter.GaussianBlur(28)))
    for _ in range(14):
        _blob(im, rnd.randint(0, w), rnd.randint(0, h), rnd.randint(18, 60), rnd.choice([p["a2"], p["tag"], p["b1"]]),
              rnd.randint(50, 110), 10)
    return im


# ------------------------------------------------------------------ Pro bezaklari (matn joyi maskalanadi)
def _deco(base, kind_i, p, safe, seed=0, alpha=60):
    rnd = random.Random(seed * 7 + kind_i)
    w, h = base.size
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    c1, c2 = _rgb(p["a1"]), _rgb(p["a2"])
    A = alpha
    k = DECOS[kind_i % len(DECOS)]
    if k == "dots":
        for y in range(40, h, 46):
            for x in range(40, w, 46):
                d.ellipse((x - 3, y - 3, x + 3, y + 3), fill=c1 + (A,))
    elif k == "rings":
        for cx, cy in ((w * 0.92, h * 0.12), (w * 0.08, h * 0.9)):
            for r in range(60, 520, 46):
                d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=c1 + (A,), width=2)
    elif k == "lines":
        for x in range(-h, w, 38):
            d.line((x, h, x + h, 0), fill=c1 + (int(A * 0.6),), width=2)
    elif k == "waves":
        for j in range(9):
            pts = [(x, h * 0.78 + j * 22 + 30 * math.sin(x / 140 + j * 0.5)) for x in range(0, w + 20, 20)]
            d.line(pts, fill=(c1 if j % 2 else c2) + (A,), width=3)
    elif k == "frame":
        m = 34
        d.rounded_rectangle((m, m, w - m, h - m), 26, outline=c1 + (min(255, int(A * 1.6)),), width=3)
        for (x, y, sx, sy) in ((m, m, 1, 1), (w - m, m, -1, 1), (m, h - m, 1, -1), (w - m, h - m, -1, -1)):
            d.line((x, y + sy * 90, x, y, x + sx * 90, y), fill=c2 + (255,), width=8)
    elif k == "orbs":
        for _ in range(12):
            x, y, r = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(14, 70)
            d.ellipse((x - r, y - r, x + r, y + r), fill=rnd.choice([c1, c2]) + (min(255, int(A * 1.2)),))
        lay = lay.filter(ImageFilter.GaussianBlur(6))
    elif k == "tris":
        for _ in range(16):
            x, y, s = rnd.randint(0, w), rnd.randint(0, h), rnd.randint(30, 120)
            ang = rnd.random() * math.tau
            pts = [(x + s * math.cos(ang + i * math.tau / 3), y + s * math.sin(ang + i * math.tau / 3)) for i in range(3)]
            d.polygon(pts, outline=rnd.choice([c1, c2]) + (min(255, int(A * 1.5)),), width=3)
    elif k == "arcs":
        for i, r in enumerate(range(200, 1300, 90)):
            d.arc((w - r, h - r, w + r, h + r), 180, 270, fill=(c1 if i % 2 else c2) + (A,), width=3)
    elif k == "stars":
        for _ in range(60):
            x, y, s = rnd.randint(0, w), rnd.randint(0, h), rnd.choice([3, 4, 6, 10])
            col = rnd.choice([c1, c2, (255, 255, 255)])
            d.polygon([(x, y - s), (x + s * 0.25, y - s * 0.25), (x + s, y), (x + s * 0.25, y + s * 0.25),
                       (x, y + s), (x - s * 0.25, y + s * 0.25), (x - s, y), (x - s * 0.25, y - s * 0.25)],
                      fill=col + (min(255, int(A * 2.2)),))
    elif k == "plus":
        for y in range(50, h, 84):
            for x in range(50 + (y // 84 % 2) * 42, w, 84):
                d.line((x - 7, y, x + 7, y), fill=c1 + (A,), width=3); d.line((x, y - 7, x, y + 7), fill=c1 + (A,), width=3)
    m = Image.new("L", (w, h), 255)
    md = ImageDraw.Draw(m)
    for bx in safe:
        md.rounded_rectangle(bx, 30, fill=0)
    m = m.filter(ImageFilter.GaussianBlur(26))
    lay.putalpha(ImageChops.multiply(lay.getchannel("A"), m))
    base.alpha_composite(lay)


def _floaters(base, p, spots, seed=0):
    """Premium: suzuvchi 3D shakllar (shar, halqa, kub)."""
    rnd = random.Random(seed)
    kinds = ["sphere", "torus", "cube", "sphere", "torus"]
    rnd.shuffle(kinds)
    for (cx, cy, d), kd in zip(spots, kinds):
        c1, c2 = rnd.choice([(p["s1"], p["s2"]), (p["a1"], p["s2"]), (p["s1"], p["a2"])])
        sh = sphere3d(d, c1, c2) if kd == "sphere" else torus3d(d, c1, c2) if kd == "torus" else cube3d(d, c1, c2)
        shadow = Image.new("RGBA", sh.size, _rgb(p["sh"]) + (0,))
        shadow.putalpha(sh.getchannel("A").point(lambda v: int(v * 0.45)))
        lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        lay.paste(shadow, (int(cx - d / 2 + d * 0.12), int(cy - d / 2 + d * 0.22)), shadow)
        base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(max(6, d // 8))))
        base.alpha_composite(sh, (int(cx - d / 2), int(cy - d / 2)))


# ------------------------------------------------------------------ uslublar bo'yicha kompozitsiya
def _soft_bg(p, seed=0):
    rnd = random.Random(seed)
    im = _grad(W, H, [(0, p["bg0"]), (0.5, p["bg1"]), (1, p["bg2"])], 30).convert("RGBA")
    for _ in range(3):
        _blob(im, rnd.randint(0, W), rnd.randint(0, H), rnd.randint(220, 380), rnd.choice([p["b1"], p["b2"], p["b3"]]), 90)
    return im


def _soft_object(base, im, box, p, seed=0, tier="start"):
    """3D obyekt: fonsiz PNG — soya bilan; oddiy foto — yumaloq ramkada; yo'q bo'lsa — yaltiroq sharlar.
    Premium: obyekt 3D podium ustida turadi."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if tier == "premium":  # podium
        pw = int(bw * 0.78)
        pod = podium3d(pw, p["s1"], p["s2"])
        px, py = x0 + (bw - pw) // 2, y1 - pod.height
        _blob(base, x0 + bw // 2, y1 - 10, pw // 2, p["sh"], 70, 30)
        base.alpha_composite(pod, (px, py))
        y1 = py + int(pod.height * 0.3)
        bh = y1 - y0
    if im is not None and has_cutout(im):
        ob = _trim(im)
        r = min(bw / ob.width, bh / ob.height)
        ob = ob.resize((max(int(ob.width * r), 1), max(int(ob.height * r), 1)), Image.LANCZOS)
        ox, oy = x0 + (bw - ob.width) // 2, y0 + (bh - ob.height) // 2
        if tier == "premium":
            oy = y1 - ob.height
        floor = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(floor).ellipse((ox + ob.width * 0.12, oy + ob.height * 0.93, ox + ob.width * 0.88, oy + ob.height * 1.05),
                                      fill=_rgb(p["sh"]) + (90,))
        base.alpha_composite(floor.filter(ImageFilter.GaussianBlur(26)))
        sh = Image.new("RGBA", ob.size, _rgb(p["sh"]) + (0,))
        sh.putalpha(ob.getchannel("A").point(lambda v: int(v * 0.45)))
        lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        lay.paste(sh, (ox + 18, oy + 26), sh)
        base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(22)))
        base.alpha_composite(ob, (ox, oy))
    elif im is not None:
        s = min(bw, bh)
        cx, cy = x0 + bw // 2, y0 + bh // 2
        if tier == "premium":
            cy = y1 - s // 2
        ph = ImageEnhance.Color(cover_crop(im, s, s).convert("RGB")).enhance(1.1).convert("RGBA")
        box2 = (cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2)
        _shadow(base, box2, s // 2, 46, 90, _rgb(p["sh"]))
        ring = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(ring).ellipse((box2[0] - 14, box2[1] - 14, box2[2] + 14, box2[3] + 14), fill=(255, 255, 255, 255))
        base.alpha_composite(ring)
        m = Image.new("L", (s, s), 0)
        ImageDraw.Draw(m).ellipse((0, 0, s - 1, s - 1), fill=255)
        base.paste(ph, box2[:2], m)
        hl = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(hl).ellipse((box2[0] + s * 0.12, box2[1] + s * 0.06, box2[0] + s * 0.55, box2[1] + s * 0.3), fill=(255, 255, 255, 70))
        base.alpha_composite(hl.filter(ImageFilter.GaussianBlur(30)))
    else:
        rnd = random.Random(seed)
        d = int(min(bw, bh) * 0.62)
        cx, cy = x0 + bw // 2, y0 + bh // 2
        if tier == "premium":
            cy = y1 - d // 2
        _blob(base, cx + 20, cy + d // 2, d // 2, p["sh"], 60, 40)
        base.alpha_composite(sphere3d(d, p["s1"], p["s2"]), (cx - d // 2, cy - d // 2))
        if tier != "premium":
            for _ in range(3):
                dd = rnd.randint(int(d * 0.16), int(d * 0.3))
                ax = cx + rnd.choice([-1, 1]) * rnd.randint(int(d * 0.5), int(d * 0.75))
                ay = cy + rnd.randint(-int(d * 0.6), int(d * 0.5))
                base.alpha_composite(sphere3d(dd, rnd.choice([p["b1"], p["b2"]]), rnd.choice([p["a1"], p["a2"]])),
                                     (ax - dd // 2, ay - dd // 2))


# matn zonalari (Pro bezagi u yerda chizilmaydi)
SAFE = {
    ("soft3d", "cover"): [(80, 90, 1010, 1050)],
    ("soft3d", "content"): [(80, 110, 1200, 990)],
    ("soft3d", "list"): [(120, 100, 1500, 980)],
    ("soft3d", "thanks"): [(120, 520, 1800, 860)],
    ("crimson", "cover"): [(940, 180, 1860, 1050)],
    ("crimson", "content"): [(840, 60, 1860, 1010), (70, 690, 720, 960)],
    ("crimson", "list"): [(80, 70, 1860, 1010)],
    ("crimson", "thanks"): [(120, 340, 1800, 700)],
    ("epic", "cover"): [(80, 220, 940, 820), (80, 920, 1300, 1050)],
    ("epic", "content"): [(60, 60, 1080, 1020)],
    ("epic", "list"): [(100, 70, 1820, 1010)],
    ("epic", "thanks"): [(120, 340, 1800, 700)],
}


def compose(style, kind: str, img=None, seed: int = 0, var=None) -> Image.Image:
    """kind: cover | content | list | thanks → 1920×1080 RGBA fon."""
    var = var or var_of(style)
    fam, tier = var["fam"], var["tier"]
    p = palette(var)
    im = load(img)
    pro, prem = tier == "pro", tier == "premium"
    safe = SAFE.get((fam, kind), [])

    if fam == "soft3d":
        base = _soft_bg(p, seed)
        if pro:
            _deco(base, var["deco"], p, safe + ([(1000, 60, 1880, 960)] if kind == "cover" else []), seed, 115)
        if prem and kind != "thanks":
            spots = {"cover": [(960, 160, 120), (1820, 820, 130), (1080, 990, 80)],
                     "content": [(1330, 840, 130), (1720, 920, 100), (1560, 790, 70)],
                     "list": [(1700, 230, 150), (1580, 470, 90)]}.get(kind, [])
            _floaters(base, p, spots, seed)
        if kind == "cover":
            _soft_object(base, im, (1020, 90, 1840, 930), p, seed, tier)
        elif kind == "content":
            _soft_object(base, im, (1250, 90, 1860, 700), p, seed, tier)
            box = (80, 110, 1200, 990)
            if prem:
                _panel3d(base, box, 44, p["card"], 255, 20, 0.84, _rgb(p["sh"]))
            else:
                _shadow(base, box, 44, 40, 60, _rgb(p["sh"]))
                _panel(base, box, 44, p["card"], 250)
                if pro:
                    _outline(base, box, 44, p["a1"], p["a2"], 4)
        elif kind == "list":
            _soft_object(base, im, (1420, 640, 1860, 1050), p, seed, "start" if prem else tier)
            box = (120, 100, 1500, 980)
            if prem:
                _panel3d(base, box, 44, p["card"], 255, 20, 0.84, _rgb(p["sh"]))
            else:
                _shadow(base, box, 44, 40, 55, _rgb(p["sh"]))
                _panel(base, box, 44, p["card"], 248)
                if pro:
                    _outline(base, box, 44, p["a1"], p["a2"], 4)
        else:
            _soft_object(base, im, (760, 110, 1160, 510), p, seed, tier)
            if prem:
                _floaters(base, p, [(420, 300, 150), (1520, 330, 130), (300, 900, 90), (1640, 900, 110)], seed)
        return base

    if fam == "crimson":
        base = _grad(W, H, [(0, p["bg0"]), (0.55, p["bg1"]), (1, p["bg2"])], 40).convert("RGBA")
        _blob(base, W - 200, H - 120, 420, p["b1"], 90)
        if pro:
            _deco(base, var["deco"], p, safe, seed, 95)
        if kind in ("cover", "content", "thanks"):
            ph_w, ph_h = (1180, H) if kind == "cover" else (W, H) if kind == "thanks" else (960, 640)
            if im is not None:
                ph = duotone(im.convert("RGB"), p["dd"], p["dl"], p["dm"])
            else:
                ph = _rays(max(ph_w, 900), max(ph_h, 640), p, seed)
            if prem and kind in ("cover", "content"):
                cw, ch = (800, 760) if kind == "cover" else (740, 520)
                card, pad = card3d(ph, cw, ch, "right")
                pos = (90 - pad, 160 - pad) if kind == "cover" else (60 - pad, 70 - pad)
                base.alpha_composite(card, pos)
            else:
                ph = cover_crop(ph, ph_w, ph_h, 0.35)
                if kind == "cover":
                    ph = _fade(ph, right=520)
                elif kind == "content":
                    ph = _fade(ph, right=300, bottom=220)
                else:
                    ph = ph.copy(); ph.putalpha(110)
                base.alpha_composite(ph, (0, 0))
        tagbox = {"cover": (960, 250, 1840, 640), "content": (840, 70, 1850, 250), "list": (90, 80, 1200, 230)}.get(kind)
        if tagbox:
            if prem:
                _panel3d(base, tagbox, 24, p["tag"], 255, 18, 0.62, _rgb(p["sh"]))
            else:
                _shadow(base, tagbox, 24, 28, 110, _rgb(p["sh"]))
                _panel(base, tagbox, 24, p["tag"], 255)
                if pro:
                    _outline(base, tagbox, 24, p["a2"], p["tag"], 4)
        if pro and kind == "content":
            _glass(base, (850, 280, 1850, 1000), 26, p["bg0"], 70, 18)
        if prem:
            spots = {"cover": [(890, 110, 90), (130, 1000, 100)], "content": [(560, 880, 110), (320, 990, 64)],
                     "list": [(1660, 160, 120), (1800, 360, 76)],
                     "thanks": [(380, 260, 130), (1560, 840, 150), (1620, 230, 80)]}.get(kind, [])
            _floaters(base, p, spots, seed)
        return base

    # epic
    if im is not None:
        ph = warm_grade(cover_crop(im, W, H, 0.38), p)
    else:
        ph = _sunset(W, H, p, seed)
    if prem and kind in ("cover", "content"):
        base = ph.filter(ImageFilter.GaussianBlur(18))
        base.alpha_composite(Image.new("RGBA", (W, H), _rgb(p["z0"]) + (120,)))
        cw, ch = (820, 640) if kind == "cover" else (700, 760)
        card, pad = card3d(ph, cw, ch, "left")
        pos = (1000 - pad, 200 - pad) if kind == "cover" else (1150 - pad, 150 - pad)
        shade = _grad(W, H, [(0, p["z0"]), (0.5, p["z1"]), (1, p["z1"])], 0).convert("RGBA")
        shade.putalpha(_grad(W, H, [(0, "B0B0B0"), (0.5, "303030"), (1, "000000")], 0).convert("L"))
        base.alpha_composite(shade)
        base.alpha_composite(card, pos)
    else:
        base = ph
        shade = _grad(W, H, [(0, p["z0"]), (0.55, p["z1"]), (1, p["z1"])], 0).convert("RGBA")
        m = _grad(W, H, [(0, "D0D0D0"), (0.5, "707070"), (1, "101010")], 0).convert("L")
        if kind == "thanks":
            m = Image.new("L", (W, H), 120)
        if kind == "list":
            base = base.filter(ImageFilter.GaussianBlur(10))
            m = Image.new("L", (W, H), 150)
        shade.putalpha(m)
        base.alpha_composite(shade)
    if pro:
        _deco(base, var["deco"], p, safe + ([(1100, 40, 1900, 1040)] if kind == "content" else []), seed, 100)
    if kind == "cover":
        box = (100, 300, 920, 800)
        if prem:
            _panel3d(base, box, 30, p["cpanel"], 238, 20, 0.5, _rgb(p["sh"]))
        elif pro:
            _glass(base, box, 30, p["cpanel"], 190)
            _outline(base, box, 30, p["a1"], p["a2"], 4)
        else:
            _panel(base, box, 30, p["cpanel"], 222)
    elif kind == "content":
        box = (70, 70, 1070, 1010)
        if prem:
            _panel3d(base, box, 30, p["panel"], 235, 20, 0.6, _rgb(p["sh"]))
        elif pro:
            _glass(base, box, 30, p["panel"], 170)
            _outline(base, box, 30, p["a1"], p["a2"], 4)
        else:
            _panel(base, box, 30, p["panel"], 200)
        _panel(base, (70, 70, 84, 1010), 6, p["a1"], 255)
    elif kind == "list":
        box = (110, 80, 1810, 1000)
        if prem:
            _panel3d(base, box, 30, p["panel"], 228, 18, 0.6, _rgb(p["sh"]))
        else:
            _panel(base, box, 30, p["panel"], 190)
            if pro:
                _outline(base, box, 30, p["a1"], p["a2"], 4)
    if prem and kind == "thanks":
        _floaters(base, p, [(380, 240, 150), (1560, 840, 160), (1620, 220, 90), (300, 880, 100)], seed)
    return base


def compose_a4(var, seed=0) -> Image.Image:
    """Mustaqil ish / referat muqovasi uchun A4 fon (1240×1754): bezak qirralarda, o'rtasi toza."""
    p = palette(var)
    fam, tier = var["fam"], var["tier"]
    w, h = 1240, 1754
    if fam == "soft3d":
        base = _grad(w, h, [(0, p["bg0"]), (0.5, p["bg1"]), (1, p["bg2"])], 60).convert("RGBA")
        for i in range(3):
            _blob(base, [150, 1100, 300][i], [200, 900, 1600][i], 300, [p["b1"], p["b2"], p["b3"]][i], 110)
        veil = p["bg1"]
    elif fam == "crimson":
        base = _rays(w, h, p, seed)
        veil = p["bg0"]
    else:
        base = _sunset(w, h, p, seed)
        veil = p["z0"]
    if tier == "pro":
        _deco(base, var["deco"], p, [], seed, 100)
    if tier == "premium":
        _floaters(base, p, [(150, 160, 170), (1100, 1590, 190), (1120, 170, 90), (130, 1630, 100)], seed)
    v = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(v).rounded_rectangle((int(w * 0.1), int(h * 0.045), int(w * 0.9), int(h * 0.955)), 40,
                                        fill=_rgb(veil) + (232 if fam != "soft3d" else 220,))
    base.alpha_composite(v.filter(ImageFilter.GaussianBlur(14)))
    return base.convert("RGB")


def to_jpeg(im: Image.Image) -> io.BytesIO:
    out = io.BytesIO()
    im.convert("RGB").save(out, "JPEG", quality=90)
    out.seek(0)
    return out


# ------------------------------------------------------------------ bot uchun titul namunasi (matni bilan)
def _font(size, bold=False):
    try:
        return ImageFont.truetype(str(FONTS / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), int(size))
    except Exception:
        return ImageFont.load_default()


def _wrap(d, txt, font, width, max_lines=4):
    words, lines, cur = (txt or "").split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= width:
            cur = t
        else:
            if cur:
                lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        lines = lines[:max_lines]
        lines[-1] = lines[-1].rstrip(".,") + "…"
    return lines


def preview(style, title: str, subtitle: str = "", author: str = "", img=None, seed: int = 0, var=None,
            watermark=True, size=(1600, 900)) -> bytes:
    """Titul slaydi rasmi (bot tavsiyasi / shablon namunasi) — slayddagi joylashuv bilan bir xil."""
    return _jpeg(preview_img(style, title, subtitle, author, img, seed, var, watermark), size)


def _jpeg(im, size):
    out = io.BytesIO()
    im.convert("RGB").resize(size, Image.LANCZOS).save(out, "JPEG", quality=86)
    return out.getvalue()


def preview_img(style, title, subtitle="", author="", img=None, seed=0, var=None, watermark=True):
    var = var or var_of(style)
    style = var["fam"]
    base = compose(style, "cover", img, seed, var)
    d = ImageDraw.Draw(base)
    p = palette(var)
    tx, mu, a1 = _rgb(p["tx"]), _rgb(p["mu"]), _rgb(p["a1"])
    if style == "soft3d":
        fs = 84 if len(title) <= 28 else 68 if len(title) <= 46 else 56
        lines = _wrap(d, title, _font(fs, True), 900, 4)
        y = 830 - len(lines) * fs * 1.1
        for ln in lines:
            d.text((110, y), ln, font=_font(fs, True), fill=tx); y += fs * 1.1
        d.rounded_rectangle((112, 846, 232, 856), 5, fill=a1)
        if subtitle:
            sub = _wrap(d, subtitle, _font(30), 880, 1)
            if sub:
                d.text((110, 885), sub[0], font=_font(30), fill=mu)
        if author:
            d.text((110, 960), author, font=_font(30, True), fill=tx)
    elif style == "crimson":
        fs = 72 if len(title) <= 28 else 58 if len(title) <= 46 else 48
        lines = _wrap(d, title, _font(fs, True), 800, 4)
        y = 445 - len(lines) * fs * 1.1 / 2
        for ln in lines:
            d.text((1010, y), ln, font=_font(fs, True), fill=_rgb(p["tagtx"])); y += fs * 1.1
        if subtitle:
            yy = 680
            for ln in _wrap(d, subtitle, _font(32), 860, 2):
                d.text((970, yy), ln, font=_font(32), fill=mu); yy += 42
        if author:
            d.text((970, 950), author, font=_font(32, True), fill=tx)
    else:
        fs = 70 if len(title) <= 28 else 56 if len(title) <= 46 else 46
        lines = _wrap(d, title, _font(fs, True), 720, 4)
        y = 610 - len(lines) * fs * 1.1
        for ln in lines:
            d.text((150, y), ln, font=_font(fs, True), fill=tx); y += fs * 1.1
        d.rounded_rectangle((152, 640, 262, 648), 4, fill=a1)
        if subtitle:
            yy = 670
            for ln in _wrap(d, subtitle, _font(28), 720, 2):
                if yy < 770:
                    d.text((150, yy), ln, font=_font(28), fill=mu); yy += 38
        if author:
            d.text((110, 960), author, font=_font(32, True), fill=tx)
    if watermark:
        wm = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(wm).text((W - 330, 40), "NAMUNA", font=_font(54, True),
                                fill=(255, 255, 255, 110) if style != "soft3d" else _rgb(p["num"]) + (110,))
        base.alpha_composite(wm)
    return base


# ------------------------------------------------------------------ 90 ta shablon (raqam → variant)
ART_NUMS = {"start": list(range(46, 76)), "pro": list(range(86, 116)), "premium": list(range(121, 151))}


def plan_templates() -> dict:
    """{raqam: {"art": var, "names": {...}, "pal": Deck/Paper uchun palitra}} — 3 daraja × 3 oila × 10 rang."""
    out = {}
    for tier, nums in ART_NUMS.items():
        for i, n in enumerate(nums):
            fam = ORDER[i % 3]
            hi = i // 3
            hue, uz, ru, en = HUES[fam][hi]
            deco = (hi * 3 + ORDER.index(fam)) % len(DECOS)
            var = var_of(fam, tier, hue, deco)
            fn = STYLES[fam]["fam"]
            sfx = {"start": "", "pro": " Pro", "premium": " 3D"}[tier]
            names = {"uz": f"{fn['uz']} {uz}{sfx}", "ru": f"{fn['ru']} · {ru}{sfx}", "en": f"{fn['en']} {en}{sfx}"}
            p = palette(var)
            if fam == "soft3d":
                pal = {"bg": p["bg1"], "a1": p["a1"], "a2": p["a2"], "tx": p["tx"], "mu": p["mu"], "card": "FFFFFF", "ca": 92,
                       "border": p["b1"], "light": True}
            elif fam == "crimson":
                pal = {"bg": p["bg0"], "a1": p["tag"], "a2": p["a2"], "tx": p["tx"], "mu": p["mu"], "card": p["bg1"], "ca": 60,
                       "border": p["tag"], "light": False}
            else:
                pal = {"bg": p["z0"], "a1": p["a1"], "a2": p["a2"], "tx": p["tx"], "mu": p["mu"], "card": p["panel"], "ca": 70,
                       "border": p["a1"], "light": False}
            out[n] = {"tier": tier, "motif": f"art_{fam}", "names": names, "pal": pal, "art": var}
    return out
