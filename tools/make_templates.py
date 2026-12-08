"""🎨 38–150-shablonlar generatori (Start 1–12+38–75 · Pro 13–22+76–115 · Premium 23–37+116–150 — har biri 50 ta).

Ishga tushirish:  python tools/make_templates.py            — hammasini chizadi
                  python tools/make_templates.py --sheets   — faqat varaqlar va JSON
Natija (repo ildizida): bg_t{n}.jpg, bg_c{n}.jpg, bg_a4{n}.jpg, tpl_s{n}.jpg, tpl_c{n}.jpg, th_s{n}.jpg, th_c{n}.jpg,
tpl_sheet_{tier}{1,2}.jpg, tpl_csheet{1..6}.jpg va themes_extra.json (autogen/texts/index.html o'qiydi).
"""
import colorsys
import json
import math
import random
import sys
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parent.parent
FB = str(ROOT / "fonts" / "LiberationSans-Bold.ttf")
FR = str(ROOT / "fonts" / "LiberationSans-Regular.ttf")
FSERIF = "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf"


def F(s, bold=True):
    return ImageFont.truetype(FB if bold else FR, int(s))


def hls(h, l, s):
    r, g, b = colorsys.hls_to_rgb((h % 360) / 360, l, s)
    return "%02X%02X%02X" % (int(r * 255), int(g * 255), int(b * 255))


def rgb(hx):
    return tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))


# ------------------------------------------------------------------ nomlar
HUES = [  # (daraja, uz, ru, en)
    (0, "Qizil", "Красный", "Red"), (14, "Marjon", "Коралл", "Coral"), (28, "Olovrang", "Оранж", "Orange"),
    (42, "Oltin", "Золото", "Gold"), (56, "Limon", "Лимон", "Lemon"), (95, "Yashil", "Зелёный", "Green"),
    (150, "Zumrad", "Изумруд", "Emerald"), (172, "Firuza", "Бирюза", "Teal"), (195, "Moviy", "Лазурь", "Azure"),
    (218, "Ko'k", "Синий", "Blue"), (245, "Indigo", "Индиго", "Indigo"), (268, "Binafsha", "Фиолет", "Violet"),
    (290, "Lavanda", "Лаванда", "Lavender"), (318, "Pushti", "Розовый", "Pink"), (340, "Malina", "Малина", "Raspberry"),
]
MOTIF_NAMES = {
    # Start — yorug', toza
    "arcs": ("Kamar", "Арки", "Arcs"), "blobs": ("Bulut", "Облака", "Clouds"), "waves": ("To'lqin", "Волны", "Waves"),
    "dots": ("Nuqta", "Точки", "Dots"), "diag": ("Chiziq", "Полосы", "Stripes"), "tri": ("Uchburchak", "Треугольники", "Triangles"),
    "circles": ("Doira", "Круги", "Circles"), "leaves": ("Barg", "Листья", "Leaves"), "hex": ("Asalari", "Соты", "Honeycomb"),
    "paper": ("Daftar", "Тетрадь", "Notebook"),
    # Pro — tungi, neon
    "synth": ("Retro", "Ретро", "Retro"), "aurora": ("Yog'du", "Сияние", "Glow"), "circuit": ("Sxema", "Схема", "Circuit"),
    "neon": ("Neon", "Неон", "Neon"), "mesh": ("Gradient", "Градиент", "Gradient"), "rings": ("Halqa", "Кольца", "Rings"),
    "bokeh": ("Uchqun", "Искры", "Sparks"), "beams": ("Nur", "Лучи", "Beams"), "hexglow": ("Kiber", "Кибер", "Cyber"),
    "lowpoly": ("Kristall", "Кристалл", "Crystal"),
    # Premium — lyuks
    "goldframe": ("Saroy", "Дворец", "Palace"), "marble": ("Marmar", "Мрамор", "Marble"), "deco": ("Deko", "Деко", "Deco"),
    "glass": ("Shisha", "Стекло", "Glass"), "nebula": ("Galaktika", "Галактика", "Galaxy"), "silk": ("Ipak", "Шёлк", "Silk"),
    "constel": ("Yulduzlar", "Созвездие", "Stars"), "mandala": ("Naqsh", "Узор", "Ornament"), "geogold": ("Olmos", "Бриллиант", "Diamond"),
    "velvet": ("Baxmal", "Бархат", "Velvet"),
}
START_M = ["arcs", "blobs", "waves", "dots", "diag", "tri", "circles", "leaves", "hex", "paper"]
PRO_M = ["synth", "aurora", "circuit", "neon", "mesh", "rings", "bokeh", "beams", "hexglow", "lowpoly"]
PREM_M = ["goldframe", "marble", "deco", "glass", "nebula", "silk", "constel", "mandala", "geogold", "velvet"]


