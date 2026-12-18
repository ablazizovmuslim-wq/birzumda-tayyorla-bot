"""🤖 Avtomatik bajarish: to'lov tasdiqlangach ishni Claude API orqali yozib, PPTX/DOCX qilib yig'adi.

Kerak: ANTHROPIC_API_KEY (Railway Variables). Model: AUTO_MODEL (standart claude-sonnet-5-5).
"""
import asyncio
import base64
import contextvars
import io
import json
import logging
import math
import os
import re
from datetime import datetime
from pathlib import Path

import aiohttp
from PIL import Image

import art_design as AD
import media as MD
import classic_design as CD
import plain_design as PD
import subject_design as SD

from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

from docx import Document as DocxDocument
from docx.enum.section import WD_SECTION
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn as dqn
from docx.shared import Cm, Pt as DPt, RGBColor as DRGB

BASE = Path(__file__).resolve().parent
API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
MODEL = os.getenv("AUTO_MODEL", "claude-sonnet-5-5")
API_URL = "https://api.anthropic.com/v1/messages"
# $ / 1M token (Claude Sonnet 5.5). Boshqa model qo'yilsa — AUTO_PRICE_IN / AUTO_PRICE_OUT
PRICE_IN = float(os.getenv("AUTO_PRICE_IN", "2"))
PRICE_OUT = float(os.getenv("AUTO_PRICE_OUT", "10"))
_COST = contextvars.ContextVar("auto_cost", default=None)


def cost_tracker() -> list:
    """Shu vazifa ichidagi barcha so'rovlar narxini yig'adi: [dollar]."""
    acc = [0.0]
    _COST.set(acc)
    return acc

# Avtomatik qilinadigan xizmatlar (qolganlari — qo'lda)
AUTO_SERVICES = {
    "s": {"taqdimot": "slides", "mustaqil": "paper", "kurs": "paper", "maqola": "article", "amaliy": "paper", "referat": "paper", "bmi": "slides", "bmireja": "bmiplan"},
    "t": {"dars": "slides", "tadbir": "slides", "dissertatsiya": "slides", "bmi": "slides", "bmireja": "bmiplan", "maqola": "article", "test": "test", "ishlanma": "lesson"},
}

# n: name, bg, a1, a2, text, muted, card, card_alpha, border, light, title_font
THEMES = {  # 1–12 Start · 13–22 Professional · 23–37 Premium
    1: ("Oq Klassik", "FAFAF7", "1F3A68", "C8A24A", "1B2333", "5E6675", "FFFFFF", 92, "D9DEE8", True, "Arial"),
    2: ("Moviy Osmon", "F3F8FF", "1E6FE0", "38B6FF", "13233D", "56657E", "FFFFFF", 92, "CFE0F7", True, "Arial"),
    3: ("Yashil Bahor", "F4FBF5", "1F8A4C", "8BC34A", "14261A", "566B5C", "FFFFFF", 92, "CFE8D6", True, "Arial"),
    4: ("Pushti Pastel", "FFF6F9", "D6336C", "F59FBF", "34202A", "7A5E69", "FFFFFF", 92, "F4D4DF", True, "Arial"),
    5: ("Quyoshli Sariq", "FFFBEF", "C98A00", "F2B705", "2B2310", "6E6447", "FFFFFF", 92, "F0E2B8", True, "Arial"),
    6: ("Lavanda", "F8F6FF", "6A4BC4", "A88BEB", "231C3A", "675F80", "FFFFFF", 92, "DDD5F5", True, "Arial"),
    7: ("Kulrang Minimal", "F5F5F4", "2F3437", "8A8F93", "1C1F21", "64696D", "FFFFFF", 92, "DDDEDC", True, "Arial"),
    8: ("Akademik Ko'k", "F4F6FA", "14306B", "D4A017", "141C2E", "586276", "FFFFFF", 94, "D4DAE6", True, "Arial"),
    9: ("Shaftoli", "FFF7F2", "E0683A", "F4A261", "33221A", "7A6156", "FFFFFF", 92, "F3DACD", True, "Arial"),
    10: ("Yalpiz", "F2FBF9", "11998E", "38EF7D", "11302B", "53716B", "FFFFFF", 92, "CDEDE6", True, "Arial"),
    11: ("Qizil Klassik", "FCF8F7", "B3261E", "E57373", "2A1716", "6F5D5B", "FFFFFF", 92, "EED6D3", True, "Arial"),
    12: ("Tungi Minimal", "121417", "8AB4F8", "C3D9FF", "EEF2F7", "A3ABB6", "1C2026", 90, "2E343D", False, "Arial"),
    13: ("Binafsha Neon", "07050D", "C9A6FF", "FF5FC8", "F4EEFF", "B9AECB", "1C142C", 72, "B48CFF", False, "Arial"),
    14: ("Ko'k Kosmos", "030914", "5CC8FF", "00F0FF", "EAF6FF", "9FB6CF", "0A1830", 72, "5CC8FF", False, "Arial"),
    15: ("Yashil Zumrad", "03100B", "4BF0A0", "C8FF6B", "EAFFF3", "9CC9B2", "082218", 72, "4BF0A0", False, "Arial"),
    16: ("Qizil Olov", "0D0505", "FF6A3D", "FFC24B", "FFF1EC", "D7AFA6", "280E0C", 72, "FF6A3D", False, "Arial"),
    17: ("Firuza Neon", "021012", "2EE6D6", "7AF7FF", "E8FFFD", "9CC7C4", "06201F", 72, "2EE6D6", False, "Arial"),
    18: ("Pushti Neon", "0F0510", "FF5CC8", "FFB3E6", "FFEFFA", "D3AFC6", "2A0E26", 72, "FF5CC8", False, "Arial"),
    19: ("Sariq Elektr", "0D0B02", "FFE14D", "FFA600", "FFFBE6", "D2C9A0", "241F08", 72, "FFE14D", False, "Arial"),
    20: ("Kiber Ko'k-Pushti", "070616", "6C8CFF", "FF4FD8", "F0F2FF", "AEB4D6", "141535", 72, "6C8CFF", False, "Arial"),
    21: ("Oq Premium", "F7F5FC", "7B2CBF", "FF4FD8", "16121F", "6B6478", "FFFFFF", 80, "7B2CBF", True, "Arial"),
    22: ("Pastel Orzu", "FFF4FA", "FF6FB5", "6C8CFF", "2F2448", "7A6E93", "FFFFFF", 66, "FF6FB5", True, "Arial"),
    23: ("Oltin Lyuks", "0A0907", "F5D27A", "C99A2E", "F7EEDB", "C9BB9C", "1E1A12", 75, "F5D27A", False, "Arial"),
    24: ("Aurora", "0A0618", "FF8AD8", "7FE3FF", "FFFFFF", "D5CCEA", "FFFFFF", 12, "FFFFFF", False, "Arial"),
    25: ("Qora Olmos", "060607", "E6E8EE", "9AA3B5", "F5F6F8", "A9AEB8", "16171A", 80, "C9CED8", False, "Arial"),
    26: ("Zumrad Lyuks", "03110C", "E9C46A", "2A9D8F", "F1F7F2", "A8C2B5", "0B2219", 78, "E9C46A", False, "Arial"),
    27: ("Yoqut", "120307", "F2C46D", "E0245E", "FFF1F4", "D6AAB4", "2A0A12", 78, "F2C46D", False, "Arial"),
    28: ("Safir", "030818", "E8C36A", "3D7BFF", "EEF3FF", "A6B4D4", "0C1631", 78, "E8C36A", False, "Arial"),
    29: ("Shimoliy Yog'du", "020B10", "7CFFCB", "B67CFF", "EFFFF9", "A7C7C0", "0A1D22", 72, "7CFFCB", False, "Arial"),
    30: ("Kosmik Tumanlik", "07030F", "FF9EE5", "8FB8FF", "F7F1FF", "C5B8DA", "1A1030", 70, "FF9EE5", False, "Arial"),
    31: ("Marmar Oq", "FBFAF7", "A67C2E", "C9A45C", "1F1A12", "6E6452", "FFFFFF", 90, "D9C49A", True, "Arial"),
    32: ("Quyosh Botishi", "120709", "FFB86B", "FF5E7E", "FFF4EC", "E0BFB4", "2A1214", 72, "FFB86B", False, "Arial"),
    33: ("Atirgul Oltin", "14080C", "F2B8A2", "E36F8C", "FFF2F0", "D9B3B0", "2A1017", 78, "F2B8A2", False, "Arial"),
    34: ("Okean Chuqurligi", "02121A", "7FE7F2", "3D9BFF", "EAFDFF", "9EC6CF", "06222E", 76, "7FE7F2", False, "Arial"),
    35: ("Sakura", "FFF7F9", "C2185B", "F48FB1", "2B1520", "7A5A66", "FFFFFF", 88, "F2B6C8", True, "Arial"),
    36: ("Ametist Deko", "0D0716", "E6C27A", "A06CFF", "F6EEFF", "BFB2D6", "1C1030", 78, "E6C27A", False, "Arial"),
    37: ("Shampan", "FBF6EE", "A07A35", "D9B46A", "221A0E", "6E604A", "FFFFFF", 90, "DCC596", True, "Arial"),
}
TIER = {n: ('start' if n <= 12 else 'pro' if n <= 22 else 'premium') for n in THEMES}
# 38–150: tools/make_templates.py yaratgan shablonlar (har bir daraja jami 50 ta)
THEME_MOTIF: dict = {}
ART_THEMES: dict = {}  # 🖼 art shablonlar: raqam → {fam, tier, hue, deco}
try:
    for _n, _e in json.loads((BASE / "themes_extra.json").read_text(encoding="utf-8")).items():
        _p = _e["pal"]
        THEMES[int(_n)] = (_e["names"]["uz"], _p["bg"], _p["a1"], _p["a2"], _p["tx"], _p["mu"], _p["card"], _p["ca"],
                           _p["border"], _p["light"], "Arial")
        TIER[int(_n)] = _e["tier"]
        THEME_MOTIF[int(_n)] = _e["motif"]
        if _e.get("art"):
            ART_THEMES[int(_n)] = _e["art"]
except Exception as _ex:  # fayl bo'lmasa — 37 ta eski shablon bilan ishlayveradi
    logging.warning("themes_extra.json: %s", _ex)
TIER_RANK = {"start": 1, "pro": 2, "premium": 3}
DEFAULT_THEME = 13

LANG_NAMES = {"uz": "o'zbek (lotin yozuvida)", "ru": "rus", "en": "ingliz", "ky": "qirg'iz (kirill yozuvida)", "kk": "qozoq (kirill yozuvida)", "tg": "tojik (kirill yozuvida)"}
WORDS_PER_PAGE = 260  # Times New Roman 14, 1.5 interval


class AutoError(Exception):
    pass


def enabled() -> bool:
    return bool(API_KEY)


def kind_for(o) -> str | None:
    if (o["turtle"] if "turtle" in o.keys() else ""):
        return None  # toshbaqa o'qituvchi — qo'lda
    if (o["qty"] or 1) > 1:
        return None  # guruh buyurtmasi — qo'lda
    return AUTO_SERVICES.get(o["audience"], {}).get(o["service"])


# ------------------------------------------------------------------ Claude API
# ---- JSON sxemalari (structured outputs): API javobni aynan shu tuzilishda, doim to'g'ri JSON qilib beradi.
# Claude Sonnet 5.5 majburiy tool_choice'ni qo'llamaydi, shuning uchun output_config.format ishlatiladi.
def _o(props: dict) -> dict:
    return {"type": "object", "properties": props, "required": list(props), "additionalProperties": False}


_S, _N, _I, _B = {"type": "string"}, {"type": "number"}, {"type": "integer"}, {"type": "boolean"}


def _arr(x):
    return {"type": "array", "items": x}


def _null(x):
    return {"anyOf": [x, {"type": "null"}]}


SLIDES_SCHEMA = _o({
    "cover": _o({k: _S for k in ("university", "author", "group", "teacher", "city")}),
    "kicker": _S, "title": _S, "subtitle": _S, "plan": _arr(_S),
    "slides": _arr(_o({
        "layout": {"type": "string", "enum": ["cards", "bullets", "stat", "timeline", "quote", "compare", "photo", "callout", "chart"]},
        "title": _S, "points": _arr(_o({"h": _S, "t": _S})),
        "stat": _o({"value": _S, "label": _S, "text": _S}), "quote": _o({"text": _S, "author": _S}),
        "image": _I, "img_query": _S, "notes": _S,
        "chart": _o({"type": {"type": "string", "enum": ["bar", "pie", "line", "none"]}, "title": _S, "unit": _S,
                     "labels": _arr(_S), "values": _arr(_N)})})),
    "cover_query": _S,
    "conclusion": _arr(_S), "thanks": _S, "sources": _arr(_S),
})
OUTLINE_SCHEMA = _o({
    "cover": _o({k: _S for k in ("ministry", "university", "faculty", "author", "group", "teacher", "subject", "city")}),
    "work_type": _S, "title": _S,
    "sections": _arr(_o({"heading": _S, "subs": _arr(_S), "share": _N, "img_query": _S, "img_cap": _S})),
    "references": _arr(_S),
})
BLOCKS_SCHEMA = _o({"blocks": _arr({"anyOf": [_o({"h": _S}), _o({"p": _S}), _o({"cap": _S, "table": _arr(_arr(_S))}),
                                               _o({"q": _S, "a": _arr(_S), "c": _S})]})})
CHEQUE_SCHEMA = _o({
    "is_receipt": _B, "success": _null(_B), "amount": _null(_I), "recipient_card_last4": _null(_S),
    "recipient_name": _null(_S), "datetime": _null(_S), "edited_signs": _B,
})


async def claude(system: str, content, max_tokens: int = 8000, retries: int = 2, schema: dict | None = None) -> str:
    """Claude API. schema berilsa — javob shu JSON sxema bo'yicha (structured outputs), shuning uchun JSON doim to'g'ri:
    matn ichidagi qo'shtirnoqlar endi uni buzmaydi."""
    if not API_KEY:
        raise AutoError("ANTHROPIC_API_KEY yo'q")
    headers = {"x-api-key": API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    last = None
    for attempt in range(retries + 1):
        body = {"model": MODEL, "max_tokens": max_tokens, "system": system,
                "messages": [{"role": "user", "content": content}]}
        if schema:
            body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
        try:
            async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=420)) as s:
                async with s.post(API_URL, json=body, headers=headers) as r:
                    data = await r.json(content_type=None)
                    if r.status == 200:
                        u = data.get("usage") or {}
                        acc = _COST.get()
                        if acc is not None:
                            tin = u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0) + u.get("cache_read_input_tokens", 0)
                            acc[0] += tin * PRICE_IN / 1e6 + u.get("output_tokens", 0) * PRICE_OUT / 1e6
                        if data.get("stop_reason") == "max_tokens":
                            # javob sig'madi — kesilgan JSON ishlamaydi, ko'proq joy berib qayta so'raymiz
                            last = AutoError("Javob juda uzun bo'lib kesildi")
                            max_tokens = min(int(max_tokens * 1.6), 32000)
                            continue
                        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
                        if not text.strip():
                            last = AutoError(f"Bo'sh javob ({data.get('stop_reason')})")
                            continue
                        return text
                    err = (data.get("error") or {}).get("message", str(data))[:300]
                    last = AutoError(f"API {r.status}: {err}")
                    if r.status == 400 and schema and any(w in err.lower() for w in ("output_config", "schema", "format")):
                        # sxema qabul qilinmasa — oddiy JSON so'rovga qaytamiz (zaxira yo'l)
                        logging.warning("Structured outputs rad etildi: %s — oddiy JSON bilan davom", err)
                        schema = None
                        system += ("\n\nFaqat bitta to'g'ri JSON obyekt qaytar. Matn ichida qo'shtirnoq kerak bo'lsa faqat «» ishlat, "
                                   "hech qachon \" belgisini ishlatma.")
                        continue
                    if r.status in (400, 401, 403, 404):  # qayta urinishdan foyda yo'q (balans, kalit, model)
                        if "credit" in err.lower() or "balance" in err.lower():
                            raise AutoError("BALANS: API balansi tugagan — platform.claude.com da to'ldiring")
                        raise last
        except AutoError:
            raise
        except Exception as e:  # tarmoq
            last = AutoError(f"Tarmoq: {e}")
        await asyncio.sleep(4 * (attempt + 1))
    raise last


def parse_json(txt: str):
    t = txt.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    if a < 0 or b < 0:
        raise AutoError("Javobda JSON yo'q")
    try:
        return json.loads(t[a:b + 1])
    except json.JSONDecodeError as e:
        raise AutoError(f"JSON xato: {e}")


# ------------------------------------------------------------------ buyurtma ma'lumotlari
def brief_dict(o) -> dict:
    try:
        return {k: v for k, v in json.loads(o["brief"] or "[]")}
    except Exception:
        return {}


def work_lang(o, client_lang: str) -> str:
    w = (brief_dict(o).get("wlang") or "").lower()
    if any(x in w for x in ("qirg", "кырг", "kyrgyz", "киргиз", "қырғ")):
        return "ky"
    if any(x in w for x in ("qozoq", "казах", "kazakh", "қазақ", "казак", "қазоқ")):
        return "kk"
    if any(x in w for x in ("tojik", "тадж", "tajik", "тоҷик", "тажик", "тәжік")):
        return "tg"
    if any(x in w for x in ("rus", "рус", "russian", "орус")):
        return "ru"
    if any(x in w for x in ("ingl", "англ", "english")):
        return "en"
    if any(x in w for x in ("o'zb", "узб", "uzbek", "өзбек")):
        return "uz"
    return client_lang if client_lang in LANG_NAMES else "uz"


PKG_MAX = {"start": 12, "pro": 22, "premium": 37}
PKG_DEFAULT = {"start": 2, "pro": 13, "premium": 23}


def theme_no(o, key: str) -> int:
    """Mijoz tanlagan shablon raqami; paketidan yuqori shablon bo'lsa — paket standarti."""
    pkg = (o["package"] or "") if "package" in o.keys() else ""
    if pkg in ("start", "pro") and "[💎 3D]" in ((o["details"] or "") if "details" in o.keys() else ""):
        pkg = "premium"  # 🔥 kunlik obunachi — Premium 3D shablonlar ochiq
    m = re.search(r"№\s*(\d{1,3})", brief_dict(o).get(key, ""))
    n = int(m.group(1)) if m and int(m.group(1)) in THEMES else 0
    if n and pkg in TIER_RANK and TIER_RANK[TIER.get(n, "premium")] > TIER_RANK[pkg]:
        n = 0  # paketidan yuqori shablon
    if not n and key == "style":
        n = PKG_DEFAULT.get(pkg, DEFAULT_THEME)
    return n


def plain_color(o) -> str:
    """Oddiy paket rangi: mijoz tanlagan rang (so'rovnoma), bo'lmasa qo'shimcha istaklardan, bo'lmasa buyurtma raqamiga qarab."""
    bd = brief_dict(o)
    for t in (bd.get("style"), bd.get("extra"), o["details"] if "details" in o.keys() else ""):
        k = PD.find(t or "")
        if k:
            return k
    return PD.ORDER[(o["id"] if "id" in o.keys() else 0) % len(PD.ORDER)]


def deck_design(o) -> tuple:
    """(shablon №, fan yo'nalishi, daraja). Mijoz aniq shablon tanlamagan bo'lsa — 🎯 fanga mos dizayn."""
    pkg = (o["package"] or "") if "package" in o.keys() else ""
    if pkg == "oddiy":
        return 0, None, "oddiy"
    tier = pkg if pkg in ("start", "pro", "premium") else "pro"
    bd = brief_dict(o)
    if re.search(r"№\s*\d", bd.get("style", "")):
        return theme_no(o, "style"), None, tier
    st = bd.get("style") or ""
    subj = SD.detect(st.split("—", 1)[1] if "—" in st else "", bd.get("subject"), o["topic"] if "topic" in o.keys() else "", bd.get("extra"))
    if subj:
        return 0, subj, tier
    return theme_no(o, "style"), None, tier


def order_context(o, svc_name: str, files_note: str) -> str:
    b = brief_dict(o)
    lines = [f"Ish turi: {svc_name}", f"Paket: {o['package'] or '-'}", f"Mavzu: {o['topic']}"]
    if o["details"]:
        lines.append(f"Mijoz qo'shimcha yozgan: {o['details']}")
    labels = {"subject": "Fan", "slides": "Slaydlar soni", "pages": "Hajmi (bet)", "wlang": "Ish tili", "title": "Titul ma'lumotlari",
              "plan": "Reja", "format": "Rasmiylashtirish", "grade": "Kurs/sinf", "count": "Hajm", "extra": "Qo'shimcha istaklar",
              "who": "Kim uchun", "sections": "Bo'limlar", "free": "Batafsil"}
    for k, v in b.items():
        if k in labels:
            lines.append(f"{labels[k]}: {v}")
    if files_note:
        lines.append(files_note)
    return "\n".join(lines)


