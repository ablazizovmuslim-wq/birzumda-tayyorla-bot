"""🖼 Rasmli «art» dizaynlar — videodagidek: 💗 Yumshoq 3D, 🍷 Qirmizi, 🔥 Epik.

Bu modul faqat fon rasmlarini (PIL) yig'adi: foto + panel + bezak. Matn esa autogen.ArtDeck'da
python-pptx orqali tahrirlanadigan qilib qo'yiladi. Foto bo'lmasa — chiroyli protsedural rasm.
"""
import io
import math
import random
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont, ImageOps

W, H = 1920, 1080
PPI = 144  # piksel / dyuym (13.333 × 7.5 dyuym slayd)
FONTS = Path(__file__).parent / "fonts"

STYLES = {
    "soft3d": {
        "name": {"uz": "Yumshoq 3D", "ru": "Нежный 3D", "en": "Soft 3D"}, "icon": "💗",
        "tx": "2A1A33", "mu": "6E5A78", "a1": "D81B60", "a2": "8E44AD", "png": True,
    },
    "crimson": {
        "name": {"uz": "Qirmizi", "ru": "Багровый", "en": "Crimson"}, "icon": "🍷",
        "tx": "FFF1F5", "mu": "F4BFD0", "a1": "FAD4E2", "a2": "FF8A65", "png": False,
    },
    "epic": {
        "name": {"uz": "Epik", "ru": "Эпичный", "en": "Epic"}, "icon": "🔥",
        "tx": "FFFFFF", "mu": "FFE3D0", "a1": "FFB45C", "a2": "E0306E", "png": False,
    },
}
ORDER = ["soft3d", "crimson", "epic"]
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


# ------------------------------------------------------------------ yordamchilar
def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _grad(w, h, stops, angle=90):
    """Ko'p nuqtali chiziqli gradient. angle=90 — yuqoridan pastga, 0 — chapdan o'ngga, 45 — diagonal."""
    a = math.radians(angle)
    dx, dy = math.cos(a), math.sin(a)
    sw, sh = max(w // 8, 2), max(h // 8, 2)
    im = Image.new("RGB", (sw, sh))
    px = im.load()
    span = abs(dx) * sw + abs(dy) * sh
    off = min(0, dx * sw) + min(0, dy * sh)
    cols = [(p, _rgb(c)) for p, c in stops]
    for y in range(sh):
        for x in range(sw):
            t = ((x * dx + y * dy) - off) / span
            for i in range(len(cols) - 1):
                p0, c0 = cols[i]; p1, c1 = cols[i + 1]
                if t <= p1 or i == len(cols) - 2:
                    k = 0 if p1 == p0 else min(max((t - p0) / (p1 - p0), 0), 1)
                    px[x, y] = tuple(int(c0[j] + (c1[j] - c0[j]) * k) for j in range(3))
                    break
    return im.resize((w, h), Image.BICUBIC)


def _blob(base, cx, cy, r, color, alpha=120, blur=None):
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).ellipse((cx - r, cy - r, cx + r, cy + r), fill=_rgb(color) + (alpha,))
    lay = lay.filter(ImageFilter.GaussianBlur(blur or r * 0.6))
    base.alpha_composite(lay)


def _rrect_mask(w, h, r):
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, w - 1, h - 1), r, fill=255)
    return m


def _shadow(base, box, r, blur=40, alpha=70, color=(90, 30, 70), dy=18):
    x0, y0, x1, y1 = box
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle((x0, y0 + dy, x1, y1 + dy), r, fill=color + (alpha,))
    base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(blur)))


def _panel(base, box, r, color, alpha):
    lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(lay).rounded_rectangle(box, r, fill=_rgb(color) + (alpha,))
    base.alpha_composite(lay)


def load(img):
    """img: {"bytes", "png"} yoki None → RGBA rasm yoki None."""
    if not img or not img.get("bytes"):
        return None
    try:
        im = Image.open(io.BytesIO(img["bytes"]))
        im.load()
        return ImageOps.exif_transpose(im).convert("RGBA")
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