def plan_themes():
    """113 ta yangi shablon: (n, tier, motif, hue, light)."""
    out, n = [], 38
    rnd = random.Random(2026)
    for tier, motifs, count in (("start", START_M, 38), ("pro", PRO_M, 40), ("premium", PREM_M, 35)):
        combos = [(m, h) for m in motifs for h in range(len(HUES))]
        rnd.shuffle(combos)
        used_m = {m: 0 for m in motifs}
        pick = []
        for m, h in combos:  # motivlar teng taqsimlansin
            if used_m[m] < math.ceil(count / len(motifs)):
                pick.append((m, h)); used_m[m] += 1
            if len(pick) == count:
                break
        pick.sort(key=lambda x: (motifs.index(x[0]), HUES[x[1]][0]))
        for m, h in pick:
            light = tier == "start" or (tier == "premium" and m in ("marble", "glass") and h % 2 == 0)
            out.append((n, tier, m, h, light)); n += 1
    return out


def dark_hue(h):
    """Tungi fon: iliq ranglarda loyqa jigarrang chiqmasin — fon to'q ko'k/binafsha tomonga suriladi."""
    return h if 165 <= h <= 330 else (250 if h < 60 or h > 330 else 205)


def palette(tier, hue_i, light, motif):
    h = HUES[hue_i][0]
    if tier == "start":
        return dict(bg=hls(h, 0.975, 0.45), a1=hls(h, 0.36, 0.7), a2=hls(h + 28, 0.56, 0.72), tx=hls(h, 0.13, 0.35),
                    mu=hls(h, 0.42, 0.12), card="FFFFFF", ca=92, border=hls(h, 0.86, 0.45), light=True)
    if tier == "pro":
        return dict(bg=hls(dark_hue(h), 0.05, 0.7), a1=hls(h, 0.70, 1.0), a2=hls(h - 50, 0.64, 1.0), tx=hls(h, 0.96, 0.6),
                    mu=hls(dark_hue(h), 0.76, 0.2), card=hls(dark_hue(h), 0.12, 0.5), ca=72, border=hls(h, 0.72, 1.0), light=False)
    gold = hls(43, 0.70, 0.72)
    if light:
        return dict(bg=hls(h, 0.97, 0.25), a1=hls(40, 0.40, 0.62), a2=hls(h, 0.55, 0.55), tx=hls(h, 0.12, 0.25),
                    mu=hls(h, 0.42, 0.10), card="FFFFFF", ca=88, border=hls(42, 0.72, 0.5), light=True)
    return dict(bg=hls(dark_hue(h), 0.045, 0.6), a1=gold, a2=hls(h, 0.62, 0.75), tx=hls(h, 0.95, 0.35), mu=hls(dark_hue(h), 0.76, 0.15),
                card=hls(dark_hue(h), 0.11, 0.45), ca=78, border=gold, light=False)


# ------------------------------------------------------------------ motivlar
def lerp(c1, c2, t):
    return tuple(int(c1[i] + (c2[i] - c1[i]) * t) for i in range(3))


def base_grad(w, h, p):
    bg = rgb(p["bg"]); a2 = rgb(p["a2"]); a1 = rgb(p["a1"])
    img = Image.new("RGB", (w, h), bg)
    glow = Image.new("RGB", (w, h), lerp(bg, a2, 0.22 if p["light"] else 0.16))
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).ellipse((int(w * 0.45), -int(h * 0.5), int(w * 1.4), int(h * 0.7)), fill=255)
    img = Image.composite(glow, img, m.filter(ImageFilter.GaussianBlur(min(w, h) * 0.25)))
    glow2 = Image.new("RGB", (w, h), lerp(bg, a1, 0.12 if p["light"] else 0.10))
    m2 = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m2).ellipse((-int(w * 0.4), int(h * 0.55), int(w * 0.5), int(h * 1.5)), fill=255)
    return Image.composite(glow2, img, m2.filter(ImageFilter.GaussianBlur(min(w, h) * 0.25)))


def layer(w, h):
    return Image.new("RGBA", (w, h), (0, 0, 0, 0))


def A(c, a):
    return rgb(c) + (int(max(0, min(255, a))),)


def m_arcs(d, w, h, p, k, rnd):
    for cx, cy in ((w, 0), (0, h), (w, h)):
        for i in range(6):
            r = (0.08 + i * 0.045) * w
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=A(p["a1"], 110 * k), width=2)
    for i in range(10):
        x = w * (0.86 + 0.012 * (i % 3)); y = h * (0.1 + i * 0.085)
        d.ellipse((x - 5, y - 5, x + 5, y + 5), fill=A(p["mu"], 150 * k))


def m_blobs(d, w, h, p, k, rnd):
    for i in range(7):
        r = rnd.uniform(0.12, 0.3) * w
        x = rnd.choice([rnd.uniform(0.7, 1.05), rnd.uniform(-0.05, 0.25)]) * w; y = rnd.uniform(-0.1, 1.1) * h
        d.ellipse((x - r, y - r, x + r, y + r), fill=A(rnd.choice([p["a1"], p["a2"]]), 70 * k))
    return 60


