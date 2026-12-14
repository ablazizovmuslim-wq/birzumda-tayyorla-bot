"""📖 Vikipediya faktlari va 🎬 Wikimedia Commons videolari — avtomatik slayd/ishlar uchun.

wiki_facts(topic, lang) → AI uchun tayanch matn (faktlar to'g'ri bo'lishi uchun).
commons_video(query) → {"mp4": bytes, "poster": bytes} yoki None (qisqa, siqilgan MP4).
add_video_slide(pptx_bytes, title, video, after) → video slayd qo'shilgan PPTX.
"""
import asyncio
import io
import logging
import os
import re
import shutil
import subprocess
import tempfile

WIKI_UA = "BirzumdaTayyorlaBot/1.0 (https://mybirzumda.uz; support: @Birzumda_Support_bot)"
WP_LANGS = {"uz": ["uz", "ru", "en"], "ru": ["ru", "en"], "en": ["en"], "ky": ["ky", "ru", "en"]}
VIDEO_ON = os.getenv("VIDEO_ON", "1") == "1"
MAX_SEC = int(os.getenv("VIDEO_SEC", "40"))


def _clean(t: str) -> str:
    t = re.sub(r"\s+\n", "\n", t or "")
    return re.sub(r"\n{3,}", "\n\n", t).strip()


async def wiki_facts(topic: str, lang: str, limit: int = 3500) -> str:
    """Mavzu bo'yicha Vikipediyadan 1–2 maqola matni (ish tilida, bo'lmasa ruscha/inglizcha)."""
    import aiohttp
    topic = (topic or "").strip()
    if len(topic) < 3:
        return ""
    out = []
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=15), headers={"User-Agent": WIKI_UA}) as ses:
            for wl in WP_LANGS.get(lang, ["en"]):
                api = f"https://{wl}.wikipedia.org/w/api.php"
                async with ses.get(api, params={"action": "query", "format": "json", "list": "search",
                                                "srsearch": topic[:200], "srlimit": "2"}) as r:
                    hits = ((await r.json(content_type=None)).get("query") or {}).get("search") or []
                if not hits:
                    continue
                titles = "|".join(h["title"] for h in hits)
                async with ses.get(api, params={"action": "query", "format": "json", "prop": "extracts", "explaintext": "1",
                                                "exsectionformat": "plain", "titles": titles, "redirects": "1"}) as r:
                    pages = ((await r.json(content_type=None)).get("query") or {}).get("pages", {}).values()
                for p in pages:
                    ex = _clean(p.get("extract", ""))
                    if len(ex) > 200:
                        out.append(f"[{wl}.wikipedia: {p.get('title')}]\n{ex[:limit // 2]}")
                if out:
                    break
    except Exception as e:
        logging.info("wiki_facts %r: %s", topic, e)
    return "\n\n".join(out)[:limit]


# ------------------------------------------------------------------ 🎬 video
async def commons_video(query: str):
    """Commons'dan mavzuga mos video → qisqa MP4 (H.264, 854px, ≤ MAX_SEC s) + poster kadr."""
    if not (VIDEO_ON and query and query.strip() and shutil.which("ffmpeg")):
        return None
    import aiohttp
    from autogen import _relevance  # bir xil moslik tekshiruvi
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrlimit": "15",
              "gsrsearch": query.strip()[:80] + " filetype:video", "prop": "videoinfo|categories", "cllimit": "max",
              "clshow": "!hidden", "viprop": "url|mime|size|derivatives"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90), headers={"User-Agent": WIKI_UA}) as ses:
            async with ses.get("https://commons.wikimedia.org/w/api.php", params=params) as r:
                js = await r.json(content_type=None)
            cands = []
            for p in (js.get("query") or {}).get("pages", {}).values():
                vi = (p.get("videoinfo") or [{}])[0]
                hay = p.get("title", "").replace("_", " ") + " " + " ".join(c.get("title", "") for c in p.get("categories") or [])
                rel = _relevance(query, hay)
                if rel < 0.5:
                    continue
                # eng yengil: 360p/480p transkod (webm) — bo'lmasa asl fayl (≤ 60 MB)
                url = None
                for dv in sorted(vi.get("derivatives") or [], key=lambda x: int(x.get("height") or 9999)):
                    if 300 <= int(dv.get("height") or 0) <= 540:
                        url = dv.get("src"); break
                if not url and (vi.get("size") or 0) <= 60_000_000:
                    url = vi.get("url")
                if url:
                    cands.append((-rel, p.get("index", 99), url))
            for *_, url in sorted(cands)[:2]:
                async with ses.get(url) as r2:
                    if r2.status != 200:
                        continue
                    raw = await r2.content.read(80_000_000)
                res = await asyncio.to_thread(_to_mp4, raw)
                if res:
                    return res
    except Exception as e:
        logging.info("commons_video %r: %s", query, e)
    return None


