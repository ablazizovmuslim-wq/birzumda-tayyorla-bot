"""🎯 Fanga mos dizayn: fan/mavzudan yo'nalishni aniqlaydi, rang palitrasi va
fon rasmlarini (titul «t» va kontent «c») PIL bilan chizadi — Start / Pro / Premium darajada.
Rasmlar /tmp keshida saqlanadi, API sarflanmaydi."""
import math
import os
import random
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1920, 1080
CACHE = Path(os.getenv("SUBJ_CACHE", "/tmp/subj_bg"))
VERSION = "v2"

# kalit so'zlar (lotin/kirill/rus/ingliz) → yo'nalish
SUBJECTS = {
    "tarix": ["tarix", "тарих", "истори", "history", "davlatchilik", "sivilizats", "цивилизац", "temuriy", "amir temur",
              "arxeolog", "археолог", "qadimgi", "древн", "o'rta asr", "средневек", "xonlig", "imperiya", "империя", "мерос"],
    "geografiya": ["geograf", "география", "географ", "geography", "materik", "okean", "iqlim", "климат", "relyef",
                   "kartograf", "aholi", "население", "tabiiy resurs", "geolog", "геолог", "turizm", "туризм", "tourism"],
    "biologiya": ["biolog", "биолог", "biology", "botanika", "zoolog", "hujayra", "клетк", "genetika", "генетик", "dnk",
                  "днк", "o'simlik", "растени", "hayvon", "животн", "anatomiya", "анатом", "mikrob", "evolyutsiya", "yurak", "сердц",
                  "qon aylanish", "кровообращ", "inson tanasi", "организм", "organizm", "nerv", "нерв"],
    "kimyo": ["kimyo", "химия", "хими", "chemistry", "molekul", "молекул", "reaksiya", "реакци", "element", "kislota",
              "кислот", "polimer", "organik", "органич", "atom massa"],
    "fizika": ["fizika", "физика", "физик", "physics", "mexanika", "механик", "elektr", "электр", "optika", "оптик",
               "kvant", "квант", "energiya", "энерги", "magnit", "магнит", "termodinamika", "astronom", "астроном", "kosmos"],
    "matematika": ["matemat", "математ", "math", "algebra", "алгебр", "geometriya", "геометр", "funksiya", "функци",
                   "tenglama", "уравнен", "integral", "интеграл", "hosila", "производн", "statistika", "статистик", "ehtimol"],
    "informatika": ["informat", "информат", "kompyuter", "компьютер", "computer", "dastur", "программ", "program", "algoritm",
                    "алгоритм", "sun'iy intellekt", "искусственн", "artificial", " ai", "tarmoq", "сеть", "network", "kiber",
                    "кибер", "web", "веб", "ma'lumotlar bazasi", "база данных", "python", "robot", "raqamli", "цифров", "digital", "it "],
    "iqtisodiyot": ["iqtisod", "экономик", "economic", "moliya", "финанс", "finance", "bank", "банк", "marketing", "маркетинг",
                    "biznes", "бизнес", "business", "buxgalter", "бухгалтер", "soliq", "налог", "menejment", "менеджмент", "savdo", "tadbirkor"],
    "adabiyot": ["adabiyot", "литератур", "literature", "she'r", "стих", "poem", "roman", "ijod", "творчеств", "yozuvchi",
                 "писател", "shoir", "поэт", "navoiy", "навои", "ona tili", "til ", "язык", "language", "lingvist", "лингвист",
                 "grammatika", "граммат", "ingliz tili", "rus tili", "tarjima", "перевод"],
    "huquq": ["huquq", "право", "правов", "law", "legal", "qonun", "закон", "konstitutsiya", "конституц", "jinoyat",
              "уголовн", "sud", "суд ", "fuqarolik", "гражданск", "davlat va huquq"],
    "tibbiyot": ["tibbiyot", "медицин", "medicine", "medical", "kasallik", "болезн", "sog'liq", "здоров", "health", "farmak",
                 "фармак", "jarrohlik", "хирург", "hamshira", "pediatr", "stomatolog", "terapiya", "терапи", "anatomik", "vrach", "врач"],
    "pedagogika": ["pedagog", "педагог", "psixolog", "психолог", "psychology", "ta'lim", "образован", "education", "tarbiya",
                   "воспитан", "o'qituvchi", "учител", "maktabgacha", "дошкольн", "bola", "ребен", "dars", "урок", "metodika", "методик", "tyutor"],
    "sanat": ["san'at", "искусств", "art ", "musiqa", "музык", "music", "rassom", "художн", "dizayn", "дизайн", "design",
              "teatr", "театр", "kino", "кино", "me'morchilik", "архитектур", "architecture", "rangtasvir", "живопис", "madaniyat", "культур"],
    "sport": ["sport", "спорт", "jismoniy", "физическ", "physical", "futbol", "футбол", "olimpiya", "олимпи", "gimnastika",
              "гимнаст", "trener", "тренер", "kurash", "boks", "yengil atletika", "атлетик"],
    "ekologiya": ["ekolog", "эколог", "ecolog", "atrof-muhit", "окружающ", "environment", "tabiat", "природ", "nature",
                  "iqlim o'zgarish", "chiqindi", "отход", "orol", "арал", "suv resurs", "yashil"],
}
NAMES = {"tarix": "Tarix", "geografiya": "Geografiya", "biologiya": "Biologiya", "kimyo": "Kimyo", "fizika": "Fizika",
         "matematika": "Matematika", "informatika": "Informatika", "iqtisodiyot": "Iqtisodiyot", "adabiyot": "Til va adabiyot",
         "huquq": "Huquq", "tibbiyot": "Tibbiyot", "pedagogika": "Pedagogika", "sanat": "San'at", "sport": "Sport",
         "ekologiya": "Ekologiya"}

