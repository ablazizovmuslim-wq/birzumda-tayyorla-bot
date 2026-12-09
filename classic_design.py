"""📄 Klassik PowerPoint uslubi — oddiy, sodda slaydlar (standart PowerPoint maketlari: sarlavha + ro'yxat).

Ustozlar «juda bezakli» dizaynni yoqtirmasa — shu: oq yoki bir rangli fon, Calibri/Times, oddiy punktlar,
ba'zi slaydlarda bitta rasm. Animatsiya yo'q, bezak yo'q.
"""
import io
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

FONTS = Path(__file__).parent / "fonts"

SCHEMES = [
    # nom (uz, ru, en), fon, sarlavha rangi, matn rangi, chiziq/aksent, shrift
    {"name": ("Oq", "Белый", "White"), "bg": "FFFFFF", "title": "1F1F1F", "text": "262626", "acc": "7F7F7F", "font": "Calibri"},
    {"name": ("Ko'k", "Синий", "Blue"), "bg": "FFFFFF", "title": "1F4E79", "text": "262626", "acc": "2E75B6", "font": "Calibri"},
    {"name": ("Yashil", "Зелёный", "Green"), "bg": "FFFFFF", "title": "375623", "text": "262626", "acc": "70AD47", "font": "Calibri"},
    {"name": ("Kulrang", "Серый", "Gray"), "bg": "F2F2F2", "title": "203864", "text": "262626", "acc": "4472C4", "font": "Arial"},
    {"name": ("To'q ko'k", "Тёмно-синий", "Navy"), "bg": "1F3864", "title": "FFFFFF", "text": "F2F2F2", "acc": "9DC3E6", "font": "Calibri"},
    {"name": ("Rasmiy", "Официальный", "Formal"), "bg": "FFFFFF", "title": "000000", "text": "000000", "acc": "C00000",
     "font": "Times New Roman"},
]
KEYS = ("klassik", "классич", "classic")


def label(i: int, lang: str = "uz") -> str:
    li = {"uz": 0, "ru": 1, "en": 2}.get(lang, 0)
    word = ("Klassik PowerPoint", "Классический PowerPoint", "Classic PowerPoint")[li]
    return f"📄 {word} — {SCHEMES[i % len(SCHEMES)]['name'][li]}"


def find(text: str):
    """Uslub yorlig'ida «Klassik» bo'lsa — sxema raqami."""
    t = (text or "").lower()
    if not any(k in t for k in KEYS):
        return None
    for i, sc in enumerate(SCHEMES):
        if any(n.lower() in t.split("—")[-1] for n in sc["name"]):
            return i
    return 0


def _rgb(h):
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _font(size, bold=False, serif=False):
    names = (["LiberationSerif-Bold.ttf", "DejaVuSerif-Bold.ttf"] if bold else ["LiberationSerif-Regular.ttf", "DejaVuSerif.ttf"]) if serif else \
        (["LiberationSans-Bold.ttf", "DejaVuSans-Bold.ttf"] if bold else ["LiberationSans-Regular.ttf", "DejaVuSans.ttf"])
    for n in names:
        for base in (FONTS, Path("/usr/share/fonts/truetype/liberation"), Path("/usr/share/fonts/truetype/dejavu")):
            p = base / n
            if p.exists():
                return ImageFont.truetype(str(p), int(size))
    return ImageFont.load_default()


def _wrap(d, txt, font, width, max_lines=3):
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
    return lines[:max_lines]


def preview(i: int, title: str, subtitle: str = "", author: str = "") -> bytes:
    """Titul slaydi namunasi (standart «Title Slide» ko'rinishida)."""
    sc = SCHEMES[i % len(SCHEMES)]
    W, H = 1600, 900
    im = Image.new("RGB", (W, H), _rgb(sc["bg"]))
    d = ImageDraw.Draw(im)
    serif = sc["font"] == "Times New Roman"
    fs = 78 if len(title) <= 30 else 62 if len(title) <= 55 else 50
    lines = _wrap(d, title, _font(fs, True, serif), 1320, 3)
    y = 400 - len(lines) * fs * 1.15
    for ln in lines:
        d.text((W / 2, y), ln, font=_font(fs, True, serif), fill=_rgb(sc["title"]), anchor="mt"); y += fs * 1.15
    d.line((W / 2 - 160, y + 24, W / 2 + 160, y + 24), fill=_rgb(sc["acc"]), width=4)
    yy = y + 60
    for t in (subtitle, author):
        if t:
            for ln in _wrap(d, t, _font(34, False, serif), 1200, 2):
                d.text((W / 2, yy), ln, font=_font(34, False, serif), fill=_rgb(sc["text"]), anchor="mt"); yy += 46
    wm = "NAMUNA"
    d.text((W - 40, 30), wm, font=_font(40, True), fill=_rgb(sc["acc"]), anchor="rt")
    out = io.BytesIO()
    im.save(out, "JPEG", quality=88)
    return out.getvalue()
