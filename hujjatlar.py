"""📚 Bepul hujjatlar: talabalar va ustozlar uchun shablonlar (PDF, DOCX, XLSX, PPTX).

Bot: «📚 Bepul hujjatlar» tugmasi yoki /hujjatlar → kategoriya → hujjat → format → fayl.
Sayt: /hujjatlar sahifasi, /api/hujjatlar (ro'yxat), /hujjat/<fayl> (yuklab olish).
Fayllar tools/make_hujjatlar.py bilan hujjatlar/ papkasida yaratiladi.
"""
import json
import os
from pathlib import Path

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.types import CallbackQuery, FSInputFile, InlineKeyboardButton, InlineKeyboardMarkup, Message
from aiohttp import web

BASE = Path(__file__).parent
DOCS_DIR = BASE / "hujjatlar"
CATALOG = json.loads((DOCS_DIR / "catalog.json").read_text(encoding="utf-8")) if (DOCS_DIR / "catalog.json").exists() else []
BY_ID = {d["id"]: d for d in CATALOG}

FMT_LABEL = {"pdf": "📕 PDF", "docx": "📘 WORD", "xlsx": "📗 EXCEL", "pptx": "📙 PPTX"}
FMT_MIME = {
    "pdf": "application/pdf",
    "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
}
AUD = {"s": "🎓 Talabalar uchun", "t": "👩‍🏫 Ustozlar uchun"}
MENU_TEXTS = {"📚 Bepul hujjatlar", "📚 Бесплатные документы", "📚 Free documents"}

router = Router()


def _path(doc_id: str, fmt: str) -> Path:
    return DOCS_DIR / f"{doc_id}.{fmt}"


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
    rows = [[(d["title"], f"hj:d:{d['id']}", "primary")] for d in CATALOG if d["aud"] == aud and d["cat"] == cat]
    rows.append([("⬅️ Orqaga", f"hj:a:{aud}", "danger")])
    return _kb(rows)


def fmt_kb(doc_id: str):
    d = BY_ID[doc_id]
    rows = [[(FMT_LABEL[f], f"hj:f:{doc_id}:{f}", "success")] for f in d["formats"]]
    rows.append([("⬅️ Orqaga", f"hj:a:{d['aud']}", "danger")])
    return _kb(rows)


def _doc_text(doc_id: str) -> str:
    d = BY_ID[doc_id]
    fmts = ", ".join(FMT_LABEL[f] for f in d["formats"])
    return (f"<b>{d['title']}</b>\n\n{d['desc']}\n\n"
            f"Mavjud formatlar: {fmts}\n\n"
            "Formatni tanlang — fayl darhol yuboriladi. Shablondagi [qavsli] joylarni o'zingizga moslang.")


@router.message(F.text.in_(MENU_TEXTS))
@router.message(Command("hujjatlar"))
async def docs_menu(m: Message):
    await m.answer("📚 <b>Bepul hujjatlar</b>\n\nSiz kimsiz? Tanlang:", reply_markup=aud_kb())


@router.callback_query(F.data == "hj:home")
async def home_cb(c: CallbackQuery):
    await c.message.answer("📚 <b>Bepul hujjatlar</b>\n\nSiz kimsiz? Tanlang:", reply_markup=aud_kb())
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
    await c.message.answer(_doc_text(doc_id), reply_markup=fmt_kb(doc_id))
    await c.answer()


@router.callback_query(F.data.startswith("hj:f:"))
async def fmt_cb(c: CallbackQuery):
    _, _, doc_id, fmt = c.data.split(":")
    p = _path(doc_id, fmt)
    if doc_id not in BY_ID or fmt not in BY_ID[doc_id]["formats"] or not p.exists():
        return await c.answer("Fayl topilmadi", show_alert=True)
    await c.answer("Yuborilmoqda…")
    await c.message.answer_document(FSInputFile(p, filename=f"{doc_id}.{fmt}"),
                                    caption=f"📚 {BY_ID[doc_id]['title']} — {FMT_LABEL[fmt]}")


# ------------------------------------------------------------------ sayt (Mini ilova / brauzer)
def register_web(app: web.Application):
    page = BASE / "hujjatlar.html"

    async def index(_):
        return web.FileResponse(page)

    async def api(_):
        out = []
        for d in CATALOG:
            files = {f: f"/hujjat/{d['id']}.{f}" for f in d["formats"] if _path(d["id"], f).exists()}
            out.append({**d, "files": files})
        return web.json_response({"aud": AUD, "items": out})

    async def download(request):
        name = request.match_info["name"]
        stem, _, fmt = name.rpartition(".")
        if stem not in BY_ID or fmt not in BY_ID[stem]["formats"]:
            raise web.HTTPNotFound()
        p = _path(stem, fmt)
        if not p.exists():
            raise web.HTTPNotFound()
        return web.FileResponse(p, headers={"Content-Disposition": f'attachment; filename="{stem}.{fmt}"'})

    app.router.add_get("/hujjatlar", index)
    app.router.add_get("/hujjatlar.html", index)
    app.router.add_get("/api/hujjatlar", api)
    app.router.add_get("/hujjat/{name}", download)