def m_waves(d, w, h, p, k, rnd):
    for j, (c, a) in enumerate(((p["a2"], 70), (p["a1"], 90), (p["a2"], 120))):
        base = h * (0.72 + j * 0.08); amp = h * 0.05; ph = rnd.uniform(0, 6)
        pts = [(x, base + amp * math.sin(x / w * 2 * math.pi * 1.3 + ph + j)) for x in range(0, w + 20, 20)]
        d.polygon(pts + [(w, h), (0, h)], fill=A(c, a * k))


def m_dots(d, w, h, p, k, rnd):
    s = w // 40
    for y in range(0, h, s):
        for x in range(int(w * 0.55), w, s):
            f = (x - w * 0.55) / (w * 0.45) * (1 - y / h * 0.5)
            r = 2 + 4 * f
            d.ellipse((x - r, y - r, x + r, y + r), fill=A(p["a1"], 160 * f * k))


def m_diag(d, w, h, p, k, rnd):
    for i in range(14):
        x = w * 0.62 + i * w * 0.035
        d.polygon([(x, 0), (x + w * 0.016, 0), (x - h * 0.6 + w * 0.016, h), (x - h * 0.6, h)],
                  fill=A(p["a1"] if i % 2 else p["a2"], (55 + i * 6) * k))


def m_tri(d, w, h, p, k, rnd):
    pts = [(w * rnd.uniform(0.6, 1.05), h * rnd.uniform(-0.05, 0.55)) for _ in range(22)]
    for i in range(16):
        a, b, c = rnd.sample(pts, 3)
        d.polygon([a, b, c], fill=A(rnd.choice([p["a1"], p["a2"], p["border"]]), rnd.uniform(25, 75) * k))


def m_circles(d, w, h, p, k, rnd):
    for i in range(9):
        r = rnd.uniform(0.06, 0.2) * w; x = rnd.uniform(0.68, 1.0) * w; y = rnd.uniform(0.0, 1.0) * h
        d.ellipse((x - r, y - r, x + r, y + r), outline=A(rnd.choice([p["a1"], p["a2"]]), 120 * k), width=3)


def m_leaves(d, w, h, p, k, rnd):
    for i in range(14):
        L = layer(int(w * 0.16), int(w * 0.06)); ld = ImageDraw.Draw(L)
        ld.ellipse((0, 0, L.size[0], L.size[1]), fill=A(rnd.choice([p["a1"], p["a2"]]), rnd.uniform(80, 150) * k))
        ld.line((0, L.size[1] / 2, L.size[0], L.size[1] / 2), fill=(255, 255, 255, int(120 * k)), width=2)
        L = L.rotate(rnd.uniform(0, 180), expand=True, resample=Image.BICUBIC)
        yield (L, (int(w * rnd.uniform(0.72, 0.98) - L.size[0] / 2), int(h * rnd.uniform(0.55, 1.0) - L.size[1] / 2)))


def hexagon(d, cx, cy, r, **kw):
    d.polygon([(cx + r * math.cos(math.pi / 3 * i), cy + r * math.sin(math.pi / 3 * i)) for i in range(6)], **kw)


def m_hex(d, w, h, p, k, rnd):
    r = w * 0.035
    for row in range(14):
        for col in range(8):
            cx = w * 0.62 + col * r * 1.5; cy = row * r * 1.73 + (col % 2) * r * 0.87
            f = (cx - w * 0.62) / (w * 0.4)
            if rnd.random() < 0.75:
                hexagon(d, cx, cy, r * 0.92, outline=A(p["a1"], 130 * f * k), width=2)
            if rnd.random() < 0.1:
                hexagon(d, cx, cy, r * 0.92, fill=A(p["a2"], 70 * k))


def m_paper(d, w, h, p, k, rnd):
    for y in range(int(h * 0.12), h, int(h * 0.055)):
        d.line((0, y, w, y), fill=A(p["border"], 120 * k), width=1)
    d.line((w * 0.06, 0, w * 0.06, h), fill=A(p["a2"], 150 * k), width=3)
    d.rectangle((w * 0.965, 0, w, h), fill=A(p["a1"], 200 * k))


def m_synth(d, w, h, p, k, rnd):
    hz = h * 0.62
    for i in range(-14, 15):
        d.line((w / 2 + i * w * 0.05, hz, w / 2 + i * w * 0.38, h), fill=A(p["a1"], 110 * k), width=2)
    y, s = hz, 4
    while y < h:
        d.line((0, y, w, y), fill=A(p["a1"], 110 * k), width=2); s *= 1.28; y += s
    r = h * 0.2; cx, cy = w * 0.76, hz - r * 0.15
    for i in range(9):
        y0 = cy - r + i * r * 0.2
        half = math.sqrt(max(0, r * r - (y0 + r * 0.1 - cy) ** 2))
        if y0 < hz:
            d.rectangle((cx - half, y0, cx + half, min(y0 + r * 0.13, hz)), fill=A(p["a2"], 230 * k))


def m_aurora(d, w, h, p, k, rnd):
    for j, c in enumerate((p["a1"], p["a2"], p["a1"])):
        ph = rnd.uniform(0, 6); base = h * (0.3 + j * 0.18)
        for t in range(0, 26):
            pts = [(x, base + h * 0.12 * math.sin(x / w * 5 + ph) + t * 3) for x in range(0, w + 30, 30)]
            d.line(pts, fill=A(c, (90 - t * 3) * k), width=6)
    return 22


