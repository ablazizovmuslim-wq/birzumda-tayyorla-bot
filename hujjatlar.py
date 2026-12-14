"""📚 Pullik hujjatlar va slaydlar: talabalar va ustozlar uchun shablonlar.

Bot: «📚 Hujjatlar» → kategoriya → hujjat (narx) → «🛒 Buyurtma berish» (mavjud buyurtma oqimi).
Sayt: /hujjatlar — ro'yxat va narxlar. Fayllar ochiq havolada berilmaydi (faqat to'lovdan keyin).
Fayllar tools/make_hujjatlar.py bilan hujjatlar/ papkasida yaratiladi.
"""
import json
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiohttp import web

BASE = Path(__file__).parent
DOCS_DIR = BASE / "hujjatlar"
_CAT_FILE = DOCS_DIR / "catalog.json"
CATALOG = json.loads(_CAT_FILE.read_text(encoding="utf-8")) if _CAT_FILE.exists() else []
BY_ID = {d["id"]: d for d in CATALOG}

# Narxlar (so'm). Hammasi pullik — o'zgartirish uchun shu lug'atni tahrirlang.
PRICES = {
    "bmi_shablon": 30000, "bmi_himoya": 25000, "referat": 10000, "kurs_ishi": 20000,
    "mustaqil_ish": 15000, "tarjimai_hol": 5000, "ariza": 5000,
    "test_bank": 15000, "test_varaq": 10000, "baholash": 10000,
    "dars_ishlanmasi": 45000, "dars_taqdimoti": 20000, "nazorat": 15000,
}
FMT_LABEL = {"pdf": "PDF", "docx": "WORD", "xlsx": "EXCEL", "pptx": "PPTX"}
AUD = {"s": "🎓 Talabalar uchun", "t": "👩‍🏫 Ustozlar uchun"}
MENU_TEXTS = {"📚 Hujjatlar", "📚 Документы", "📚 Documents"}
BOT_LINK = "https://t.me/Birzumda_Tayyorla_bot"

router = Router()


def price_of(doc_id: str) -> int:
    return PRICES.get(doc_id, 0)


def fmt_sum(n: int) -> str:
    return f"{n:,}".replace(",", " ") + " so'm"


def _cats(aud: str):
    seen = []
    for d in CATALOG:
        if d["aud"] == aud and d["cat"] not in seen:
            seen.append(d["cat"])
    return seen


def _kb(rows):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=t, callback_data=c, style=s or "primary")
                                                  for t, c, s in row] for row in rows])


def aud_kb():
    return _kb([[(AUD["s"], "hj:a:s", "success")], [(AUD["t"], "hj:a:t", "success")]])


def cat_kb(aud: str):
    rows = [[(c, f"hj:c:{aud}:{i}", "primary")] for i, c in enumerate(_cats(aud))]
    rows.append([("⬅️ Orqaga", "hj:home", "danger")])
    return _kb(rows)


def doc_kb(aud: str, idx: int):
    cat = _cats(aud)[idx]
    rows = [[(f"{d['title']} — {fmt_sum(price_of(d['id']))}", f"hj:d:{d['id']}", "primary")]
            for d in CATALOG if d["aud"] == aud and d["cat"] == cat]
    rows.append([("⬅️ Orqaga", f"hj:a:{aud}", "danger")])
    return _kb(rows)


def buy_kb(doc_id: str):
    d = BY_ID[doc_id]
    return _kb([[("🛒 Buyurtma berish", "go_order", "success")],
                [("⬅️ Orqaga", f"hj:a:{d['aud']}", "danger")]])


def _doc_text(doc_id: str) -> str:
    d = BY_ID[doc_id]
    fmts = ", ".join(FMT_LABEL[f] for f in d["formats"])
    return (f"<b>{d['title']}</b>\n\n{d['desc']}\n\n"
            f"Formatlar: {fmts}\n"
            f"Narxi: <b>{fmt_sum(price_of(doc_id))}</b>\n\n"
            "To'lovdan keyin fayl shu bot orqali yetkaziladi. Buyurtma berish uchun tugmani bosing.")


@router.message(F.text.in_(MENU_TEXTS))
@router.message(Command("hujjatlar"))
async def docs_menu(m: Message):
    await m.answer("📚 <b>Hujjatlar</b> (pullik)\n\nSiz kimsiz? Tanlang:", reply_markup=aud_kb())


@router.callback_query(F.data == "hj:home")
async def home_cb(c: CallbackQuery):
    await c.message.answer("📚 <b>Hujjatlar</b> (pullik)\n\nSiz kimsiz? Tanlang:", reply_markup=aud_kb())
    await c.answer()


@router.callback_query(F.data.startswith("hj:a:"))
async def aud_cb(c: CallbackQuery):
    aud = c.data.split(":")[2]
    await c.message.answer(f"{AUD[aud]} — kategoriyani tanlang:", reply_markup=cat_kb(aud))
    await c.answer()


@router.callback_query(F.data.startswith("hj:c:"))
async def cat_cb(c: CallbackQuery):
    _, _, aud, idx = c.data.split(":")
    cat = _cats(aud)[int(idx)]
    await c.message.answer(f"<b>{cat}</b> — hujjatni tanlang:", reply_markup=doc_kb(aud, int(idx)))
    await c.answer()


@router.callback_query(F.data.startswith("hj:d:"))
async def doc_cb(c: CallbackQuery):
    doc_id = c.data.split(":", 2)[2]
    if doc_id not in BY_ID:
        return await c.answer("Topilmadi", show_alert=True)
    await c.message.answer(_doc_text(doc_id), reply_markup=buy_kb(doc_id))
    await c.answer()


# ------------------------------------------------------------------ sayt: faqat ro'yxat va narxlar (fayl yo'q)
def register_web(app: web.Application):
    page = BASE / "hujjatlar.html"

    async def index(_):
        return web.FileResponse(page)

    async def api(_):
        items = [{"id": d["id"], "aud": d["aud"], "cat": d["cat"], "title": d["title"], "desc": d["desc"],
                  "formats": d["formats"], "price": price_of(d["id"])} for d in CATALOG]
        return web.json_response({"aud": AUD, "bot": BOT_LINK, "items": items})

    app.router.add_get("/hujjatlar", index)
    app.router.add_get("/hujjatlar.html", index)
    app.router.add_get("/api/hujjatlar", api)
