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


# ================================================================== 🎥 slayddan video
def slides_video(pages: list, sec: float = 5.0, w: int = 1280, h: int = 720, audio: list | None = None) -> bytes:
    """pages: slaydlar JPEG; audio: har slayd uchun mp3 (ixtiyoriy) — bo'lsa slayd davomiyligi ovozga moslanadi."""
    with tempfile.TemporaryDirectory() as d:
        parts = []
        for i, img in enumerate(pages):
            ip = os.path.join(d, f"s{i:03d}.jpg"); open(ip, "wb").write(img)
            dur = sec
            ap = None
            if audio and i < len(audio) and audio[i]:
                ap = os.path.join(d, f"a{i:03d}.mp3"); open(ap, "wb").write(audio[i])
                pr = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", ap],
                                    capture_output=True, text=True, timeout=30)
                try:
                    dur = max(sec, float(pr.stdout.strip()) + 0.8)
                except ValueError:
                    pass
            vf = (f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:white,format=yuv420p,"
                  f"loop=-1:1,trim=duration={dur:.2f},fade=in:st=0:d=0.4,fade=out:st={dur - 0.4:.2f}:d=0.4")
            op = os.path.join(d, f"p{i:03d}.mp4"); tmp = op + ".tmp.mp4"
            cmd = ["ffmpeg", "-y", "-loglevel", "error", "-framerate", "30", "-i", ip]
            if ap:
                cmd += ["-i", ap, "-filter_complex", f"[0:v]{vf}[v];[1:a]apad=whole_dur={dur:.2f}[a]", "-map", "[v]", "-map", "[a]",
                        "-c:a", "aac", "-b:a", "128k", "-ar", "44100", "-ac", "1"]
            else:
                cmd += ["-f", "lavfi", "-i", "anullsrc=r=44100:cl=mono", "-vf", vf, "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "64k",
                        "-t", f"{dur:.2f}"]
            cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-r", "30", "-t", f"{dur:.2f}", "-movflags", "+faststart", tmp]
            r = subprocess.run(cmd, capture_output=True, timeout=300)
            if r.returncode != 0:
                raise RuntimeError(r.stderr.decode("utf-8", "ignore")[-400:])
            os.replace(tmp, op)
            parts.append(op)
        lst = os.path.join(d, "list.txt")
        open(lst, "w").write("".join(f"file '{p}'\n" for p in parts))
        out = os.path.join(d, "out.mp4")
        r = subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst, "-c", "copy", "-movflags", "+faststart", out],
                           capture_output=True, timeout=300)
        if r.returncode != 0:
            raise RuntimeError(r.stderr.decode("utf-8", "ignore")[-400:])
        return open(out, "rb").read()


# ================================================================== 🔊 matnni ovozga (edge-tts, bepul)
VOICES = {"uz": "uz-UZ-MadinaNeural", "ru": "ru-RU-SvetlanaNeural", "en": "en-US-JennyNeural", "kk": "kk-KZ-AigulNeural",
          "ky": "ru-RU-SvetlanaNeural", "tg": "ru-RU-SvetlanaNeural"}


def guess_lang(t: str) -> str:
    cy = sum(1 for ch in t if "а" <= ch.lower() <= "я" or ch.lower() in "ёўғқҳ")
    la = sum(1 for ch in t if "a" <= ch.lower() <= "z")
    if cy > la:
        return "uz" if any(ch in t.lower() for ch in "ўғқҳ") else "ru"
    low = t.lower()
    uzw = sum(low.count(x) for x in ("o‘", "g‘", "o'", "g'", " va ", "lar", "ning", "sh", "ch"))
    return "uz" if uzw >= 3 else "en"


async def tts(text: str, lang: str | None = None) -> bytes:
    import edge_tts
    voice = VOICES.get(lang or guess_lang(text), VOICES["uz"])
    com = edge_tts.Communicate(text[:6000], voice, rate="-5%")
    buf = bytearray()
    async for ch in com.stream():
        if ch["type"] == "audio":
            buf += ch["data"]
    if not buf:
        raise RuntimeError("tts bo'sh")
    return bytes(buf)


# ================================================================== 📊 Excel → grafikli slayd (tahrirlanadigan PowerPoint diagrammalari)
def excel_tables(data: bytes, name: str, max_rows: int = 40) -> list:
    """[(varaq nomi, sarlavhalar, qatorlar)] — birinchi ustun kategoriya, qolganlari sonlar."""
    rows_all = []
    if name.lower().endswith(".csv"):
        import csv
        txt = data.decode("utf-8-sig", "ignore")
        rows_all.append(("Jadval", [r for r in csv.reader(io.StringIO(txt))]))
    else:
        from openpyxl import load_workbook
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        for ws in wb.worksheets[:6]:
            rows_all.append((ws.title, [list(r) for r in ws.iter_rows(values_only=True)]))
    out = []
    for title, rows in rows_all:
        rows = [r for r in rows if r and any(v not in (None, "") for v in r)]
        if len(rows) < 2:
            continue
        head = [str(v).strip() if v is not None else "" for v in rows[0]]
        body = rows[1:max_rows + 1]
        ncol = len(head)

        def num(v):
            if isinstance(v, (int, float)):
                return float(v)
            try:
                return float(str(v).replace(" ", "").replace(",", ".").replace("%", ""))
            except (ValueError, TypeError):
                return None
        numeric = [j for j in range(1, ncol) if sum(1 for r in body if j < len(r) and num(r[j]) is not None) >= max(2, len(body) * 0.6)]
        if not numeric:
            continue
        cats = [str(r[0]) if r and r[0] is not None else "" for r in body]
        series = [(head[j] or f"Ustun {j + 1}", [num(r[j]) if j < len(r) and num(r[j]) is not None else 0.0 for r in body]) for j in numeric[:5]]
        out.append((title, head[0] or "", cats, series))
    return out


