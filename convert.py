"""📥 Tayyor ishni boshqa formatga o'girish: PDF (LibreOffice), Word (PPTX→DOCX: slayd rasmlari + matni)."""
import asyncio
import io
import os
import re
import shutil
import subprocess
import tempfile

_LOCK = asyncio.Semaphore(1)  # LibreOffice bir vaqtda bitta (xotira)


def soffice() -> str | None:
    return shutil.which("soffice") or shutil.which("libreoffice")


def _to_pdf_sync(data: bytes, name: str) -> bytes:
    exe = soffice()
    if not exe:
        raise RuntimeError("LibreOffice o'rnatilmagan")
    with tempfile.TemporaryDirectory() as d:
        ext = os.path.splitext(name)[1].lower() or ".pptx"
        src = os.path.join(d, "in" + ext)
        open(src, "wb").write(data)
        prof = "file://" + os.path.join(d, "profile")
        subprocess.run([exe, f"-env:UserInstallation={prof}", "--headless", "--convert-to", "pdf", "--outdir", d, src],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=False)
        out = os.path.join(d, "in.pdf")
        if not os.path.exists(out):
            raise RuntimeError("PDF yasalmadi")
        return open(out, "rb").read()


async def to_pdf(data: bytes, name: str) -> bytes:
    async with _LOCK:
        return await asyncio.to_thread(_to_pdf_sync, data, name)


def _pdf_pages(pdf: bytes, dpi: int = 90) -> list:
    if not shutil.which("pdftoppm"):
        return []
    with tempfile.TemporaryDirectory() as d:
        p = os.path.join(d, "a.pdf")
        open(p, "wb").write(pdf)
        subprocess.run(["pdftoppm", "-jpeg", "-jpegopt", "quality=85", "-r", str(dpi), p, os.path.join(d, "s")],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180, check=False)
        files = sorted(f for f in os.listdir(d) if f.startswith("s") and f.endswith(".jpg"))
        return [open(os.path.join(d, f), "rb").read() for f in files]


def _pptx_to_docx_sync(data: bytes, pdf: bytes | None) -> bytes:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.shared import Cm, Pt
    from pptx import Presentation
    prs = Presentation(io.BytesIO(data))
    pages = _pdf_pages(pdf) if pdf else []
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21)
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.5))
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Times New Roman", Pt(13)
    for i, sl in enumerate(prs.slides):
        if i:
            doc.add_page_break()
        if i < len(pages):
            doc.add_picture(io.BytesIO(pages[i]), width=Cm(18))
        texts = []
        for shp in sl.shapes:
            if shp.has_text_frame:
                for p in shp.text_frame.paragraphs:
                    t = "".join(r.text for r in p.runs).strip()
                    if t and len(t) > 3 and not re.fullmatch(r"[\d\s/.|·-]+", t) and t not in texts:
                        texts.append(t)
            if getattr(shp, "has_table", False) and shp.has_table:
                for row in shp.table.rows:
                    texts.append(" | ".join(c.text.strip() for c in row.cells))
        if texts:
            doc.add_heading(texts[0][:200], level=2)
            for t in texts[1:]:
                doc.add_paragraph(t)
        try:
            notes = sl.notes_slide.notes_text_frame.text.strip() if sl.has_notes_slide else ""
        except Exception:
            notes = ""
        if notes:
            p = doc.add_paragraph()
            r = p.add_run(notes)
            r.italic = True
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


async def pptx_to_docx(data: bytes, pdf: bytes | None = None) -> bytes:
    return await asyncio.to_thread(_pptx_to_docx_sync, data, pdf)


# ------------------------------------------------------------------ 📗 Excel: jadvallar + mazmun
def _to_xlsx_sync(data: bytes, name: str) -> bytes:
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws0 = wb.active
    ws0.title = "Mazmun"
    tables = []  # [(nom, [[...]])]
    n = name.lower()
    if n.endswith(".pptx"):
        from pptx import Presentation
        prs = Presentation(io.BytesIO(data))
        ws0.append(["№", "Sarlavha", "Matn"])
        for i, sl in enumerate(prs.slides, 1):
            texts = []
            for sh in sl.shapes:
                if getattr(sh, "has_table", False) and sh.has_table:
                    tables.append((f"Slayd {i}", [[c.text.strip() for c in r.cells] for r in sh.table.rows]))
                elif sh.has_text_frame and sh.text_frame.text.strip():
                    texts.append(sh.text_frame.text.strip())
            ws0.append([i, texts[0] if texts else "", "\n".join(texts[1:])])
    else:
        from docx import Document
        d = Document(io.BytesIO(data))
        ws0.append(["№", "Bo'lim", "Matn"])
        k, head = 0, ""
        for p in d.paragraphs:
            t = p.text.strip()
            if not t:
                continue
            if p.style.name.lower().startswith(("heading", "title", "заголов")):
                head = t
                continue
            k += 1
            ws0.append([k, head, t])
        for j, tb in enumerate(d.tables, 1):
            tables.append((f"Jadval {j}", [[c.text.strip() for c in r.cells] for r in tb.rows]))
    bold, fill = Font(bold=True, color="FFFFFF"), PatternFill("solid", fgColor="2F5597")
    for c in ws0[1]:
        c.font, c.fill = bold, fill
    ws0.column_dimensions["A"].width, ws0.column_dimensions["B"].width, ws0.column_dimensions["C"].width = 6, 40, 90
    for row in ws0.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    for nm, rows in tables:
        ws = wb.create_sheet(nm[:31])
        for r in rows:
            ws.append(r)
        if rows:
            for c in ws[1]:
                c.font, c.fill = bold, fill
            for ci in range(1, max(len(r) for r in rows) + 1):
                ws.column_dimensions[get_column_letter(ci)].width = min(60, max(10, max(len(str(r[ci - 1])) if ci <= len(r) else 0 for r in rows) + 2))
            for row in ws.iter_rows(min_row=1):
                for c in row:
                    c.alignment = Alignment(wrap_text=True, vertical="top")
    if tables:  # jadvallar bo'lsa — ular birinchi
        wb.move_sheet("Mazmun", offset=len(tables))
        wb.active = 0
    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


async def to_xlsx(data: bytes, name: str) -> bytes:
    return await asyncio.to_thread(_to_xlsx_sync, data, name)
