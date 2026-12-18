"""📝 Oddiy paket dizayni — talaba PowerPoint'da o'zi qilgandek: chiziqli lenta (ribbon) bezagi,
chap to'lqinli panel, yumaloq qutilar va strelkalar. 7 xil rang: qora, oq, yashil, ko'k, binafsha, sariq, qizil."""
import functools
import io
import math
import re
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

BASE = Path(__file__).resolve().parent
CACHE = Path("/tmp/plain_bg")
VERSION = "v1"


def _h(x):
    return tuple(int(x[i:i + 2], 16) for i in (0, 2, 4))


# kalit: (nomi uz/ru/en, fon, sarlavha, urg'u, matn, quti, quti2, strelka, lenta, panel ranglari (och→to'q))
PALETTES = {
    "yashil":   (("Yashil", "Зелёный", "Green"),    "F1F4F1", "165C38", "0F7A45", "1E2A22", "D6E6D9", "C6DACB", "BFD8C4", "185C3A",
                 ["CDE2D2", "78AA87", "286E48", "12462D"]),
    "kok":      (("Ko'k", "Синий", "Blue"),         "F1F4F9", "1C3F7A", "2A62B8", "1B2333", "D8E3F3", "C7D6EE", "BCCFEA", "1F4A8C",
                 ["D3E0F3", "7FA1D6", "2F5CA3", "16336B"]),
    "binafsha": (("Binafsha", "Фиолетовый", "Purple"), "F6F3FA", "4B2580", "7A44C2", "251B33", "E5DAF3", "D8C8EE", "D2C0EC", "53298F",
                 ["E2D6F2", "A98AD8", "6A3CAE", "3A1C66"]),
    "qizil":    (("Qizil", "Красный", "Red"),       "FBF3F2", "8E1B1B", "C0392B", "2E1A1A", "F3D8D5", "EDC6C2", "EBC0BB", "9A2020",
                 ["F2D3CF", "DC8C83", "B23A30", "701414"]),
    "sariq":    (("Sariq", "Жёлтый", "Yellow"),     "FCF8EC", "7A5A00", "A67C00", "2E2610", "F6E8BE", "F1DDA3", "F0DC9C", "C08F00",
                 ["F7E7B3", "EDC85A", "C99A06", "8A6400"]),
    "oq":       (("Oq", "Белый", "White"),          "FFFFFF", "262626", "5A5A5A", "222222", "EDEDED", "E2E2E2", "DADADA", "6E6E6E",
                 ["F0F0F0", "C4C4C4", "8A8A8A", "4A4A4A"]),
    "qora":     (("Qora", "Чёрный", "Black"),       "151515", "FFFFFF", "C9C9C9", "EDEDED", "2A2A2A", "333333", "3A3A3A", "D0D0D0",
                 ["3A3A3A", "5A5A5A", "8A8A8A", "BDBDBD"]),
}
ORDER = ["yashil", "kok", "binafsha", "qizil", "sariq", "oq", "qora"]
EMOJI = {"yashil": "🟢", "kok": "🔵", "binafsha": "🟣", "qizil": "🔴", "sariq": "🟡", "oq": "⚪️", "qora": "⚫️"}
_ALIASES = {
    "yashil": ["yashil", "зел", "green", "яшил"], "kok": ["ko'k", "kok", "ko‘k", "син", "голуб", "blue", "кўк", "кок"],
    "binafsha": ["binafsha", "фиол", "purple", "violet", "бинафша"], "qizil": ["qizil", "красн", "red", "қизил", "кизил"],
    "sariq": ["sariq", "жёлт", "желт", "yellow", "сариқ", "сарик", "oltin", "gold"], "oq": ["oq", "бел", "white", "оқ"],
    "qora": ["qora", "чёрн", "черн", "black", "қора", "кора"],
}


def label(key: str, lang: str = "uz") -> str:
    i = {"ru": 1, "en": 2}.get(lang, 0)
    return f"{EMOJI[key]} {PALETTES[key][0][i]}"