# yo'nalish: (asosiy rang, ikkinchi rang, oltin/aksent, och fon, serif sarlavha)
PALETTE = {
    "tarix": ("8B5A2B", "C9A24A", "E8C77A", "F7F0E1", True),
    "geografiya": ("1E6FA8", "2EB872", "F2C14E", "EEF6FB", False),
    "biologiya": ("2E9D5B", "8BC34A", "F2C14E", "F1FAF3", False),
    "kimyo": ("7B3FE4", "18B6C9", "F25F8B", "F5F1FE", False),
    "fizika": ("2B59C3", "00C2FF", "FFB020", "EEF3FD", False),
    "matematika": ("3949AB", "E53935", "FFC107", "F3F4FB", False),
    "informatika": ("0A84FF", "00E0A4", "B36BFF", "EEF5FF", False),
    "iqtisodiyot": ("0E7C66", "D4A017", "2F80ED", "EFF8F5", False),
    "adabiyot": ("8E2445", "C08A3E", "E9C46A", "FBF3F1", True),
    "huquq": ("1C3A5E", "B8922E", "E3C27A", "F2F4F8", True),
    "tibbiyot": ("D7263D", "1B998B", "4CC9F0", "FDF2F3", False),
    "pedagogika": ("F28C28", "6A4BC4", "2EC4B6", "FFF7EE", False),
    "sanat": ("D6336C", "7B2CBF", "FFB703", "FFF3F8", False),
    "sport": ("E85D04", "1D3557", "FFBA08", "FFF5EC", False),
    "ekologiya": ("2A9D8F", "8AC926", "FFCA3A", "EFFAF7", False),
}


def detect(*texts) -> str | None:
    t = " " + " ".join(str(x or "") for x in texts).lower() + " "
    t = t.replace("ʻ", "'").replace("‘", "'").replace("’", "'").replace("`", "'")
    best, score = None, 0
    for key, words in SUBJECTS.items():
        sc = sum(t.count(w) for w in words)
        if sc > score:
            best, score = key, sc
    return best


def _h(c):
    return tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))


def _hex(rgb):
    return "".join(f"{max(0, min(255, int(v))):02X}" for v in rgb)


def _mix(a, b, k):
    return tuple(a[i] * (1 - k) + b[i] * k for i in range(3))


def theme(subj: str, tier: str) -> tuple:
    """Deck uchun tema kortej: (nomi, bg, a1, a2, text, muted, card, card_alpha, border, light, font)."""
    c1, c2, gold, light_bg, serif = PALETTE[subj]
    font = "Georgia" if serif else "Arial"
    n = f"{NAMES[subj]} · {tier.capitalize()}"
    if tier == "start":
        return (n, light_bg, c1, c2, "1B1F2A", "5A6070", "FFFFFF", 90, _hex(_mix(_h(c1), (255, 255, 255), .75)), True, font)
    if tier == "pro":
        bg = _hex(_mix(_h(c1), (6, 8, 16), .86))
        a1 = _hex(_mix(_h(c1), (255, 255, 255), .35))
        card = _hex(_mix(_h(c1), (8, 10, 20), .78))
        return (n, bg, a1, _hex(_mix(_h(c2), (255, 255, 255), .25)), "F2F5FA", "B3BCCB", card, 74, a1, False, font)
    bg = _hex(_mix(_h(c1), (4, 4, 8), .92))
    card = _hex(_mix(_h(c1), (6, 6, 12), .84))
    return (n, bg, gold, _hex(_mix(_h(c2), (255, 255, 255), .2)), "F7F2E8", "C4BBA8", card, 80, gold, False, font)


