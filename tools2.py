"""Qo'shimcha asboblar: krossvord, aqliy xarita, PDF (birlashtirish/siqish), rasm fonini olib tashlash."""
import io
import logging
import os
import random
import re
import subprocess
import tempfile
import urllib.request

from PIL import Image, ImageDraw, ImageFont

FONT_DIRS = ["/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/dejavu/", "/usr/share/fonts/truetype/"]


def _font(size, bold=False):
    names = ["DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", "LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf"]
    for d in FONT_DIRS:
        for n in names:
            p = os.path.join(d, n)
            if os.path.exists(p):
                return ImageFont.truetype(p, size)
    for root, _, files in os.walk("/usr/share/fonts"):
        for f in files:
            if f.endswith(".ttf"):
                return ImageFont.truetype(os.path.join(root, f), size)
    return ImageFont.load_default()


# ================================================================== 🧩 krossvord
def _clean_word(w: str) -> str:
    w = re.sub(r"[‘’'ʻʼ`\s\-]", "", (w or "").upper())
    return "".join(ch for ch in w if ch.isalpha())


def crossword_layout(pairs, size=40, tries=40):
    """pairs: [(so'z, savol)]. Natija: (grid dict {(r,c): harf}, joylashuvlar [(word, clue, r, c, dir)])."""
    items = [(_clean_word(w), q) for w, q in pairs]
    items = [(w, q) for w, q in items if 3 <= len(w) <= 14]
    seen, uniq = set(), []
    for w, q in items:
        if w not in seen:
            seen.add(w)
            uniq.append((w, q))
    best = None
    rnd = random.Random(7)
    for t in range(tries):
        order = sorted(uniq, key=lambda x: -len(x[0])) if t == 0 else rnd.sample(uniq, len(uniq))
        grid, placed = {}, []

        def ok(w, r, c, d):
            dr, dc = (0, 1) if d == "a" else (1, 0)
            # oldi va keyingi katak bo'sh bo'lsin
            if (r - dr, c - dc) in grid or (r + dr * len(w), c + dc * len(w)) in grid:
                return -1
            cross = 0
            for i, ch in enumerate(w):
                rr, cc = r + dr * i, c + dc * i
                g = grid.get((rr, cc))
                if g is not None:
                    if g != ch:
                        return -1
                    cross += 1
                else:  # yon tomonlar bo'sh bo'lsin (yonma-yon yopishmasin)
                    if (rr + dc, cc + dr) in grid or (rr - dc, cc - dr) in grid:
                        return -1
            return cross

        def put(w, q, r, c, d):
            dr, dc = (0, 1) if d == "a" else (1, 0)
            for i, ch in enumerate(w):
                grid[(r + dr * i, c + dc * i)] = ch
            placed.append((w, q, r, c, d))

        if not order:
            return {}, []
        w0, q0 = order[0]
        put(w0, q0, 0, 0, "a")
        rest = order[1:]
        for _ in range(2):
            left = []
            for w, q in rest:
                cands = []
                for (gr, gc), gch in list(grid.items()):
                    for i, ch in enumerate(w):
                        if ch != gch:
                            continue
                        for d in ("a", "d"):
                            r, c = (gr, gc - i) if d == "a" else (gr - i, gc)
                            sc = ok(w, r, c, d)
                            if sc > 0:
                                cands.append((sc, r, c, d))
                if cands:
                    cands.sort(key=lambda x: -x[0])
                    _, r, c, d = cands[0]
                    put(w, q, r, c, d)
                else:
                    left.append((w, q))
            rest = left
        rs = [k[0] for k in grid]; cs = [k[1] for k in grid]
        area = (max(rs) - min(rs) + 1) * (max(cs) - min(cs) + 1)
        score = len(placed) * 1000 - area
        if not best or score > best[0]:
            best = (score, dict(grid), list(placed))
    _, grid, placed = best
    r0 = min(k[0] for k in grid); c0 = min(k[1] for k in grid)
    grid = {(r - r0, c - c0): v for (r, c), v in grid.items()}
    placed = [(w, q, r - r0, c - c0, d) for w, q, r, c, d in placed]
    return grid, placed


def crossword_numbers(placed):
    starts = sorted({(r, c) for _, _, r, c, _ in placed})
    num = {rc: i + 1 for i, rc in enumerate(starts)}
    return num