def find(text: str):
    """Matndan rang nomini topadi (topilmasa None)."""
    t = (text or "").lower()
    for k in ORDER:
        for a in _ALIASES[k]:
            end = r"(?![a-zа-яёўқғҳ'‘])" if len(a) <= 3 else ""
            if re.search(r"(^|[^a-zа-яёўқғҳ'‘])" + re.escape(a) + end, t):
                return k
    return None


def detect(text: str, seed: int = 0) -> str:
    return find(text) or ORDER[seed % len(ORDER)]


# ------------------------------------------------------------------ bezak rasmlari (bir marta chiziladi, keshlanadi)
def _ribbon(path, W, H, fn, n, col, dark):
    ss = 2
    im = Image.new("RGBA", (W * ss, H * ss), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    for k in range(n):
        t = k / (n - 1)
        pts = [fn(u / 200, t) for u in range(201)]
        pts = [(x * W * ss, y * H * ss) for x, y in pts]
        a = int((90 if dark else 110) + 120 * math.sin(t * math.pi))
        d.line(pts, fill=col + (a,), width=3 * ss // 2 + 1, joint="curve")
    im.resize((W, H), Image.LANCZOS).save(path)


def _big(u, t):
    x = 0.15 + 0.85 * u
    tw = math.sin(u * math.pi * 1.6 + 0.4)
    y = 0.05 + 0.85 * u ** 1.1 + (t - 0.5) * 0.42 * tw + 0.08 * math.sin(u * 6 + t * 2)
    return (x - 0.25 * math.sin(u * 3.2) * (1 - u), y)


def _small(u, t):
    tw = math.cos(u * math.pi * 1.3)
    return (u, 0.55 - 0.35 * math.sin(u * math.pi) + (t - 0.5) * 0.5 * tw)


def assets(key: str) -> dict:
    CACHE.mkdir(parents=True, exist_ok=True)
    pal = PALETTES[key]
    dark = key == "qora"
    out = {k: CACHE / f"{VERSION}_{key}_{k}.png" for k in ("tr", "bl", "panel")}
    if not out["tr"].exists():
        _ribbon(out["tr"], 1100, 1300, _big, 52, _h(pal[8]), dark)
    if not out["bl"].exists():
        _ribbon(out["bl"], 800, 800, _small, 40, _h(pal[8]), dark)
    if not out["panel"].exists():
        W, H = 500, 1125
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        for i, (c, off) in enumerate(zip(pal[9], (0.95, 0.78, 0.62, 0.48))):
            pts = [(0, 0)] + [(W * off + 40 * math.sin(y / 140 + i), y) for y in range(0, H + 1, 8)] + [(0, H)]
            d.polygon(pts, fill=_h(c) + (255,))
        for i in range(6):
            pts = [(W * (0.5 + 0.07 * i) + 30 * math.sin(y / 160 + i * 0.6), y) for y in range(0, H + 1, 8)]
            d.line(pts, fill=(255, 255, 255, 90), width=2)
        im.save(out["panel"])
    return out


# ------------------------------------------------------------------ PPTX
class RibbonDeck:
    """Oddiy paket: 13.33×7.5 dyuym, Arial, lenta bezagi. Har slayd turi navbatma-navbat (ro'yxat / qutilar / strelka)."""

    def __init__(self, lang: str, color: str = "yashil"):
        self.lang = lang
        self.key = color if color in PALETTES else "yashil"
        pal = PALETTES[self.key]
        R = lambda x: RGBColor.from_string(x)
        self.BG, self.TITLE, self.ACC, self.TEXT, self.BOX, self.BOX2, self.ARROW = map(R, pal[1:8])
        self.img = assets(self.key)
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(13.333), Inches(7.5)
        self.blank = self.p.slide_layouts[6]
        self.n = 0
        self.num = 0

    # --- yordamchilar
    def slide(self, deco="a", numbered=False, tr=True, bl=True):
        self.n += 1
        s = self.p.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = self.BG
        if tr:
            if deco == "a":
                s.shapes.add_picture(str(self.img["tr"]), Inches(8.07), Inches(-0.67), Inches(7.8), Inches(9.07))
            else:
                s.shapes.add_picture(str(self.img["tr"]), Inches(8.93), Inches(-1.53), Inches(6.87), Inches(7.93))
        if bl:
            s.shapes.add_picture(str(self.img["bl"]), Inches(-0.65), Inches(5.2), Inches(5.13), Inches(5.13))
        for sh in s.shapes:
            sh.name = "!!fon"
        if numbered:
            self.num += 1
            ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, 0, Inches(0.73), Inches(7.13), Inches(0.73))
            ln.line.color.rgb = self.TEXT
            ln.line.width = Pt(1.25)
            self.tx(s, 7.4, 0.28, 0.9, 0.6, f"{self.num:02d}", 20, self.TEXT, True)
        return s

    def tx(self, s, x, y, w, h, lines, size, color=None, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP,
           bullets=False, space=6, minsize=12, fit=True):
        tb = s.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
        tf = tb.text_frame
        tf.word_wrap = True
        tf.vertical_anchor = anchor
        items = [lines] if isinstance(lines, (str, tuple)) else list(lines)
        if fit:  # matn ko'p bo'lsa shrift kichrayadi
            total = sum(len(it[0] + it[1]) if isinstance(it, tuple) else len(str(it)) for it in items) + 4 * len(items)
            while size > minsize and total * (size / 72 * 0.52) * (size / 72 * 1.38) * 1.12 + len(items) * space / 72 * 0.6 > w * h * 0.86:
                size -= 1
        for i, it in enumerate(items):
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            par.alignment = align
            par.space_after = Pt(space)
            runs = [(it[0], self.ACC, True), (it[1], color or self.TEXT, bold)] if isinstance(it, tuple) else [(str(it), color or self.TEXT, bold)]
            if bullets:
                runs = [("•  ", color or self.TEXT, bold)] + runs
            for t, c, b in runs:
                if not t:
                    continue
                r = par.add_run()
                r.text = t
                f = r.font
                f.size, f.name, f.bold = Pt(size), "Arial", b
                f.color.rgb = c
        return tb

    def box(self, s, x, y, w, h, fill=None):
        b = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, Inches(x), Inches(y), Inches(w), Inches(h))
        b.adjustments[0] = 0.06
        b.fill.solid()
        b.fill.fore_color.rgb = fill or self.BOX
        b.line.fill.background()
        b.shadow.inherit = False
        return b

    def arrow(self, s, x, y, w=1.8, h=1.2):
        a = s.shapes.add_shape(MSO_SHAPE.DOWN_ARROW, Inches(x), Inches(y), Inches(w), Inches(h))
        a.fill.solid()
        a.fill.fore_color.rgb = self.ARROW
        a.line.fill.background()
        a.shadow.inherit = False

    @staticmethod
    def items(points):
        out = []
        for p in points or []:
            if isinstance(p, dict):
                h, t = str(p.get("h") or "").strip(), str(p.get("t") or "").strip()
                out.append((h + (" — " if h and t else ""), t) if h else t)
            elif p:
                out.append(str(p))
        return out

    # --- slayd turlari
    def l_list(self, title, its):
        heavy = sum(len(t if isinstance(t, str) else t[0] + t[1]) for t in its) > 230 or len(its) > 4
        s = self.slide("a", True, bl=not heavy)
        self.tx(s, 0.55, 0.95, 7.6, 1.0, title.upper(), 30, self.TITLE, True, minsize=20)
        self.tx(s, 0.7, 2.0, 8.6, 5.0, its, 26, bullets=True, space=12)

    def l_boxes(self, title, its):
        s = self.slide("b", False, bl=False)
        self.tx(s, 0.6, 0.35, 8.6, 0.95, title.upper(), 30, self.TITLE, True, minsize=20)
        n = len(its)
        top, gap = 1.45, 0.18
        hh = (7.5 - top - 0.35 - gap * (n - 1)) / n
        for i, it in enumerate(its):
            y = top + i * (hh + gap)
            self.box(s, 0.6, y, 9.6, hh, self.BOX2 if i % 2 == 0 else self.BOX)
            self.tx(s, 0.85, y + 0.1, 9.1, hh - 0.2, [it], 24, anchor=MSO_ANCHOR.MIDDLE, space=0)

    def l_arrow(self, title, its):
        s = self.slide("a", False, bl=False)
        self.tx(s, 0.6, 0.25, 9.8, 1.25, title.upper(), 32, self.TITLE, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, minsize=20)
        self.arrow(s, 4.6, 1.6)
        self.box(s, 1.8, 3.0, 7.4, 3.9)
        self.tx(s, 2.15, 3.2, 6.8, 3.5, [f"{i}. {t if isinstance(t, str) else t[0] + t[1]}" for i, t in enumerate(its, 1)],
                28, space=8, anchor=MSO_ANCHOR.MIDDLE)

    def l_image(self, title, its, img):
        s = self.slide("a", True, tr=False)
        self.tx(s, 0.55, 0.95, 12.0, 1.0, title.upper(), 30, self.TITLE, True, minsize=20)
        self.tx(s, 0.7, 2.0, 6.6, 5.0, its, 24, bullets=True, space=10)
        try:
            pic = s.shapes.add_picture(io.BytesIO(img), Inches(7.6), Inches(2.0))
            r = min(Inches(5.2) / pic.width, Inches(4.9) / pic.height)
            pic.width, pic.height = int(pic.width * r), int(pic.height * r)
            pic.left = Inches(7.6) + (Inches(5.2) - pic.width) // 2
        except Exception:
            pass

    def build(self, d, images) -> bytes:
        tr = {"uz": ("REJA:", "XULOSA", "tomonidan tayyorlandi", "Qabul qildi", "E'TIBORINGIZ UCHUN RAHMAT!"),
              "ru": ("ПЛАН:", "ЗАКЛЮЧЕНИЕ", "Выполнил(а):", "Проверил(а)", "СПАСИБО ЗА ВНИМАНИЕ!"),
              "en": ("OUTLINE:", "CONCLUSION", "Prepared by:", "Checked by", "THANK YOU FOR YOUR ATTENTION!"), "ky": ("ПЛАН:", "КОРУТУНДУ", "Аткарган:", "Текшерген", "КӨҢҮЛ БУРГАНЫҢЫЗДАРГА РАХМАТ!"),
              "kk": ("ЖОСПАР:", "ҚОРЫТЫНДЫ", "Орындаған:", "Тексерген", "НАЗАРЛАРЫҢЫЗҒА РАХМЕТ!"),
              "tg": ("НАҚША:", "ХУЛОСА", "Иҷро кард:", "Санҷид", "ТАШАККУР БАРОИ ДИҚҚАТАТОН!")}[self.lang if self.lang in ("uz", "ru", "en", "ky", "kk", "tg") else "uz"]
        cv = d.get("cover") or {}
        # 1. Titul
        s = self.slide(tr=False, bl=False)
        s.shapes.add_picture(str(self.img["panel"]), 0, 0, Inches(2.93), Inches(7.5))
        s.shapes.add_picture(str(self.img["tr"]), Inches(8.47), Inches(-0.33), Inches(7.6), Inches(8.8))
        for sh in s.shapes:
            sh.name = "!!fon"
        if cv.get("university"):
            self.tx(s, 3.0, 0.45, 7.6, 0.8, cv["university"], 18, self.TEXT, False, PP_ALIGN.CENTER)
        self.tx(s, 1.07, 1.75, 10.5, 2.3, (d.get("title") or "").upper(), 46, self.TITLE, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, minsize=26)
        ln = s.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(4.67), Inches(4.2), Inches(8.0), Inches(4.2))
        ln.line.color.rgb = self.ACC
        ln.line.width = Pt(2.5)
        if d.get("subtitle"):
            self.tx(s, 3.0, 4.35, 7.6, 0.9, d["subtitle"], 18, self.TEXT, False, PP_ALIGN.CENTER)
        who = ", ".join(x for x in (cv.get("group"), cv.get("author")) if x)
        if who:
            line = f"{who} {tr[2]}." if self.lang == "uz" else f"{tr[2]} {who}"
            self.tx(s, 2.4, 5.6, 8.2, 0.9, line, 20, self.TEXT, False, PP_ALIGN.CENTER)
        if cv.get("teacher"):
            self.tx(s, 2.4, 6.5, 8.2, 0.5, f"{tr[3]}: {cv['teacher']}", 18, self.TEXT, False, PP_ALIGN.CENTER)
        # 2. Reja
        if d.get("plan"):
            s = self.slide("a", True)
            self.tx(s, 2.87, 1.15, 3.0, 0.8, tr[0], 32, self.TITLE, True, fit=False)
            self.tx(s, 1.2, 2.2, 8.6, 4.9, [f"{i}. {p}" for i, p in enumerate(d["plan"], 1)], 28, space=10)
        # 3. Kontent — turlar navbatma-navbat
        imgs = list(images or [])
        for k, sl in enumerate(d.get("slides") or []):
            title = sl.get("title") or ""
            its = self.items(sl.get("points"))
            st = sl.get("stat") or {}
            if st.get("value"):
                its.append((f"{st.get('value')} — ", f"{st.get('label') or ''} {st.get('text') or ''}".strip()))
            if not its:
                its = [""]
            img = imgs.pop(0) if imgs and k % 2 == 0 else None
            short = all(len(t if isinstance(t, str) else t[0] + t[1]) <= 55 for t in its) and len(its) <= 5
            kind = k % 3
            if img:
                self.l_image(title, its, img)
            elif kind == 2 and short:
                self.l_arrow(title, its)
            elif kind == 1 and 2 <= len(its) <= 4:
                self.l_boxes(title, its)
            else:
                self.l_list(title, its)
        # 4. Xulosa
        if d.get("conclusion"):
            s = self.slide("a", True)
            self.tx(s, 0.55, 0.95, 7.6, 1.0, tr[1], 32, self.TITLE, True, fit=False)
            self.tx(s, 0.7, 2.0, 8.6, 5.0, self.items(d["conclusion"]), 26, bullets=True, space=12)
        # 4b. Foydalanilgan adabiyotlar
        src = [str(x) for x in (d.get("sources") or []) if str(x).strip()][:6]
        if src:
            s = self.slide("a", True)
            lit = {"ru": "Список литературы", "en": "References"}.get(getattr(self, "lang", "uz"), "Foydalanilgan adabiyotlar")
            self.tx(s, 0.55, 0.95, 7.6, 1.0, lit, 30, self.TITLE, True, fit=False)
            self.tx(s, 0.7, 2.0, 8.6, 5.0, [f"{i}. {x}" for i, x in enumerate(src, 1)], 18, space=8)
        # 5. Rahmat
        s = self.slide("a", False)
        self.tx(s, 0.3, 1.55, 11.0, 2.6, (d.get("thanks") or tr[4]).upper(), 46, self.TITLE, True, PP_ALIGN.CENTER, MSO_ANCHOR.MIDDLE, minsize=26)
        if cv.get("author"):
            self.tx(s, 2.6, 4.4, 7.0, 0.8, " · ".join(x for x in (cv.get("author"), cv.get("group")) if x), 20, self.TEXT, False, PP_ALIGN.CENTER)
        out = io.BytesIO()
        self.p.save(out)
        return out.getvalue()