def m_circuit(d, w, h, p, k, rnd):
    for i in range(26):
        x, y = rnd.uniform(0.55, 1.0) * w, rnd.uniform(0, 1) * h
        pts = [(x, y)]
        for _ in range(4):
            if rnd.random() < 0.5: x += rnd.choice([-1, 1]) * rnd.uniform(40, 160)
            else: y += rnd.choice([-1, 1]) * rnd.uniform(40, 160)
            pts.append((x, y))
        d.line(pts, fill=A(p["a1"], 150 * k), width=3)
        for q in (pts[0], pts[-1]):
            d.ellipse((q[0] - 7, q[1] - 7, q[0] + 7, q[1] + 7), outline=A(p["a2"], 220 * k), width=3)


def m_neon(d, w, h, p, k, rnd):
    m = int(min(w, h) * 0.03)
    for g, a in ((14, 50), (7, 90), (3, 230)):
        d.rounded_rectangle((m, m, w - m, h - m), radius=m * 1.5, outline=A(p["a1"], a * k), width=g)
    for cx, cy in ((w * 0.95, h * 0.05), (w * 0.05, h * 0.95)):
        d.ellipse((cx - w * 0.15, cy - w * 0.15, cx + w * 0.15, cy + w * 0.15), fill=A(p["a2"], 22 * k))
    return 0


def m_mesh(d, w, h, p, k, rnd):
    for i in range(6):
        r = rnd.uniform(0.25, 0.45) * w; x = rnd.uniform(0.4, 1.1) * w; y = rnd.uniform(-0.2, 1.2) * h
        d.ellipse((x - r, y - r, x + r, y + r), fill=A(rnd.choice([p["a1"], p["a2"]]), 55 * k))
    return 90


def m_rings(d, w, h, p, k, rnd):
    cx, cy = w * 0.82, h * 0.45
    for i in range(12):
        r = (0.05 + i * 0.04) * w
        d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=A(p["a1"] if i % 2 else p["a2"], (200 - i * 12) * k), width=3)


def m_bokeh(d, w, h, p, k, rnd):
    for i in range(70):
        r = rnd.uniform(4, 40); x = rnd.uniform(0.35, 1) * w; y = rnd.uniform(0, 1) * h
        d.ellipse((x - r, y - r, x + r, y + r), fill=A(rnd.choice([p["a1"], p["a2"]]), rnd.uniform(30, 100) * k))


def m_beams(d, w, h, p, k, rnd):
    for i in range(7):
        x = w * (0.45 + i * 0.09)
        d.polygon([(x, -10), (x + w * 0.04, -10), (x - w * 0.2, h + 10), (x - w * 0.32, h + 10)],
                  fill=A(p["a1"] if i % 2 else p["a2"], (22 + i * 5) * k))
    return 8


def m_hexglow(d, w, h, p, k, rnd):
    r = w * 0.04
    for row in range(14):
        for col in range(12):
            cx = w * 0.45 + col * r * 1.5; cy = row * r * 1.73 + (col % 2) * r * 0.87
            f = max(0, (cx - w * 0.45) / (w * 0.55))
            hexagon(d, cx, cy, r * 0.9, outline=A(p["a1"], 170 * f * k), width=2)
            if rnd.random() < 0.08:
                hexagon(d, cx, cy, r * 0.9, fill=A(p["a2"], 120 * f * k))


def m_lowpoly(d, w, h, p, k, rnd):
    cols, rows = 9, 6
    pts = [[(w * (0.3 + c * 0.09 + rnd.uniform(-0.02, 0.02)), h * (r / (rows - 1)) + rnd.uniform(-20, 20))
            for c in range(cols)] for r in range(rows)]
    for r in range(rows - 1):
        for c in range(cols - 1):
            f = c / (cols - 1)
            for tri in ((pts[r][c], pts[r][c + 1], pts[r + 1][c]), (pts[r + 1][c + 1], pts[r][c + 1], pts[r + 1][c])):
                d.polygon(tri, fill=A(rnd.choice([p["a1"], p["a2"], p["card"]]), rnd.uniform(15, 70) * f * k),
                          outline=A(p["a1"], 60 * f * k))


def flourish(d, cx, cy, s, c, k, sx=1, sy=1):
    for i in range(3):
        r = s * (0.5 + i * 0.25)
        d.arc((cx - r * sx if sx > 0 else cx - r, cy - r, cx + r, cy + r), 0, 90, fill=c, width=2)
    d.polygon([(cx, cy - 8), (cx + 8, cy), (cx, cy + 8), (cx - 8, cy)], fill=c)