ROLE_NAME = {"src": "MANBA (kitob/darslik — mazmun shundan olinsin)",
             "smp": "NAMUNA (tuzilishi va uslubi shunga o'xshatilsin)",
             "task": "TOPSHIRIQ SHARTI"}
SRC_CHARS = 60000   # manba kitobdan Claude'ga beriladigan matn chegarasi (~20k token)
SMP_CHARS = 15000


def _words(topic: str) -> list:
    """Mavzudagi kalit so'zlar o'zagi (5 harf) — kitobdan kerakli bobni topish uchun."""
    t = re.sub(r"[ʻʼ‘’`'´]", "'", (topic or "").lower())
    stop = {"haqida", "uning", "ularning", "hamda", "bilan", "uchun", "tushuncha", "tushunchasi", "asoslari"}
    return list({w[:5] for w in re.findall(r"[a-zа-яёўқғҳ']{4,}", t) if w not in stop})


def _norm(txt: str) -> str:
    return re.sub(r"[ʻʼ‘’`'´]", "'", txt.lower())


def pick_pages(pages: list, topic: str, limit: int) -> tuple:
    """Kitob sahifalaridan mavzuga eng mos ketma-ket bo'lakni tanlaydi → (matn, izoh)."""
    full = sum(len(x) for x in pages)
    if full <= limit:
        return "\n".join(f"[{i}-bet] {x}" for i, x in enumerate(pages, 1)), f"to'liq ({len(pages)} bet)"
    keys = _words(topic)
    low = [_norm(x) for x in pages]
    n = len(pages)
    score = [0.0] * n
    for k in keys:  # kam uchraydigan so'z og'irroq (IDF): «badiiy» har betda bor, «metafora» — faqat o'z bobida
        cnt = [x.count(k) for x in low]
        df = sum(1 for v in cnt if v)
        if not df or df > n * 0.5:
            continue
        w = math.log(n / df)
        for i, v in enumerate(cnt):
            score[i] += w * min(v, 6)
    best, bi, bj = -1, 0, 0
    for i in range(len(pages)):  # chegaraga sig'adigan eng "zich" oynani topamiz
        tot, sc, j = 0, 0, i
        while j < len(pages) and tot + len(pages[j]) <= limit:
            tot += len(pages[j]); sc += score[j]; j += 1
        if sc > best:
            best, bi, bj = sc, i, j
    if best <= 0:  # mavzu topilmadi — boshidan
        bi, bj, tot = 0, 0, 0
        while bj < len(pages) and tot + len(pages[bj]) <= limit:
            tot += len(pages[bj]); bj += 1
    txt = "\n".join(f"[{i + 1}-bet] {pages[i]}" for i in range(bi, max(bj, bi + 1)))
    return txt[:limit], f"{len(pages)} betdan {bi + 1}–{max(bj, bi + 1)}-betlar (mavzuga eng mos qism)"


def pdf_pages(data: bytes) -> list:
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    out = []
    for pg in r.pages:
        try:
            out.append(re.sub(r"[ \t]+", " ", pg.extract_text() or "").strip())
        except Exception:
            out.append("")
    return out


def pptx_text(data: bytes) -> str:
    prs = Presentation(io.BytesIO(data))
    rows = []
    for i, sl in enumerate(prs.slides, 1):
        parts = [sh.text_frame.text.strip() for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip()]
        rows.append(f"--- {i}-slayd ---\n" + "\n".join(parts))
    return f"(jami {len(prs.slides)} ta slayd)\n" + "\n".join(rows)


async def collect_files(bot, o, max_images: int = 8):
    """Mijoz fayllari: rasmlar (baytlar), PDF (base64 yoki matn), Word/PowerPoint/TXT matni.
    Har bir fayl roli: src — manba kitob, smp — namuna, task — topshiriq sharti."""
    try:
        files = json.loads(o["files"] or "[]")
    except Exception:
        files = []
    images, blocks, texts = [], [], []
    topic = o["topic"] or ""
    for f in files:
        try:
            if f["type"] == "video":
                continue
            buf = io.BytesIO()
            await bot.download(f["id"], destination=buf)
            data = buf.getvalue()
            name = (f.get("name") or "").lower()
            role = f.get("role") or ""
            head = f"Mijoz fayli «{f.get('name') or 'fayl'}»" + (f" — {ROLE_NAME[role]}" if role in ROLE_NAME else "")
            if f.get("cap"):
                head += f" (izohi: {f['cap']})"
            lim = SRC_CHARS if role == "src" else SMP_CHARS
            if f["type"] == "photo" or f.get("img"):
                im = Image.open(io.BytesIO(data)).convert("RGB")
                im.thumbnail((1600, 1600))
                out = io.BytesIO(); im.save(out, "JPEG", quality=88)
                cap = f.get("cap", "")
                if role == "smp":
                    cap = ("NAMUNA — slaydga qo'yma, faqat dizayn/tuzilishini o'xshat. " + cap).strip()
                elif role in ("src", "task"):
                    cap = (("KITOB SAHIFASI — slaydga qo'yma, matnini manba sifatida o'qi. " if role == "src"
                            else "TOPSHIRIQ SHARTI — slaydga qo'yma. ") + cap).strip()
                images.append({"bytes": out.getvalue(), "cap": cap, "w": im.width, "h": im.height})
            elif name.endswith(".pdf"):
                pages = pdf_pages(data)
                if sum(len(x) for x in pages) > 300:  # matn qatlami bor
                    txt, how = pick_pages(pages, topic, lim)
                    texts.append((role, f"{head}, {how}:\n{txt}"))
                elif len(data) < 8_000_000 and len(pages) <= 90:  # skaner — Claude o'zi o'qiydi
                    blocks.append({"type": "text", "text": head + ":"})
                    blocks.append({"type": "document", "source": {"type": "base64", "media_type": "application/pdf",
                                                                  "data": base64.b64encode(data).decode()}})
                else:
                    logging.warning("PDF skaner va juda katta — o'qib bo'lmadi: %s", name)
            elif name.endswith(".docx"):
                d = DocxDocument(io.BytesIO(data))
                paras = [p.text for p in d.paragraphs if p.text.strip()]
                chunks = ["\n".join(paras[i:i + 25]) for i in range(0, len(paras), 25)]  # ~1 bet
                txt, how = pick_pages(chunks, topic, lim)
                texts.append((role, f"{head} (Word), {how}:\n{txt}"))
            elif name.endswith(".pptx"):
                texts.append((role, f"{head} (PowerPoint):\n{pptx_text(data)[:lim]}"))
            elif name.endswith(".txt"):
                t = data.decode("utf-8", "ignore")
                chunks = [t[i:i + 2500] for i in range(0, len(t), 2500)]
                txt, how = pick_pages(chunks, topic, lim)
                texts.append((role, f"{head}, {how}:\n{txt}"))
        except Exception as e:
            logging.warning("Mijoz fayli o'qilmadi: %s", e)
    order = {"src": 0, "task": 1, "smp": 2}
    texts.sort(key=lambda x: order.get(x[0], 3))  # manba kitob birinchi — bo'limlarga ham shu beriladi
    return images, blocks, texts


def role_rules(files_json) -> str:
    """Mijoz fayl rollariga qarab Claude uchun qat'iy ko'rsatmalar."""
    try:
        roles = {f.get("role") for f in json.loads(files_json or "[]")}
    except Exception:
        roles = set()
    r = []
    if "src" in roles:
        r.append("MANBA fayl berilgan: ishning mazmuni, ta'riflar, tasniflar, misollar va mualliflar AYNAN shu manbadan olinsin "
                 "(mavzuga tegishli bobidan). O'zingdan boshqa fakt qo'shma. Matnni so'zma-so'z ko'chirma — o'z so'zlaring bilan "
                 "qisqartirib, slayd/ish uslubida yoz. She'r va iqtiboslardan faqat 1–2 qisqa satr ol. Adabiyotlar ro'yxatiga "
                 "(yoki yakuniy slaydga) shu manbani yoz.")
    if "smp" in roles:
        r.append("NAMUNA fayl berilgan: uning tuzilishini takrorla — bo'limlar/slaydlar ketma-ketligi, reja shakli, sarlavhalar "
                 "uslubi, har slayddagi ma'lumot hajmi, titul va yakun tartibi. Mazmunini esa YANGI mavzu bo'yicha yoz, "
                 "namunadagi matnni ko'chirma. Namunadagi slayd soni buyurtmadagi sondan farq qilsa — buyurtmadagi son ustun.")
    if "task" in roles:
        r.append("TOPSHIRIQ SHARTI berilgan: undagi barcha talablarni (hajm, savollar, bo'limlar) bajar.")
    return ("Fayllar bo'yicha qoidalar:\n- " + "\n- ".join(r)) if r else ""


def content_blocks(prompt: str, images, blocks, texts, max_images=8):
    c = []
    for i, im in enumerate(images[:max_images], 1):
        c.append({"type": "text", "text": f"Mijoz rasmi #{i}" + (f" — izohi: {im['cap']}" if im["cap"] else "")})
        c.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": base64.b64encode(im["bytes"]).decode()}})
    c += blocks
    for t in texts:
        c.append({"type": "text", "text": t[1] if isinstance(t, tuple) else "Mijoz yuborgan fayl matni:\n" + t})
    c.append({"type": "text", "text": prompt})
    return c


# ------------------------------------------------------------------ SLAYDLAR
SLIDES_SYSTEM = """Sen O'zbekistondagi talaba va o'qituvchilar uchun professional taqdimot yozuvchisisan.
Faqat bitta JSON obyekt qaytar, boshqa hech narsa yozma.
Matnlar TO'LIQ, aniq va tushunarli bo'lsin: har bir izoh 2–3 ta to'liq gapdan iborat — nima ekanini, nega muhimligini
va misol/dalilini ayt. Bir-ikki so'zli, chala, umumiy gaplar YOZMA ("muhim ahamiyatga ega" kabi bo'sh iboralarsiz).
Uslub ilmiy-ommabop: o'quvchi slaydni o'qib, mavzuni tushunib olsin.
Faktlar to'g'ri bo'lsin; ishonching komil bo'lmagan aniq raqam, sana yoki iqtibos o'ylab topma."""


def slides_prompt(ctx: str, lang: str, n_slides: int, n_images: int, notes: bool) -> str:
    img = (f"Mijoz {n_images} ta rasm yubordi (yuqorida, raqamlangan). Ularni mazmuniga mos slaydlarga joylashtir: "
           f"slaydda \"image\": rasm raqami (1..{n_images}). Har rasmni ko'pi bilan bir marta ishlat. "
           "Agar rasm topshiriq sharti/namuna bo'lsa (slaydga qo'yish uchun emas) — uni ishlatma, faqat mazmunini hisobga ol.\n"
           if n_images else "")
    return f"""BUYURTMA:
{ctx}

Til: {LANG_NAMES[lang]}. Jami {n_slides} ta slayd (titul va yakuniy slayd shu songa kiradi).
{img}
JSON tuzilishi:
{{
 "cover": {{"university": "OTM nomi yoki bo'sh", "author": "F.I.Sh yoki bo'sh", "group": "guruh/lavozim yoki bo'sh", "teacher": "ilmiy rahbar yoki bo'sh", "city": "shahar yoki bo'sh"}},
 "kicker": "TAQDIMOT yoki shunga o'xshash 1-2 so'z (ish tilida)",
 "title": "sarlavha (≤ 60 belgi)",
 "subtitle": "bir jumlali tavsif (≤ 110 belgi)",
 "plan": ["reja bandlari, 3–5 ta, har biri ≤ 45 belgi"],
 "slides": [
   {{"layout": "cards|bullets|stat|timeline|quote|compare",
     "title": "≤ 55 belgi",
     "points": [{{"h": "≤ 40 belgi sarlavha", "t": "to'liq izoh: 2–3 gap — bullets: 150–220 belgi, cards: 140–200, timeline: 90–140, compare: 250–360"}}],
     "stat": {{"value": "raqam/foiz (≤ 8 belgi)", "label": "≤ 40 belgi", "text": "2 gap, ≤ 220 belgi"}},
     "quote": {{"text": "≤ 170 belgi", "author": "≤ 40 belgi"}},
     "image": 0,
     "img_query": "photo/callout uchun Wikimedia Commons qidiruvi — INGLIZCHA, 2–5 so'z, AYNAN shu slayd mavzusidagi aniq obyekt; mamlakat/shahar/shaxs/bino nomi bo'lsa — albatta qo'shing (masalan: Singapore school students; Hazrati Imam complex Tashkent; human heart anatomy). 'education', 'students', 'people' kabi umumiy so'zlarning o'zi TAQIQ. Boshqa layoutlarda bo'sh",
     "notes": "{'nutq matni — 60–110 so‘z, slaydni gapirib berish uchun' if notes else 'bo‘sh'}"}}
 ],
 "cover_query": "titul uchun AYNAN mavzuni ko'rsatadigan real foto — INGLIZCHA Wikimedia qidiruvi (2–5 so'z), mavzudagi asosiy joy/mamlakat/obyekt nomi bilan (masalan: Japanese school classroom; Amir Temur statue Tashkent). Umumiy so'zlar ('education', 'students') TAQIQ; aniq rasm bo'lmasa — bo'sh",
 "conclusion": ["xulosa, 3–4 ta band, har biri to'liq gap, 90–170 belgi"],
 "thanks": "E'tiboringiz uchun rahmat! (ish tilida)",
 "sources": ["foydalanilgan adabiyotlar, 3–5 ta: Muallif. Nomi. — Shahar: Nashriyot, yil."]
}}
📚 sources: FAQAT haqiqatan mavjud, ishonchingiz komil bo'lgan manbalar — O'zbekiston maktab/OTM darsliklari (Respublika ta'lim markazi),
   O'zbekiston Milliy Ensiklopediyasi, mashhur darslik va monografiyalar, rasmiy saytlar (masalan stat.uz, lex.uz). Bet raqami, ISBN va
   aniq bo'lmagan URL o'ylab topma. Mijoz kitob/manba fayl yuborgan bo'lsa — uni birinchi yoz. Ishonchli manba topilmasa — kamroq yoz.
Qoidalar: "slides" massivida titul, reja va yakuniy slayd YO'Q — ularni men qo'shaman, shuning uchun "slides" uzunligi {max(n_slides - 4, 2)} ta bo'lsin.
Layoutlarni almashtirib ishlat (ketma-ket bir xil bo'lmasin). cards: 3 ta point; bullets: 3 point (izohlar to'liq bo'lgani uchun 4 tadan oshmasin); timeline: 3–5 point (bosqichlar);
compare: aniq 2 point (taqqoslash); stat: stat to'ldiriladi + 2 point; quote: faqat haqiqiy, mashhur iqtibos bo'lsa.
"image" faqat bullets yoki stat layoutda bo'lishi mumkin; rasm bo'lmasa 0. Titul ma'lumotlarini mijoz yozganidan ol, yo'q bo'lsa bo'sh qoldir.
📸 photo: katta real foto (o'ngda) + 2–3 point — joy, bino, tarixiy obida, tabiat, shaxs portreti, jarayon uchun; img_query majburiy.
🫀 callout: markazda obyekt rasmi, atrofida 4 ta izohli belgi — anatomiya, qurilma, o'simlik, mexanizm qismlari uchun; aniq 4 point:
   h — qism nomi (≤ 22 belgi), t — qisqa izoh (≤ 90 belgi); img_query majburiy (obyektning o'zi, masalan "human heart anatomy").
Mavzuga mos bo'lsa 1–2 ta photo va (aniq/tabiiy fanlarda) 1 ta callout ishlat; mos bo'lmasa ishlatma.
📊 chart: mavzuda raqamli ma'lumot bo'lsa (statistika, foizlar, yillar bo'yicha o'sish, tarkib) — 1 ta slayd layout "chart" + 2–3 point;
   chart.type: bar (taqqoslash), pie (tarkib/ulush, yig'indisi 100), line (vaqt bo'yicha o'zgarish); 3–7 ta labels va shuncha values;
   FAQAT ishonchli, umum ma'lum raqamlar (rasmiy statistika, darslik) — o'ylab topma; ishonchli raqam bo'lmasa chart ishlatma.
   Boshqa slaydlarda chart: type "none", bo'sh massivlar."""


def _rgb(h):
    return RGBColor.from_string(h)


def _mix(a: str, b: str, k: float) -> str:
    """Ikki rangni aralashtiradi: k=0 → a, k=1 → b."""
    ca, cb = [int(a[i:i + 2], 16) for i in (0, 2, 4)], [int(b[i:i + 2], 16) for i in (0, 2, 4)]
    return "%02X%02X%02X" % tuple(round(x + (y - x) * k) for x, y in zip(ca, cb))


def _on(color_hex: str) -> str:
    """Rang ustidagi matn uchun: och fonda — to'q, to'q fonda — oq."""
    r, g, b = (int(color_hex[i:i + 2], 16) for i in (0, 2, 4))
    return "1A1325" if (0.299 * r + 0.587 * g + 0.114 * b) > 170 else "FFFFFF"


def _alpha(shape_fill_el, val):
    """srgbClr ga shaffoflik (0-100 %) qo'shish."""
    for clr in shape_fill_el.iter(qn("a:srgbClr")):
        for a in clr.findall(qn("a:alpha")):
            clr.remove(a)
        el = clr.makeelement(qn("a:alpha"), {"val": str(int(val * 1000))})
        clr.append(el)


# ------------------------------------------------------------------ ✨ animatsiya (OOXML)
_P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"


def _transition_xml(tier: str) -> str:
    if tier == "premium":
        return ('<mc:AlternateContent xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006">'
                '<mc:Choice xmlns:p159="http://schemas.microsoft.com/office/powerpoint/2015/09/main" Requires="p159">'
                f'<p:transition xmlns:p="{_P_NS}" spd="slow"><p159:morph option="byObject"/></p:transition></mc:Choice>'
                f'<mc:Fallback><p:transition xmlns:p="{_P_NS}" spd="slow"><p:fade/></p:transition></mc:Fallback>'
                '</mc:AlternateContent>')
    if tier == "pro":
        return f'<p:transition xmlns:p="{_P_NS}" spd="med"><p:push dir="u"/></p:transition>'
    return f'<p:transition xmlns:p="{_P_NS}" spd="med"><p:fade/></p:transition>'


