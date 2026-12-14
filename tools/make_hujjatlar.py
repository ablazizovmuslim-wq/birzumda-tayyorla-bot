"""Bepul hujjat shablonlarini yaratadi: hujjatlar/ papkasiga DOCX, XLSX, PPTX va PDF.

Ishga tushirish (loyiha ildizidan):  python tools/make_hujjatlar.py
Talab: python-docx, openpyxl, python-pptx; PDF uchun LibreOffice (soffice).
"""
import json
import os
import shutil
import subprocess
import sys

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt, RGBColor
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from pptx import Presentation
from pptx.dml.color import RGBColor as PRGB
from pptx.util import Inches, Pt as PPt

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
OUT = os.path.join(ROOT, "hujjatlar")
PURPLE = RGBColor(0x5B, 0x21, 0xB6)
FONT = "Times New Roman"

# ------------------------------------------------------------------ katalog (bot ham shu ro'yxatni o'qiydi)
# aud: "s" = talaba, "t" = ustoz. formats: mavjud fayl turlari.
CATALOG_DOCS = [
    {"id": "bmi_shablon", "aud": "s", "cat": "BMI", "title": "BMI (bitiruv malakaviy ish) shabloni",
     "desc": "Titul, mundarija, kirish, boblar, xulosa, adabiyotlar", "formats": ["docx", "pdf"]},
    {"id": "bmi_himoya", "aud": "s", "cat": "BMI", "title": "BMI himoya taqdimoti",
     "desc": "Mavzu, maqsad, natijalar, xulosa slaydlari", "formats": ["pptx", "pdf"]},
    {"id": "referat", "aud": "s", "cat": "Yozma ishlar", "title": "Referat shabloni",
     "desc": "Titul, reja, kirish, asosiy qism, xulosa, adabiyotlar", "formats": ["docx", "pdf"]},
    {"id": "kurs_ishi", "aud": "s", "cat": "Yozma ishlar", "title": "Kurs ishi shabloni",
     "desc": "Kirish, 2 bob, xulosa, adabiyotlar, ilovalar", "formats": ["docx", "pdf"]},
    {"id": "mustaqil_ish", "aud": "s", "cat": "Yozma ishlar", "title": "Mustaqil ish shabloni",
     "desc": "Titul, reja, matn, adabiyotlar ro'yxati", "formats": ["docx", "pdf"]},
    {"id": "tarjimai_hol", "aud": "s", "cat": "Ariza va hujjatlar", "title": "Tarjimai hol (CV) shabloni",
     "desc": "Shaxsiy ma'lumot, ta'lim, ko'nikmalar, tajriba", "formats": ["docx", "pdf"]},
    {"id": "ariza", "aud": "s", "cat": "Ariza va hujjatlar", "title": "Ariza namunasi",
     "desc": "Rasmiy ariza uchun umumiy shakl", "formats": ["docx", "pdf"]},
    {"id": "test_bank", "aud": "t", "cat": "Test yaratish", "title": "Test savollari banki (Excel)",
     "desc": "Savol, 4 ta variant, to'g'ri javob, ball, qiyinlik", "formats": ["xlsx"]},
    {"id": "test_varaq", "aud": "t", "cat": "Test yaratish", "title": "Test varaqasi shabloni",
     "desc": "Talabalar uchun test varaqasi va javob varaqasi", "formats": ["docx", "pdf"]},
    {"id": "baholash", "aud": "t", "cat": "Test yaratish", "title": "Baholash jadvali (Excel)",
     "desc": "Talabalar ballari, avtomatik jami va o'rtacha", "formats": ["xlsx"]},
    {"id": "dars_ishlanmasi", "aud": "t", "cat": "Dars materiallari", "title": "Dars ishlanmasi (konspekt)",
     "desc": "Maqsad, bosqichlar, metodlar, uyga vazifa", "formats": ["docx", "pdf"]},
    {"id": "dars_taqdimoti", "aud": "t", "cat": "Dars materiallari", "title": "Dars taqdimoti (slayd)",
     "desc": "Mavzu, maqsad, mazmun, mustahkamlash, xulosa", "formats": ["pptx", "pdf"]},
    {"id": "nazorat", "aud": "t", "cat": "Dars materiallari", "title": "Nazorat savollari",
     "desc": "Mavzu bo'yicha og'zaki va yozma savollar namunasi", "formats": ["docx", "pdf"]},
]