def m_goldframe(d, w, h, p, k, rnd):
    g = A(p["a1"], 230 * k); m = int(min(w, h) * 0.035)
    d.rectangle((m, m, w - m, h - m), outline=g, width=3)
    d.rectangle((m + 12, m + 12, w - m - 12, h - m - 12), outline=A(p["a1"], 140 * k), width=1)
    for (cx, cy) in ((m, m), (w - m, m), (m, h - m), (w - m, h - m)):
        for i in range(3):
            r = 22 + i * 18
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=A(p["a1"], (170 - i * 40) * k), width=2)
        d.polygon([(cx, cy - 12), (cx + 12, cy), (cx, cy + 12), (cx - 12, cy)], fill=g)
    cx = w / 2
    d.line((cx - w * 0.12, m, cx + w * 0.12, m), fill=g, width=5)
    d.polygon([(cx, m - 12), (cx + 12, m), (cx, m + 12), (cx - 12, m)], fill=g)


def m_marble(d, w, h, p, k, rnd):
    for i in range(16):
        x, y = rnd.uniform(-0.1, 1.1) * w, rnd.uniform(-0.1, 1.1) * h
        ang = rnd.uniform(-0.6, 0.6) + math.pi / 5
        pts = []
        for s in range(60):
            x += math.cos(ang) * 22; y += math.sin(ang) * 22; ang += rnd.uniform(-0.35, 0.35)
            pts.append((x, y))
        d.line(pts, fill=A(rnd.choice([p["a1"], p["mu"], p["border"]]), rnd.uniform(40, 120) * k), width=rnd.choice([1, 2, 3]))
    return 1


def m_deco(d, w, h, p, k, rnd):
    cx, cy = w * 0.5, h * 1.02
    for i in range(24):
        a = math.pi + i * math.pi / 23
        d.line((cx, cy, cx + math.cos(a) * w * 0.7, cy + math.sin(a) * w * 0.7), fill=A(p["a1"], 70 * k), width=2)
    for i in range(5):
        r = h * (0.18 + i * 0.1)
        d.arc((cx - r, cy - r, cx + r, cy + r), 180, 360, fill=A(p["a1"], (190 - i * 25) * k), width=3)
    for side in (0, 1):
        x0 = w * 0.04 if side == 0 else w * 0.96
        for i in range(4):
            d.line((x0, h * 0.06 + i * 14, x0 + (1 if side == 0 else -1) * w * (0.16 - i * 0.03), h * 0.06 + i * 14),
                   fill=A(p["a1"], 190 * k), width=2)


def m_glass(d, w, h, p, k, rnd):
    for i in range(4):
        r = rnd.uniform(0.12, 0.25) * w; x = rnd.uniform(0.6, 1.0) * w; y = rnd.uniform(0.1, 0.9) * h
        d.ellipse((x - r, y - r, x + r, y + r), fill=A(rnd.choice([p["a1"], p["a2"]]), 95 * k))
    return 45


def glass_panels(img, w, h, p, k, rnd):
    L = layer(w, h); d = ImageDraw.Draw(L)
    for i in range(3):
        x0 = w * rnd.uniform(0.62, 0.8); y0 = h * rnd.uniform(0.05, 0.55)
        d.rounded_rectangle((x0, y0, x0 + w * 0.22, y0 + h * 0.32), radius=30, fill=(255, 255, 255, int(40 * k)),
                            outline=(255, 255, 255, int(110 * k)), width=2)
    return Image.alpha_composite(img, L)


def m_nebula(d, w, h, p, k, rnd):
    for i in range(10):
        r = rnd.uniform(0.15, 0.35) * w; x = rnd.uniform(0.3, 1.1) * w; y = rnd.uniform(-0.1, 1.1) * h
        d.ellipse((x - r, y - r * 0.6, x + r, y + r * 0.6), fill=A(rnd.choice([p["a2"], p["a1"]]), 55 * k))
    return 70


def stars(img, w, h, p, k, rnd, n=160):
    L = layer(w, h); d = ImageDraw.Draw(L)
    for i in range(n):
        x, y, r = rnd.uniform(0, w), rnd.uniform(0, h), rnd.choice([1, 1, 1.5, 2])
        d.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, int(rnd.uniform(80, 230) * k)))
    for i in range(6):
        x, y, s = rnd.uniform(0.4, 1) * w, rnd.uniform(0, 1) * h, rnd.uniform(8, 18)
        d.line((x - s, y, x + s, y), fill=(255, 255, 255, int(200 * k)), width=2)
        d.line((x, y - s, x, y + s), fill=(255, 255, 255, int(200 * k)), width=2)
    return Image.alpha_composite(img, L)


def m_silk(d, w, h, p, k, rnd):
    for j in range(40):
        ph = j * 0.06; base = h * 0.25 + j * h * 0.013
        pts = [(x, base + h * 0.18 * math.sin(x / w * 3.2 + ph) + h * 0.05 * math.sin(x / w * 9 + ph * 2))
               for x in range(int(w * 0.25), w + 30, 25)]
        d.line(pts, fill=A(p["a1"] if j % 3 else p["a2"], (35 + 60 * math.sin(j / 40 * math.pi)) * k), width=2)


