"""📢 Namunalar guruhi: tayyor ishlardan ismsiz rasm-ko'rinishlar (LibreOffice'siz, faqat PIL).

PPTX — 1-slayd (titul: ism, guruh) tashlab yuboriladi, keyingi 3 ta slayd chiziladi.
DOCX — titul varag'idan keyingi matn (mundarija va 1-bet) A4 rasm qilib chiziladi.
"""
import io
import os
import re
import textwrap

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
_FR = os.path.join(HERE, "fonts", "LiberationSans-Regular.ttf")
_FB = os.path.join(HERE, "fonts", "LiberationSans-Bold.ttf")

# Ism-familiya, guruh, o'qituvchi chiqadigan qatorlar — chizilmaydi
PRIVATE = re.compile(r"(bajardi|tekshirdi|qabul qildi|talaba|guruh|kurs talabasi|ilmiy rahbar|o'qituvchi|"
                     r"выполнил|проверил|студент|группа|преподаватель|научный руководитель|f\.?i\.?sh)", re.I)


def _font(size, bold=False):
    try:
        return ImageFont.truetype(_FB if bold else _FR, max(8, int(size)))
    except Exception:
        return ImageFont.load_default()


def _rgb(run_or_para):
    try:
        c = run_or_para.font.color
        if c and c.type is not None and c.rgb is not None:
            return tuple(int(str(c.rgb)[i:i + 2], 16) for i in (0, 2, 4))
    except Exception:
        pass
    return None


def _wrap(draw, text, font, width):
    out = []
    for para in text.split("\n"):
        words, line = para.split(), ""
        for w in words:
            t = (line + " " + w).strip()
            if draw.textlength(t, font=font) <= width or not line:
                line = t
            else:
                out.append(line)
                line = w
        out.append(line)
    return out


def _bg_of(part_obj):
    """p:bg — rang yoki rasm. → ("rgb", (r,g,b)) | ("img", bytes) | None"""
    from pptx.oxml.ns import qn
    cSld = part_obj._element.find(qn("p:cSld"))
    bg = cSld.find(qn("p:bg")) if cSld is not None else None
    if bg is None:
        return None
    blip = bg.find(".//" + qn("a:blip"))
    if blip is not None:
        rid = blip.get(qn("r:embed"))
        try:
            return ("img", part_obj.part.related_part(rid).blob)
        except Exception:
            return None
    clr = bg.find(".//" + qn("a:srgbClr"))
    if clr is not None:
        v = clr.get("val")
        return ("rgb", tuple(int(v[i:i + 2], 16) for i in (0, 2, 4)))
    return None


def _paint_bg(im, sl):
    for src in (sl, sl.slide_layout, sl.slide_layout.slide_master):
        try:
            bg = _bg_of(src)
        except Exception:
            bg = None
        if bg:
            if bg[0] == "rgb":
                im.paste(bg[1], (0, 0) + im.size)
            else:
                try:
                    im.paste(Image.open(io.BytesIO(bg[1])).convert("RGB").resize(im.size), (0, 0))
                except Exception:
                    continue
            return


