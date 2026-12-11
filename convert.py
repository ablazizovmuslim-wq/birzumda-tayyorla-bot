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