def m_constel(d, w, h, p, k, rnd):
    for c in range(4):
        cx, cy = rnd.uniform(0.55, 0.95) * w, rnd.uniform(0.1, 0.9) * h
        pts = [(cx + rnd.uniform(-130, 130), cy + rnd.uniform(-90, 90)) for _ in range(6)]
        d.line(pts, fill=A(p["a1"], 150 * k), width=2)
        for q in pts:
            d.ellipse((q[0] - 5, q[1] - 5, q[0] + 5, q[1] + 5), fill=A(p["a1"], 240 * k))


def m_mandala(d, w, h, p, k, rnd):
    for cx, cy, R in ((w * 1.0, 0, w * 0.32), (0, h, w * 0.26)):
        for ring in range(5):
            r = R * (0.3 + ring * 0.17)
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=A(p["a1"], (190 - ring * 25) * k), width=2)
            n = 12 + ring * 6
            for i in range(n):
                a = 2 * math.pi * i / n
                x, y = cx + math.cos(a) * r, cy + math.sin(a) * r
                d.ellipse((x - 4, y - 4, x + 4, y + 4), fill=A(p["a1"], 200 * k))


def m_geogold(d, w, h, p, k, rnd):
    for i in range(9):
        cx, cy, s = w * rnd.uniform(0.6, 0.98), h * rnd.uniform(0.05, 0.95), rnd.uniform(40, 150)
        d.polygon([(cx, cy - s), (cx + s * 0.7, cy), (cx, cy + s), (cx - s * 0.7, cy)], outline=A(p["a1"], 200 * k), width=2)
    for i in range(6):
        d.line((w * rnd.uniform(0.5, 1), 0, w * rnd.uniform(0.5, 1), h), fill=A(p["a1"], 50 * k), width=1)


def m_velvet(d, w, h, p, k, rnd):
    d.ellipse((w * 0.45, -h * 0.4, w * 1.4, h * 0.9), fill=A(p["a2"], 55 * k))
    for i in range(140):
        x, y, r = rnd.uniform(0.4, 1) * w, rnd.uniform(0, 1) * h, rnd.uniform(1, 3.5)
        d.ellipse((x - r, y - r, x + r, y + r), fill=A(p["a1"], rnd.uniform(60, 220) * k))
    return 40


MOTIFS = {k: globals()["m_" + k] for k in MOTIF_NAMES}


def render_bg(meta, p, w, h, kind):
    n, tier, motif, hue_i, light = meta
    rnd = random.Random(n * 31 + (7 if kind == "a4" else 0))
    k = 1.0 if kind == "t" else 0.6
    img = base_grad(w, h, p).convert("RGBA")
    L = layer(w, h); d = ImageDraw.Draw(L)
    res = MOTIFS[motif](d, w, h, p, k, rnd)
    if res is not None and not isinstance(res, (int, float)):
        for piece, pos in res:
            L.paste(piece, pos, piece)
        res = 0
    blur = res or 0
    if blur:
        L = L.filter(ImageFilter.GaussianBlur(blur * min(w, h) / 900))
    if not light and tier != "start":  # neon porlash
        g = L.filter(ImageFilter.GaussianBlur(10))
        img = Image.alpha_composite(img, g)
    img = Image.alpha_composite(img, L)
    if motif in ("nebula", "constel", "velvet", "synth", "aurora") and not light:
        img = stars(img, w, h, p, k, rnd, 110 if kind != "t" else 170)
    if motif == "glass" and kind != "a4":
        img = glass_panels(img, w, h, p, k, rnd)
    if kind != "t":  # matn hududi tinchroq bo'lsin
        veil = layer(w, h); vd = ImageDraw.Draw(veil)
        if kind == "a4":  # muqova: matn o'rtada
            vd.rectangle((int(w * 0.12), int(h * 0.04), int(w * 0.88), int(h * 0.96)), fill=rgb(p["bg"]) + (115,))
        else:
            vd.rectangle((0, 0, int(w * 0.6), h), fill=rgb(p["bg"]) + (70,))
        img = Image.alpha_composite(img, veil.filter(ImageFilter.GaussianBlur(w * 0.08)))
    return img.convert("RGB")


# ------------------------------------------------------------------ namunalar
TIER_BADGE = {"start": ("START", (34, 197, 94)), "pro": ("PROFESSIONAL", (139, 77, 255)), "premium": ("PREMIUM", (234, 179, 8))}