def _effect_xml(ids, spid, delay, tier):
    i1, i2, i3, i4 = ids
    vis = (f'<p:set><p:cBhvr><p:cTn id="{i2}" dur="1" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst></p:cTn>'
           f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>style.visibility</p:attrName></p:attrNameLst>'
           f'</p:cBhvr><p:to><p:strVal val="visible"/></p:to></p:set>')
    dur = 450 if tier == "start" else 600
    fade = (f'<p:animEffect transition="in" filter="fade"><p:cBhvr><p:cTn id="{i3}" dur="{dur}"/>'
            f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl></p:cBhvr></p:animEffect>')
    if tier == "start":
        preset, body = 10, vis + fade
    else:
        preset = 42
        rise = (f'<p:anim calcmode="lin" valueType="num"><p:cBhvr><p:cTn id="{i4}" dur="{dur}" decel="100000" fill="hold"/>'
                f'<p:tgtEl><p:spTgt spid="{spid}"/></p:tgtEl><p:attrNameLst><p:attrName>ppt_y</p:attrName></p:attrNameLst></p:cBhvr>'
                '<p:tavLst><p:tav tm="0"><p:val><p:strVal val="#ppt_y+0.06"/></p:val></p:tav>'
                '<p:tav tm="100000"><p:val><p:strVal val="#ppt_y"/></p:val></p:tav></p:tavLst></p:anim>')
        body = vis + fade + rise
    return (f'<p:par><p:cTn id="{i1}" presetID="{preset}" presetClass="entr" presetSubtype="0" fill="hold" nodeType="withEffect">'
            f'<p:stCondLst><p:cond delay="{delay}"/></p:stCondLst><p:childTnLst>{body}</p:childTnLst></p:cTn></p:par>')


def add_motion(slide, tier: str):
    """Slaydga o'tish effekti va elementlarning ketma-ket avtomatik paydo bo'lishini qo'shadi."""
    from lxml import etree
    sld = slide._element
    for tag in ("p:transition", "p:timing"):
        for el in sld.findall(qn(tag)):
            sld.remove(el)
    for el in sld.findall("{http://schemas.openxmlformats.org/markup-compatibility/2006}AlternateContent"):
        sld.remove(el)
    shapes = [sh for sh in slide.shapes if sh.name != "!!fon"]
    ext = sld.find(qn("p:extLst"))
    tr = etree.fromstring(_transition_xml(tier))
    if ext is not None:
        ext.addprevious(tr)
    else:
        sld.append(tr)
    if not shapes:
        return
    step = {"start": 90, "pro": 130, "premium": 150}[tier]
    step = max(40, min(step, int(2600 / max(len(shapes), 1))))
    nid = [3]

    def nxt():
        nid[0] += 1
        return nid[0]
    effects = "".join(_effect_xml((nxt(), nxt(), nxt(), nxt()), sh.shape_id, 150 + i * step, tier) for i, sh in enumerate(shapes))
    timing = (f'<p:timing xmlns:p="{_P_NS}"><p:tnLst><p:par><p:cTn id="1" dur="indefinite" restart="never" nodeType="tmRoot"><p:childTnLst>'
              '<p:seq concurrent="1" nextAc="seek"><p:cTn id="2" dur="indefinite" nodeType="mainSeq"><p:childTnLst>'
              '<p:par><p:cTn id="3" fill="hold"><p:stCondLst><p:cond delay="indefinite"/>'
              '<p:cond evt="onBegin" delay="0"><p:tn val="2"/></p:cond></p:stCondLst><p:childTnLst>'
              f'<p:par><p:cTn id="{nxt()}" fill="hold"><p:stCondLst><p:cond delay="0"/></p:stCondLst><p:childTnLst>'
              f'{effects}</p:childTnLst></p:cTn></p:par>'
              '</p:childTnLst></p:cTn></p:par>'
              '</p:childTnLst></p:cTn><p:prevCondLst><p:cond evt="onPrev" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:prevCondLst>'
              '<p:nextCondLst><p:cond evt="onNext" delay="0"><p:tgtEl><p:sldTgt/></p:tgtEl></p:cond></p:nextCondLst></p:seq>'
              '</p:childTnLst></p:cTn></p:par></p:tnLst></p:timing>')
    tm = etree.fromstring(timing)
    if ext is not None:
        ext.addprevious(tm)
    else:
        sld.append(tm)


# ------------------------------------------------------------------ 📸 Wikimedia Commons fotolari (photo/callout layoutlar uchun)
WIKI_API = "https://commons.wikimedia.org/w/api.php"
WIKI_UA = "BirzumdaTayyorlaBot/1.0 (https://mybirzumda.uz; support: @Birzumda_Support_bot)"


_STOP = {"of", "the", "and", "in", "a", "an", "for", "with", "to", "on", "at", "by", "from", "photo", "image", "picture"}


def _kw(q: str):
    return [w for w in re.findall(r"[A-Za-zÀ-ÿ0-9']+", q) if w.lower() not in _STOP and len(w) > 2]


def _relevance(query: str, hay: str) -> float:
    """Rasm nomi/tavsifi/kategoriyalari qidiruv so'zlariga qanchalik mos (0..1). Atoqli ot (bosh harfli) topilmasa — 0."""
    kws = _kw(query)
    if not kws:
        return 0.0
    hay = hay.lower()
    hit = lambda w: w.lower()[:5 if len(w) >= 6 else max(3, len(w) - 1)] in hay  # o'zak: Japanese~japan, schools~school
    for w in kws:
        if w[0].isupper() and not hit(w):  # Singapore, Japan, Navoi... bo'lmasa — mos emas
            return 0.0
    return sum(hit(w) for w in kws) / len(kws)


async def _wiki_search(ses, query: str, prefer_png: bool):
    params = {"action": "query", "format": "json", "generator": "search", "gsrnamespace": "6", "gsrlimit": "15",
              "gsrsearch": query.strip()[:80] + " filetype:bitmap -logo -map -flag -icon -diagram",
              "prop": "imageinfo|categories", "cllimit": "max", "clshow": "!hidden",
              "iiprop": "url|mime|size|extmetadata", "iiextmetadatafilter": "ImageDescription|ObjectName",
              "iiurlwidth": "1400"}
    async with ses.get(WIKI_API, params=params) as r:
        js = await r.json(content_type=None)
    out = []
    for p in (js.get("query") or {}).get("pages", {}).values():
        ii = (p.get("imageinfo") or [{}])[0]
        mime = ii.get("mime", "")
        if mime not in ("image/jpeg", "image/png") or (ii.get("width") or 0) < 700:
            continue
        md = ii.get("extmetadata") or {}
        hay = " ".join([p.get("title", "").replace("_", " "),
                        re.sub(r"<[^>]+>", " ", str((md.get("ImageDescription") or {}).get("value", "")))[:600],
                        str((md.get("ObjectName") or {}).get("value", "")),
                        " ".join(c.get("title", "") for c in p.get("categories") or [])])
        rel = _relevance(query, hay)
        if rel < 0.5:
            continue
        out.append((-rel, 0 if (mime == "image/png") == prefer_png else 1, p.get("index", 99),
                    ii.get("thumburl") or ii.get("url"), mime))
    return sorted(out)


async def wiki_image(query: str, prefer_png: bool = False, fallback: str = ""):
    """Commons'dan MAVZUGA MOS foto: {"bytes","w","h","png"} yoki None.
    Nomi/tavsifi/kategoriyasi qidiruv so'zlariga mos kelmagan rasm olinmaydi — noto'g'ri rasmdan ko'ra rasmsiz yaxshi."""
    import aiohttp
    if not query or not query.strip():
        return None
    tries = [query.strip()]
    kws = _kw(query)
    if len(kws) > 2:  # aniq so'rov topilmasa — oxirgi so'zlarni tashlab qisqartiramiz (atoqli ot saqlanadi)
        tries.append(" ".join(kws[:-1]))
        if len(kws) > 3:
            tries.append(" ".join(kws[:2]))
    if fallback and fallback.strip():
        tries.append(fallback.strip())
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=25), headers={"User-Agent": WIKI_UA}) as ses:
            for q in dict.fromkeys(tries):
                for *_, url, mime in (await _wiki_search(ses, q, prefer_png))[:3]:
                    async with ses.get(url) as r2:
                        if r2.status != 200:
                            continue
                        data = await r2.read()
                    im = Image.open(io.BytesIO(data))
                    return {"bytes": data, "w": im.width, "h": im.height, "png": mime == "image/png" and im.mode in ("RGBA", "LA", "P")}
    except Exception as e:
        logging.info("wiki_image %r: %s", query, e)
    return None


async def attach_web_images(d: dict, tier: str, art: str | None = None):
    """photo/callout slaydlari va titul uchun fotolarni parallel yuklab, d ichiga qo'yadi. Art dizaynda — har bir slaydga."""
    if tier == "oddiy":
        return
    jobs, keys = [], []
    png = bool(art and AD.STYLES[art["fam"]]["png"])
    for i, sl in enumerate(d.get("slides") or []):
        if isinstance(sl, dict) and sl.get("img_query") and (art or sl.get("layout") in ("photo", "callout")):
            jobs.append(wiki_image(sl["img_query"], prefer_png=png or sl.get("layout") == "callout")); keys.append(i)
    if (art or tier in ("pro", "premium")) and d.get("cover_query"):
        alt = next((x.get("img_query") for x in d.get("slides") or [] if isinstance(x, dict) and x.get("img_query")), "")
        jobs.append(wiki_image(d["cover_query"], prefer_png=png, fallback=alt)); keys.append("cover")
    if not jobs:
        return
    res = await asyncio.gather(*jobs)
    for k, im in zip(keys, res):
        if im is None:
            continue
        if k == "cover":
            d["_cover_img"] = im
        else:
            d["slides"][k]["_web"] = im
    if any(im is not None for im in res) and isinstance(d.get("sources"), list):
        d["sources"].append("Rasmlar: Wikimedia Commons ochiq litsenziyali fotolari (commons.wikimedia.org)")