def pptx_previews(data: bytes, n: int = 3, W: int = 1280) -> list:
    from pptx import Presentation
    from pptx.util import Emu
    prs = Presentation(io.BytesIO(data))
    sw, sh = prs.slide_width or Emu(12192000), prs.slide_height or Emu(6858000)
    H = int(W * sh / sw)
    k = W / sw
    slides = list(prs.slides)
    pick = slides[1:1 + n] if len(slides) > 1 else slides[:1]
    out = []
    for sl in pick:
        im = Image.new("RGB", (W, H), (255, 255, 255))
        _paint_bg(im, sl)
        d = ImageDraw.Draw(im)
        shapes = []
        for src in (sl.slide_layout.slide_master, sl.slide_layout):  # master/maket rasmlari (fon)
            shapes += [x for x in src.shapes if x.shape_type == 13]
        for shp in shapes + list(sl.shapes):
            try:
                x, y = int((shp.left or 0) * k), int((shp.top or 0) * k)
                w, h = int((shp.width or 0) * k), int((shp.height or 0) * k)
            except Exception:
                continue
            if w <= 0 or h <= 0:
                continue
            if shp.shape_type == 13:  # rasm
                try:
                    pic = Image.open(io.BytesIO(shp.image.blob)).convert("RGBA").resize((w, h))
                    im.paste(pic, (x, y), pic)
                except Exception:
                    pass
                continue
            try:  # to'ldirilgan shakl
                if shp.fill.type == 1:
                    col = tuple(int(str(shp.fill.fore_color.rgb)[i:i + 2], 16) for i in (0, 2, 4))
                    d.rectangle([x, y, x + w, y + h], fill=col)
            except Exception:
                pass
            if getattr(shp, "has_chart", False) and shp.has_chart:
                d.rectangle([x, y, x + w, y + h], outline=(150, 150, 170), width=2)
                d.text((x + w // 2, y + h // 2), "📊", font=_font(40), anchor="mm", fill=(120, 120, 140))
                continue
            if not shp.has_text_frame or not shp.text_frame.text.strip():
                continue
            cy = y + 6
            for p in shp.text_frame.paragraphs:
                txt = "".join(r.text for r in p.runs).strip()
                if not txt:
                    cy += 8
                    continue
                if PRIVATE.search(txt):
                    continue
                r0 = p.runs[0] if p.runs else None
                size = (r0.font.size.pt if r0 is not None and r0.font.size else 18) * (W / (sw / 914400) / 72)
                bold = bool(r0 is not None and r0.font.bold)
                col = (_rgb(r0) if r0 is not None else None) or (30, 30, 40)
                fnt = _font(size, bold)
                align = {2: "mm", 3: "rm"}.get(int(p.alignment or 1) if p.alignment else 1, "lm")
                for line in _wrap(d, txt, fnt, w - 12):
                    if cy + size > y + h + size * 0.5:
                        break
                    xx = x + 6 if align == "lm" else (x + w // 2 if align == "mm" else x + w - 6)
                    d.text((xx, cy + size * 0.6), line, font=fnt, fill=col, anchor=align)
                    cy += size * 1.2
                cy += size * 0.25
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append(buf.getvalue())
    return out


def docx_previews(data: bytes, pages: int = 2) -> list:
    from docx import Document
    doc = Document(io.BytesIO(data))
    paras = []
    started = False
    for p in doc.paragraphs:
        xml = p._p.xml
        txt = p.text.strip()
        if not started:  # titul varag'i — birinchi sahifa uzilishigacha yoki mundarija/kirishgacha
            if 'w:type="page"' in xml or "lastRenderedPageBreak" in xml:
                started = True
                if not txt:
                    continue
            elif re.match(r"^(mundarija|reja|содержание|оглавление|kirish|введение|contents)\b", txt, re.I):
                started = True
            else:
                continue
        if not txt or PRIVATE.search(txt):
            continue
        style = (p.style.name or "").lower() if p.style is not None else ""
        head = "heading" in style or "заголов" in style or (txt.isupper() and len(txt) < 90)
        paras.append((txt, head))
    if not paras:
        return []
    W, H, M = 1240, 1754, 120
    out, i = [], 0
    body, hd = _font(30), _font(34, True)
    for _ in range(pages):
        if i >= len(paras):
            break
        im = Image.new("RGB", (W, H), (255, 255, 255))
        d = ImageDraw.Draw(im)
        y = M
        while i < len(paras):
            txt, head = paras[i]
            f = hd if head else body
            lines = _wrap(d, txt, f, W - 2 * M)
            need = len(lines) * 46 + 24
            if y + need > H - M and y > M:
                break
            for ln in lines:
                if head:
                    d.text((W // 2, y), ln, font=f, fill=(20, 20, 20), anchor="ma")
                else:
                    d.text((M, y), ln, font=f, fill=(35, 35, 35))
                y += 46
            y += 24
            i += 1
        d.text((W // 2, H - 60), str(len(out) + 2), font=_font(26), fill=(120, 120, 120), anchor="mm")
        buf = io.BytesIO()
        im.save(buf, "JPEG", quality=88)
        out.append(buf.getvalue())
    return out


def previews(name: str, data: bytes) -> list:
    n = (name or "").lower()
    if n.endswith(".pptx"):
        return pptx_previews(data)
    if n.endswith(".docx"):
        return docx_previews(data)
    if n.endswith((".jpg", ".jpeg", ".png")):
        return [data]
    return []