# ------------------------------------------------------------------ rasmlar: bepul namuna (titul) va rang tanlash albomi
def _font(size, bold=False):
    return ImageFont.truetype(str(BASE / "fonts" / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), int(size))


def _wrap(d, text, font, maxw):
    lines, cur = [], ""
    for w in (text or "").split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=font) <= maxw or not cur:
            cur = t
        else:
            lines.append(cur)
            cur = w
    lines.append(cur)
    return lines


def cover_image(key: str, title: str, who: str = "", W: int = 1600) -> Image.Image:
    H = W * 9 // 16
    k = W / 13.333
    pal = PALETTES[key]
    a = assets(key)
    img = Image.new("RGBA", (W, H), _h(pal[1]) + (255,))
    panel = Image.open(a["panel"]).resize((int(2.93 * k), H))
    img.alpha_composite(panel, (0, 0))
    rib = Image.open(a["tr"]).resize((int(7.6 * k), int(8.8 * k)))
    tmp = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    tmp.paste(rib, (int(8.47 * k), int(-0.33 * k)), rib)
    img = Image.alpha_composite(img, tmp)
    d = ImageDraw.Draw(img)
    size = 64 * W // 1600
    f = _font(size, True)
    lines = _wrap(d, (title or "").upper(), f, 10.0 * k)
    while len(lines) > 3 and size > 30 * W // 1600:
        size -= 4
        f = _font(size, True)
        lines = _wrap(d, (title or "").upper(), f, 10.0 * k)
    cx, cy = 6.33 * k, 2.9 * k
    y = cy - len(lines[:3]) * size * 0.62
    for ln in lines[:3]:
        d.text((cx, y), ln, font=f, fill=_h(pal[2]), anchor="mm")
        y += size * 1.2
    d.line([(4.67 * k, 4.2 * k), (8.0 * k, 4.2 * k)], fill=_h(pal[3]), width=max(2, W // 400))
    if who:
        d.text((cx, 6.1 * k), who, font=_font(26 * W // 1600), fill=_h(pal[4]), anchor="mm")
    return img


def preview(key: str, title: str, who: str = "") -> bytes:
    """Oddiy paket uchun bepul namuna — 1-slayd, 'NAMUNA' suv belgisi bilan."""
    W, H = 1600, 900
    img = cover_image(key, title, who, W)
    wm = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    txt = "NAMUNA · BIRZUMDA      "
    f = _font(34, True)
    tw = wd.textlength(txt, font=f)
    col = (255, 255, 255, 30) if key == "qora" else (0, 0, 0, 26)
    for yy in range(0, H * 2, 190):
        xx = -((yy // 190) % 2) * tw / 2
        while xx < W * 2:
            wd.text((xx, yy), txt, font=f, fill=col)
            xx += tw
    wm = wm.rotate(24, resample=Image.BICUBIC).crop((W // 2, H // 2, W // 2 + W, H // 2 + H))
    img = Image.alpha_composite(img, wm).convert("RGB")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


@functools.lru_cache(maxsize=4)
def palette_sheet(lang: str = "uz") -> bytes:
    """Rang tanlash uchun bitta rasm: 7 ta rangdagi titul namunasi (4+3 tartibda)."""
    tw, th = 640, 360
    cols, gap, lab = 3, 24, 54
    rows = math.ceil(len(ORDER) / cols)
    W = cols * tw + (cols + 1) * gap
    H = rows * (th + lab) + (rows + 1) * gap
    sheet = Image.new("RGB", (W, H), (236, 236, 236))
    d = ImageDraw.Draw(sheet)
    sample = {"ru": "Тема презентации", "en": "Presentation topic"}.get(lang, "Taqdimot mavzusi")
    for i, key in enumerate(ORDER):
        r, c = divmod(i, cols)
        if r == rows - 1:  # oxirgi qatorni o'rtaga
            left = len(ORDER) - r * cols
            x0 = (W - left * tw - (left - 1) * gap) // 2 + c * (tw + gap)
        else:
            x0 = gap + c * (tw + gap)
        y0 = gap + r * (th + lab + gap)
        im = cover_image(key, sample, "", tw).convert("RGB")
        sheet.paste(im, (x0, y0))
        d.rectangle([x0, y0, x0 + tw - 1, y0 + th - 1], outline=(190, 190, 190), width=2)
        i18 = {"ru": 1, "en": 2}.get(lang, 0)
        d.text((x0 + tw // 2, y0 + th + lab // 2), f"{i + 1}. {PALETTES[key][0][i18]}", font=_font(30, True), fill=(40, 40, 40), anchor="mm")
    out = io.BytesIO()
    sheet.save(out, "JPEG", quality=88)
    return out.getvalue()