class Deck:
    W, H = Inches(13.333), Inches(7.5)

    def __init__(self, theme: int, lang: str, subj: str | None = None, tier: str = "pro"):
        self.subj, self.tier = subj, tier
        self.th = SD.theme(subj, tier) if subj else THEMES.get(theme or DEFAULT_THEME)
        self.tn = theme or DEFAULT_THEME
        if not subj:
            self.tier = TIER.get(self.tn, "pro")
        self._cur = None
        (self.name, self.bg, self.a1, self.a2, self.tx, self.mu, self.card, self.card_a, self.border,
         self.light, self.font) = self.th
        self.lang = lang
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = self.W, self.H
        self.blank = self.p.slide_layouts[6]
        self.n = 0

    # --- primitivlar
    def slide(self, kind="c"):
        if self._cur is not None:
            self._animate(self._cur)
        s = self.p.slides.add_slide(self.blank)
        self._cur = s
        bgp = SD.background(self.subj, self.tier, kind) if self.subj else BASE / f"bg_{kind}{self.tn}.jpg"
        if bgp.exists():
            pic = s.shapes.add_picture(str(bgp), 0, 0, self.W, self.H)
            pic.name = "!!fon"
        else:
            r = s.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, self.W, self.H)
            r.fill.solid(); r.fill.fore_color.rgb = _rgb(self.bg); r.line.fill.background()
        self.n += 1
        return s

    def text(self, s, x, y, w, h, txt, size=18, color=None, bold=False, align=PP_ALIGN.LEFT, font=None,
             anchor=MSO_ANCHOR.TOP, spacing=1.1, italic=False):
        tb = s.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
        tf.vertical_anchor = anchor
        lines = txt if isinstance(txt, list) else [txt]
        for i, line in enumerate(lines):
            para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            para.alignment = align
            para.line_spacing = spacing
            r = para.add_run()
            r.text = line
            f = r.font
            f.size = Pt(size); f.bold = bold; f.italic = italic
            f.color.rgb = _rgb(color or self.tx)
            f.name = font or ("Georgia" if self.font == "Georgia" and size >= 26 else "Arial")
        return tb

    @staticmethod
    def fit(txt, w, h, size, minsize=11, spacing=1.15):
        """Matn qutiga sig'adigan shrift o'lchamini taxminan tanlaydi (Arial ~0.52 em o'rtacha harf eni)."""
        import math
        txt = str(txt or "")
        w_pt, h_pt = w / 12700, h / 12700
        while size > minsize:
            cpl = max(w_pt / (size * 0.49), 8)
            lines = sum(max(1, math.ceil(len(part) / cpl * 1.05)) for part in txt.split("\n"))
            if lines * size * spacing * 1.17 <= h_pt:
                break
            size -= 1
        return size

    def box(self, s, x, y, w, h, fill=None, alpha=None, line=None, line_alpha=60, radius=0.12, shape=MSO_SHAPE.ROUNDED_RECTANGLE):
        r = s.shapes.add_shape(shape, x, y, w, h)
        if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
            r.adjustments[0] = radius
        r.fill.solid(); r.fill.fore_color.rgb = _rgb(fill or self.card)
        _alpha(r.fill._xPr, alpha if alpha is not None else self.card_a)
        if line:
            r.line.color.rgb = _rgb(line); r.line.width = Pt(1.25)
            _alpha(r.line._get_or_add_ln(), line_alpha)
        else:
            r.line.fill.background()
        r.shadow.inherit = False
        return r

    def glass(self, s, x, y, w, h, radius=0.1):
        return self.box(s, x, y, w, h, line=self.border, line_alpha=45, radius=radius)

    def badge(self, s, x, y, d, label, color=None):
        c = self.box(s, x, y, d, d, fill=color or self.a1, alpha=100, radius=0.3)
        tf = c.text_frame; tf.margin_left = tf.margin_right = 0
        para = tf.paragraphs[0]; para.alignment = PP_ALIGN.CENTER
        r = para.add_run(); r.text = label
        r.font.size = Pt(int(d / 12700 * 0.42)); r.font.bold = True; r.font.name = "Arial"
        r.font.color.rgb = _rgb(_on(color or self.a1))
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        return c

    def neon(self, s, x, y, w, h=Inches(0.05)):
        r = self.box(s, x, y, w, h, fill=self.a1, alpha=100, radius=0.5)
        return r

    def chip(self, s, x, y, label):
        w = Inches(0.45 + 0.13 * len(label))
        self.box(s, x, y, w, Inches(0.42), fill=self.a1, alpha=14, line=self.a1, line_alpha=55, radius=0.5)
        dot = self.box(s, x + Inches(0.18), y + Inches(0.165), Inches(0.09), Inches(0.09), fill=self.a2, alpha=100,
                       shape=MSO_SHAPE.OVAL)
        self.text(s, x + Inches(0.36), y + Inches(0.085), w, Inches(0.3), label.upper(), 11, self.a1, True)

    def footer(self, s):
        self.text(s, Inches(0.7), Inches(6.95), Inches(0.6), Inches(0.3), f"{self.n:02d}", 11, self.mu, True)
        self.neon(s, Inches(1.25), Inches(7.06), Inches(0.9), Inches(0.035))

    def title(self, s, txt, y=Inches(0.55)):
        size = 34 if len(txt) <= 38 else 28 if len(txt) <= 52 else 24
        tb = self.text(s, Inches(0.75), y, Inches(11.8), Inches(0.9), txt, size, self.tx, True)
        tb.name = "!!sarlavha"
        self.neon(s, Inches(0.78), y + Inches(0.95 if size >= 30 else 0.85), Inches(0.7))

    def picture(self, s, img, x, y, w, h):
        """Rasmni ramkaga sig'diradi (kesib), neon chegarali."""
        im = Image.open(io.BytesIO(img["bytes"]))
        tw, th = w / h, im.width / im.height
        if th > tw:  # keng — yon tomonlarini kesamiz
            nw = int(im.height * tw); left = (im.width - nw) // 2
            im = im.crop((left, 0, left + nw, im.height))
        else:
            nh = int(im.width / tw); top = (im.height - nh) // 2
            im = im.crop((0, top, im.width, top + nh))
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0)
        frame = self.box(s, x - Inches(0.06), y - Inches(0.06), w + Inches(0.12), h + Inches(0.12),
                         fill=self.a1, alpha=30, line=self.a1, line_alpha=80, radius=0.06)
        pic = s.shapes.add_picture(out, x, y, w, h)
        return pic

    # --- slayd turlari
    def cover_slide(self, d, plan):
        s = self.slide("t")
        self.chip(s, Inches(0.8), Inches(1.35), d.get("kicker") or "TAQDIMOT")
        t = d.get("title", "")
        size = 50 if len(t) <= 26 else 42 if len(t) <= 40 else 34
        self.text(s, Inches(0.8), Inches(2.0), Inches(7.0), Inches(2.4), t, size, self.a1 if not self.light else self.tx, True,
                  anchor=MSO_ANCHOR.TOP, spacing=1.0)
        self.text(s, Inches(0.8), Inches(4.35), Inches(6.6), Inches(0.9), d.get("subtitle", ""), 17, self.mu)
        c = d.get("cover") or {}
        who = c.get("author") or ""
        sub = " · ".join(x for x in (c.get("group"), c.get("university")) if x)
        if who or sub:
            self.box(s, Inches(0.8), Inches(5.45), Inches(0.62), Inches(0.62), fill=self.a1, alpha=100, shape=MSO_SHAPE.OVAL)
            self.text(s, Inches(1.6), Inches(5.43), Inches(5.8), Inches(0.4), who or sub, 16, self.tx, True)
            if who and sub:
                self.text(s, Inches(1.6), Inches(5.8), Inches(5.8), Inches(0.35), sub, 12, self.mu)
        # o'ng tomonda reja kartasi
        if plan:
            x, y, w = Inches(8.35), Inches(1.25), Inches(4.2)
            h = Inches(0.95 + 0.72 * len(plan[:5]))
            self.glass(s, x, y, w, h)
            self.text(s, x + Inches(0.35), y + Inches(0.3), w, Inches(0.3), "REJA" if self.lang == "uz" else "ПЛАН" if self.lang in ("ru", "ky") else "ЖОСПАР" if self.lang == "kk" else "НАҚША" if self.lang == "tg" else "OUTLINE", 12, self.a1, True)
            for i, item in enumerate(plan[:5]):
                yy = y + Inches(0.8 + 0.72 * i)
                self.badge(s, x + Inches(0.35), yy, Inches(0.46), str(i + 1))
                self.text(s, x + Inches(1.0), yy + Inches(0.02), w - Inches(1.25), Inches(0.5), item, 13, self.tx, anchor=MSO_ANCHOR.MIDDLE)
        year = str(datetime.now().year)
        city = (c.get("city") or "").upper()
        self.text(s, Inches(0.8), Inches(6.85), Inches(4), Inches(0.3), "01", 11, self.mu, True)
        self.neon(s, Inches(1.35), Inches(6.97), Inches(9.9), Inches(0.04))
        self.text(s, Inches(11.35), Inches(6.85), Inches(1.4), Inches(0.3), (city + " " if city else "") + year, 11, self.mu, True,
                  align=PP_ALIGN.RIGHT)

    def plan_slide(self, plan):
        s = self.slide("c")
        self.title(s, {"uz": "Reja", "ru": "План", "en": "Outline", "ky": "План", "kk": "Жоспар", "tg": "Нақша"}[self.lang])
        n = len(plan)
        cols = 1 if n <= 3 else 2
        rows = (n + cols - 1) // cols
        cw = Inches(11.85 / cols - (0.2 if cols > 1 else 0))
        rh = min(Inches(1.5), int(Inches(4.6) / rows) - Inches(0.25))
        y0 = Inches(1.95) + (Inches(4.6) - rows * (rh + Inches(0.25))) // 2
        for i, item in enumerate(plan):
            row, col = divmod(i, cols)
            x = Inches(0.75) + col * (cw + Inches(0.4))
            y = y0 + row * (rh + Inches(0.25))
            self.glass(s, x, y, cw, rh)
            self.badge(s, x + Inches(0.3), y + (rh - Inches(0.75)) / 2, Inches(0.75), f"{i + 1:02d}")
            self.text(s, x + Inches(1.35), y, cw - Inches(1.6), rh, item, 21, self.tx, True, anchor=MSO_ANCHOR.MIDDLE)
        self.footer(s)

    def content_slide(self, d, images):
        lay = d.get("layout", "bullets")
        pts = [p for p in d.get("points", []) if isinstance(p, dict)][:5]
        img = None
        try:
            k = int(d.get("image") or 0)
            if 1 <= k <= len(images) and not images[k - 1].get("used"):
                img = images[k - 1]; img["used"] = True
        except (TypeError, ValueError):
            pass
        web = d.get("_web")
        if lay == "photo" and web:
            return self.photo_slide(d, pts, web)
        if lay == "callout" and web and len(pts) >= 2:
            return self.callout_slide(d, pts, web)
        if lay in ("photo", "callout"):  # rasm topilmadi — oddiy ro'yxat
            lay = "bullets"
        chd = d.get("chart") or {}
        has_chart = lay == "chart" and chd.get("type") in ("bar", "pie", "line") and len(chd.get("values") or []) >= 2
        if lay == "chart" and not has_chart:
            lay = "bullets"
        if has_chart:
            img = None
        s = self.slide("c")
        self.title(s, d.get("title", ""))
        top = Inches(1.95)
        if lay == "cards" and len(pts) >= 2 and not img:
            n = min(len(pts), 4)
            gap = Inches(0.3); cw = int((Inches(11.85) - gap * (n - 1)) / n)
            for i, p in enumerate(pts[:n]):
                x = Inches(0.75) + i * (cw + gap)
                self.glass(s, x, top, cw, Inches(4.55))
                self.badge(s, x + Inches(0.35), top + Inches(0.4), Inches(0.75), f"{i + 1:02d}")
                self.text(s, x + Inches(0.35), top + Inches(1.45), cw - Inches(0.7), Inches(0.9), p.get("h", ""), 22 if n < 4 else 19, self.tx, True)
                tw, th = cw - Inches(0.7), Inches(2.1)
                self.text(s, x + Inches(0.35), top + Inches(2.35), tw, th, p.get("t", ""),
                          self.fit(p.get("t", ""), tw, th, 17 if n < 4 else 15, 11, 1.2), self.mu, spacing=1.2)
        elif lay == "timeline" and len(pts) >= 2:
            n = min(len(pts), 5)
            y = Inches(3.35)
            self.neon(s, Inches(0.9), y, Inches(11.5), Inches(0.05))
            step = Inches(11.5) / n
            for i, p in enumerate(pts[:n]):
                cx = Inches(0.9) + int(step * i + step / 2)
                self.box(s, cx - Inches(0.3), y - Inches(0.28), Inches(0.6), Inches(0.6), fill=self.a1, alpha=100, shape=MSO_SHAPE.OVAL)
                self.text(s, cx - Inches(0.3), y - Inches(0.22), Inches(0.6), Inches(0.5), str(i + 1), 16, _on(self.a1), True, align=PP_ALIGN.CENTER)
                w = int(step - Inches(0.25))
                self.glass(s, cx - w // 2, Inches(4.05), w, Inches(2.55))
                self.text(s, cx - w // 2 + Inches(0.22), Inches(4.25), w - Inches(0.44), Inches(0.75), p.get("h", ""), 18 if n <= 4 else 16, self.tx, True)
                tw, th = w - Inches(0.44), Inches(1.6)
                self.text(s, cx - w // 2 + Inches(0.22), Inches(4.95), tw, th, p.get("t", ""),
                          self.fit(p.get("t", ""), tw, th, 15 if n <= 4 else 13, 11), self.mu, spacing=1.15)
        elif lay == "compare" and len(pts) >= 2:
            cw = Inches(5.75)
            for i, p in enumerate(pts[:2]):
                x = Inches(0.75) + i * (cw + Inches(0.35))
                self.glass(s, x, top, cw, Inches(4.55))
                self.box(s, x, top, cw, Inches(0.12), fill=self.a1 if i == 0 else self.a2, alpha=100, radius=0.5)
                self.text(s, x + Inches(0.45), top + Inches(0.5), cw - Inches(0.9), Inches(0.8), p.get("h", ""), 26, self.a1 if i == 0 else self.a2, True)
                tw, th = cw - Inches(0.9), Inches(2.95)
                self.text(s, x + Inches(0.45), top + Inches(1.4), tw, th, p.get("t", ""),
                          self.fit(p.get("t", ""), tw, th, 20, 12, 1.3), self.tx, spacing=1.3)
            self.box(s, Inches(6.33), Inches(3.7), Inches(0.66), Inches(0.66), fill=self.a2, alpha=100, shape=MSO_SHAPE.OVAL)
            self.text(s, Inches(6.33), Inches(3.82), Inches(0.66), Inches(0.4), "VS", 13, _on(self.a2), True, align=PP_ALIGN.CENTER)
        elif lay == "quote" and d.get("quote", {}).get("text"):
            q = d["quote"]
            self.glass(s, Inches(1.4), top + Inches(0.15), Inches(10.5), Inches(4.2))
            self.text(s, Inches(1.85), top + Inches(0.1), Inches(1.5), Inches(1.5), "“", 110, self.a1, True, font="Georgia")
            self.text(s, Inches(2.0), top + Inches(1.2), Inches(9.3), Inches(2.2), q["text"], 24, self.tx, False, italic=True, spacing=1.2)
            self.neon(s, Inches(2.0), top + Inches(3.55), Inches(0.6))
            self.text(s, Inches(2.8), top + Inches(3.4), Inches(8), Inches(0.4), q.get("author", ""), 15, self.mu, True)
        elif lay == "bullets" and len(pts) >= 4 and not img:  # 4 ta to'liq izoh — 2×2 setka (o'qiladigan shrift)
            cw, ch = Inches(5.8), Inches(2.17)
            for i, p in enumerate(pts[:4]):
                x = Inches(0.75) + (i % 2) * (cw + Inches(0.25))
                y = top + (i // 2) * (ch + Inches(0.21))
                self.glass(s, x, y, cw, ch)
                self.badge(s, x + Inches(0.25), y + Inches(0.22), Inches(0.5), str(i + 1))
                self.text(s, x + Inches(0.9), y + Inches(0.2), cw - Inches(1.15), Inches(0.5), p.get("h", ""), 18, self.tx, True)
                tw, th = cw - Inches(0.5), ch - Inches(0.95)
                self.text(s, x + Inches(0.25), y + Inches(0.82), tw, th, p.get("t", ""),
                          self.fit(p.get("t", ""), tw, th, 16, 11), self.mu, spacing=1.15)
        else:  # bullets / stat (+ ixtiyoriy rasm)
            st = d.get("stat") or {}
            text_w = Inches(6.6) if img or (lay == "stat" and st.get("value")) or has_chart else Inches(11.85)
            items = pts[:4]
            ih = Inches(4.55) / max(len(items), 1)
            for i, p in enumerate(items):
                y = top + i * ih
                self.glass(s, Inches(0.75), y, text_w, ih - Inches(0.18))
                self.badge(s, Inches(1.0), y + (ih - Inches(0.18)) / 2 - Inches(0.27), Inches(0.54), str(i + 1))
                big = len(items) <= 3
                self.text(s, Inches(1.75), y + Inches(0.14 if big else 0.1), text_w - Inches(1.2), Inches(0.45), p.get("h", ""), 20 if big else 17, self.tx, True)
                tw, th = text_w - Inches(1.2), ih - Inches(0.18) - Inches(0.62 if big else 0.52) - Inches(0.04)
                self.text(s, Inches(1.75), y + Inches(0.6 if big else 0.5), tw, th, p.get("t", ""),
                          self.fit(p.get("t", ""), tw, th, 17 if big else 14, 12 if big else 11), self.mu, spacing=1.1)
            rx = Inches(0.75) + text_w + Inches(0.4)
            rw = Inches(12.6) - rx
            if has_chart:
                self.glass(s, rx, top, rw, Inches(4.55))
                self.chart(s, chd, rx + Inches(0.15), top + Inches(0.15), rw - Inches(0.3), Inches(4.25))
            elif img:
                self.picture(s, img, rx + Inches(0.06), top + Inches(0.06), rw - Inches(0.12), Inches(4.43))
            elif lay == "stat" and st.get("value"):
                self.glass(s, rx, top, rw, Inches(4.55))
                v = str(st["value"])
                self.text(s, rx + Inches(0.4), top + Inches(0.35), rw - Inches(0.8), Inches(1.6), v,
                          80 if len(v) <= 4 else 62 if len(v) <= 6 else 48, self.a1, True, font="Arial")
                self.text(s, rx + Inches(0.4), top + Inches(2.05), rw - Inches(0.8), Inches(0.6), st.get("label", ""), 22, self.tx, True)
                self.text(s, rx + Inches(0.4), top + Inches(2.75), rw - Inches(0.8), Inches(1.7), st.get("text", ""),
                          self.fit(st.get("text", ""), rw - Inches(0.8), Inches(1.7), 16, 11, 1.2), self.mu, spacing=1.2)
        if d.get("notes"):
            s.notes_slide.notes_text_frame.text = d["notes"]
        self.footer(s)

    def chart(self, s, ch, x, y, w, h, dark=None, font=None):
        """📊 Tahrirlanadigan PowerPoint diagrammasi (bar / pie / line) — palitra ranglarida."""
        from pptx.chart.data import CategoryChartData
        from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION, XL_LABEL_POSITION
        labels = [str(v)[:24] for v in ch.get("labels", [])]
        vals = []
        for v in ch.get("values", []):
            try:
                vals.append(float(v))
            except (TypeError, ValueError):
                vals.append(0.0)
        n = min(len(labels), len(vals), 8)
        if n < 2:
            return False
        cd = CategoryChartData()
        cd.categories = labels[:n]
        cd.add_series(ch.get("title") or "", vals[:n])
        kind = {"pie": XL_CHART_TYPE.DOUGHNUT, "line": XL_CHART_TYPE.LINE_MARKERS}.get(ch.get("type"), XL_CHART_TYPE.COLUMN_CLUSTERED)
        gf = s.shapes.add_chart(kind, x, y, w, h, cd)
        c = gf.chart
        txc = _rgb(dark or self.tx)
        c.font.size = Pt(13); c.font.color.rgb = txc; c.font.name = font or self.font
        pal = [self.a1, self.a2, _mix(self.a1, "FFFFFF", 0.35), _mix(self.a2, "FFFFFF", 0.35), _mix(self.a1, "000000", 0.25),
               _mix(self.a2, "000000", 0.25), _mix(self.a1, self.a2, 0.5), "9E9E9E"]
        plot = c.plots[0]
        plot.has_data_labels = True
        dl = plot.data_labels
        dl.font.size = Pt(12); dl.font.bold = True; dl.font.color.rgb = txc
        unit = (ch.get("unit") or "").strip()
        if unit in ("%", "foiz", "процент"):
            dl.number_format = '0"%"'; dl.number_format_is_linked = False
        if ch.get("type") == "pie":
            c.has_legend = True; c.legend.position = XL_LEGEND_POSITION.RIGHT; c.legend.include_in_layout = False
            c.legend.font.size = Pt(12); c.legend.font.color.rgb = txc
            for i, pt in enumerate(plot.series[0].points):
                pt.format.fill.solid(); pt.format.fill.fore_color.rgb = _rgb(pal[i % len(pal)])
        else:
            c.has_legend = False
            ser = plot.series[0]
            if ch.get("type") == "line":
                ser.format.line.color.rgb = _rgb(self.a1); ser.format.line.width = Pt(3.5); ser.smooth = True
                dl.position = XL_LABEL_POSITION.ABOVE
            else:
                plot.gap_width = 70
                c.value_axis.minimum_scale = 0
                for i, pt in enumerate(ser.points):
                    pt.format.fill.solid(); pt.format.fill.fore_color.rgb = _rgb(pal[i % 2])
                dl.position = XL_LABEL_POSITION.OUTSIDE_END
            for ax in (c.category_axis, c.value_axis):
                ax.tick_labels.font.size = Pt(12); ax.tick_labels.font.color.rgb = txc
                ax.format.line.color.rgb = _rgb(_mix(dark or self.tx, "808080", 0.5))
            c.value_axis.has_major_gridlines = True
            c.value_axis.major_gridlines.format.line.color.rgb = _rgb(_mix(dark or self.tx, "808080", 0.75))
        if ch.get("title"):
            c.has_title = True
            c.chart_title.text_frame.text = ch["title"] + (f" ({unit})" if unit and unit not in ("%",) else "")
            r = c.chart_title.text_frame.paragraphs[0].runs[0]
            r.font.size = Pt(15); r.font.bold = True; r.font.color.rgb = txc
        return True

    # --- 📸 foto-split (chapda panel + strelka, o'ngda katta foto) va 🫀 callout (markazda obyekt, atrofida belgilar)
    def _crop(self, img, w, h):
        im = Image.open(io.BytesIO(img["bytes"])).convert("RGB")
        tw, th = w / h, im.width / im.height
        if th > tw:
            nw = int(im.height * tw); left = (im.width - nw) // 2; im = im.crop((left, 0, left + nw, im.height))
        else:
            nh = int(im.width / tw); top = (im.height - nh) // 3; im = im.crop((0, top, im.width, top + nh))
        out = io.BytesIO(); im.save(out, "JPEG", quality=88); out.seek(0)
        return out

    def photo_slide(self, d, pts, img, cover=False):
        s = self.slide("c")
        X, Y, W, H = Inches(0.55), Inches(0.5), Inches(12.23), Inches(6.5)
        pw = Inches(6.0)  # foto kengligi
        px = X + W - pw
        sh = self.box(s, X, Y, W, H, fill=self.bg if not self.light else "1F2937", alpha=100, radius=0.05)
        pic = s.shapes.add_picture(self._crop(img, pw, H), px, Y, pw, H)
        panel = "0F1B2D" if self.light else self.card
        # chap panel + o'ngga qaragan strelka (fotoga kirib turadi)
        self.box(s, X, Y, px - X + Inches(0.2), H, fill=panel, alpha=100, radius=0.05)
        arr = s.shapes.add_shape(MSO_SHAPE.PENTAGON, px - Inches(0.6), Y, Inches(1.6), H)
        arr.fill.solid(); arr.fill.fore_color.rgb = _rgb(panel); arr.line.fill.background(); arr.shadow.inherit = False
        try:
            arr.adjustments[0] = 0.45
        except Exception:
            pass
        self.neon(s, X + Inches(0.55), Y + Inches(0.75), Inches(0.9))
        t = (d.get("title") or "").upper()
        tw = px - X - Inches(0.9)
        self.text(s, X + Inches(0.55), Y + Inches(0.95), tw, Inches(2.2), t, 34 if len(t) <= 30 else 28 if len(t) <= 48 else 24,
                  "FFFFFF", True, spacing=1.0)
        yy = Y + Inches(3.0)
        if cover:
            self.text(s, X + Inches(0.55), yy, tw, Inches(1.2), d.get("subtitle", ""), 16, "8FB8FF", False, italic=True)
            c = d.get("cover") or {}
            who = " · ".join(x for x in (c.get("author"), c.get("group")) if x)
            if who:
                self.text(s, X + Inches(0.55), Y + H - Inches(1.0), tw, Inches(0.5), who, 14, "C9D6EA", True)
        else:
            ih = (H - Inches(3.4)) / max(len(pts[:3]), 1)
            for i, p in enumerate(pts[:3]):
                y = yy + i * ih
                self.text(s, X + Inches(0.55), y, tw, Inches(0.42), p.get("h", ""), 17, "8FB8FF" if self.light else self.a1, True)
                self.text(s, X + Inches(0.55), y + Inches(0.4), tw - Inches(0.1), ih - Inches(0.45), p.get("t", ""),
                          self.fit(p.get("t", ""), tw, ih - Inches(0.45), 14, 10, 1.15), "D7DEEA", spacing=1.15)
        if d.get("notes"):
            s.notes_slide.notes_text_frame.text = d["notes"]
        if not cover:
            self.footer(s)
        return s

    def callout_slide(self, d, pts, img):
        s = self.slide("c")
        X, Y, W, H = Inches(0.55), Inches(0.5), Inches(12.23), Inches(6.5)
        base = self.a1
        self.box(s, X, Y, W, H, fill=base, alpha=100, radius=0.05)
        on = _on(base)
        self.text(s, X + Inches(0.45), Y + Inches(0.3), Inches(8), Inches(0.7), d.get("title", ""), 28, on, True)
        # markazdagi obyekt
        im = Image.open(io.BytesIO(img["bytes"]))
        box_w, box_h = Inches(4.6), Inches(4.9)
        r = min(box_w / im.width, box_h / im.height)
        iw, ih = int(im.width * r), int(im.height * r)
        cx, cy = X + W // 2, Y + Inches(0.75) + box_h // 2 + Inches(0.1)
        ix, iy = cx - iw // 2, cy - ih // 2
        if img.get("png"):
            s.shapes.add_picture(io.BytesIO(img["bytes"]), ix, iy, iw, ih)
        else:
            self.box(s, ix - Inches(0.08), iy - Inches(0.08), iw + Inches(0.16), ih + Inches(0.16), fill="FFFFFF", alpha=100, radius=0.06)
            s.shapes.add_picture(io.BytesIO(img["bytes"]), ix, iy, iw, ih)
        # 4 ta belgi: chap 2, o'ng 2
        spots = [(-1, 0.30), (1, 0.22), (1, 0.62), (-1, 0.70)]
        for i, p in enumerate(pts[:4]):
            side, fy = spots[i]
            py = Y + int(H * fy)
            lw = Inches(2.9)
            lx = X + Inches(0.35) if side < 0 else X + W - Inches(0.35) - lw
            label = (p.get("h") or "").upper()
            pill_w = min(lw, Inches(0.42 + 0.115 * len(label)))
            pxl = lx if side < 0 else lx + lw - pill_w
            self.box(s, pxl, py, pill_w, Inches(0.36), fill="FFFFFF", alpha=100, radius=0.5)
            self.text(s, pxl, py + Inches(0.02), pill_w, Inches(0.32), label, 11, "1A1325", True, align=PP_ALIGN.CENTER)
            self.text(s, lx, py + Inches(0.42), lw, Inches(0.9), p.get("t", ""), self.fit(p.get("t", ""), lw, Inches(0.9), 12, 9, 1.1),
                      on, align=PP_ALIGN.LEFT if side < 0 else PP_ALIGN.RIGHT, spacing=1.1)
            # ko'rsatkich chiziq: belgidan obyektga
            sx = pxl + pill_w if side < 0 else pxl
            tx_ = cx - int(iw * 0.18) if side < 0 else cx + int(iw * 0.18)
            ty = py + Inches(0.18)
            ln = s.shapes.add_connector(1, sx, ty, tx_, ty + int((cy - ty) * 0.25))
            ln.line.color.rgb = _rgb("FFFFFF"); ln.line.width = Pt(1.5)
            dot = s.shapes.add_shape(MSO_SHAPE.OVAL, tx_ - Inches(0.06), ty + int((cy - ty) * 0.25) - Inches(0.06), Inches(0.12), Inches(0.12))
            dot.fill.solid(); dot.fill.fore_color.rgb = _rgb("FFFFFF"); dot.line.fill.background()
        if d.get("notes"):
            s.notes_slide.notes_text_frame.text = d["notes"]
        self.footer(s)
        return s

    def conclusion_slide(self, points):
        s = self.slide("c")
        self.title(s, {"uz": "Xulosa", "ru": "Заключение", "en": "Conclusion", "ky": "Корутунду", "kk": "Қорытынды", "tg": "Хулоса"}[self.lang])
        ih = Inches(4.55) / max(len(points[:4]), 1)
        for i, p in enumerate(points[:4]):
            y = Inches(1.95) + i * ih
            self.glass(s, Inches(0.75), y, Inches(11.85), ih - Inches(0.2))
            self.badge(s, Inches(1.05), y + (ih - Inches(0.2)) / 2 - Inches(0.27), Inches(0.54), "✓", self.a2)
            self.text(s, Inches(1.9), y, Inches(10.4), ih - Inches(0.2), p,
                      self.fit(p, Inches(10.4), ih - Inches(0.3), 20, 13), self.tx, anchor=MSO_ANCHOR.MIDDLE, spacing=1.15)
        self.footer(s)

    def sources_slide(self, items):
        """📚 Foydalanilgan adabiyotlar."""
        s = self.slide("c")
        self.title(s, {"uz": "Foydalanilgan adabiyotlar", "ru": "Список литературы", "en": "References", "ky": "Пайдаланылган адабияттар", "kk": "Пайдаланылған әдебиеттер", "tg": "Адабиёти истифодашуда"}[self.lang])
        txt = "\n".join(f"{i}. {x}" for i, x in enumerate(items[:6], 1))
        self.glass(s, Inches(0.75), Inches(1.95), Inches(11.85), Inches(4.75))
        self.text(s, Inches(1.1), Inches(2.1), Inches(11.2), Inches(4.45), txt, self.fit(txt, Inches(11.2), Inches(4.4), 18, 11, 1.25),
                  self.tx, spacing=1.25)
        self.footer(s)

    def thanks_slide(self, d):
        s = self.slide("c" if self.subj else "t")
        self.text(s, Inches(1), Inches(2.55), Inches(11.33), Inches(1.4), d.get("thanks") or "E'tiboringiz uchun rahmat!",
                  44, self.a1 if not self.light else self.tx, True, align=PP_ALIGN.CENTER)
        self.neon(s, Inches(5.97), Inches(4.05), Inches(1.4))
        c = d.get("cover") or {}
        who = " · ".join(x for x in (c.get("author"), c.get("group")) if x)
        if who:
            self.text(s, Inches(1), Inches(4.35), Inches(11.33), Inches(0.5), who, 16, self.mu, align=PP_ALIGN.CENTER)

    def build(self, d, images) -> bytes:
        plan = [str(x) for x in d.get("plan", [])][:6]
        if d.get("_cover_img") and self.tier in ("pro", "premium"):
            self.photo_slide(d, [], d["_cover_img"], cover=True)  # 📸 fotoli titul
        else:
            self.cover_slide(d, plan[:5])
        if plan:
            self.plan_slide(plan)
        for sl in d.get("slides", []):
            if isinstance(sl, dict):
                self.content_slide(sl, images)
        if d.get("conclusion"):
            self.conclusion_slide([str(x) for x in d["conclusion"]])
        if d.get("sources"):
            self.sources_slide([str(x) for x in d["sources"] if str(x).strip()])
        self.thanks_slide(d)
        if self._cur is not None:
            self._animate(self._cur)
            self._cur = None
        out = io.BytesIO(); self.p.save(out)
        return out.getvalue()

    # --- ✨ animatsiya va o'tishlar (Start: fade · Pro: ko'tarilib chiqish + push · Premium: + Morph)
    def _animate(self, s):
        try:
            add_motion(s, self.tier)
        except Exception as e:  # animatsiya xatosi taqdimotni buzmasin
            logging.warning("animatsiya: %s", e)


class ArtDeck(Deck):
    """🖼 Rasmli art dizaynlar (💗 Yumshoq · 🍷 Duo/Qirmizi · 🔥 Epik) — start / pro (noyob bezak) / premium (3D).
    Fon — foto + panel (PIL), matn — tahrirlanadi."""
    PX = Inches(1) / AD.PPI  # 1 piksel (1920×1080 fon) → EMU

    def __init__(self, style: str, lang: str, tier: str = "pro", var: dict | None = None):
        self.var = dict(var) if var else AD.var_of(style, tier)
        self.style = self.var["fam"]
        self.lang, self.tier, self.subj = lang, self.var["tier"], None
        c = self.c = AD.palette(self.var)
        self.tx, self.mu, self.a1, self.a2 = c["tx"], c["mu"], c["a1"], c["a2"]
        self.font, self.light, self.card, self.card_a, self.border = "Arial", self.style == "soft3d", "FFFFFF", 100, c["a1"]
        self.name, self.bg = AD.STYLES[self.style]["name"]["uz"], "000000"
        self._cur = None
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = self.W, self.H
        self.blank = self.p.slide_layouts[6]
        self.n = 0
        self.tn = 0
        self._seed = 0
        self._list_img = None

    def P(self, v):
        return int(v * self.PX)

    def art(self, kind, img=None):
        if self._cur is not None:
            self._animate(self._cur)
        s = self.p.slides.add_slide(self.blank)
        self._cur = s
        self._seed += 1
        try:
            bg = AD.compose(self.style, kind, img, self._seed, self.var)
        except Exception as e:  # rasm buzuq bo'lsa — protsedural fon
            logging.warning("art fon: %s", e)
            bg = AD.compose(self.style, kind, None, self._seed, self.var)
        pic = s.shapes.add_picture(AD.to_jpeg(bg), 0, 0, self.W, self.H)
        pic.name = "!!fon"
        self.n += 1
        return s

    def T(self, s, x, y, w, h, txt, size, color, bold=False, **kw):
        return self.text(s, self.P(x), self.P(y), self.P(w), self.P(h), txt, size, color, bold, **kw)

    def line(self, s, x, y, w, h, color):
        self.box(s, self.P(x), self.P(y), self.P(w), self.P(h), fill=color, alpha=100, radius=0.5)

    def num(self, s):
        self.T(s, 1700, 1010, 140, 40, f"{self.n:02d}", 12, self.c["num"], True, align=PP_ALIGN.RIGHT)

    @staticmethod
    def flat(d) -> list:
        pts = [p for p in d.get("points", []) if isinstance(p, dict) and (p.get("h") or p.get("t"))]
        st, q = d.get("stat") or {}, d.get("quote") or {}
        if st.get("value"):
            pts.insert(0, {"h": f"{st['value']} — {st.get('label', '')}".strip(" —"), "t": st.get("text", "")})
        if q.get("text") and d.get("layout") == "quote":
            pts.insert(0, {"h": q.get("author", ""), "t": f"“{q['text']}”"})
        return pts[:4]

    def bullets(self, s, pts, x, y, w, h, hc, tc, dot):
        n = max(len(pts), 1)
        gap = 18
        ih = (h - gap * (n - 1)) / n
        for i, p in enumerate(pts):
            yy = y + i * (ih + gap)
            if self.tier == "premium":
                self.badge(s, self.P(x - 6), self.P(yy + 2), self.P(30), str(i + 1), dot)
            else:
                self.box(s, self.P(x), self.P(yy + 10), self.P(14), self.P(14), fill=dot, alpha=100, shape=MSO_SHAPE.OVAL)
            hh = 46 if n <= 3 else 40
            self.T(s, x + 38, yy, w - 38, hh, p.get("h", ""), 19 if n <= 3 else 17, hc, True)
            th = ih - hh - 4
            self.T(s, x + 38, yy + hh, w - 38, th, p.get("t", ""),
                   self.fit(p.get("t", ""), self.P(w - 38), self.P(th), 18 if n <= 3 else 16, 10, 1.15), tc, spacing=1.15)

    def credit(self, s):
        return  # rasm manbasi slaydlarda yozilmaydi — «Foydalanilgan adabiyotlar» oxirida bitta qator

    # --- slaydlar
    def cover_slide(self, d, plan):
        img = d.get("_cover_img")
        s = self.art("cover", img)
        c = self.c
        t = d.get("title", "")
        cv = d.get("cover") or {}
        who = " · ".join(x for x in (cv.get("author"), cv.get("group")) if x)
        uni = cv.get("university") or ""
        kick = (d.get("kicker") or "TAQDIMOT").upper()
        if self.style == "soft3d":
            fs = 44 if len(t) <= 28 else 36 if len(t) <= 46 else 30
            self.T(s, 110, 110, 800, 40, kick, 12, c["a1"], True)
            self.T(s, 110, 250, 900, 590, t, fs, c["tx"], True, anchor=MSO_ANCHOR.BOTTOM, spacing=1.0)
            self.line(s, 112, 846, 120, 10, c["a1"])
            self.T(s, 110, 880, 900, 70, d.get("subtitle", ""), 15, c["mu"])
            if who:
                self.T(s, 110, 960, 900, 40, who, 15, c["tx"], True)
            if uni:
                self.T(s, 110, 1000, 900, 36, uni, 11, c["mu"])
        elif self.style == "crimson":
            fs = 38 if len(t) <= 28 else 31 if len(t) <= 46 else 26
            self.T(s, 1010, 280, 790, 330, t, fs, c["tagtx"], True, anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)
            self.T(s, 970, 200, 860, 40, kick, 12, c["mu"], True)
            self.T(s, 970, 670, 860, 160, d.get("subtitle", ""), 17, c["mu"])
            if who:
                self.T(s, 970, 940, 860, 44, who, 16, c["tx"], True)
            if uni:
                self.T(s, 970, 985, 860, 36, uni, 12, c["mu"])
        else:
            fs = 36 if len(t) <= 28 else 30 if len(t) <= 46 else 25
            self.T(s, 110, 240, 800, 40, kick, 12, c["a1"], True)
            self.T(s, 150, 330, 720, 290, t, fs, c["tx"], True, anchor=MSO_ANCHOR.BOTTOM, spacing=1.0)
            self.line(s, 152, 640, 110, 8, c["a1"])
            self.T(s, 150, 670, 720, 110, d.get("subtitle", ""), 15, c["mu"])
            if who:
                self.T(s, 110, 940, 1200, 44, who, 16, c["tx"], True)
            if uni:
                self.T(s, 110, 985, 1200, 36, uni, 12, c["mu"])
        if img:
            self.credit(s)

    def list_slide(self, title, items, numbered=True):
        s = self.art("list", self._list_img)
        c = self.c
        n = max(len(items), 1)
        if self.style == "soft3d":
            self.T(s, 200, 160, 1200, 80, title, 32, c["tx"], True)
            self.line(s, 202, 250, 100, 9, c["a1"])
            x, y, w, h = 200, 300, 1220, 640
            bc = c["a1"]
        elif self.style == "crimson":
            self.T(s, 140, 100, 1020, 110, title, 32, c["tagtx"], True, anchor=MSO_ANCHOR.MIDDLE)
            x, y, w, h = 140, 300, 1640, 700
            bc = c["tag"]
        else:
            self.T(s, 190, 130, 1500, 80, title, 32, c["tx"], True)
            self.line(s, 192, 222, 110, 8, c["a1"])
            x, y, w, h = 190, 280, 1540, 680
            bc = c["a1"]
        ih = h / n
        for i, it in enumerate(items):
            yy = y + i * ih
            dd = min(64, ih * 0.6)
            self.badge(s, self.P(x), self.P(yy + (ih - dd) / 2 - 10), self.P(dd), f"{i + 1:02d}" if numbered else "✓", bc)
            self.T(s, x + dd + 30, yy, w - dd - 30, ih - 20, it,
                   self.fit(it, self.P(w - dd - 30), self.P(ih - 24), 22 if numbered else 19, 12), c["tx"],
                   anchor=MSO_ANCHOR.MIDDLE, spacing=1.12, bold=numbered)
        self.num(s)

    def plan_slide(self, plan):
        self.list_slide({"uz": "Reja", "ru": "План", "en": "Outline", "ky": "План", "kk": "Жоспар", "tg": "Нақша"}[self.lang], plan, True)

    def conclusion_slide(self, points):
        self.list_slide({"uz": "Xulosa", "ru": "Заключение", "en": "Conclusion", "ky": "Корутунду", "kk": "Қорытынды", "tg": "Хулоса"}[self.lang], points[:4], False)

    def sources_slide(self, items):
        self.list_slide({"uz": "Foydalanilgan adabiyotlar", "ru": "Список литературы", "en": "References", "ky": "Пайдаланылган адабияттар", "kk": "Пайдаланылған әдебиеттер", "tg": "Адабиёти истифодашуда"}[self.lang], items[:5], True)

    def content_slide(self, d, images):
        img = d.get("_web")
        try:
            k = int(d.get("image") or 0)
            if 1 <= k <= len(images) and not images[k - 1].get("used"):
                img = images[k - 1]; images[k - 1]["used"] = True
        except (TypeError, ValueError):
            pass
        chd = d.get("chart") or {}
        has_chart = chd.get("type") in ("bar", "pie", "line") and len(chd.get("values") or []) >= 2
        if has_chart:
            img = None
        s = self.art("content", img)
        c = self.c
        pts = self.flat(d)[:3] if has_chart else self.flat(d)
        if has_chart:  # 📊 diagramma — rasm o'rnida, oq kartada (har qanday fonda o'qiladi)
            zone = {"soft3d": (1240, 110, 640, 600), "crimson": (60, 70, 740, 560), "epic": (1140, 140, 720, 760)}[self.style]
            zx, zy, zw, zh = zone
            self.box(s, self.P(zx), self.P(zy), self.P(zw), self.P(zh), fill="FFFFFF", alpha=96, radius=0.06)
            self.chart(s, chd, self.P(zx + 20), self.P(zy + 20), self.P(zw - 40), self.P(zh - 40), dark="2A2530", font="Arial")
        t = d.get("title", "")
        if self.style == "soft3d":
            self.T(s, 150, 160, 980, 120, t, 28 if len(t) <= 40 else 23, c["tx"], True, anchor=MSO_ANCHOR.BOTTOM, spacing=1.0)
            self.line(s, 152, 296, 90, 8, c["a1"])
            self.bullets(s, pts, 150, 340, 980, 600, c["head"], c["body"], c["dot"])
        elif self.style == "crimson":
            self.T(s, 880, 85, 940, 150, t, 26 if len(t) <= 40 else 22, c["tagtx"], True, anchor=MSO_ANCHOR.MIDDLE, spacing=1.0)
            self.bullets(s, pts, 880, 300, 960, 690, c["head"], c["body"], c["dot"])
            self.T(s, 90, 720, 600, 170, f"{self.n:02d}", 90, c["num"], True)
            self.line(s, 98, 930, 160, 6, c["a2"])
        else:
            self.T(s, 130, 110, 900, 130, t, 28 if len(t) <= 40 else 23, c["tx"], True, anchor=MSO_ANCHOR.BOTTOM, spacing=1.0)
            self.line(s, 132, 256, 100, 8, c["a1"])
            self.bullets(s, pts, 130, 300, 900, 670, c["head"], c["body"], c["dot"])
        if img and img is d.get("_web"):
            self.credit(s)
        if self.style != "crimson":
            self.num(s)
        if d.get("notes"):
            s.notes_slide.notes_text_frame.text = d["notes"]

    def thanks_slide(self, d):
        s = self.art("thanks", self._list_img)
        c = self.c
        y = 560 if self.style == "soft3d" else 380
        self.T(s, 160, y, 1600, 160, d.get("thanks") or "E'tiboringiz uchun rahmat!", 44, c["tx"], True, align=PP_ALIGN.CENTER,
               anchor=MSO_ANCHOR.MIDDLE)
        self.line(s, 910, y + 175, 100, 8, c["a1"] if self.style != "crimson" else c["a2"])
        cv = d.get("cover") or {}
        who = " · ".join(x for x in (cv.get("author"), cv.get("group")) if x)
        if who:
            self.T(s, 160, y + 210, 1600, 50, who, 16, c["mu"], align=PP_ALIGN.CENTER)

    def build(self, d, images) -> bytes:
        plan = [str(x) for x in d.get("plan", [])][:5]
        self._list_img = d.get("_cover_img")
        self.cover_slide(d, plan)
        if plan:
            self.plan_slide(plan)
        for sl in d.get("slides", []):
            if isinstance(sl, dict):
                self.content_slide(sl, images)
        if d.get("conclusion"):
            self.conclusion_slide([str(x) for x in d["conclusion"]])
        if d.get("sources"):
            self.sources_slide([str(x) for x in d["sources"] if str(x).strip()])
        self.thanks_slide(d)
        if self._cur is not None:
            self._animate(self._cur)
            self._cur = None
        out = io.BytesIO(); self.p.save(out)
        return out.getvalue()


class ClassicDeck:
    """📄 Klassik PowerPoint: standart maketlar (Title Slide / Title and Content / Two Content), haqiqiy placeholder'lar,
    oddiy punktlar, bezaksiz va animatsiyasiz — qo'lda PowerPoint'da qilingandek sodda ko'rinish."""
    W, H = Inches(13.333), Inches(7.5)

    def __init__(self, scheme: int, lang: str):
        self.sc = CD.SCHEMES[scheme % len(CD.SCHEMES)]
        self.lang = lang
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = self.W, self.H
        self.n = 0

    def _bg(self, s):
        if self.sc["bg"] != "FFFFFF":
            f = s.background.fill
            f.solid(); f.fore_color.rgb = _rgb(self.sc["bg"])

    def _fmt(self, tf, size, color, bold=False, align=None):
        for p in tf.paragraphs:
            if align is not None:
                p.alignment = align
            for r in p.runs:
                r.font.size = Pt(size); r.font.name = self.sc["font"]; r.font.color.rgb = _rgb(color); r.font.bold = bold

    def _title(self, s, text, size=36):
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(0.7), Inches(0.35), Inches(11.9), Inches(1.2)
        t.text = text
        t.text_frame.word_wrap = True
        self._fmt(t.text_frame, size if len(text) <= 45 else size - 6, self.sc["title"], True)
        return t

    def _bullets(self, ph, items, size):
        tf = ph.text_frame
        tf.word_wrap = True
        tf.text = ""
        for i, it in enumerate(items):
            p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            p.text = it
            p.level = 0
            p.space_after = Pt(6)
        self._fmt(tf, size, self.sc["text"])

    @staticmethod
    def _size(items, area_chars):
        n = sum(len(x) for x in items) + 40 * len(items)
        return 28 if n < area_chars * 0.45 else 24 if n < area_chars * 0.7 else 20 if n < area_chars else 18

    def title_slide(self, d):
        s = self.p.slides.add_slide(self.p.slide_layouts[0]); self.n += 1
        self._bg(s)
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(1.0), Inches(1.9), Inches(11.33), Inches(2.0)
        t.text = d.get("title", "")
        self._fmt(t.text_frame, 44 if len(t.text) <= 40 else 36, self.sc["title"], True, PP_ALIGN.CENTER)
        sub = s.placeholders[1]
        sub.left, sub.top, sub.width, sub.height = Inches(1.5), Inches(4.2), Inches(10.33), Inches(2.4)
        c = d.get("cover") or {}
        lines = [x for x in (d.get("subtitle", ""), " · ".join(x for x in (c.get("author"), c.get("group")) if x),
                             c.get("university") or "") if x]
        sub.text_frame.text = "\n".join(lines)
        self._fmt(sub.text_frame, 22, self.sc["text"], align=PP_ALIGN.CENTER)

    def list_slide(self, title, items):
        s = self.p.slides.add_slide(self.p.slide_layouts[1]); self.n += 1
        self._bg(s)
        self._title(s, title)
        ph = s.placeholders[1]
        ph.left, ph.top, ph.width, ph.height = Inches(0.7), Inches(1.7), Inches(11.9), Inches(5.3)
        self._bullets(ph, items, self._size(items, 900))
        return s

    def content_slide(self, d, images):
        pts = []
        for p in d.get("points", []) or []:
            if isinstance(p, dict):
                h, t = (p.get("h") or "").strip(), (p.get("t") or "").strip()
                pts.append(f"{h}: {t}" if h and t else h or t)
        st = d.get("stat") or {}
        if st.get("value"):
            pts.insert(0, f"{st['value']} — {st.get('label', '')}. {st.get('text', '')}".strip(" .—"))
        pts = [x for x in pts if x][:5]
        img = d.get("_web")
        try:
            k = int(d.get("image") or 0)
            if 1 <= k <= len(images):
                img = images[k - 1]
        except (TypeError, ValueError):
            pass
        if not img:
            s = self.list_slide(d.get("title", ""), pts)
        else:  # Two Content: chapda punktlar, o'ngda rasm
            s = self.p.slides.add_slide(self.p.slide_layouts[3]); self.n += 1
            self._bg(s)
            self._title(s, d.get("title", ""))
            left, right = s.placeholders[1], s.placeholders[2]
            left.left, left.top, left.width, left.height = Inches(0.7), Inches(1.7), Inches(6.6), Inches(5.3)
            self._bullets(left, pts, self._size(pts, 480))
            x, y, w, h = Inches(7.6), Inches(1.8), Inches(5.0), Inches(5.0)
            right._element.getparent().remove(right._element)
            try:
                from PIL import Image as _Im
                im = _Im.open(io.BytesIO(img["bytes"])); iw, ih = im.size
                r = min(w / iw, h / ih)
                pw, phh = int(iw * r), int(ih * r)
                s.shapes.add_picture(io.BytesIO(img["bytes"]), x + (w - pw) // 2, y + (h - phh) // 2, pw, phh)
            except Exception:
                pass
        if d.get("notes"):
            s.notes_slide.notes_text_frame.text = d["notes"]

    def build(self, d, images) -> bytes:
        self.title_slide(d)
        plan = [str(x) for x in d.get("plan", [])][:7]
        if plan:
            self.list_slide({"uz": "Reja", "ru": "План", "en": "Outline", "ky": "План", "kk": "Жоспар", "tg": "Нақша"}[self.lang], plan)
        for sl in d.get("slides", []):
            if isinstance(sl, dict):
                self.content_slide(sl, images)
        if d.get("conclusion"):
            self.list_slide({"uz": "Xulosa", "ru": "Заключение", "en": "Conclusion", "ky": "Корутунду", "kk": "Қорытынды", "tg": "Хулоса"}[self.lang], [str(x) for x in d["conclusion"]][:5])
        if d.get("sources"):
            sl = self.list_slide({"uz": "Foydalanilgan adabiyotlar", "ru": "Список литературы", "en": "References", "ky": "Пайдаланылган адабияттар", "kk": "Пайдаланылған әдебиеттер", "tg": "Адабиёти истифодашуда"}[self.lang], [f"{i}. {x}" for i, x in enumerate(d["sources"][:6], 1)])
        s = self.p.slides.add_slide(self.p.slide_layouts[5]); self.n += 1
        self._bg(s)
        t = s.shapes.title
        t.left, t.top, t.width, t.height = Inches(1), Inches(2.9), Inches(11.33), Inches(1.6)
        t.text = d.get("thanks") or {"uz": "E'tiboringiz uchun rahmat!", "ru": "Спасибо за внимание!", "en": "Thank you for your attention!", "ky": "Көңүл бурганыңыздарга рахмат!", "kk": "Назарларыңызға рахмет!", "tg": "Ташаккур барои диққататон!"}[self.lang]
        self._fmt(t.text_frame, 40, self.sc["title"], True, PP_ALIGN.CENTER)
        out = io.BytesIO(); self.p.save(out)
        return out.getvalue()


def classic_style(o):
    """📄 Klassik PowerPoint tanlangan bo'lsa — sxema raqami. Start paketda uslub tanlanmagan bo'lsa ham — oddiy (Ko'k)."""
    st = brief_dict(o).get("style") or ""
    k = CD.find(st)
    if k is None and not st.strip() and ((o["package"] or "") if "package" in o.keys() else "") == "start":
        return 1
    return k


def art_style(o):
    """🖼 Art dizayn bo'lsa — variant dict {fam, tier, hue, deco}: tavsiyadan tanlangan yorliq yoki art shablon raqami."""
    pkg = (o["package"] or "") if "package" in o.keys() else ""
    if pkg not in ("start", "pro", "premium"):
        return None
    bd = brief_dict(o)
    k = AD.find(bd.get("style") or "")
    if k:
        if "[💎 3D]" in ((o["details"] or "") if "details" in o.keys() else ""):
            pkg = "premium"
        return AD.var_of(k, pkg)
    if re.search(r"№\s*\d", bd.get("style", "")):
        n = theme_no(o, "style")
        if n in ART_THEMES:
            return dict(ART_THEMES[n])
    return None


def slide_count(o) -> int:
    v = brief_dict(o).get("slides", "")
    m = re.search(r"\d+", v)
    if m:
        return max(6, min(int(m.group()), 40))
    return {"oddiy": 9, "start": 11, "pro": 16, "premium": 22}.get(o["package"] or "", 12)


# ------------------------------------------------------------------ YOZMA ISHLAR (DOCX)
PAPER_SYSTEM = """Sen O'zbekiston OTMlari uchun ilmiy-uslubiy yozma ishlar (mustaqil ish, referat, kurs ishi, maqola, dars ishlanmasi, testlar) yozuvchisisan.
Uslub: ilmiy, ravon, takrorlarsiz, plagiatsiz — o'z so'zlaring bilan. Faqat so'ralgan JSON ni qaytar.
Faktlarga e'tibor ber: aniq bo'lmagan statistika, sana yoki iqtibos o'ylab topma. Adabiyotlar ro'yxatida faqat haqiqatda mavjud,
taniqli darsliklar, qonunlar va rasmiy hujjatlarni keltir; URL o'ylab topma."""


def paper_outline_prompt(ctx, lang, pages, kind):
    extra = {"paper": "2–3 bob, har bobda 2–3 paragraf (1.1, 1.2 …).",
             "article": "Maqola tuzilishi: Annotatsiya, Kalit so'zlar, Kirish, Asosiy qism (2–3 bo'lim), Xulosa. Bob raqamlarisiz.",
             "lesson": "Dars ishlanmasi: Dars maqsadi (ta'limiy, tarbiyaviy, rivojlantiruvchi), Dars jihozlari, Dars turi va metodi, Dars borishi (bosqichlar vaqti bilan), Uyga vazifa, Baholash.",
             "test": "Testlar: mavzu bo'yicha test savollari to'plami."}[kind]
    return f"""BUYURTMA:
{ctx}

Til: {LANG_NAMES[lang]}. Hajm: taxminan {pages} bet (Times New Roman 14, 1.5 interval).
Avval ishning rejasini tuz. {extra}
JSON:
{{
 "cover": {{"ministry": "vazirlik nomi (ish tilida, OTM uchun: O'zbekiston Respublikasi Oliy ta'lim, fan va innovatsiyalar vazirligi; maktab bo'lsa Maktabgacha va maktab ta'limi vazirligi)",
            "university": "OTM/maktab nomi yoki bo'sh", "faculty": "fakultet/kafedra yoki bo'sh", "author": "bajardi F.I.Sh yoki bo'sh",
            "group": "guruh yoki bo'sh", "teacher": "tekshirdi / ilmiy rahbar yoki bo'sh", "subject": "fan nomi yoki bo'sh", "city": "shahar yoki bo'sh"}},
 "work_type": "MUSTAQIL ISH / REFERAT / KURS ISHI / MAQOLA / DARS ISHLANMASI / TEST (ish tilida, katta harflarda)",
 "title": "mavzu (to'g'rilangan, chiroyli)",
 "sections": [{{"heading": "KIRISH", "subs": [], "share": 0.1, "img_query": "", "img_cap": ""}}, {{"heading": "I BOB. …", "subs": ["1.1. …", "1.2. …"], "share": 0.35, "img_query": "…", "img_cap": "…"}}, …, {{"heading": "XULOSA", "subs": [], "share": 0.08, "img_query": "", "img_cap": ""}}],
 "references": ["8–12 ta adabiyot (haqiqiy)"]
}}
"share" — bo'limning umumiy hajmdagi ulushi (yig'indisi ≈ 1).
"img_query" — asosiy bo'limlar (boblar) uchun mavzuni ko'rsatadigan real foto: Wikimedia Commons qidiruvi INGLIZCHA, 2–5 so'z, aniq obyekt/joy/jarayon nomi bilan (umumiy 'education', 'people' — taqiq); kirish, xulosa va mos foto topilishi dargumon bo'limlar uchun bo'sh. "img_cap" — shu rasm ostidagi izoh ish tilida (≤ 80 belgi). Titul ma'lumotlarini faqat mijoz yozganidan ol, bo'lmasa bo'sh qoldir.
{"Test uchun sections: bitta bo'lim 'TEST SAVOLLARI', share 1, references bo'sh bo'lishi mumkin." if kind == "test" else ""}"""


def section_prompt(ctx, lang, outline, sec, words, kind):
    other = "; ".join(s["heading"] for s in outline["sections"])
    if kind == "test":
        m = re.search(r"Hajm: [^\n]*?(\d+)", ctx)
        n = max(10, min(int(m.group(1)), 60)) if m else 25
        return f"""BUYURTMA:\n{ctx}\n\nTil: {LANG_NAMES[lang]}. Mavzu bo'yicha {n} ta test savoli tuz (har birida 4 variant: A, B, C, D, bittasi to'g'ri).
JSON: {{"blocks": [{{"q": "savol", "a": ["A variant", "B", "C", "D"], "c": "A"}}]}}"""
    return f"""BUYURTMA:\n{ctx}\n\nIsh: "{outline.get('title')}". Ishning barcha bo'limlari: {other}.
Hozir faqat shu bo'limni yoz: "{sec['heading']}"{(' — paragraflari: ' + '; '.join(sec['subs'])) if sec.get('subs') else ''}.
Til: {LANG_NAMES[lang]}. Hajm: taxminan {words} so'z (shundan kam bo'lmasin).
JSON: {{"blocks": [{{"h": "paragraf sarlavhasi (faqat subs bo'lsa, aynan shu nom bilan)"}}, {{"p": "abzats matni (80–160 so'z)"}}, …]}}
Bo'lim sarlavhasini o'zini yozma (men qo'shaman). Abzatslar mantiqan bog'langan, misollar bilan bo'lsin.{_table_rule(sec, kind)}"""


def _table_rule(sec, kind) -> str:
    """Asosiy boblarda (kirish/xulosadan tashqari) 1–2 ta jadval — o'qituvchilar ko'rgazmalilikni talab qiladi."""
    h = (sec.get("heading") or "").lower()
    if kind != "paper" or any(x in h for x in ("kirish", "xulosa", "введение", "заключ", "introduction", "conclusion", "адабият", "adabiyot")):
        return ""
    return ("\nShu bo'limga 1–2 ta JADVAL qo'sh — matn ichida, mos joyda: {\"cap\": \"1-jadval. Nomi\", \"table\": [[\"Ustun 1\", \"Ustun 2\", …], [\"…\", \"…\"], …]} "
            "(sarlavha qatori + 3–7 qator; taqqoslash, tasnif, bosqichlar, xususiyatlar yoki statistika; raqamlar faqat ishonchli manbadan). "
            "Jadvaldan oldingi yoki keyingi abzatsda unga havola qil («1-jadvalda ko'rsatilganidek…»). Jadval raqamini bob bo'yicha davom ettir.")


def _set_cell_shading(par, color):
    pPr = par._p.get_or_add_pPr()
    shd = OxmlElement("w:shd"); shd.set(dqn("w:val"), "clear"); shd.set(dqn("w:color"), "auto"); shd.set(dqn("w:fill"), color)
    pPr.append(shd)


def _page_number(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run()
    for tag, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar"); el.set(dqn("w:fldCharType"), tag); run._r.append(el)
        else:
            it = OxmlElement("w:instrText"); it.set(dqn("xml:space"), "preserve"); it.text = txt; run._r.append(it)
    run.font.size = DPt(12); run.font.name = "Times New Roman"


def _behind_image(paragraph, path, width_emu, height_emu):
    """Rasmni sahifa ortiga (matn orqasiga) to'liq A4 qilib joylash."""
    run = paragraph.add_run()
    run.add_picture(str(path), width=width_emu, height=height_emu)
    inline = run._r.find(".//" + dqn("wp:inline"))
    if inline is None:
        return
    graphic = inline.find(dqn("a:graphic"))
    docpr = inline.find(dqn("wp:docPr"))
    anchor = OxmlElement("wp:anchor")
    for k, v in {"distT": "0", "distB": "0", "distL": "0", "distR": "0", "simplePos": "0", "relativeHeight": "0",
                 "behindDoc": "1", "locked": "1", "layoutInCell": "1", "allowOverlap": "1"}.items():
        anchor.set(k, v)
    sp = OxmlElement("wp:simplePos"); sp.set("x", "0"); sp.set("y", "0"); anchor.append(sp)
    for axis, rel in (("wp:positionH", "page"), ("wp:positionV", "page")):
        el = OxmlElement(axis); el.set("relativeFrom", rel)
        off = OxmlElement("wp:posOffset"); off.text = "0"; el.append(off); anchor.append(el)
    ext = OxmlElement("wp:extent"); ext.set("cx", str(width_emu)); ext.set("cy", str(height_emu)); anchor.append(ext)
    ee = OxmlElement("wp:effectExtent")
    for k in ("l", "t", "r", "b"):
        ee.set(k, "0")
    anchor.append(ee)
    anchor.append(OxmlElement("wp:wrapNone"))
    anchor.append(docpr)
    anchor.append(OxmlElement("wp:cNvGraphicFramePr"))
    anchor.append(graphic)
    inline.getparent().replace(inline, anchor)


class Paper:
    def __init__(self, lang, cover_theme: int):
        self.lang = lang
        self.th = THEMES.get(cover_theme) if cover_theme else None
        self.tn = cover_theme
        self.d = DocxDocument()
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        sec.left_margin, sec.right_margin, sec.top_margin, sec.bottom_margin = Cm(3), Cm(1.5), Cm(2), Cm(2)
        st = self.d.styles["Normal"]
        st.font.name = "Times New Roman"; st.font.size = DPt(14)
        st.element.rPr.rFonts.set(dqn("w:eastAsia"), "Times New Roman")
        pf = st.paragraph_format
        pf.line_spacing = 1.5; pf.space_after = DPt(0); pf.space_before = DPt(0)

    def para(self, text="", bold=False, size=14, align=WD_ALIGN_PARAGRAPH.JUSTIFY, indent=True, color=None, italic=False,
             before=0, after=0, upper=False, spacing=None):
        p = self.d.add_paragraph()
        p.alignment = align
        pf = p.paragraph_format
        pf.first_line_indent = Cm(1.25) if indent else Cm(0)
        pf.space_before, pf.space_after = DPt(before), DPt(after)
        if spacing:
            pf.line_spacing = spacing
        if text:
            r = p.add_run(text.upper() if upper else text)
            r.bold = bold; r.italic = italic; r.font.size = DPt(size)
            if color:
                r.font.color.rgb = DRGB.from_string(color)
        return p

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def cover(self, o_cover, work_type, title):
        c = o_cover or {}
        C = WD_ALIGN_PARAGRAPH.CENTER
        dark = self.th and not self.th[9]
        tx = self.th[4] if self.th else None
        acc = self.th[2] if self.th else None
        mu = self.th[5] if self.th else None
        first = self.para("", align=C, indent=False)
        if self.th:
            bg = BASE / f"bg_a4{self.tn}.jpg"
            if bg.exists():
                _behind_image(first, bg, Cm(21), Cm(29.7))
        self.para(c.get("ministry") or "", True, 13, C, False, tx, upper=True, spacing=1.15)
        if c.get("university"):
            self.para(c["university"], True, 14, C, False, tx, upper=True, before=6, spacing=1.15)
        if c.get("faculty"):
            self.para(c["faculty"], False, 13, C, False, mu or tx, before=4, spacing=1.15)
        for _ in range(5):
            self.para("", indent=False)
        if c.get("subject"):
            self.para({"uz": "Fan", "ru": "Дисциплина", "en": "Subject", "ky": "Сабак", "kk": "Пән", "tg": "Фан"}[self.lang] + f": {c['subject']}", False, 14, C, False, mu or tx)
        self.para(work_type, True, 26 if self.th else 22, C, False, acc, before=8, after=6, spacing=1.1)
        self.para({"uz": "Mavzu", "ru": "Тема", "en": "Topic", "ky": "Тема", "kk": "Тақырып", "tg": "Мавзӯъ"}[self.lang] + ":", False, 14, C, False, mu or tx)
        self.para(f"«{title}»", True, 20 if self.th else 18, C, False, tx, spacing=1.15)
        for _ in range(6):
            self.para("", indent=False)
        lab = {"uz": ("Bajardi", "Guruh", "Tekshirdi"), "ru": ("Выполнил(а)", "Группа", "Проверил(а)"),
               "en": ("Prepared by", "Group", "Checked by"), "ky": ("Аткарган", "Тайпа", "Текшерген"), "kk": ("Орындаған", "Топ", "Тексерген"), "tg": ("Иҷро кард", "Гурӯҳ", "Санҷид")}[self.lang]
        R = WD_ALIGN_PARAGRAPH.RIGHT
        for label, key in zip(lab, ("author", "group", "teacher")):
            if c.get(key):
                p = self.para("", align=R, indent=False, spacing=1.3)
                r1 = p.add_run(f"{label}: "); r1.font.size = DPt(14)
                if mu: r1.font.color.rgb = DRGB.from_string(mu)
                r2 = p.add_run(c[key]); r2.bold = True; r2.font.size = DPt(14)
                if tx: r2.font.color.rgb = DRGB.from_string(tx)
        for _ in range(5):
            self.para("", indent=False)
        city = (c.get("city") or "").strip()
        self.para((city + " — " if city else "") + str(datetime.now().year), True, 14, C, False, mu or tx)
        # muqovadan keyin yangi bo'lim — sahifa raqami 2 dan
        new = self.d.add_section(WD_SECTION.NEW_PAGE)
        new.footer.is_linked_to_previous = False
        _page_number(new)
        self.d.sections[0].footer.is_linked_to_previous = False

    def contents(self, sections):
        C = WD_ALIGN_PARAGRAPH.CENTER
        self.para({"uz": "REJA", "ru": "СОДЕРЖАНИЕ", "en": "CONTENTS", "ky": "МАЗМУНУ", "kk": "МАЗМҰНЫ", "tg": "МУНДАРИҶА"}[self.lang], True, 14, C, False, after=10)
        for s in sections:
            self.para(s["heading"], True, 14, WD_ALIGN_PARAGRAPH.LEFT, False)
            for sub in s.get("subs", []):
                p = self.para(sub, False, 14, WD_ALIGN_PARAGRAPH.LEFT, False)
                p.paragraph_format.left_indent = Cm(1)
        self.page_break()

    def section(self, heading, blocks, first=False):
        if not first:
            self.page_break()
        self.para(heading, True, 14, WD_ALIGN_PARAGRAPH.CENTER, False, after=8)
        for b in blocks:
            if not isinstance(b, dict):
                continue
            if b.get("h"):
                self.para(b["h"], True, 14, WD_ALIGN_PARAGRAPH.CENTER, False, before=6, after=6)
            elif b.get("table"):
                self.table(b.get("cap", ""), b["table"])
            elif b.get("img"):
                self.image(b["img"], b.get("cap", ""))
            elif b.get("p"):
                self.para(b["p"].strip())

    def table(self, cap, rows):
        rows = [[str(c) for c in r] for r in rows if isinstance(r, list) and r][:12]
        if len(rows) < 2:
            return
        n = max(len(r) for r in rows)
        rows = [r + [""] * (n - len(r)) for r in rows]
        if cap:
            self.para(cap, True, 12, WD_ALIGN_PARAGRAPH.RIGHT, False, before=6, after=2)
        t = self.d.add_table(rows=len(rows), cols=n)
        t.style = "Table Grid"
        hc = (self.th[2] if self.th else "1F4E9A")
        for i, r in enumerate(rows):
            for j, v in enumerate(r):
                c = t.cell(i, j); c.text = ""
                pp = c.paragraphs[0]; pp.paragraph_format.first_line_indent = None
                pp.paragraph_format.line_spacing = 1.0
                run = pp.add_run(v); run.font.size = DPt(12); run.bold = i == 0
                if i == 0:
                    run.font.color.rgb = DRGB(255, 255, 255)
                    shd = OxmlElement("w:shd"); shd.set(dqn("w:val"), "clear"); shd.set(dqn("w:color"), "auto"); shd.set(dqn("w:fill"), hc)
                    c._tc.get_or_add_tcPr().append(shd)
        self.para("", after=4)

    def image(self, im, cap):
        try:
            data = im["bytes"] if isinstance(im, dict) else im
            pic = Image.open(io.BytesIO(data)).convert("RGB")
            pic.thumbnail((1400, 1400))
            buf = io.BytesIO(); pic.save(buf, "JPEG", quality=85); buf.seek(0)
            p = self.d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.first_line_indent = None
            w = 14 if pic.width >= pic.height else 9
            p.add_run().add_picture(buf, width=Cm(w))
            if cap:
                self.para(cap, False, 12, WD_ALIGN_PARAGRAPH.CENTER, False, italic=True, after=6)
        except Exception as e:
            logging.info("paper image: %s", e)

    def tests(self, blocks):
        self.para({"uz": "TEST SAVOLLARI", "ru": "ТЕСТОВЫЕ ВОПРОСЫ", "en": "TEST QUESTIONS", "ky": "ТЕСТ СУРООЛОРУ", "kk": "ТЕСТ СҰРАҚТАРЫ", "tg": "САВОЛҲОИ ТЕСТӢ"}[self.lang], True, 14,
                  WD_ALIGN_PARAGRAPH.CENTER, False, after=8)
        keys = []
        for i, b in enumerate([b for b in blocks if isinstance(b, dict) and b.get("q")], 1):
            self.para(f"{i}. {b['q']}", True, 14, WD_ALIGN_PARAGRAPH.LEFT, False, before=6)
            for letter, ans in zip("ABCD", b.get("a", [])):
                clean = re.sub(r"^[A-D][).]\s*", "", str(ans))
                p = self.para(f"{letter}) {clean}", False, 14, WD_ALIGN_PARAGRAPH.LEFT, False)
                p.paragraph_format.left_indent = Cm(1)
            keys.append(f"{i}-{b.get('c', '?')}")
        self.page_break()
        self.para({"uz": "TO'G'RI JAVOBLAR KALITI", "ru": "КЛЮЧ ОТВЕТОВ", "en": "ANSWER KEY", "ky": "ЖООПТОРДУН АЧКЫЧЫ", "kk": "ЖАУАПТАР КІЛТІ", "tg": "КАЛИДИ ҶАВОБҲО"}[self.lang], True, 14,
                  WD_ALIGN_PARAGRAPH.CENTER, False, after=8)
        self.para(",  ".join(keys), False, 14, WD_ALIGN_PARAGRAPH.LEFT, False)

    def references(self, refs):
        self.page_break()
        self.para({"uz": "FOYDALANILGAN ADABIYOTLAR", "ru": "СПИСОК ЛИТЕРАТУРЫ", "en": "REFERENCES", "ky": "ПАЙДАЛАНЫЛГАН АДАБИЯТТАР", "kk": "ПАЙДАЛАНЫЛҒАН ӘДЕБИЕТТЕР", "tg": "АДАБИЁТИ ИСТИФОДАШУДА"}[self.lang], True, 14,
                  WD_ALIGN_PARAGRAPH.CENTER, False, after=8)
        for i, r in enumerate(refs, 1):
            self.para(f"{i}. {r}", False, 14, WD_ALIGN_PARAGRAPH.JUSTIFY, False)

    def bytes(self) -> bytes:
        out = io.BytesIO(); self.d.save(out)
        return out.getvalue()


def page_count(o, kind) -> int:
    b = brief_dict(o)
    m = re.search(r"\d+", b.get("pages", "") or b.get("count", ""))
    if m and kind != "test":
        return max(5, min(int(m.group()), 45))
    return {"article": 6, "lesson": 6, "test": 6}.get(kind, 30 if o["service"] == "kurs" else 15)


# ------------------------------------------------------------------ asosiy kirish nuqtasi
def safe_name(s: str) -> str:
    s = re.sub(r"[^\w\s-]", "", s, flags=re.U).strip()
    return (re.sub(r"\s+", "_", s)[:50] or "ish")


FIX_RULES = """
================ TUZATISH ================
MIJOZNING TUZATISH TALABI (eng muhim — albatta to'liq bajar):
{fix}

AVVALGI VARIANT (mijozga yuborilgan):
{prev}

VAZIFA: avvalgi variantni asos qilib ol. Mijoz so'ramagan joylarni o'zgartirma — mazmun, tartib va matnlar saqlansin.
Faqat so'ralgan o'zgarishlarni kirit: qo'shish so'ralsa — yangi slaydlar qo'sh (mavzu bo'yicha mos joyga), olib tashlash yoki
o'zgartirish so'ralsa — shuni qil. Raqam/fakt so'ralsa — faqat ishonchli, umum qabul qilingan ma'lumot yoz.
Bu tuzatishda slaydlar soni qoidasi o'rniga: "slides" uzunligi {lo}–{hi} ta bo'lsin."""


def deck_text(pptx_bytes: bytes) -> str:
    """Tayyor PPTX dan slaydlar matni (eski buyurtmalar uchun — JSON saqlanmagan bo'lsa)."""
    from pptx import Presentation
    prs = Presentation(io.BytesIO(pptx_bytes))
    out = []
    for i, sl in enumerate(prs.slides, 1):
        t = []
        for sh in sl.shapes:
            if sh.has_text_frame:
                x = " ".join(p.text.strip() for p in sh.text_frame.paragraphs if p.text.strip())
                if x and not re.fullmatch(r"\d{1,2}|VS|\d{4}", x):
                    t.append(x)
        out.append(f"[{i}-slayd] " + " | ".join(t))
    return "\n".join(out)


def new_alphabet(o) -> bool:
    """Mijoz «Yangi alifbo (ö, ğ, ş, ç)» ni tanlaganmi."""
    sc = (brief_dict(o).get("script") or "").lower()
    return any(x in sc for x in ("yangi", "новая", "new", "ö"))


async def generate(bot, o, svc_name: str, client_lang: str, progress=None, fix: str = "", prev=None, out: dict | None = None):
    name, data, info = await _generate(bot, o, svc_name, client_lang, progress, fix, prev, out)
    if new_alphabet(o) and work_lang(o, client_lang) == "uz":  # 🔤 yangi o'zbek alifbosi — tayyor faylni o'giramiz
        try:
            import alifbo
            data = await asyncio.to_thread(alifbo.pptx_to_new if name.endswith(".pptx") else alifbo.docx_to_new, data)
            info += ", yangi alifboda"
        except Exception as e:
            logging.warning("yangi alifbo: %s", e)
    return name, data, info


async def _generate(bot, o, svc_name: str, client_lang: str, progress=None, fix: str = "", prev=None, out: dict | None = None):
    """→ (fayl_nomi, baytlar, qisqa_hisobot). progress(stage, done, total) — holat xabarini yangilash uchun.
    fix — mijozning tuzatish talabi; prev — avvalgi variant (JSON dict yoki slaydlar matni); out["json"] — slaydlar JSON."""

    async def step(stage, done=0, total=0):
        if progress:
            try:
                await progress(stage, done, total)
            except Exception as e:  # holat xabari ishni to'xtatmasin
                logging.warning("progress: %s", e)
    kind = kind_for(o)
    if not kind:
        raise AutoError("Bu xizmat avtomatik qilinmaydi")
    lang = work_lang(o, client_lang)
    images, blocks, texts = await collect_files(bot, o)
    note = (f"Mijoz {len(images)} ta rasm" + (f", {len(blocks)} ta PDF" if blocks else "") +
            (f", {len(texts)} ta fayl matni" if texts else "") + " yubordi (yuqorida).") if (images or blocks or texts) else ""
    rules = role_rules(o["files"])
    if rules:
        note = (note + "\n" + rules).strip()
    ctx = order_context(o, svc_name, note)
    try:  # 📖 Vikipediya — faktlar uchun tayanch
        facts = await MD.wiki_facts(o["topic"], lang)
    except Exception:
        facts = ""
    if facts:
        ctx += ("\n\n📖 VIKIPEDIYADAN MA'LUMOT (faktlar, sanalar, raqamlar, nomlarni shunga tayanib to'g'ri yoz; "
                "so'zma-so'z ko'chirma, o'z so'zing bilan bayon qil; mavzuga aloqasiz qismlarini e'tiborsiz qoldir):\n" + facts)

    await step("read")
    if kind == "slides":
        n = slide_count(o)
        await step("write")
        notes = (o["package"] or "") in ("pro", "premium")
        prompt = slides_prompt(ctx, lang, n, len(images), notes)
        _art = art_style(o)
        if classic_style(o) is not None:
            prompt += ("\n\n📄 KLASSIK ODDIY USLUB: barcha slaydlar layout \"bullets\"; har slaydda 4–5 ta punkt, har biri 1–2 gapli; "
                       "sodda va tushunarli, oddiy talaba tilida yoz — dabdabali iboralar, emoji va murakkab atamalarsiz. "
                       "photo/callout/chart ishlatma; img_query faqat 2–3 ta slayd uchun (aniq obyekt), qolganlarida bo'sh.")
        if _art:
            prompt += ("\n\n🖼 DIZAYN RASMLI: HAR BIR slayd uchun \"img_query\" majburiy (barcha layoutlarda) va \"cover_query\" majburiy — "
                       "INGLIZCHA, 2–4 so'z, slayd mazmuniga mos aniq obyekt yoki manzara"
                       + (" (alohida obyekt: masalan \"human brain\", \"DNA model\", \"atom model\")" if AD.STYLES[_art["fam"]]["png"] else
                          " (manzara, bino, tarixiy sahna: masalan \"Samarkand Registan\", \"medieval battle painting\")")
                       + ". photo va callout layoutlarini ISHLATMA — dizayn o'zi rasmli. Har slaydda 3 ta point.")
        if fix:
            if isinstance(prev, dict):
                lo = len(prev.get("slides") or []) or max(n - 4, 2)
                prev_s = json.dumps(prev, ensure_ascii=False)
            else:
                lo = max(n - 4, 2, len(re.findall(r"\[\d+-slayd\]", prev or "")) - 4)
                prev_s = prev or "(saqlanmagan — buyurtma bo'yicha qaytadan, tuzatishni hisobga olib yoz)"
            prompt += FIX_RULES.format(fix=fix, prev=prev_s[:30000], lo=lo, hi=lo + 6)
        raw = await claude(SLIDES_SYSTEM, content_blocks(prompt, images, blocks, texts),
                           max_tokens=16000 if fix else 12000, schema=SLIDES_SCHEMA)
        d = parse_json(raw)
        if out is not None:
            out["json"] = d
        await step("build")
        tn, subj, tier = deck_design(o)
        art = art_style(o)
        cls = classic_style(o)
        try:
            await attach_web_images(d, tier, art or ({"fam": "epic"} if cls is not None else None))
        except Exception as e:
            logging.warning("web rasmlar: %s", e)
        return await _deck_out(o, d, images, lang, tier, tn, subj, art, cls)

    if kind == "bmiplan":
        return await _bmiplan_out(o, ctx, lang, images, blocks, texts, step, fix)
    return await _paper_out(bot, o, ctx, lang, kind, images, blocks, texts, step, fix, svc_name)


# ------------------------------------------------------------------ 🎓 BMI rejasi va adabiyotlar sharhi (Word)
BMIPLAN_SCHEMA = _o({
    "cover": _o({k: _S for k in ("ministry", "university", "faculty", "author", "group", "teacher", "subject", "city")}),
    "title": _S, "relevance": _S, "aim": _S, "tasks": _arr(_S), "object": _S, "subject": _S, "novelty": _S,
    "methods": _arr(_S), "practical": _S,
    "chapters": _arr(_o({"heading": _S, "paras": _arr(_o({"h": _S, "guide": _S}))})),
    "review": _arr(_o({"source": _S, "summary": _S})),
    "references": _arr(_S),
})


def bmiplan_prompt(ctx: str, lang: str, pages: int = 15) -> str:
    big = pages >= 22
    nch, nrev = (4 if pages >= 30 else 3), min(14, 6 + pages // 5)
    return f"""{ctx}

Vazifa: bitiruv malakaviy ishi (BMI) uchun ILMIY RAHBAR / TALABA foydalanadigan REJA va ADABIYOTLAR SHARHI hujjatini tuz.
Bu BMI matnining o'zi EMAS — talaba ishni o'zi yozishi uchun yo'l xaritasi. Boblarning tayyor matnini YOZMA.
Til: {LANG_NAMES[lang]}. Faqat JSON:
- cover: titul ma'lumotlari (buyurtmada bo'lsa; bo'lmasa bo'sh; ministry — "O'ZBEKISTON RESPUBLIKASI OLIY TA'LIM, FAN VA INNOVATSIYALAR VAZIRLIGI" kabi ish tilida)
- title: BMI mavzusi
- relevance: mavzuning dolzarbligi — {'4 xatboshi (14–18 gap)' if big else '2 qisqa xatboshi (5–7 gap)'}, qaysi muammo nima uchun muhim
- aim: ishning maqsadi (1–2 gap); tasks: 4–6 ta vazifa
- object, subject: tadqiqot obyekti va predmeti (1–2 gapdan)
- novelty: ilmiy yangiligi qanday bo'lishi mumkin ({'5–6' if big else '2–3'} gap, taklif sifatida)
- methods: 4–6 ta tadqiqot usuli
- practical: amaliy ahamiyati ({'5–6' if big else '2–3'} gap)
- chapters: {nch} bob (har biri 3 paragraf) — heading: "I BOB. …"; paras[].h: "1.1. …"; paras[].guide: shu paragrafda NIMALAR yoritilishi, qanday ma'lumot/tahlil/jadval kerakligi, qaysi manbalarga tayanish — {'8–11' if big else '3–5'} gap, yo'riqnoma ko'rinishida ("Bu paragrafda … yoritiladi", "… jadval tuzish tavsiya etiladi")
- review: {nrev} ta manba sharhi — source: muallif va asar; summary: unda mavzuga oid nima bor, BMIda qanday foydalanish mumkin ({'5–7' if big else '2–3'} gap)
- references: 12–18 ta adabiyot (O'zbekiston qonun/farmonlari, darsliklar, monografiyalar, maqolalar; standart bibliografik ko'rinishda)
📚 Manbalar FAQAT haqiqatan mavjud, ishonchingiz komil bo'lganlari bo'lsin; shubhali bo'lsa — kamroq, lekin haqiqiy."""


async def _bmiplan_out(o, ctx, lang, images, blocks, texts, step, fix):
    if fix:
        ctx += ("\n\nMIJOZNING TUZATISH TALABI (eng muhim — albatta bajar): " + fix)
    await step("plan")
    pages = page_count(o, "paper")
    d = parse_json(await claude(PAPER_SYSTEM, content_blocks(bmiplan_prompt(ctx, lang, pages), images, blocks, texts),
                                max_tokens=16000, schema=BMIPLAN_SCHEMA))
    # 📏 so'ralgan hajmga yetkazish: yetmagan qismi — «Uslubiy tavsiyalar» bo'limi (yozish, rasmiylashtirish, kalendar reja, himoya)
    got = len(json.dumps(d, ensure_ascii=False)) // 7
    need = pages * WORDS_PER_PAGE - 500 - got
    extra = []
    if need > 350:
        await step("write", 1, 2)
        tip = (f"Yuqoridagi BMI rejasi uchun qo'shimcha bo'lim yoz: «BMIni yozish va himoya qilish bo'yicha uslubiy tavsiyalar» — ~{need} so'z. "
               "Kichik sarlavhalar (h) va xatboshilar (p): ishni yozish bosqichlari va kalendar reja (haftalar bo'yicha), har bir bobni yozish "
               "texnikasi, manbalar bilan ishlash va iqtibos keltirish qoidalari, tajriba-sinov/tahlil o'tkazish yo'riqnomasi (mavzuga mos), "
               "rasmiylashtirish talablari (shrift, interval, hoshiyalar, jadval va rasmlar, adabiyotlar ro'yxati standarti), antiplagiat, "
               "ilmiy rahbar bilan ishlash, himoya nutqi tuzilmasi va komissiya beradigan 10–15 ta ehtimoliy savol va ularga javob yo'nalishi. "
               "Bu yo'riqnoma — BMI matnining o'zi emas.")
        try:
            raw = await claude(PAPER_SYSTEM, content_blocks(ctx + "\n\n" + json.dumps({"title": d.get("title"), "chapters": d.get("chapters")},
                                                                                         ensure_ascii=False)[:6000] + "\n\n" + tip, [], [], []),
                               max_tokens=min(16000, int(need * 3.2) + 1500), schema=BLOCKS_SCHEMA)
            extra = parse_json(raw).get("blocks", [])
        except Exception as e:
            logging.warning("bmi tavsiyalar: %s", e)
    await step("build")
    L_ = {"uz": dict(wt="BMI REJASI VA ADABIYOTLAR SHARHI", plan="REJA", intro="KIRISH QISMI TUZILMASI", rel="Mavzuning dolzarbligi",
                     aim="Ishning maqsadi", tasks="Ishning vazifalari", obj="Tadqiqot obyekti", subj="Tadqiqot predmeti",
                     nov="Ilmiy yangiligi", met="Tadqiqot usullari", prac="Amaliy ahamiyati", guide="BOBLAR BO'YICHA YO'RIQNOMA",
                     rev="ADABIYOTLAR SHARHI", kirish="KIRISH", xul="XULOSA VA TAKLIFLAR", adab="FOYDALANILGAN ADABIYOTLAR"),
          "ru": dict(wt="ПЛАН ВКР И ОБЗОР ЛИТЕРАТУРЫ", plan="ПЛАН", intro="СТРУКТУРА ВВЕДЕНИЯ", rel="Актуальность темы",
                     aim="Цель работы", tasks="Задачи работы", obj="Объект исследования", subj="Предмет исследования",
                     nov="Научная новизна", met="Методы исследования", prac="Практическая значимость", guide="РЕКОМЕНДАЦИИ ПО ГЛАВАМ",
                     rev="ОБЗОР ЛИТЕРАТУРЫ", kirish="ВВЕДЕНИЕ", xul="ЗАКЛЮЧЕНИЕ И ПРЕДЛОЖЕНИЯ", adab="СПИСОК ЛИТЕРАТУРЫ")}
    t = L_.get(lang, L_["uz"]) if lang != "en" else dict(L_["uz"], wt="THESIS OUTLINE AND LITERATURE REVIEW", plan="OUTLINE",
                                                          intro="INTRODUCTION STRUCTURE", guide="CHAPTER GUIDE", rev="LITERATURE REVIEW",
                                                          kirish="INTRODUCTION", xul="CONCLUSION", adab="REFERENCES")
    chs = [c for c in d.get("chapters") or [] if isinstance(c, dict) and c.get("heading")]
    if not chs:
        raise AutoError("Reja tuzilmadi")
    paper = Paper(lang, theme_no(o, "cover"))
    paper.cover(d.get("cover"), t["wt"], d.get("title") or o["topic"])
    plan = [{"p": t["kirish"]}]
    for c in chs:
        plan.append({"p": c["heading"]})
        plan += [{"p": "      " + p["h"]} for p in c.get("paras") or [] if p.get("h")]
    plan += [{"p": t["xul"]}, {"p": t["adab"]}]
    paper.section(t["plan"], plan, first=True)
    intro = [{"h": t["rel"]}, {"p": d.get("relevance") or ""}, {"h": t["aim"]}, {"p": d.get("aim") or ""},
             {"h": t["tasks"]}] + [{"p": f"{i}. {x}"} for i, x in enumerate(d.get("tasks") or [], 1)] + \
            [{"h": t["obj"]}, {"p": d.get("object") or ""}, {"h": t["subj"]}, {"p": d.get("subject") or ""},
             {"h": t["nov"]}, {"p": d.get("novelty") or ""}, {"h": t["met"]}] + [{"p": f"— {x}"} for x in d.get("methods") or []] + \
            [{"h": t["prac"]}, {"p": d.get("practical") or ""}]
    paper.section(t["intro"], [b for b in intro if b.get("h") or (b.get("p") or "").strip()])
    guide = []
    for c in chs:
        guide.append({"h": c["heading"]})
        for p in c.get("paras") or []:
            guide += [{"h": p.get("h", "")}, {"p": p.get("guide", "")}]
    paper.section(t["guide"], [b for b in guide if (b.get("h") or b.get("p") or "").strip()])
    rev = d.get("review") or []
    if rev:
        paper.section(t["rev"], [x for r in rev for x in ({"h": r.get("source", "")}, {"p": r.get("summary", "")})])
    if extra:
        paper.section({"ru": "МЕТОДИЧЕСКИЕ РЕКОМЕНДАЦИИ ПО НАПИСАНИЮ И ЗАЩИТЕ", "en": "GUIDELINES FOR WRITING AND DEFENSE"}.get(
            lang, "BMIni YOZISH VA HIMOYA QILISH BO'YICHA USLUBIY TAVSIYALAR"), extra)
    if d.get("references"):
        paper.references([str(r) for r in d["references"]])
    return (f"{safe_name('BMI rejasi - ' + (d.get('title') or o['topic']))}.docx", paper.bytes(),
            f"BMI rejasi: {len(chs)} bob, {len(rev)} ta manba sharhi, {len(d.get('references') or [])} ta adabiyot"
            + (", uslubiy tavsiyalar" if extra else "") + f" (~{pages} bet)")


async def _deck_out(o, d, images, lang, tier, tn, subj, art, cls):
    if True:
        if tier == "oddiy":
            col = plain_color(o)
            deck = PD.RibbonDeck(lang, col)
            data = deck.build(d, images)
            return f"{safe_name(d.get('title') or o['topic'])}.pptx", data, f"{deck.n} ta slayd, oddiy dizayn ({PD.label(col)})"
        if cls is not None:
            deck = ClassicDeck(cls, lang)
            data = deck.build(d, images)
            return (f"{safe_name(d.get('title') or o['topic'])}.pptx", data, f"{deck.n} ta slayd, {CD.label(cls)} uslubida")
        if art:
            deck = ArtDeck(art["fam"], lang, tier, art)
            data = deck.build(d, images)
            return (f"{safe_name(d.get('title') or o['topic'])}.pptx", data,
                    f"{deck.n} ta slayd, {AD.label(art['fam'])} ({art['tier']}) dizayni, animatsiyali")
        deck = Deck(tn, lang, subj, tier)
        data = deck.build(d, images)
        design = f"🎯 {SD.NAMES[subj]} dizayni ({tier})" if subj else f"shablon №{deck.tn}"
        return f"{safe_name(d.get('title') or o['topic'])}.pptx", data, f"{deck.n} ta slayd, {design}, animatsiyali"


async def _paper_out(bot, o, ctx, lang, kind, images, blocks, texts, step, fix, svc_name):
    pages = page_count(o, kind)
    if fix:
        ctx += ("\n\nMIJOZNING TUZATISH TALABI (avvalgi variantga; eng muhim — albatta bajar): " + fix)
    await step("plan")
    outline = parse_json(await claude(PAPER_SYSTEM, content_blocks(paper_outline_prompt(ctx, lang, pages, kind), images, blocks, texts),
                                      max_tokens=4000, schema=OUTLINE_SCHEMA))
    secs = [s for s in outline.get("sections", []) if isinstance(s, dict) and s.get("heading")]
    if not secs:
        raise AutoError("Reja tuzilmadi")
    total_words = pages * WORDS_PER_PAGE - 350  # titul + reja + adabiyotlar
    tot_share = sum(float(s.get("share") or 0) for s in secs) or 1

    async def one(sec):
        words = max(180, int(total_words * float(sec.get("share") or 1 / len(secs)) / tot_share))
        mt = min(16000, int(words * 3.2) + 1500)
        raw = await claude(PAPER_SYSTEM, content_blocks(section_prompt(ctx, lang, outline, sec, words, kind), images[:3], [], texts[:1]),
                           max_tokens=mt, schema=BLOCKS_SCHEMA)
        return parse_json(raw).get("blocks", [])

    sem = asyncio.Semaphore(4)
    done_n = [0]
    await step("write", 0, len(secs))

    async def guarded(sec):
        async with sem:
            res = await one(sec)
        done_n[0] += 1
        await step("write", done_n[0], len(secs))
        return res

    async def pic(sec):
        q = (sec.get("img_query") or "").strip()
        if kind != "paper" or not q:
            return None
        try:
            return await wiki_image(q)
        except Exception:
            return None
    got = await asyncio.gather(asyncio.gather(*(guarded(s) for s in secs)), asyncio.gather(*(pic(s) for s in secs)))
    bodies, pics = got
    n_img = 0
    for sec, body, im in zip(secs, bodies, pics):
        if im is None:
            continue
        n_img += 1
        cap = f"{n_img}-rasm. " + (sec.get("img_cap") or "").strip()
        at = next((i + 1 for i, b in enumerate(body) if isinstance(b, dict) and b.get("p")), len(body))
        body.insert(at, {"img": im, "cap": cap})
    if n_img and outline.get("references") is not None:
        outline.setdefault("references", []).append("Rasmlar: Wikimedia Commons ochiq litsenziyali fotolari (commons.wikimedia.org)")
    await step("build")
    paper = Paper(lang, theme_no(o, "cover"))
    paper.cover(outline.get("cover"), outline.get("work_type") or svc_name.upper(), outline.get("title") or o["topic"])
    if kind == "test":
        paper.tests([b for body in bodies for b in body])
    else:
        paper.contents(secs)
        for i, (sec, body) in enumerate(zip(secs, bodies)):
            paper.section(sec["heading"], body, first=(i == 0))
        if outline.get("references"):
            paper.references([str(r) for r in outline["references"]])
    words = sum(len(str(b.get("p", ""))) // 7 for body in bodies for b in body if isinstance(b, dict))
    return (f"{safe_name(outline.get('title') or o['topic'])}.docx", paper.bytes(),
            f"{len(secs)} bo'lim, ~{max(words // WORDS_PER_PAGE, 1) + 3} bet"
            + (f", {n_img} rasm" if n_img else "")
            + (f", {sum(1 for body in bodies for b in body if isinstance(b, dict) and b.get('table'))} jadval" if kind == "paper" else "")
            + (f", muqova №{paper.tn}" if paper.tn else ""))


# ------------------------------------------------------------------ 🧾 chek o'qish
CHEQUE_SYSTEM = """Sen to'lov cheklarini (Click, Payme, Uzum, Paynet, bank ilovalari skrinshotlari) o'qiydigan yordamchisan.
Faqat JSON qaytar. Ko'rmagan narsangni o'ylab topma — bilmasang null yoz."""

CHEQUE_PROMPT = """Bu rasm to'lov chekimi? Undan ma'lumotlarni ol.
JSON:
{"is_receipt": true/false,
 "success": true/false/null,            // to'lov muvaffaqiyatli o'tganmi (Успешно, Muvaffaqiyatli, Выполнено, ✓)
 "amount": 25000,                        // o'tkazilgan summa so'mda, butun son (komissiyasiz asosiy summa); bo'lmasa null
 "recipient_card_last4": "9012",         // QABUL QILUVCHI karta raqamining oxirgi 4 raqami; bo'lmasa null
 "recipient_name": "…",                  // qabul qiluvchi ismi (bo'lsa)
 "datetime": "2026-11-14 15:30",         // chekdagi sana va vaqt (YYYY-MM-DD HH:MM); bo'lmasa null
 "edited_signs": false}                  // tahrirlangan/soxta belgilar ko'rinsa true (shriftlar mos emas, raqamlar ustidan yozilgan)"""


async def read_cheque(data: bytes, mime: str = "image/jpeg") -> dict:
    if mime == "application/pdf":
        block = {"type": "document", "source": {"type": "base64", "media_type": mime, "data": base64.b64encode(data).decode()}}
    else:
        im = Image.open(io.BytesIO(data)).convert("RGB")
        im.thumbnail((1600, 1600))
        out = io.BytesIO(); im.save(out, "JPEG", quality=90)
        block = {"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": base64.b64encode(out.getvalue()).decode()}}
    raw = await claude(CHEQUE_SYSTEM, [block, {"type": "text", "text": CHEQUE_PROMPT}], max_tokens=1500, retries=1, schema=CHEQUE_SCHEMA)
    return parse_json(raw)


# ------------------------------------------------------------------ 📝 Oddiy paket: qo'lda qilingandek oddiy slaydlar
class PlainDeck:
    """Oq fon, qora matn, oddiy sarlavha va nuqtali ro'yxat — talaba PowerPoint'da o'zi qilgandek."""
    BLUE = RGBColor(0x1F, 0x3A, 0x68)
    BLACK = RGBColor(0x1A, 0x1A, 0x1A)
    GRAY = RGBColor(0x55, 0x55, 0x55)

    def __init__(self, lang: str):
        self.lang = lang
        self.p = Presentation()
        self.p.slide_width, self.p.slide_height = Inches(13.333), Inches(7.5)
        self.blank = self.p.slide_layouts[6]
        self.n = 0

    def slide(self):
        self.n += 1
        s = self.p.slides.add_slide(self.blank)
        s.background.fill.solid()
        s.background.fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        return s

    def box(self, s, x, y, w, h, lines, size, color=None, bold=False, align=PP_ALIGN.LEFT, bullet=False, minsize=14):
        tb = s.shapes.add_textbox(x, y, w, h)
        tf = tb.text_frame
        tf.word_wrap = True
        if isinstance(lines, str):
            lines = [lines]
        total = sum(len(str(l)) for l in lines)
        # oddiy avto-o'lcham: matn ko'p bo'lsa shrift kichrayadi
        area = (w / 914400) * (h / 914400)
        while size > minsize and total * (size / 72 * 0.5) * (size / 72 * 1.35) * 1.15 > area * 0.85:
            size -= 1
        for i, l in enumerate(lines):
            par = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
            par.alignment = align
            par.space_after = Pt(6 if bullet else 2)
            r = par.add_run()
            r.text = (("• " if bullet else "") + str(l)).strip()
            f = r.font
            f.size, f.bold, f.name = Pt(size), bold, "Calibri"
            f.color.rgb = color or self.BLACK
        return tb

    def title(self, s, txt):
        self.box(s, Inches(0.7), Inches(0.45), Inches(11.9), Inches(1.0), txt, 34, self.BLUE, True, minsize=24)
        ln = s.shapes.add_connector(1, Inches(0.7), Inches(1.45), Inches(12.6), Inches(1.45))
        ln.line.color.rgb = self.BLUE
        ln.line.width = Pt(1.5)

    @staticmethod
    def pt_lines(points):
        out = []
        for p in points or []:
            if isinstance(p, dict):
                h, t = str(p.get("h") or "").strip(), str(p.get("t") or "").strip()
                out.append(f"{h} — {t}" if h and t else h or t)
            elif p:
                out.append(str(p))
        return out

    def build(self, d, images) -> bytes:
        tr = {"uz": ("Reja", "Xulosa", "Bajardi", "Qabul qildi", "E'tiboringiz uchun rahmat!"),
              "ru": ("План", "Заключение", "Выполнил(а)", "Проверил(а)", "Спасибо за внимание!"),
              "en": ("Outline", "Conclusion", "Prepared by", "Checked by", "Thank you for your attention!"), "ky": ("План", "Корутунду", "Аткарган", "Текшерген", "Көңүл бурганыңыздарга рахмат!"),
              "kk": ("Жоспар", "Қорытынды", "Орындаған", "Тексерген", "Назарларыңызға рахмет!"),
              "tg": ("Нақша", "Хулоса", "Иҷро кард", "Санҷид", "Ташаккур барои диққататон!")}[self.lang if self.lang in ("uz", "ru", "en", "ky", "kk", "tg") else "uz"]
        cv = d.get("cover") or {}
        # 1. Titul
        s = self.slide()
        if cv.get("university"):
            self.box(s, Inches(0.8), Inches(0.5), Inches(11.7), Inches(0.8), cv["university"], 20, self.GRAY, False, PP_ALIGN.CENTER)
        self.box(s, Inches(0.8), Inches(2.2), Inches(11.7), Inches(1.9), d.get("title") or "", 40, self.BLUE, True, PP_ALIGN.CENTER, minsize=28)
        if d.get("subtitle"):
            self.box(s, Inches(1.5), Inches(4.0), Inches(10.3), Inches(0.9), d["subtitle"], 20, self.GRAY, False, PP_ALIGN.CENTER)
        who = [x for x in (cv.get("author"), cv.get("group")) if x]
        if who:
            self.box(s, Inches(7.3), Inches(5.3), Inches(5.3), Inches(0.9), [f"{tr[2]}: {who[0]}"] + who[1:], 18, self.BLACK, False, PP_ALIGN.RIGHT)
        if cv.get("teacher"):
            self.box(s, Inches(7.3), Inches(6.15), Inches(5.3), Inches(0.5), f"{tr[3]}: {cv['teacher']}", 18, self.BLACK, False, PP_ALIGN.RIGHT)
        # 2. Reja
        if d.get("plan"):
            s = self.slide()
            self.title(s, tr[0])
            self.box(s, Inches(0.9), Inches(1.8), Inches(11.5), Inches(5.2), [f"{i}. {p}" for i, p in enumerate(d["plan"], 1)], 26)
        # 3. Kontent
        imgs = list(images or [])
        for k, sl in enumerate(d.get("slides") or []):
            s = self.slide()
            self.title(s, sl.get("title") or "")
            lines = self.pt_lines(sl.get("points"))
            st = sl.get("stat") or {}
            if st.get("value"):
                lines.append(f"{st.get('value')} — {st.get('label') or ''} {st.get('text') or ''}".strip())
            img = imgs.pop(0) if imgs and k % 2 == 0 else None
            if img:
                self.box(s, Inches(0.8), Inches(1.75), Inches(7.0), Inches(5.3), lines, 22, bullet=True)
                try:
                    pic = s.shapes.add_picture(io.BytesIO(img), Inches(8.1), Inches(1.9))
                    r = min(Inches(4.6) / pic.width, Inches(4.8) / pic.height)
                    pic.width, pic.height = int(pic.width * r), int(pic.height * r)
                except Exception:
                    pass
            else:
                self.box(s, Inches(0.8), Inches(1.75), Inches(11.8), Inches(5.3), lines, 24, bullet=True)
        # 4. Xulosa
        if d.get("conclusion"):
            s = self.slide()
            self.title(s, tr[1])
            self.box(s, Inches(0.8), Inches(1.75), Inches(11.8), Inches(5.3), self.pt_lines(d["conclusion"]), 24, bullet=True)
        # 5. Rahmat
        s = self.slide()
        self.box(s, Inches(0.8), Inches(3.0), Inches(11.7), Inches(1.4), d.get("thanks") or tr[4], 40, self.BLUE, True, PP_ALIGN.CENTER)
        out = io.BytesIO()
        self.p.save(out)
        return out.getvalue()


# ------------------------------------------------------------------ 👀 bepul namuna: 1-slayd (titul) rasmi
def cover_preview(o, lang: str = "uz", img=None) -> bytes:
    """Mijozning o'z mavzusi va ismi bilan titul slaydi — JPEG, 'NAMUNA' suv belgisi bilan. API sarflanmaydi."""
    cls = classic_style(o)
    if cls is not None:
        bd = brief_dict(o)
        return CD.preview(cls, (o["topic"] if "topic" in o.keys() else "") or "Taqdimot", "", bd.get("author") or bd.get("name") or "")
    art = art_style(o)
    if art:
        bd = brief_dict(o)
        who = bd.get("author") or bd.get("name") or ""
        return AD.preview(art["fam"], (o["topic"] if "topic" in o.keys() else "") or "Taqdimot", "", who, img,
                          (o["id"] if "id" in o.keys() else 0) or 1, art)
    from PIL import Image, ImageDraw, ImageFont
    W, H = 1600, 900
    k = W / 13.333  # piksel / dyuym
    pt = H / 7.5 / 72  # piksel / punkt
    tn, subj, tier = deck_design(o)
    if tier == "oddiy":
        return plain_preview(o, lang)
    tn = tn or DEFAULT_THEME
    (_, bg, a1, a2, tx, mu, card, card_a, border, light, _f) = SD.theme(subj, tier) if subj else THEMES.get(tn, THEMES[DEFAULT_THEME])
    rgb = lambda h: tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    bgp = SD.background(subj, tier, "t") if subj else BASE / f"bg_t{tn}.jpg"
    img = Image.open(bgp).convert("RGB").resize((W, H)) if bgp.exists() else Image.new("RGB", (W, H), rgb(bg))
    img = img.convert("RGBA")
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    fd = BASE / "fonts"

    def F(size, bold=False):
        try:
            return ImageFont.truetype(str(fd / ("LiberationSans-Bold.ttf" if bold else "LiberationSans-Regular.ttf")), int(size))
        except Exception:
            return ImageFont.load_default()

    def wrap(txt, font, width, max_lines):
        words, lines, cur = str(txt).split(), [], ""
        for w in words:
            t = (cur + " " + w).strip()
            if d.textlength(t, font=font) <= width or not cur:
                cur = t
            else:
                lines.append(cur); cur = w
        if cur:
            lines.append(cur)
        if len(lines) > max_lines:
            lines = lines[:max_lines]
            lines[-1] = lines[-1].rstrip(".,;:") + "…"
        return lines

    bd = brief_dict(o)
    x0 = int(0.8 * k)
    # kicker chip
    kick = {"uz": "TAQDIMOT", "ru": "ПРЕЗЕНТАЦИЯ", "en": "PRESENTATION", "ky": "ПРЕЗЕНТАЦИЯ", "kk": "ПРЕЗЕНТАЦИЯ", "tg": "ПРЕЗЕНТАТСИЯ"}.get(lang, "TAQDIMOT")
    fk = F(13 * pt, True)
    cw = d.textlength(kick, font=fk) + 44
    y = int(1.35 * k)
    d.rounded_rectangle((x0, y, x0 + cw, y + 44), 22, fill=rgb(a1) + (40,), outline=rgb(a1) + (200,), width=2)
    d.text((x0 + 22, y + 22), kick, font=fk, fill=rgb(a1), anchor="lm")
    # sarlavha
    title = o["topic"] or ""
    size = 50 if len(title) <= 26 else 42 if len(title) <= 40 else 34
    ft = F(size * pt, True)
    ty = int(2.0 * k)
    for ln in wrap(title, ft, 7.0 * k, 4):
        d.text((x0, ty), ln, font=ft, fill=rgb(a1 if not light else tx))
        ty += int(size * pt * 1.08)
    sub = bd.get("subject") or ""
    if sub:
        fs = F(17 * pt)
        for ln in wrap(sub, fs, 6.6 * k, 2):
            d.text((x0, ty + 26), ln, font=fs, fill=rgb(mu)); ty += int(17 * pt * 1.25)
    # muallif
    who = (bd.get("title") or bd.get("who") or "").strip()
    if who:
        parts = [p.strip() for p in re.split(r"[,;\n]", who) if p.strip()]
        ay = int(5.45 * k)
        r = int(0.62 * k)
        d.ellipse((x0, ay, x0 + r, ay + r), fill=rgb(a1) + (255,))
        d.text((x0 + r // 2, ay + r // 2), (parts[0][:1] or "•").upper(), font=F(20 * pt, True), fill=(255, 255, 255), anchor="mm")
        d.text((x0 + int(0.8 * k), ay + 2), parts[0][:40], font=F(16 * pt, True), fill=rgb(tx))
        if len(parts) > 1:
            d.text((x0 + int(0.8 * k), ay + int(0.38 * k)), " · ".join(parts[1:4])[:70], font=F(12 * pt), fill=rgb(mu))
    # o'ngda reja kartasi (mijoz reja yozgan bo'lsa)
    plan_raw = bd.get("plan") or ""
    plan = [re.sub(r"^\s*\d+[.)]\s*", "", p).strip() for p in re.split(r"[\n;]|(?<=\D)\s(?=\d+[.)]\s)", plan_raw) if p.strip()]
    plan = [p for p in plan if len(p) > 2 and not re.search(r"o'zingiz|составьте|you make", p, re.I)][:5]
    if plan:
        cx, cy, cwd = int(8.35 * k), int(1.25 * k), int(4.2 * k)
        ch = int((0.95 + 0.72 * len(plan)) * k)
        d.rounded_rectangle((cx, cy, cx + cwd, cy + ch), 26, fill=rgb(card) + (int(card_a * 2.0) if card_a < 120 else 200,),
                            outline=rgb(border) + (160,), width=2)
        d.text((cx + int(0.35 * k), cy + int(0.3 * k)), {"uz": "REJA", "ru": "ПЛАН", "en": "OUTLINE", "ky": "ПЛАН", "kk": "ЖОСПАР", "tg": "НАҚША"}.get(lang, "REJA"),
               font=F(12 * pt, True), fill=rgb(a1))
        for i, item in enumerate(plan):
            yy = cy + int((0.8 + 0.72 * i) * k)
            b = int(0.46 * k)
            d.rounded_rectangle((cx + int(0.35 * k), yy, cx + int(0.35 * k) + b, yy + b), 12, fill=rgb(a1))
            d.text((cx + int(0.35 * k) + b // 2, yy + b // 2), str(i + 1), font=F(13 * pt, True), fill=(255, 255, 255), anchor="mm")
            ln = wrap(item, F(13 * pt), cwd - 1.3 * k, 1)
            d.text((cx + int(1.0 * k), yy + b // 2), ln[0] if ln else "", font=F(13 * pt), fill=rgb(tx), anchor="lm")
    # pastki chiziq
    fy = int(6.85 * k)
    d.text((x0, fy), "01", font=F(11 * pt, True), fill=rgb(mu))
    lx0, lx1, ly = int(1.35 * k), int(11.25 * k), int(6.97 * k) + 8
    for i in range(lx1 - lx0):
        t = i / (lx1 - lx0)
        c = tuple(int(rgb(a1)[j] * (1 - t) + rgb(a2)[j] * t) for j in range(3))
        d.line((lx0 + i, ly, lx0 + i, ly + 4), fill=c + (255,))
    d.text((int(12.75 * k), fy), str(datetime.now().year), font=F(11 * pt, True), fill=rgb(mu), anchor="ra")
    img = Image.alpha_composite(img, ov)
    # suv belgisi
    wm = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    fw = F(34, True)
    text = "NAMUNA · BIRZUMDA      "
    tw = wd.textlength(text, font=fw)
    col = (0, 0, 0, 30) if light else (255, 255, 255, 34)
    for yy in range(0, H * 2, 190):
        xx = -((yy // 190) % 2) * tw / 2
        while xx < W * 2:
            wd.text((xx, yy), text, font=fw, fill=col); xx += tw
    wm = wm.rotate(24, resample=Image.BICUBIC).crop((W // 2, H // 2, W // 2 + W, H // 2 + H))
    img = Image.alpha_composite(img, wm).convert("RGB")
    out = io.BytesIO()
    img.save(out, "JPEG", quality=88)
    return out.getvalue()


def plain_preview(o, lang: str = "uz") -> bytes:
    """Oddiy paket uchun 1-slayd namunasi — mijoz tanlagan rangda."""
    bd = brief_dict(o)
    return PD.preview(plain_color(o), o["topic"] or "", (bd.get("title") or "").split(",")[0].strip())


def plain_preview_old(o, lang: str = "uz") -> bytes:
    from PIL import ImageDraw, ImageFont
    W, H = 1600, 900
    img = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(img)
    fd = BASE / "fonts"
    F = lambda s, b=False: ImageFont.truetype(str(fd / ("LiberationSans-Bold.ttf" if b else "LiberationSans-Regular.ttf")), s)
    bd = brief_dict(o)
    title = o["topic"] or ""
    words, lines, cur = title.split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if d.textlength(t, font=F(64, True)) <= 1300 or not cur:
            cur = t
        else:
            lines.append(cur); cur = w
    lines.append(cur)
    y = 330 - len(lines) * 40
    for ln in lines[:3]:
        d.text((W / 2, y), ln, font=F(64, True), fill=(31, 58, 104), anchor="mm"); y += 82
    who = (bd.get("title") or "").split(",")[0].strip()
    if who:
        d.text((W - 120, 720), {"ru": "Выполнил(а): ", "en": "Prepared by: "}.get(lang, "Bajardi: ") + who, font=F(30), fill=(26, 26, 26), anchor="ra")
    wm = Image.new("RGBA", (W * 2, H * 2), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    txt = "NAMUNA · BIRZUMDA      "
    tw = wd.textlength(txt, font=F(34, True))
    for yy in range(0, H * 2, 190):
        xx = -((yy // 190) % 2) * tw / 2
        while xx < W * 2:
            wd.text((xx, yy), txt, font=F(34, True), fill=(0, 0, 0, 26)); xx += tw
    wm = wm.rotate(24, resample=Image.BICUBIC).crop((W // 2, H // 2, W // 2 + W, H // 2 + H))
    img = Image.alpha_composite(img.convert("RGBA"), wm).convert("RGB")
    out = io.BytesIO(); img.save(out, "JPEG", quality=88)
    return out.getvalue()