def crossword_png(grid, placed, filled=False, cell=56):
    num = crossword_numbers(placed)
    R = max(k[0] for k in grid) + 1; C = max(k[1] for k in grid) + 1
    pad = 20
    im = Image.new("RGB", (C * cell + pad * 2, R * cell + pad * 2), "white")
    d = ImageDraw.Draw(im)
    fn, fl = _font(int(cell * .26), True), _font(int(cell * .55), True)
    for (r, c), ch in grid.items():
        x, y = pad + c * cell, pad + r * cell
        d.rectangle([x, y, x + cell, y + cell], fill=(235, 242, 255) if filled else "white", outline=(30, 40, 90), width=3)
        if (r, c) in num:
            d.text((x + 4, y + 2), str(num[(r, c)]), font=fn, fill=(30, 40, 90))
        if filled:
            tw = d.textlength(ch, font=fl)
            d.text((x + (cell - tw) / 2, y + cell * .2), ch, font=fl, fill=(20, 20, 20))
    buf = io.BytesIO(); im.save(buf, "PNG")
    return buf.getvalue()


def crossword_docx(title: str, grid, placed) -> bytes:
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Cm, Pt, RGBColor
    num = crossword_numbers(placed)
    d = Document()
    st = d.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(12)
    for s_ in d.sections:
        s_.left_margin = s_.right_margin = Cm(1.6); s_.top_margin = s_.bottom_margin = Cm(1.4)
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(f"KROSSVORD: {title.upper()}"); r.bold = True; r.font.size = Pt(16); r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x8A)
    C = max(k[1] for k in grid) + 1
    width = min(17.5, C * 1.1)
    d.add_picture(io.BytesIO(crossword_png(grid, placed)), width=Cm(width))
    d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for dd, name in (("a", "Eniga (→)"), ("d", "Bo'yiga (↓)")):
        items = sorted([(num[(r_, c_)], q, w) for w, q, r_, c_, x in placed if x == dd])
        if not items:
            continue
        p = d.add_paragraph(); rr = p.add_run(name); rr.bold = True; rr.font.color.rgb = RGBColor(0x1F, 0x3A, 0x8A)
        for n, q, w in items:
            d.add_paragraph(f"{n}. {q} ({len(w)} harf)")
    d.add_page_break()
    p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("JAVOBLAR"); r.bold = True; r.font.size = Pt(14)
    d.add_picture(io.BytesIO(crossword_png(grid, placed, filled=True)), width=Cm(width))
    d.paragraphs[-1].alignment = WD_ALIGN_PARAGRAPH.CENTER
    for dd, name in (("a", "Eniga"), ("d", "Bo'yiga")):
        items = sorted([(num[(r_, c_)], w) for w, q, r_, c_, x in placed if x == dd])
        if items:
            d.add_paragraph(f"{name}: " + ", ".join(f"{n}. {w}" for n, w in items))
    out = io.BytesIO(); d.save(out)
    return out.getvalue()


# ================================================================== 🧠 aqliy xarita (graphviz)
PALETTE = ["#6C5CE7", "#00B894", "#E17055", "#0984E3", "#E84393", "#FDCB6E", "#00CEC9", "#D63031"]


def _q(s: str) -> str:
    s = (s or "").replace('"', "'").replace("\\", "/")
    words, line, lines = s.split(), "", []
    for w in words:
        if len(line) + len(w) > 22 and line:
            lines.append(line); line = w
        else:
            line = (line + " " + w).strip()
    if line:
        lines.append(line)
    return "\\n".join(lines[:4])


def mindmap_png(tree: dict) -> bytes:
    center = tree.get("center") or "Mavzu"
    out = ['graph G {', 'graph [layout=twopi, ranksep=2.3, overlap=false, splines=true, bgcolor="white", pad=0.4, dpi=150];',
           'node [fontname="DejaVu Sans", style="filled,rounded", shape=box, penwidth=0, fontcolor="white", margin="0.18,0.1"];',
           'edge [penwidth=3];',
           f'root [label="{_q(center)}", fontsize=26, fillcolor="#2D3436", shape=ellipse, margin="0.3,0.2"];']
    for i, br in enumerate((tree.get("branches") or [])[:8]):
        col = PALETTE[i % len(PALETTE)]
        bid = f"b{i}"
        out.append(f'{bid} [label="{_q(br.get("name", ""))}", fontsize=18, fillcolor="{col}"];')
        out.append(f'root -- {bid} [color="{col}"];')
        for j, ch in enumerate((br.get("children") or [])[:5]):
            cid = f"c{i}_{j}"
            out.append(f'{cid} [label="{_q(ch)}", fontsize=13, fillcolor="white", fontcolor="#2D3436", style="filled,rounded", '
                       f'penwidth=2, color="{col}"];')
            out.append(f'{bid} -- {cid} [color="{col}", penwidth=2];')
    out.append("root [root=true];}")
    r = subprocess.run(["dot", "-Ktwopi", "-Tpng"], input="\n".join(out).encode("utf-8"), capture_output=True, timeout=60)
    if r.returncode != 0 or not r.stdout:
        raise RuntimeError(r.stderr.decode("utf-8", "ignore")[:300])
    return r.stdout