def warm_grade(im):
    """Epik «kino» rangi: kontrast + to'q sariq/qirmizi tus."""
    rgb = im.convert("RGB")
    rgb = ImageEnhance.Contrast(rgb).enhance(1.18)
    rgb = ImageEnhance.Color(rgb).enhance(1.25)
    tint = _grad(rgb.width, rgb.height, [(0, "FFB347"), (0.55, "FF6A3D"), (1, "8A1446")], 90)
    out = ImageChops.soft_light(rgb, tint)
    out = Image.blend(rgb, out, 0.75)
    return out.convert("RGBA")


def _fade(im, left=0, right=0, top=0, bottom=0):
    """Rasm qirralarini shaffof qilib fonga singdiradi (piksel o'lchamda)."""
    import numpy as np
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


# ------------------------------------------------------------------ protsedural rasmlar (foto bo'lmasa)
@lru_cache(maxsize=8)
def _sphere(d, c1="FF8FB8", c2="C2185B"):
    """Yaltiroq 3D shar (yumshoq 3D uslub uchun)."""
    s = d * 2
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    g = _grad(s, s, [(0, c1), (1, c2)], 60).convert("RGBA")
    m = Image.new("L", (s, s), 0)
    ImageDraw.Draw(m).ellipse((0, 0, s - 1, s - 1), fill=255)
    im.paste(g, (0, 0), m)
    hl = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(hl).ellipse((s * 0.2, s * 0.12, s * 0.55, s * 0.42), fill=(255, 255, 255, 170))
    im.alpha_composite(hl.filter(ImageFilter.GaussianBlur(s * 0.06)))
    rim = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    ImageDraw.Draw(rim).ellipse((s * 0.08, s * 0.08, s * 1.02, s * 1.02), outline=(80, 0, 40, 90), width=int(s * 0.08))
    rim = rim.filter(ImageFilter.GaussianBlur(s * 0.05))
    rim.putalpha(ImageChops.multiply(rim.getchannel("A"), m))
    im.alpha_composite(rim)
    return im.resize((d, d), Image.LANCZOS)