def excel_text(tables) -> str:
    lines = []
    for title, h0, cats, series in tables:
        lines.append(f"## {title}")
        lines.append(" | ".join([h0] + [s[0] for s in series]))
        for i, c in enumerate(cats[:40]):
            lines.append(" | ".join([c] + [f"{s[1][i]:g}" for s in series]))
    return "\n".join(lines)[:12000]


def excel_deck(tables, title: str, insights: list | None = None) -> bytes:
    from pptx import Presentation
    from pptx.chart.data import CategoryChartData
    from pptx.dml.color import RGBColor
    from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.util import Emu, Pt
    prs = Presentation(); prs.slide_width, prs.slide_height = Emu(12192000), Emu(6858000)
    W, H = prs.slide_width, prs.slide_height
    BL = RGBColor(0x1F, 0x3A, 0x8A); AC = RGBColor(0x63, 0x66, 0xF1)
    blank = prs.slide_layouts[6]

    def bar(sl, text, size=30):
        r = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, Emu(1000000)); r.fill.solid(); r.fill.fore_color.rgb = BL; r.line.fill.background()
        tb = sl.shapes.add_textbox(Emu(450000), Emu(180000), W - Emu(900000), Emu(700000)).text_frame
        tb.word_wrap = True; p = tb.paragraphs[0]; p.text = text; p.font.size = Pt(size); p.font.bold = True; p.font.color.rgb = RGBColor(255, 255, 255)

    sl = prs.slides.add_slide(blank)
    bg = sl.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H); bg.fill.solid(); bg.fill.fore_color.rgb = BL; bg.line.fill.background()
    tb = sl.shapes.add_textbox(Emu(800000), Emu(2300000), W - Emu(1600000), Emu(2000000)).text_frame; tb.word_wrap = True
    p = tb.paragraphs[0]; p.text = title; p.font.size = Pt(44); p.font.bold = True; p.font.color.rgb = RGBColor(255, 255, 255)
    p = tb.add_paragraph(); p.text = "Ma'lumotlar tahlili · diagrammalar"; p.font.size = Pt(22); p.font.color.rgb = RGBColor(0xC7, 0xD2, 0xFE)
    palette = [RGBColor(0x63, 0x66, 0xF1), RGBColor(0x10, 0xB9, 0x81), RGBColor(0xF5, 0x9E, 0x0B), RGBColor(0xEF, 0x44, 0x44), RGBColor(0x0E, 0xA5, 0xE9)]
    for tname, h0, cats, series in tables:
        for kind in ("main", "pie"):
            if kind == "pie" and not (len(series) == 1 and 2 <= len(cats) <= 8 and all(v >= 0 for v in series[0][1])):
                continue
            sl = prs.slides.add_slide(blank)
            bar(sl, f"{tname}" + (f" — {series[0][0]}" if len(series) == 1 else ""))
            cd = CategoryChartData(); cd.categories = cats
            for sname, vals in series:
                cd.add_series(sname, vals)
            if kind == "pie":
                ct = XL_CHART_TYPE.PIE
            elif len(cats) > 12:
                ct = XL_CHART_TYPE.LINE_MARKERS
            else:
                ct = XL_CHART_TYPE.COLUMN_CLUSTERED
            gf = sl.shapes.add_chart(ct, Emu(500000), Emu(1250000), W - Emu(1000000), H - Emu(1600000), cd)
            ch = gf.chart
            ch.has_legend = len(series) > 1 or kind == "pie"
            if ch.has_legend:
                ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(14)
            if kind == "pie":
                pl = ch.plots[0]; pl.has_data_labels = True; pl.data_labels.number_format = '0%'; pl.data_labels.show_percentage = True
                pl.data_labels.show_value = False; pl.data_labels.font.size = Pt(14)
                for i, pt in enumerate(pl.series[0].points):
                    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = palette[i % len(palette)]
            else:
                for i, s_ in enumerate(ch.series):
                    if ct == XL_CHART_TYPE.LINE_MARKERS:
                        s_.format.line.color.rgb = palette[i % len(palette)]; s_.format.line.width = Pt(3)
                    else:
                        s_.format.fill.solid(); s_.format.fill.fore_color.rgb = palette[i % len(palette)]
                ch.category_axis.tick_labels.font.size = Pt(12); ch.value_axis.tick_labels.font.size = Pt(12)
                if len(cats) <= 10 and len(series) <= 2:
                    pl = ch.plots[0]; pl.has_data_labels = True; pl.data_labels.font.size = Pt(11)
    if insights:
        sl = prs.slides.add_slide(blank); bar(sl, "Xulosa va asosiy kuzatuvlar")
        tb = sl.shapes.add_textbox(Emu(700000), Emu(1350000), W - Emu(1400000), H - Emu(1700000)).text_frame; tb.word_wrap = True
        for i, t in enumerate(insights[:7]):
            p = tb.paragraphs[0] if i == 0 else tb.add_paragraph()
            p.text = "• " + t; p.font.size = Pt(20); p.space_after = Pt(10); p.font.color.rgb = RGBColor(0x1F, 0x29, 0x37)
    out = io.BytesIO(); prs.save(out)
    return out.getvalue()