def slide_preview(n, name, tier, p, bg_path, W=1280):
    H = W * 9 // 16
    img = Image.open(bg_path).convert("RGB").resize((W, H)).convert("RGBA")
    ov = layer(W, H); d = ImageDraw.Draw(ov)
    k = W / 1280
    a1, tx, mu = rgb(p["a1"]), rgb(p["tx"]), rgb(p["mu"])
    d.rounded_rectangle((60 * k, 82 * k, 175 * k, 112 * k), radius=15 * k, fill=a1 + (40,), outline=a1 + (160,), width=2)
    d.text((118 * k, 97 * k), "TAQDIMOT", font=F(13 * k), fill=a1, anchor="mm")
    title_c = a1 if not p["light"] else tx
    d.text((60 * k, 150 * k), "Sun'iy intellekt", font=F(54 * k), fill=title_c)
    d.text((60 * k, 215 * k), "ta'limda", font=F(54 * k), fill=title_c)
    d.text((60 * k, 320 * k), "Zamonaviy texnologiyalar o'quv jarayonini qanday", font=F(19 * k, False), fill=mu)
    d.text((60 * k, 346 * k), "o'zgartirmoqda", font=F(19 * k, False), fill=mu)
    d.ellipse((60 * k, 430 * k, 112 * k, 482 * k), fill=a1)
    d.text((126 * k, 440 * k), "Aliyev Ali", font=F(19 * k), fill=tx)
    d.text((126 * k, 466 * k), "101-guruh · Andijon davlat pedagogika instituti", font=F(14 * k, False), fill=mu)
    cx0, cy0, cx1, cy1 = 800 * k, 120 * k, 1150 * k, 430 * k
    d.rounded_rectangle((cx0, cy0, cx1, cy1), radius=24 * k, fill=rgb(p["card"]) + (int(p["ca"] * 2.4),),
                        outline=rgb(p["border"]) + (150,), width=2)
    d.text((cx0 + 30 * k, cy0 + 30 * k), "REJA", font=F(15 * k), fill=a1)
    for i, t in enumerate(["Tushuncha va tarix", "Ta'limdagi imkoniyatlar", "Xavf va cheklovlar", "Kelajak istiqbollari"]):
        y = cy0 + 75 * k + i * 60 * k
        d.rounded_rectangle((cx0 + 30 * k, y, cx0 + 66 * k, y + 36 * k), radius=8 * k, fill=a1)
        d.text((cx0 + 48 * k, y + 18 * k), str(i + 1), font=F(16 * k), fill=(255, 255, 255) if p["light"] else rgb(p["bg"]), anchor="mm")
        d.text((cx0 + 84 * k, y + 18 * k), t, font=F(17 * k, False), fill=tx, anchor="lm")
    for x in range(int(110 * k), int(1060 * k)):
        t = (x - 110 * k) / (950 * k)
        c = lerp(a1, rgb(p["a2"]), t)
        d.line((x, 668 * k, x, 672 * k), fill=c + (255,))
    d.text((60 * k, 670 * k), "01", font=F(13 * k), fill=mu, anchor="lm")
    d.text((1220 * k, 670 * k), "ANDIJON 2026", font=F(13 * k), fill=mu, anchor="rm")
    img = Image.alpha_composite(img, ov)
    # nishon
    b = layer(W, H); bd = ImageDraw.Draw(b)
    lab, col = TIER_BADGE[tier]
    txt = f"№{n} · {name}"
    tw = bd.textlength(txt, font=F(15 * k)); lw = bd.textlength(lab, font=F(11 * k))
    x1 = W - 14 * k; x0 = x1 - tw - lw - 60 * k
    bd.rounded_rectangle((x0, 10 * k, x1, 44 * k), radius=17 * k, fill=(10, 10, 14, 235))
    bd.text((x0 + 16 * k, 27 * k), txt, font=F(15 * k), fill=(255, 255, 255), anchor="lm")
    bd.rounded_rectangle((x1 - lw - 28 * k, 16 * k, x1 - 8 * k, 38 * k), radius=11 * k, fill=col + (255,))
    bd.text((x1 - lw / 2 - 18 * k, 27 * k), lab, font=F(11 * k), fill=(15, 15, 15), anchor="mm")
    return Image.alpha_composite(img, b).convert("RGB")


def cover_preview(n, name, tier, p, a4_path, W=640):
    H = int(W * 1.4125)
    img = Image.open(a4_path).convert("RGB").resize((W, H)).convert("RGBA")
    ov = layer(W, H); d = ImageDraw.Draw(ov)
    k = W / 640
    tx, mu, a1 = rgb(p["tx"]), rgb(p["mu"]), rgb(p["a1"])
    fs = lambda s: ImageFont.truetype(FSERIF, int(s))
    fr = lambda s: ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSerif-Regular.ttf", int(s))
    for i, t in enumerate(["O'ZBEKISTON RESPUBLIKASI OLIY TA'LIM, FAN VA INNOVATSIYALAR", "VAZIRLIGI"]):
        d.text((W / 2, 92 * k + i * 18 * k), t, font=fs(13 * k), fill=tx, anchor="mm")
    d.text((W / 2, 136 * k), "ANDIJON DAVLAT PEDAGOGIKA INSTITUTI", font=fs(14 * k), fill=tx, anchor="mm")
    d.text((W / 2, 158 * k), "Fizika-matematika fakulteti", font=fr(12 * k), fill=mu, anchor="mm")
    d.text((W / 2, 310 * k), "Fan: Informatika", font=fr(14 * k), fill=mu, anchor="mm")
    d.text((W / 2, 352 * k), "MUSTAQIL ISH", font=fs(30 * k), fill=a1, anchor="mm")
    d.text((W / 2, 385 * k), "Mavzu:", font=fr(13 * k), fill=mu, anchor="mm")
    d.text((W / 2, 412 * k), "«Sun'iy intellekt ta'limda»", font=fs(19 * k), fill=tx, anchor="mm")
    for i, (a, b_) in enumerate((("Bajardi:", "Aliyev Ali"), ("Guruh:", "101-guruh"), ("Tekshirdi:", "Karimova N."))):
        y = 600 * k + i * 22 * k
        d.text((560 * k, y), b_, font=fs(14 * k), fill=tx, anchor="rm")
        d.text((560 * k - d.textlength(b_, font=fs(14 * k)) - 6 * k, y), a, font=fr(13 * k), fill=mu, anchor="rm")
    d.text((W / 2, 820 * k), "Andijon — 2026", font=fs(14 * k), fill=mu, anchor="mm")
    img = Image.alpha_composite(img, ov)
    b = ImageDraw.Draw(img)
    lab, col = TIER_BADGE[tier]
    txt = f"№{n} · {name}"
    tw = b.textlength(txt, font=F(14 * k))
    b.rounded_rectangle((W / 2 - tw / 2 - 16 * k, H - 42 * k, W / 2 + tw / 2 + 16 * k, H - 12 * k), radius=15 * k, fill=(10, 10, 14))
    b.text((W / 2, H - 27 * k), txt, font=F(14 * k), fill=(255, 255, 255), anchor="mm")
    return img.convert("RGB")