# ------------------------------------------------------------------ yordamchi funksiyalar
def _docx_base():
    d = Document()
    for s in d.sections:
        s.top_margin = s.bottom_margin = Cm(2)
        s.left_margin, s.right_margin = Cm(3), Cm(1.5)
    st = d.styles["Normal"]
    st.font.name = FONT
    st.font.size = Pt(14)
    st.paragraph_format.line_spacing = 1.5
    for name in ("Heading 1", "Heading 2"):
        h = d.styles[name]
        h.font.name = FONT
        h.font.color.rgb = PURPLE
        h.font.size = Pt(16 if name == "Heading 1" else 14)
        h.font.bold = True
    return d


def _center(d, text, size=14, bold=False, space_after=6):
    p = d.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(text)
    r.bold = bold
    r.font.size = Pt(size)
    p.paragraph_format.space_after = Pt(space_after)
    return p


def _para(d, text):
    p = d.add_paragraph(text)
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.first_line_indent = Cm(1.25)
    return p


def _bullets(d, items):
    for it in items:
        d.add_paragraph(it, style="List Bullet")


def _title_page(d, university, work_type, title, extra_lines):
    _center(d, "O'ZBEKISTON RESPUBLIKASI OLIY TA'LIM, FAN VA INNOVATSIYALAR VAZIRLIGI", 12, True)
    _center(d, university or "[Oliy ta'lim muassasasi nomi]", 13, True, 60)
    _center(d, work_type, 16, True, 40)
    _center(d, f"Mavzu: {title}", 16, True, 80)
    for line in extra_lines:
        _center(d, line, 13, False, 8)
    d.add_page_break()


def _toc(d, items):
    d.add_heading("MUNDARIJA", level=1)
    for i, it in enumerate(items, 1):
        d.add_paragraph(f"{i}. {it} ........ ____")
    d.add_page_break()


def _save_docx(d, path):
    d.save(path)


def _pptx_base():
    prs = Presentation()
    prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
    return prs


def _slide(prs, title, bullets):
    s = prs.slides.add_slide(prs.slide_layouts[1])
    s.shapes.title.text = title
    s.shapes.title.text_frame.paragraphs[0].runs[0].font.color.rgb = PRGB(0x5B, 0x21, 0xB6)
    body = s.placeholders[1].text_frame
    body.clear()
    for i, b in enumerate(bullets):
        p = body.paragraphs[0] if i == 0 else body.add_paragraph()
        p.text = b
        p.font.size = PPt(22)
    return s