# ------------------------------------------------------------------ chizish yordamchilari
def _font(size, bold=True):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf" if bold else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
              str(Path(__file__).parent / "fonts" / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"))):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


def _serif(size):
    for p in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "/usr/share/fonts/truetype/liberation/LiberationSerif-Bold.ttf",
              str(Path(__file__).parent / "fonts" / "LiberationSans-Bold.ttf")):
        try:
            return ImageFont.truetype(p, size)
        except Exception:
            pass
    return ImageFont.load_default()


class Painter:
    def __init__(self, subj, tier, kind):
        self.subj, self.tier, self.kind = subj, tier, kind
        th = theme(subj, tier)
        self.bg, self.a1, self.a2 = _h(th[1]), _h(th[2]), _h(th[3])
        c1, c2, gold, _, _ = PALETTE[subj]
        self.c1, self.c2, self.gold = _h(c1), _h(c2), _h(gold)
        self.dark = tier != "start"
        self.img = Image.new("RGB", (W, H), self.bg)
        self.ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.ov)
        self.rnd = random.Random(f"{subj}{tier}{kind}")

    # motiv rangi: to'q fonda — yorqin, och fonda — asosiy rang
    def col(self, which=1, a=60):
        c = {1: self.c1, 2: self.c2, 3: self.gold}[which]
        if self.dark:
            c = _mix(c, (255, 255, 255), .25 if which != 3 else 0)
        if self.tier == "premium" and which == 1:
            c = self.gold
        k = {"start": 1.05, "pro": 1.6, "premium": 1.5}[self.tier]
        return tuple(int(v) for v in c) + (int(max(0, min(255, a * k))),)

    def glow(self, cx, cy, r, color, a):
        g = Image.new("L", (W, H), 0)
        ImageDraw.Draw(g).ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
        g = g.filter(ImageFilter.GaussianBlur(r * 0.45))
        self.img.paste(Image.new("RGB", (W, H), tuple(int(v) for v in color)), mask=g.point(lambda v: int(v * a)))

    def base(self):
        if self.dark:
            self.glow(int(W * .85), int(H * .12), 520, self.c1, .55 if self.tier == "pro" else .35)
            self.glow(int(W * .08), int(H * .95), 460, self.c2, .35 if self.tier == "pro" else .22)
            if self.tier == "premium":
                self.glow(int(W * .55), int(H * .5), 380, self.gold, .08)
        else:
            self.glow(int(W * .9), int(H * .05), 520, _mix(self.c1, (255, 255, 255), .55), .55)
            self.glow(int(W * .05), int(H * 1.0), 420, _mix(self.c2, (255, 255, 255), .6), .45)

    # zona: titulda motiv o'ngda katta, kontentda — burchaklarda kichik
    def zone(self):
        if self.kind == "t":
            return (int(W * .62), int(H * .08), int(W * .98), int(H * .92))
        return (int(W * .80), int(H * .02), int(W * .99), int(H * .3))

    def finish(self):
        img = Image.alpha_composite(self.img.convert("RGBA"), self.ov).convert("RGB")
        if self.tier == "premium":  # nozik oltin ramka
            d = ImageDraw.Draw(img)
            g = tuple(int(v) for v in self.gold)
            d.rectangle((28, 28, W - 29, H - 29), outline=g + (0,), width=2)
            for (x, y, sx, sy) in ((28, 28, 1, 1), (W - 29, 28, -1, 1), (28, H - 29, 1, -1), (W - 29, H - 29, -1, -1)):
                d.line((x, y, x + sx * 90, y), fill=g, width=5)
                d.line((x, y, x, y + sy * 90), fill=g, width=5)
        return img

    # ---------------------------------------------------------- motivlar
    def compass(self, cx, cy, R, a=90):
        d, c = self.d, self.col(3 if self.dark else 1, a)
        for r in (R, R * .92, R * .55):
            d.ellipse((cx - r, cy - r, cx + r, cy + r), outline=c, width=3)
        for k in range(32):
            t = k * math.pi / 16
            r1 = R * (.86 if k % 4 else .75)
            d.line((cx + r1 * math.sin(t), cy - r1 * math.cos(t), cx + R * .92 * math.sin(t), cy - R * .92 * math.cos(t)), fill=c, width=2)
        for k in range(8):
            t = k * math.pi / 4
            r = R * (.8 if k % 2 == 0 else .45)
            w = R * .09
            tip = (cx + r * math.sin(t), cy - r * math.cos(t))
            l = (cx + w * math.sin(t - math.pi / 2), cy - w * math.cos(t - math.pi / 2))
            rr = (cx + w * math.sin(t + math.pi / 2), cy - w * math.cos(t + math.pi / 2))
            d.polygon([l, tip, (cx, cy)], fill=c)
            d.polygon([rr, tip, (cx, cy)], outline=c)
        d.text((cx, cy - R * 1.08), "N", font=_serif(int(R * .2)), fill=c, anchor="mb")

    def graticule(self, box, a=35):
        x0, y0, x1, y1 = box
        c = self.col(1, a)
        cx = (x0 + x1) / 2
        for i in range(-6, 7):
            pts = [(cx + i * (x1 - x0) / 13 + ((y - (y0 + y1) / 2) / (y1 - y0)) ** 2 * i * 40, y) for y in range(y0, y1 + 1, 20)]
            self.d.line(pts, fill=c, width=2)
        for j in range(0, 9):
            yy = y0 + j * (y1 - y0) / 8
            pts = [(x, yy + ((x - cx) / (x1 - x0)) ** 2 * 70) for x in range(x0, x1 + 1, 20)]
            self.d.line(pts, fill=c, width=2)

    def contours(self, cx, cy, n=14, step=34, a=40, sx=1.0, sy=.75):
        for k in range(1, n):
            pts = []
            for deg in range(0, 361, 6):
                t = math.radians(deg)
                r = k * step * (1 + .16 * math.sin(3 * t + k * .4) + .07 * math.cos(5 * t))
                pts.append((cx + r * math.cos(t) * sx, cy + r * math.sin(t) * sy))
            self.d.line(pts, fill=self.col(1 if k % 3 else 2, a), width=2)

    def globe(self, cx, cy, R, a=80):
        c = self.col(1, a)
        self.d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=c, width=4)
        for k in range(1, 6):
            rx = R * math.cos(k * math.pi / 12)
            self.d.ellipse((cx - rx, cy - R, cx + rx, cy + R), outline=self.col(1, a * .6), width=2)
        for k in range(-3, 4):
            y = cy + R * k / 4
            hw = math.sqrt(max(R * R - (y - cy) ** 2, 0))
            self.d.line((cx - hw, y, cx + hw, y), fill=self.col(1, a * .6), width=2)
        self.d.arc((cx - R * 1.25, cy - R * .35, cx + R * 1.25, cy + R * .35), 190, 350, fill=self.col(3, a), width=5)

    def leaf(self, cx, cy, L, ang, a=80, which=1):
        pts = []
        for i in range(41):
            t = i / 40
            w = math.sin(t * math.pi) * L * .32
            pts.append((t * L, -w))
        for i in range(40, -1, -1):
            t = i / 40
            w = math.sin(t * math.pi) * L * .32
            pts.append((t * L, w))
        ca, sa = math.cos(ang), math.sin(ang)
        P = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]
        self.d.polygon(P, fill=self.col(which, a * .45), outline=self.col(which, a))
        self.d.line((cx, cy, cx + L * ca, cy + L * sa), fill=self.col(which, a), width=3)
        for k in range(1, 6):
            t = k / 6
            bx, by = cx + L * t * ca, cy + L * t * sa
            for sgn in (1, -1):
                ex = bx + L * .14 * math.cos(ang + sgn * .9)
                ey = by + L * .14 * math.sin(ang + sgn * .9)
                self.d.line((bx, by, ex, ey), fill=self.col(which, a * .8), width=2)

    def dna(self, x0, y0, h, a=90):
        for i in range(0, h, 6):
            t = i / 60
            xa = x0 + 70 * math.sin(t)
            xb = x0 + 70 * math.sin(t + math.pi)
            self.d.ellipse((xa - 4, y0 + i - 4, xa + 4, y0 + i + 4), fill=self.col(1, a))
            self.d.ellipse((xb - 4, y0 + i - 4, xb + 4, y0 + i + 4), fill=self.col(2, a))
            if i % 36 == 0:
                self.d.line((xa, y0 + i, xb, y0 + i), fill=self.col(3, a * .7), width=3)

    def hexmol(self, cx, cy, r, a=80, depth=0):
        pts = [(cx + r * math.cos(math.pi / 3 * k + math.pi / 6), cy + r * math.sin(math.pi / 3 * k + math.pi / 6)) for k in range(6)]
        self.d.polygon(pts, outline=self.col(1, a))
        self.d.line(pts + [pts[0]], fill=self.col(1, a), width=4)
        for k, (x, y) in enumerate(pts):
            self.d.ellipse((x - 9, y - 9, x + 9, y + 9), fill=self.col(2 if k % 2 else 3, a + 30))
        return pts

    def molecules(self, box, a=80):
        x0, y0, x1, y1 = box
        r = min(x1 - x0, y1 - y0) / 6
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        p1 = self.hexmol(cx - r * .9, cy, r, a)
        p2 = self.hexmol(cx + r * .9 * 1.0, cy - r * 1.5, r, a)
        self.d.line((p1[5], p2[2]), fill=self.col(1, a), width=4)
        for (x, y) in (p1[2], p1[3], p2[0]):
            ex, ey = x + (x - cx) * .5, y + (y - cy) * .35
            self.d.line((x, y, ex, ey), fill=self.col(1, a), width=3)
            self.d.ellipse((ex - 16, ey - 16, ex + 16, ey + 16), fill=self.col(2, a + 20))

    def atom(self, cx, cy, R, a=90):
        for k in range(3):
            ang = k * math.pi / 3
            pts = []
            for deg in range(0, 361, 4):
                t = math.radians(deg)
                x, y = R * math.cos(t), R * .36 * math.sin(t)
                pts.append((cx + x * math.cos(ang) - y * math.sin(ang), cy + x * math.sin(ang) + y * math.cos(ang)))
            self.d.line(pts, fill=self.col(1, a), width=4)
            t = 0.6 + k
            x, y = R * math.cos(t), R * .36 * math.sin(t)
            ex, ey = cx + x * math.cos(ang) - y * math.sin(ang), cy + x * math.sin(ang) + y * math.cos(ang)
            self.d.ellipse((ex - 12, ey - 12, ex + 12, ey + 12), fill=self.col(2, a + 40))
        self.d.ellipse((cx - 26, cy - 26, cx + 26, cy + 26), fill=self.col(3, a + 60))

    def waves(self, y, a=60):
        for k in range(4):
            pts = [(x, y + k * 26 + 40 * math.sin(x / 120 + k * .7)) for x in range(0, W + 1, 12)]
            self.d.line(pts, fill=self.col(1 if k % 2 else 2, a * (1 - k * .15)), width=3)

    def symbols(self, box, chars, a=70, size=(60, 140)):
        x0, y0, x1, y1 = box
        for ch in chars:
            s = self.rnd.randint(*size)
            x, y = self.rnd.randint(x0, max(x0 + 1, x1 - s)), self.rnd.randint(y0, max(y0 + 1, y1 - s))
            self.d.text((x, y), ch, font=_serif(s), fill=self.col(self.rnd.choice((1, 2, 3)), a))

    def grid(self, step=48, a=18):
        c = self.col(1, a)
        for x in range(0, W, step):
            self.d.line((x, 0, x, H), fill=c, width=1)
        for y in range(0, H, step):
            self.d.line((0, y, W, y), fill=c, width=1)

    def circuit(self, box, a=80):
        x0, y0, x1, y1 = box
        for _ in range(14):
            x, y = self.rnd.randint(x0, x1), self.rnd.randint(y0, y1)
            pts = [(x, y)]
            for _ in range(4):
                if self.rnd.random() < .5:
                    x += self.rnd.choice((-1, 1)) * self.rnd.randint(40, 160)
                else:
                    y += self.rnd.choice((-1, 1)) * self.rnd.randint(40, 120)
                pts.append((x, y))
            c = self.col(self.rnd.choice((1, 2)), a)
            self.d.line(pts, fill=c, width=3)
            for (px, py) in (pts[0], pts[-1]):
                self.d.ellipse((px - 8, py - 8, px + 8, py + 8), outline=c, width=3)

    def bars(self, box, a=80):
        x0, y0, x1, y1 = box
        n = 6
        bw = (x1 - x0) / (n * 1.6)
        vals = [.35, .5, .42, .65, .78, .95]
        pts = []
        for i, v in enumerate(vals):
            bx = x0 + i * bw * 1.6
            top = y1 - v * (y1 - y0) * .85
            self.d.rounded_rectangle((bx, top, bx + bw, y1), 10, fill=self.col(1 if i < n - 1 else 3, a * (.5 + .1 * i)))
            pts.append((bx + bw / 2, top - 30))
        self.d.line(pts, fill=self.col(2, a + 40), width=6)
        for (px, py) in pts:
            self.d.ellipse((px - 10, py - 10, px + 10, py + 10), fill=self.col(2, a + 60))
        ax, ay = pts[-1]
        self.d.polygon([(ax + 10, ay - 40), (ax + 40, ay + 5), (ax - 15, ay + 5)], fill=self.col(2, a + 60))

    def book(self, cx, cy, w, a=80):
        h = w * .6
        c = self.col(1, a)
        self.d.polygon([(cx, cy), (cx - w / 2, cy - h * .12), (cx - w / 2, cy + h * .9), (cx, cy + h)], outline=c, fill=self.col(1, a * .25))
        self.d.polygon([(cx, cy), (cx + w / 2, cy - h * .12), (cx + w / 2, cy + h * .9), (cx, cy + h)], outline=c, fill=self.col(1, a * .25))
        self.d.line((cx, cy, cx, cy + h), fill=c, width=4)
        for k in range(1, 6):
            yy = cy + h * k / 7
            self.d.line((cx - w * .42, yy, cx - w * .06, yy + h * .02), fill=self.col(2, a * .7), width=3)
            self.d.line((cx + w * .06, yy + h * .02, cx + w * .42, yy), fill=self.col(2, a * .7), width=3)
        # pero
        self.d.line((cx + w * .35, cy - h * .9, cx + w * .05, cy - h * .05), fill=self.col(3, a + 30), width=6)
        self.leaf(cx + w * .35, cy - h * .9, w * .35, math.radians(125), a, 3)

    def scales(self, cx, cy, R, a=90):
        c = self.col(3 if self.dark else 1, a)
        self.d.line((cx, cy - R, cx, cy + R * .9), fill=c, width=8)
        self.d.rounded_rectangle((cx - R * .4, cy + R * .85, cx + R * .4, cy + R * .97), 8, fill=c)
        self.d.line((cx - R, cy - R * .7, cx + R, cy - R * .7), fill=c, width=7)
        self.d.ellipse((cx - 18, cy - R - 18, cx + 18, cy - R + 18), fill=c)
        for sx in (-1, 1):
            px = cx + sx * R
            self.d.line((px, cy - R * .7, px - R * .3, cy), fill=c, width=3)
            self.d.line((px, cy - R * .7, px + R * .3, cy), fill=c, width=3)
            self.d.chord((px - R * .38, cy - R * .2, px + R * .38, cy + R * .25), 0, 180, outline=c, fill=self.col(1, a * .3), width=4)

    def columns(self, x0, y1, n=4, w=60, h=420, a=60):
        c = self.col(1, a)
        for i in range(n):
            x = x0 + i * w * 2.1
            self.d.rectangle((x, y1 - h, x + w, y1), outline=c, width=3)
            for k in range(1, 4):
                self.d.line((x + w * k / 4, y1 - h + 20, x + w * k / 4, y1 - 20), fill=self.col(1, a * .6), width=2)
            self.d.rectangle((x - 12, y1 - h - 24, x + w + 12, y1 - h), fill=c)
            self.d.rectangle((x - 12, y1, x + w + 12, y1 + 20), fill=c)
        self.d.polygon([(x0 - 40, y1 - h - 24), (x0 + (n - 1) * w * 2.1 + w + 40, y1 - h - 24),
                        (x0 + ((n - 1) * w * 2.1 + w) / 2, y1 - h - 150)], outline=c, fill=self.col(1, a * .3))

    def ecg(self, y, a=110):
        pts, x = [], 0
        while x < W:
            pts += [(x, y), (x + 60, y), (x + 80, y - 30), (x + 100, y + 20), (x + 120, y - 160), (x + 140, y + 90), (x + 160, y), (x + 260, y)]
            x += 260
        self.d.line(pts, fill=self.col(1, a), width=5, joint="curve")

    def cross(self, cx, cy, s, a=80):
        c = self.col(1, a)
        self.d.rounded_rectangle((cx - s * .18, cy - s / 2, cx + s * .18, cy + s / 2), 14, fill=c)
        self.d.rounded_rectangle((cx - s / 2, cy - s * .18, cx + s / 2, cy + s * .18), 14, fill=c)

    def bulb(self, cx, cy, R, a=90):
        c = self.col(3 if self.dark else 1, a)
        self.d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=c, width=6)
        self.d.rectangle((cx - R * .4, cy + R * .9, cx + R * .4, cy + R * 1.35), outline=c, width=5)
        for k in range(3):
            yy = cy + R * (1.0 + k * .13)
            self.d.line((cx - R * .4, yy, cx + R * .4, yy), fill=c, width=3)
        self.d.line((cx - R * .3, cy + R * .2, cx, cy - R * .25, cx + R * .3, cy + R * .2), fill=self.col(2, a), width=4)
        for k in range(9):
            t = math.radians(-160 + k * 17.5)
            self.d.line((cx + R * 1.25 * math.cos(t), cy + R * 1.25 * math.sin(t), cx + R * 1.55 * math.cos(t), cy + R * 1.55 * math.sin(t)),
                        fill=self.col(2, a), width=5)

    def notes(self, box, a=80):
        x0, y0, x1, y1 = box
        for k in range(5):
            yy = y0 + k * 30
            self.d.line((x0, yy, x1, yy + 40 * math.sin(k)), fill=self.col(1, a * .6), width=2)
        for i in range(5):
            x = x0 + 60 + i * (x1 - x0 - 120) / 5
            y = y0 + self.rnd.randint(10, 110)
            self.d.ellipse((x - 22, y - 15, x + 22, y + 15), fill=self.col(2 if i % 2 else 1, a + 30))
            self.d.line((x + 20, y, x + 20, y - 110), fill=self.col(2 if i % 2 else 1, a + 30), width=5)

    def brush(self, a=70):
        for k in range(3):
            y = self.rnd.randint(int(H * .1), int(H * .9))
            pts = [(x, y + 60 * math.sin(x / 200 + k)) for x in range(int(W * .55), W, 10)]
            self.d.line(pts, fill=self.col(k % 3 + 1, a), width=40 - k * 10, joint="curve")

    def track(self, a=60):
        for k in range(6):
            r = 420 + k * 46
            self.d.arc((W - r * 1.1, H * .55 - r * .6, W + r * 1.1, H * .55 + r * .6), 100, 260, fill=self.col(1 if k % 2 else 2, a), width=6)

    def ball(self, cx, cy, R, a=90):
        c = self.col(1, a)
        self.d.ellipse((cx - R, cy - R, cx + R, cy + R), outline=c, width=6)
        self.d.arc((cx - R * 1.6, cy - R * .5, cx + R * .4, cy + R * 1.5), 280, 20, fill=c, width=5)
        self.d.arc((cx - R * .4, cy - R * 1.5, cx + R * 1.6, cy + R * .5), 100, 200, fill=c, width=5)

    # ---------------------------------------------------------- yo'nalishlar
    def paint(self):
        self.base()
        T = self.kind == "t"
        z = self.zone()
        cx, cy = (z[0] + z[2]) / 2, (z[1] + z[3]) / 2
        R = (z[2] - z[0]) * (.36 if T else .42)
        s = self.subj
        if s == "tarix":
            if T:
                self.graticule((int(W * .5), 0, W, H), 22)
                self.compass(cx, cy + 40, R)
                self.columns(int(W * .05), int(H * .97), 5, 34, 230, 28)
            else:
                self.compass(W - 150, 150, 105, 70)
                self.graticule((0, int(H * .75), int(W * .35), H), 18)
        elif s == "geografiya":
            self.contours(int(W * (.85 if T else .95)), int(H * (.5 if T else .1)), 16 if T else 9, 34, 34)
            if T:
                self.globe(cx, cy, R * .95)
            else:
                self.globe(W - 160, 160, 95, 70)
        elif s == "biologiya":
            if T:
                for k in range(7):
                    self.leaf(cx - 120 + self.rnd.randint(-160, 160), cy + self.rnd.randint(-260, 260), self.rnd.randint(150, 280),
                              math.radians(self.rnd.randint(0, 360)), 70, 1 + k % 2)
                self.dna(int(W * .58), int(H * .05), int(H * .9), 70)
            else:
                self.leaf(W - 320, 110, 220, math.radians(20), 60, 1)
                self.leaf(W - 210, 60, 170, math.radians(80), 60, 2)
                self.dna(80, int(H * .7), int(H * .3), 50)
        elif s == "kimyo":
            if T:
                self.molecules(z, 85)
                self.symbols((int(W * .6), int(H * .05), W - 40, int(H * .3)), ["H₂O", "CO₂", "NaCl"], 55, (50, 80))
            else:
                self.molecules((W - 420, 0, W - 20, 330), 60)
        elif s == "fizika":
            if T:
                self.atom(cx, cy, R * 1.05, 90)
                self.waves(int(H * .86), 50)
            else:
                self.atom(W - 170, 160, 130, 70)
                self.waves(int(H * .93), 30)
        elif s == "matematika":
            self.grid(48, 16 if not self.dark else 22)
            if T:
                self.symbols(z, ["π", "∑", "√x", "∫", "∞", "x²", "Δ", "f(x)"], 75, (70, 160))
                self.d.ellipse((cx - R * .7, cy - R * .7, cx + R * .7, cy + R * .7), outline=self.col(2, 90), width=5)
                self.d.polygon([(cx, cy - R * .7), (cx + R * .6, cy + R * .35), (cx - R * .6, cy + R * .35)], outline=self.col(1, 90))
            else:
                self.symbols((W - 380, 20, W - 20, 300), ["π", "∑", "√", "∞"], 60, (60, 110))
        elif s == "informatika":
            if T:
                self.circuit((int(W * .58), int(H * .05), W - 30, H - 40), 85)
                self.symbols(z, ["</>", "{ }", "01", "AI"], 70, (70, 130))
            else:
                self.circuit((W - 520, 10, W - 20, 330), 55)
                self.circuit((10, H - 220, 420, H - 10), 40)
        elif s == "iqtisodiyot":
            if T:
                self.bars((int(W * .62), int(H * .25), int(W * .95), int(H * .85)), 80)
                self.symbols((int(W * .6), int(H * .05), W - 40, int(H * .25)), ["$", "%", "€"], 60, (70, 120))
            else:
                self.bars((W - 400, 40, W - 40, 300), 55)
        elif s == "adabiyot":
            if T:
                self.book(cx, cy - 40, R * 1.5, 85)
                self.symbols((int(W * .6), int(H * .7), W - 40, H - 40), ["A", "Б", "“ ”", "Ж"], 45, (60, 110))
            else:
                self.book(W - 230, 110, 260, 60)
        elif s == "huquq":
            if T:
                self.scales(cx, cy, R * .85, 95)
                self.columns(int(W * .05), int(H * .97), 5, 34, 230, 26)
            else:
                self.scales(W - 190, 170, 110, 70)
        elif s == "tibbiyot":
            if T:
                self.ecg(int(H * .9), 120)
                self.cross(cx + 120, int(H * .25), 220, 90)
            else:
                self.ecg(int(H * .95), 50)
                self.cross(W - 150, 140, 140, 60)
        elif s == "pedagogika":
            if T:
                self.bulb(cx, cy - 40, R * .55, 95)
                self.symbols((int(W * .6), int(H * .65), W - 40, H - 40), ["A", "B", "C", "1", "2", "3"], 55, (60, 110))
            else:
                self.bulb(W - 170, 150, 80, 70)
        elif s == "sanat":
            self.brush(55 if T else 35)
            if T:
                self.notes((int(W * .6), int(H * .2), W - 60, int(H * .45)), 85)
            else:
                self.notes((W - 520, 60, W - 30, 230), 55)
        elif s == "sport":
            self.track(55 if T else 30)
            if T:
                self.ball(cx, cy - 60, R * .45, 95)
            else:
                self.ball(W - 160, 150, 85, 70)
        elif s == "ekologiya":
            if T:
                self.globe(cx, cy, R * .8, 80)
                for k in range(4):
                    self.leaf(cx - R * .2 + k * 40, cy - R * .9, 200, math.radians(-60 - k * 30), 75, 1 + k % 2)
            else:
                self.leaf(W - 300, 120, 220, math.radians(15), 60, 1)
                self.globe(W - 140, 200, 80, 60)
        return self.finish()


def background(subj: str, tier: str, kind: str) -> Path:
    """Fon rasmi yo'li (keshdan yoki yangidan chizib). kind: 't' (titul) yoki 'c' (kontent)."""
    CACHE.mkdir(parents=True, exist_ok=True)
    p = CACHE / f"{VERSION}_{subj}_{tier}_{kind}.jpg"
    if not p.exists():
        img = Painter(subj, tier, kind).paint()
        tmp = p.with_suffix(".tmp.jpg")
        img.save(tmp, "JPEG", quality=90)
        os.replace(tmp, p)
    return p