def sheet(paths, title, out, cols=5, cw=380, ch=214, gap=14):
    rows = math.ceil(len(paths) / cols)
    W = cols * cw + (cols + 1) * gap; H = 70 + rows * (ch + gap) + gap
    s = Image.new("RGB", (W, H), (12, 11, 16)); d = ImageDraw.Draw(s)
    d.text((gap + 6, 16), title, font=F(36), fill=(190, 160, 255))
    for i, pth in enumerate(paths):
        im = Image.open(pth).convert("RGB")
        im.thumbnail((cw, ch), Image.LANCZOS)
        x = gap + (i % cols) * (cw + gap) + (cw - im.size[0]) // 2; y = 70 + (i // cols) * (ch + gap) + (ch - im.size[1]) // 2
        s.paste(im, (x, y))
    s.save(out, quality=86)


TIER_SETS = {
    "start": list(range(1, 13)) + list(range(38, 76)),
    "pro": list(range(13, 23)) + list(range(76, 116)),
    "premium": list(range(23, 38)) + list(range(116, 151)),
}


def main():
    only_sheets = "--sheets" in sys.argv
    plan = plan_themes()
    extra = {}
    for meta in plan:
        n, tier, motif, hue_i, light = meta
        p = palette(tier, hue_i, light, motif)
        hn, mn = HUES[hue_i], MOTIF_NAMES[motif]
        names = {"uz": f"{hn[1]} {mn[0]}", "ru": f"{hn[2]} · {mn[1]}", "en": f"{hn[3]} {mn[2]}"}
        extra[n] = {"tier": tier, "motif": motif, "names": names, "pal": p}
        if only_sheets:
            continue
        for kind, (w, h) in (("t", (1600, 900)), ("c", (1600, 900)), ("a4", (1240, 1754))):
            render_bg(meta, p, w, h, kind).save(ROOT / f"bg_{kind}{n}.jpg", quality=88)
        sp = slide_preview(n, names["uz"], tier, p, ROOT / f"bg_t{n}.jpg")
        sp.save(ROOT / f"tpl_s{n}.jpg", quality=86)
        sp.resize((384, 216), Image.LANCZOS).save(ROOT / f"th_s{n}.jpg", quality=82)
        cp = cover_preview(n, names["uz"], tier, p, ROOT / f"bg_a4{n}.jpg")
        cp.save(ROOT / f"tpl_c{n}.jpg", quality=86)
        cp.resize((224, 317), Image.LANCZOS).save(ROOT / f"th_c{n}.jpg", quality=82)
        print("ok", n, tier, motif, names["uz"], flush=True)
    (ROOT / "themes_extra.json").write_text(json.dumps(extra, ensure_ascii=False, indent=1), encoding="utf-8")
    # varaqlar
    TT = {"start": "START", "pro": "PROFESSIONAL", "premium": "PREMIUM"}
    ci = 1
    for tier, nums in TIER_SETS.items():
        for part in range(2):
            chunk = nums[part * 25:(part + 1) * 25]
            sheet([ROOT / f"tpl_s{x}.jpg" for x in chunk], f"{TT[tier]} shablonlari ({part + 1}/2) · №{chunk[0]}…№{chunk[-1]}",
                  ROOT / f"tpl_sheet_{tier}{part + 1}.jpg")
            sheet([ROOT / f"tpl_c{x}.jpg" for x in chunk], f"Muqova · {TT[tier]} ({part + 1}/2)", ROOT / f"tpl_csheet{ci}.jpg",
                  cols=7, cw=200, ch=283)
            ci += 1
    print("varaqlar tayyor")


if __name__ == "__main__":
    main()