def _xlsx_header(ws, headers, widths):
    fill = PatternFill("solid", fgColor="5B21B6")
    thin = Side(style="thin", color="999999")
    for i, (h, w) in enumerate(zip(headers, widths), 1):
        c = ws.cell(row=1, column=i, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = Border(top=thin, bottom=thin, left=thin, right=thin)
        ws.column_dimensions[c.column_letter].width = w
    ws.row_dimensions[1].height = 30


# ------------------------------------------------------------------ hujjatlar
def make_bmi_shablon(path):
    d = _docx_base()
    _title_page(d, "[Universitet nomi]", "BITIRUV MALAKAVIY ISH",
                "[Ish mavzusi]", ["Bajardi: [F.I.Sh.], [guruh]", "Ilmiy rahbar: [F.I.Sh.., ilmiy daraja]",
                                  "Himoyaga ruxsat berildi: ________ (kafedra mudiri)", "Shahar, yil"])
    _toc(d, ["Kirish", "I BOB. [Birinchi bob nomi]", "1.1. [Paragraf nomi]", "1.2. [Paragraf nomi]",
             "II BOB. [Ikkinchi bob nomi]", "2.1. [Paragraf nomi]", "2.2. [Paragraf nomi]",
             "III BOB. [Uchinchi bob nomi] (ixtiyoriy)", "Xulosa va takliflar", "Foydalanilgan adabiyotlar", "Ilovalar"])
    d.add_heading("KIRISH", 1)
    _para(d, "Mavzuning dolzarbligi: [Mavzu nega muhim ekanini 1–2 paragrafda yozing.]")
    _para(d, "Tadqiqot maqsadi: [Asosiy maqsad.]")
    _para(d, "Tadqiqot vazifalari: [Maqsadga erishish uchun bajariladigan vazifalar ro'yxati.]")
    _para(d, "Tadqiqot obyekti va predmeti: [Obyekt — nima o'rganilgan, predmet — qaysi jihati.]")
    _para(d, "Ilmiy yangiligi va amaliy ahamiyati: [Yangilik va amaliy natija.]")
    for h, body in [("I BOB. [Birinchi bob nomi]", "[Nazariy asoslar, adabiyotlar tahlili.]"),
                    ("II BOB. [Ikkinchi bob nomi]", "[Tahlil, tajriba yoki amaliy qism natijalari.]"),
                    ("III BOB. [Uchinchi bob nomi]", "[Loyiha, takliflar yoki amaliy tavsiyalar.]")]:
        d.add_heading(h, 1)
        _para(d, body)
    d.add_heading("XULOSA VA TAKLIFLAR", 1)
    _bullets(d, ["[Birinchi xulosa]", "[Ikkinchi xulosa]", "[Amaliy taklif]"])
    d.add_heading("FOYDALANILGAN ADABIYOTLAR", 1)
    _bullets(d, ["[Muallif. Kitob nomi. — Shahar: Nashriyot, yil.]", "[Internet manba — to'liq havola va kirilgan sana]"])
    _save_docx(d, path)


def make_bmi_himoya(path):
    prs = _pptx_base()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "BMI himoyasi"
    s.placeholders[1].text = "[Mavzu] | [F.I.Sh.] | [Yil]"
    _slide(prs, "Mavzuning dolzarbligi", ["[Muammo nima?]", "[Nega hozir muhim?]"])
    _slide(prs, "Tadqiqot maqsadi va vazifalari", ["[Asosiy maqsad]", "[Vazifa 1]", "[Vazifa 2]", "[Vazifa 3]"])
    _slide(prs, "Obyekt va predmet", ["Obyekt: [...]", "Predmet: [...]", "Usullar: [...]"])
    _slide(prs, "Nazariy asoslar", ["[Asosiy tushuncha 1]", "[Asosiy tushuncha 2]", "[Manba: muallif, yil]"])
    _slide(prs, "Tahlil va natijalar", ["[Natija 1 — raqam bilan]", "[Natija 2 — jadval/diagramma]", "[Natija 3]"])
    _slide(prs, "Amaliy taklif va ahamiyat", ["[Taklif]", "[Kutilayotgan samara]"])
    _slide(prs, "Xulosa", ["[Xulosa 1]", "[Xulosa 2]", "[Xulosa 3]"])
    _slide(prs, "E'tiboringiz uchun rahmat!", ["Savollar bo'lsa, marhamat"])
    prs.save(path)


def _simple_yozma(path, work_type, title, outline, extra_lines):
    d = _docx_base()
    _title_page(d, "[Universitet nomi]", work_type, title, extra_lines)
    _toc(d, outline)
    d.add_heading("KIRISH", 1)
    _para(d, "[Mavzuning dolzarbligi va maqsadi.]")
    for i, h in enumerate(outline[1:-2], 1):
        d.add_heading(h.upper(), 1)
        _para(d, f"[{h} bo'yicha asosiy matn.]")
    d.add_heading("XULOSA", 1)
    _para(d, "[Asosiy xulosalar.]")
    d.add_heading("FOYDALANILGAN ADABIYOTLAR", 1)
    _bullets(d, ["[Muallif. Nomi. — Shahar: Nashriyot, yil.]"])
    _save_docx(d, path)


def make_referat(path):
    _simple_yozma(path, "REFERAT", "[Referat mavzusi]",
                  ["Kirish", "Asosiy qism 1", "Asosiy qism 2", "Xulosa", "Adabiyotlar"],
                  ["Bajardi: [F.I.Sh.], [guruh]", "Qabul qildi: [F.I.Sh.]", "Shahar, yil"])


def make_kurs_ishi(path):
    d = _docx_base()
    _title_page(d, "[Universitet nomi]", "KURS ISHI", "[Kurs ishi mavzusi]",
                ["Bajardi: [F.I.Sh.], [guruh]", "Ilmiy rahbar: [F.I.Sh.]", "Shahar, yil"])
    _toc(d, ["Kirish", "I BOB. [Nomi]", "1.1. [Paragraf]", "1.2. [Paragraf]", "II BOB. [Nomi]",
             "2.1. [Paragraf]", "2.2. [Paragraf]", "Xulosa", "Foydalanilgan adabiyotlar", "Ilovalar"])
    d.add_heading("KIRISH", 1)
    _para(d, "[Mavzu dolzarbligi, maqsad, vazifalar, tadqiqot usullari.]")
    d.add_heading("I BOB. [Nomi]", 1)
    _para(d, "[Nazariy asoslar.]")
    d.add_heading("II BOB. [Nomi]", 1)
    _para(d, "[Amaliy qism, tahlil, natijalar.]")
    d.add_heading("XULOSA", 1)
    _para(d, "[Xulosalar.]")
    d.add_heading("FOYDALANILGAN ADABIYOTLAR", 1)
    _bullets(d, ["[Manba]"])
    _save_docx(d, path)


def make_mustaqil_ish(path):
    _simple_yozma(path, "MUSTAQIL ISH", "[Mustaqil ish mavzusi]",
                  ["Reja", "Kirish", "Asosiy qism", "Xulosa", "Adabiyotlar"],
                  ["Bajardi: [F.I.Sh.], [guruh]", "Tekshirdi: [F.I.Sh.]", "Shahar, yil"])


def make_tarjimai_hol(path):
    d = _docx_base()
    d.add_heading("TARJIMAI HOL", 1).alignment = WD_ALIGN_PARAGRAPH.CENTER
    rows = [("F.I.Sh.", "[To'liq ism]"), ("Tug'ilgan sana va joy", "[kun.oy.yil, shahar]"),
            ("Manzil", "[Doimiy yashash manzili]"), ("Telefon / e-mail", "[+998 ... / email]"),
            ("Ta'lim", "[Universitet, mutaxassislik, yil]"),
            ("Ish tajribasi", "[Tashkilot, lavozim, davr]"),
            ("Ko'nikmalar", "[Dasturlar, tillar, sertifikatlar]"),
            ("Qo'shimcha", "[Yutuqlar, tadbirlar]")]
    t = d.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for k, v in rows:
        cells = t.add_row().cells
        cells[0].text, cells[1].text = k, v
        cells[0].paragraphs[0].runs[0].bold = True
    _save_docx(d, path)


def make_ariza(path):
    d = _docx_base()
    p = d.add_paragraph("[Tashkilot / kafedra / dekanat nomi]\nga\n[Rahbar F.I.Sh.] tomonidan\n[Talaba F.I.Sh.]dan")
    p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _center(d, "ARIZA", 16, True, 20)
    _para(d, "[Ariza mazmuni: nima so'ralayotgani, sababi va amaldagi hujjatlar.]")
    _para(d, "Yuqoridagilarni inobatga olib, so'rovimni ko'rib chiqishingizni so'rayman.")
    d.add_paragraph("\nIlova: [hujjatlar ro'yxati]")
    d.add_paragraph("Sana: ____________          Imzo: ____________")
    _save_docx(d, path)


def make_test_varaq(path):
    d = _docx_base()
    _center(d, "TEST VARAQASI", 16, True, 4)
    _center(d, "[Fan nomi] | [Mavzu] | [Sana]", 12, False, 12)
    d.add_paragraph("F.I.Sh.: ______________________  Guruh: ________  Ball: ________")
    d.add_paragraph("Ko'rsatma: Har bir savol uchun bitta to'g'ri javobni tanlang.")
    for i in range(1, 11):
        p = d.add_paragraph(f"{i}. [Savol matni]")
        p.paragraph_format.space_after = Pt(2)
        d.add_paragraph("   A) [variant]    B) [variant]    C) [variant]    D) [variant]")
    d.add_page_break()
    _center(d, "JAVOB VARAQASI", 14, True, 6)
    t = d.add_table(rows=1, cols=2)
    t.style = "Table Grid"
    t.rows[0].cells[0].text, t.rows[0].cells[1].text = "Savol №", "Javob (A/B/C/D)"
    for i in range(1, 11):
        r = t.add_row().cells
        r[0].text, r[1].text = str(i), ""
    _save_docx(d, path)


def make_dars_ishlanmasi(path):
    d = _docx_base()
    _center(d, "DARS ISHLANMASI", 16, True, 4)
    _center(d, "[Fan] | [Sinf/kurs] | [Sana] | [Dars davomiyligi: 80 daqiqa]", 12, False, 12)
    t = d.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    for k, v in [("Mavzu", "[Dars mavzusi]"), ("Dars turi", "[Yangi bilim / takrorlash / aralash]"),
                 ("Maqsadlar", "Ta'limiy: [...]; Tarbiyaviy: [...]; Rivojlantiruvchi: [...]"),
                 ("Jihozlar", "[Doska, taqdimot, tarqatma material]")]:
        c = t.add_row().cells
        c[0].text, c[1].text = k, v
        c[0].paragraphs[0].runs[0].bold = True
    d.add_heading("Dars bosqichlari", 1)
    t2 = d.add_table(rows=1, cols=3)
    t2.style = "Table Grid"
    for i, h in enumerate(["Bosqich", "Vaqt", "Mazmun va metod"]):
        t2.rows[0].cells[i].text = h
    for bosqich, vaqt in [("1. Tashkiliy qism", "5 min"), ("2. Takrorlash (so'rov)", "10 min"),
                          ("3. Yangi mavzu bayoni", "30 min"), ("4. Mustahkamlash", "20 min"),
                          ("5. Baholash va fikr", "10 min"), ("6. Uyga vazifa", "5 min")]:
        r = t2.add_row().cells
        r[0].text, r[1].text, r[2].text = bosqich, vaqt, "[Metod va faoliyat]"
    d.add_heading("Uyga vazifa", 1)
    _para(d, "[Vazifa matni.]")
    _save_docx(d, path)


def make_nazorat(path):
    d = _docx_base()
    _center(d, "NAZORAT SAVOLLARI", 16, True, 4)
    _center(d, "[Fan] | [Mavzu]", 12, False, 12)
    d.add_heading("A. Og'zaki savollar", 1)
    _bullets(d, [f"{i}. [Savol matni]" for i in range(1, 6)])
    d.add_heading("B. Yozma savollar", 1)
    _bullets(d, [f"{i}. [Savol matni]" for i in range(1, 6)])
    d.add_heading("C. Amaliy topshiriq", 1)
    _para(d, "[Topshiriq matni va baholash mezonlari.]")
    _save_docx(d, path)


def make_dars_taqdimoti(path):
    prs = _pptx_base()
    s = prs.slides.add_slide(prs.slide_layouts[0])
    s.shapes.title.text = "[Dars mavzusi]"
    s.placeholders[1].text = "[Fan] | [O'qituvchi] | [Sana]"
    _slide(prs, "Dars maqsadi", ["Bilim: [...]", "Ko'nikma: [...]", "Malaka: [...]"])
    _slide(prs, "Reja", ["1. [Birinchi qism]", "2. [Ikkinchi qism]", "3. [Mustahkamlash]"])
    _slide(prs, "Asosiy tushuncha", ["[Ta'rif]", "[Misol]", "[Rasm yoki jadval joyi]"])
    _slide(prs, "Misol va tahlil", ["[Misol 1]", "[Misol 2]"])
    _slide(prs, "Mustahkamlash", ["[Savol 1]", "[Savol 2]", "[Savol 3]"])
    _slide(prs, "Xulosa", ["[Asosiy xulosa]", "Uyga vazifa: [...]"])
    prs.save(path)


def make_test_bank(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Savollar"
    headers = ["№", "Savol", "A", "B", "C", "D", "To'g'ri javob", "Qiyinlik", "Ball"]
    _xlsx_header(ws, headers, [6, 60, 22, 22, 22, 22, 15, 14, 10])
    samples = [1, 2, 3]
    for i in range(1, 4):
        ws.append([i, "[Savol matni]", "[A variant]", "[B variant]", "[C variant]", "[D variant]", "A", "Oson", 1])
    for r in range(2, 2 + len(samples)):
        ws.cell(r, 2).alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:I{ws.max_row}"
    info = wb.create_sheet("Ko'rsatma")
    info.column_dimensions["A"].width = 90
    for line in ["Har bir qatorga bitta savol yozing.", "To'g'ri javob ustuniga A, B, C yoki D harfini kiriting.",
                 "Qiyinlik: Oson / O'rta / Qiyin.", "Ball ustuniga savol bahosini kiriting (odatda 1–5).",
                 "Savollar sonini oshirish uchun oxirgi qatorga yangi qator qo'shing."]:
        info.append([line])
    wb.save(path)


def make_baholash(path):
    wb = Workbook()
    ws = wb.active
    ws.title = "Baholash"
    headers = ["№", "F.I.Sh.", "Guruh", "Test bali (max 30)", "Amaliy (max 40)", "Og'zaki (max 30)", "Jami (100)", "Baho"]
    _xlsx_header(ws, headers, [6, 32, 12, 18, 18, 18, 14, 12])
    for i in range(1, 6):
        r = i + 1
        ws.append([i, f"[Talaba {i}]", "[guruh]", None, None, None, f"=IFERROR(D{r}+E{r}+F{r},\"\")",
                   f'=IF(G{r}="","",IF(G{r}>=86,5,IF(G{r}>=71,4,IF(G{r}>=56,3,2))))'])
    last = ws.max_row
    ws.append([])
    ws.append(["", "O'rtacha ball", "", f"=IFERROR(AVERAGE(D2:D{last}),\"\")", f"=IFERROR(AVERAGE(E2:E{last}),\"\")",
               f"=IFERROR(AVERAGE(F2:F{last}),\"\")", f"=IFERROR(AVERAGE(G2:G{last}),\"\")", ""])
    for row in ws.iter_rows(min_row=2, max_row=ws.max_row):
        for c in row:
            c.border = Border(*(Side(style="thin", color="BBBBBB"),) * 4)
    ws.freeze_panes = "A2"
    wb.save(path)


MAKERS = {
    "bmi_shablon": make_bmi_shablon, "bmi_himoya": make_bmi_himoya, "referat": make_referat,
    "kurs_ishi": make_kurs_ishi, "mustaqil_ish": make_mustaqil_ish, "tarjimai_hol": make_tarjimai_hol,
    "ariza": make_ariza, "test_varaq": make_test_varaq, "dars_ishlanmasi": make_dars_ishlanmasi,
    "nazorat": make_nazorat, "dars_taqdimoti": make_dars_taqdimoti, "test_bank": make_test_bank,
    "baholash": make_baholash,
}


def to_pdf(src, outdir):
    subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", outdir, src],
                   check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=240)


def main():
    os.makedirs(OUT, exist_ok=True)
    tmp = os.path.join(OUT, "_tmp")
    os.makedirs(tmp, exist_ok=True)
    ext = {"docx": "docx", "pptx": "pptx", "xlsx": "xlsx"}
    for doc in CATALOG_DOCS:
        did = doc["id"]
        maker = MAKERS[did]
        native = [f for f in doc["formats"] if f != "pdf"]
        for f in native:
            path = os.path.join(OUT, f"{did}.{ext[f]}")
            maker(path)
        if "pdf" in doc["formats"]:
            src = os.path.join(OUT, f"{did}.{ext[native[0]]}")
            if not os.path.exists(src):
                maker(src)
            to_pdf(src, OUT)
        print("ok:", did, doc["formats"])
    shutil.rmtree(tmp, ignore_errors=True)
    with open(os.path.join(OUT, "catalog.json"), "w", encoding="utf-8") as f:
        json.dump(CATALOG_DOCS, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    sys.exit(main())