def _to_mp4(raw: bytes):
    with tempfile.TemporaryDirectory() as d:
        src, mp4, jpg = os.path.join(d, "in"), os.path.join(d, "v.mp4"), os.path.join(d, "p.jpg")
        open(src, "wb").write(raw)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", src, "-t", str(MAX_SEC),
                        "-vf", "scale='min(854,iw)':-2,fps=25", "-c:v", "libx264", "-preset", "veryfast", "-crf", "28",
                        "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k", "-ac", "2", "-movflags", "+faststart", mp4],
                       timeout=240, check=False)
        if not os.path.exists(mp4) or os.path.getsize(mp4) < 20_000:
            return None
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", "1", "-i", mp4, "-frames:v", "1", "-q:v", "3", jpg],
                       timeout=60, check=False)
        if not os.path.exists(jpg):
            return None
        return {"mp4": open(mp4, "rb").read(), "poster": open(jpg, "rb").read()}


def add_video_slide(pptx: bytes, title: str, video: dict, after: int, lang: str = "uz") -> bytes:
    """Tayyor taqdimotga 🎬 video slayd qo'shadi (after — shu tartib raqamli slayddan keyin).
    Fon sifatida qo'shni slaydning to'liq ekranli rasmi ishlatiladi — dizayn buzilmaydi."""
    from pptx import Presentation
    from pptx.dml.color import RGBColor
    from pptx.enum.shapes import MSO_SHAPE
    from pptx.enum.text import PP_ALIGN
    from pptx.util import Emu, Pt
    prs = Presentation(io.BytesIO(pptx))
    W, H = prs.slide_width, prs.slide_height
    ref = prs.slides[min(max(after - 1, 0), len(prs.slides) - 1)]
    layout = prs.slide_layouts[6] if len(prs.slide_layouts) > 6 else prs.slide_layouts[-1]
    s = prs.slides.add_slide(layout)
    for ph in list(s.placeholders):
        ph._element.getparent().remove(ph._element)
    with tempfile.TemporaryDirectory() as d:
        # fon: qo'shni slayddagi to'liq ekranli rasm
        for shp in ref.shapes:
            if shp.shape_type == 13 and shp.width >= W * 0.95 and shp.height >= H * 0.95:
                bg = os.path.join(d, "bg." + (shp.image.ext or "jpg"))
                open(bg, "wb").write(shp.image.blob)
                s.shapes.add_picture(bg, 0, 0, W, H)
                break
        else:
            r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, W, H)
            r.fill.solid(); r.fill.fore_color.rgb = RGBColor(0x1E, 0x15, 0x30); r.line.fill.background()
        # sarlavha paneli
        pan = s.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, int(W * .05), int(H * .05), int(W * .9), int(H * .13))
        pan.fill.solid(); pan.fill.fore_color.rgb = RGBColor(0x14, 0x0F, 0x24); pan.line.fill.background()
        pan.fill.transparency = 0.2  # python-pptx uni e'tiborsiz qoldirishi mumkin — panel baribir o'qiladi
        tf = pan.text_frame; tf.word_wrap = True
        p = tf.paragraphs[0]; p.alignment = PP_ALIGN.LEFT
        r = p.add_run(); r.text = "🎬  " + (title or "Video")[:80]
        r.font.size = Pt(28); r.font.bold = True; r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF); r.font.name = "Arial"
        # video (16:9, markazda)
        vw = int(W * .72); vh = int(vw * 9 / 16)
        if vh > H * .7:
            vh = int(H * .7); vw = int(vh * 16 / 9)
        x, y = int((W - vw) / 2), int(H * .22)
        mp4, jpg = os.path.join(d, "v.mp4"), os.path.join(d, "p.jpg")
        open(mp4, "wb").write(video["mp4"]); open(jpg, "wb").write(video["poster"])
        s.shapes.add_movie(mp4, x, y, vw, vh, poster_frame_image=jpg, mime_type="video/mp4")
        cap = s.shapes.add_textbox(x, y + vh + Emu(60000), vw, Emu(300000))
        cp = cap.text_frame.paragraphs[0]; cp.alignment = PP_ALIGN.RIGHT
        cr = cp.add_run()
        cr.text = {"ru": "Видео: Wikimedia Commons · нажмите ▶ для воспроизведения",
                   "en": "Video: Wikimedia Commons · click ▶ to play"}.get(lang, "Video: Wikimedia Commons · ▶ bosib ko'ring")
        cr.font.size = Pt(11); cr.font.color.rgb = RGBColor(0xE5, 0xE7, 0xEB); cr.font.name = "Arial"
    # joyiga ko'chirish
    lst = prs.slides._sldIdLst
    el = lst[-1]
    lst.remove(el)
    lst.insert(min(after, len(lst)), el)
    out = io.BytesIO(); prs.save(out)
    return out.getvalue()