def _sunset(w, h, seed=0):
    """Epik fon: quyosh botishi, tog' siluetlari, qushlar."""
    rnd = random.Random(seed)
    im = _grad(w, h, [(0, "2A0B3D"), (0.42, "B3164F"), (0.7, "FF7A3D"), (1, "FFC26B")], 90).convert("RGBA")
    _blob(im, int(w * 0.68), int(h * 0.62), int(h * 0.16), "FFE6A8", 255, int(h * 0.05))
    _blob(im, int(w * 0.68), int(h * 0.62), int(h * 0.45), "FF9A4D", 150)
    for i, (col, base, amp) in enumerate((("7A1638", 0.70, 0.14), ("4E0E2E", 0.80, 0.12), ("2A0718", 0.90, 0.09))):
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
        d.line([(bx - s, by - s // 2), (bx, by), (bx + s, by - s // 2)], fill=(40, 8, 30, 230), width=3)
    return im


def _rays(w, h, seed=0):
    """Qirmizi uslub: nur va bokeh (foto bo'lmasa)."""
    rnd = random.Random(seed)
    im = _grad(w, h, [(0, "2B0414"), (0.6, "7A1240"), (1, "C2185B")], 35).convert("RGBA")
    lay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for i in range(6):
        x = rnd.randint(-w // 4, w)
        d.polygon([(x, 0), (x + 70, 0), (x + 420, h), (x + 260, h)], fill=(255, 160, 140, 34))
    im.alpha_composite(lay.filter(ImageFilter.GaussianBlur(28)))
    for _ in range(14):
        _blob(im, rnd.randint(0, w), rnd.randint(0, h), rnd.randint(18, 60), rnd.choice(["FF8A65", "FAD4E2", "E0306E"]),
              rnd.randint(50, 110), 10)
    return im


# ------------------------------------------------------------------ uslublar bo'yicha kompozitsiya
def _soft_bg(seed=0):
    rnd = random.Random(seed)
    im = _grad(W, H, [(0, "FFDCEA"), (0.5, "FFF6F9"), (1, "F1E4FF")], 30).convert("RGBA")
    for _ in range(3):
        _blob(im, rnd.randint(0, W), rnd.randint(0, H), rnd.randint(220, 380), rnd.choice(["FFB3D1", "E9C6FF", "FFD6E5"]), 90)
    return im


def _soft_object(base, im, box, seed=0):
    """3D obyekt: fonsiz PNG — soya bilan; oddiy foto — yumaloq ramkada; yo'q bo'lsa — yaltiroq sharlar."""
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    if im is not None and has_cutout(im):
        ob = _trim(im)
        r = min(bw / ob.width, bh / ob.height)
        ob = ob.resize((max(int(ob.width * r), 1), max(int(ob.height * r), 1)), Image.LANCZOS)
        ox, oy = x0 + (bw - ob.width) // 2, y0 + (bh - ob.height) // 2
        floor = Image.new("RGBA", base.size, (0, 0, 0, 0))
        ImageDraw.Draw(floor).ellipse((ox + ob.width * 0.12, oy + ob.height * 0.93, ox + ob.width * 0.88, oy + ob.height * 1.05),
                                      fill=(120, 30, 80, 90))
        base.alpha_composite(floor.filter(ImageFilter.GaussianBlur(26)))
        sh = Image.new("RGBA", ob.size, (110, 20, 70, 0))
        sh.putalpha(ob.getchannel("A").point(lambda v: v * 0.45))
        lay = Image.new("RGBA", base.size, (0, 0, 0, 0))
        lay.paste(sh, (ox + 18, oy + 26), sh)
        base.alpha_composite(lay.filter(ImageFilter.GaussianBlur(22)))
        base.alpha_composite(ob, (ox, oy))
    elif im is not None:
        s = min(bw, bh)
        ph = cover_crop(im, s, s)
        ph = ImageEnhance.Color(ph.convert("RGB")).enhance(1.1).convert("RGBA")
        cx, cy = x0 + bw // 2, y0 + bh // 2
        box2 = (cx - s // 2, cy - s // 2, cx + s // 2, cy + s // 2)
        _shadow(base, box2, s // 2, 46, 90)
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
        _blob(base, cx + 20, cy + d // 2, d // 2, "B0306E", 70, 40)
        base.alpha_composite(_sphere(d), (cx - d // 2, cy - d // 2))
        for _ in range(3):
            dd = rnd.randint(int(d * 0.16), int(d * 0.3))
            ax = cx + rnd.choice([-1, 1]) * rnd.randint(int(d * 0.5), int(d * 0.75))
            ay = cy + rnd.randint(-int(d * 0.6), int(d * 0.5))
            base.alpha_composite(_sphere(dd, rnd.choice(["FFC1D9", "E2B6FF"]), rnd.choice(["D81B60", "8E44AD"])),
                                 (ax - dd // 2, ay - dd // 2))


def compose(style: str, kind: str, img=None, seed: int = 0) -> Image.Image:
    """kind: cover | content | list | thanks → 1920×1080 RGBA fon."""
    im = load(img)
    if style == "soft3d":
        base = _soft_bg(seed)
        if kind == "cover":
            _soft_object(base, im, (1020, 90, 1840, 930), seed)
        elif kind == "content":
            _soft_object(base, im, (1250, 90, 1860, 700), seed)
            _shadow(base, (80, 110, 1200, 990), 44, 40, 60)
            _panel(base, (80, 110, 1200, 990), 44, "FFFFFF", 250)
        elif kind == "list":
            _soft_object(base, im, (1420, 640, 1860, 1050), seed)
            _shadow(base, (120, 100, 1500, 980), 44, 40, 55)
            _panel(base, (120, 100, 1500, 980), 44, "FFFFFF", 248)
        else:
            _soft_object(base, im, (760, 110, 1160, 510), seed)
        return base
    if style == "crimson":
        base = _grad(W, H, [(0, "3A0820"), (0.55, "7A1240"), (1, "A3174F")], 40).convert("RGBA")
        _blob(base, W - 200, H - 120, 420, "E0306E", 90)
        if kind in ("cover", "content", "thanks"):
            ph_w, ph_h = (1180, H) if kind == "cover" else (W, H) if kind == "thanks" else (960, 640)
            ph = duotone(im.convert("RGB"), "2A0412", "FF9C7A", "B3163F") if im is not None else _rays(ph_w, ph_h, seed)
            ph = cover_crop(ph, ph_w, ph_h, 0.35) if im is not None else ph
            if kind == "cover":
                ph = _fade(ph, right=520)
            elif kind == "content":
                ph = _fade(ph, right=300, bottom=220)
            else:
                ph = ph.copy(); ph.putalpha(110)
            base.alpha_composite(ph, (0, 0))
        if kind == "cover":
            _shadow(base, (960, 250, 1840, 640), 26, 30, 110, (20, 0, 10))
            _panel(base, (960, 250, 1840, 640), 26, "FAD4E2", 255)
        elif kind == "content":
            _shadow(base, (840, 70, 1850, 250), 22, 26, 110, (20, 0, 10))
            _panel(base, (840, 70, 1850, 250), 22, "FAD4E2", 255)
        elif kind == "list":
            _panel(base, (90, 80, 1200, 230), 22, "FAD4E2", 255)
        return base
    # epic
    if im is not None:
        ph = warm_grade(cover_crop(im, W, H, 0.38))
    else:
        ph = _sunset(W, H, seed)
    base = ph
    shade = _grad(W, H, [(0, "14030C"), (0.55, "3A0A24"), (1, "3A0A24")], 0).convert("RGBA")
    m = _grad(W, H, [(0, "D0D0D0"), (0.5, "707070"), (1, "101010")], 0).convert("L")
    if kind == "thanks":
        m = Image.new("L", (W, H), 120)
    if kind == "list":
        base = base.filter(ImageFilter.GaussianBlur(10))
        m = Image.new("L", (W, H), 150)
    shade.putalpha(m)
    base.alpha_composite(shade)
    if kind == "cover":
        _panel(base, (100, 300, 920, 800), 30, "B0215E", 222)
    elif kind == "content":
        _panel(base, (70, 70, 1070, 1010), 30, "2A0619", 200)
        _panel(base, (70, 70, 84, 1010), 6, "FFB45C", 255)
    elif kind == "list":
        _panel(base, (110, 80, 1810, 1000), 30, "2A0619", 190)
    return base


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


def preview(style: str, title: str, subtitle: str = "", author: str = "", img=None, seed: int = 0) -> bytes:
    """Titul slaydi rasmi (bot tavsiyasi uchun) — slayddagi joylashuv bilan bir xil."""
    base = compose(style, "cover", img, seed)
    d = ImageDraw.Draw(base)
    st = STYLES[style]
    tx, mu, a1 = _rgb(st["tx"]), _rgb(st["mu"]), _rgb(st["a1"])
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
            d.text((1010, y), ln, font=_font(fs, True), fill=_rgb("3B0A1E")); y += fs * 1.1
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
                    d.text((150, yy), ln, font=_font(28), fill=_rgb("FFE3D0")); yy += 38
        if author:
            d.text((110, 960), author, font=_font(32, True), fill=tx)
    # NAMUNA belgisi
    wm = Image.new("RGBA", base.size, (0, 0, 0, 0))
    ImageDraw.Draw(wm).text((W - 330, 40), "NAMUNA", font=_font(54, True), fill=(255, 255, 255, 110) if style != "soft3d" else (120, 40, 90, 70))
    base.alpha_composite(wm)
    out = io.BytesIO()
    base.convert("RGB").resize((1600, 900), Image.LANCZOS).save(out, "JPEG", quality=86)
    return out.getvalue()
