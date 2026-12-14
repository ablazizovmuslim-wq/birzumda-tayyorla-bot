"""🔤 Yangi o'zbek alifbosi (2021-yil loyihasi): oʻ→ö, gʻ→ğ, sh→ş, ch→ç, tutuq belgisi → ʼ.

to_new(text) — matnni o'giradi (inglizcha qatorlarga tegmaydi).
pptx_to_new(bytes) / docx_to_new(bytes) — tayyor fayldagi barcha matnni o'giradi (dizayn o'zgarmaydi).
"""
import io
import re

_AP = "ʻʼ'‘’`´"
_EN = re.compile(r"(?<![\w'ʻʼ‘’`-])(the|and|of|for|in|on|with|to|from|by|is|are|guidelines|press|university|journal|children|media|science)(?![\w'ʻʼ‘’`-])", re.I)


def _case(src: str, low: str, up: str) -> str:
    return up if src[0].isupper() else low


def _conv(t: str) -> str:
    t = re.sub(rf"([OoGg])[{_AP}]", lambda m: {"o": "ö", "O": "Ö", "g": "ğ", "G": "Ğ"}[m.group(1)], t)
    t = re.sub(r"(?<![A-Za-z])SH|SH(?=[A-ZÖĞ])|(?<=[A-ZÖĞ])SH", "Ş", t)
    t = re.sub(r"(?<![A-Za-z])CH|CH(?=[A-ZÖĞ])|(?<=[A-ZÖĞ])CH", "Ç", t)
    t = re.sub(r"[Ss]h", lambda m: _case(m.group(), "ş", "Ş"), t)
    t = re.sub(r"[Cc]h", lambda m: _case(m.group(), "ç", "Ç"), t)
    t = re.sub(rf"(?<=[A-Za-zÖöĞğŞşÇç])[{_AP}](?=[A-Za-zÖöĞğŞşÇç])", "ʼ", t)
    return t


def to_new(text: str) -> str:
    """Matnni yangi alifboga o'giradi. Inglizcha (yoki ruscha) qatorlarga tegilmaydi."""
    out = []
    for line in (text or "").split("\n"):
        if len(_EN.findall(line)) >= 2 or re.search(r"[А-Яа-яЁё]", line):
            out.append(line)
        else:
            out.append(_conv(line))
    return "\n".join(out)


def _runs_frame(tf):
    for p in tf.paragraphs:
        whole = "".join(r.text for r in p.runs)
        if len(_EN.findall(whole)) >= 2 or re.search(r"[А-Яа-яЁё]", whole):
            for r in p.runs:  # aralash paragraf (masalan, adabiyotlar ro'yxati) — har bir run/qator alohida tekshiriladi
                t = r._r.find("{http://schemas.openxmlformats.org/drawingml/2006/main}t")
                if t is not None and t.text:
                    t.text = to_new(t.text)
            continue
        # sh/ch/oʻ run chegarasida bo'linmasligi uchun — matnni birinchi runga yig'ib, qolganlarini bo'shatamiz
        # (bir xil formatdagi runlar uchun xavfsiz; turli format bo'lsa har birini alohida o'giramiz)
        fmts = {(r.font.bold, r.font.italic, r.font.size, str(r.font.color.rgb) if r.font.color and r.font.color.type else None)
                for r in p.runs}
        if len(p.runs) > 1 and len(fmts) == 1:
            p.runs[0].text = _conv(whole)
            for r in p.runs[1:]:
                r.text = ""
        else:
            for r in p.runs:
                r.text = _conv(r.text)


def pptx_to_new(data: bytes) -> bytes:
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))

    def walk(shapes):
        for sh in shapes:
            if sh.shape_type == 6:  # guruh
                walk(sh.shapes)
            if getattr(sh, "has_text_frame", False) and sh.has_text_frame:
                _runs_frame(sh.text_frame)
            if getattr(sh, "has_table", False) and sh.has_table:
                for row in sh.table.rows:
                    for cell in row.cells:
                        _runs_frame(cell.text_frame)
    for s in prs.slides:
        walk(s.shapes)
        if s.has_notes_slide:
            _runs_frame(s.notes_slide.notes_text_frame)
    out = io.BytesIO(); prs.save(out)
    return out.getvalue()


def docx_to_new(data: bytes) -> bytes:
    from docx import Document
    d = Document(io.BytesIO(data))

    W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}t"

    def paras(ps):
        for p in ps:
            whole = p.text
            if len(_EN.findall(whole)) >= 2 or re.search(r"[А-Яа-яЁё]", whole):
                continue
            for t in p._p.iter(W):  # faqat matn elementlari — sahifa uzilishi, rasm va maydonlar saqlanadi
                if t.text:
                    t.text = _conv(t.text)
    paras(d.paragraphs)
    for t in d.tables:
        for row in t.rows:
            for c in row.cells:
                paras(c.paragraphs)
    for s in d.sections:
        for part in (s.header, s.footer):
            paras(part.paragraphs)
    out = io.BytesIO(); d.save(out)
    return out.getvalue()