# ================================================================== 📎 PDF
def to_pdf_bytes(data: bytes, name: str) -> bytes:
    n = name.lower()
    if n.endswith(".pdf"):
        return data
    im = Image.open(io.BytesIO(data))
    try:
        from PIL import ImageOps
        im = ImageOps.exif_transpose(im)
    except Exception:
        pass
    im = im.convert("RGB")
    buf = io.BytesIO(); im.save(buf, "PDF", resolution=150)
    return buf.getvalue()


def pdf_merge(files) -> bytes:
    """files: [(bytes, name)] — PDF va rasmlar ketma-ket bitta PDF ga."""
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter()
    for data, name in files:
        r = PdfReader(io.BytesIO(to_pdf_bytes(data, name)))
        for pg in r.pages:
            w.add_page(pg)
    out = io.BytesIO(); w.write(out)
    return out.getvalue()


def pdf_compress(data: bytes, quality: int = 55, max_side: int = 1600) -> bytes:
    from pypdf import PdfReader, PdfWriter
    r = PdfReader(io.BytesIO(data))
    w = PdfWriter(clone_from=r)
    for pg in w.pages:
        try:
            for img in pg.images:
                im = img.image
                if im is None:
                    continue
                if max(im.size) > max_side:
                    im.thumbnail((max_side, max_side))
                if im.mode not in ("RGB", "L"):
                    im = im.convert("RGB")
                img.replace(im, quality=quality)
        except Exception as e:
            logging.info("pdf rasm: %s", e)
        try:
            pg.compress_content_streams()
        except Exception:
            pass
    try:
        w.compress_identical_objects(remove_identicals=True, remove_orphans=True)
    except Exception:
        pass
    out = io.BytesIO(); w.write(out)
    res = out.getvalue()
    return res if len(res) < len(data) else data


# ================================================================== 🖼 fonni olib tashlash (silueta, onnxruntime)
MODEL_URL = os.getenv("BG_MODEL_URL", "https://github.com/danielgatis/rembg/releases/download/v0.0.0/silueta.onnx")
MODEL_DIR = os.getenv("MODEL_DIR", os.path.join(tempfile.gettempdir(), "models"))
_SESS = {}


def _session():
    if "s" in _SESS:
        return _SESS["s"]
    import onnxruntime as ort
    os.makedirs(MODEL_DIR, exist_ok=True)
    path = os.path.join(MODEL_DIR, "silueta.onnx")
    if not os.path.exists(path) or os.path.getsize(path) < 1_000_000:
        tmp = path + ".part"
        urllib.request.urlretrieve(MODEL_URL, tmp)
        os.replace(tmp, path)
    so = ort.SessionOptions(); so.intra_op_num_threads = 2
    _SESS["s"] = ort.InferenceSession(path, so, providers=["CPUExecutionProvider"])
    return _SESS["s"]


def remove_bg(data: bytes, white: bool = False) -> bytes:
    import numpy as np
    from PIL import ImageFilter, ImageOps
    im = ImageOps.exif_transpose(Image.open(io.BytesIO(data))).convert("RGB")
    if max(im.size) > 2000:
        im.thumbnail((2000, 2000))
    sess = _session()
    x = np.asarray(im.resize((320, 320), Image.LANCZOS), dtype=np.float32) / 255.0
    x = (x - np.array([0.485, 0.456, 0.406], dtype=np.float32)) / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    x = x.transpose(2, 0, 1)[None].astype(np.float32)
    pred = sess.run(None, {sess.get_inputs()[0].name: x})[0][0, 0]
    pred = (pred - pred.min()) / max(1e-6, pred.max() - pred.min())
    mask = Image.fromarray((pred * 255).astype("uint8")).resize(im.size, Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.8))
    rgba = im.convert("RGBA"); rgba.putalpha(mask)
    if white:
        bg = Image.new("RGBA", im.size, (255, 255, 255, 255)); bg.alpha_composite(rgba)
        rgba = bg.convert("RGB")
    buf = io.BytesIO(); rgba.save(buf, "PNG")
    return buf.getvalue()
