"""
Birzumda Taqdimot boti — buyurtma qabul qilish, karta orqali to'lov (chek), admin tasdiqlashi
va tayyor ishni mijozga yuborish.

Muhit o'zgaruvchilari (Railway → Variables):
  BOT_TOKEN    — @BotFather bergan token
  ADMIN_ID     — sizning Telegram ID raqamingiz (bir nechta bo'lsa vergul bilan)
  CARD_NUMBER  — to'lov qabul qilinadigan karta raqami
  CARD_OWNER   — karta egasining ismi
  SUPPORT_CONTACT — yordam uchun username (standart: @Birzumda_Support_bot)
  DB_PATH      — ixtiyoriy, baza fayli yo'li (Railway Volume uchun: /data/orders.db)
  WEBAPP_URL   — Mini ilova manzili (Railway domeni, masalan https://xxx.up.railway.app)
  PORT         — Railway o'zi beradi (Mini ilova shu portda ishlaydi)
  EMOJI_IDS    — ixtiyoriy, premium emoji ID'lari JSON ko'rinishida (README'ga qarang)
"""
import asyncio
import html
import io
import json
import logging
import hujjatlar
import os
import re
import sqlite3
import sys
import random
import secrets
import time
from datetime import datetime, timedelta
from urllib.parse import quote
from pathlib import Path

from aiohttp import web
from aiogram import Bot, Dispatcher, F, Router
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.filters import Command as _Command, CommandObject, CommandStart, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import (CallbackQuery, FSInputFile, InlineKeyboardButton,
                           InlineKeyboardMarkup, InputMediaDocument, InputMediaPhoto, KeyboardButton, LinkPreviewOptions, BufferedInputFile,
                           Message, ReplyKeyboardMarkup, WebAppInfo)



def Command(*names, **kw):
    """Buyruqlar katta-kichik harfga qaramaydi: iPhone «/Reklama» deb bosh harf bilan yozsa ham ishlaydi."""
    kw.setdefault("ignore_case", True)
    return _Command(*names, **kw)


# ------------------------------------------------------------------ sozlamalar
BOT_TOKEN = os.getenv("BOT_TOKEN", "")
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_ID", "0").replace(" ", "").split(",") if x}
CARD_NUMBER = os.getenv("CARD_NUMBER", "0000 0000 0000 0000")
CARD_OWNER = os.getenv("CARD_OWNER", "Ism Familiya")
CONTACT = os.getenv("SUPPORT_CONTACT", "@Birzumda_Support_bot")  # 🆘 umumiy yordam boti
if "prince" in CONTACT.lower():  # eski username (Railway o'zgaruvchisida qolib ketgan bo'lsa) — yangisiga
    CONTACT = "@Birzumda_Support_bot"
SUPPORT_URL = "https://t.me/Birzumda_Support_bot?start=tayyorla"
SUPPORT_BTN = {"uz": "🆘 Yordam xizmatiga yozish", "ru": "🆘 Написать в поддержку", "en": "🆘 Contact support"}
CHANNEL = os.getenv("CHANNEL", "").strip()  # kanal o'chirilgan; qaytarish uchun Railway'da CHANNEL=@nom qo'ying
OTHER_BOTS = os.getenv("OTHER_BOTS", "@Birzumda_Yukla_bot")  # boshqa Birzumda botlari  # bot kanali: @username yoki https://t.me/... havola
DB_PATH = os.getenv("DB_PATH", "orders.db")
BASE = Path(__file__).parent
SAMPLES = BASE
ASSETS = BASE
BOT_NAME = os.getenv("BOT_NAME", "Birzumda Taqdimot")
URGENT_EXTRA = 0.5  # shoshilinch: +50%
# --- referal / bonus / aksiya
BOT_USERNAME = os.getenv("BOT_USERNAME", "Birzumda_Tayyorla_bot")
NAMUNA_URL = os.getenv("NAMUNA_URL", "https://t.me/Birzumda_namuna")  # 📢 namunalar va otzivlar guruhi
NAMUNA_BTN = {"uz": "⭐ Namunalar va otzivlar", "ru": "⭐ Примеры и отзывы", "en": "⭐ Samples & reviews",
              "ky": "⭐ Үлгүлөр жана пикирлер"}


def namuna_btn(lang: str):
    from aiogram.types import InlineKeyboardButton as _B
    return _B(text=NAMUNA_BTN.get(lang) or NAMUNA_BTN["uz"], url=NAMUNA_URL, style="success")
REF_BONUS = int(os.getenv("REF_BONUS", "5000"))       # taklif qilganga: do'sti birinchi to'lovni qilganda
REF_WELCOME = int(os.getenv("REF_WELCOME", "5000"))   # taklif qilinganga: birinchi buyurtmaga chegirma
BONUS_MAX_PCT = int(os.getenv("BONUS_MAX_PCT", "30"))  # bonus bilan buyurtmaning ko'pi bilan 30% to'lanadi
TURTLE_ADDON = int(os.getenv("TURTLE_ADDON", "50000"))
SLIDE_LIMIT = {"oddiy": 10, "start": 12, "pro": 20, "premium": 30}  # paket ichidagi slaydlar
EXTRA_SLIDE = int(os.getenv("EXTRA_SLIDE", "1000"))  # chegaradan ortiq har bir slayd
SLIDE_MAX = 40  # talabalar uchun 🐢 qo'shimcha narxi
GROUP_RULES = [(5, 20), (3, 15)]   # guruh: 5+ ish −20%, 3+ ish −15%
GROUP_BONUS = int(os.getenv("GROUP_BONUS", "5000"))   # 5+ ishli guruhni yig'ganga bonus
LOYALTY_LEVELS = [(10, 10), (5, 5)]  # 10+ buyurtma −10% (Oltin), 5+ −5% (Kumush); har 5-buyurtma −50%
REMIND_PAY_HOURS = 3                 # to'lanmagan buyurtma haqida mijozga eslatma
TZ_OFFSET = 5                        # Toshkent vaqti (UTC+5)
INSTA_URL = os.getenv("INSTA_URL", "https://www.instagram.com/birzumda.bots/")  # 📸 obuna bo'lsa chegirma
IG_PCT = int(os.getenv("IG_DISCOUNT", "50"))            # Instagram obunachisiga chegirma, % (0 — o'chiq)
MAX_DISCOUNT_PCT = 50                                   # barcha chegirmalar jami ko'pi bilan 50%
WEBAPP_URL = os.getenv("WEBAPP_URL", "").rstrip("/")
if WEBAPP_URL and not WEBAPP_URL.startswith("http"):
    WEBAPP_URL = "https://" + WEBAPP_URL
PORT = int(os.getenv("PORT", "8080"))
WEBAPP_DIR = BASE
# Premium emoji: {"kalit": "emoji_id"}. Faqat bot egasida Telegram Premium bo'lsa ishlaydi.
DEFAULT_EMOJI_IDS = {
    "hi": "5215248074498128418", "star": "5211057719720561874", "student": "5373012449597335010",
    "teacher": "5372926953978341366", "order": "5443127283898405358", "prices": "5188208446461188962",
    "samples": "5431456208487716895", "app": "5176998281170911817", "ok": "4956672355876209142",
    "check": "4956672355876209142", "money": "5188208446461188962", "down": "5470177992950946662",
    "orders": "5188311512791393083", "cancel": "5210952531676504517",
    "globe": "5447410659077661506", "bot": "5244983043621411868", "music": "5213323516832667837",
    "image": "5375074927252621134", "channel": "5370599459661045441", "edit": "5237808360882977239",
    "heart": "5345961113479572537", "fire": "5176998281170911817",
    # animatsion bayroqlar va kitob (Birzumda Yukla bilan bir xil)
    "flag_uz": "5222404546575219535", "flag_ru": "5449408995691341691", "flag_en": "5224518800061245598",
    "book": "5226512880362332956",
}
try:
    EMOJI_IDS = {**DEFAULT_EMOJI_IDS, **json.loads(os.getenv("EMOJI_IDS", "{}"))}
except json.JSONDecodeError:
    EMOJI_IDS = dict(DEFAULT_EMOJI_IDS)
if os.getenv("PREMIUM_EMOJI", "1") == "0":
    EMOJI_IDS = {}


def pe(key: str, fallback: str) -> str:
    """Matn ichida premium emoji (ID bo'lmasa oddiy emoji)."""
    eid = EMOJI_IDS.get(key)
    return f'<tg-emoji emoji-id="{eid}">{fallback}</tg-emoji>' if eid else fallback

logging.basicConfig(level=logging.INFO)

from texts import (BRIEF_REQUIRED, BRIEF_REQ_TX, FX, TPL, TPL_TX, tpl_label, tpl_allowed, tpl_tiers, tpl_tier_list, TPL_TIER, SAMPLE_PKG, SAMPLE_TX, BRIEF_GROUPS, BRIEF_LABEL, BRIEF_LABEL_TR, BRIEF_Q, BRIEF_TX, SVC_GROUP,  # noqa: E402
                   BTN, CAT_TR, CHANNEL_LINE, COMMANDS, CURRENCY, DESCRIPTION, SHORT_DESC, DEFAULT_LANG, FROM, LANGS, NEGOTIABLE, TURTLE_ADDON_TX, TX,  # noqa: E402
                   DEADLINES as DL_TR, STATUS as ST_TR)
import autogen as AG  # noqa: E402
import namuna as NM  # noqa: E402
import convert as CV
import tools2 as T2  # noqa: E402
import plain_design as PD  # noqa: E402

# Matnlardagi {e[kalit]} uchun premium emoji (ID bo'lmasa oddiy emoji)
E_FALLBACK = {"hi": "👋", "star": "✨", "bot": "🤖", "student": "🎓", "teacher": "👩‍🏫", "edit": "✍️",
              "heart": "🎁", "ok": "✅", "image": "🎨", "fire": "⚡", "orders": "📋", "contact": "💜",
              "down": "👇", "money": "💰", "check": "📋", "globe": "🌐", "app": "✨", "channel": "📢", "samples": "🎨",
              "n1": "1️⃣", "n2": "2️⃣", "n3": "3️⃣", "n4": "4️⃣",
              # admin panel
              "tools": "🛠", "users": "👥", "new": "🆕", "block": "🚫", "sub": "💎", "receipt": "🧾", "wait": "🕐",
              "chat": "💬", "stats": "📊", "box": "📦", "clock": "⏰", "send": "📢", "user": "👤", "promo": "🎟",
              "shop": "🛍", "ad": "🎬", "post": "📣", "list": "📋", "refresh": "🔄", "rating": "⭐"}
E = {k: pe(k, v) for k, v in E_FALLBACK.items()}


def refresh_emoji():
    """Premium emoji ID'lari o'zgarganda (/emoji) — matnlar va pastki tugmalar qayta yig'iladi, qayta deploy shart emas."""
    global MAIN_KB
    E.update({k: pe(k, v) for k, v in E_FALLBACK.items()})
    for lg in list(MAIN_KBS):
        MAIN_KBS[lg] = main_kb(lg)
    MAIN_KB = MAIN_KBS[DEFAULT_LANG]
    _ADMIN_KBS.clear()


def load_saved_emoji():
    try:
        saved = json.loads(get_setting("emoji_ids", "{}") or "{}")
    except json.JSONDecodeError:
        saved = {}
    if saved and os.getenv("PREMIUM_EMOJI", "1") != "0":
        EMOJI_IDS.update(saved)
        refresh_emoji()


def tr(lang: str, key: str, **kw) -> str:
    t = TX[key].get(lang) or TX[key][DEFAULT_LANG]
    return t.format(e=E, **kw)


def b(lang: str, key: str, **kw) -> str:
    t = BTN[key].get(lang) or BTN[key][DEFAULT_LANG]
    return t.format(**kw) if kw else t

# ------------------------------------------------------------------ narxlar
# packages: (nomi, narx, tavsif)
CATALOG = {
    "s": {
        "title": "🎓 Talabalar uchun",
        "services": {
            "taqdimot": {"name": "Slayd (taqdimot)", "packages": {
                "oddiy": ("Oddiy", 5000, "8–10 slayd, qo'lda qilingandek oddiy dizayn, 7 xil rang, 1 soat"),
                "start": ("Start", 10000, "10–12 slayd, zamonaviy dizayn, 3 soat"),
                "pro": ("Professional", 15000, "15–20 slayd, animatsiya, diagrammalar, 6 soat"),
                "premium": ("Premium", 20000, "20–30 slayd, Morph, neon dizayn, nutq matni, 12 soat"),
            }},
            "mustaqil": {"name": "Mustaqil ish", "price": 15000, "desc": "Word formatda, chiroyli muqova bilan"},
            "kurs": {"name": "Kurs ishi", "price": 20000, "desc": "Reja, boblar, xulosa, adabiyotlar ro'yxati"},
            "bmi": {"name": "BMI himoyasi taqdimoti", "packages": {
                "start": ("Start", 25000, "12–15 slayd, maqsad-vazifalar, natijalar va xulosalar"),
                "pro": ("Professional", 35000, "15–20 slayd, diagramma va jadvallar, himoya nutqi matni"),
                "premium": ("Premium", 50000, "20–25 slayd, Premium 3D dizayn, nutq matni, komissiya savollariga tayyorgarlik")}},
            "bmireja": {"name": "BMI rejasi va adabiyotlar sharhi", "price": 30000,
                        "desc": "Word (.docx): reja, kirish tuzilmasi, boblar bo'yicha yo'riqnoma, adabiyotlar sharhi va ro'yxati"},
            "maqola": {"name": "Maqola / tezis", "price": 15000, "desc": "Ilmiy maqola yoki konferensiya tezisi"},
            "amaliy": {"name": "Amaliy / laboratoriya ishi", "price": 10000, "desc": "Topshiriq sharti asosida, hisobot bilan"},
            "referat": {"name": "Referat", "price": 10000, "desc": "Reja, matn, adabiyotlar, chiroyli muqova"},
            "portfolio": {"name": "Portfolio", "price": 15000, "desc": "Talaba portfoliosi va rezyume"},
            "boshqa": {"name": "Boshqa — o'zingiz yozing", "price": None, "desc": "Ro'yxatda yo'q ishni yozing, narxni kelishamiz"},
        },
    },
    "t": {
        "title": "👩‍🏫 Ustozlar uchun",
        "services": {
            "dars": {"name": "Taqdimot (slayd)", "packages": {
                "start": ("Start", 50000, "12–15 slayd, ochiq dars uchun"),
                "pro": ("Professional", 80000, "15–20 slayd, animatsiya, diagrammalar, 🐢 Toshbaqa o'qituvchi"),
                "premium": ("Premium", 120000, "20–25 slayd, Morph, 🐢 Toshbaqa o'qituvchi, nutq matni, video"),
            }},
            "portfolio": {"name": "Portfolio taqdimoti (rasmlar bilan)", "packages": {
                "start": ("Start", 200000, "15–20 slayd, rasmlar, yutuqlar, sertifikatlar"),
                "pro": ("Professional", 250000, "20–25 slayd, animatsiya, fotokollajlar, 🐢 Toshbaqa o'qituvchi"),
                "premium": ("Premium", 300000, "25–30 slayd, Morph, video va musiqa, nutq matni, 🐢 Toshbaqa o'qituvchi")}},
            "oum": {"name": "O'quv-uslubiy majmua", "price": 40000, "desc": "Ma'ruza, amaliy mashg'ulot, testlar"},
            "ishlanma": {"name": "Dars ishlanmasi", "price": 45000, "desc": "Ochiq dars yoki kundalik dars rejasi"},
            "maqola": {"name": "Ilmiy maqola / tezis", "price": 90000, "desc": "Jurnal yoki konferensiya uchun"},
            "dissertatsiya": {"name": "Dissertatsiya himoyasi taqdimoti", "packages": {
                "start": ("Start", 150000, "15–20 slayd, ilmiy uslub, natijalar va xulosalar"),
                "pro": ("Professional", 200000, "20–25 slayd, diagramma va jadvallar, himoya nutqi matni"),
                "premium": ("Premium", 300000, "25–30 slayd, Premium 3D dizayn, nutq matni, savol-javobga tayyorgarlik")}},
            "disreja": {"name": "Dissertatsiya rejasi va adabiyotlar sharhi", "price": 150000,
                        "desc": "Mavzu bo'yicha reja, bob tuzilmasi, manbalar sharhi, OAK talablari bo'yicha formatlash"},
            "bmi": {"name": "BMI himoyasi taqdimoti", "packages": {
                "start": ("Start", 50000, "12–15 slayd, ilmiy uslub, maqsad-vazifalar, natijalar va xulosalar"),
                "pro": ("Professional", 80000, "15–20 slayd, diagramma va jadvallar, himoya nutqi matni"),
                "premium": ("Premium", 120000, "20–25 slayd, Premium 3D dizayn, nutq matni, komissiya savollariga tayyorgarlik")}},
            "bmireja": {"name": "BMI rejasi va adabiyotlar sharhi", "price": 60000,
                        "desc": "Word (.docx): reja, kirish tuzilmasi, boblar bo'yicha yo'riqnoma, adabiyotlar sharhi va ro'yxati"},
            "test": {"name": "Test va topshiriqlar", "price": 40000, "desc": "Fan bo'yicha test, savollar, keyslar"},
            "tadbir": {"name": "Tadbir taqdimoti", "price": 60000, "desc": "Konferensiya, tadbir, hisobot"},
            "boshqa": {"name": "Boshqa — o'zingiz yozing", "price": None, "desc": "Kerakli ishni yozing, narxni kelishamiz"},
        },
    },
}

DEADLINES = {"normal": "Oddiy muddat", "urgent": f"⚡ Shoshilinch (+{int(URGENT_EXTRA * 100)}%)"}


def dl_name(key: str, lang: str = "uz") -> str:
    return DL_TR[key][lang].format(pct=int(URGENT_EXTRA * 100)) if key in DL_TR else key

STATUS = {
    "quote": "💬 Narx kelishilmoqda",
    "new": "🕐 To'lov kutilmoqda",
    "paid": "🧾 Chek tekshirilmoqda",
    "work": "🛠 Tayyorlanmoqda",
    "done": "✅ Topshirildi",
    "rejected": "❌ Rad etildi",
}


def som(n, lang: str = "uz") -> str:
    """Bonus va chegirmalar uchun: 0 bo'lsa ham «0 so'm»."""
    return f"{n or 0:,}".replace(",", " ") + " " + CURRENCY.get(lang, "so'm")


def money(n, lang: str = "uz") -> str:
    if not n:
        return NEGOTIABLE.get(lang, "kelishiladi")
    return som(n, lang)


def price_from(n, lang: str = "uz") -> str:
    return FROM[lang].format(p=money(n, lang)) if n else money(n, lang)


# ------------------------------------------------------------------ katalog tarjimasi
def aud_title(aud: str, lang: str) -> str:
    return CAT_TR.get(lang, {}).get(aud, {}).get("title") or CATALOG[aud]["title"]


def svc_tr(aud: str, key: str, lang: str):
    """(nomi, tavsifi) foydalanuvchi tilida."""
    base = CATALOG.get(aud, {}).get("services", {}).get(key)
    if not base:
        return key, ""
    t = CAT_TR.get(lang, {}).get(aud, {}).get("services", {}).get(key, {})
    return t.get("name", base["name"]), t.get("desc", base.get("desc", ""))


def pkg_tr(aud: str, svc: str, pkg: str, lang: str):
    """(paket nomi, tavsifi) foydalanuvchi tilida."""
    base = CATALOG[aud]["services"][svc]["packages"][pkg]
    t = CAT_TR.get(lang, {}).get(aud, {}).get("services", {}).get(svc, {}).get("packages", {}).get(pkg)
    return (t[0], t[1]) if t else (base[0], base[2])


# ------------------------------------------------------------------ baza
def db():
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con


# ------------------------------------------------------------------ 💾 FSM holati bazada — deploy/qayta ishga tushishda yo'qolmaydi
from aiogram.fsm.storage.base import BaseStorage, StorageKey
from aiogram.fsm.state import State as _State


class SQLiteStorage(BaseStorage):
    def __init__(self):
        with db() as con:
            con.execute("CREATE TABLE IF NOT EXISTS fsm(k TEXT PRIMARY KEY, state TEXT, data TEXT, ts TEXT)")

    @staticmethod
    def _k(key: StorageKey) -> str:
        return f"{key.bot_id}:{key.chat_id}:{key.user_id}:{key.thread_id or 0}:{key.business_connection_id or ''}:{key.destiny}"

    def _row(self, key):
        with db() as con:
            return con.execute("SELECT state, data FROM fsm WHERE k=?", (self._k(key),)).fetchone()

    def _put(self, key, state=..., data=...):
        r = self._row(key)
        st = r["state"] if r else None
        dt = r["data"] if r else "{}"
        if state is not ...:
            st = state.state if isinstance(state, _State) else state
        if data is not ...:
            dt = json.dumps(data, ensure_ascii=False, default=str)
        with db() as con:
            if st is None and dt in ("{}", "null"):
                con.execute("DELETE FROM fsm WHERE k=?", (self._k(key),))
            else:
                con.execute("INSERT OR REPLACE INTO fsm(k, state, data, ts) VALUES(?,?,?,?)",
                            (self._k(key), st, dt, datetime.now().strftime("%Y-%m-%d %H:%M")))

    async def set_state(self, key, state=None):
        self._put(key, state=state)

    async def get_state(self, key):
        r = self._row(key)
        return r["state"] if r else None

    async def set_data(self, key, data):
        self._put(key, data=dict(data))

    async def get_data(self, key):
        r = self._row(key)
        try:
            return json.loads(r["data"]) if r and r["data"] else {}
        except Exception:
            return {}

    async def close(self):
        pass


def init_db():
    Path(DB_PATH).parent.mkdir(parents=True, exist_ok=True)
    with db() as con:
        con.execute("""CREATE TABLE IF NOT EXISTS orders(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER, username TEXT, full_name TEXT, phone TEXT,
            audience TEXT, service TEXT, package TEXT, price INTEGER,
            topic TEXT, details TEXT, deadline TEXT, files TEXT,
            status TEXT, created_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS users(
            user_id INTEGER PRIMARY KEY, username TEXT, full_name TEXT,
            joined_at TEXT, last_seen TEXT, blocked INTEGER DEFAULT 0)""")
        con.execute("""CREATE TABLE IF NOT EXISTS promos(
            code TEXT PRIMARY KEY, percent INTEGER, uses_left INTEGER, used INTEGER DEFAULT 0,
            active INTEGER DEFAULT 1, created_at TEXT)""")
        con.execute("CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT)")
        con.execute("""CREATE TABLE IF NOT EXISTS deadlines(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, title TEXT, due TEXT, r3 INTEGER DEFAULT 0,
            r1 INTEGER DEFAULT 0, created_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS subs(
            id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER, plan TEXT, starts TEXT, ends TEXT,
            quota INTEGER, used INTEGER DEFAULT 0, order_id INTEGER, created_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS credits(
            user_id INTEGER, tier TEXT, left INTEGER DEFAULT 0, PRIMARY KEY(user_id, tier))""")
        con.execute("""CREATE TABLE IF NOT EXISTS reviews(
            order_id INTEGER PRIMARY KEY, user_id INTEGER, stars INTEGER, text TEXT DEFAULT '',
            consent INTEGER DEFAULT 0, published INTEGER DEFAULT 0, created_at TEXT)""")
        con.execute("""CREATE TABLE IF NOT EXISTS shop(
            id INTEGER PRIMARY KEY AUTOINCREMENT, title TEXT, price INTEGER, file_id TEXT, file_type TEXT,
            preview_id TEXT, sold INTEGER DEFAULT 0, active INTEGER DEFAULT 1, created_at TEXT)""")
        # eski bazaga yangi ustunlar (bir marta qo'shiladi)
        for table, col, decl in [
            ("users", "referred_by", "INTEGER"), ("users", "bonus", "INTEGER DEFAULT 0"),
            ("users", "ref_rewarded", "INTEGER DEFAULT 0"), ("users", "welcome_used", "INTEGER DEFAULT 0"), ("users", "lang", "TEXT"), ("users", "blocked_at", "TEXT"), ("users", "ref_goal", "INTEGER DEFAULT 0"),
            ("orders", "full_price", "INTEGER DEFAULT 0"), ("orders", "discount", "INTEGER DEFAULT 0"),
            ("orders", "promo", "TEXT DEFAULT ''"), ("orders", "bonus_used", "INTEGER DEFAULT 0"),
            ("orders", "welcome", "INTEGER DEFAULT 0"), ("orders", "brief", "TEXT DEFAULT '[]'"), ("orders", "turtle", "INTEGER DEFAULT 0"),
            ("orders", "qty", "INTEGER DEFAULT 1"), ("orders", "paid_at", "TEXT"), ("orders", "remind_pay", "INTEGER DEFAULT 0"),
            ("orders", "remind_adm", "INTEGER DEFAULT 0"), ("orders", "shop_id", "INTEGER"),
            ("orders", "ai_cost", "REAL DEFAULT 0"), ("orders", "auto", "TEXT DEFAULT ''"),
            ("users", "ad_seen", "INTEGER DEFAULT 0"), ("users", "ig", "TEXT DEFAULT ''"), ("users", "ig_sub", "TEXT DEFAULT ''"), ("users", "nudged", "INTEGER DEFAULT 0"), ("users", "gender", "TEXT DEFAULT ''"), ("users", "birthday", "TEXT DEFAULT ''"), ("users", "block_why", "TEXT DEFAULT ''"), ("users", "bday_year", "INTEGER DEFAULT 0"), ("promos", "expires_at", "TEXT"),
            ("subs", "daily", "INTEGER DEFAULT 0"), ("subs", "win_start", "TEXT DEFAULT ''"), ("subs", "win_used", "INTEGER DEFAULT 0")]:
            cols = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
            if col not in cols:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {col} {decl}")


def touch_user(user):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db() as con:
        con.execute("""INSERT INTO users(user_id, username, full_name, joined_at, last_seen, blocked)
                       VALUES(?,?,?,?,?,0)
                       ON CONFLICT(user_id) DO UPDATE SET username=excluded.username,
                       full_name=excluded.full_name, last_seen=excluded.last_seen, blocked=0""",
                    (user.id, user.username or "", user.full_name, now, now))


LANG_CACHE: dict[int, str] = {}


def get_lang(uid: int):
    """Tanlangan til yoki None (hali tanlamagan)."""
    if uid in LANG_CACHE:
        return LANG_CACHE[uid]
    with db() as con:
        r = con.execute("SELECT lang FROM users WHERE user_id=?", (uid,)).fetchone()
    lang = r["lang"] if r and r["lang"] in LANGS else None
    if lang:
        LANG_CACHE[uid] = lang
    return lang


def L(uid: int) -> str:
    return get_lang(uid) or DEFAULT_LANG


def set_lang(uid: int, lang: str):
    with db() as con:
        con.execute("UPDATE users SET lang=? WHERE user_id=?", (lang, uid))
    LANG_CACHE[uid] = lang


def all_user_ids():
    with db() as con:
        return [r["user_id"] for r in con.execute("SELECT user_id FROM users WHERE blocked=0")]


def mark_blocked(uid: int, exact: bool = False):
    """Blokni yozadi. exact=True — Telegram aynan hozir bloklaganini aytdi (vaqt aniq, sababi ham yoziladi)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    why = block_reason(uid, datetime.now()) if exact else ""
    with db() as con:
        if exact:
            con.execute("UPDATE users SET blocked=1, blocked_at=?, block_why=? WHERE user_id=?", (now, why, uid))
        else:
            con.execute("UPDATE users SET blocked=1, blocked_at=? WHERE user_id=? AND blocked=0", (now, uid))


BLOCK_WHY = {"bc": "📢 Reklamadan keyin (48 soat ichida)", "remind": "🔔 To'lov eslatmasidan keyin", "unpaid": "💸 Narxni ko'rib, to'lamagan",
             "done": "✅ Ishini olgandan keyin", "quick": "⚡ Kirib, 1 soatda chiqib ketgan", "none": "🤷 Buyurtmasiz, sababi noma'lum"}


def block_reason(uid: int, at: datetime | None = None) -> str:
    """Blok sababini ma'lumotlardan taxmin qiladi (vaqti ma'lum bo'lsa — reklama ta'sirini ham hisoblaydi)."""
    from datetime import timedelta as _td
    with db() as con:
        u = con.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        os_ = con.execute("SELECT status, remind_pay FROM orders WHERE user_id=? AND service!='sub'", (uid,)).fetchall()
    if at:
        bc = parse_dt(get_setting("last_bc_ts") or "")
        if bc and timedelta(0) <= at - bc <= _td(hours=48):
            return "bc"
    if any(o["status"] == "new" and (o["remind_pay"] or 0) > 0 for o in os_):
        return "remind"
    if any(o["status"] == "new" for o in os_):
        return "unpaid"
    if any(o["status"] in ("work", "done") for o in os_):
        return "done"
    if u:
        j, ls = parse_dt(u["joined_at"]), parse_dt(u["last_seen"])
        if j and ls and ls - j <= _td(hours=1):
            return "quick"
    return "none"


def user_stats():
    with db() as con:
        total = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        blocked = con.execute("SELECT COUNT(*) FROM users WHERE blocked=1").fetchone()[0]
        today = con.execute("SELECT COUNT(*) FROM users WHERE joined_at LIKE ?",
                            (datetime.now().strftime("%Y-%m-%d") + "%",)).fetchone()[0]
        orders = con.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        done = con.execute("SELECT COUNT(*) FROM orders WHERE status='done'").fetchone()[0]
    return total, blocked, today, orders, done


def create_order(data: dict, user) -> int:
    with db() as con:
        cur = con.execute(
            """INSERT INTO orders(user_id, username, full_name, phone, audience, service, package, price,
               topic, details, deadline, files, status, created_at, full_price, discount, promo, bonus_used, welcome, brief,
               turtle, qty, shop_id) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (user.id, user.username or "", user.full_name, data.get("phone", ""), data["aud"], data["svc"],
             data.get("pkg", ""), data["price"], data["topic"], data.get("details", ""), data["deadline"],
             json.dumps(data.get("files", [])), "new", datetime.now().strftime("%Y-%m-%d %H:%M"),
             data.get("full_price", data["price"]), data.get("discount", 0), data.get("promo", ""),
             data.get("bonus_used", 0), data.get("welcome", 0), json.dumps(data.get("brief", []), ensure_ascii=False),
             turtle_kind(data.get("aud"), data.get("svc"), data.get("pkg"), data.get("turtle")) or "",
             data.get("qty", 1), data.get("shop_id")))
        oid = cur.lastrowid
    if data.get("gchat"):  # 👥 guruhdan kelgan — jarayon va fayl guruhda ham ko'rinadi
        set_setting(f"ogrp_{oid}", json.dumps({"chat": data["gchat"], "mid": data.get("gmid")}))
    return oid


# ------------------------------------------------------------------ referal, bonus, promokod
def get_user(uid: int):
    with db() as con:
        return con.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()


def order_count(uid: int) -> int:
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status!='rejected'",
                           (uid,)).fetchone()[0]


def set_referrer(uid: int, ref: int) -> bool:
    """Do'st havolasi orqali kelganini yozadi. Faqat yangi (buyurtmasiz) foydalanuvchi uchun."""
    if uid == ref or not get_user(ref) or order_count(uid):
        return False
    with db() as con:
        cur = con.execute("UPDATE users SET referred_by=? WHERE user_id=? AND referred_by IS NULL", (ref, uid))
        return cur.rowcount > 0


def ref_stats(uid: int):
    with db() as con:
        invited = con.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (uid,)).fetchone()[0]
        paid = con.execute("SELECT COUNT(*) FROM users WHERE referred_by=? AND ref_rewarded=1", (uid,)).fetchone()[0]
    return invited, paid


def bonus_balance(uid: int) -> int:
    u = get_user(uid)
    return (u["bonus"] or 0) if u else 0


BAUTO_TX = {
    "on": {"uz": "🟢 Bonus har buyurtmada ishlatiladi", "ru": "🟢 Бонус тратится в каждом заказе",
           "en": "🟢 Bonus is spent on every order", "ky": "🟢 Бонус ар бир буйрутмада колдонулат"},
    "off": {"uz": "🏦 Bonus yig'ilmoqda — ishlatish uchun bosing", "ru": "🏦 Бонус копится — нажмите, чтобы тратить",
            "en": "🏦 Bonus is being saved — tap to spend it", "ky": "🏦 Бонус чогулууда — колдонуу үчүн басыңыз"},
    "set_on": {"uz": "✅ Endi bonus har buyurtmada avtomatik ishlatiladi", "ru": "✅ Теперь бонус будет тратиться автоматически",
               "en": "✅ Bonus will now be spent automatically", "ky": "✅ Эми бонус автоматтык түрдө колдонулат"},
    "set_off": {"uz": "🏦 Bonus yig'iladi, buyurtmada ishlatilmaydi", "ru": "🏦 Бонус будет копиться и не тратиться",
                "en": "🏦 Bonus will be saved, not spent", "ky": "🏦 Бонус чогулат, колдонулбайт"},
    "set_on0": {"uz": "✅ Yoqildi. Lekin hozir balansingiz 0 so'm. Do'stingizni taklif qiling — u to'lov qilganda sizga {sum} bonus tushadi va avtomatik ishlatiladi.",
                "ru": "✅ Включено. Но сейчас на балансе 0 сум. Пригласите друга — когда он оплатит, вы получите {sum} бонуса.",
                "en": "✅ On. But your balance is 0 now. Invite a friend — when they pay, you get a {sum} bonus.",
                "ky": "✅ Күйгүзүлдү. Бирок азыр балансыңыз 0. Досуңузду чакырыңыз — ал төлөгөндө сизге {sum} бонус түшөт."},
    "empty": {"uz": "💰 Bonus balansingiz: 0 so'm. Bonus olish uchun do'stingizni taklif qiling: /bonus",
              "ru": "💰 Ваш бонусный баланс: 0 сум. Чтобы получить бонус, пригласите друга: /bonus",
              "en": "💰 Your bonus balance is 0. Invite a friend to earn a bonus: /bonus",
              "ky": "💰 Бонус балансыңыз: 0. Бонус алуу үчүн досуңузду чакырыңыз: /bonus"},
    "line": {"uz": "\n\n💰 <b>Bonusni ishlatish:</b> {st}\n<i>Yoqsangiz — har buyurtmada bonus narxdan ayiriladi. O'chirsangiz — yig'ilib boradi.</i>",
             "ru": "\n\n💰 <b>Трата бонуса:</b> {st}\n<i>Включено — бонус вычитается из каждого заказа. Выключено — копится.</i>",
             "en": "\n\n💰 <b>Spending bonus:</b> {st}\n<i>On — bonus is deducted from every order. Off — it keeps adding up.</i>",
             "ky": "\n\n💰 <b>Бонусту колдонуу:</b> {st}\n<i>Күйгүзүлсө — ар бир буйрутмадан кемитилет. Өчүрүлсө — чогулат.</i>"},
    "st_on": {"uz": "YOQILGAN ✅", "ru": "ВКЛ ✅", "en": "ON ✅", "ky": "КҮЙГҮЗҮЛГӨН ✅"},
    "st_off": {"uz": "o'chiq (yig'ilmoqda 🏦)", "ru": "выкл (копится 🏦)", "en": "off (saving 🏦)", "ky": "өчүк (чогулууда 🏦)"},
}


def bonus_auto(uid: int) -> bool:
    return get_setting(f"bauto_{uid}") == "1"


def _bx(k, lang):
    return BAUTO_TX[k].get(lang) or BAUTO_TX[k]["uz"]


def add_bonus(uid: int, amount: int):
    with db() as con:
        con.execute("UPDATE users SET bonus=MAX(0, COALESCE(bonus,0)+?) WHERE user_id=?", (amount, uid))


START_BONUS_TX = {
    "uz": "🎁 <b>Xush kelibsiz!</b> Hisobingizga <b>{sum}</b> start bonusi qo'shildi.\nBuyurtma berishda «Bonus bilan to'lash»ni tanlang (buyurtmaning {pct}% gacha).",
    "ru": "🎁 <b>Добро пожаловать!</b> На ваш счёт начислен стартовый бонус <b>{sum}</b>.\nПри заказе выберите «Оплатить бонусом» (до {pct}% заказа).",
    "en": "🎁 <b>Welcome!</b> A <b>{sum}</b> start bonus was added to your balance.\nChoose «Pay with bonus» when ordering (up to {pct}% of the order).",
}


def start_bonus_sum() -> int:
    v = get_setting("start_bonus")
    return int(v) if v and v.isdigit() else int(os.getenv("START_BONUS", "2000"))


def take_bonus(uid: int, amount: int) -> bool:
    with db() as con:
        cur = con.execute("UPDATE users SET bonus=bonus-? WHERE user_id=? AND bonus>=?", (amount, uid, amount))
        return cur.rowcount > 0


def welcome_available(uid: int) -> bool:
    u = get_user(uid)
    return bool(u and u["referred_by"] and not u["welcome_used"] and not order_count(uid))


def get_promo(code: str):
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db() as con:
        return con.execute("SELECT * FROM promos WHERE code=? AND active=1 AND (uses_left IS NULL OR uses_left>0) "
                           "AND (expires_at IS NULL OR expires_at='' OR expires_at>?)", (code.strip().upper(), now)).fetchone()


def promo_expired(code: str) -> bool:
    """Kod bor, lekin muddati o'tgan — mijozga aniq aytamiz."""
    with db() as con:
        r = con.execute("SELECT expires_at FROM promos WHERE code=?", (code.strip().upper(),)).fetchone()
    return bool(r and r["expires_at"] and r["expires_at"] <= datetime.now().strftime("%Y-%m-%d %H:%M"))


def use_promo(code: str, delta: int = 1):
    with db() as con:
        con.execute("UPDATE promos SET used=used+?, uses_left=CASE WHEN uses_left IS NULL THEN NULL "
                    "ELSE uses_left-? END WHERE code=?", (delta, delta, code))


def get_setting(key: str, default: str = "") -> str:
    with db() as con:
        r = con.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r["value"] if r else default


def set_setting(key: str, value: str | None):
    with db() as con:
        if value is None:
            con.execute("DELETE FROM settings WHERE key=?", (key,))
        else:
            con.execute("INSERT INTO settings(key, value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                        (key, value))


def ref_link(uid: int) -> str:
    return f"https://t.me/{BOT_USERNAME}?start=ref_{uid}"


def fx(lang: str, key: str, **kw):
    v = FX[key].get(lang) or FX[key]["uz"]
    return v.format(e=E, **kw) if isinstance(v, str) else v


def group_pct(qty: int) -> int:
    for need, pct in GROUP_RULES:
        if qty >= need:
            return pct
    return 0


def paid_count(uid: int) -> int:
    """To'langan (ishga olingan yoki topshirilgan) buyurtmalar soni — do'kondan tashqari."""
    with db() as con:
        return con.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND status IN ('work','done') "
                           "AND service!='shop'", (uid,)).fetchone()[0]


def loyalty_level(n: int) -> int:
    return 2 if n >= 10 else 1 if n >= 5 else 0


def loyalty_pct(uid: int) -> int:
    n = paid_count(uid)
    if (n + 1) % 5 == 0:  # har 5-buyurtma
        return 50
    for need, pct in LOYALTY_LEVELS:
        if n >= need:
            return pct
    return 0


def ig_ok(uid: int) -> bool:
    """Instagram sahifamizga obuna bo'lganmi (admin bekor qilmagan)."""
    if not IG_PCT:
        return False
    u = get_user(uid)
    return bool(u) and (u["ig_sub"] or "") == "ok"


def set_ig(uid: int, ig: str | None = None, status: str | None = None):
    with db() as con:
        if ig is not None:
            con.execute("UPDATE users SET ig=? WHERE user_id=?", (ig, uid))
        if status is not None:
            con.execute("UPDATE users SET ig_sub=? WHERE user_id=?", (status, uid))


def calc_price(uid: int, price: int, promo_pct: int = 0, use_bonus: bool = False, qty: int = 1) -> dict:
    """Chegirmalar: guruh → sodiqlik → do'st → promokod (jami ko'pi bilan MAX_DISCOUNT_PCT%) → bonus (limitdan tashqari)."""
    total = price * max(1, qty)
    res = {"full_price": total, "unit": price, "qty": qty, "group_off": 0, "grp_pct": 0, "loyalty_off": 0, "loy_pct": 0,
           "welcome": 0, "promo_off": 0, "bonus_used": 0, "discount": 0, "price": total, "ig_off": 0}
    if not price:
        return res
    cap = total * MAX_DISCOUNT_PCT // 100
    used = 0
    if ig_ok(uid):  # 📸 Instagram obunachisi — birinchi navbatda
        res["ig_off"] = min(round(total * IG_PCT / 100 / 1000) * 1000, cap - used); used += res["ig_off"]
    res["grp_pct"] = group_pct(qty)
    res["group_off"] = min(total * res["grp_pct"] // 100, cap - used); used += res["group_off"]
    res["loy_pct"] = loyalty_pct(uid)
    res["loyalty_off"] = min(total * res["loy_pct"] // 100, cap - used); used += res["loyalty_off"]
    if welcome_available(uid):
        res["welcome"] = min(REF_WELCOME, cap - used); used += res["welcome"]
    if promo_pct:
        res["promo_off"] = min(total * promo_pct // 100, cap - used); used += res["promo_off"]
    if use_bonus:
        # 💰 bonus — mijozning o'z puli: chegirma limiti to'lgan bo'lsa ham qolgan narxning BONUS_MAX_PCT% igacha ishlaydi
        room = max(cap - used, (total - used) * BONUS_MAX_PCT // 100)
        res["bonus_used"] = max(0, min(bonus_balance(uid), total * BONUS_MAX_PCT // 100, room)); used += res["bonus_used"]
    res["discount"] = used
    res["price"] = total - used
    return res


def get_order(oid: int):
    with db() as con:
        return con.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()


def set_status(oid: int, status: str):
    with db() as con:
        con.execute("UPDATE orders SET status=? WHERE id=?", (status, oid))


def user_orders(uid: int):
    with db() as con:
        return con.execute("SELECT * FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 10", (uid,)).fetchall()


def last_orders(n=15):
    with db() as con:
        return con.execute("SELECT * FROM orders ORDER BY id DESC LIMIT ?", (n,)).fetchall()


def service_label(o, lang: str = "uz") -> str:
    if o["service"] == "shop":
        return f"Do'kon: {o['topic']}"
    if o["service"] == "sub":
        return f"💎 {SUB_TX['name'][lang].get(o['package']) or o['topic']}"
    if o["service"] == "split":
        return f"🤝 {o['topic']}"
    label = svc_tr(o["audience"], o["service"], lang)[0]
    if (o["qty"] if "qty" in o.keys() else 1) > 1:
        label = f"👥 {o['qty']} × " + label
    if o["package"]:
        label += f" — {pkg_tr(o['audience'], o['service'], o['package'], lang)[0]}"
    return label


def order_text(o, for_admin=False, lang: str = "uz") -> str:
    if for_admin:
        lang = "uz"
    tk = o["turtle"] if "turtle" in o.keys() else ""
    t = (f"<b>{tr(lang, 'f_order')} #{o['id']}</b>\n"
         f"📦 {service_label(o, lang)}\n"
         + (ttr(lang, "line_in" if tk == "in" else "line_add", sum=money(TURTLE_ADDON, lang)) + "\n" if tk else "")
         + f"{tr(lang, 'f_topic')}: {html.escape(o['topic'])}\n")
    if o["details"]:
        t += f"{tr(lang, 'f_details')}: {html.escape(o['details'])}\n"
    t += (f"{tr(lang, 'f_deadline')}: {dl_name(o['deadline'], lang)}\n"
          + (f"{tr(lang, 'f_discount')}: −{money(o['discount'], lang)}"
             + (f" ({o['promo']})" if o["promo"] else "") + "\n" if o["discount"] else "")
          + f"💰 {tr(lang, 'f_price')}: <b>{money(o['price'], lang)}</b>\n"
          f"{tr(lang, 'f_status')}: {ST_TR.get(o['status'], {}).get(lang, o['status'])}")
    if for_admin:
        uname = f"@{o['username']}" if o["username"] else "username yo'q"
        t += (f"\n\n👤 <a href=\"tg://user?id={o['user_id']}\">{html.escape(o['full_name'] or 'Mijoz')}</a> ({uname})\n🆔 <code>{o['user_id']}</code>"
              + (f"\n📞 {o['phone']}" if o["phone"] else "") + f"\n🕐 {o['created_at']}")
    return t


# ------------------------------------------------------------------ klaviaturalar
def _strip_emoji(text: str) -> str:
    """Premium ikonka qo'yilganda boshidagi oddiy emojini olib tashlaydi."""
    head, _, rest = text.partition(" ")
    return rest if rest and not any(ch.isalnum() for ch in head) else text


def kbtn(text, style=None, icon=None, **kw):
    """Rangli pastki tugma. style: primary (ko'k), success (yashil), danger (qizil). Rangsiz qolmaydi — standart ko'k."""
    extra = {} if style == "plain" else {"style": style or "primary"}  # plain — rangsiz (qora)
    if icon and EMOJI_IDS.get(icon):
        extra["icon_custom_emoji_id"] = EMOJI_IDS[icon]
        text = _strip_emoji(text)
    return KeyboardButton(text=text, **extra, **kw)


def main_kb(lang: str = DEFAULT_LANG):
    # Mini ilova — buyurtma shu yerdan; Mini ilova bo'lmasa — oddiy «Buyurtma berish» tugmasi
    if WEBAPP_URL:
        rows = [[kbtn(b(lang, "app"), "primary", "app", web_app=WebAppInfo(url=f"{WEBAPP_URL}/?lang={lang}"))]]
    else:
        rows = [[kbtn(b(lang, "order"), "primary", "order")]]
    rows += [
        [kbtn(b(lang, "bonus"), "danger", "heart")],
    ]
    return ReplyKeyboardMarkup(resize_keyboard=True, keyboard=rows)


MAIN_KBS = {lang: main_kb(lang) for lang in LANGS}
MAIN_KB = MAIN_KBS[DEFAULT_LANG]


ADMIN_BTN = "🛠 Admin panel"
_ADMIN_KBS: dict = {}


def mkb(uid: int):
    lang = L(uid)
    if uid in ADMIN_IDS:
        if lang not in _ADMIN_KBS:
            base = MAIN_KBS[lang]
            _ADMIN_KBS[lang] = ReplyKeyboardMarkup(resize_keyboard=True, keyboard=list(base.keyboard) + [[kbtn(ADMIN_BTN, "danger", "tools")]])
        return _ADMIN_KBS[lang]
    return MAIN_KBS[lang]


_BTN_SETS: list = []  # (kalit, to'plam) — avto-tarjimadan keyin yangi tillar matni qo'shiladi


def btn_texts(key: str) -> set:
    """Pastki tugma matni barcha tillarda (premium ikonka bo'lsa emojisiz ham)."""
    out = set()
    for lang in LANGS:
        t = BTN[key].get(lang)
        if t:
            out |= {t, _strip_emoji(t)}
    _BTN_SETS.append((key, out))
    return out


def btn_sets_refresh():
    for key, st in _BTN_SETS:
        for lang in LANGS:
            t = BTN[key].get(lang)
            if t:
                st |= {t, _strip_emoji(t)}
    try:
        for k in ("app", "order", "prices", "samples", "bonus", "orders", "contact", "lang", "info", "channel", "shop", "sub"):
            for lang in LANGS:
                t = BTN[k].get(lang)
                if t:
                    MENU_TEXTS.update({t, _strip_emoji(t)})
    except NameError:
        pass


# til tanlash: animatsion bayroqlar — EMOJI_IDS ga flag_uz / flag_ru / flag_en premium ID qo'shilsa ishlaydi
LANG_STYLE = {"uz": "success", "ru": "primary", "en": "danger", "ky": "success", "kk": "primary", "tg": "danger"}


def ibtn(text, data, style=None, icon=None):
    extra = {"style": style or "primary"}  # hamma tugma rangli

    if icon and EMOJI_IDS.get(icon):
        extra["icon_custom_emoji_id"] = EMOJI_IDS[icon]
        text = _strip_emoji(text)
    return InlineKeyboardButton(text=text, callback_data=data, **extra)


def ikb(rows):
    """rows: [[(matn, data[, style[, icon]]), ...], ...]"""
    return InlineKeyboardMarkup(inline_keyboard=[[ibtn(*b) for b in row] for row in rows])


def lang_kb():
    btns = [(name, f"lang:{code}", LANG_STYLE.get(code, "primary"), f"flag_{code}") for code, name in LANGS.items()]
    return ikb([btns[i:i + 2] for i in range(0, len(btns), 2)])


def audience_kb(lang: str = DEFAULT_LANG, prefix="aud"):
    return ikb([[(aud_title("s", lang), f"{prefix}:s", "primary", "student")],
                [(aud_title("t", lang), f"{prefix}:t", "success", "teacher")]])


SVC_ICON = {"taqdimot": "image", "dars": "image", "mustaqil": "edit", "kurs": "channel",
            "portfolio": "star", "oum": "bot", "tadbir": "fire", "maqola": "globe", "amaliy": "orders",
            "referat": "music", "ishlanma": "check", "test": "ok", "dissertatsiya": "star", "disreja": "book", "bmi": "star", "bmireja": "book", "boshqa": "heart"}


def services_kb(aud, lang: str = DEFAULT_LANG):
    rows = []
    for key, s in CATALOG[aud]["services"].items():
        price = min(p[1] for p in s["packages"].values()) if "packages" in s else s["price"]
        name = svc_tr(aud, key, lang)[0]
        label = f"{name} — {price_from(price, lang)}" if price else name
        rows.append([(label,
                      f"svc:{aud}:{key}", "success" if key == "boshqa" else "primary", SVC_ICON.get(key))])
    rows.append([(b(lang, "back"), "back:aud", "danger", "cancel")])
    return ikb(rows)


def packages_kb(aud, svc, lang: str = DEFAULT_LANG):
    pk = CATALOG[aud]["services"][svc]["packages"]
    styles = {"oddiy": None, "start": None, "pro": "primary", "premium": "success"}
    icons = {"oddiy": "list", "start": "star", "pro": "fire", "premium": "heart"}
    rows = [[(f"{pkg_tr(aud, svc, k, lang)[0]} — {money(v[1], lang)}" + (" · 🐢" if turtle_kind(aud, svc, k) else ""),
              f"pkg:{aud}:{svc}:{k}", styles.get(k), icons.get(k))] for k, v in pk.items()]
    rows.append([(b(lang, "see_samples"), "samples", None, "samples")])
    rows.append([(b(lang, "back"), f"aud:{aud}", "danger")])
    return ikb(rows)


TURTLE_PKGS = {"pro", "premium"}  # 🐢 ustozlar uchun Professional va Premium'ga kiradi


def turtle_kind(aud, svc, pkg, chosen=False):
    """'in' — paketga kiradi (ustozlar Pro/Premium), 'add' — talaba qo'shimcha tanlagan, None — yo'q."""
    if aud == "t" and svc in ("dars", "portfolio") and pkg in TURTLE_PKGS:
        return "in"
    if aud == "s" and svc == "taqdimot" and chosen:
        return "add"
    return None


def turtle_available(aud, svc) -> bool:
    """Talaba slaydiga 🐢 qo'shimcha sifatida qo'shish mumkinmi."""
    return aud == "s" and svc == "taqdimot"


def ttr(lang, key, **kw):
    return (TURTLE_ADDON_TX[key].get(lang) or TURTLE_ADDON_TX[key]["uz"]).format(**kw)


def skip_kb(lang):
    return ikb([[(b(lang, "skip"), "skip", "primary")]])


def deadline_kb(lang):
    return ikb([[(dl_name("normal", lang), "dl:normal", "primary", "orders")],
                [(dl_name("urgent", lang), "dl:urgent", "danger", "fire")]])


def confirm_kb(has_price: bool, promo: str, balance: int, use_bonus: bool, lang: str = DEFAULT_LANG,
               turtle: str | None = None, qty: int = 1, preview: bool = False):
    rows = [[(b(lang, "confirm"), "confirm", "success", "ok")]]
    if has_price and preview:
        rows.append([(PV_TX["btn"].get(lang) or PV_TX["btn"]["uz"], "pv:show", "primary")])
    if has_price:
        rows.append([(b(lang, "group") if qty <= 1 else b(lang, "group_off"), "grp:start" if qty <= 1 else "grp:off",
                      "primary" if qty <= 1 else None, "student")])
    if turtle is not None:  # None — mumkin emas; "" — tanlanmagan; "on" — tanlangan
        rows.append([(ttr(lang, "btn_off") if turtle else ttr(lang, "btn_add", sum=money(TURTLE_ADDON, lang)),
                      "turtle:toggle", None if turtle else "danger")])
    if has_price:
        extra = [(b(lang, "promo") if not promo else b(lang, "promo_off"), "promo" if not promo else "promo:off",
                  "primary", "star")]
        rows.append(extra)
        if balance:  # 💰 bonus — alohida, ko'zga tashlanadigan qator (sukut bo'yicha yoqilgan)
            rows.insert(1, [(b(lang, "bonus_off") if use_bonus else b(lang, "bonus_use", sum=money(balance, lang)),
                             "bonus:toggle", None if use_bonus else "success", "money")])
    rows.append([(b(lang, "restart"), "restart", "primary", "edit"), (b(lang, "cancel"), "cancel", "danger", "cancel")])
    return ikb(rows)


def admin_kb(oid, status):
    if status == "quote":
        return ikb([[("💰 Narx belgilash", f"adm:price:{oid}", "success", "money")],
                    [("❌ Rad etish", f"adm:no:{oid}", "danger", "cancel")]])
    if status == "paid":
        return ikb([[("✅ To'lov tasdiqlandi", f"adm:ok:{oid}", "success", "ok"), ("❌ Rad etish", f"adm:no:{oid}", "danger", "cancel")]])
    if status == "work":
        return ikb([[("📤 Tayyor ishni yuborish", f"adm:send:{oid}", "primary")],
                    [("👀 Namuna yuborish", f"adm:prev:{oid}", None)]])
    if status == "new":
        return ikb([[("👀 Namuna yuborish (to'lovdan oldin)", f"adm:prev:{oid}", None)]])
    return None


def who_html(uid, name=None, username=None) -> str:
    """Mijoz: bosiladigan ism (profil ochiladi) · @username · ID."""
    nm = html.escape(name or "Mijoz")
    return (f'👤 <a href="tg://user?id={uid}">{nm}</a>' + (f" · @{html.escape(username)}" if username else " · username yo'q")
            + f"\n🆔 <code>{uid}</code>")


def contact_rows(uid, username=None):
    """Mijoz bilan bog'lanish tugmalari: bot orqali yozish + Telegramda ochish (username bo'lsa)."""
    row = [ibtn("✉️ Bot orqali yozish", f"au:msg:{uid}", "success")]
    if username:
        row.append(InlineKeyboardButton(text=f"💬 @{username}", url=f"https://t.me/{username}", style="primary"))
    return [row, [ibtn("👤 Mijoz kartasi", f"au:card:{uid}", None)]]


def with_contact(kb, uid, username=None):
    rows = list(kb.inline_keyboard) if kb else []
    return InlineKeyboardMarkup(inline_keyboard=rows + contact_rows(uid, username))


# ------------------------------------------------------------------ holatlar
class Order(StatesGroup):
    topic = State()
    details = State()
    files = State()
    deadline = State()
    confirm = State()
    promo = State()
    group = State()
    gtopics = State()
    cheque = State()
    ig = State()
    field = State()
    design = State()


class Brief(StatesGroup):
    q = State()


class Extra(StatesGroup):
    deadline = State()
    birthday = State()
    tool = State()
    prof = State()


class FixReq(StatesGroup):
    text = State()


class Support(StatesGroup):
    text = State()


class Review(StatesGroup):
    text = State()


class AdminSend(StatesGroup):
    preview = State()
    post = State()
    post_confirm = State()
    file = State()
    price = State()
    broadcast = State()
    broadcast_confirm = State()


router = Router()
admin_router = Router()  # 🛠 Admin panel — faqat ADMIN_ID lar uchun
group_router = Router()  # 👥 guruhlarda: /slayd mavzu → buyurtma kartasi
router.message.filter(F.chat.type == "private")
admin_router.message.filter(F.chat.type == "private")
admin_router.message.filter(F.from_user.id.in_(ADMIN_IDS))
admin_router.callback_query.filter(F.from_user.id.in_(ADMIN_IDS))


class AdminPanel(StatesGroup):
    find = State()
    msg = State()


def is_admin(uid: int) -> bool:
    return uid in ADMIN_IDS


async def notify_admins(bot: Bot, text: str, kb=None, photo=None, document=None):
    for aid in ADMIN_IDS:
        try:
            if photo:
                await bot.send_photo(aid, photo, caption=text, reply_markup=kb)
            elif document:
                await bot.send_document(aid, document, caption=text, reply_markup=kb)
            else:
                await bot.send_message(aid, text, reply_markup=kb)
        except Exception as e:  # admin botni bloklagan bo'lishi mumkin
            logging.warning("Adminga yuborilmadi %s: %s", aid, e)


# ------------------------------------------------------------------ asosiy menyu
async def send_welcome(m: Message, user, lang: str):
    with db() as con:
        r = con.execute("SELECT ad_seen FROM users WHERE user_id=?", (user.id,)).fetchone()
    if not r or not r["ad_seen"]:
        await send_ad(m)
        with db() as con:
            con.execute("UPDATE users SET ad_seen=1 WHERE user_id=?", (user.id,))
    text = tr(lang, "welcome", name=html.escape(user.first_name), bot=BOT_NAME, contact=CONTACT)
    banner = ASSETS / "banner.png"
    if banner.exists():
        await m.answer_photo(FSInputFile(banner), caption=text, reply_markup=MAIN_KBS[lang])
    else:
        await m.answer(text, reply_markup=MAIN_KBS[lang])
    if NAMUNA_URL:  # ⭐ namunalar va otzivlar guruhi — har /start da ko'rinadi
        tx = {"uz": "⭐ Mijozlarimiz uchun qilingan <b>haqiqiy ishlar</b> va <b>otzivlar</b> — kanalimizda 👇",
              "ru": "⭐ <b>Реальные работы</b> наших клиентов и <b>отзывы</b> — в нашем канале 👇",
              "en": "⭐ <b>Real works</b> we made for clients and <b>reviews</b> — in our channel 👇",
              "ky": "⭐ Кардарларыбыз үчүн жасалган <b>чыныгы иштер</b> жана <b>пикирлер</b> — каналыбызда 👇"}
        try:
            await m.answer(tx.get(lang) or tx["uz"], reply_markup=InlineKeyboardMarkup(inline_keyboard=[[namuna_btn(lang)]]))
        except Exception:
            pass


SITE_URL = os.getenv("SITE_URL", "https://mybirzumda.uz")
QUICK_TX = {
    "uz": {"ask": "🔐 <b>mybirzumda.uz saytiga kirish</b>\n\nSaytda «Kirish» tugmasini o'zingiz bosdingizmi? "
                  "Unda pastdagi tugmani bosing — akkauntingiz saytda ochiladi.\n\n"
                  "<i>Bu havolani boshqa odam yuborgan bo'lsa — bosmang.</i>",
           "yes": "✅ Ha, kiraman", "no": "❌ Yo'q",
           "ok": "✅ <b>Saytga kirdingiz!</b>\nSahifaga qayting — kabinet o'zi ochiladi.",
           "back": "🌐 Saytga qaytish", "old": "⌛ Bu havola eskirgan. Saytda «Kirish»ni qaytadan bosing.",
           "cancel": "Bekor qilindi."},
    "ru": {"ask": "🔐 <b>Вход на сайт mybirzumda.uz</b>\n\nВы сами нажали «Войти» на сайте? "
                  "Тогда нажмите кнопку ниже — аккаунт откроется на сайте.\n\n"
                  "<i>Если эту ссылку прислал кто-то другой — не нажимайте.</i>",
           "yes": "✅ Да, войти", "no": "❌ Нет",
           "ok": "✅ <b>Вы вошли на сайт!</b>\nВернитесь на страницу — кабинет откроется сам.",
           "back": "🌐 Вернуться на сайт", "old": "⌛ Ссылка устарела. Нажмите «Войти» на сайте ещё раз.",
           "cancel": "Отменено."},
    "en": {"ask": "🔐 <b>Log in to mybirzumda.uz</b>\n\nDid you tap «Log in» on the site yourself? "
                  "Then press the button below and your account opens on the site.\n\n"
                  "<i>If someone else sent you this link, don't press it.</i>",
           "yes": "✅ Yes, log me in", "no": "❌ No",
           "ok": "✅ <b>You're logged in!</b>\nGo back to the page — your account opens by itself.",
           "back": "🌐 Back to the site", "old": "⌛ This link has expired. Tap «Log in» on the site again.",
           "cancel": "Cancelled."},
}


async def quick_login_ask(m: Message, token: str):
    import site_api
    v = site_api.quick_pending(token)
    lang = get_lang(m.from_user.id) or (v or {}).get("lang") or DEFAULT_LANG
    if not get_lang(m.from_user.id) and v:
        set_lang(m.from_user.id, lang)          # yangi foydalanuvchi — sayt tilini olamiz
    q = QUICK_TX.get(lang, QUICK_TX["uz"])
    if not v:
        await m.answer(q["old"])
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[
        ibtn(q["yes"], f"qlog:y:{token}", "success"), ibtn(q["no"], f"qlog:n:{token}", "danger")]])
    await m.answer(q["ask"], reply_markup=kb)


@router.callback_query(F.data.startswith("qlog:"))
async def quick_login_answer(c: CallbackQuery):
    import site_api
    _, act, token = c.data.split(":", 2)
    q = QUICK_TX.get(L(c.from_user.id), QUICK_TX["uz"])
    if act == "n":
        site_api.quick_cancel(token)
        await c.answer(q["cancel"])
        await c.message.edit_text(q["cancel"])
        return
    if not site_api.quick_confirm(token, c.from_user):
        await c.answer()
        await c.message.edit_text(q["old"])
        return
    await c.answer("✅")
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=q["back"], url=SITE_URL + "/cabinet.html", style="primary")]])
    await c.message.edit_text(q["ok"], reply_markup=kb)
    await c.message.answer("👇", reply_markup=MAIN_KBS[L(c.from_user.id)])


@router.message(CommandStart())
async def start(m: Message, state: FSMContext, bot: Bot, command: CommandObject):
    await state.clear()
    uid = m.from_user.id
    arg = (command.args or "").strip()
    if arg.startswith("login_"):
        await quick_login_ask(m, arg[6:])
        return
    if arg.startswith("tool_") and get_lang(uid) and (arg[5:] in TOOL_KEYS() or arg[5:] == "all"):
        if arg[5:] == "all":
            await m.answer(TOOL_TX["menu"][L(uid)].format(n=TOOL_FREE), reply_markup=tool_kb(L(uid)))
        else:
            await tool_open(m, uid, state, bot, arg[5:])
        return
    referred = False
    if arg.startswith("split_") and arg[6:].isdigit():
        if not get_lang(uid):
            set_lang(uid, "uz")
        if await split_claim(m, state, int(arg[6:])):
            return
    if arg.startswith("gift_"):
        if not get_lang(uid):
            set_lang(uid, "uz")
        if await gift_redeem(m, bot, arg[5:]):
            await send_welcome(m, m.from_user, L(uid))
            return
    gq = grp_get(arg[1:]) if arg.startswith("g") and len(arg) > 4 else None
    if gq:  # 👥 guruhdan: guruhga botni qo'shgan odam — referal
        owner = int(get_setting(f"grp_owner_{gq['chat']}") or 0)
        if owner and owner != uid:
            arg = f"ref_{owner}"
        if not get_lang(uid):
            set_lang(uid, "uz")
    if arg.startswith("ref_") and arg[4:].isdigit() and set_referrer(uid, int(arg[4:])):
        ref = int(arg[4:])
        referred = True
        try:
            await bot.send_message(ref, tr(L(ref), "ref_joined", name=html.escape(m.from_user.first_name),
                                           sum=money(REF_BONUS, L(ref))))
        except Exception as e:
            logging.info("Referal xabari yuborilmadi: %s", e)
        await check_ref_goals(bot, ref)
    if not get_lang(uid):  # birinchi marta — avval til tanlanadi
        await state.update_data(ref_new=referred)
        await m.answer(tr(DEFAULT_LANG, "pick_lang"), reply_markup=lang_kb())
        return
    lang = L(uid)
    if referred:
        await m.answer(tr(lang, "ref_welcome", sum=money(REF_WELCOME, lang)))
    if gq:
        await start_svc_flow(m, state, gq["aud"], gq["svc"], lang, gq.get("topic", ""), gq.get("chat"), gq.get("mid"))
        return
    await send_welcome(m, m.from_user, lang)


@router.message(F.text.in_(btn_texts("lang")))
@router.message(Command("lang", "language", "til", "yazyk"))
async def lang_cmd(m: Message):
    await m.answer(tr(L(m.from_user.id), "pick_lang"), reply_markup=lang_kb())


@router.callback_query(F.data.startswith("lang:"))
async def lang_set(c: CallbackQuery, state: FSMContext):
    lang = c.data.split(":")[1]
    if lang not in LANGS:
        await c.answer()
        return
    first = get_lang(c.from_user.id) is None
    set_lang(c.from_user.id, lang)
    await c.answer(LANGS[lang])
    try:
        await c.message.delete()
    except Exception:
        pass
    if first:
        data = await state.get_data()
        await state.clear()
        if data.get("ref_new"):
            await c.message.answer(tr(lang, "ref_welcome", sum=money(REF_WELCOME, lang)))
        sb = start_bonus_sum()
        if sb > 0:
            add_bonus(c.from_user.id, sb)
            await c.message.answer(START_BONUS_TX[lang].format(sum=money(sb, lang), pct=BONUS_MAX_PCT))
        await send_welcome(c.message, c.from_user, lang)  # 👧👦 jins — faqat Mini App ichida so'raladi
    else:
        await c.message.answer(tr(lang, "lang_set"), reply_markup=MAIN_KBS[lang])


@router.message(F.text.in_(btn_texts("order")))
@router.message(Command("order"))
async def order_start(m: Message, state: FSMContext):
    await state.clear()
    lang = L(m.from_user.id)
    await m.answer(tr(lang, "who_for"), reply_markup=audience_kb(lang))


@router.message(F.text.in_(btn_texts("prices")))
async def prices(m: Message):
    lang = L(m.from_user.id)
    imgs = [ASSETS / "prices_students.png", ASSETS / "prices_teachers.png"]
    if lang == "uz" and all(p.exists() for p in imgs):  # rasmlar o'zbekcha
        await m.answer_media_group([InputMediaPhoto(media=FSInputFile(p)) for p in imgs])
    else:
        await m.answer(prices_text(lang))
    await m.answer(tr(lang, "prices_footer", pct=int(URGENT_EXTRA * 100), turtle=money(TURTLE_ADDON, lang)),
                   reply_markup=ikb([[(b(lang, "order"), "go_order", "success", "order")]]))


def prices_text(lang: str = "uz") -> str:
    parts = []
    for aud_key, aud in CATALOG.items():
        lines = [f"<b>{aud_title(aud_key, lang)}</b>"]
        for key, s in aud["services"].items():
            name, desc = svc_tr(aud_key, key, lang)
            if "packages" in s:
                lines.append(f"• {name}:")
                for pk, (_, price, _) in s["packages"].items():
                    pname, pdesc = pkg_tr(aud_key, key, pk, lang)
                    lines.append(f"    ◦ {pname} — <b>{money(price, lang)}</b>\n       <i>{pdesc}</i>")
            else:
                pr = f"<b>{price_from(s['price'], lang)}</b>" if s["price"] else f"<b>{money(None, lang)}</b>"
                lines.append(f"• {name} — {pr}\n    <i>{desc}</i>")
        parts.append("\n".join(lines))
    return "\n\n".join(parts)


@router.callback_query(F.data == "go_order")
async def go_order(c: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = L(c.from_user.id)
    await c.message.answer(tr(lang, "who_for"), reply_markup=audience_kb(lang))
    await c.answer()


@router.message(F.text.in_(btn_texts("samples")))
async def samples_msg(m: Message):
    await send_samples(m, L(m.from_user.id))


@router.callback_query(F.data == "samples")
async def samples_cb(c: CallbackQuery):
    await c.answer()
    await send_samples(c.message, L(c.from_user.id))


def sample_files():
    # namunalar: "1_..pptx", "2_..pptx", "4_..mp4" kabi raqam bilan boshlanadigan fayllar
    return sorted(p for p in SAMPLES.glob("[0-9]_*") if p.is_file())


# ------------------------------------------------------------------ namunalar karuseli
SAMPLE_NAMES = {1: "Start", 2: "Professional", 3: "Premium"}
SAMPLE_PKG_KEY = {1: "start", 2: "pro", 3: "premium"}
SAMPLE_STYLE = {1: None, 2: "primary", 3: "danger"}
PHOTO_CACHE: dict[str, str] = {}  # rasm yo'li -> Telegram file_id (qayta yuklamaslik uchun)


def sample_count(k: int) -> int:
    return len(list(SAMPLES.glob(f"sx{k}-*.jpg")))


def sample_pptx(k: int):
    found = sorted(SAMPLES.glob(f"{k}_*.pptx"))
    return found[0] if found else None


def stx(lang, key, **kw):
    return (SAMPLE_TX[key].get(lang) or SAMPLE_TX[key]["uz"]).format(e=E, **kw)


def sample_caption(k: int, i: int, lang: str) -> str:
    pk = SAMPLE_PKG_KEY[k]
    s_price = CATALOG["s"]["services"]["taqdimot"]["packages"][pk][1]
    t_price = CATALOG["t"]["services"]["dars"]["packages"][pk][1]
    turtle = stx(lang, "turtle_in" if pk in TURTLE_PKGS else "turtle_add", sum=money(TURTLE_ADDON, lang))
    return (f"{stx(lang, 'title', pkg=SAMPLE_NAMES[k])}\n<i>{SAMPLE_PKG[k][lang]}</i>\n\n"
            f"{stx(lang, 'prices', s=money(s_price, lang), t=money(t_price, lang))}\n{turtle}\n\n"
            f"<i>{stx(lang, 'slide', i=i, n=sample_count(k))}</i>")


def sample_kb(k: int, i: int, lang: str):
    n = sample_count(k)
    rows = [[("◀️", f"smp:{k}:{(i - 2) % n + 1}", "primary"), (f"{i} / {n}", "smp:noop", None),
             ("▶️", f"smp:{k}:{i % n + 1}", "primary")],
            [(("✅ " if j == k else "") + SAMPLE_NAMES[j], f"smp:{j}:1", "success" if j == k else SAMPLE_STYLE[j])
             for j in SAMPLE_NAMES]]
    if sample_pptx(k):
        rows.append([(stx(lang, "download"), f"smp:dl:{k}", None, "down")])
    rows.append([(ttx(lang, "btn"), "tpl:gallery", "primary", "image")])
    rows.append([(b(lang, "order"), "go_order", "success", "order")])
    kb = ikb(rows)
    if NAMUNA_URL:
        kb.inline_keyboard.insert(len(kb.inline_keyboard) - 1, [namuna_btn(lang)])
    return kb


def sample_photo(k: int, i: int):
    path = str(SAMPLES / f"sx{k}-{i}.jpg")
    return PHOTO_CACHE.get(path) or FSInputFile(path), path


def remember_photo(path: str, msg):
    if isinstance(msg, Message) and msg.photo:
        PHOTO_CACHE[path] = msg.photo[-1].file_id


async def send_samples(m: Message, lang: str = DEFAULT_LANG):
    if not sample_count(1):  # karusel rasmlari yo'q — eski usul: fayllarni yuborish
        files = [f for f in sample_files() if f.suffix.lower() == ".pptx"]
        if not files:
            await m.answer(tr(lang, "samples_soon"))
            return
        await m.answer(tr(lang, "samples_intro"))
        for f in files:
            await m.answer_document(FSInputFile(f))
        return
    media, path = sample_photo(1, 1)
    msg = await m.answer_photo(media, caption=sample_caption(1, 1, lang), reply_markup=sample_kb(1, 1, lang))
    remember_photo(path, msg)


@router.callback_query(F.data.startswith("smp:"))
async def sample_nav(c: CallbackQuery, bot: Bot):
    lang = L(c.from_user.id)
    parts = c.data.split(":")
    if parts[1] == "noop":
        await c.answer()
        return
    if parts[1] == "dl":
        k = int(parts[2])
        f = sample_pptx(k)
        await c.answer("📥")
        if f:
            await c.message.answer_document(FSInputFile(f), caption=stx(lang, "pptx_cap", pkg=SAMPLE_NAMES[k]))
        return
    k, i = int(parts[1]), int(parts[2])
    if k not in SAMPLE_NAMES or not 1 <= i <= sample_count(k):
        await c.answer()
        return
    await c.answer()
    media, path = sample_photo(k, i)
    try:
        msg = await c.message.edit_media(InputMediaPhoto(media=media, caption=sample_caption(k, i, lang)),
                                         reply_markup=sample_kb(k, i, lang))
        remember_photo(path, msg)
    except Exception as e:  # xabar juda eski yoki o'zgarmagan bo'lsa
        logging.info("Namuna tahrirlanmadi: %s", e)


@router.message(F.text.in_(btn_texts("orders")))
async def my_orders(m: Message):
    lang = L(m.from_user.id)
    rows = user_orders(m.from_user.id)
    if not rows:
        await m.answer(tr(lang, "no_orders"))
        return
    btns = []
    for o in rows:
        if o["status"] in ("done", "sent", "delivered", "work", "paid") and nam_files(o["id"]):
            btns.append([(ARCH_TX["btn"].get(lang, ARCH_TX["btn"]["uz"]).format(oid=o["id"], t=(o["topic"] or "")[:28]),
                          f"arch:{o['id']}", "primary")])
    kb = ikb(btns[:8]) if btns else None
    await m.answer("\n\n".join(order_text(o, lang=lang) for o in rows)
                   + ("\n\n" + ARCH_TX["hint"].get(lang, ARCH_TX["hint"]["uz"]) if btns else ""), reply_markup=kb)


# ------------------------------------------------------------------ 🗂 ishlar arxivi — eski fayllarni qayta yuklab olish
ARCH_TX = {
    "btn": {"uz": "📥 #{oid} — {t}", "ru": "📥 #{oid} — {t}", "en": "📥 #{oid} — {t}"},
    "hint": {"uz": "🗂 Eski ishlaringizni qayta yuklab olish uchun bosing 👇", "ru": "🗂 Нажмите, чтобы снова скачать свои работы 👇",
             "en": "🗂 Tap to download your past work again 👇"},
    "none": {"uz": "😔 Bu ishning fayli topilmadi — /yordam orqali yozing.", "ru": "😔 Файл этой работы не найден — напишите в /yordam.",
             "en": "😔 File not found — write to /yordam."},
}


@router.callback_query(F.data.startswith("arch:"))
async def arch_cb(c: CallbackQuery, bot: Bot):
    oid = int(c.data.split(":")[1])
    o = get_order(oid)
    lang = L(c.from_user.id)
    if not o or (o["user_id"] != c.from_user.id and not is_admin(c.from_user.id)):
        return await c.answer()
    files = list(dict.fromkeys(nam_files(oid)))
    if not files:
        return await c.answer(ARCH_TX["none"].get(lang, ARCH_TX["none"]["uz"]), show_alert=True)
    await c.answer("📥")
    for fid in files[:5]:
        try:
            msg = await bot.send_document(c.from_user.id, fid, caption=f"🗂 #{oid} — {html.escape(o['topic'] or '')}")
            if msg and msg.document:
                kb = fmt_kb(msg.document.file_name or "", lang)
                if kb:
                    await msg.edit_reply_markup(reply_markup=kb)
        except Exception as e:
            logging.info("arxiv #%s: %s", oid, e)


def support_kb(lang: str):
    rows = [[InlineKeyboardButton(text=SUPPORT_BTN.get(lang, SUPPORT_BTN["uz"]), url=SUPPORT_URL)]]
    if NAMUNA_URL:
        rows.append([namuna_btn(lang)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


@router.message(F.text.in_(btn_texts("contact")))
@router.message(Command("yordam", "support"))
async def contact(m: Message):
    lang = L(m.from_user.id)
    await m.answer(tr(lang, "contact", contact=CONTACT), reply_markup=support_kb(lang))


# ------------------------------------------------------------------ buyurtma oqimi
@router.callback_query(F.data == "back:aud")
async def back_aud(c: CallbackQuery):
    lang = L(c.from_user.id)
    await c.message.edit_text(tr(lang, "who_for"), reply_markup=audience_kb(lang))
    await c.answer()


@router.callback_query(F.data.startswith("aud:"))
async def choose_aud(c: CallbackQuery, state: FSMContext):
    aud = c.data.split(":")[1]
    lang = L(c.from_user.id)
    await state.update_data(aud=aud, uid=c.from_user.id)
    await c.message.edit_text(tr(lang, "choose_service", title=aud_title(aud, lang)), reply_markup=services_kb(aud, lang))
    await c.answer()


@router.callback_query(F.data.startswith("svc:"))
async def choose_svc(c: CallbackQuery, state: FSMContext):
    _, aud, svc = c.data.split(":")
    lang = L(c.from_user.id)
    s = CATALOG[aud]["services"][svc]
    name, desc = svc_tr(aud, svc, lang)
    await state.update_data(aud=aud, svc=svc, pkg="", uid=c.from_user.id)
    if "packages" in s:
        txt = [tr(lang, "choose_pkg", name=name)]
        for pk, (_, price, _) in s["packages"].items():
            pname, pdesc = pkg_tr(aud, svc, pk, lang)
            txt.append(f"• <b>{pname}</b> — {money(price, lang)}\n  <i>{pdesc}</i>")
        await c.message.edit_text("\n".join(txt), reply_markup=packages_kb(aud, svc, lang))
    else:
        await state.update_data(base_price=s["price"])
        if s["price"] is None:
            await state.set_state(Order.topic)
            await c.message.answer(tr(lang, "other_ask"))
        else:
            await ask_topic(c.message, state, f"<b>{name}</b> — {price_from(s['price'], lang)}\n<i>{desc}</i>", lang)
    await c.answer()



async def start_svc_flow(m: Message, state: FSMContext, aud: str, svc: str, lang: str, topic: str = "",
                         gchat: int | None = None, gmid: int | None = None, user=None):
    """Xizmatni tanlangan holda buyurtma oqimini boshlash (guruh / havola / ovoz orqali)."""
    user = user or m.from_user
    s = CATALOG.get(aud, {}).get("services", {}).get(svc)
    if not s:
        await send_welcome(m, user, lang)
        return
    await state.clear()
    name, desc = svc_tr(aud, svc, lang)
    await state.update_data(aud=aud, svc=svc, pkg="", uid=user.id, gtopic=topic[:120], gchat=gchat, gmid=gmid)
    if "packages" in s:
        txt = [tr(lang, "choose_pkg", name=name)]
        for pk, (_, price, _) in s["packages"].items():
            pname, pdesc = pkg_tr(aud, svc, pk, lang)
            txt.append(f"• <b>{pname}</b> — {money(price, lang)}\n  <i>{pdesc}</i>")
        await m.answer("\n".join(txt), reply_markup=packages_kb(aud, svc, lang))
    else:
        await state.update_data(base_price=s["price"])
        await ask_topic(m, state, f"<b>{name}</b> — {price_from(s['price'], lang)}\n<i>{desc}</i>", lang)


# ------------------------------------------------------------------ 👥 GURUHLARDA ISHLASH
GRP_CMDS = {"slayd": "taqdimot", "taqdimot": "taqdimot", "prezentatsiya": "taqdimot", "mustaqil": "mustaqil", "referat": "referat",
            "kurs": "kurs", "maqola": "maqola", "tayyorla": "taqdimot", "buyurtma": "taqdimot"}
GRP_KW = [("mustaqil", "mustaqil"), ("самостоят", "mustaqil"), ("referat", "referat"), ("реферат", "referat"), ("kurs", "kurs"),
          ("курсов", "kurs"), ("maqola", "maqola"), ("стать", "maqola"), ("slayd", "taqdimot"), ("taqdimot", "taqdimot"), ("презент", "taqdimot")]
GRP_DAY = 5  # bir odam guruhda kuniga nechta so'rov bera oladi
GRP_TX = {
    "hello": "👋 <b>Assalomu alaykum!</b> Men — <b>Birzumda Tayyorla</b> boti 🤖\n\n"
             "Endi slayd, mustaqil ish, referat va kurs ishini shu guruhning o'zida buyurtma qilish mumkin:\n\n"
             "📊 <code>/slayd Mavzu nomi</code>\n✍️ <code>/mustaqil Mavzu nomi</code>\n📄 <code>/referat Mavzu nomi</code>\n📚 <code>/kurs Mavzu nomi</code>\n\n"
             "💎 Obunangiz bo'lsa — bitta tugma bilan boshlanadi, tayyor fayl shaxsiy chatingizga keladi.\n"
             "💳 To'lov va bonuslar — shaxsiy chatda, hech kimga ko'rinmaydi.\n\n"
             "🎁 Har bir yangi talaba uchun 1-slayd — <b>bepul</b>!",
    "usage": "✍️ Mavzuni ham yozing, masalan:\n<code>/slayd Amir Temur davlati</code>\n<code>/mustaqil Ekologik muammolar</code>",
    "limit": "⏳ Bugun guruhda {n} ta so'rov berdingiz. Davomini shaxsiy chatda: @{bot}",
    "card": "📝 <b>{svc}</b>\n📌 Mavzu: <b>{topic}</b>\n👤 {who}\n💰 {price}\n\n"
            "Tugmani bosing 👇 Jarayon va tayyor fayl shu guruhda ham ko'rinadi.\n"
            "💳 To'lov cheki — <b>faqat botga</b> (shaxsiy chatda), guruhga emas!",
    "btn_order": "📝 Buyurtma berish",
    "btn_sub": "💎 Obuna bilan boshlash",
    "not_you": "Bu tugma {name} uchun 🙂 O'zingiz ham /slayd mavzu deb yozing!",
    "no_sub": "Obunangiz tugagan yoki bugungi limit tugadi — «Buyurtma berish»ni bosing 🙂",
    "start_bot": "Avval botga kiring — «Buyurtma berish» tugmasini bosing 🙂",
    "started": "⏳ <b>#{oid}</b> — «{topic}» tayyorlanmoqda!\n📩 Tayyor fayl shu yerda va {name}ning shaxsiy chatida bo'ladi.",
    "ready": "✅ <b>#{oid}</b> — {name}, ishingiz tayyor! 🎉\n📌 {topic}\n\n🤖 Sizga ham kerakmi? <code>/slayd mavzu</code> deb yozing",
    "fail": "⚠️ <b>#{oid}</b> — avtomatik bo'lmadi, mutaxassis qo'lda tayyorlaydi. Fayl {name}ning shaxsiy chatiga keladi.",
    "cheque": "🧾 Chekni guruhga emas, <b>botning o'ziga</b> yuboring — shunda to'lov tez tasdiqlanadi va boshqalarga ko'rinmaydi 👇",
}


def grp_get(tok: str):
    try:
        return json.loads(get_setting(f"gq_{tok}") or "null")
    except Exception:
        return None


async def grp_welcome(bot: Bot, chat_id: int):
    try:
        await bot.send_message(chat_id, GRP_TX["hello"])
    except Exception as e:
        logging.info("guruhga salom: %s", e)


@group_router.my_chat_member(F.chat.type.in_({"group", "supergroup"}))
async def grp_added(ev, bot: Bot):
    """Bot guruhga qo'shilganda — qo'shgan odam guruh «egasi» (referal) bo'ladi va salom yoziladi."""
    old, new = ev.old_chat_member.status, ev.new_chat_member.status
    if new in ("member", "administrator") and old in ("left", "kicked"):
        cid = ev.chat.id
        if ev.from_user and not get_setting(f"grp_owner_{cid}"):
            set_setting(f"grp_owner_{cid}", str(ev.from_user.id))
        set_setting(f"grp_title_{cid}", ev.chat.title or "")
        await grp_welcome(bot, cid)
        who = ev.from_user
        await notify_admins(bot, f"👥 <b>Bot guruhga qo'shildi</b>: {html.escape(ev.chat.title or str(cid))}\n"
                                 + (f"Qo'shgan: {who_html(who.id, who.full_name, who.username)}" if who else ""))


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.text)
async def grp_message(m: Message, bot: Bot):
    t = (m.text or "").strip()
    low = t.lower()
    me = f"@{BOT_USERNAME}".lower()
    svc, topic = None, ""
    if t.startswith("/"):
        head, _, rest = t.partition(" ")
        cmd = head[1:].split("@")[0].lower()
        if "@" in head and head.split("@")[1].lower() != BOT_USERNAME.lower():
            return  # boshqa botga yozilgan buyruq
        if cmd in ("start", "help", "yordam"):
            return await grp_welcome(bot, m.chat.id)
        svc = GRP_CMDS.get(cmd)
        topic = rest.strip()
        if not svc:
            return
    elif me in low:
        rest = re.sub(re.escape(me), "", t, flags=re.I).strip()
        svc = next((v for k, v in GRP_KW if k in rest.lower()), "taqdimot")
        topic = re.sub(r"(?i)\b(slayd|taqdimot|mustaqil ish|mustaqil|referat|kurs ishi|maqola|kerak|qilib bering|qilib ber)\b", "", rest).strip(" ,.-:")
    else:
        return  # oddiy suhbat — jim turamiz
    if len(topic) < 3:
        return await m.reply(GRP_TX["usage"])
    uid = m.from_user.id
    key = f"grq_{uid}_{local_now():%Y-%m-%d}"
    n = int(get_setting(key) or 0)
    if n >= GRP_DAY and not is_admin(uid):
        return await m.reply(GRP_TX["limit"].format(n=n, bot=BOT_USERNAME))
    set_setting(key, str(n + 1))
    tok = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
    set_setting(f"gq_{tok}", json.dumps({"uid": uid, "aud": "s", "svc": svc, "topic": topic[:150], "chat": m.chat.id}, ensure_ascii=False))
    s = CATALOG["s"]["services"][svc]
    price = s["packages"]["start"][1] if "packages" in s else s.get("price")
    name = svc_tr("s", svc, "uz")[0]
    rows = []
    sub = active_sub(uid) if get_user(uid) else None
    if sub and sub_day(sub)[0] > 0 and sub_covers("s", svc, None, "start"):
        rows.append([(GRP_TX["btn_sub"], f"grp:sub:{tok}", "success")])
    kb = ikb(rows) if rows else InlineKeyboardMarkup(inline_keyboard=[])
    kb.inline_keyboard.append([InlineKeyboardButton(text=GRP_TX["btn_order"], url=f"https://t.me/{BOT_USERNAME}?start=g{tok}", style="primary")])
    card = await m.reply(GRP_TX["card"].format(svc=name, topic=html.escape(topic[:150]), who=html.escape(m.from_user.first_name or ""),
                                               price=price_from(price, "uz") if price else "kelishiladi"), reply_markup=kb)
    set_setting(f"gq_{tok}", json.dumps({"uid": uid, "aud": "s", "svc": svc, "topic": topic[:150], "chat": m.chat.id,
                                         "mid": card.message_id}, ensure_ascii=False))


@group_router.message(F.chat.type.in_({"group", "supergroup"}), F.photo | F.document)
async def grp_cheque(m: Message, bot: Bot):
    """Guruhda botga javob qilib chek/rasm tashlansa — botning o'ziga yuborishni so'raymiz."""
    r = m.reply_to_message
    cap = (m.caption or "").lower()
    if not ((r and r.from_user and r.from_user.id == bot.id) or f"@{BOT_USERNAME}".lower() in cap):
        return
    await m.reply(GRP_TX["cheque"], reply_markup=InlineKeyboardMarkup(inline_keyboard=[[
        InlineKeyboardButton(text="🧾 Chekni botga yuborish", url=f"https://t.me/{BOT_USERNAME}")]]))


def grp_of(oid: int):
    try:
        return json.loads(get_setting(f"ogrp_{oid}") or "null")
    except Exception:
        return None


@group_router.callback_query(F.data.startswith("grp:sub:"))
async def grp_sub(c: CallbackQuery, bot: Bot):
    tok = c.data.split(":", 2)[2]
    g = grp_get(tok)
    if not g:
        return await c.answer("⏳", show_alert=False)
    if c.from_user.id != g["uid"]:
        return await c.answer(GRP_TX["not_you"].format(name="so'ragan odam"), show_alert=True)
    uid = g["uid"]
    if not get_user(uid):
        return await c.answer(GRP_TX["start_bot"], show_alert=True)
    sub = active_sub(uid)
    if not sub or sub_day(sub)[0] <= 0 or get_setting(f"gq_done_{tok}"):
        return await c.answer(GRP_TX["no_sub"], show_alert=True)
    set_setting(f"gq_done_{tok}", "1")
    s = CATALOG["s"]["services"][g["svc"]]
    data = {"aud": "s", "svc": g["svc"], "pkg": "start" if "packages" in s else "", "price": 0, "topic": g["topic"],
            "details": "[👥 guruhdan]", "deadline": "normal", "files": [], "qty": 1, "brief": [],
            "gchat": g["chat"], "gmid": c.message.message_id}
    oid = create_order(data, c.from_user)
    sub_take(sub)
    with db() as con:
        con.execute("UPDATE orders SET status='paid', details=details || ? WHERE id=?", (f" [💎 obuna #{sub['id']}]", oid))
    o = get_order(oid)
    await c.answer("✅")
    try:
        await c.message.edit_text(GRP_TX["started"].format(oid=oid, topic=html.escape(g["topic"]), name=html.escape(c.from_user.first_name or "")))
    except Exception:
        pass
    await notify_admins(bot, "👥💎 <b>Guruhdan, obuna bilan</b>\n\n" + order_text(o, True))
    await send_tz(bot, o)
    await approve_order(bot, oid, None, f"💎 #{oid} — guruhdan, obuna hisobidan.")


# ------------------------------------------------------------------ 🔎 inline rejim: istalgan chatda @bot mavzu
@group_router.inline_query()
async def inline_q(q, bot: Bot):
    from aiogram.types import InlineQueryResultArticle, InputTextMessageContent
    topic = (q.query or "").strip()[:120]
    link = f"https://t.me/{BOT_USERNAME}?start=ref_{q.from_user.id}"
    items = []
    for svc, icon, nm in (("taqdimot", "📊", "Slayd (taqdimot)"), ("mustaqil", "✍️", "Mustaqil ish"), ("referat", "📄", "Referat"), ("kurs", "📚", "Kurs ishi")):
        s = CATALOG["s"]["services"].get(svc)
        if not s:
            continue
        price = s["packages"]["start"][1] if "packages" in s else s.get("price")
        body = (f"{icon} <b>{nm}</b>" + (f"\n📌 Mavzu: <b>{html.escape(topic)}</b>" if topic else "")
                + f"\n💰 {price_from(price, 'uz')}\n\n🤖 Bir necha daqiqada tayyorlab beradi — 1-slayd bepul 🎁")
        items.append(InlineQueryResultArticle(
            id=svc, title=f"{icon} {nm}" + (f": {topic}" if topic else ""), description=f"{price_from(price, 'uz')} · @{BOT_USERNAME}",
            input_message_content=InputTextMessageContent(message_text=body, parse_mode="HTML"),
            reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text="📝 Buyurtma berish", url=link)]])))
    await q.answer(items, cache_time=60, is_personal=True)


# ------------------------------------------------------------------ 👧👦 jins — ilova uslubi
GENDER_TX = {
    "ask": {"uz": "✨ <b>Ilovani sizga moslaymiz!</b>\n\nKim uchun bezaymiz?", "ru": "✨ <b>Настроим приложение под вас!</b>\n\nДля кого оформить?",
            "en": "✨ <b>Let's style the app for you!</b>\n\nWho is it for?"},
    "f": {"uz": "👧 Qiz bola", "ru": "👧 Девушка", "en": "👧 Girl"},
    "m": {"uz": "👦 O'g'il bola", "ru": "👦 Парень", "en": "👦 Boy"},
    "x": {"uz": "⏭ Keyinroq", "ru": "⏭ Позже", "en": "⏭ Later"},
    "ok_f": {"uz": "🌸 Ajoyib! Ilova siz uchun <b>pushti-binafsha</b>, nozik animatsiyalar bilan bezatildi 💖",
             "ru": "🌸 Отлично! Приложение оформлено для вас в <b>розово-фиолетовых</b> тонах с нежной анимацией 💖",
             "en": "🌸 Done! The app is now <b>pink & violet</b> with soft animations 💖"},
    "ok_m": {"uz": "⚡ Zo'r! Ilova siz uchun <b>stilniy ko'k-neon</b> uslubda, tezkor animatsiyalar bilan 😎",
             "ru": "⚡ Круто! Приложение в <b>стильном сине-неоновом</b> стиле с быстрой анимацией 😎",
             "en": "⚡ Cool! The app now has a <b>stylish blue-neon</b> look with snappy animations 😎"},
    "open": {"uz": "✨ Ilovani ochish", "ru": "✨ Открыть приложение", "en": "✨ Open the app"},
}
EFFECT_PARTY, EFFECT_HEART, EFFECT_FIRE = "5046509860389126442", "5159385139981059251", "5104841245755180586"


async def ask_gender(m: Message, lang: str, first: bool = False):
    await m.answer(GENDER_TX["ask"][lang], reply_markup=ikb([
        [(GENDER_TX["f"][lang], f"gen:f:{int(first)}", "danger"), (GENDER_TX["m"][lang], f"gen:m:{int(first)}", "primary")],
        [(GENDER_TX["x"][lang], f"gen:x:{int(first)}", None)]]))


@router.message(Command("jins", "uslub", "style"))
async def gender_cmd(m: Message):
    await ask_gender(m, L(m.from_user.id))


@router.callback_query(F.data.startswith("gen:"))
async def gender_set(c: CallbackQuery):
    _, g, first = c.data.split(":")
    lang = L(c.from_user.id)
    await c.answer()
    try:
        await c.message.delete()
    except Exception:
        pass
    if g in ("f", "m"):
        with db() as con:
            con.execute("UPDATE users SET gender=? WHERE user_id=?", (g, c.from_user.id))
        kb = None
        if WEBAPP_URL:
            kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
                text=GENDER_TX["open"][lang], web_app=WebAppInfo(url=f"{WEBAPP_URL}/?lang={lang}&g={g}"),
                style="danger" if g == "f" else "primary")]])
        try:
            await c.message.answer(GENDER_TX["ok_" + g][lang], reply_markup=kb,
                                   message_effect_id=EFFECT_HEART if g == "f" else EFFECT_FIRE)
        except Exception:
            await c.message.answer(GENDER_TX["ok_" + g][lang], reply_markup=kb)
    if first == "1":
        await send_welcome(c.message, c.from_user, lang)


# ------------------------------------------------------------------ 🧭 yo'nalish (fan) → 🎨 AI dizayn tavsiyasi
FIELDS = {
    "aniq": ({"uz": "🔬 Aniq va tabiiy fanlar", "ru": "🔬 Точные и естественные науки", "en": "🔬 STEM & natural sciences"},
             "informatika", ["art_soft3d", "circuit", "hexglow", "lowpoly", "rings", "hex", "dots", "synth", "constel", "geogold"]),
    "ijt": ({"uz": "📜 Tarix va ijtimoiy fanlar", "ru": "📜 История и общественные науки", "en": "📜 History & social sciences"},
            "tarix", ["art_epic", "art_crimson", "goldframe", "deco", "marble", "paper", "arcs", "mandala", "velvet", "silk"]),
    "til": ({"uz": "📚 Til, adabiyot, pedagogika", "ru": "📚 Языки, литература, педагогика", "en": "📚 Languages, literature, pedagogy"},
            "adabiyot", ["art_crimson", "art_soft3d", "leaves", "paper", "waves", "silk", "blobs", "circles", "marble"]),
    "boshqa": ({"uz": "🎨 San'at, sport va boshqa", "ru": "🎨 Искусство, спорт и другое", "en": "🎨 Arts, sports & other"},
               "sanat", ["art_epic", "art_soft3d", "aurora", "bokeh", "neon", "mesh", "glass", "nebula", "tri", "beams"]),
}
DESIGN_TX = {
    "field": {"uz": "🧭 <b>Qaysi yo'nalish bo'yicha?</b>\nShunga qarab dizaynni o'zim tanlab beraman ✨",
              "ru": "🧭 <b>Какое направление?</b>\nПо нему я сам подберу дизайн ✨",
              "en": "🧭 <b>Which field?</b>\nI'll pick a matching design for you ✨"},
    "wait": {"uz": "🎨 Sizga mos dizayn tanlanyapti…", "ru": "🎨 Подбираю дизайн для вас…", "en": "🎨 Picking a design for you…"},
    "rec": {"uz": "🎨 <b>Sizga shu dizaynni tavsiya qilaman</b>\n<i>{name}</i>\n\nYoqdimi? Shu dizaynda qilaylikmi?",
            "ru": "🎨 <b>Рекомендую вам этот дизайн</b>\n<i>{name}</i>\n\nНравится? Делаем в нём?",
            "en": "🎨 <b>I recommend this design</b>\n<i>{name}</i>\n\nLike it? Shall we use it?"},
    "yes": {"uz": "✅ Ha, shuni qilaylik", "ru": "✅ Да, делаем", "en": "✅ Yes, let's go"},
    "next": {"uz": "🔄 Boshqasini ko'rsat", "ru": "🔄 Показать другой", "en": "🔄 Show another"},
    "no": {"uz": "❌ Yo'q, o'zim tanlayman", "ru": "❌ Нет, выберу сам", "en": "❌ No, I'll choose"},
    "cls": {"uz": "📄 Oddiy PowerPoint uslubi", "ru": "📄 Простой стиль PowerPoint", "en": "📄 Simple PowerPoint style"},
    "great": {"uz": "🎉 <b>Ajoyib tanlov!</b> Slaydlaringiz shu dizaynda tayyorlanadi ✨",
              "ru": "🎉 <b>Отличный выбор!</b> Слайды будут в этом дизайне ✨",
              "en": "🎉 <b>Great choice!</b> Your slides will use this design ✨"},
    "subj": {"uz": "🎯 Fanga mos dizayn — {s}", "ru": "🎯 Дизайн под предмет — {s}", "en": "🎯 Subject design — {s}"},
}


def field_kb(lang: str):
    return ikb([[(v[0][lang], f"fld:{k}", "primary")] for k, v in FIELDS.items()])


def design_candidates(field: str, pkg: str, topic: str, uid: int) -> list:
    """1) fanga mos dizayn (mavzudan aniqlanadi), 2–5) yo'nalishga mos motivli shablonlar (paketga ochiqlaridan)."""
    import random as _r
    fallback, motifs = FIELDS.get(field, FIELDS["boshqa"])[1:]
    subj = AG.SD.detect(topic) or fallback
    arts = AG.AD.FIELD_ART.get(field, AG.AD.ORDER[:2])
    # 🖼 rasmli art dizayn (videodagidek) — birinchi tavsiya, keyin fanga mos, keyin ikkinchi art
    out = [("a", arts[0]), ("s", subj), ("a", arts[1])] if pkg in ("start", "pro", "premium") else [("s", subj)]
    if pkg == "start":  # Start — avval oddiy, sodda PowerPoint uslubi (ustozlar shuni so'rayapti)
        out = [("k", 1), ("k", 0), ("k", 5)] + out
    allowed = tpl_allowed(pkg)
    extra = getattr(AG, "THEME_MOTIF", {})
    own = [n for n in allowed if extra.get(n) in motifs and TPL_TIER.get(n) == pkg]
    rest = [n for n in allowed if extra.get(n) in motifs and n not in own]
    rnd = _r.Random(uid + len(topic))
    rnd.shuffle(own); rnd.shuffle(rest)
    out += [("t", n) for n in (own + rest)[:5]]
    return out


def design_label(cand, lang: str) -> str:
    kind, v = cand
    if kind == "k":
        return AG.CD.label(v, lang)
    if kind == "a":
        return AG.AD.label(v, lang)
    if kind == "s":
        return DESIGN_TX["subj"][lang].format(s=AG.SD.NAMES.get(v, v))
    return tpl_label(v, lang)


async def show_design(m: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    cands, i = data.get("rec") or [], data.get("rec_i", 0)
    cand = cands[i % len(cands)]
    label = design_label(cand, lang)

    class _R(dict):
        def keys(self):
            return super().keys()
    o = _R(id=0, package=tpl_pkg(m.chat.id, data.get("pkg") or ""), topic=data.get("topic") or "", details="", service=data.get("svc"),
           audience=data.get("aud"), turtle="", qty=1, user_id=m.chat.id,
           brief=json.dumps([["style", label]], ensure_ascii=False))
    photo = None
    if cand[0] == "a":  # art dizayn — namunaga mavzuga yaqin haqiqiy foto (8 soniyadan oshmasin)
        fld = data.get("field") or "boshqa"
        subj = AG.SD.detect(data.get("topic") or "") or FIELDS.get(fld, FIELDS["boshqa"])[1]
        try:
            photo = await asyncio.wait_for(AG.wiki_image(AG.AD.SUBJ_QUERY.get(subj, "landscape"),
                                                         prefer_png=AG.AD.STYLES[cand[1]]["png"]), 8)
        except Exception:
            photo = None
    try:
        img = await asyncio.to_thread(AG.cover_preview, o, lang, photo)
    except Exception as e:
        logging.warning("dizayn tavsiyasi: %s", e)
        return await start_brief(m, state, lang)
    rows = [[(DESIGN_TX["yes"][lang], "rec:yes", "success")], [(DESIGN_TX["next"][lang], "rec:next", "primary")]]
    if cand[0] != "k":  # 📄 sodda, qo'lda qilingandek klassik uslub
        rows.append([(DESIGN_TX["cls"][lang], "rec:cls", "primary")])
    rows.append([(DESIGN_TX["no"][lang], "rec:no", None)])
    kb = ikb(rows)
    await m.answer_photo(BufferedInputFile(img, "dizayn.jpg"), caption=DESIGN_TX["rec"][lang].format(name=html.escape(label)),
                         reply_markup=kb)


@router.callback_query(Order.field, F.data.startswith("fld:"))
async def field_pick(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    f = c.data.split(":")[1]
    await c.answer()
    await state.update_data(field=f)
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    data = await state.get_data()
    await ask_topic(c.message, state, data.get("topic_header") or "", lang)


@router.callback_query(Order.design, F.data.startswith("rec:"))
async def design_answer(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    act = c.data.split(":")[1]
    data = await state.get_data()
    await c.answer()
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    if act == "next":
        await state.update_data(rec_i=data.get("rec_i", 0) + 1)
        return await show_design(c.message, state, lang)
    if act == "cls":  # klassik PowerPoint — 6 xil rang, «Boshqasini ko'rsat» bilan aylanadi
        await state.update_data(rec=[["k", i] for i in range(len(AG.CD.SCHEMES))], rec_i=0)
        return await show_design(c.message, state, lang)
    if act == "yes":
        cands = data.get("rec") or []
        cand = cands[data.get("rec_i", 0) % len(cands)]
        await state.update_data(preset_brief=[["style", design_label(cand, lang)]])
        try:
            await c.message.answer(DESIGN_TX["great"][lang], message_effect_id=EFFECT_PARTY)
        except Exception:
            await c.message.answer(DESIGN_TX["great"][lang])
    await start_brief(c.message, state, lang)

@router.callback_query(F.data.startswith("pkg:"))
async def choose_pkg(c: CallbackQuery, state: FSMContext):
    _, aud, svc, pkg = c.data.split(":")
    lang = L(c.from_user.id)
    price = CATALOG[aud]["services"][svc]["packages"][pkg][1]
    name, desc = pkg_tr(aud, svc, pkg, lang)
    await state.update_data(aud=aud, svc=svc, pkg=pkg, base_price=price, uid=c.from_user.id)
    header = tr(lang, "picked", name=name, price=money(price, lang), desc=desc)
    await c.answer()
    if SVC_GROUP.get(svc) == "slides" and pkg in ("start", "pro", "premium"):
        await state.update_data(topic_header=header)
        await state.set_state(Order.field)
        return await c.message.answer(header + "\n\n" + DESIGN_TX["field"][lang], reply_markup=field_kb(lang))
    await ask_topic(c.message, state, header, lang)


TSUG_TX = {
    "btn": {"uz": "💡 Mavzu tanlay olmayapman — taklif qiling", "ru": "💡 Не могу выбрать тему — предложите", "en": "💡 Can't pick a topic — suggest one"},
    "ask": {"uz": "🎓 <b>Mavzu tanlashda yordam beraman!</b>\n\nQaysi <b>fan</b> bo'yicha va qaysi <b>kurs/sinf</b>? Xohlasangiz, qiziqishingizni ham yozing.\n"
                  "Masalan: «Jismoniy tarbiya, 2-kurs, bolalar bilan ishlash»",
            "ru": "🎓 <b>Помогу выбрать тему!</b>\n\nПо какому <b>предмету</b> и какой <b>курс/класс</b>? Можно добавить, что вам интересно.\n"
                  "Например: «Физкультура, 2 курс, работа с детьми»",
            "en": "🎓 <b>I'll help you pick a topic!</b>\n\nWhich <b>subject</b> and which <b>year/grade</b>? You can add your interests too.\n"
                  "E.g. «Physical education, 2nd year, working with children»"},
    "wait": {"uz": "⏳ Mavzular tayyorlanmoqda…", "ru": "⏳ Подбираю темы…", "en": "⏳ Picking topics…"},
    "list": {"uz": "🎓 <b>Sizga mos mavzular:</b>\n\n{items}\n\nRaqamini tanlang yoki o'z mavzuingizni yozing 👇",
             "ru": "🎓 <b>Подходящие темы:</b>\n\n{items}\n\nВыберите номер или напишите свою тему 👇",
             "en": "🎓 <b>Topics for you:</b>\n\n{items}\n\nPick a number or type your own topic 👇"},
    "more": {"uz": "🔄 Boshqa mavzular", "ru": "🔄 Другие темы", "en": "🔄 Other topics"},
    "fail": {"uz": "Hozir mavzu taklif qila olmadim 😔 Iltimos, mavzuni o'zingiz yozing.",
             "ru": "Сейчас не получилось подобрать темы 😔 Пожалуйста, напишите тему сами.",
             "en": "Couldn't suggest topics right now 😔 Please type your topic."},
}
TSUG_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["topics"],
               "properties": {"topics": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                                    "required": ["title", "why"],
                                                                    "properties": {"title": {"type": "string"}, "why": {"type": "string"}}}}}}


def tsug_enabled() -> bool:
    return agent_on("topic") and bool(AG.API_KEY)


async def ask_topic(m: Message, state: FSMContext, header: str, lang: str = DEFAULT_LANG):
    await state.set_state(Order.topic)
    await state.update_data(tsug=0)
    gt = (await state.get_data()).get("gtopic")
    if gt:  # 👥 guruhda yozilgan mavzu — bitta bosishda yuboriladi
        await m.answer(tr(lang, "topic_ask", header=header) + f"\n\n👇 <b>{html.escape(gt)}</b>",
                       reply_markup=ReplyKeyboardMarkup(keyboard=[[KeyboardButton(text=gt[:120])]], resize_keyboard=True,
                                                        one_time_keyboard=True))
        return
    kb = ikb([[(TSUG_TX["btn"].get(lang) or TSUG_TX["btn"]["uz"], "tsug", None)]]) if tsug_enabled() else None
    await m.answer(tr(lang, "topic_ask", header=header), reply_markup=kb)


@router.callback_query(Order.topic, F.data == "tsug")
async def tsug_start(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await c.answer()
    await state.update_data(tsug=1)
    await c.message.answer(TSUG_TX["ask"].get(lang) or TSUG_TX["ask"]["uz"])


async def tsug_suggest(m: Message, state: FSMContext, lang: str, subject: str):
    data = await state.get_data()
    svc = data.get("svc", "")
    name = svc_tr(data.get("aud", "s"), svc, "uz")[0] if svc else "ish"
    seen = data.get("tsug_seen") or []
    wait = await m.answer(TSUG_TX["wait"].get(lang) or TSUG_TX["wait"]["uz"])
    lang_name = {"uz": "o'zbek (lotin)", "ru": "rus", "en": "ingliz"}.get(lang, "o'zbek (lotin)")
    raw = await agent_ask(
        "Sen O'zbekiston OTM va maktablari uchun ilmiy-amaliy mavzular taklif qiluvchi tajribali o'qituvchisan. Faqat JSON qaytar.",
        f"Ish turi: {name}. Mijoz yozdi: «{subject[:300]}».\n"
        f"5 ta aniq, dolzarb, yozishga qulay mavzu taklif qil ({lang_name} tilida). Har biri ≤ 80 belgi.\n"
        f"\"why\" — nega yaxshi tanlov ekanini 1 qisqa gapda (≤ 90 belgi) ayt.\n"
        + (f"Bular avval taklif qilingan, takrorlama: {'; '.join(seen[-15:])}\n" if seen else ""),
        max_tokens=900, schema=TSUG_SCHEMA)
    try:
        await wait.delete()
    except Exception:
        pass
    try:
        topics = [t for t in json.loads(raw).get("topics", []) if t.get("title")][:5]
    except Exception:
        topics = []
    if not topics:
        await state.update_data(tsug=0)
        await m.answer(TSUG_TX["fail"].get(lang) or TSUG_TX["fail"]["uz"])
        return
    titles = [t["title"].strip()[:120] for t in topics]
    await state.update_data(tsug=2, tsug_list=titles, tsug_subject=subject, tsug_seen=seen + titles)
    items = "\n\n".join(f"<b>{i + 1}. {html.escape(t['title'])}</b>\n<i>{html.escape(t['why'])}</i>" for i, t in enumerate(topics))
    rows = [[(str(i + 1), f"tpick:{i}", "primary") for i in range(len(titles))],
            [(TSUG_TX["more"].get(lang) or TSUG_TX["more"]["uz"], "tmore", None)]]
    await m.answer((TSUG_TX["list"].get(lang) or TSUG_TX["list"]["uz"]).format(items=items), reply_markup=ikb(rows))


@router.callback_query(Order.topic, F.data == "tmore")
async def tsug_more(c: CallbackQuery, state: FSMContext):
    await c.answer()
    data = await state.get_data()
    await tsug_suggest(c.message, state, L(c.from_user.id), data.get("tsug_subject", ""))


@router.callback_query(Order.topic, F.data.startswith("tpick:"))
async def tsug_pick(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    data = await state.get_data()
    lst = data.get("tsug_list") or []
    i = int(c.data.split(":")[1])
    await c.answer()
    if i >= len(lst):
        return
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    await c.message.answer(f"✅ <b>{html.escape(lst[i])}</b>")
    await state.update_data(topic=lst[i], tsug=0)
    await after_topic(c.message, state, lang, lst[i], c.from_user.id)


@router.message(Order.topic, F.text)
async def got_topic(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    if (await state.get_data()).get("tsug") == 1 and not m.text.startswith("/"):
        await tsug_suggest(m, state, lang, m.text.strip())
        return
    if len(m.text) > 300:
        await m.answer(tr(lang, "topic_long"))
        return
    await state.update_data(topic=m.text.strip())
    await after_topic(m, state, lang, m.text.strip(), m.from_user.id)


async def after_topic(m: Message, state: FSMContext, lang: str, topic: str, uid: int):
    """Mavzudan keyin: yo'nalish tanlangan slaydlarda — 🎨 AI dizayn tavsiyasi, aks holda so'rovnoma."""
    data = await state.get_data()
    if data.get("field") and data.get("pkg") in ("start", "pro", "premium") and not data.get("preset_brief"):
        await state.update_data(rec=design_candidates(data["field"], tpl_pkg(uid, data["pkg"]), topic, uid), rec_i=0)
        await state.set_state(Order.design)
        await m.answer(DESIGN_TX["wait"][lang])
        return await show_design(m, state, lang)
    await start_brief(m, state, lang)


@router.message(Order.details, F.text)
async def got_details(m: Message, state: FSMContext):
    await state.update_data(details=m.text.strip()[:1000])
    await ask_files(m, state, L(m.from_user.id))


@router.callback_query(Order.details, F.data == "skip")
async def skip_details(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await ask_files(c.message, state, L(c.from_user.id))


# ------------------------------------------------------------------ batafsil so'rovnoma
def btr(lang: str, key: str, **kw) -> str:
    return (BRIEF_TX[key].get(lang) or BRIEF_TX[key]["uz"]).format(e=E, **kw)


def brief_label(key: str, lang: str = "uz") -> str:
    return BRIEF_LABEL_TR.get(lang, {}).get(key) or BRIEF_LABEL[key]


TIER_BTN = {"start": "⭐ Start", "pro": "💜 Pro", "premium": "👑 Premium"}


def brief_kb(lang: str, key: str, pkg: str = "", can_back: bool = False, page: str = "", prof: str = ""):
    opts = BRIEF_Q[key].get("opts", {}).get(lang, [])
    if prof and key in ("title", "who"):
        kb = brief_kb(lang, key, pkg, can_back, page)
        kb.inline_keyboard.insert(0, [ibtn("👤 " + prof[:48] + ("…" if len(prof) > 48 else ""), "bq:prof", "success")])
        return kb
    if key == "style" and pkg == "oddiy":  # 📝 Oddiy paket — shablon emas, rang tanlanadi
        btns = [(PD.label(k, lang), f"bq:c:{k}", None) for k in PD.ORDER]
        rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    elif key in ("style", "cover"):  # 150 ta shablon — paketga ochiq darajalar, har sahifada 50 ta (Telegram ≤100 tugma)
        tiers = tpl_tiers(pkg)
        page = page if page in tiers else tiers[-1]
        btns = [(f"№{n}", f"bq:o:{n - 1}", "primary") for n in tpl_tier_list(page)]
        rows = [btns[i:i + 5] for i in range(0, len(btns), 5)]
        if len(tiers) > 1:
            rows.insert(0, [(("• " if t == page else "") + TIER_BTN[t], f"bq:tp:{t}", "success" if t == page else None)
                            for t in tiers])
        rows.append([(opts[-1], f"bq:o:{len(opts) - 1}", None)])
    else:
        btns = [(o, f"bq:o:{i}", "primary") for i, o in enumerate(opts)]
        rows = [btns[i:i + 2] for i in range(0, len(btns), 2)]
    last = [(btr(lang, "finish"), "bq:done", "success")]
    if key not in BRIEF_REQUIRED:
        last.insert(0, (btr(lang, "skip"), "bq:skip", None))
    rows.append(last)
    if can_back:
        rows.append([(btr(lang, "back"), "bq:back", None)])
    return ikb(rows)


def progress_bar(done: int, total: int, width: int = 10) -> str:
    full = round(width * done / total) if total else width
    return "▰" * full + "▱" * (width - full)


async def close_question(bot: Bot, chat_id: int, msg_id):
    """Javob berilgan savoldan tugmalarni olib tashlaydi — eski tugmalar bosilmaydi, chat toza turadi."""
    if not msg_id:
        return
    try:
        await bot.edit_message_reply_markup(chat_id=chat_id, message_id=msg_id, reply_markup=None)
    except Exception:
        pass


async def start_brief(m: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    qs = list(BRIEF_GROUPS[SVC_GROUP.get(data.get("svc"), "other")])
    if data.get("details") and "extra" in qs:  # Mini ilovada qo'shimcha yozilgan
        qs.remove("extra")
    preset = data.get("preset_brief", [])  # Mini ilovada tanlangan shablon
    qs = [q for q in qs if q not in {k for k, _ in preset}]
    await state.update_data(bq=qs, bi=0, brief=list(preset), preset_brief=[])
    await state.set_state(Brief.q)
    await m.answer(btr(lang, "intro"))
    await ask_brief(m, state, lang)


async def ask_brief(m: Message, state: FSMContext, lang: str):
    data = await state.get_data()
    qs, i = data["bq"], data["bi"]
    if i >= len(qs):
        await m.answer(btr(lang, "done"))
        await ask_files(m, state, lang)
        return
    q = BRIEF_Q[qs[i]]
    pkg = data.get("pkg") or ""
    if qs[i] in ("style", "cover"):
        pkg = tpl_pkg(m.chat.id, pkg)
    extra = ""
    if qs[i] == "style" and pkg == "oddiy":
        head = f"<b>{btr(lang, 'step', i=i + 1, n=len(qs))}</b>  {progress_bar(i, len(qs))}"
        cap = {"ru": "🎨 <b>Выберите цвет оформления</b> — простой стиль, как будто сделано вручную в PowerPoint:",
               "en": "🎨 <b>Choose a colour</b> — simple style, looks hand-made in PowerPoint:"}.get(
            lang, "🎨 <b>Slayd rangini tanlang</b> — oddiy uslub, xuddi PowerPoint'da o'zingiz qilgandek:")
        try:
            await m.answer_photo(BufferedInputFile(await asyncio.to_thread(PD.palette_sheet, lang), "ranglar.jpg"))
        except Exception as e:
            logging.warning("rang albomi: %s", e)
        msg = await m.answer(f"{head}\n\n{cap}", reply_markup=brief_kb(lang, qs[i], pkg, can_back=i > 0))
        await state.update_data(bq_msg=msg.message_id)
        return
    if qs[i] in ("style", "cover"):
        await send_tpl_album(m, "s" if qs[i] == "style" else "c", lang, "album_" + qs[i], pkg)
        mx = len(tpl_allowed(pkg))
        if mx < len(TPL):
            extra = "\n\n" + ttx(lang, "locked").format(a=len(TPL) - mx)
        top = tpl_top(pkg)
        if len(top) >= 3:
            extra += "\n\n" + {"ru": "⭐ <b>Популярные:</b> ", "en": "⭐ <b>Most picked:</b> "}.get(lang, "⭐ <b>Eng ko'p tanlanganlar:</b> ") + \
                " · ".join(f"№{k}" for k in top)
    head = f"<b>{btr(lang, 'step', i=i + 1, n=len(qs))}</b>  {progress_bar(i, len(qs))}"
    msg = await m.answer(f"{head}\n\n{q.get(lang) or q['uz']}{extra}",
                         reply_markup=brief_kb(lang, qs[i], pkg, can_back=i > 0, prof=get_setting(f"prof_{m.chat.id}") or ""))
    await state.update_data(bq_msg=msg.message_id)


async def brief_next(m: Message, state: FSMContext, lang: str, answer: str | None, finish: bool = False):
    data = await state.get_data()
    qs, i, brief = data["bq"], data["bi"], data.get("brief", [])
    await close_question(m.bot, m.chat.id, data.get("bq_msg"))
    if i < len(qs) and answer:
        brief.append([qs[i], answer.strip()])
    await state.update_data(brief=brief, bi=len(qs) if finish else i + 1)
    await ask_brief(m, state, lang)


MENU_TEXTS = set().union(*(btn_texts(k) for k in ("app", "order", "prices", "samples", "bonus", "orders",
                                                    "contact", "lang", "info", "channel", "shop", "sub")))


@router.message(Brief.q, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def brief_text_answer(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    if len(m.text) > 500:
        await m.answer(btr(lang, "too_long"))
        return
    d = await state.get_data()
    if d.get("bi", 0) < len(d.get("bq", [])) and d["bq"][d["bi"]] in ("title", "who") and not get_setting(f"prof_{m.from_user.id}"):
        set_setting(f"prof_{m.from_user.id}", m.text.strip()[:300])  # 👤 keyingi safar bir bosishda
        await m.answer(_tt(PROF_TX["saved"], lang))
    await brief_next(m, state, lang, m.text)


@router.callback_query(Brief.q, F.data.startswith("bq:"))
async def brief_button(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await c.answer()
    parts = c.data.split(":")
    data = await state.get_data()
    qs, i = data["bq"], data["bi"]
    if parts[1] == "tp" and i < len(qs):  # shablon sahifasi (Start / Pro / Premium)
        try:
            await c.message.edit_reply_markup(reply_markup=brief_kb(lang, qs[i], tpl_pkg(c.from_user.id, data.get("pkg") or ""), can_back=i > 0,
                                                                    page=parts[2]))
        except Exception:
            pass
        return
    if parts[1] == "prof" and i < len(qs):
        await brief_next(c.message, state, lang, get_setting(f"prof_{c.from_user.id}") or None)
        return
    if parts[1] == "c" and i < len(qs) and parts[2] in PD.PALETTES:
        await brief_next(c.message, state, lang, "Rang: " + PD.label(parts[2], "uz").split(" ", 1)[1])
    elif parts[1] == "o" and i < len(qs):
        opts = BRIEF_Q[qs[i]].get("opts", {}).get(lang, [])
        idx = int(parts[2])
        if qs[i] in ("style", "cover") and idx < len(TPL) and idx + 1 not in tpl_allowed(tpl_pkg(c.from_user.id, data.get("pkg") or "")):
            return
        await brief_next(c.message, state, lang, opts[idx] if idx < len(opts) else None)
    elif parts[1] == "back":
        if i <= 0:
            return
        prev = qs[i - 1]
        brief = data.get("brief", [])
        for j in range(len(brief) - 1, -1, -1):  # oldingi savolga berilgan javobni o'chiramiz
            if brief[j][0] == prev:
                del brief[j]
                break
        await close_question(c.bot, c.message.chat.id, data.get("bq_msg"))
        await state.update_data(brief=brief, bi=i - 1)
        await ask_brief(c.message, state, lang)
    elif parts[1] == "skip":
        if i < len(qs) and qs[i] in BRIEF_REQUIRED:
            await c.message.answer(BRIEF_REQ_TX.get(lang) or BRIEF_REQ_TX["uz"])
            return
        await brief_next(c.message, state, lang, None)
    else:  # done — qolgan majburiy savollar baribir so'raladi
        rest = [k for k in qs[i:] if k in BRIEF_REQUIRED]
        if rest:
            await state.update_data(bq=qs[:i] + rest, bi=i)
            if qs[i] not in BRIEF_REQUIRED:
                await ask_brief(c.message, state, lang)
            else:
                await c.message.answer(BRIEF_REQ_TX.get(lang) or BRIEF_REQ_TX["uz"])
            return
        await brief_next(c.message, state, lang, None, finish=True)


def brief_lines(brief, lang: str) -> list:
    return [f"• {brief_label(k, lang)}: {html.escape(v[:150])}" for k, v in brief]


def tz_text(o) -> str:
    """Admin uchun texnik topshiriq — oddiy matn, nusxa olib yuborish uchun."""
    try:
        brief = json.loads(o["brief"] or "[]")
    except (TypeError, json.JSONDecodeError):
        brief = []
    flist = json.loads(o["files"] or "[]")
    files = len(flist)
    ph, dc = file_counts(flist)
    notes = [f"  {i}) " + (ROLE_ADMIN.get(f.get("role"), "") + " ").lstrip() + f.get("cap", "")
             for i, f in enumerate(flist, 1) if f.get("cap") or f.get("role")]
    tk = o["turtle"] if "turtle" in o.keys() else ""
    lines = [f"Buyurtma #{o['id']}: {service_label(o)}" + (f" — {o['qty']} ta ish" if o["qty"] and o["qty"] > 1 else ""),
             f"Kim uchun: {'Talabalar' if o['audience'] == 's' else 'Ustozlar'}",
             f"Mavzu: {o['topic']}"]
    if o["details"]:
        lines.append(f"Qo'shimcha: {o['details']}")
    lines += [f"{brief_label(k)}: {v}" for k, v in brief]
    if tk:
        lines.append("🐢 Toshbaqa o'qituvchi: HA" + (" (paketga kiradi)" if tk == "in" else f" (+{money(TURTLE_ADDON)})"))
    lines += [f"Muddat turi: {DEADLINES.get(o['deadline'], o['deadline'])}",
              f"Mijoz tili: {LANGS.get(L(o['user_id']), '')}",
              f"Mijoz rasmlari/fayllari: {files} ta" + (f" (rasm: {ph}, hujjat: {dc}) — yuqorida yuborildi" if files else "")]
    if notes:
        lines += ["Fayllar / izohlar:"] + notes
    return "\n".join(lines)


async def send_tz(bot: Bot, o):
    await notify_admins(bot, f"📋 <b>TEXNIK TOPSHIRIQ #{o['id']}</b> — bosib nusxa oling:\n"
                             f"<pre>{html.escape(tz_text(o))[:3800]}</pre>")


@router.message(Command("tz"))
async def tz_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip().lstrip("#")
    o = get_order(int(arg)) if arg.isdigit() else None
    if not o:
        await m.answer("Ishlatish: <code>/tz 12</code> — buyurtma raqami")
        return
    await m.answer(f"📋 <b>TEXNIK TOPSHIRIQ #{o['id']}</b>\n<pre>{html.escape(tz_text(o))[:3800]}</pre>")


def ttx(lang: str, key: str) -> str:
    return TPL_TX[key].get(lang) or TPL_TX[key]["uz"]


def tpl_sheets(kind: str, pkg: str = "") -> list:
    """Shablon varaqlari: slayd — paket darajasigacha (start/pro/premium), muqova — 3 ta varaq."""
    tiers = tpl_tiers(pkg)
    if kind == "c":
        idx = {"start": (1, 2), "pro": (3, 4), "premium": (5, 6)}
        names = [f"tpl_csheet{i}.jpg" for t in tiers for i in idx[t]]
    else:
        names = [f"tpl_sheet_{t}{i}.jpg" for t in tiers for i in (1, 2)]
    return [str(SAMPLES / x) for x in names]


async def send_tpl_album(m: Message, kind: str, lang: str, title_key: str, pkg: str = ""):
    """Shablon varaqlarini albom qilib yuboradi (file_id keshlanadi)."""
    paths = tpl_sheets(kind, pkg)
    if not all(os.path.exists(x) for x in paths):
        return
    media = [InputMediaPhoto(media=PHOTO_CACHE.get(x) or FSInputFile(x),
                             caption=ttx(lang, title_key) if i == 0 else None) for i, x in enumerate(paths)]
    try:
        msgs = await m.answer_media_group(media)
        for x, mm in zip(paths, msgs):
            remember_photo(x, mm)
    except Exception as e:
        logging.warning("Shablon albomi yuborilmadi: %s", e)


@router.message(Command("shablon", "templates"))
async def templates_cmd(m: Message):
    lang = L(m.from_user.id)
    await m.answer(ttx(lang, "gallery") + "\n\n" + ttx(lang, "tiers"))
    await send_tpl_album(m, "s", lang, "album_style")
    await send_tpl_album(m, "c", lang, "album_cover")


@router.callback_query(F.data == "tpl:gallery")
async def templates_cb(c: CallbackQuery):
    await c.answer()
    lang = L(c.from_user.id)
    await c.message.answer(ttx(lang, "gallery") + "\n\n" + ttx(lang, "tiers"))
    await send_tpl_album(c.message, "s", lang, "album_style")
    await send_tpl_album(c.message, "c", lang, "album_cover")


async def ask_files(m: Message, state: FSMContext, lang: str = DEFAULT_LANG):
    await state.set_state(Order.files)
    pre = _PRE_FILES.pop(m.chat.id, [])  # 📸 buyurtmadan oldin yuborilgan rasm/fayl — manba sifatida
    await state.update_data(files=pre)
    if pre:
        await m.answer(TOOL_TX["pre_added"][lang].format(n=len(pre)))
    await m.answer(tr(lang, "files_ask", mx=MAX_FILES), reply_markup=ikb([[(b(lang, "files_done"), "files_done", "success")]]))


CHECK_TX = {"uz": "🔎 <b>Tekshirib oling:</b> mavzu, ism-familiya, raqamlar va rasmlar to'g'rimi? Xato bo'lsa — «Orqaga» bosib tuzating. "
                  "Hammasi to'g'ri bo'lsa — tasdiqlang ✅",
            "ru": "🔎 <b>Проверьте:</b> тема, ФИО, цифры и фото верны? Если есть ошибка — нажмите «Назад» и исправьте. Всё верно — подтвердите ✅",
            "en": "🔎 <b>Please check:</b> topic, name, numbers and photos — all correct? If not, tap «Back» and fix it. All good — confirm ✅"}

QWARN_TX = {"uz": "⚠️ <b>Rasm sifati past</b> — slaydda xira chiqishi mumkin. Aslini <b>📎 → Fayl</b> qilib qayta yuboring:",
            "ru": "⚠️ <b>Низкое качество фото</b> — на слайде может быть размыто. Отправьте оригинал через <b>📎 → Файл</b>:",
            "en": "⚠️ <b>Low photo quality</b> — it may look blurry on a slide. Re-send the original via <b>📎 → File</b>:"}


def photo_warning(m: Message) -> str:
    """Telegram siqgan rasm o'lchamiga qarab ogohlantirish (fayl qilib yuborilsa — sifat to'liq)."""
    if m.photo:
        p = m.photo[-1]
        side = max(p.width, p.height)
        if side < 700:
            return f"juda kichik ({p.width}×{p.height})"
        if min(p.width, p.height) < 420:
            return "juda tor/kichik"
        if p.file_size and p.file_size < 45_000 and side < 1100:
            return "sifati past (siqilgan)"
    elif m.document and (m.document.mime_type or "").startswith("image/"):
        if m.document.file_size and m.document.file_size < 40_000:
            return "fayl juda kichik — xira bo'lishi mumkin"
    return ""


MAX_FILES = 30
_FILE_LOCKS: dict = {}
_ALBUM_ACK: set = set()


def file_counts(files) -> tuple:
    ph = sum(1 for f in files if f["type"] == "photo" or f.get("img"))
    return ph, len(files) - ph


ROLE_LBL = {"src": {"uz": "📚 Kitob / manba", "ru": "📚 Книга / источник", "en": "📚 Book / source"},
            "smp": {"uz": "🎨 Namuna", "ru": "🎨 Образец", "en": "🎨 Sample"},
            "task": {"uz": "📋 Topshiriq sharti", "ru": "📋 Условие задания", "en": "📋 Task conditions"},
            "img": {"uz": "🖼 Ishga qo'yilsin", "ru": "🖼 Вставить в работу", "en": "🖼 Put into the work"}}
ROLE_ADMIN = {"src": "📚 MANBA (shundan yozilsin)", "smp": "🎨 NAMUNA (shunga o'xshatilsin)", "task": "📋 TOPSHIRIQ SHARTI"}
ROLE_ASK = {"uz": "❓ <b>«{name}»</b> — bu fayl nima uchun?\n\n"
                  "📚 <b>Kitob / manba</b> — ish shu kitobdagi ma'lumotlar asosida yoziladi\n"
                  "🎨 <b>Namuna</b> — ish shu faylning tuzilishi va uslubiga o'xshatib qilinadi\n"
                  "📋 <b>Topshiriq sharti</b> — o'qituvchining talablari",
            "ru": "❓ <b>«{name}»</b> — для чего этот файл?\n\n"
                  "📚 <b>Книга / источник</b> — работа будет написана по материалу этой книги\n"
                  "🎨 <b>Образец</b> — работа будет сделана по структуре и стилю этого файла\n"
                  "📋 <b>Условие задания</b> — требования преподавателя",
            "en": "❓ <b>«{name}»</b> — what is this file for?\n\n"
                  "📚 <b>Book / source</b> — the work will be based on this book's material\n"
                  "🎨 <b>Sample</b> — the work will follow this file's structure and style\n"
                  "📋 <b>Task conditions</b> — the teacher's requirements"}
ROLE_OK = {"uz": "✅ «{name}» — {role}. Yana fayl yuboring yoki «✅ Tayyor».",
           "ru": "✅ «{name}» — {role}. Отправьте ещё или «✅ Готово».",
           "en": "✅ «{name}» — {role}. Send more or tap «✅ Done»."}
# ------------------------------------------------------------------ 👀 to'lovdan oldin ko'rish (titul + 2 ta yopiq slayd)
PV_TX = {"btn": {"uz": "👀 Oldindan ko'rish", "ru": "👀 Предпросмотр", "en": "👀 Preview"},
         "cap": {"uz": "👀 <b>Oldindan ko'rish</b> — titul sizning mavzu va dizayningizda. Ichki slaydlar to'lovdan keyin ochiladi 🔒",
                 "ru": "👀 <b>Предпросмотр</b> — титул с вашей темой и дизайном. Внутренние слайды откроются после оплаты 🔒",
                 "en": "👀 <b>Preview</b> — the cover with your topic and design. Inner slides unlock after payment 🔒"},
         "lock": {"uz": "To'lovdan keyin ochiladi", "ru": "Откроется после оплаты", "en": "Unlocks after payment"}}


def locked_slide(o, k: int, lang: str) -> bytes:
    """Ichki slayd namunasi: tanlangan dizayn foni + xiralashtirilgan matn + 🔒 qulf."""
    from PIL import Image as _Im, ImageDraw as _D, ImageFilter as _F
    art = AG.art_style(o)
    bg = None
    if art:
        bg = AG.AD.compose(art["fam"], "content" if k == 1 else "list", None, k + 3, art).convert("RGB")
    else:
        tn, _, _ = AG.deck_design(o)
        for nm in (f"bg_c{tn}.jpg", "bg_c1.jpg"):
            pth = Path(__file__).parent / nm
            if pth.exists():
                bg = _Im.open(pth).convert("RGB").resize((1920, 1080)); break
    if bg is None:
        bg = _Im.new("RGB", (1920, 1080), (40, 30, 60))
    lay = _Im.new("RGBA", bg.size, (0, 0, 0, 0))
    d = _D.Draw(lay)
    for i in range(6):  # matn o'rnida chiziqlar
        y = 260 + i * 110
        d.rounded_rectangle((180, y, 180 + (1100 if i % 3 else 700), y + 34), 17, fill=(255, 255, 255, 150))
    d.rounded_rectangle((180, 120, 1000, 190), 30, fill=(255, 255, 255, 190))
    lay = lay.filter(_F.GaussianBlur(10))
    out = _Im.alpha_composite(bg.convert("RGBA"), lay)
    d = _D.Draw(out)
    d.rounded_rectangle((660, 420, 1260, 660), 40, fill=(10, 10, 16, 200))
    f = AG.AD._font
    d.text((960, 500), "🔒", font=f(70, True), fill=(255, 255, 255), anchor="mm")
    d.text((960, 600), PV_TX["lock"].get(lang) or PV_TX["lock"]["uz"], font=f(40, True), fill=(255, 255, 255), anchor="mm")
    buf = io.BytesIO(); out.convert("RGB").resize((1280, 720)).save(buf, "JPEG", quality=82)
    return buf.getvalue()


@router.callback_query(F.data == "pv:show")
async def preview_show(c: CallbackQuery, state: FSMContext):
    from aiogram.types import InputMediaPhoto
    lang = L(c.from_user.id)
    data = await state.get_data()
    if not data.get("topic"):
        await c.answer()
        return
    await c.answer("⏳")

    class _R(dict):
        def keys(self):
            return super().keys()
    o = _R(id=0, package=tpl_pkg(c.from_user.id, data.get("pkg") or ""), topic=data.get("topic") or "", details="",
           service=data.get("svc"), audience=data.get("aud"), turtle="", qty=1, user_id=c.from_user.id,
           brief=json.dumps(data.get("brief", []) + (data.get("preset_brief") or []), ensure_ascii=False))
    try:
        imgs = [await asyncio.to_thread(AG.cover_preview, o, lang)] + \
               [await asyncio.to_thread(locked_slide, o, k, lang) for k in (1, 2)]
    except Exception as e:
        logging.warning("oldindan ko'rish: %s", e)
        return
    media = [InputMediaPhoto(media=BufferedInputFile(b_, f"p{i}.jpg"), caption=PV_TX["cap"][lang] if i == 0 else None)
             for i, b_ in enumerate(imgs)]
    await c.message.answer_media_group(media)


BIG_TX = {"uz": "⚠️ Fayl juda katta ({mb} MB). Telegram botlarga 20 MB gacha fayl beradi.\n"
                "Kitobning kerakli bobini alohida PDF qilib yoki sahifalarini rasmga olib yuboring.",
          "ru": "⚠️ Файл слишком большой ({mb} МБ). Telegram передаёт ботам файлы до 20 МБ.\n"
                "Отправьте нужную главу отдельным PDF или фото страниц.",
          "en": "⚠️ The file is too large ({mb} MB). Telegram lets bots receive files up to 20 MB.\n"
                "Send the needed chapter as a separate PDF or photos of the pages."}
TG_FILE_LIMIT = 20 * 1024 * 1024


def guess_role(text: str) -> str:
    """Izohdan fayl rolini taxmin qilamiz: «namuna», «shu kitobdan», «образец»…"""
    t = re.sub(r"[ʻʼ‘’`']", "", (text or "").lower())
    if re.search(r"namun|oxsha|uxsha|образ|пример|похож|sample|like this|template|shablon", t):
        return "smp"
    if re.search(r"kitob|manba|darslik|qollanma|китоб|книг|учебник|источник|book|source|textbook", t):
        return "src"
    if re.search(r"topshiriq|shart|talab|задани|услови|требован|task|requirement", t):
        return "task"
    return ""


def role_kb(mid: int, lang: str):
    return ikb([[(ROLE_LBL["src"][lang], f"frole:{mid}:src", "primary"), (ROLE_LBL["smp"][lang], f"frole:{mid}:smp", "primary")],
                [(ROLE_LBL["task"][lang], f"frole:{mid}:task", None)]])


@router.callback_query(F.data.startswith("frole:"))
async def file_role_cb(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    _, mid, role = c.data.split(":")
    data = await state.get_data()
    files = data.get("files", [])
    hit = next((f for f in files if str(f.get("mid")) == mid), None)
    if not hit:
        await c.answer("⏳", show_alert=False)
        return
    if role == "-":
        hit.pop("role", None)
    else:
        hit["role"] = role
    await state.update_data(files=files)
    await c.answer()
    name = hit.get("name") or ("rasm" if lang == "uz" else "photo")
    rl = ROLE_LBL["img" if role == "-" else role][lang]
    try:
        await c.message.edit_text((ROLE_OK.get(lang) or ROLE_OK["uz"]).format(name=html.escape(name), role=rl),
                                  reply_markup=ikb([[(b(lang, "ready"), "files_done", "success")]]))
    except Exception:
        pass


@router.message(Order.files, F.document | F.photo | F.video)
async def got_file(m: Message, state: FSMContext):
    """Mijoz rasmlarini yuboradi: bittadan yoki galereyadan albom qilib (bir nechta birdan)."""
    lang = L(m.from_user.id)
    lock = _FILE_LOCKS.setdefault(m.from_user.id, asyncio.Lock())
    async with lock:  # albomdagi rasmlar bir vaqtda keladi — yo'qolmasligi uchun navbat bilan
        data = await state.get_data()
        files = data.get("files", [])
        if len(files) >= MAX_FILES:
            if (m.media_group_id or m.message_id) not in _ALBUM_ACK:
                _ALBUM_ACK.add(m.media_group_id or m.message_id)
                await m.answer(tr(lang, "files_max", n=MAX_FILES),
                               reply_markup=ikb([[(b(lang, "ready"), "files_done", "success")]]))
            return
        if m.document and (m.document.file_size or 0) > TG_FILE_LIMIT:
            await m.answer((BIG_TX.get(lang) or BIG_TX["uz"]).format(mb=round(m.document.file_size / 1048576, 1)))
            return
        cap = (m.caption or "").strip()[:200]
        warn = photo_warning(m)
        if warn:
            ws = data.get("qwarn", [])
            ws.append(f"{len(files) + 1}-rasm: {warn}")
            await state.update_data(qwarn=ws)
        if m.photo:
            f = {"type": "photo", "id": m.photo[-1].file_id}
        elif m.video:
            f = {"type": "video", "id": m.video.file_id}
        else:
            mime = m.document.mime_type or ""
            f = {"type": "doc", "id": m.document.file_id, "name": (m.document.file_name or "")[:60]}
            if mime.startswith("image/"):
                f["img"] = 1
        if cap:
            f["cap"] = cap
            if guess_role(cap):
                f["role"] = guess_role(cap)
        f["mid"] = m.message_id
        files.append(f)
        files.sort(key=lambda x: x.get("mid", 0))  # albom tartibi saqlansin
        await state.update_data(files=files)
    if m.media_group_id:  # albom: bitta javob, hammasi kelgach
        if m.media_group_id in _ALBUM_ACK:
            return
        _ALBUM_ACK.add(m.media_group_id)
        await asyncio.sleep(1.5)
        _ALBUM_ACK.discard(m.media_group_id)
        files = (await state.get_data()).get("files", [])
    ph, dc = file_counts(files)
    ws = (await state.get_data()).get("qwarn", [])
    extra = ""
    if ws:
        await state.update_data(qwarn=[])
        extra = "\n\n" + (QWARN_TX.get(lang) or QWARN_TX["uz"]) + "\n• " + "\n• ".join(ws[:10])
    await m.answer(tr(lang, "files_got", n=len(files), ph=ph, dc=dc, mx=MAX_FILES) + extra,
                   reply_markup=ikb([[(b(lang, "ready"), "files_done", "success")]]))
    if m.document and not (m.document.mime_type or "").startswith("image/"):
        mine = next((f for f in files if f.get("mid") == m.message_id), None)
        if mine and not mine.get("role"):  # kitobmi, namunami — so'raymiz
            await m.answer((ROLE_ASK.get(lang) or ROLE_ASK["uz"]).format(name=html.escape(mine.get("name") or "fayl")),
                           reply_markup=role_kb(m.message_id, lang))
        elif mine:
            await m.answer((ROLE_OK.get(lang) or ROLE_OK["uz"]).format(name=html.escape(mine.get("name") or "fayl"),
                                                                       role=ROLE_LBL[mine["role"]][lang]))


@router.message(Order.files, F.text, ~F.text.startswith("/"), ~F.text.in_(MENU_TEXTS))
async def files_note(m: Message, state: FSMContext):
    """Rasmlar bosqichida matn yozsa — oxirgi rasmga izoh sifatida saqlaymiz."""
    lang = L(m.from_user.id)
    data = await state.get_data()
    files = data.get("files", [])
    if not files:
        await m.answer(tr(lang, "files_first"), reply_markup=ikb([[(b(lang, "files_done"), "files_done", "success")]]))
        return
    files[-1]["cap"] = ((files[-1].get("cap", "") + " " + m.text.strip()).strip())[:300]
    if guess_role(m.text) and not files[-1].get("role"):
        files[-1]["role"] = guess_role(m.text)
    await state.update_data(files=files)
    await m.answer(tr(lang, "files_note_ok", n=len(files)), reply_markup=ikb([[(b(lang, "ready"), "files_done", "success")]]))


@router.callback_query(Order.files, F.data == "files_done")
async def files_done(c: CallbackQuery, state: FSMContext):
    await c.answer()
    data = await state.get_data()
    if data.get("deadline"):  # Mini ilovadan kelgan — muddat tanlangan
        await show_confirm(c.message, state)
        return
    await state.set_state(Order.deadline)
    await c.message.answer(tr(L(c.from_user.id), "deadline_ask"), reply_markup=deadline_kb(L(c.from_user.id)))


@router.callback_query(Order.deadline, F.data.startswith("dl:"))
async def got_deadline(c: CallbackQuery, state: FSMContext):
    await state.update_data(deadline=c.data.split(":")[1])
    await show_confirm(c.message, state)
    await c.answer()


def extra_slides(data) -> tuple:
    """(ortiqcha slaydlar soni, paket chegarasi) — faqat slayd xizmatlari uchun."""
    lim = SLIDE_LIMIT.get(data.get("pkg") or "")
    if lim and data.get("aud") == "t" and data.get("pkg") == "start":
        lim = 15  # ustozlar Start'i: 12–15 slayd
    if not lim or SVC_GROUP.get(data.get("svc")) != "slides":
        return 0, lim
    v = dict((k, v) for k, v in (data.get("brief") or []) if isinstance(k, str)).get("slides", "")
    mt = re.search(r"\d+", str(v))
    n = min(int(mt.group()), SLIDE_MAX) if mt else 0
    return max(0, n - lim), lim


EXTRA_TX = {"uz": "🖼 Qo'shimcha slaydlar: {n} × {one} = +{sum} <i>(paketda {lim} tagacha)</i>",
            "ru": "🖼 Доп. слайды: {n} × {one} = +{sum} <i>(в пакете до {lim})</i>",
            "en": "🖼 Extra slides: {n} × {one} = +{sum} <i>(package includes up to {lim})</i>"}


PREVIEW_TX = {
    "uz": "👀 <b>Bepul namuna — taqdimotingizning 1-slaydi</b>\nMavzu va ismingiz bilan, tanlagan dizayningizda.\n"
          "To'lovdan keyin to'liq taqdimot shu uslubda tayyorlanadi ✅",
    "ru": "👀 <b>Бесплатный образец — 1-й слайд вашей презентации</b>\nС вашей темой и именем, в выбранном дизайне.\n"
          "После оплаты вся презентация будет в этом стиле ✅",
    "en": "👀 <b>Free sample — slide 1 of your presentation</b>\nWith your topic and name, in the design you chose.\n"
          "After payment the full deck is made in this style ✅"}


async def send_cover_preview(bot: Bot, o, lang: str):
    """Slayd buyurtmasi uchun to'lovdan oldin 1 ta bepul namuna slayd (titul) yuboradi."""
    if SVC_GROUP.get(o["service"]) != "slides" or o["status"] != "new":
        return
    try:
        img = await asyncio.to_thread(AG.cover_preview, o, AG.work_lang(o, lang))
        await bot.send_photo(o["user_id"], BufferedInputFile(img, f"namuna_{o['id']}.jpg"),
                             caption=PREVIEW_TX.get(lang) or PREVIEW_TX["uz"])
    except Exception as e:
        logging.warning("Namuna slayd yuborilmadi #%s: %s", o["id"], e)


async def show_confirm(m: Message, state: FSMContext):
    data = await state.get_data()
    dl = data["deadline"]
    base = data.get("base_price")
    if base:
        price = int(base * (1 + URGENT_EXTRA)) if dl == "urgent" else base
        price = round(price / 1000) * 1000
    else:
        price = 0
    tk = turtle_kind(data["aud"], data["svc"], data.get("pkg"), data.get("turtle"))
    if price and tk == "add":
        price += TURTLE_ADDON  # 🐢 talaba tanlagan qo'shimcha
    uid = data.get("uid") or m.chat.id
    lang = L(uid)
    xn, xlim = extra_slides(data) if price else (0, None)
    if xn:
        price += xn * EXTRA_SLIDE
    promo = data.get("promo", "")
    p = get_promo(promo) if promo else None
    if promo and not p:  # muddati tugagan bo'lsa
        promo = ""
    qty = data.get("qty", 1) if price else 1
    calc = calc_price(uid, price, p["percent"] if p else 0, data.get("use_bonus", bonus_auto(uid)), qty)
    sub = active_sub(uid) if price and qty == 1 else None
    sub_line, sub_use = "", False
    if sub:
        left, rs = sub_day(sub)
        if sub_covers(data["aud"], data["svc"], tk, data.get("pkg") or "") and left > 0:
            sub_use = True
            calc.update(price=0, discount=calc["full_price"], bonus_used=0, welcome=0, promo_off=0)
            sub_line = SUB_TX["covered"][lang].format(left=left - 1)
        else:
            off = round(calc["price"] * SUB_DISC / 100 / 1000) * 1000
            calc["price"] -= off
            calc["discount"] += off
            sub_line = SUB_TX["disc"][lang].format(pct=SUB_DISC, sum=money(off, lang))
            if sub_covers(data["aud"], data["svc"], tk, data.get("pkg") or "") and left <= 0 and rs:
                sub_line = SUB_TX["limit"][lang].format(daily=sub_daily(sub), t=fmt_local(rs)) + "\n" + sub_line
    free = ""
    if price and not sub_use:
        admin_free = is_admin(uid) and not promo  # admin promokod yozsa — sinov: mijoz kabi narx ko'rsatamiz
        tier = None if is_admin(uid) else (pick_credit(uid, data.get("pkg") or "") if qty == 1 else None)
        if not admin_free and not tier and first_free_ok(uid, data):
            free = "first"
            calc.update(price=0, discount=calc["full_price"], bonus_used=0, welcome=0, promo_off=0, group_off=0, loyalty_off=0)
            sub_line = FF_TX["line"].get(lang) or FF_TX["line"]["uz"]
        elif admin_free or tier:
            free = "admin" if admin_free else tier
            calc.update(price=0, discount=calc["full_price"], bonus_used=0, welcome=0, promo_off=0, group_off=0, loyalty_off=0)
            sub_line = (CR_TX["admin"][lang] if free == "admin" else
                        CR_TX["covered"][lang].format(tier=TIER_NAME[tier], left=credits_of(uid).get(tier, 1) - 1))
    await state.update_data(price=calc["price"], full_price=calc["full_price"], discount=calc["discount"],
                            bonus_used=calc["bonus_used"], welcome=calc["welcome"], promo=promo, sub_use=sub_use, free=free)
    await state.set_state(Order.confirm)
    label = svc_tr(data["aud"], data["svc"], lang)[0]
    if data.get("pkg"):
        label += f" — {pkg_tr(data['aud'], data['svc'], data['pkg'], lang)[0]}"
    if tk == "in":
        label += f"\n{ttr(lang, 'line_in')}"
    elif tk == "add":
        label += f"\n{ttr(lang, 'line_add', sum=money(TURTLE_ADDON, lang))}"
    lines = []
    if xn:
        lines.append((EXTRA_TX.get(lang) or EXTRA_TX["uz"]).format(n=xn, one=money(EXTRA_SLIDE, lang),
                                                                  sum=money(xn * EXTRA_SLIDE, lang), lim=xlim))
    if qty > 1:
        lines.append(fx(lang, "grp_line", n=qty, unit=money(calc["unit"], lang)))
    if calc["discount"]:
        lines.append(f"{tr(lang, 'f_price')}: <s>{money(calc['full_price'], lang)}</s>")
        if calc.get("ig_off"):
            lines.append(IG_TX["line"][lang].format(pct=IG_PCT) + f": −{money(calc['ig_off'], lang)}")
        if calc["group_off"]:
            lines.append(f"{fx(lang, 'grp_off', pct=calc['grp_pct'])}: −{money(calc['group_off'], lang)}")
        if calc["loyalty_off"]:
            lines.append(f"{fx(lang, 'loy_off', pct=calc['loy_pct'])}: −{money(calc['loyalty_off'], lang)}")
        if calc["welcome"]:
            lines.append(f"{tr(lang, 'f_welcome')}: −{money(calc['welcome'], lang)}")
        if calc["promo_off"]:
            lines.append(f"{tr(lang, 'f_promo')} {promo} ({p['percent']}%): −{money(calc['promo_off'], lang)}")
        if calc["bonus_used"]:
            lines.append(f"{tr(lang, 'f_bonus')}: −{money(calc['bonus_used'], lang)}")
    if sub_line:
        lines.append(sub_line)
    use_b = data.get("use_bonus", bonus_auto(uid))
    if price and use_b and not free and not sub_use and not bonus_balance(uid):
        lines.append(_bx("empty", lang))  # bonus yoqilgan, lekin balans bo'sh — mijoz sababini ko'rsin
    price_block = (("\n".join(lines) + "\n" if lines else "")
                   + f"{E['money']} {tr(lang, 'f_total')}: <b>{som(0, lang) if free or sub_use else money(calc['price'], lang)}</b>")
    txt = (f"{tr(lang, 'confirm_title')}\n\n"
           f"📦 {label}\n{tr(lang, 'f_topic')}: {html.escape(data['topic'])}\n"
           + (f"{tr(lang, 'f_details')}: {html.escape(data['details'])}\n" if data.get("details") else "")
           + (btr(lang, "summary") + "\n" + "\n".join(brief_lines(data["brief"], lang)) + "\n" if data.get("brief") else "")
           + (f"📝 {html.escape(data['group_topics'][:300])}\n" if qty > 1 and data.get("group_topics") else "")
           + f"{tr(lang, 'f_files', n=len(data.get('files', [])))}\n"
           f"{tr(lang, 'f_deadline')}: {dl_name(dl, lang)}\n\n{price_block}")
    txt += "\n\n" + (CHECK_TX.get(lang) or CHECK_TX["uz"])
    can_turtle = bool(price) and turtle_available(data["aud"], data["svc"])
    if not price:
        txt += "\n" + tr(lang, "admin_price")
    elif can_turtle and tk != "add":
        txt += "\n\n" + ttr(lang, "hint", sum=money(TURTLE_ADDON, lang))
    kb = confirm_kb(bool(price), promo, 0 if free or sub_use else bonus_balance(uid), use_b,
                    lang, ("on" if tk == "add" else "") if can_turtle else None, qty,
                    preview=qty == 1 and AG.AUTO_SERVICES.get(data["aud"], {}).get(data["svc"]) == "slides" and data.get("pkg") != "oddiy")
    if price and IG_PCT and not sub_use and not free and not ig_ok(uid):
        u = get_user(uid)
        if not u or (u["ig_sub"] or "") != "no":
            txt += "\n\n" + IG_TX["hint"][lang].format(pct=IG_PCT, save=money(round(calc["full_price"] * IG_PCT / 100 / 1000) * 1000, lang))
            kb.inline_keyboard[:0] = ig_rows(lang)
    await m.answer(txt, reply_markup=kb)


IG_TX = {
    "hint": {"uz": "📸 <b>Instagram sahifamizga obuna bo'ling — −{pct}%!</b> Siz {save} tejaysiz. Obuna bo'lib, «✅ Obuna bo'ldim» ni bosing 👇",
             "ru": "📸 <b>Подпишитесь на наш Instagram — −{pct}%!</b> Вы сэкономите {save}. Подпишитесь и нажмите «✅ Я подписался» 👇",
             "en": "📸 <b>Follow our Instagram — −{pct}%!</b> You save {save}. Follow and tap «✅ I followed» 👇"},
    "btn_go": {"uz": "📸 Instagram'ga obuna bo'lish", "ru": "📸 Подписаться в Instagram", "en": "📸 Follow on Instagram"},
    "btn_done": {"uz": "✅ Obuna bo'ldim", "ru": "✅ Я подписался", "en": "✅ I followed"},
    "ask": {"uz": "📸 Instagram username'ingizni yozing (masalan: <code>madina_01</code>) — tekshiramiz:",
            "ru": "📸 Напишите ваш username в Instagram (например: <code>madina_01</code>) — мы проверим:",
            "en": "📸 Send your Instagram username (e.g. <code>madina_01</code>) — we'll check it:"},
    "bad": {"uz": "Username noto'g'ri. Masalan: <code>madina_01</code>", "ru": "Неверный username. Например: <code>madina_01</code>",
            "en": "Invalid username. Example: <code>madina_01</code>"},
    "ok": {"uz": "🎉 Rahmat! Endi barcha buyurtmalaringizga <b>−{pct}% chegirma</b> ishlaydi 💜",
           "ru": "🎉 Спасибо! Теперь на все ваши заказы действует <b>скидка −{pct}%</b> 💜",
           "en": "🎉 Thanks! You now get <b>−{pct}% off</b> all your orders 💜"},
    "line": {"uz": "📸 Instagram obunachisi −{pct}%", "ru": "📸 Подписчик Instagram −{pct}%", "en": "📸 Instagram follower −{pct}%"},
    "revoked": {"uz": "❌ Instagram obunangiz topilmadi, chegirma o'chirildi. Obuna bo'lsangiz — /insta orqali qayta yuboring.",
                "ru": "❌ Подписка в Instagram не найдена, скидка отключена. Подпишитесь и отправьте снова через /insta.",
                "en": "❌ Instagram follow not found, discount removed. Follow and resend via /insta."},
    "info": {"uz": "📸 <b>Instagram chegirmasi</b>\n\nSahifamizga obuna bo'ling — barcha buyurtmalar <b>−{pct}%</b>!\nMasalan: 10 000 so'mlik slayd — <b>5 000 so'm</b>.",
             "ru": "📸 <b>Скидка за Instagram</b>\n\nПодпишитесь на нашу страницу — все заказы <b>−{pct}%</b>!\nНапример: слайды за 10 000 сум — <b>5 000 сум</b>.",
             "en": "📸 <b>Instagram discount</b>\n\nFollow our page — all orders <b>−{pct}%</b>!\nE.g. 10,000 UZS slides — <b>5,000 UZS</b>."},
    "have": {"uz": "✅ Siz Instagram obunachisiz — barcha buyurtmalar −{pct}% 💜", "ru": "✅ Вы подписчик Instagram — все заказы −{pct}% 💜",
             "en": "✅ You're an Instagram follower — all orders −{pct}% 💜"},
}
IG_RE = re.compile(r"(?:https?://)?(?:www\.)?(?:instagram\.com/)?@?([A-Za-z0-9._]{1,30})/?(?:\?\S*)?")


def ig_rows(lang: str):
    return [[InlineKeyboardButton(text=IG_TX["btn_go"][lang], url=INSTA_URL, style="primary")],
            [ibtn(IG_TX["btn_done"][lang], "ig:sub", "success", "ok")]]


@router.message(Command("insta", "instagram"))
async def insta_info(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    if ig_ok(m.from_user.id):
        return await m.answer(IG_TX["have"][lang].format(pct=IG_PCT))
    await m.answer(IG_TX["info"][lang].format(pct=IG_PCT), reply_markup=InlineKeyboardMarkup(inline_keyboard=ig_rows(lang)))


@router.callback_query(F.data == "ig:sub")
async def ig_sub(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await c.answer()
    if ig_ok(c.from_user.id):
        return await c.message.answer(IG_TX["have"][lang].format(pct=IG_PCT))
    await state.update_data(ig_from=(await state.get_state()) or "")
    await state.set_state(Order.ig)
    await c.message.answer(IG_TX["ask"][lang])


@router.message(Order.ig, F.text, ~F.text.startswith("/"))
async def ig_got(m: Message, state: FSMContext, bot: Bot):
    uid, lang = m.from_user.id, L(m.from_user.id)
    mt = IG_RE.fullmatch(m.text.strip())
    if not mt:
        return await m.answer(IG_TX["bad"][lang])
    ig = mt.group(1).strip(".")
    set_ig(uid, ig, "ok")  # avtomatik ochiladi, admin keyin tekshirib bekor qilishi mumkin
    with db() as con:  # to'lanmagan buyurtmalarga ham chegirma (agar boshqa chegirma bo'lmasa)
        con.execute("""UPDATE orders SET discount=(full_price*?/100/1000)*1000, price=full_price-(full_price*?/100/1000)*1000
                       WHERE user_id=? AND status='new' AND COALESCE(discount,0)=0 AND full_price>0""", (IG_PCT, IG_PCT, uid))
    await m.answer(IG_TX["ok"][lang].format(pct=IG_PCT))
    u = m.from_user
    await notify_admins(bot,
        f"📸 <b>Yangi Instagram obunachi</b> (chegirma ochildi)\n\n👤 {html.escape(u.full_name)}"
        + (f" (@{u.username})" if u.username else "") + f"\n🆔 <code>{uid}</code>\n"
        f"📷 https://instagram.com/{html.escape(ig)}\n\n"
        f"Tekshirish: {INSTA_URL.rstrip('/')}/followers/ → qidiruvga <code>{html.escape(ig)}</code>\n"
        "Obuna bo'lmagan bo'lsa — ❌ ni bosing.",
        ikb([[("❌ Obuna yo'q — bekor qilish", f"igno:{uid}", "danger")]]))
    data = await state.get_data()
    if data.get("ig_from") == Order.confirm.state:
        await show_confirm(m, state)
    else:
        await state.set_state(data.get("ig_from") or None)


@admin_router.callback_query(F.data.startswith("igno:"))
async def ig_revoke(c: CallbackQuery, bot: Bot):
    uid = int(c.data.split(":")[1])
    set_ig(uid, status="no")
    await c.answer("Bekor qilindi")
    try:
        await c.message.edit_reply_markup(reply_markup=None)
        await c.message.reply("❌ Chegirma o'chirildi")
        await bot.send_message(uid, IG_TX["revoked"][L(uid)])
    except Exception as e:
        logging.warning("igno: %s", e)


@router.callback_query(Order.confirm, F.data == "turtle:toggle")
async def turtle_toggle(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.update_data(turtle=not data.get("turtle", False))
    await c.answer("🐢")
    await show_confirm(c.message, state)


@router.callback_query(Order.confirm, F.data == "promo")
async def promo_ask(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await state.set_state(Order.promo)
    await c.message.answer(tr(lang, "promo_ask"), reply_markup=ikb([[(b(lang, "back"), "promo:back", "danger", "cancel")]]))
    await c.answer()


@router.callback_query(StateFilter(Order.confirm, Order.promo), F.data.in_({"promo:off", "promo:back"}))
async def promo_off(c: CallbackQuery, state: FSMContext):
    if c.data == "promo:off":
        await state.update_data(promo="")
    await c.answer()
    await show_confirm(c.message, state)


@router.message(Order.promo, F.text, ~F.text.startswith("/"))
async def promo_got(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    code = m.text.strip().upper()[:32]
    p = get_promo(code)
    if not p:
        txt = PROMO_TX["expired"][lang] if promo_expired(code) else tr(lang, "promo_bad")
        await m.answer(txt, reply_markup=ikb([[(b(lang, "back"), "promo:back", "danger", "cancel")]]))
        return
    await state.update_data(promo=code)
    await m.answer(tr(lang, "promo_ok", code=html.escape(code), pct=p["percent"]))
    await show_confirm(m, state)


@router.callback_query(Order.confirm, F.data == "bonus:toggle")
async def bonus_toggle(c: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    await state.update_data(use_bonus=not data.get("use_bonus", bonus_auto(c.from_user.id)))
    await c.answer()
    await show_confirm(c.message, state)


# ------------------------------------------------------------------ Mini ilova
@router.message(F.web_app_data)
async def webapp_data(m: Message, state: FSMContext):
    uid = m.from_user.id
    try:
        d = json.loads(m.web_app_data.data)
    except (json.JSONDecodeError, TypeError):
        await m.answer(tr(L(uid), "wa_bad"))
        return
    if d.get("lang") in LANGS and d["lang"] != get_lang(uid):  # Mini ilovada til almashtirilgan
        set_lang(uid, d["lang"])
    lang = L(uid)
    cmd = d.get("cmd")
    if cmd == "samples":
        await send_samples(m, lang)
        return
    if cmd == "bld":  # 🛠 konstruktor (pastki tugmadan) — tayyor slaydlar
        st = _BLD_STAGE.pop(str(d.get("tok") or ""), None)
        if not st:
            await m.answer({"ru": "😔 Время истекло, нажмите «Готово» в конструкторе ещё раз.",
                            "en": "😔 Expired — press «Done» in the builder again."}.get(lang,
                           "😔 Vaqt o'tib ketdi, konstruktorda «Tayyor» tugmasini qayta bosing."))
            return
        err = await builder_deliver(m.bot, uid, st[1], st[2], lang)
        if err == "limit":
            await m.answer({"ru": "Дневной лимит конструктора исчерпан, завтра снова 🙏",
                            "en": "Today's builder limit is used up, try tomorrow 🙏"}.get(lang, "Bugungi konstruktor limiti tugadi, ertaga yana 🙏"))
        elif err:
            await m.answer(tr(lang, "wa_bad"))
        return
    if cmd == "sub" and d.get("plan") in SUB_PLANS:
        await start_sub_purchase(m, state, m.bot, d["plan"])
        return
    if cmd == "sub":
        await sub_menu(m)
        return
    if cmd == "orders":
        await my_orders(m)
        return
    if cmd == "bonus":
        await bonus_menu(m)
        return
    if cmd == "help":
        await m.answer(CX["faq"][lang], reply_markup=ikb([[(CX["sup_btn"][lang], "help:sup", "success")]]))
        return
    if cmd == "tools":  # 🛠 Mini App → asboblar menyusi
        await state.clear()
        await m.answer(TOOL_TX["menu"][lang].format(n=TOOL_FREE), reply_markup=tool_kb(lang))
        return
    if cmd == "tool" and str(d.get("k")) in TOOL_KEYS():  # 🛠 Mini App → bitta asbob
        await state.clear()
        await tool_open(m, uid, state, m.bot, str(d["k"]))
        return
    if cmd == "sem":  # 📦 semestr paketi
        await m.answer(_tt(SEM_TX["info"], lang).format(n=SEM_N, sum=money(SEM_PRICE, lang), full=money(SEM_N * 10000, lang)),
                       reply_markup=ikb([[(_tt(SEM_TX["buy"], lang), "semgo", "success")]]))
        return
    if cmd == "profil":  # 👤 titul profili
        await state.clear()
        await profil_cmd(m, state)
        return
    if cmd != "order":
        return
    aud, svc, pkg = d.get("aud"), d.get("svc"), d.get("pkg") or ""
    s = CATALOG.get(aud, {}).get("services", {}).get(svc)
    if not s or ("packages" in s and pkg not in s["packages"]):
        await m.answer(tr(lang, "wa_notfound"))
        return
    topic = str(d.get("topic", "")).strip()[:300]
    if len(topic) < 2:
        await m.answer(tr(lang, "wa_notopic"))
        return
    base = s["packages"][pkg][1] if "packages" in s else s["price"]
    await state.clear()
    await state.update_data(aud=aud, svc=svc, pkg=pkg if "packages" in s else "", base_price=base, topic=topic,
                            details=str(d.get("details", "")).strip()[:1000], uid=uid, turtle=bool(d.get("turtle")),
                            deadline="urgent" if d.get("deadline") == "urgent" else "normal")
    await m.answer(tr(lang, "wa_ok"), reply_markup=MAIN_KBS[lang])
    try:
        tpl = int(d.get("tpl") or 0)
    except (TypeError, ValueError):
        tpl = 0
    if tpl in TPL and tpl in tpl_allowed(pkg if "packages" in s else ""):
        key = "cover" if d.get("tpl_kind") == "c" else "style"
        await state.update_data(preset_brief=[[key, tpl_label(tpl, lang)]])
    code = str(d.get("promo", "")).strip().upper()[:32]
    if code:
        if get_promo(code):
            await state.update_data(promo=code)
            await m.answer(tr(lang, "wa_promo_ok", code=html.escape(code)))
        else:
            await m.answer(tr(lang, "wa_promo_bad", code=html.escape(code)))
    await start_brief(m, state, lang)


@router.callback_query(F.data == "restart")
async def restart(c: CallbackQuery, state: FSMContext):
    await state.clear()
    lang = L(c.from_user.id)
    await c.message.answer(tr(lang, "restart"), reply_markup=audience_kb(lang))
    await c.answer()


@router.callback_query(F.data == "cancel")
async def cancel(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.message.answer(tr(L(c.from_user.id), "cancelled"), reply_markup=mkb(c.from_user.id))
    await c.answer()


@router.callback_query(Order.confirm, F.data == "confirm")
async def confirm(c: CallbackQuery, state: FSMContext, bot: Bot):
    lang = L(c.from_user.id)
    data = await state.get_data()
    quote = not data.get("full_price", data.get("price"))
    if data.get("sub_use") and not quote:
        sub = active_sub(c.from_user.id)
        if not sub or sub_day(sub)[0] <= 0:
            await c.answer(SUB_TX["gone"][lang], show_alert=True)
            await show_confirm(c.message, state)
            return
        oid = create_order(dict(data, price=0, bonus_used=0, welcome=0, promo=""), c.from_user)
        left = sub_day(sub)[0] - 1
        sub_take(sub)
        with db() as con:
            con.execute("UPDATE orders SET status='paid', details=details || ? WHERE id=?", (f" [💎 obuna #{sub['id']}]" + (" [💎 3D]" if sub["plan"] == "day" else ""), oid))
        await state.clear()
        await c.message.answer(SUB_TX["used_ok"][lang].format(left=left), reply_markup=MAIN_KBS[lang])
        o = get_order(oid)
        await notify_admins(bot, f"💎 <b>Obuna bilan buyurtma</b> (to'lovsiz)\n🌐 {LANGS[lang]}\n\n" + order_text(o, True))
        await send_order_files(bot, oid, data.get("files", []))
        await send_tz(bot, o)
        await approve_order(bot, oid, None, f"💎 #{oid} — obuna hisobidan (bugun qoldi {left}/{sub_daily(sub)} ta).")
        await c.answer()
        return
    if data.get("free") == "first" and not quote:
        uid = c.from_user.id
        if not first_free_ok(uid, data):
            await state.update_data(free="")
            await c.answer(FF_TX["gone"].get(lang) or FF_TX["gone"]["uz"], show_alert=True)
            await show_confirm(c.message, state)
            return
        set_setting(f"ff_{uid}", "1")
        oid = create_order(dict(data, price=0, bonus_used=0, welcome=0, promo=""), c.from_user)
        with db() as con:
            con.execute("UPDATE orders SET status='paid', details=details || ? WHERE id=?", (" [🎁 birinchi bepul]", oid))
        await state.clear()
        await c.message.answer(CR_TX["used_ok"].get(lang, CR_TX["used_ok"]["uz"]).format(oid=oid), reply_markup=MAIN_KBS[lang])
        o = get_order(oid)
        await notify_admins(bot, f"🎁 <b>Birinchi bepul slayd</b>\n🌐 {LANGS[lang]}\n\n" + order_text(o, True))
        await send_order_files(bot, oid, data.get("files", []))
        await send_tz(bot, o)
        await approve_order(bot, oid, None, f"🎁 #{oid} — birinchi bepul slayd.")
        await c.answer()
        return
    if data.get("free") and not quote:
        free = data["free"]
        if free != "admin" and not take_credit(c.from_user.id, free):
            await c.answer(CR_TX["gone"][lang], show_alert=True)
            await show_confirm(c.message, state)
            return
        oid = create_order(dict(data, price=0, bonus_used=0, welcome=0, promo=""), c.from_user)
        tag = " [👑 admin]" if free == "admin" else f" [🎁 bepul {TIER_NAME[free]}]"
        with db() as con:
            con.execute("UPDATE orders SET status='paid', details=details || ? WHERE id=?", (tag, oid))
        await state.clear()
        left = credits_of(c.from_user.id).get(free, 0) if free != "admin" else None
        await c.message.answer(CR_TX["used_ok"][lang].format(oid=oid) + (CR_TX["left"][lang].format(n=left) if left is not None else ""),
                               reply_markup=MAIN_KBS[lang])
        o = get_order(oid)
        if free != "admin":
            await notify_admins(bot, f"🎁 <b>Bepul ish bilan buyurtma</b> ({TIER_NAME[free]}, qoldi {left} ta)\n🌐 {LANGS[lang]}\n\n"
                                + order_text(o, True))
            await send_order_files(bot, oid, data.get("files", []))
            await send_tz(bot, o)
        await approve_order(bot, oid, None, f"{'👑' if free == 'admin' else '🎁'} #{oid} — to'lovsiz ({'admin' if free == 'admin' else TIER_NAME[free]}).")
        await c.answer()
        return
    if quote:
        data.update(price=0, full_price=0, discount=0, bonus_used=0, welcome=0, promo="")
    # bonusni yechib olamiz (balans o'zgargan bo'lsa — bonussiz)
    if data.get("bonus_used") and not take_bonus(c.from_user.id, data["bonus_used"]):
        data["price"] += data["bonus_used"]
        data["discount"] -= data["bonus_used"]
        data["bonus_used"] = 0
    if data.get("qty", 1) > 1 and data.get("group_topics"):
        data["brief"] = list(data.get("brief", [])) + [["group", data["group_topics"]]]
    oid = create_order(data, c.from_user)
    if data.get("promo"):
        use_promo(data["promo"])
    if data.get("welcome"):
        with db() as con:
            con.execute("UPDATE users SET welcome_used=1 WHERE user_id=?", (c.from_user.id,))
    if quote:
        set_status(oid, "quote")
        await state.clear()
        await c.message.answer(tr(lang, "quote_ok", oid=oid), reply_markup=MAIN_KBS[lang])
    else:
        await state.set_state(Order.cheque)
        await state.update_data(order_id=oid)
        await c.message.answer(payment_text(oid, data["price"], lang), reply_markup=MAIN_KBS[lang])
        if data["price"] >= 20000 and data.get("svc") != "sub":
            await c.message.answer(_tt(SPLIT_TX["ask"], lang), reply_markup=split_kb(oid, lang))
        await send_trust(c.bot, c.from_user.id, lang)
    o = get_order(oid)
    if not quote and o["price"]:
        await send_cover_preview(bot, o, lang)
    head = "🆕 Yangi so'rov — NARX BELGILANG" if quote else "🆕 Yangi buyurtma (to'lov kutilmoqda)"
    head += f"\n🌐 Mijoz tili: {LANGS[lang]}"
    await notify_admins(bot, head + "\n\n" + order_text(o, True), admin_kb(oid, o["status"]))
    await send_order_files(bot, oid, data.get("files", []))
    await send_tz(bot, o)
    await c.answer()


async def send_order_files(bot: Bot, oid: int, files: list):
    """Mijoz rasmlari/fayllarini adminlarga albom qilib (10 tadan) yuboradi, izohlari bilan."""
    if not files:
        return
    n = len(files)
    def cap(i, f):
        c = f"#{oid} · {i}/{n}" + (f"\n{ROLE_ADMIN[f['role']]}" if f.get("role") in ROLE_ADMIN else "")
        return c + (f"\n💬 {f['cap']}" if f.get("cap") else "")
    photos = [(i, f) for i, f in enumerate(files, 1) if f["type"] in ("photo", "video")]
    docs = [(i, f) for i, f in enumerate(files, 1) if f["type"] == "doc"]
    for aid in ADMIN_IDS:
        for group, kind in ((photos, "p"), (docs, "d")):
            for k in range(0, len(group), 10):
                chunk = group[k:k + 10]
                try:
                    if len(chunk) == 1:
                        i, f = chunk[0]
                        if f["type"] == "photo":
                            await bot.send_photo(aid, f["id"], caption=cap(i, f))
                        elif f["type"] == "video":
                            await bot.send_video(aid, f["id"], caption=cap(i, f))
                        else:
                            await bot.send_document(aid, f["id"], caption=cap(i, f))
                    elif kind == "p":
                        from aiogram.types import InputMediaVideo
                        await bot.send_media_group(aid, [
                            (InputMediaPhoto if f["type"] == "photo" else InputMediaVideo)(media=f["id"], caption=cap(i, f))
                            for i, f in chunk])
                    else:
                        await bot.send_media_group(aid, [InputMediaDocument(media=f["id"], caption=cap(i, f)) for i, f in chunk])
                except Exception as e:
                    logging.warning("Fayllar yuborilmadi #%s: %s", oid, e)


PAYBTN_TX = {"uz": "💳 To'lov ma'lumotlari", "ru": "💳 Реквизиты для оплаты", "en": "💳 Payment details"}


def pay_btn_kb(oid: int, lang: str):
    return ikb([[(PAYBTN_TX.get(lang) or PAYBTN_TX["uz"], f"payinfo:{oid}", "success")]])


def pay_disc() -> int:
    """24 soatdan keyingi eslatmadagi chegirma, % (0 — o'chiq). Admin: /eslatma chegirma N"""
    try:
        return max(0, min(50, int(get_setting("pay_disc", "10") or 0)))
    except ValueError:
        return 10


def payment_text(oid: int, price: int, lang: str = DEFAULT_LANG) -> str:
    return tr(lang, "payment", oid=oid, card=CARD_NUMBER, owner=CARD_OWNER, sum=money(price, lang))


TRUST_TX = {
    "uz": ("⭐ <b>Ishonchingiz komil bo'lsin!</b>\nBajarilgan ishlarimiz (slaydlar, narxlari) va mijozlarimiz fikrlari — @Birzumda_namuna kanalimizda 👇",
           "⭐ Bajarilgan ishlar va otzivlar"),
    "ru": ("⭐ <b>Будьте уверены!</b>\nНаши готовые работы (слайды, цены) и отзывы клиентов — в нашем канале @Birzumda_namuna 👇",
           "⭐ Готовые работы и отзывы"),
    "en": ("⭐ <b>Shop with confidence!</b>\nOur finished works (slides, prices) and client reviews are in our channel @Birzumda_namuna 👇",
           "⭐ Finished works & reviews"),
}


RVL_TX = {
    "btn": {"uz": "💬 Mijozlar fikrlari", "ru": "💬 Отзывы клиентов", "en": "💬 Client reviews"},
    "none": {"uz": "Hozircha otzivlar yo'q — birinchi bo'lib siz qoldiring! 😊", "ru": "Пока отзывов нет — оставьте первый! 😊",
             "en": "No reviews yet — be the first! 😊"},
    "head": {"uz": "💬 <b>Mijozlar fikri</b> · {i}/{n}", "ru": "💬 <b>Отзывы клиентов</b> · {i}/{n}", "en": "💬 <b>Client reviews</b> · {i}/{n}"},
}


def public_reviews():
    """Kanalga/ko'rsatishga yaroqli otzivlar: 4–5 yulduz, matn bor, mijoz rozi."""
    with db() as con:
        return con.execute("SELECT r.order_id, r.stars, r.text FROM reviews r JOIN orders o ON o.id=r.order_id "
                           "WHERE r.stars>=4 AND r.consent=1 AND COALESCE(r.text,'')<>'' "
                           "ORDER BY r.created_at DESC LIMIT 100").fetchall()


def review_card(i: int, lang: str):
    rows = public_reviews()
    if not rows:
        return RVL_TX["none"].get(lang) or RVL_TX["none"]["uz"], None
    n = len(rows)
    i %= n
    r = rows[i]
    o = get_order(r["order_id"])
    name = ((o["full_name"] or "").split() or ["Mijoz"])[0] if o else "Mijoz"
    svc = html.escape(service_label(o).replace("Do'kon: ", "")) if o else ""
    price = f" · {money(o['price'], lang)}" if o and o["price"] else ""
    txt = ((RVL_TX["head"].get(lang) or RVL_TX["head"]["uz"]).format(i=i + 1, n=n)
           + f"\n\n{'⭐' * r['stars']}\n«{html.escape(r['text'])}»\n\n— <b>{html.escape(name)}</b>\n📦 {svc}{price}")
    nav = [InlineKeyboardButton(text="◀️", callback_data=f"rvl:{i - 1}", style="primary"),
           InlineKeyboardButton(text=f"{i + 1}/{n}", callback_data="rvl:noop", style="success"),
           InlineKeyboardButton(text="▶️", callback_data=f"rvl:{i + 1}", style="primary")]
    return txt, InlineKeyboardMarkup(inline_keyboard=[nav] if n > 1 else [])


@router.message(Command("otzivlar", "otziv", "reviews_all"))
async def reviews_list_cmd(m: Message):
    lang = L(m.from_user.id)
    txt, kb = review_card(0, lang)
    await m.answer(txt, reply_markup=kb)


@router.callback_query(F.data.startswith("rvl:"))
async def reviews_list_nav(c: CallbackQuery):
    arg = c.data.split(":")[1]
    await c.answer()
    if arg == "noop":
        return
    lang = L(c.from_user.id)
    txt, kb = review_card(0 if arg == "open" else int(arg), lang)
    if arg == "open":
        await c.message.answer(txt, reply_markup=kb)
        return
    try:
        await c.message.edit_text(txt, reply_markup=kb)
    except Exception:
        pass


async def send_trust(bot: Bot, chat_id: int, lang: str):
    """To'lov xabaridan keyin: otzivlar (bot ichida, bittalab) + kanal havolasi — ishonch uchun."""
    url = NAMUNA_URL or channel_url()
    has_rv = bool(public_reviews())
    if not url and not has_rv:
        return
    txt, btn = TRUST_TX.get(lang) or TRUST_TX["uz"]
    rows = []
    if has_rv:
        rows.append([InlineKeyboardButton(text=RVL_TX["btn"].get(lang) or RVL_TX["btn"]["uz"], callback_data="rvl:open", style="primary")])
    if url:
        rows.append([InlineKeyboardButton(text=btn, url=url, style="success")])
    try:
        await bot.send_message(chat_id, txt, reply_markup=InlineKeyboardMarkup(inline_keyboard=rows),
                               link_preview_options=LinkPreviewOptions(is_disabled=True))
    except Exception as e:
        logging.warning("Ishonch xabari yuborilmadi: %s", e)


async def accept_cheque(m: Message, bot: Bot, oid: int):
    set_status(oid, "paid")
    await m.answer(tr(L(m.from_user.id), "cheque_ok"), reply_markup=mkb(m.from_user.id))
    o = get_order(oid)
    text = "🧾 Chek keldi!\n\n" + order_text(o, True)
    smart = (auto_ready(o) or (o["service"] == "sub" and AG.enabled())) and get_setting("auto_cheque", "on") == "on"
    if smart:
        text += "\n\n🤖 <b>Chek avtomatik tekshirilmoqda…</b> To'g'ri bo'lsa, ish o'zi boshlanadi — sizga xabar keladi."
    elif auto_ready(o):
        text += "\n\n🤖 <b>Tasdiqlasangiz — ish avtomatik tayyorlanib, mijozga darhol yuboriladi.</b>"
    if m.photo:
        await notify_admins(bot, text, admin_kb(oid, "paid"), photo=m.photo[-1].file_id)
    else:
        await notify_admins(bot, text, admin_kb(oid, "paid"), document=m.document.file_id)
    if smart:
        if m.photo:
            fid, uid, mime = m.photo[-1].file_id, m.photo[-1].file_unique_id, "image/jpeg"
        else:
            fid, uid, mime = m.document.file_id, m.document.file_unique_id, m.document.mime_type or ""
        if mime.startswith("image/") or mime == "application/pdf":
            asyncio.create_task(check_cheque(bot, oid, fid, uid, mime))


def awaiting_payment(uid: int):
    with db() as con:
        return con.execute("SELECT id FROM orders WHERE user_id=? AND status='new' ORDER BY id DESC LIMIT 1",
                           (uid,)).fetchone()


@router.message(Order.cheque, F.photo | F.document)
async def got_cheque(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data())["order_id"]
    await state.clear()
    await accept_cheque(m, bot, oid)


@router.message(Order.cheque)
async def cheque_wrong(m: Message):
    await m.answer(tr(L(m.from_user.id), "cheque_wrong"))


async def reward_referrer(bot: Bot, uid: int):
    """Do'st birinchi marta to'lov qilganda taklif qilganga bonus beradi (bir marta)."""
    u = get_user(uid)
    if not u or not u["referred_by"] or u["ref_rewarded"]:
        return
    with db() as con:
        cur = con.execute("UPDATE users SET ref_rewarded=1 WHERE user_id=? AND ref_rewarded=0", (uid,))
        if not cur.rowcount:
            return
    ref = u["referred_by"]
    add_bonus(ref, REF_BONUS)
    lang = L(ref)
    try:
        await bot.send_message(ref, tr(lang, "ref_reward", sum=money(REF_BONUS, lang),
                                       name=html.escape(u["full_name"] or ""), bal=som(bonus_balance(ref), lang)))
    except Exception as e:
        logging.info("Bonus xabari yuborilmadi: %s", e)


def refund_discounts(o):
    """Rad etilgan buyurtmada bonus, do'st chegirmasi va promokod qaytariladi."""
    if o["bonus_used"]:
        add_bonus(o["user_id"], o["bonus_used"])
    if o["welcome"]:
        with db() as con:
            con.execute("UPDATE users SET welcome_used=0 WHERE user_id=?", (o["user_id"],))
    if o["promo"]:
        use_promo(o["promo"], -1)


# ------------------------------------------------------------------ ma'lumot va kanal
def channel_url() -> str:
    if not CHANNEL:
        return ""
    if CHANNEL.startswith("http"):
        return CHANNEL
    return "https://t.me/" + CHANNEL.lstrip("@")


def channel_name() -> str:
    url = channel_url()
    return "@" + url.rstrip("/").split("/")[-1] if url else "—"


def channel_kb(lang: str):
    url = channel_url()
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=b(lang, "subscribe"), url=url, style="success",
        **({"icon_custom_emoji_id": EMOJI_IDS["channel"]} if EMOJI_IDS.get("channel") else {}))]]) if url else None


def min_price(aud: str) -> int:
    prices = []
    for s in CATALOG[aud]["services"].values():
        if "packages" in s:
            prices += [p[1] for p in s["packages"].values()]
        elif s["price"]:
            prices.append(s["price"])
    return min(prices)


@router.message(F.text.in_(btn_texts("info")))
@router.message(Command("info", "help"))
async def info_cmd(m: Message):
    lang = L(m.from_user.id)
    txt = tr(lang, "info", bot=BOT_NAME, min_s=price_from(min_price("s"), lang), min_t=price_from(min_price("t"), lang),
             urgent=int(URGENT_EXTRA * 100), welcome=money(REF_WELCOME, lang), bonus=money(REF_BONUS, lang),
             pct=BONUS_MAX_PCT, channel=channel_name(), contact=CONTACT, yukla=OTHER_BOTS,
             turtle=money(TURTLE_ADDON, lang))
    rows = [[(CX["faq_btn"][lang], "help:faq", "primary"), (CX["sup_btn"][lang], "help:sup", "success")]]
    rows.append([(RVL_TX["btn"].get(lang) or RVL_TX["btn"]["uz"], "rvl:open", "primary")])
    url = channel_url()
    kb = ikb(rows)
    if NAMUNA_URL:
        kb.inline_keyboard.append([namuna_btn(lang)])
    if url:
        kb.inline_keyboard.append(channel_kb(lang).inline_keyboard[0])
    await m.answer(txt, reply_markup=kb, link_preview_options=LinkPreviewOptions(is_disabled=True))


@router.message(F.text.in_(btn_texts("channel")))
@router.message(Command("channel", "kanal"))
async def channel_cmd(m: Message):
    lang = L(m.from_user.id)
    kb = channel_kb(lang)
    if not kb:  # kanal yo'q — eski tugmani bosganlarga yangi menyuni beramiz
        await m.answer(tr(lang, "menu"), reply_markup=mkb(m.from_user.id))
        return
    await m.answer(tr(lang, "channel_msg"), reply_markup=kb)


# ------------------------------------------------------------------ bonus va aksiyalar
@router.message(F.text.in_(btn_texts("bonus")))
@router.message(Command("bonus"))
async def bonus_menu(m: Message):
    uid = m.from_user.id
    lang = L(uid)
    invited, paid = ref_stats(uid)
    link = ref_link(uid)
    ak = get_setting(f"aksiya_{lang}") or get_setting("aksiya")
    txt = tr(lang, "bonus_menu", aksiya=tr(lang, "aksiya_line", text=ak) if ak else "",
             bal=som(bonus_balance(uid), lang), inv=invited, paid=paid, welcome=money(REF_WELCOME, lang),
             bonus=money(REF_BONUS, lang), pct=BONUS_MAX_PCT, link=link)
    share = (f"https://t.me/share/url?url={quote(link)}&text="
             + quote(tr(lang, "share_text", sum=money(REF_WELCOME, lang))))
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=b(lang, "share"), url=share, style="success")],
        [ibtn(b(lang, "order"), "go_order", "primary", "order")]])
    kb.inline_keyboard.insert(0, [bauto_btn(uid, lang)])  # 💰 bonus: ishlatish / yig'ish
    txt += _bx("line", lang).format(st=_bx("st_on" if bonus_auto(uid) else "st_off", lang))
    n = paid_count(uid)
    left = 4 - (n % 5)
    loy = fx(lang, "loy_menu", lvl=fx(lang, "lvl")[loyalty_level(n)], n=n,
             next=fx(lang, "loy_now") if left == 0 else fx(lang, "loy_next", k=left)) + "<i>" + fx(lang, "loy_rules") + "</i>"
    txt = txt + "\n\n" + ref_goals_text(uid, lang if lang in REF_GOAL_TX["menu"] else "uz") + "\n\n" + loy
    if IG_PCT:
        if ig_ok(uid):
            txt += "\n\n" + IG_TX["have"][lang].format(pct=IG_PCT)
        else:
            txt += "\n\n" + IG_TX["info"][lang].format(pct=IG_PCT)
            kb.inline_keyboard[:0] = ig_rows(lang)
    await m.answer(txt, reply_markup=kb, link_preview_options=LinkPreviewOptions(is_disabled=True))


def bauto_btn(uid: int, lang: str):
    on = bonus_auto(uid)
    return ibtn(_bx("on" if on else "off", lang), "bauto:t", None if on else "success", "money")


@router.callback_query(F.data == "bauto:t")
async def bauto_toggle(c: CallbackQuery):
    uid, lang = c.from_user.id, L(c.from_user.id)
    on = not bonus_auto(uid)
    set_setting(f"bauto_{uid}", "1" if on else "0")
    kb = c.message.reply_markup
    try:
        rows = [r for r in kb.inline_keyboard if not (r and r[0].callback_data == "bauto:t")]
        txt = c.message.html_text
        old, new = (_bx("st_off", lang), _bx("st_on", lang)) if on else (_bx("st_on", lang), _bx("st_off", lang))
        await c.message.edit_text(txt.replace(old, new), reply_markup=InlineKeyboardMarkup(inline_keyboard=[[bauto_btn(uid, lang)]] + rows),
                                  link_preview_options=LinkPreviewOptions(is_disabled=True))
    except Exception:
        pass
    if on and not bonus_balance(uid):
        await c.answer(_bx("set_on0", lang).format(sum=som(REF_BONUS, lang))[:200], show_alert=True)
        return
    await c.answer(_bx("set_on" if on else "set_off", lang), show_alert=True)


# ------------------------------------------------------------------ admin: promokod, aksiya, bonus
PROMO_TX = {
    "expired": {"uz": "⌛ Bu promokodning muddati tugagan. Keyingi haftalik promokodni botda kuting!",
                "ru": "⌛ Срок этого промокода истёк. Ждите следующий еженедельный промокод в боте!",
                "en": "⌛ This promo code has expired. Watch for next week's code in the bot!"},
    "announce": {"uz": "🎁 <b>Haftalik promokod!</b>\n\n🎟 Kod: <code>{code}</code> — <b>{pct}% chegirma</b>\n"
                       "⏰ Faqat <b>{hours} soat</b>: {until} gacha\n\n"
                       "Qanday ishlatiladi: buyurtma berishda «Promokod» tugmasini bosing va kodni yozing 👇",
                 "ru": "🎁 <b>Промокод недели!</b>\n\n🎟 Код: <code>{code}</code> — <b>скидка {pct}%</b>\n"
                       "⏰ Только <b>{hours} ч</b>: до {until}\n\n"
                       "Как использовать: при заказе нажмите «Промокод» и введите код 👇",
                 "en": "🎁 <b>Promo code of the week!</b>\n\n🎟 Code: <code>{code}</code> — <b>{pct}% off</b>\n"
                       "⏰ Only <b>{hours} hours</b>: until {until}\n\n"
                       "How to use: tap «Promo code» when ordering and type the code 👇"},
    "announce_month": {"uz": "🎉 <b>Oylik aksiya boshlandi!</b>\n\n🎟 Kod: <code>{code}</code> — <b>barcha ishlarga {pct}% chegirma</b>\n"
                             "⏰ Faqat <b>{hours} soat</b>: {until} gacha\n\n"
                             "Qanday ishlatiladi: buyurtma berishda «Promokod» qatoriga kodni yozing 👇",
                       "ru": "🎉 <b>Ежемесячная акция!</b>\n\n🎟 Код: <code>{code}</code> — <b>скидка {pct}% на все работы</b>\n"
                             "⏰ Только <b>{hours} ч</b>: до {until}\n\n"
                             "Как использовать: при заказе введите код в поле «Промокод» 👇",
                       "en": "🎉 <b>Monthly sale is on!</b>\n\n🎟 Code: <code>{code}</code> — <b>{pct}% off everything</b>\n"
                             "⏰ Only <b>{hours} hours</b>: until {until}\n\n"
                             "How to use: type the code in the «Promo code» field when ordering 👇"},
}


def parse_promo_extra(tokens):
    """[SONI] [24h|24soat|2d] → (limit, hours). Tartibi ixtiyoriy; noto'g'ri bo'lsa None."""
    limit = hours = None
    for t in tokens:
        tl = t.lower()
        m_ = re.fullmatch(r"(\d+)(h|soat|s|ч|час|d|kun|д)", tl)
        if m_:
            hours = int(m_.group(1)) * (24 if m_.group(2) in ("d", "kun", "д") else 1)
        elif tl.isdigit():
            limit = int(tl) or None
        else:
            return None
    return limit, hours


def save_promo(code: str, pct: int, limit, hours):
    expires = (datetime.now() + timedelta(hours=hours)).strftime("%Y-%m-%d %H:%M") if hours else None
    with db() as con:
        con.execute("""INSERT INTO promos(code, percent, uses_left, used, active, created_at, expires_at) VALUES(?,?,?,0,1,?,?)
                       ON CONFLICT(code) DO UPDATE SET percent=excluded.percent, uses_left=excluded.uses_left,
                       active=1, expires_at=excluded.expires_at""",
                    (code, pct, limit, datetime.now().strftime("%Y-%m-%d %H:%M"), expires))
    return expires


def fmt_until(expires: str) -> str:
    """Bazadagi vaqt (UTC) → Toshkent vaqti «15.11 18:00»."""
    try:
        return (datetime.strptime(expires, "%Y-%m-%d %H:%M") + timedelta(hours=TZ_OFFSET)).strftime("%d.%m %H:%M")
    except (TypeError, ValueError):
        return "—"


@router.message(Command("promo"))
async def promo_create(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    parts = (command.args or "").split()
    extra = parse_promo_extra(parts[2:]) if len(parts) >= 2 else None
    if len(parts) < 2 or not parts[1].isdigit() or not 1 <= int(parts[1]) <= 90 or extra is None:
        await m.answer("Promokod yaratish:\n<code>/promo KOD FOIZ [SONI] [MUDDAT]</code>\n\n"
                       "Masalan:\n<code>/promo YANGI20 20 50</code> — 20%, 50 marta\n"
                       "<code>/promo TALABA10 10</code> — 10%, cheksiz\n"
                       "<code>/promo HAFTA15 15 24h</code> — 15%, <b>24 soat</b> amal qiladi\n"
                       "<code>/promo KUZ30 30 100 3d</code> — 30%, 100 marta, 3 kun\n\n"
                       "⚡ Haftalik promokod + hammaga e'lon bitta buyruqda: <code>/haftalik 15</code>\n"
                       "Ro'yxat: /promos · O'chirish: <code>/delpromo KOD</code>")
        return
    code, pct = parts[0].upper()[:32], int(parts[1])
    limit, hours = extra
    expires = save_promo(code, pct, limit, hours)
    await m.answer(f"✅ Promokod <code>{html.escape(code)}</code> — {pct}% "
                   f"({f'{limit} marta' if limit else 'cheksiz'}"
                   + (f", {fmt_until(expires)} gacha" if expires else ", muddatsiz") + ") tayyor.\n"
                   f"Hammaga e'lon qilish: /broadcast · yoki tayyor e'lon bilan: <code>/haftalik {pct}</code>\n"
                   "ℹ️ Admin sifatida sinab ko'rsangiz: promokod yozilgan buyurtma bepul emas — mijoz ko'radigan narx chiqadi.")


def gen_promo_code() -> str:
    import secrets
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # chalkash belgilarsiz (O/0, I/1)
    return "HAFTA" + "".join(secrets.choice(alphabet) for _ in range(4))


@router.message(Command("haftalik", "weekly"))
async def weekly_promo(m: Message, command: CommandObject, state: FSMContext):
    """Haftalik promokod: kod yaratadi (24 soat), har bir foydalanuvchiga o'z tilida e'lon tayyorlaydi."""
    if not is_admin(m.from_user.id):
        return
    parts = (command.args or "").split()
    pct = parts[0] if parts else ""
    hours, code = 24, None
    for t in parts[1:]:
        mh = re.fullmatch(r"(\d+)(h|soat|ч)", t.lower())
        if mh:
            hours = max(1, min(int(mh.group(1)), 24 * 14))
        else:
            code = re.sub(r"[^A-Z0-9]", "", t.upper())[:32] or None
    if not pct.isdigit() or not 1 <= int(pct) <= 90:
        await m.answer("⚡ <b>Haftalik promokod</b>\n<code>/haftalik FOIZ [SOAT] [KOD]</code>\n\n"
                       "<code>/haftalik 15</code> — 15%, 24 soat, kod avtomatik (masalan HAFTA7K2Q)\n"
                       "<code>/haftalik 20 48h</code> — 20%, 48 soat\n"
                       "<code>/haftalik 10 24h SESSIYA</code> — o'zingiz tanlagan kod\n\n"
                       "Keyin e'lonni ko'rasiz va «Hammaga yuborish» bosasiz — har kim o'z tilida oladi.")
        return
    code = code or gen_promo_code()
    expires = save_promo(code, int(pct), None, hours)
    set_setting("weekly_code", code)  # saytdagi kabinetda ko'rsatish uchun
    until = fmt_until(expires)
    await state.update_data(wp_code=code, wp_pct=int(pct), wp_hours=hours, wp_until=until)
    n = len(audience_ids("all"))
    await m.answer(f"✅ Promokod <code>{code}</code> — {pct}%, <b>{until}</b> gacha (Toshkent vaqti).\n\n"
                   "👇 Foydalanuvchilar shunday e'lon oladi (har kim o'z tilida):")
    await m.answer(PROMO_TX["announce"]["uz"].format(code=code, pct=pct, hours=hours, until=until),
                   reply_markup=order_button("uz"))
    await m.answer(f"📢 Hammaga yuborilsinmi? — <b>{n}</b> ta foydalanuvchi",
                   reply_markup=ikb([[("✅ Hammaga yuborish", "wp:go", "success", "ok")],
                                     [("❌ Yubormaslik (kod baribir ishlaydi)", "wp:no", "danger", "cancel")]]))


@router.callback_query(F.data.in_({"wp:go", "wp:no"}))
async def weekly_promo_send(c: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(c.from_user.id):
        return
    data = await state.get_data()
    await c.answer()
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    if c.data == "wp:no" or not data.get("wp_code"):
        await c.message.answer("Yuborilmadi. Kod ishlayveradi — xohlasangiz /broadcast orqali o'zingiz e'lon qiling.")
        return
    ids = audience_ids("all")
    status = await c.message.answer(f"📤 Yuborilmoqda... 0 / {len(ids)}")
    fmt = dict(code=data["wp_code"], pct=data["wp_pct"], hours=data["wp_hours"], until=data["wp_until"])
    await state.update_data(wp_code=None)
    asyncio.create_task(run_broadcast_text(bot, ids, lambda lg: PROMO_TX["announce"][lg].format(**fmt), status))


# ------------------------------------------------------------------ 🗓 oylik aksiya (avtomatik)
MONTHS_UZ = ["YANVAR", "FEVRAL", "MART", "APREL", "MAY", "IYUN", "IYUL", "AVGUST", "SENTABR", "OKTABR", "NOYABR", "DEKABR"]
MONTHLY_DEFAULT = {"on": 1, "pct": 50, "day": 1, "time": "14:00", "hours": 24}


def monthly_cfg() -> dict:
    cfg = dict(MONTHLY_DEFAULT)
    try:
        cfg.update(json.loads(get_setting("monthly_promo") or "{}"))
    except ValueError:
        pass
    return cfg


def save_monthly_cfg(cfg: dict):
    set_setting("monthly_promo", json.dumps(cfg))


def local_now() -> datetime:
    return datetime.now() + timedelta(hours=TZ_OFFSET)


def monthly_status(cfg: dict) -> str:
    st = "✅ Yoqilgan" if cfg.get("on") else "⏸ O'chirilgan"
    fire, _ = next_monthly_fire(cfg, local_now())
    nxt = f"Keyingisi: <b>{fire:%d.%m.%Y %H:%M}</b>\n" if cfg.get("on") else ""
    return (f"🗓 <b>Oylik aksiya</b> — {st}\n{nxt}\n"
            f"Har oyning <b>{cfg['day']}-sanasi</b>, soat <b>{cfg['time']}</b> (Toshkent) da bot o'zi:\n"
            f"1) <b>{cfg['pct']}%</b> lik promokod yaratadi (masalan <code>{MONTHS_UZ[fire.month - 1]}{cfg['pct']}</code>), "
            f"<b>{cfg['hours']} soat</b> amal qiladi;\n"
            "2) hammaga o'z tilida e'lon + «Buyurtma berish» tugmasini yuboradi;\n"
            "3) sizga natijani yozadi. Bir kun oldin eslatma ham keladi.\n"
            + (f"\nOxirgi aksiya: {cfg['last']}\n" if cfg.get("last") else "")
            + "\n<b>Sozlash:</b>\n"
            "<code>/oylik 50 1 14:00</code> — 50%, har oyning 1-sanasi, 14:00\n"
            "<code>/oylik 30 15 10:00 48h</code> — 30%, 15-sana, 10:00, 48 soat\n"
            "<code>/oylik off</code> · <code>/oylik on</code> — o'chirish / yoqish\n"
            "<code>/oylik hozir</code> — shu oyning aksiyasini hoziroq boshlash")


async def start_monthly_promo(bot: Bot, cfg: dict, month_key: str, month: int):
    code = f"{MONTHS_UZ[month - 1]}{cfg['pct']}"
    expires = save_promo(code, int(cfg["pct"]), None, int(cfg["hours"]))
    set_setting("weekly_code", code)
    cfg["last"] = f"{month_key} — {code}"
    save_monthly_cfg(cfg)
    until = fmt_until(expires)
    fmt = dict(code=code, pct=cfg["pct"], hours=cfg["hours"], until=until)
    ids = audience_ids("all")
    status = None
    for aid in ADMIN_IDS:
        try:
            m = await bot.send_message(aid, f"🗓 Oylik aksiya boshlandi: <code>{code}</code> — {cfg['pct']}%, {until} gacha.\n"
                                            f"📤 Yuborilmoqda... 0 / {len(ids)}")
            status = status or m
        except Exception as e:
            logging.warning("oylik aksiya admin %s: %s", aid, e)
    if status is None:
        return
    await run_broadcast_text(bot, ids, lambda lg: PROMO_TX["announce_month"][lg].format(**fmt), status)


def next_monthly_fire(cfg: dict, ln: datetime):
    """Hali o'tkazilmagan eng yaqin aksiya vaqti (Toshkent) va uning oyi «YYYY-MM»."""
    hh, mm = (int(x) for x in cfg["time"].split(":"))
    y, mo = ln.year, ln.month
    for _ in range(3):
        fire = datetime(y, mo, int(cfg["day"]), hh, mm)
        key = f"{y}-{mo:02d}"
        done = (cfg.get("last") or "").startswith(key)
        if not done and ln < fire + timedelta(hours=12):
            return fire, key
        y, mo = (y + 1, 1) if mo == 12 else (y, mo + 1)
    return fire, key


async def check_monthly_promo(bot: Bot):
    cfg = monthly_cfg()
    if not cfg.get("on"):
        return
    ln = local_now()
    fire, key = next_monthly_fire(cfg, ln)
    if fire <= ln:  # vaqti keldi (bot o'chib qolgan bo'lsa ham 12 soat ichida boshlaydi)
        await start_monthly_promo(bot, cfg, key, fire.month)
        return
    if fire - timedelta(days=1) <= ln and cfg.get("reminded") != key:  # bir kun oldin adminga eslatma
        cfg["reminded"] = key
        save_monthly_cfg(cfg)
        for aid in ADMIN_IDS:
            try:
                await bot.send_message(aid, f"🗓 Eslatma: ertaga soat {cfg['time']} da oylik aksiya — "
                                            f"<b>{cfg['pct']}%</b>, kod <code>{MONTHS_UZ[fire.month - 1]}{cfg['pct']}</code>.\n"
                                            "O'zgartirish: /oylik · bu safar o'tkazib yuborish: <code>/oylik skip</code>")
            except Exception:
                pass


# ------------------------------------------------------------------ 🔥 bayram va sessiya avto-aksiyalari
# (kalit, oy, kun, necha kun, foiz, kod, {til: matn})
HOLIDAYS = [
    ("yangiyil", 12, 29, 5, 25, "YANGIYIL25",
     {"uz": "🎄 <b>Yangi yil aksiyasi!</b>\nBarcha slayd va ishlarga <b>−{pct}%</b> 🎁\nKod: <code>{code}</code> · {until} gacha",
      "ru": "🎄 <b>Новогодняя акция!</b>\nНа все слайды и работы <b>−{pct}%</b> 🎁\nКод: <code>{code}</code> · до {until}"}),
    ("sessiya1", 1, 10, 7, 20, "SESSIYA20",
     {"uz": "📚 <b>Sessiya aksiyasi!</b>\nImtihon oldidan slayd, referat, mustaqil ishlarga <b>−{pct}%</b> 💪\nKod: <code>{code}</code> · {until} gacha",
      "ru": "📚 <b>Акция к сессии!</b>\nСлайды, рефераты, самостоятельные <b>−{pct}%</b> 💪\nКод: <code>{code}</code> · до {until}"}),
    ("8mart", 3, 7, 2, 20, "8MART20",
     {"uz": "🌷 <b>8-mart bilan!</b> Barcha qizlar va ayollarga <b>−{pct}%</b> 💐\nKod: <code>{code}</code> · {until} gacha",
      "ru": "🌷 <b>С 8 Марта!</b> Всем девушкам <b>−{pct}%</b> 💐\nКод: <code>{code}</code> · до {until}"}),
    ("navroz", 3, 20, 3, 21, "NAVROZ21",
     {"uz": "🌱 <b>Navro'z muborak!</b> Bayram aksiyasi: <b>−{pct}%</b> 🎉\nKod: <code>{code}</code> · {until} gacha",
      "ru": "🌱 <b>С Наврузом!</b> Праздничная скидка <b>−{pct}%</b> 🎉\nКод: <code>{code}</code> · до {until}"}),
    ("sessiya2", 5, 25, 7, 20, "SESSIYA20",
     {"uz": "📚 <b>Yozgi sessiya aksiyasi!</b> Barcha ishlarga <b>−{pct}%</b> 💪\nKod: <code>{code}</code> · {until} gacha",
      "ru": "📚 <b>Акция к летней сессии!</b> На все работы <b>−{pct}%</b> 💪\nКод: <code>{code}</code> · до {until}"}),
    ("bilim", 9, 1, 3, 20, "BILIM20",
     {"uz": "🎒 <b>1-sentabr — Bilimlar kuni!</b> Yangi o'quv yiliga <b>−{pct}%</b> ✨\nKod: <code>{code}</code> · {until} gacha",
      "ru": "🎒 <b>1 сентября — День знаний!</b> К новому учебному году <b>−{pct}%</b> ✨\nКод: <code>{code}</code> · до {until}"}),
    ("ustoz", 9, 30, 2, 30, "USTOZ30",
     {"uz": "👩‍🏫 <b>Ustoz va murabbiylar kuni muborak!</b> Ustozlar uchun taqdimot, dars ishlanmasi, testlarga <b>−{pct}%</b> 💐\n"
            "Kod: <code>{code}</code> · {until} gacha",
      "ru": "👩‍🏫 <b>С Днём учителя!</b> Для преподавателей — презентации, планы уроков, тесты <b>−{pct}%</b> 💐\nКод: <code>{code}</code> · до {until}"}),
]
HOL_HOUR = 10


def hol_cfg() -> dict:
    try:
        return json.loads(get_setting("hol_cfg") or "{}")
    except Exception:
        return {}


def hol_save(c: dict):
    set_setting("hol_cfg", json.dumps(c))


def hol_next(ln: datetime):
    """Eng yaqin (hali o'tmagan) bayram: (kalit-yil, yozuv, boshlanish vaqti)."""
    best = None
    for h in HOLIDAYS:
        for y in (ln.year, ln.year + 1):
            st = datetime(y, h[1], h[2], HOL_HOUR)
            if st + timedelta(days=h[3]) > ln:
                if not best or st < best[2]:
                    best = (f"{h[0]}-{y}", h, st)
                break
    return best


async def check_holidays(bot: Bot):
    c = hol_cfg()
    if c.get("off"):
        return
    ln = local_now()
    nx = hol_next(ln)
    if not nx:
        return
    key, h, st = nx
    done = c.setdefault("done", [])
    if key in done:
        return
    if st <= ln:  # boshlandi
        done.append(key); c["done"] = done[-30:]; hol_save(c)
        if key in c.get("skip", []):
            return
        hours = max(1, int((st + timedelta(days=h[3]) - ln).total_seconds() // 3600))
        expires = save_promo(h[5], h[4], None, hours)
        until = fmt_until(expires)
        ids = audience_ids("all")
        status = None
        for aid in ADMIN_IDS:
            try:
                m = await bot.send_message(aid, f"🔥 Bayram aksiyasi boshlandi: <code>{h[5]}</code> — {h[4]}%, {until} gacha.\n📤 Yuborilmoqda... 0 / {len(ids)}")
                status = status or m
            except Exception:
                pass
        if status:
            await run_broadcast_text(bot, ids, lambda lg: (h[6].get(lg) or h[6]["uz"]).format(pct=h[4], code=h[5], until=until), status)
        return
    if st - timedelta(days=1) <= ln and c.get("reminded") != key:  # bir kun oldin — adminga
        c["reminded"] = key; hol_save(c)
        for aid in ADMIN_IDS:
            try:
                await bot.send_message(aid, f"🔥 Eslatma: ertaga {HOL_HOUR}:00 da avto-aksiya — <b>{h[0]}</b>, {h[4]}%, kod <code>{h[5]}</code>, {h[3]} kun.\n"
                                            f"Bu safar o'tkazib yuborish: <code>/bayram skip</code> · hammasini o'chirish: <code>/bayram off</code>")
            except Exception:
                pass


@router.message(Command("bayram", "holidays"))
async def bayram_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    c = hol_cfg()
    a = (command.args or "").strip().lower()
    nx = hol_next(local_now())
    if a == "off":
        c["off"] = 1
    elif a == "on":
        c["off"] = 0
    elif a == "skip" and nx:
        c.setdefault("skip", []).append(nx[0])
    hol_save(c)
    lines = [f"• {h[2]:02d}.{h[1]:02d} — <b>{h[0]}</b>: {h[4]}%, {h[3]} kun, kod <code>{h[5]}</code>" for h in HOLIDAYS]
    await m.answer("🔥 <b>Bayram/sessiya avto-aksiyalari</b>: " + ("🔴 o'chirilgan" if c.get("off") else "🟢 yoqilgan") + "\n\n"
                   + "\n".join(lines)
                   + (f"\n\n⏭ Keyingisi: <b>{nx[1][0]}</b> — {fmt_local(nx[2] - timedelta(hours=TZ_OFFSET))}"
                      + (" (o'tkazib yuboriladi)" if nx[0] in c.get("skip", []) else "") if nx else "")
                   + "\n\n<code>/bayram off</code> · <code>/bayram on</code> · <code>/bayram skip</code> — keyingisini o'tkazib yuborish")


@router.message(Command("startbonus"))
async def start_bonus_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    a = (command.args or "").strip()
    if a.isdigit():
        set_setting("start_bonus", a)
    await m.answer(f"🎁 Yangi foydalanuvchilarga start bonusi: <b>{money(start_bonus_sum())}</b>\n"
                   "O'zgartirish: <code>/startbonus 3000</code> · o'chirish: <code>/startbonus 0</code>")


@router.message(Command("oylik", "monthly"))
async def monthly_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    cfg = monthly_cfg()
    parts = (command.args or "").lower().split()
    if not parts:
        await m.answer(monthly_status(cfg))
        return
    if parts[0] in ("off", "stop", "ochir", "o'chir"):
        cfg["on"] = 0
    elif parts[0] in ("on", "yoq"):
        cfg["on"] = 1
    elif parts[0] in ("skip", "otkaz"):
        fire, key = next_monthly_fire(cfg, local_now())
        cfg["last"] = f"{key} — o'tkazib yuborildi"
        save_monthly_cfg(cfg)
        await m.answer(f"⏭ {fire:%d.%m} dagi aksiya o'tkazib yuborildi. Keyingisi odatdagidek.")
        return
    elif parts[0] in ("hozir", "now"):
        fire, key = next_monthly_fire(cfg, local_now())
        await m.answer("🚀 Oylik aksiya hoziroq boshlanmoqda... (shu sababli " + f"{fire:%d.%m} dagisi bo'lmaydi)")
        asyncio.create_task(start_monthly_promo(bot, cfg, key, local_now().month))
        return
    else:
        pct = parts[0]
        if not pct.isdigit() or not 1 <= int(pct) <= 90:
            await m.answer(monthly_status(cfg))
            return
        cfg["pct"] = int(pct)
        for t in parts[1:]:
            if re.fullmatch(r"\d{1,2}:\d{2}", t) and int(t.split(":")[0]) < 24 and int(t.split(":")[1]) < 60:
                cfg["time"] = f"{int(t.split(':')[0]):02d}:{t.split(':')[1]}"
            elif mh := re.fullmatch(r"(\d+)(h|soat|ч)", t):
                cfg["hours"] = max(1, min(int(mh.group(1)), 24 * 7))
            elif t.isdigit() and 1 <= int(t) <= 28:
                cfg["day"] = int(t)
        cfg["on"] = 1
    save_monthly_cfg(cfg)
    await m.answer("✅ Saqlandi.\n\n" + monthly_status(cfg))


async def run_broadcast_text(bot: Bot, ids, text_for, status_msg):
    """Har bir foydalanuvchiga o'z tilida matn + «Buyurtma berish» tugmasi."""
    from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramBadRequest
    ok = fail = 0
    for n, uid in enumerate(ids, 1):
        lg = L(uid)
        for attempt in range(2):
            try:
                await bot.send_message(uid, text_for(lg), reply_markup=order_button(lg))
                ok += 1
                break
            except TelegramRetryAfter as e:
                await asyncio.sleep(e.retry_after + 1)
            except (TelegramForbiddenError, TelegramBadRequest):
                mark_blocked(uid)
                fail += 1
                break
            except Exception as e:
                logging.warning("Promo e'lon %s: %s", uid, e)
                fail += 1
                break
        else:
            fail += 1
        await asyncio.sleep(0.05)  # ~20 xabar/soniya — Telegram limitidan past
        if n % 50 == 0:
            try:
                await status_msg.edit_text(f"📤 Yuborilmoqda... {n} / {len(ids)}")
            except Exception:
                pass
    set_setting("last_bc_ts", datetime.now().strftime("%Y-%m-%d %H:%M"))
    set_setting("last_broadcast", f"{datetime.now() + timedelta(hours=TZ_OFFSET):%d.%m %H:%M} — promokod: {ok} ta yetkazildi, {fail} ta yo'q")
    await status_msg.edit_text(f"✅ <b>E'lon yuborildi!</b>\n\n📨 Yetkazildi: <b>{ok}</b>\n🚫 Yetkazilmadi: <b>{fail}</b>")


PROMO_ST = {"new": "🆕 to'lov kutilmoqda", "quote": "💬 narx kutilmoqda", "paid": "🧾 chek tekshirilmoqda",
            "work": "⚙️ ishda", "done": "✅ bajarildi", "rejected": "❌ rad etildi"}


async def promo_users(m: Message, code: str):
    with db() as con:
        rows = con.execute("SELECT id, user_id, username, full_name, status, price, created_at FROM orders "
                           "WHERE UPPER(promo)=? ORDER BY id DESC LIMIT 40", (code,)).fetchall()
    if not rows:
        await m.answer(f"🎟 <code>{html.escape(code)}</code> — hali hech kim ishlatmagan.")
        return
    paid = sum(1 for r in rows if r["status"] in ("work", "done"))
    lines = [f"#{r['id']} · {PROMO_ST.get(r['status'], r['status'])} · {money(r['price'])}\n"
             f'   👤 <a href="tg://user?id={r["user_id"]}">{html.escape(r["full_name"] or "Mijoz")}</a>'
             + (f" · @{html.escape(r['username'])}" if r["username"] else "") + f" · <code>{r['user_id']}</code>"
             for r in rows]
    # rad etilgan / to'lamaganlar bilan tez bog'lanish tugmalari
    btns, seen = [], set()
    for r in rows:
        if r["status"] in ("rejected", "new", "paid") and r["user_id"] not in seen and len(btns) < 8:
            seen.add(r["user_id"])
            label = f"✉️ {(r['full_name'] or str(r['user_id']))[:18]} (#{r['id']})"
            btns.append([ibtn(label, f"au:msg:{r['user_id']}", "danger" if r["status"] == "rejected" else None)])
    await m.answer(f"🎟 <b>{html.escape(code)}</b> — kim ishlatdi: <b>{len(rows)}</b> ta buyurtma, to'langan: <b>{paid}</b>\n"
                   "Ismni bossangiz — profili ochiladi.\n\n" + "\n".join(lines)
                   + ("\n\n👇 Rad etilgan / to'lamaganlarga yozish:" if btns else ""),
                   reply_markup=InlineKeyboardMarkup(inline_keyboard=btns) if btns else None)


def _tz(ts):
    """Server vaqti (UTC) → Toshkent, 'dd.mm HH:MM'."""
    d = parse_dt(ts) if ts else None
    return (d + timedelta(hours=TZ_OFFSET)).strftime("%d.%m %H:%M") if d else "—"


async def blocked_list(m: Message):
    with db() as con:
        rows = con.execute(
            "SELECT u.user_id, u.username, u.full_name, u.joined_at, u.last_seen, u.blocked_at, u.block_why, "
            "(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.user_id) AS n, "
            "(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.user_id AND o.status IN ('work','done')) AS paid "
            "FROM users u WHERE u.blocked=1 ORDER BY COALESCE(u.blocked_at, u.last_seen) DESC").fetchall()
        total = con.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    if not rows:
        await m.answer("🚫 Hozircha hech kim bloklamagan 👍")
        return
    cnt = {}
    for r in rows:
        k = (r["block_why"] or "") or block_reason(r["user_id"])
        cnt[k] = cnt.get(k, 0) + 1
    why = "\n".join(f"  {BLOCK_WHY.get(k, k)}: <b>{v}</b>" for k, v in sorted(cnt.items(), key=lambda x: -x[1]))
    ordered = sum(1 for r in rows if r["n"])
    paid = sum(1 for r in rows if r["paid"])
    quick = 0  # kirib, 1 soat ichida chiqib ketganlar
    for r in rows:
        j, ls = parse_dt(r["joined_at"]), parse_dt(r["last_seen"])
        if j and ls and (ls - j) <= timedelta(hours=1):
            quick += 1
    lines = []
    for r in rows[:40]:
        nm = html.escape((r["full_name"] or "Mijoz")[:24])
        un = f" @{html.escape(r['username'])}" if r["username"] else ""
        ordr = f" · 📦 {r['n']} ta" + (f" (✅ {r['paid']})" if r["paid"] else "") if r["n"] else " · buyurtmasiz"
        lines.append(f'• <a href="tg://user?id={r["user_id"]}">{nm}</a>{un}{ordr}\n'
                     f"   kirdi {_tz(r['joined_at'])} · oxirgi {_tz(r['last_seen'])}"
                     + (f" · 🚫 {_tz(r['blocked_at'])}" if r["blocked_at"] else ""))
    txt = (f"🚫 <b>Bloklaganlar: {len(rows)}</b> / {total} ({len(rows) * 100 // max(total, 1)}%)\n"
           f"📦 Buyurtma berganlar: <b>{ordered}</b> · ✅ to'laganlar: <b>{paid}</b>\n"
           f"⚡ Kirib 1 soatda chiqib ketganlar: <b>{quick}</b>\n\n"
           f"🔎 <b>Taxminiy sabablar:</b>\n{why}\n"
           "<i>Bugundan boshlab blok vaqti aniq yoziladi (Telegram darhol xabar beradi).</i>\n\n" + "\n".join(lines))
    if len(rows) > 40:
        txt += f"\n… yana {len(rows) - 40} ta"
    await m.answer(txt[:4000], disable_web_page_preview=True)


@router.message(Command("namuna"))
async def namuna_cmd(m: Message, bot: Bot, command: CommandObject = None):
    """/namuna — to'lov kutayotgan barcha slayd buyurtmalariga 1 slayd namuna; /namuna 12 — faqat #12 ga."""
    if not is_admin(m.from_user.id):
        return
    arg = ((command.args if command else "") or "").strip().lstrip("#")
    with db() as con:
        rows = (con.execute("SELECT * FROM orders WHERE id=?", (int(arg),)).fetchall() if arg.isdigit() else
                con.execute("SELECT * FROM orders WHERE status='new' AND price>0").fetchall())
    rows = [o for o in rows if SVC_GROUP.get(o["service"]) == "slides" and o["status"] == "new"]
    if not rows:
        await m.answer("👀 To'lov kutayotgan slayd buyurtmasi yo'q.")
        return
    for o in rows:
        await send_cover_preview(bot, o, L(o["user_id"]))
        await asyncio.sleep(0.3)
    await m.answer(f"👀 Namuna slayd yuborildi: {', '.join('#' + str(o['id']) for o in rows)}")


USERS_PAGE = 20


def users_page(page: int, q: str = ""):
    """👥 Barcha foydalanuvchilar ro'yxati — sahifalab (20 tadan), ixtiyoriy qidiruv bilan."""
    where, args = "", []
    if q:
        where = "WHERE u.full_name LIKE ? OR u.username LIKE ? OR CAST(u.user_id AS TEXT) LIKE ?"
        args = [f"%{q}%"] * 3
    with db() as con:
        total = con.execute(f"SELECT COUNT(*) FROM users u {where}", args).fetchone()[0]
        rows = con.execute("SELECT u.user_id, u.username, u.full_name, u.joined_at, u.blocked, "
                           "(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.user_id) AS n, "
                           "(SELECT COALESCE(SUM(price),0) FROM orders o WHERE o.user_id=u.user_id AND o.status IN ('work','done')) AS paid "
                           f"FROM users u {where} ORDER BY u.joined_at DESC LIMIT ? OFFSET ?",
                           args + [USERS_PAGE, page * USERS_PAGE]).fetchall()
    pages = max(1, (total + USERS_PAGE - 1) // USERS_PAGE)
    lines = []
    for i, r in enumerate(rows, page * USERS_PAGE + 1):
        nm = html.escape((r["full_name"] or "Mijoz")[:24])
        un = f" @{html.escape(r['username'])}" if r["username"] else ""
        tail = (f" · 📦{r['n']}" if r["n"] else "") + (f" · 💰{money(r['paid'])}" if r["paid"] else "") + (" · 🚫" if r["blocked"] else "")
        lines.append(f'{i}. <a href="tg://user?id={r["user_id"]}">{nm}</a>{un} · <code>{r["user_id"]}</code>{tail}')
    head = (f"🔎 «{html.escape(q)}» — {total} ta" if q else f"👥 <b>Barcha foydalanuvchilar</b> — {total} ta") + f" · {page + 1}/{pages} sahifa"
    text = head + "\n\n" + ("\n".join(lines) or "Hech kim topilmadi.") + \
        "\n\n<i>Kartani ochish: /kim ID · Qidirish: /users ism</i>"
    qq = q[:20]
    nav = []
    if page > 0:
        nav.append(("⬅️ Oldingi", f"us:{page - 1}:{qq}", "primary"))
    if page + 1 < pages:
        nav.append(("Keyingi ➡️", f"us:{page + 1}:{qq}", "primary"))
    rows_kb = [nav] if nav else []
    rows_kb.append([("📥 Hammasini fayl qilib olish (Excel)", "us:csv:", "success")])
    return text, ikb(rows_kb)


@router.message(Command("users", "foydalanuvchilar", "mijozlar"))
async def users_cmd(m: Message, command: CommandObject = None):
    if not is_admin(m.from_user.id):
        return
    q = ((command.args if command else "") or "").strip().lstrip("@")
    text, kb = users_page(0, q)
    await m.answer(text, reply_markup=kb, disable_web_page_preview=True)


TEL_TX = {
    "ask": {"uz": "📞 Buyurtmangiz bo'yicha siz bilan bog'lanishimiz kerak. Iltimos, pastdagi tugma orqali telefon raqamingizni yuboring 👇",
            "ru": "📞 Нам нужно связаться с вами по заказу. Пожалуйста, отправьте номер телефона кнопкой ниже 👇",
            "en": "📞 We need to contact you about your order. Please share your phone number with the button below 👇"},
    "btn": {"uz": "📞 Raqamimni yuborish", "ru": "📞 Отправить номер", "en": "📞 Share my number"},
    "ok": {"uz": "✅ Rahmat! Tez orada bog'lanamiz.", "ru": "✅ Спасибо! Скоро свяжемся.", "en": "✅ Thanks! We'll contact you soon."},
}


@router.message(F.contact)
async def got_contact(m: Message, bot: Bot):
    ct = m.contact
    if ct.user_id and ct.user_id != m.from_user.id:
        return  # faqat o'z raqami
    lang = L(m.from_user.id)
    phone = ct.phone_number if ct.phone_number.startswith("+") else "+" + ct.phone_number
    with db() as con:
        con.execute("UPDATE orders SET phone=? WHERE id=(SELECT MAX(id) FROM orders WHERE user_id=?)", (phone, m.from_user.id))
    await m.answer(TEL_TX["ok"].get(lang, TEL_TX["ok"]["uz"]), reply_markup=mkb(m.from_user.id))
    u = m.from_user
    await notify_admins(bot, f"📞 <b>Mijoz raqamini yubordi</b>\n{who_html(u.id, u.full_name, u.username)}\n☎️ <code>{html.escape(phone)}</code>")


@router.callback_query(F.data.startswith("us:"))
async def users_cb(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer()
        return
    _, pg, q = c.data.split(":", 2)
    if pg == "csv":
        await c.answer("⏳")
        import csv
        buf = io.StringIO()
        w = csv.writer(buf, delimiter=";")
        w.writerow(["ID", "Ism", "Username", "Til", "Qo'shilgan", "Oxirgi faollik", "Buyurtmalar", "To'lagan (so'm)", "Bonus", "Bloklagan"])
        with db() as con:
            for r in con.execute("SELECT u.*, (SELECT COUNT(*) FROM orders o WHERE o.user_id=u.user_id) AS n, "
                                 "(SELECT COALESCE(SUM(price),0) FROM orders o WHERE o.user_id=u.user_id AND o.status IN ('work','done')) AS paid "
                                 "FROM users u ORDER BY u.joined_at DESC"):
                k = r.keys()
                w.writerow([r["user_id"], r["full_name"] or "", ("@" + r["username"]) if r["username"] else "",
                            r["lang"] if "lang" in k else "", r["joined_at"] or "", r["last_seen"] if "last_seen" in k else "",
                            r["n"], r["paid"], r["bonus"] if "bonus" in k else 0, "ha" if r["blocked"] else ""])
        data = ("\ufeff" + buf.getvalue()).encode("utf-8")  # Excel o'zbekcha harflarni to'g'ri ochishi uchun
        await c.message.answer_document(BufferedInputFile(data, f"foydalanuvchilar_{local_now():%Y-%m-%d}.csv"),
                                        caption="👥 Barcha foydalanuvchilar — Excel'da ochiladi")
        return
    await c.answer()
    text, kb = users_page(int(pg), q)
    try:
        await c.message.edit_text(text, reply_markup=kb, disable_web_page_preview=True)
    except Exception:
        pass


@router.message(Command("yangi", "new"))
async def new_users_cmd(m: Message, command: CommandObject = None):
    """/yangi — oxirgi 15 ta kirgan odam (ism, @username, vaqt, profilga havola); /yangi 30 — 30 ta."""
    if not is_admin(m.from_user.id):
        return
    arg = ((command.args if command else "") or "").strip()
    n = min(int(arg), 60) if arg.isdigit() else 15
    with db() as con:
        rows = con.execute("SELECT u.user_id, u.username, u.full_name, u.joined_at, u.blocked, "
                           "(SELECT COUNT(*) FROM orders o WHERE o.user_id=u.user_id) AS n "
                           "FROM users u ORDER BY u.joined_at DESC LIMIT ?", (n,)).fetchall()
    if not rows:
        await m.answer("Hali hech kim yo'q.")
        return
    lines = []
    for r in rows:
        nm = html.escape((r["full_name"] or "Mijoz")[:26])
        un = f" @{html.escape(r['username'])}" if r["username"] else ""
        tail = (f" · 📦 {r['n']}" if r["n"] else "") + (" · 🚫" if r["blocked"] else "")
        lines.append(f'• <a href="tg://user?id={r["user_id"]}">{nm}</a>{un} — {_tz(r["joined_at"])}{tail}')
    kb = ikb([[(f"👤 {(r['full_name'] or str(r['user_id']))[:24]}", f"au:card:{r['user_id']}", None)] for r in rows[:10]])
    await m.answer(f"🆕 <b>Oxirgi {len(rows)} ta kirgan</b> (ismni bossangiz — profili ochiladi):\n\n" + "\n".join(lines),
                   reply_markup=kb, disable_web_page_preview=True)


@router.message(Command("blok", "blocked"))
async def blocked_cmd(m: Message):
    if is_admin(m.from_user.id):
        await blocked_list(m)


@router.message(Command("promos"))
async def promo_list(m: Message, command: CommandObject = None):
    if not is_admin(m.from_user.id):
        return
    arg = ((command.args if command else "") or "").strip().upper()
    if arg:
        await promo_users(m, arg)
        return
    with db() as con:
        rows = con.execute("SELECT * FROM promos ORDER BY active DESC, created_at DESC LIMIT 30").fetchall()
    if not rows:
        await m.answer("Promokodlar yo'q. Yaratish: <code>/promo KOD FOIZ [SONI]</code>")
        return
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    lines = [f"{'🟢' if r['active'] and (r['uses_left'] is None or r['uses_left'] > 0) and not (r['expires_at'] and r['expires_at'] <= now) else '⚪️'} "
             f"<code>{html.escape(r['code'])}</code> — {r['percent']}% · ishlatildi {r['used']}"
             + (f" · qoldi {r['uses_left']}" if r["uses_left"] is not None else " · cheksiz")
             + (f" · ⏰ {fmt_until(r['expires_at'])} gacha" if r["expires_at"] else "") for r in rows]
    await m.answer("🎟 <b>Promokodlar</b>\n\n" + "\n".join(lines)
                   + "\n\n👥 Kim ishlatganini ko'rish: <code>/promos KOD</code> (masalan <code>/promos "
                   + html.escape(rows[0]["code"]) + "</code>)"
                   + "\n➕ <code>/promo KOD FOIZ [SONI] [24h]</code> · ⚡ haftalik + e'lon: <code>/haftalik 15</code>")


@router.message(Command("delpromo"))
async def promo_delete(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    code = (command.args or "").strip().upper()
    with db() as con:
        cur = con.execute("UPDATE promos SET active=0 WHERE code=?", (code,))
    await m.answer(f"⚪️ {html.escape(code)} o'chirildi." if cur.rowcount else "Bunday promokod yo'q.")


@router.message(Command("aksiya"))
async def aksiya_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip()
    key = "aksiya"
    first, _, rest = arg.partition(" ")
    if first.lower() in LANGS:  # /aksiya ru Текст — faqat shu til uchun
        key, arg = f"aksiya_{first.lower()}", rest.strip()
    if not arg:
        cur = get_setting(key)
        await m.answer("Joriy aksiya matni («🎁 Bonus va aksiyalar» bo'limida chiqadi):\n\n"
                       + (cur or "<i>yo'q</i>") + "\n\nO'rnatish: <code>/aksiya matn</code> (hamma tilga)\n"
                       "Til bo'yicha: <code>/aksiya ru Текст</code> · <code>/aksiya en Text</code>\n"
                       "O'chirish: <code>/aksiya off</code> yoki <code>/aksiya ru off</code>")
        return
    if arg.lower() == "off":
        set_setting(key, None)
        await m.answer("Aksiya o'chirildi.")
        return
    set_setting(key, html.escape(arg[:600]))
    await m.answer("✅ Aksiya saqlandi. Mijozlar «🎁 Bonus va aksiyalar» bo'limida ko'radi.")


@router.message(Command("addbonus"))
async def addbonus_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    parts = [x for x in (command.args or "").replace(",", "").split() if x.lower() not in ("id", "so'm", "som", "сум")]
    if len(parts) == 2:  # «2.000» / «20 000» kabi yozuvlar ham qabul qilinadi
        parts[1] = parts[1].replace(".", "").replace(" ", "")
    if len(parts) == 3 and parts[2].isdigit() and parts[1].lstrip("-").isdigit():  # «20 000»
        parts = [parts[0], parts[1] + parts[2]]
    if len(parts) != 2 or not parts[0].isdigit() or not parts[1].lstrip("-").isdigit() or not get_user(int(parts[0])):
        await m.answer("Bonus qo'shish/ayirish: <code>/addbonus USER_ID SUMMA</code>\n"
                       "Masalan: <code>/addbonus 123456789 10000</code> yoki <code>-5000</code>")
        return
    uid, amount = int(parts[0]), int(parts[1])
    add_bonus(uid, amount)
    await m.answer(f"✅ {uid}: balans {som(bonus_balance(uid))}")
    if amount > 0:
        try:
            await bot.send_message(uid, tr(L(uid), "bonus_gift", sum=money(amount, L(uid))))
        except Exception:
            pass


# ------------------------------------------------------------------ 🎁 bepul ishlar (Start / Professional / Premium)
TIER_RANK = {"start": 0, "pro": 1, "premium": 2}
TIER_NAME = {"start": "Start", "pro": "Professional", "premium": "Premium"}
REF_GOALS = [(5, "start"), (10, "pro"), (15, "premium")]  # nechta do'st → qaysi bepul taqdimot
REF_SUB_GOALS = [(10, "day"), (20, "week"), (30, "month"), (99, "year")]  # nechta do'st → qanday obuna sovg'a
REF_GOAL_TX = {
    "won": {"uz": "🏆 <b>Tabriklaymiz! Siz {n} ta do'stingizni taklif qildingiz.</b>\n🎁 Sovg'a: <b>1 ta bepul {tier} taqdimot</b>!\n"
                  "Buyurtma berganingizda to'lov so'ralmaydi — ish avtomatik tayyorlanadi ⚡",
            "ru": "🏆 <b>Поздравляем! Вы пригласили {n} друзей.</b>\n🎁 Подарок: <b>1 бесплатная презентация {tier}</b>!\n"
                  "При заказе оплата не нужна — работа будет готова автоматически ⚡",
            "en": "🏆 <b>Congrats! You invited {n} friends.</b>\n🎁 Gift: <b>1 free {tier} presentation</b>!\n"
                  "No payment needed when you order — it's made automatically ⚡"},
    "menu": {"uz": "🏆 <b>Do'st taklif qiling — bepul taqdimot oling:</b>\n{rows}",
             "ru": "🏆 <b>Приглашайте друзей — получайте презентацию бесплатно:</b>\n{rows}",
             "en": "🏆 <b>Invite friends — get a free presentation:</b>\n{rows}"},
    "row": {"uz": "{mark} {n} ta do'st → {tier} taqdimot", "ru": "{mark} {n} друзей → презентация {tier}",
            "en": "{mark} {n} friends → {tier} presentation"},
    "next": {"uz": "Keyingi sovg'agacha yana <b>{k}</b> ta do'st 👇", "ru": "До следующего подарка ещё <b>{k}</b> 👇",
             "en": "<b>{k}</b> more to the next gift 👇"},
}


async def check_ref_goals(bot: Bot, ref: int):
    """Taklif qilinganlar soni 5/10/15 ga yetganda — bepul Start/Pro/Premium taqdimot (har biri bir marta)."""
    u = get_user(ref)
    if not u:
        return
    invited, _ = ref_stats(ref)
    done = u["ref_goal"] or 0
    for n, tier in REF_GOALS:
        if done < n <= invited:
            with db() as con:
                if not con.execute("UPDATE users SET ref_goal=? WHERE user_id=? AND COALESCE(ref_goal,0)<?",
                                   (n, ref, n)).rowcount:
                    continue
            add_credits(ref, tier, 1)
            lang = L(ref)
            try:
                await bot.send_message(ref, REF_GOAL_TX["won"][lang].format(n=n, tier=TIER_NAME[tier]))
            except Exception as e:
                logging.info("Referal sovg'a xabari yuborilmadi: %s", e)
            await notify_admins(bot, f"🏆 Referal sovg'a: {html.escape(u['full_name'] or str(ref))} (<code>{ref}</code>) — "
                                     f"{invited} ta do'st → bepul {TIER_NAME[tier]}")
    for n, plan in REF_SUB_GOALS:  # 💎 obuna sovg'alari (har biri bir marta)
        key = f"refsub_{ref}_{n}"
        if invited < n or get_setting(key):
            continue
        set_setting(key, "1")
        s_ = activate_sub({"user_id": ref, "package": plan, "id": -int(time.time() * 1000) - n})
        lang = L(ref)
        end = fmt_local(datetime.strptime(s_["ends"], "%Y-%m-%d %H:%M")) if s_ else ""
        try:
            await bot.send_message(ref, REF_SUB_TX.get(lang, REF_SUB_TX["uz"]).format(
                n=n, name=SUB_TX["name"].get(lang, SUB_TX["name"]["uz"])[plan], end=end), message_effect_id=EFFECT_PARTY)
        except Exception as e:
            logging.info("Referal obuna xabari: %s", e)
        await notify_admins(bot, f"💎 Referal obuna: {html.escape(u['full_name'] or str(ref))} (<code>{ref}</code>) — "
                                 f"{invited} ta do'st → {SUB_TX['name']['uz'][plan]}")


REF_SUB_TX = {
    "uz": "🎉 <b>Ajoyib!</b> Siz {n} ta do'stingizni taklif qildingiz!\n💎 Sovg'a: <b>{name}</b> faollashtirildi — kuniga bir necha ish to'lovsiz.\n⏳ {end} gacha. Rahmat sizga 🤍",
    "ru": "🎉 <b>Отлично!</b> Вы пригласили {n} друзей!\n💎 Подарок: <b>{name}</b> активирована — несколько работ в день бесплатно.\n⏳ До {end}. Спасибо вам 🤍",
    "en": "🎉 <b>Awesome!</b> You invited {n} friends!\n💎 Gift: <b>{name}</b> is active — several works a day for free.\n⏳ Until {end}. Thank you 🤍",
}


def ref_goals_text(uid: int, lang: str) -> str:
    invited, _ = ref_stats(uid)
    rows = "\n".join(REF_GOAL_TX["row"][lang].format(mark="✅" if invited >= n else "▫️", n=n, tier=TIER_NAME[t])
                     for n, t in REF_GOALS)
    nxt = next((n for n, _ in REF_GOALS if n > invited), None)
    fr = {"ru": "{n} друзей", "en": "{n} friends", "ky": "{n} дос"}.get(lang, "{n} ta do'st")
    subrows = "\n".join(f"{'✅' if invited >= n else '▫️'} {fr.format(n=n)} → 💎 {SUB_TX['name'].get(lang, SUB_TX['name']['uz'])[p]}"
                         for n, p in REF_SUB_GOALS)
    return REF_GOAL_TX["menu"][lang].format(rows=rows + "\n" + subrows) + (
        "\n" + REF_GOAL_TX["next"][lang].format(k=nxt - invited) if nxt else "")
CR_TX = {
    "admin": {"uz": "👑 Admin — bepul, limitsiz", "ru": "👑 Админ — бесплатно, без лимита", "en": "👑 Admin — free, unlimited"},
    "covered": {"uz": "🎁 Bepul ish ({tier}): <b>0 so'm</b> (keyin qoladi: {left} ta)",
                "ru": "🎁 Бесплатная работа ({tier}): <b>0 сум</b> (останется: {left})",
                "en": "🎁 Free work ({tier}): <b>0</b> ({left} left after)"},
    "gone": {"uz": "Bepul ishlar tugagan", "ru": "Бесплатные работы закончились", "en": "No free works left"},
    "used_ok": {"uz": "🎁 #{oid} qabul qilindi — to'lov kerak emas! Ish hozir tayyorlanmoqda ⚡",
                "ru": "🎁 #{oid} принят — оплата не нужна! Работа уже готовится ⚡",
                "en": "🎁 #{oid} accepted — no payment needed! Your work is being prepared ⚡"},
    "left": {"uz": "\nQolgan bepul ishlar: <b>{n}</b> ta", "ru": "\nОсталось бесплатных работ: <b>{n}</b>",
             "en": "\nFree works left: <b>{n}</b>"},
    "gift": {"uz": "🎁 <b>Sizga {n} ta bepul {tier} ish berildi!</b>\nBuyurtma berganingizda to'lov so'ralmaydi — ish avtomatik tayyorlanadi.",
             "ru": "🎁 <b>Вам подарено бесплатных работ {tier}: {n}!</b>\nПри заказе оплата не нужна — работа будет готова автоматически.",
             "en": "🎁 <b>You got {n} free {tier} works!</b>\nNo payment needed when you order — the work is made automatically."},
}


def credits_of(uid: int) -> dict:
    with db() as con:
        return {r["tier"]: r["left"] for r in con.execute("SELECT tier, left FROM credits WHERE user_id=? AND left>0", (uid,))}


def add_credits(uid: int, tier: str, n: int) -> int:
    with db() as con:
        con.execute("INSERT INTO credits(user_id, tier, left) VALUES(?,?,0) ON CONFLICT(user_id, tier) DO NOTHING", (uid, tier))
        con.execute("UPDATE credits SET left=MAX(left+?, 0) WHERE user_id=? AND tier=?", (n, uid, tier))
        return con.execute("SELECT left FROM credits WHERE user_id=? AND tier=?", (uid, tier)).fetchone()[0]


def pick_credit(uid: int, pkg: str):
    """Buyurtma darajasiga yetadigan eng arzon bepul ish (paketsiz xizmatlar — Start darajasi)."""
    need = TIER_RANK.get(pkg, 0)
    have = credits_of(uid)
    ok = [t for t in TIER_RANK if have.get(t, 0) > 0 and TIER_RANK[t] >= need]
    return min(ok, key=TIER_RANK.get) if ok else None


FIRST_FREE = os.getenv("FIRST_FREE", "1") == "1"  # 🎁 birinchi slayd bepul (Start/Oddiy, 1 marta)
FF_TX = {
    "line": {"uz": "🎁 Birinchi slayd — sovg'a: <b>0 so'm</b>", "ru": "🎁 Первая презентация — в подарок: <b>0 сум</b>",
             "en": "🎁 First presentation — a gift: <b>0</b>", "ky": "🎁 Биринчи презентация — белек: <b>0 сом</b>"},
    "gone": {"uz": "Birinchi bepul slayd allaqachon ishlatilgan", "ru": "Бесплатная первая презентация уже использована",
             "en": "Your free first presentation was already used", "ky": "Биринчи акысыз презентация колдонулган"},
    "up": {"uz": "🎁 Bu birinchi slaydingiz edi — sovg'a!\n\nYoqdimi? <b>Professional</b> va <b>Premium 3D</b> dizaynlar bundan ham chiroyli: "
                 "animatsiya, diagrammalar, nutq matni. «✨ Buyurtmalar uchun» tugmasidan sinab ko'ring 👇",
           "ru": "🎁 Это была ваша первая презентация — в подарок!\n\nПонравилось? Дизайны <b>Professional</b> и <b>Premium 3D</b> ещё красивее: "
                 "анимация, диаграммы, текст выступления. Попробуйте через кнопку «✨ Для заказов» 👇",
           "en": "🎁 That was your first presentation — a gift!\n\nLike it? <b>Professional</b> and <b>Premium 3D</b> designs look even better: "
                 "animation, charts, speech text. Try them via «✨ For orders» 👇",
           "ky": "🎁 Бул сиздин биринчи презентацияңыз эле — белек!\n\nЖактыбы? <b>Professional</b> жана <b>Premium 3D</b> дизайндар андан да кооз. "
                 "«✨ Буйрутмалар үчүн» баскычы аркылуу байкап көрүңүз 👇"},
}


def first_free_ok(uid: int, data: dict) -> bool:
    """Hech qachon pul to'lamagan, bepulni olmagan odam (talaba yoki ustoz): Start/Oddiy slayd, 1 dona."""
    if not FIRST_FREE or is_admin(uid) or get_setting(f"ff_{uid}"):
        return False
    if data.get("svc") not in ("taqdimot", "dars") or (data.get("pkg") or "") not in ("oddiy", "start"):
        return False
    if data.get("qty", 1) != 1 or data.get("deadline") == "urgent":
        return False
    with db() as con:
        return not con.execute("SELECT 1 FROM orders WHERE user_id=? AND price>0 AND status IN ('work','done') LIMIT 1",
                               (uid,)).fetchone()


def take_credit(uid: int, tier: str) -> bool:
    with db() as con:
        return con.execute("UPDATE credits SET left=left-1 WHERE user_id=? AND tier=? AND left>0", (uid, tier)).rowcount == 1


def find_user(arg: str):
    """USER_ID yoki @username bo'yicha foydalanuvchi."""
    arg = arg.strip().lstrip("@")
    with db() as con:
        if arg.isdigit():
            return con.execute("SELECT * FROM users WHERE user_id=?", (int(arg),)).fetchone()
        return con.execute("SELECT * FROM users WHERE lower(username)=lower(?)", (arg,)).fetchone()


@router.message(Command("addstart", "addpro", "addprofessional", "addpremium"))
async def addcredit_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    tier = {"addstart": "start", "addpro": "pro", "addprofessional": "pro", "addpremium": "premium"}[command.command.lower()]
    parts = (command.args or "").split()
    user = find_user(parts[0]) if parts else None
    n = parts[1] if len(parts) > 1 else "1"
    if not user or not n.lstrip("-").isdigit() or int(n) == 0:
        await m.answer(f"🎁 Bepul <b>{TIER_NAME[tier]}</b> ish berish:\n<code>/{command.command} USER_ID</code> — 1 ta\n"
                       f"<code>/{command.command} USER_ID 5</code> — 5 ta\n<code>/{command.command} @username 3</code>\n"
                       f"<code>/{command.command} USER_ID -2</code> — 2 tasini olib qo'yish\n\n"
                       "Foydalanuvchi botga kamida bir marta /start bosgan bo'lishi kerak. Ko'rish: <code>/credits USER_ID</code>")
        return
    uid, n = user["user_id"], int(n)
    left = add_credits(uid, tier, n)
    name = html.escape(user["full_name"] or str(uid))
    await m.answer(f"✅ {name} (<code>{uid}</code>): {TIER_NAME[tier]} — <b>{left}</b> ta bepul ish")
    if n > 0:
        ul = L(uid)
        try:
            await bot.send_message(uid, CR_TX["gift"][ul].format(n=n, tier=TIER_NAME[tier]), reply_markup=MAIN_KBS[ul])
        except Exception:
            await m.answer("⚠️ Foydalanuvchiga xabar yetmadi (botni bloklagan bo'lishi mumkin), lekin bepul ishlar qo'shildi.")


@router.message(Command("bepulyoq", "nofree", "bepulha", "yesfree"))
async def nofree_cmd(m: Message, command: CommandObject):
    """Admin: /bepulyoq ID — shu odamga «birinchi slayd bepul» berilmaydi; /bepulha ID — qaytarish."""
    if not is_admin(m.from_user.id):
        return
    on = command.command.lower() in ("bepulha", "yesfree")
    user = find_user(command.args or "") if (command.args or "").strip() else None
    if not user:
        await m.answer("🚫 Birinchi bepul slaydni o'chirish: <code>/bepulyoq USER_ID</code>\n"
                       "↩️ Qaytarish: <code>/bepulha USER_ID</code>")
        return
    uid = user["user_id"]
    set_setting(f"ff_{uid}", None if on else "no")
    have = credits_of(uid)
    extra = []
    if bonus_balance(uid):
        extra.append(f"🎁 Bonus balansi: {som(bonus_balance(uid))} — olib qo'yish: <code>/addbonus {uid} -{bonus_balance(uid)}</code>")
    if have:
        extra.append("🎟 Bepul ishlari: " + ", ".join(f"{TIER_NAME[t]} {n}" for t, n in have.items())
                     + f" — olib qo'yish: <code>/addstart {uid} -1</code> va h.k.")
    await m.answer(f"{'↩️' if on else '🚫'} {html.escape(user['full_name'] or str(uid))} (<code>{uid}</code>): "
                   + ("birinchi bepul slayd qaytarildi." if on else "birinchi bepul slayd <b>berilmaydi</b> — to'liq narx so'raladi.")
                   + ("\n\n" + "\n".join(extra) if extra else "\nBonus va bepul ishlari yo'q."))


@router.message(Command("credits", "bepul"))
async def credits_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        have = credits_of(m.from_user.id)
        if have:
            await m.answer("🎁 " + ", ".join(f"{TIER_NAME[t]}: <b>{n}</b>" for t, n in have.items()))
        return
    arg = (command.args or "").strip()
    if arg:
        user = find_user(arg)
        if not user:
            await m.answer("Foydalanuvchi topilmadi")
            return
        have = credits_of(user["user_id"])
        await m.answer(f"🎁 <code>{user['user_id']}</code>: " + (", ".join(f"{TIER_NAME[t]} {n}" for t, n in have.items()) or "bepul ish yo'q"))
        return
    with db() as con:
        rows = con.execute("SELECT c.user_id, c.tier, c.left, u.full_name FROM credits c LEFT JOIN users u USING(user_id) "
                           "WHERE c.left>0 ORDER BY c.user_id").fetchall()
    await m.answer("🎁 <b>Bepul ishlar</b>\n" + ("\n".join(f"• {html.escape(r['full_name'] or '')} <code>{r['user_id']}</code> — "
                                                         f"{TIER_NAME[r['tier']]}: {r['left']}" for r in rows) or "Hech kimda yo'q"))


# ------------------------------------------------------------------ 👥 guruh buyurtmasi
def group_kb(lang: str):
    return ikb([[("2", "grp:n:2", None), ("3", "grp:n:3", "primary"), ("5", "grp:n:5", "success"), ("10", "grp:n:10", "success")],
                [(fx(lang, "grp_other"), "grp:other", None)],
                [(b(lang, "back"), "grp:back", "danger", "cancel")]])


@router.callback_query(Order.confirm, F.data == "grp:start")
async def group_start(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    (n2, p2), (n1, p1) = GROUP_RULES[0], GROUP_RULES[1]
    await state.set_state(Order.group)
    await c.message.answer(fx(lang, "grp_ask", n1=n1, p1=p1, n2=n2, p2=p2), reply_markup=group_kb(lang))
    await c.answer()


@router.callback_query(StateFilter(Order.group, Order.gtopics, Order.confirm), F.data.in_({"grp:back", "grp:off", "grp:skip"}))
async def group_back(c: CallbackQuery, state: FSMContext):
    if c.data == "grp:off":
        await state.update_data(qty=1, group_topics="")
    await c.answer()
    await show_confirm(c.message, state)


@router.callback_query(Order.group, F.data == "grp:other")
async def group_other(c: CallbackQuery):
    await c.message.answer(fx(L(c.from_user.id), "grp_custom"))
    await c.answer()


async def group_set(m: Message, state: FSMContext, qty: int, lang: str):
    await state.update_data(qty=qty)
    await state.set_state(Order.gtopics)
    await m.answer(fx(lang, "grp_topics"), reply_markup=ikb([[(b(lang, "skip"), "grp:skip", "primary")]]))


@router.callback_query(Order.group, F.data.startswith("grp:n:"))
async def group_pick(c: CallbackQuery, state: FSMContext):
    await c.answer()
    await group_set(c.message, state, int(c.data.split(":")[2]), L(c.from_user.id))


@router.message(Order.group, F.text, ~F.text.startswith("/"))
async def group_custom(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    n = "".join(ch for ch in m.text if ch.isdigit())
    if not n or not 2 <= int(n) <= 50:
        await m.answer(fx(lang, "grp_custom"))
        return
    await group_set(m, state, int(n), lang)


@router.message(Order.gtopics, F.text, ~F.text.startswith("/"))
async def group_topics(m: Message, state: FSMContext):
    await state.update_data(group_topics=m.text.strip()[:1500])
    await show_confirm(m, state)


# ------------------------------------------------------------------ ⭐ baho va sharhlar
def stars_kb(oid: int):
    return ikb([[(f"{n}⭐", f"rv:s:{oid}:{n}", "success" if n >= 4 else None) for n in range(1, 6)]])


async def ask_review(bot: Bot, o):
    try:
        await bot.send_message(o["user_id"], fx(L(o["user_id"]), "rv_ask", oid=o["id"]), reply_markup=stars_kb(o["id"]))
    except Exception as e:
        logging.info("Baho so'ralmadi: %s", e)


def get_review(oid: int):
    with db() as con:
        return con.execute("SELECT * FROM reviews WHERE order_id=?", (oid,)).fetchone()


@router.callback_query(F.data.startswith("rv:s:"))
async def review_stars(c: CallbackQuery, state: FSMContext):
    _, _, oid, n = c.data.split(":")
    oid, n = int(oid), int(n)
    o = get_order(oid)
    lang = L(c.from_user.id)
    if not o or o["user_id"] != c.from_user.id or not 1 <= n <= 5:
        await c.answer()
        return
    with db() as con:
        con.execute("INSERT INTO reviews(order_id, user_id, stars, created_at) VALUES(?,?,?,?) "
                    "ON CONFLICT(order_id) DO UPDATE SET stars=excluded.stars",
                    (oid, c.from_user.id, n, datetime.now().strftime("%Y-%m-%d %H:%M")))
    await c.answer("⭐" * n)
    try:
        await c.message.edit_text(fx(lang, "rv_ask", oid=oid) + "\n\n" + "⭐" * n)
    except Exception:
        pass
    await state.set_state(Review.text)
    await state.update_data(rv_oid=oid)
    await c.message.answer(fx(lang, "rv_comment"), reply_markup=ikb([[(b(lang, "skip"), f"rv:skip:{oid}", "primary")]]))


@router.message(Review.text, F.text, ~F.text.startswith("/"))
async def review_text(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    oid = (await state.get_data()).get("rv_oid")
    await state.clear()
    with db() as con:
        con.execute("UPDATE reviews SET text=? WHERE order_id=?", (m.text.strip()[:700], oid))
    rv = get_review(oid)
    if rv and rv["stars"] >= 4 and (channel_url() or NAMUNA_CHAT):
        await m.answer(fx(lang, "rv_consent"), reply_markup=ikb([[(fx(lang, "rv_yes"), f"rv:c:{oid}:1", "success"),
                                                                 (fx(lang, "rv_no"), f"rv:c:{oid}:0", None)]]))
    else:
        await review_finish(m, m.bot, oid, lang)


@router.callback_query(F.data.startswith("rv:skip:"))
async def review_skip(c: CallbackQuery, state: FSMContext, bot: Bot):
    await state.clear()
    await c.answer()
    await review_finish(c.message, bot, int(c.data.split(":")[2]), L(c.from_user.id))


@router.callback_query(F.data.startswith("rv:c:"))
async def review_consent(c: CallbackQuery, bot: Bot):
    _, _, oid, yes = c.data.split(":")
    with db() as con:
        con.execute("UPDATE reviews SET consent=? WHERE order_id=? AND user_id=?", (int(yes), int(oid), c.from_user.id))
    await c.answer()
    await review_finish(c.message, bot, int(oid), L(c.from_user.id))


async def review_finish(m: Message, bot: Bot, oid: int, lang: str):
    rv, o = get_review(oid), get_order(oid)
    if not rv or not o:
        return
    await m.answer(fx(lang, "rv_thanks") if rv["stars"] >= 4 else fx(lang, "rv_low"))
    who = f"@{o['username']}" if o["username"] else html.escape(o["full_name"] or "")
    head = ("⭐" * rv["stars"]) + f" — #{oid} {service_label(o)}\n👤 {who}"
    body = f"\n\n«{html.escape(rv['text'])}»" if rv["text"] else ""
    if rv["stars"] <= 3:
        head = "⚠️ <b>Past baho!</b> Mijoz bilan bog'laning.\n" + head
    kb = None
    if rv["stars"] >= 4 and rv["text"] and rv["consent"] and (channel_url() or NAMUNA_CHAT):
        kb = ikb([[("📢 Otzivlarga joylash", f"adm:rvpub:{oid}", "success")]])
    elif rv["stars"] >= 4 and rv["text"] and not rv["consent"]:
        body += "\n<i>(mijoz kanalga joylashga rozi emas)</i>"
    await notify_admins(bot, head + body, kb)


def channel_chat() -> str:
    url = channel_url()
    return "@" + url.rstrip("/").split("/")[-1] if url else ""


def order_button(lang: str = "uz"):
    return InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=fx(lang, "post_btn"), url=f"https://t.me/{BOT_USERNAME}?start=kanal", style="success")]])


async def publish_review(c: CallbackQuery, bot: Bot, oid: int):
    rv, o = get_review(oid), get_order(oid)
    if not rv or not rv["consent"] or not rv["text"]:
        await c.message.answer("Bu sharhni joylab bo'lmaydi (rozilik yoki matn yo'q).")
        return
    if rv["published"]:
        await c.message.answer("Bu sharh allaqachon kanalda.")
        return
    name = (o["full_name"] or "").split()[0] if o["full_name"] else "Mijoz"
    text = (f"{'⭐' * rv['stars']}\n\n«{html.escape(rv['text'])}»\n\n— <b>{html.escape(name)}</b>, "
            f"{html.escape(service_label(o).replace("Do'kon: ", ''))}\n\n#otziv · 💜 Birzumda Tayyorla")
    try:
        if NAMUNA_CHAT:
            await bot.send_message(NAMUNA_CHAT, text, message_thread_id=await nam_thread(bot, NAMUNA_REVIEWS),
                                   reply_markup=order_button())
        if channel_url():
            await bot.send_message(channel_chat(), text, reply_markup=order_button())
    except Exception as e:
        await c.message.answer(f"❌ Kanalga yuborilmadi: {html.escape(str(e))[:200]}\n"
                               "Botni kanalga <b>admin</b> qilib qo'shing (xabar yuborish huquqi bilan).")
        return
    with db() as con:
        con.execute("UPDATE reviews SET published=1 WHERE order_id=?", (oid,))
    await c.message.answer("✅ Sharh kanalga joylandi!")


@router.message(Command("reviews", "sharhlar"))
async def reviews_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT * FROM reviews ORDER BY created_at DESC LIMIT 10").fetchall()
        avg = con.execute("SELECT AVG(stars), COUNT(*) FROM reviews").fetchone()
    if not rows:
        await m.answer("Hali sharhlar yo'q.")
        return
    lines = [f"{'⭐' * r['stars']} #{r['order_id']}" + (f" — {html.escape(r['text'][:80])}" if r["text"] else "")
             + (" 📢" if r["published"] else "") for r in rows]
    await m.answer(f"⭐ <b>Sharhlar</b> · o'rtacha {avg[0]:.1f} ({avg[1]} ta)\n\n" + "\n".join(lines))


# ------------------------------------------------------------------ 📦 tayyor ishlar do'koni
def shop_items(active_only=True):
    with db() as con:
        q = "SELECT * FROM shop" + (" WHERE active=1" if active_only else "") + " ORDER BY id DESC LIMIT 40"
        return con.execute(q).fetchall()


def shop_item(sid: int):
    with db() as con:
        return con.execute("SELECT * FROM shop WHERE id=?", (sid,)).fetchone()


def shop_list_kb(lang: str):
    rows = [[(f"{it['title'][:40]} — {money(it['price'], lang)}", f"shop:i:{it['id']}", "primary")] for it in shop_items()]
    return ikb(rows) if rows else None


@router.message(F.text.in_(btn_texts("shop")))
@router.message(Command("tayyor", "shop"))
async def shop_menu(m: Message):
    lang = L(m.from_user.id)
    if m.text and m.text.startswith("/shop") and is_admin(m.from_user.id):
        await shop_admin_list(m)
        return
    kb = shop_list_kb(lang)
    await m.answer(fx(lang, "shop_title") if kb else fx(lang, "shop_empty"), reply_markup=kb)


@router.callback_query(F.data.startswith("shop:"))
async def shop_cb(c: CallbackQuery, state: FSMContext, bot: Bot):
    lang = L(c.from_user.id)
    _, act, *rest = c.data.split(":")
    await c.answer()
    if act == "list":
        kb = shop_list_kb(lang)
        await c.message.answer(fx(lang, "shop_title") if kb else fx(lang, "shop_empty"), reply_markup=kb)
        return
    it = shop_item(int(rest[0]))
    if not it or not it["active"]:
        await c.message.answer(fx(lang, "shop_empty"))
        return
    if act == "i":
        rows = [[(fx(lang, "shop_buy"), f"shop:b:{it['id']}", "success", "money")]]
        if it["preview_id"]:
            rows.append([(fx(lang, "shop_prev"), f"shop:p:{it['id']}", "primary")])
        rows.append([(fx(lang, "shop_back"), "shop:list", None)])
        await c.message.answer(fx(lang, "shop_item", title=html.escape(it["title"]), price=money(it["price"], lang)),
                               reply_markup=ikb(rows))
    elif act == "p" and it["preview_id"]:
        img = await watermark(bot, it["preview_id"])
        await c.message.answer_photo(BufferedInputFile(img, "namuna.jpg"),
                                     reply_markup=ikb([[(fx(lang, "shop_buy"), f"shop:b:{it['id']}", "success", "money")]]))
    elif act == "b":
        data = {"aud": "s", "svc": "shop", "pkg": "", "price": it["price"], "full_price": it["price"], "topic": it["title"],
                "deadline": "normal", "files": [], "brief": [], "shop_id": it["id"]}
        oid = create_order(data, c.from_user)
        await state.clear()
        await state.set_state(Order.cheque)
        await state.update_data(order_id=oid)
        await c.message.answer(payment_text(oid, it["price"], lang), reply_markup=mkb(c.from_user.id))
        await notify_admins(bot, f"🛒 <b>Do'kon</b>: #{oid} «{html.escape(it['title'])}» — {money(it['price'])}\n"
                                 f"👤 {html.escape(c.from_user.full_name)} · to'lov kutilmoqda")


async def deliver_shop(bot: Bot, o):
    it = shop_item(o["shop_id"]) if o["shop_id"] else None
    lang = L(o["user_id"])
    set_status(o["id"], "done")
    if not it:
        await notify_admins(bot, f"⚠️ #{o['id']} do'kon mahsuloti topilmadi — faylni qo'lda yuboring.")
        return
    await bot.send_message(o["user_id"], fx(lang, "shop_paid"))
    if it["file_type"] == "photo":
        await bot.send_photo(o["user_id"], it["file_id"], caption=tr(lang, "file_cap", oid=o["id"]))
    else:
        await bot.send_document(o["user_id"], it["file_id"], caption=tr(lang, "file_cap", oid=o["id"]))
    with db() as con:
        con.execute("UPDATE shop SET sold=sold+1 WHERE id=?", (it["id"],))
    await ask_review(bot, o)


@router.message(F.document | F.photo, F.caption.regexp(r"^/(sell|preview)\b"))
async def shop_admin_upload(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = m.caption.split(maxsplit=2)
    if parts[0] == "/preview":
        if len(parts) < 2 or not parts[1].isdigit() or not m.photo or not shop_item(int(parts[1])):
            await m.answer("Namuna qo'shish: rasm yuboring, izohiga <code>/preview ID</code> yozing.")
            return
        with db() as con:
            con.execute("UPDATE shop SET preview_id=? WHERE id=?", (m.photo[-1].file_id, int(parts[1])))
        await m.answer(f"✅ #{parts[1]} uchun namuna rasmi saqlandi (mijozga «NAMUNA» belgisi bilan ko'rinadi).")
        return
    if len(parts) < 3 or not parts[1].isdigit():
        await m.answer("Tayyor ish qo'shish: faylni yuboring, izohiga yozing:\n<code>/sell 15000 Sun'iy intellekt — slayd, 12 slayd</code>")
        return
    fid, ftype = (m.document.file_id, "doc") if m.document else (m.photo[-1].file_id, "photo")
    with db() as con:
        cur = con.execute("INSERT INTO shop(title, price, file_id, file_type, created_at) VALUES(?,?,?,?,?)",
                          (parts[2][:120], int(parts[1]), fid, ftype, datetime.now().strftime("%Y-%m-%d %H:%M")))
    await m.answer(f"✅ Do'konga qo'shildi: #{cur.lastrowid} «{html.escape(parts[2][:120])}» — {money(int(parts[1]))}\n"
                   f"Namuna rasmi: rasm yuborib, izohiga <code>/preview {cur.lastrowid}</code> yozing.\nRo'yxat: /dokon")


@router.message(Command("dokon_ai"))
async def shop_ai_cmd(m: Message, command: CommandObject, bot: Bot):
    """🛒 Do'konni kengaytirish: AI ommabop mavzularda tayyor slaydlar yasab, do'konga qo'yadi.
    /dokon_ai 12000 Mavzu 1; Mavzu 2; ...   (mavzu yozilmasa — AI o'zi 5 ta ommabop mavzu tanlaydi)"""
    if not is_admin(m.from_user.id):
        return
    a = (command.args or "").strip()
    mm = re.match(r"(\d{3,7})\s*(.*)", a, re.S)
    if not mm:
        await m.answer("🛒 <b>Do'konga AI tayyor ishlar</b>\n\n<code>/dokon_ai 12000 Amir Temur davlati; Fotosintez; Suv aylanishi</code>\n"
                       "yoki faqat narx: <code>/dokon_ai 12000</code> — AI 5 ta ommabop mavzuni o'zi tanlaydi.\n"
                       "Har biri ~1–3 daqiqa, AI xarajati ~1–2 ming so'm. Ism-familiyasiz (titul bo'sh).")
        return
    price, rest = int(mm.group(1)), mm.group(2)
    topics = [t.strip() for t in re.split(r"[;\n]+", rest) if len(t.strip()) >= 3][:10]
    if not topics:
        raw = await agent_ask("Faqat ro'yxat, har qatorda bitta mavzu, raqamsiz.",
                              "O'zbekistonda maktab o'quvchilari va talabalar eng ko'p taqdimot qiladigan 5 ta mavzu (har xil fanlardan), "
                              "o'zbek tilida, har biri 3–7 so'z.", 300)
        topics = [t.strip(" -•0123456789.)") for t in raw.splitlines() if len(t.strip()) >= 3][:5]
    if not topics:
        await m.answer("Mavzu topilmadi — mavzularni o'zingiz yozing.")
        return
    await m.answer(f"⏳ {len(topics)} ta tayyor ish yasalmoqda… tayyor bo'lganini yuborib boraman.")

    class _R(dict):
        def keys(self):
            return super().keys()

    async def _go():
        for t in topics:
            o = _R(id=0, user_id=m.from_user.id, audience="s", service="taqdimot", package="pro", topic=t, details="",
                   brief=json.dumps([["slides", "12"]]), files="[]", turtle="", qty=1, deadline="normal")
            try:
                name, data, _ = await asyncio.wait_for(AG.generate(bot, o, "Taqdimot", "uz"), timeout=900)
                msg = await bot.send_document(m.from_user.id, BufferedInputFile(data, name), caption=f"🛒 {html.escape(t)}")
                prev = await bot.send_photo(m.from_user.id, BufferedInputFile(await asyncio.to_thread(AG.cover_preview, o, "uz"), "p.jpg"))
                with db() as con:
                    cur = con.execute("INSERT INTO shop(title, price, file_id, file_type, preview_id, created_at) VALUES(?,?,?,?,?,?)",
                                      (f"{t[:100]} — slayd", price, msg.document.file_id, "doc", prev.photo[-1].file_id,
                                       datetime.now().strftime("%Y-%m-%d %H:%M")))
                await m.answer(f"✅ Do'konga qo'shildi: #{cur.lastrowid} «{html.escape(t)}» — {money(price)}")
            except Exception as e:
                logging.warning("dokon_ai %s: %s", t, e)
                await m.answer(f"⚠️ «{html.escape(t)}» yasalmadi: {html.escape(str(e)[:120])}")
        await m.answer("🛒 Tayyor. Ro'yxat: /dokon")
    asyncio.create_task(_go())


async def shop_admin_list(m: Message):
    rows = shop_items(active_only=False)
    if not rows:
        await m.answer("Do'kon bo'sh. Qo'shish: fayl + izoh <code>/sell 15000 Nomi</code>")
        return
    lines = [f"{'🟢' if r['active'] else '⚪️'} #{r['id']} {html.escape(r['title'][:50])} — {money(r['price'])} · "
             f"sotildi {r['sold']}" + (" · 👀" if r["preview_id"] else "") for r in rows]
    await m.answer("📦 <b>Do'kon</b>\n\n" + "\n".join(lines) + "\n\nO'chirish: <code>/delshop ID</code>")


@router.message(Command("dokon"))
async def dokon_cmd(m: Message):
    if is_admin(m.from_user.id):
        await shop_admin_list(m)


@router.message(Command("ochir", "delorder"))
async def ochir_cmd(m: Message, command: CommandObject):
    """Admin: /ochir 1 2 — sinov buyurtmalarini butunlay o'chirish (tasdiq bilan)."""
    if not is_admin(m.from_user.id):
        return
    args = (command.args or "").lower().strip()
    if args in ("men", "mening", "meniki", "my", "admin", "test", "sinov"):
        with db() as con:
            ph = ",".join("?" * len(ADMIN_IDS)) or "0"
            ids = [r[0] for r in con.execute(f"SELECT id FROM orders WHERE user_id IN ({ph}) ORDER BY id", list(ADMIN_IDS))]
        if not ids:
            await m.answer("Sizning (admin) buyurtmalaringiz yo'q ✅")
            return
    else:
        ids = sorted({int(x) for x in args.replace(",", " ").replace("#", " ").split() if x.isdigit()})
    rows = [get_order(i) for i in ids]
    rows = [o for o in rows if o]
    if not rows:
        await m.answer("Ishlatish:\n<code>/ochir 8 10</code> — shu raqamli buyurtmalar\n"
                       "<code>/ochir mening</code> — o'zingizning (admin) barcha sinov buyurtmalaringiz")
        return
    lines = "\n".join(f"#{o['id']} · {html.escape(service_label(o))} · {html.escape((o['topic'] or '')[:40])} · "
                      f"{STATUS.get(o['status'], o['status'])}" for o in rows)
    key = "-".join(str(o["id"]) for o in rows)
    await m.answer(f"🗑 Shu buyurtmalar <b>butunlay o'chiriladi</b> (statistika va daromaddan ham):\n\n{lines}\n\nTasdiqlaysizmi?",
                   reply_markup=ikb([[("🗑 Ha, o'chirish", f"del:{key}", "danger"), ("Bekor", "del:no", None)]]))


@router.callback_query(F.data.startswith("del:"))
async def ochir_cb(c: CallbackQuery):
    if not is_admin(c.from_user.id):
        await c.answer("Ruxsat yo'q", show_alert=True)
        return
    arg = c.data.split(":", 1)[1]
    if arg == "no":
        await c.answer("Bekor qilindi")
        await c.message.edit_reply_markup(reply_markup=None)
        return
    ids = [int(x) for x in arg.split("-") if x.isdigit()]
    with db() as con:
        for i in ids:
            con.execute("DELETE FROM orders WHERE id=?", (i,))
            con.execute("DELETE FROM reviews WHERE order_id=?", (i,))
            con.execute("DELETE FROM settings WHERE key=?", (f"ai_file_{i}",))
    await c.answer("O'chirildi")
    await c.message.edit_text("✅ O'chirildi: " + ", ".join(f"#{i}" for i in ids))


@router.message(Command("delshop"))
async def delshop_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip().lstrip("#")
    with db() as con:
        cur = con.execute("UPDATE shop SET active=0 WHERE id=?", (int(arg),)) if arg.isdigit() else None
    await m.answer(f"⚪️ #{arg} o'chirildi." if cur and cur.rowcount else "Ishlatish: <code>/delshop 3</code>")


# ------------------------------------------------------------------ 👀 to'lovdan oldin namuna (suv belgisi bilan)
async def watermark(bot: Bot, file_id: str) -> bytes:
    from io import BytesIO
    from PIL import Image, ImageDraw, ImageFont
    buf = BytesIO()
    await bot.download(file_id, destination=buf)
    img = Image.open(BytesIO(buf.getvalue())).convert("RGB")
    w, h = img.size
    layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    size = max(18, w // 22)
    try:
        font = ImageFont.load_default(size=size)
    except TypeError:
        font = ImageFont.load_default()
    text = "BIRZUMDA  -  NAMUNA     "
    tw = d.textlength(text, font=font)
    for y in range(0, h * 2, size * 4):
        x = -((y // (size * 4)) % 2) * tw / 2
        while x < w * 2:
            d.text((x, y), text, font=font, fill=(255, 255, 255, 85))
            x += tw
    layer = layer.rotate(28, resample=Image.BICUBIC).crop((w // 2, h // 2, w // 2 + w, h // 2 + h))
    out = Image.alpha_composite(img.convert("RGBA"), layer).convert("RGB")
    res = BytesIO()
    out.save(res, "JPEG", quality=85)
    return res.getvalue()


@router.message(AdminSend.preview, F.photo)
async def preview_photo(m: Message, state: FSMContext, bot: Bot):
    data = await state.get_data()
    o = get_order(data["prev_oid"])
    lang = L(o["user_id"])
    img = await watermark(bot, m.photo[-1].file_id)
    cap = fx(lang, "prev_msg", oid=o["id"]) if not data.get("prev_n") else None
    await bot.send_photo(o["user_id"], BufferedInputFile(img, "namuna.jpg"), caption=cap)
    await state.update_data(prev_n=data.get("prev_n", 0) + 1)
    await m.answer("Yuborildi (suv belgisi bilan). Yana rasm yoki /done.")


@router.message(AdminSend.preview, Command("done"))
async def preview_done(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data())["prev_oid"]
    await state.clear()
    o = get_order(oid)
    lang = L(o["user_id"])
    if o["status"] == "new":
        await bot.send_message(o["user_id"], fx(lang, "prev_ok") + "\n\n" + payment_text(oid, o["price"], lang))
        await send_trust(bot, o["user_id"], lang)
    await m.answer(f"#{oid} — namuna mijozga yuborildi ✅")


@router.message(AdminSend.preview, ~F.text.startswith("/"))
async def preview_wrong(m: Message):
    await m.answer("Rasm (skrinshot) yuboring yoki /done.")


# ------------------------------------------------------------------ 📊 daromad
def parse_dt(s: str):
    try:
        return datetime.strptime(s, "%Y-%m-%d %H:%M")
    except (TypeError, ValueError):
        return None


@router.message(Command("daromad", "income"))
async def daromad_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    from datetime import timedelta
    now = datetime.now()
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE status IN ('work','done')").fetchall()
    per = {"today": [0, 0], "week": [0, 0], "month": [0, 0], "all": [0, 0]}
    top: dict[str, list] = {}
    for o in rows:
        d = parse_dt(o["paid_at"] or o["created_at"]) or now
        local_today = (now + timedelta(hours=TZ_OFFSET)).date()
        age = now - d
        keys = ["all"] + (["month"] if age.days < 30 else []) + (["week"] if age.days < 7 else []) + \
               (["today"] if (d + timedelta(hours=TZ_OFFSET)).date() == local_today else [])
        for k in keys:
            per[k][0] += o["price"] or 0
            per[k][1] += 1
        name = ("📦 Do'kon" if o["service"] == "shop" else "💎 Obuna" if o["service"] == "sub"
                else svc_tr(o["audience"], o["service"], "uz")[0])
        top.setdefault(name, [0, 0])
        top[name][0] += o["price"] or 0
        top[name][1] += 1
    best = sorted(top.items(), key=lambda kv: -kv[1][0])[:6]
    lines = "\n".join(f"{i + 1}. {html.escape(n)} — <b>{money(v[0])}</b> ({v[1]} ta)" for i, (n, v) in enumerate(best))
    await m.answer("📊 <b>Daromad</b>\n\n"
                   f"Bugun: <b>{som(per['today'][0])}</b> ({per['today'][1]} ta)\n"
                   f"7 kun: <b>{som(per['week'][0])}</b> ({per['week'][1]} ta)\n"
                   f"30 kun: <b>{som(per['month'][0])}</b> ({per['month'][1]} ta)\n"
                   f"Jami: <b>{som(per['all'][0])}</b> ({per['all'][1]} ta)\n\n"
                   f"🏆 <b>Eng ko'p daromad:</b>\n{lines or '—'}")


# ------------------------------------------------------------------ 🤖 avtomatik bajarish
AUTO_LOW_USD = 1.0


def auto_on() -> bool:
    return AG.enabled() and get_setting("auto_mode", "on") == "on"


GRP2_TX = {"start": {"uz": "👥 Guruh buyurtmasi qabul qilindi! <b>{n} ta</b> ish navbat bilan avtomatik tayyorlanadi — har biri tayyor bo'lishi bilan keladi ⚡",
                     "ru": "👥 Групповой заказ принят! <b>{n}</b> работ готовятся автоматически по очереди — каждая придёт сразу по готовности ⚡",
                     "en": "👥 Group order accepted! <b>{n}</b> works are being prepared one by one — each arrives as soon as it's ready ⚡"}}


def group_lines(o) -> list:
    b_ = dict(json.loads(o["brief"] or "[]")) if o["brief"] else {}
    raw = b_.get("group") or ""
    return [ln.strip(" -•\t") for ln in re.split(r"[\n;]+", raw) if len(ln.strip(" -•\t")) >= 3]


def spawn_group(o) -> list:
    """👥 Guruh buyurtmasi avtomatik xizmat bo'lsa — har bir mavzu uchun alohida (bolalar) buyurtma yaratadi."""
    qty = o["qty"] or 1
    if qty <= 1 or (o["turtle"] or "") or AUTO_SERVICES_OK(o) is False:
        return []
    lines = group_lines(o)
    if not lines:
        return []
    lines = (lines + [o["topic"]] * qty)[:qty]
    kids = []
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    brief = [kv for kv in json.loads(o["brief"] or "[]") if kv and kv[0] != "group"]
    with db() as con:
        for i, t in enumerate(lines, 1):
            cur = con.execute(
                """INSERT INTO orders(user_id, username, full_name, phone, audience, service, package, price, topic, details, deadline,
                   files, status, created_at, full_price, discount, promo, bonus_used, welcome, brief, turtle, qty)
                   VALUES(?,?,?,?,?,?,?,0,?,?,?,?,'paid',?,0,0,'',0,0,?,'',1)""",
                (o["user_id"], o["username"], o["full_name"], o["phone"], o["audience"], o["service"], o["package"], t[:300],
                 ((o["details"] or "") + f" [👥 guruh #{o['id']} · {i}/{qty}]")[:1100], o["deadline"], o["files"] or "[]", now,
                 json.dumps(brief, ensure_ascii=False)))
            kids.append(cur.lastrowid)
            con.execute("UPDATE orders SET status='work' WHERE id=?", (cur.lastrowid,))
    return kids


def AUTO_SERVICES_OK(o) -> bool:
    return AG.AUTO_SERVICES.get(o["audience"], {}).get(o["service"]) is not None


def auto_ready(o) -> bool:
    return auto_on() and AG.kind_for(o) is not None and o["service"] != "shop"


def api_balance():
    try:
        top = float(get_setting("api_topup", "0") or 0)
    except ValueError:
        top = 0.0
    with db() as con:
        spent = con.execute("SELECT COALESCE(SUM(ai_cost),0) FROM orders").fetchone()[0] or 0.0
    return top, spent, (top - spent if top else None)


async def check_low_balance(bot: Bot):
    top, spent, left = api_balance()
    if left is None:
        return
    if left < AUTO_LOW_USD and get_setting("api_low_warned") != "1":
        set_setting("api_low_warned", "1")
        await notify_admins(bot, f"⚠️ <b>API balansi tugayapti</b>: taxminan <b>${max(left, 0):.2f}</b> qoldi "
                                 f"(to'ldirilgan ${top:.2f}, sarflangan ${spent:.2f}).\n"
                                 "platform.claude.com → Billing da to'ldiring, keyin yozing: <code>/avto +5</code>")


# 📊 Jonli holat: mijoz va admin bitta xabarni ko'radi, u bosqichma-bosqich yangilanadi
LIVE_TX = {
    "head": {"uz": "🤖 <b>Buyurtma #{oid}</b> — ish tayyorlanmoqda", "ru": "🤖 <b>Заказ #{oid}</b> — работа готовится",
             "en": "🤖 <b>Order #{oid}</b> — your work is being made"},
    "paid": {"uz": "To'lov qabul qilindi", "ru": "Оплата принята", "en": "Payment received"},
    "read": {"uz": "Topshiriq o'qilmoqda", "ru": "Читаем задание", "en": "Reading the brief"},
    "plan": {"uz": "Reja tuzilmoqda", "ru": "Составляем план", "en": "Making the outline"},
    "write": {"uz": "Matn yozilmoqda", "ru": "Пишем текст", "en": "Writing the text"},
    "build": {"uz": "Fayl yig'ilmoqda", "ru": "Собираем файл", "en": "Building the file"},
    "done": {"uz": "Tayyor! Fayl pastda 👇", "ru": "Готово! Файл ниже 👇", "en": "Done! The file is below 👇"},
    "retry": {"uz": "Kichik nosozlik — qayta urinyapmiz…", "ru": "Небольшой сбой — пробуем ещё раз…",
              "en": "Small hiccup — trying again…"},
    "manual": {"uz": "⚠️ Avtomatik tayyorlab bo'lmadi — ishingizni mutaxassis qo'lda tayyorlaydi.\n⏰ Muddat: <b>{due}</b>. Fayl shu chatga keladi 📩",
               "ru": "⚠️ Автоматически не получилось — работу сделает специалист вручную.\n⏰ Срок: <b>{due}</b>. Файл придёт в этот чат 📩",
               "en": "⚠️ Couldn't make it automatically — a specialist will do it by hand.\n⏰ Due: <b>{due}</b>. The file will arrive here 📩"},
    "wait": {"uz": "⏳ Odatda 1–5 daqiqa. Botdan chiqib ketsangiz ham fayl keladi.", "ru": "⏳ Обычно 1–5 минут. Можно закрыть бот — файл всё равно придёт.",
             "en": "⏳ Usually 1–5 minutes. You can close the bot — the file will still arrive."},
}
LIVE_ORDER = {"slides": ["paid", "read", "write", "build"], "paper": ["paid", "read", "plan", "write", "build"]}


def live_text(lang: str, oid: int, kind: str, stage: str, done: int = 0, total: int = 0, note: str = "") -> str:
    def t(k):
        return LIVE_TX[k].get(lang) or LIVE_TX[k]["uz"]
    steps = LIVE_ORDER["slides" if kind == "slides" else "paper"]
    if stage == "done":
        cur, frac = len(steps), 1.0
    else:
        cur = steps.index(stage) if stage in steps else 1
        frac = (cur + (done / total if total else 0.3)) / len(steps)
    lines = []
    for i, k in enumerate(steps):
        label = t(k) + (f" ({done}/{total})" if k == "write" and k == stage and total and total != 20 else "")
        lines.append((E["ok"] + " " if i < cur else "⏳ <b>" if i == cur else "▫️ ") + label + ("</b>" if i == cur else ""))
    tail = (f"\n\n🎉 <b>{t('done')}</b>" if stage == "done" else f"\n\n{t('wait')}")
    return (t("head").replace("🤖", E["bot"]).format(oid=oid) + "\n\n" + "\n".join(lines) + f"\n\n{progress_bar(round(frac * 20), 20, 10)} "
            f"<b>{round(frac * 100)}%</b>" + (f"\n\n<i>{note}</i>" if note else "") + tail)


async def live_edit(bot: Bot, targets: list, text_for):
    """targets: [(chat_id, message_id, lang)]; text_for(lang) → matn. «not modified» xatolari e'tiborsiz."""
    for chat_id, mid, lang in targets:
        try:
            await bot.edit_message_text(text_for(lang), chat_id=chat_id, message_id=mid)
        except Exception:
            pass


QA_NOTE = {"uz": "🔍 Sifat tekshiruvi: kichik kamchilik topildi — tuzatilmoqda…",
           "ru": "🔍 Проверка качества: нашли недочёт — исправляем…",
           "en": "🔍 Quality check: found a small issue — fixing it…"}
QA_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["score", "ok", "issues", "fix"],
             "properties": {"score": {"type": "integer"}, "ok": {"type": "boolean"},
                            "issues": {"type": "array", "items": {"type": "string"}}, "fix": {"type": "string"}}}


def docx_text(data: bytes) -> str:
    from docx import Document as _Doc
    d = _Doc(io.BytesIO(data))
    return "\n".join(p.text.strip() for p in d.paragraphs if p.text.strip())


async def qa_review(o, name: str, data: bytes, lang: str):
    """🔍 Sifat nazoratchisi: tayyor ishni buyurtma bilan solishtiradi. → {ok, score, issues, fix} yoki None."""
    if not AG.API_KEY:
        return None
    try:
        text = AG.deck_text(data) if name.endswith(".pptx") else docx_text(data)
    except Exception as e:
        logging.warning("QA o'qish: %s", e)
        return None
    b = AG.brief_dict(o)
    want = "; ".join(f"{k}: {v}" for k, v in b.items() if v)[:1500]
    if len(text) > 9000:
        text = text[:6000] + "\n…\n" + text[-2500:]
    raw = await agent_ask(
        "Sen talabalar ishlari (taqdimot, mustaqil ish, referat) sifatini tekshiruvchi qattiqqo'l, lekin adolatli muharrirsan. Faqat JSON qaytar.",
        f"BUYURTMA: xizmat — {o['service']}, mavzu — «{o['topic']}».\nMijoz talablari: {want or '—'}\n\n"
        f"TAYYOR ISH MATNI:\n{text}\n\n"
        "Tekshir: 1) mavzuga to'liq mosmi; 2) til va yozuv (lotin/kirill) talabga mosmi; 3) slayd/bet soni so'ralganiga yaqinmi; "
        "4) mijoz «albatta bo'lsin» degan narsalar bormi; 5) bo'sh, chala, takroriy yoki «Lorem/…/[matn]» kabi joylar yo'qmi; "
        "6) aniq xato faktlar yo'qmi.\n"
        "score — 1..10. ok=true agar score ≥ 7 va jiddiy muammo bo'lmasa. Mayda didga oid narsalar uchun ok=false qilma.\n"
        "fix — ok=false bo'lsa, nimani aniq tuzatish kerakligi (≤ 400 belgi), aks holda bo'sh.",
        max_tokens=700, schema=QA_SCHEMA)
    try:
        r = json.loads(raw)
        return r if isinstance(r, dict) and "ok" in r else None
    except Exception:
        return None


async def prev_variant(bot: Bot, oid: int):
    """Avvalgi avtomatik variant: saqlangan JSON yoki yuborilgan PPTX matni."""
    raw = get_setting(f"ai_json_{oid}")
    if raw:
        try:
            return json.loads(raw)
        except Exception:
            pass
    fid = get_setting(f"ai_file_{oid}")
    if fid:
        try:
            f = await bot.get_file(fid)
            buf = await bot.download_file(f.file_path)
            data = buf.read()
            if data[:2] == b"PK":
                return AG.deck_text(data)
        except Exception as e:
            logging.warning("Avvalgi variant o'qilmadi #%s: %s", oid, e)
    return None


FAIL_WHY = [  # (xato matnidagi belgi, odam tilida tushuntirish)
    ("BALANS", "Claude API hisobidagi pul tugagan. console.anthropic.com da balansni to'ldiring."),
    ("not JSON serializable", "Bot ish ma'lumotlarini saqlay olmadi (ichida rasm bor edi). Bu dasturdagi xato — tuzatilgan; "
                              "«🔁 Qayta yaratish»ni bosing."),
    ("TimeoutError", "AI juda uzoq javob berdi (15 daqiqadan ko'p). Odatda vaqtinchalik — qayta urinib ko'ring."),
    ("timeout", "Internet yoki AI serveri javob bermadi. Bir necha daqiqadan keyin qayta urinib ko'ring."),
    ("overloaded", "AI serveri hozir band (ortiqcha yuklangan). 5–10 daqiqadan keyin qayta urinib ko'ring."),
    ("529", "AI serveri hozir band (ortiqcha yuklangan). 5–10 daqiqadan keyin qayta urinib ko'ring."),
    ("rate_limit", "AI'ga juda ko'p so'rov ketdi (limit). Bir oz kutib, qayta urinib ko'ring."),
    ("429", "AI'ga juda ko'p so'rov ketdi (limit). Bir oz kutib, qayta urinib ko'ring."),
    ("JSONDecodeError", "AI javobi buzuq formatda keldi (odatda juda uzun ish). Qayta urinib ko'ring."),
    ("Expecting", "AI javobi buzuq formatda keldi (odatda juda uzun ish). Qayta urinib ko'ring."),
    ("file is too big", "Mijoz yuborgan fayl juda katta (Telegram botlar 20 MB gacha yuklay oladi). Mijozdan kichikroq fayl so'rang."),
    ("PackageNotFoundError", "Mijoz yuborgan Word/PowerPoint fayl buzilgan yoki eski formatda (.doc/.ppt). .docx/.pptx so'rang."),
    ("BadZipFile", "Mijoz yuborgan Word/PowerPoint fayl buzilgan yoki eski formatda (.doc/.ppt). .docx/.pptx so'rang."),
    ("Forbidden", "Mijoz botni bloklagan — natijani unga yuborib bo'lmadi."),
    ("blocked", "Mijoz botni bloklagan — natijani unga yuborib bo'lmadi."),
    ("MemoryError", "Serverda xotira yetmadi (juda katta ish). Qayta urinib ko'ring yoki qo'lda yuboring."),
]


def fail_reason(msg: str) -> str:
    low = (msg or "").lower()
    for key, why in FAIL_WHY:
        if key.lower() in low:
            return why
    return "Kutilmagan xato. «🔁 Qayta yaratish»ni bosing; yana takrorlansa, shu xabarni dasturchiga yuboring."


FMT_TX = {
    "pdf": {"uz": "📕 PDF", "ru": "📕 PDF", "en": "📕 PDF", "ky": "📕 PDF"},
    "pptx": {"uz": "📊 PowerPoint", "ru": "📊 PowerPoint", "en": "📊 PowerPoint", "ky": "📊 PowerPoint"},
    "docx": {"uz": "📘 Word", "ru": "📘 Word", "en": "📘 Word", "ky": "📘 Word"},
    "xlsx": {"uz": "📗 Excel", "ru": "📗 Excel", "en": "📗 Excel", "ky": "📗 Excel"},
    "all": {"uz": "📦 Hammasi", "ru": "📦 Все форматы", "en": "📦 All formats", "ky": "📦 Баары"},
    "nosrc": {"uz": "🗑 Adabiyotlarni olib tashlash", "ru": "🗑 Убрать список литературы", "en": "🗑 Remove references",
              "ky": "🗑 Адабияттарды алып салуу"},
    "nosrc_ok": {"uz": "✅ «Foydalanilgan adabiyotlar / Manbalar» olib tashlandi.", "ru": "✅ Список литературы / источники убраны.",
                 "en": "✅ References removed.", "ky": "✅ Адабияттар алынып салынды."},
    "nosrc_none": {"uz": "🤷 Bu faylda adabiyotlar bo'limi topilmadi.", "ru": "🤷 В этом файле не найден список литературы.",
                   "en": "🤷 No references section found in this file.", "ky": "🤷 Бул файлда адабияттар табылган жок."},
    "wait": {"uz": "⏳ Tayyorlanmoqda...", "ru": "⏳ Готовлю...", "en": "⏳ Preparing...", "ky": "⏳ Даярдалууда..."},
    "fail": {"uz": "😔 Bu formatga hozir o'girib bo'lmadi. Keyinroq urinib ko'ring.",
             "ru": "😔 Сейчас не получилось перевести в этот формат. Попробуйте позже.",
             "en": "😔 Couldn't convert to this format right now. Please try later.",
             "ky": "😔 Азыр бул форматка которуу мүмкүн болбоду. Кийинчерээк аракет кылыңыз."},
}


def fmt_kb(name: str, lang: str, extra=None):
    """Tayyor fayl ostidagi «boshqa formatda yuklab olish» tugmalari."""
    n = (name or "").lower()
    t = lambda k: FMT_TX[k].get(lang) or FMT_TX[k]["uz"]
    if n.endswith(".pptx"):
        rows = [[(t("pdf"), "fmt:pdf", "danger"), (t("docx"), "fmt:docx", "primary")],
                [(t("xlsx"), "fmt:xlsx", "success"), (t("pptx"), "fmt:pptx", "primary")],
                [(t("all"), "fmt:all", "success")]]
    elif n.endswith(".docx"):
        rows = [[(t("pdf"), "fmt:pdf", "danger"), (t("docx"), "fmt:docx", "primary")],
                [(t("xlsx"), "fmt:xlsx", "success"), (t("pptx"), "fmt:pptx", "primary")],
                [(t("all"), "fmt:all", "success")]]
    elif n.endswith(".xlsx"):
        return ikb([[(t("pdf"), "fmt:pdf", "danger"), (t("xlsx"), "fmt:xlsx", "success")]] + (extra.inline_keyboard if extra else []))
    else:
        return extra
    if n.endswith(".pptx"):
        rows.append([(_tt(VID_TX["b0"], lang), "vid:0", "primary"), (_tt(VID_TX["b1"], lang), "vid:1", "success")])
    if "_adabiyotsiz" not in n:
        rows.append([(t("nosrc"), "nosrc", None)])
    kb = ikb(rows)
    if extra:
        kb.inline_keyboard += extra.inline_keyboard
    return kb


SRC_RE = re.compile(r"(?i)(foydalanilgan|adabiyot|manba|manbaa|foydalanilgan|источник|литератур|список|references|sources|bibliograph"
                    r"|fóydalanilgan|adabiyotlar|mənbə)")


def pdf_to_pptx(pdf: bytes) -> bytes:
    """Har bir sahifa — bitta slayd (rasm sifatida). Word → PowerPoint uchun."""
    import io
    from pptx import Presentation
    from pptx.util import Emu
    pages = CV._pdf_pages(pdf, 110)
    if not pages:
        raise RuntimeError("sahifa yo'q")
    from PIL import Image
    prs = Presentation()
    w0, h0 = Image.open(io.BytesIO(pages[0])).size
    prs.slide_width = Emu(int(prs.slide_height * w0 / h0)) if w0 < h0 else prs.slide_width
    for pg in pages:
        sl = prs.slides.add_slide(prs.slide_layouts[6])
        sl.shapes.add_picture(io.BytesIO(pg), 0, 0, prs.slide_width, prs.slide_height)
    out = io.BytesIO(); prs.save(out)
    return out.getvalue()


def strip_sources(data: bytes, name: str):
    """PPTX: oxirgi 3 slayd ichidan «Manbalar/Adabiyotlar» slaydlarini o'chiradi.
    DOCX: oxirgi qismdagi «Foydalanilgan adabiyotlar» sarlavhasidan oxirigacha o'chiradi. (yangi_bayt, nechta) qaytaradi."""
    import io
    if name.lower().endswith(".pptx"):
        from pptx import Presentation
        prs = Presentation(io.BytesIO(data))
        ids = prs.slides._sldIdLst
        slides = list(prs.slides)
        kill = []
        for i, sl in enumerate(slides):
            if i < len(slides) - 3 or i == 0:
                continue
            head = ""
            for sh in sl.shapes:
                if sh.has_text_frame and sh.text_frame.text.strip():
                    head = sh.text_frame.text.strip()[:80]
                    break
            if SRC_RE.search(head):
                kill.append(i)
        for i in reversed(kill):
            sid = ids[i]
            prs.part.drop_rel(sid.rId)
            ids.remove(sid)
        if not kill:
            return None, 0
        out = io.BytesIO(); prs.save(out)
        return out.getvalue(), len(kill)
    from docx import Document
    d = Document(io.BytesIO(data))
    body = d.element.body
    blocks = [el for el in body.iterchildren() if not el.tag.endswith("}sectPr")]
    start = None
    for k, el in enumerate(blocks):
        if k < len(blocks) * 0.5 or not el.tag.endswith("}p"):
            continue
        txt = "".join(t.text or "" for t in el.iter() if t.tag.endswith("}t")).strip()
        if 3 < len(txt) <= 70 and SRC_RE.search(txt) and not txt.endswith("."):
            start = k
            break
    if start is None:
        return None, 0
    for el in blocks[start:]:
        if el.find(".//{*}sectPr") is not None:  # bo'lim sozlamasini saqlaymiz
            continue
        body.remove(el)
    out = io.BytesIO(); d.save(out)
    return out.getvalue(), 1


@router.callback_query(F.data == "nosrc")
async def nosrc_cb(c: CallbackQuery, bot: Bot):
    doc = c.message.document if c.message else None
    lang = L(c.from_user.id)
    t = lambda k: FMT_TX[k].get(lang) or FMT_TX[k]["uz"]
    if not doc:
        return await c.answer()
    await c.answer(t("wait"))
    name = doc.file_name or "ish.pptx"
    try:
        f = await bot.get_file(doc.file_id)
        data = (await bot.download_file(f.file_path)).read()
        out, n = await asyncio.to_thread(strip_sources, data, name)
    except Exception as e:
        logging.warning("nosrc: %s", e)
        return await c.message.answer(t("fail"))
    if not out:
        return await c.message.answer(t("nosrc_none"))
    base, ext = os.path.splitext(name)
    fn = f"{base}_adabiyotsiz{ext}"
    await bot.send_document(c.message.chat.id, BufferedInputFile(out, filename=fn), caption=t("nosrc_ok"),
                            reply_markup=fmt_kb(fn, lang))


@router.callback_query(F.data.startswith("fmt:"))
async def fmt_convert(c: CallbackQuery, bot: Bot):
    kind = c.data.split(":")[1]
    doc = c.message.document if c.message else None
    lang = L(c.from_user.id)
    t = lambda k: FMT_TX[k].get(lang) or FMT_TX[k]["uz"]
    if not doc:
        await c.answer()
        return
    await c.answer(t("wait"))
    name = doc.file_name or "ish.pptx"
    base = os.path.splitext(name)[0]
    key = f"fmt_{doc.file_unique_id}_"
    note = await c.message.answer(t("wait"))
    try:
        f = await bot.get_file(doc.file_id)
        data = (await bot.download_file(f.file_path)).read()
        low = name.lower()
        is_pptx = low.endswith(".pptx")
        orig = os.path.splitext(low)[1].lstrip(".")
        want = ["pdf", "docx", "xlsx", "pptx"] if kind == "all" else [kind]
        pdf = None
        for k in want:
            if k == orig:  # asl fayl — o'zini qayta yuboramiz
                await bot.send_document(c.from_user.id, doc.file_id)
                continue
            cached = get_setting(key + k)
            if cached:
                await bot.send_document(c.from_user.id, cached)
                continue
            if k == "pdf":
                pdf = pdf or await CV.to_pdf(data, name)
                out, fn = pdf, base + ".pdf"
            elif k == "xlsx":
                out, fn = await CV.to_xlsx(data, name), base + ".xlsx"
            elif k == "pptx":  # Word → slayd: sahifalar rasmi slaydlarga
                pdf = pdf or await CV.to_pdf(data, name)
                out, fn = await asyncio.to_thread(pdf_to_pptx, pdf), base + ".pptx"
            else:
                if name.lower().endswith(".pptx"):
                    if pdf is None and CV.soffice():
                        try:
                            pdf = await CV.to_pdf(data, name)
                        except Exception:
                            pdf = None
                    out, fn = await CV.pptx_to_docx(data, pdf), base + ".docx"
                else:
                    continue
            msg = await bot.send_document(c.from_user.id, BufferedInputFile(out, filename=fn))
            if msg and msg.document:
                set_setting(key + k, msg.document.file_id)
    except Exception as e:
        logging.warning("fmt %s: %s", kind, e)
        await c.message.answer(t("fail"))
    finally:
        try:
            await note.delete()
        except Exception:
            pass


def _json_clean(x):
    """JSON'ga saqlash uchun: "_" bilan boshlanuvchi ichki kalitlar (rasm baytlari) va bytes olib tashlanadi."""
    if isinstance(x, dict):
        return {k: _json_clean(v) for k, v in x.items() if not str(k).startswith("_") and not isinstance(v, (bytes, bytearray))}
    if isinstance(x, list):
        return [_json_clean(v) for v in x if not isinstance(v, (bytes, bytearray))]
    return x


async def run_auto(bot: Bot, oid: int, to_client: bool = True, fix: str = ""):
    o = get_order(oid)
    if not o:
        return
    if to_client and not fix and o["status"] in ("new", "quote", "rejected"):
        # 🛑 to'lanmagan / narxi kelishilmagan buyurtma mijozga avtomatik yuborilmaydi
        logging.warning("run_auto #%s: status=%s — mijozga yuborilmadi", oid, o["status"])
        await notify_admins(bot, f"🛑 #{oid} — {STATUS.get(o['status'], o['status'])}: avtomatik tayyorlash to'xtatildi "
                                 "(narx kelishilmagan yoki to'lanmagan).")
        return
    ul = L(o["user_id"])
    kind = AG.kind_for(o) or "paper"
    acc = AG.cost_tracker()
    with db() as con:
        con.execute("UPDATE orders SET auto='run' WHERE id=?", (oid,))
    # jonli holat xabarlari: mijozga (agar unga yuborilsa) va har bir adminga
    targets = []
    if to_client:
        try:
            msg = await bot.send_message(o["user_id"], live_text(ul, oid, kind, "read"))
            targets.append((o["user_id"], msg.message_id, ul))
        except Exception as e:
            logging.warning("Holat xabari: %s", e)
    grp = grp_of(oid) if to_client and not fix else None
    if grp:  # 👥 guruhdagi karta jonli holatga aylanadi
        try:
            if grp.get("mid"):
                await bot.edit_message_text(live_text("uz", oid, kind, "read"), chat_id=grp["chat"], message_id=grp["mid"])
                targets.append((grp["chat"], grp["mid"], "uz"))
            else:
                raise ValueError
        except Exception:
            try:
                msg = await bot.send_message(grp["chat"], live_text("uz", oid, kind, "read"))
                grp["mid"] = msg.message_id
                targets.append((grp["chat"], msg.message_id, "uz"))
            except Exception as e:
                logging.info("Guruh holati #%s: %s", oid, e)
                grp = None
    for aid in ([] if fix else ADMIN_IDS):  # tuzatish — adminni bezovta qilmaymiz
        if to_client and aid == o["user_id"]:
            continue  # admin o'zi buyurtma bergan — bitta xabar yetadi
        try:
            msg = await bot.send_message(aid, live_text("uz", oid, kind, "read"))
            targets.append((aid, msg.message_id, "uz"))
        except Exception:
            pass
    state = {"note": "", "stage": "", "tick": None}

    async def ticker(stage):
        """AI uzoq yozayotganda foiz bir joyda qotib qolmasin — sekin-asta oldinga siljiydi (95% gacha)."""
        k = 0
        try:
            for _ in range(160):  # ko'pi bilan ~16 daqiqa
                await asyncio.sleep(6)
                if state["stage"] != stage:
                    break
                k = min(k + 1, 19)
                await live_edit(bot, targets, lambda lg: live_text(lg, oid, kind, stage, k, 20, state["note"]))
        except asyncio.CancelledError:
            pass

    async def progress(stage, done=0, total=0):
        state["stage"] = stage
        if state["tick"]:
            state["tick"].cancel()
            state["tick"] = None
        await live_edit(bot, targets, lambda lg: live_text(lg, oid, kind, stage, done, total, state["note"]))
        if stage in ("write", "plan") and not total:  # bitta uzun AI chaqiruv — ichida foizni yurgizamiz
            state["tick"] = asyncio.create_task(ticker(stage))

    prev = await prev_variant(bot, oid) if fix else None
    try:
        last_err = None
        for attempt in range(2):  # bitta nosozlikda — butun ishni yana bir marta urinib ko'ramiz
            try:
                gen_out = {}
                name, data, report = await asyncio.wait_for(
                    AG.generate(bot, o, svc_tr(o["audience"], o["service"], "uz")[0], ul, progress=progress,
                                fix=fix, prev=prev, out=gen_out), timeout=900)
                cheap = (o["package"] or "") == "oddiy"  # faqat Oddiy — QA'siz (Start, Pro, Premium tekshiriladi)
                qa = await qa_review(o, name, data, ul) if agent_on("qa") and not cheap else None
                if qa and not qa.get("ok") and qa.get("fix"):
                    logging.info("QA #%s: %s ball — qayta yasaladi: %s", oid, qa.get("score"), qa.get("fix"))
                    await live_edit(bot, targets, lambda lg: live_text(lg, oid, kind, "build", note=QA_NOTE.get(lg) or QA_NOTE["uz"]))
                    prev2 = _json_clean(gen_out.get("json")) or (AG.deck_text(data) if name.endswith(".pptx") else None)
                    fix2 = ((fix + "\n\n") if fix else "") + "SIFAT TEKSHIRUVI TOPGAN KAMCHILIKLAR (albatta tuzat): " + qa["fix"]
                    try:
                        gen_out = {}
                        name, data, report = await asyncio.wait_for(
                            AG.generate(bot, o, svc_tr(o["audience"], o["service"], "uz")[0], ul, progress=progress,
                                        fix=fix2, prev=prev2, out=gen_out), timeout=900)
                        report += " · 🔍 QA: qayta yasaldi"
                    except Exception as e:
                        logging.warning("QA qayta yasash #%s: %s", oid, e)
                elif qa:
                    report += f" · 🔍 QA {qa.get('score', '?')}/10"
                if gen_out.get("json"):
                    set_setting(f"ai_json_{oid}", json.dumps(_json_clean(gen_out["json"]), ensure_ascii=False))
                break
            except AG.AutoError as e:
                last_err = e
                if str(e).startswith("BALANS") or attempt == 1:
                    raise
                logging.warning("Avto #%s 1-urinish xato: %s — qayta", oid, e)
                state["note"] = LIVE_TX["retry"]["uz"]
                await live_edit(bot, targets, lambda lg: live_text(lg, oid, kind, "read", note=LIVE_TX["retry"].get(lg) or ""))
        else:
            raise last_err
        state["stage"] = "done"
        if state["tick"]:
            state["tick"].cancel()
        await live_edit(bot, targets, lambda lg: live_text(lg, oid, kind, "done"))
        file = BufferedInputFile(data, filename=name)
        cost = acc[0]
        with db() as con:
            con.execute("UPDATE orders SET auto='ok', ai_cost=COALESCE(ai_cost,0)+? WHERE id=?", (cost, oid))
        kb = ikb([[("🔁 Qayta yaratish", f"adm:regen:{oid}", None)]] +
                 ([] if to_client else [[("📤 Mijozga yuborish", f"adm:pushai:{oid}", "success")]]))
        cap = (f"🤖 #{oid}{' · ✏️ tuzatildi' if fix else ''} — {'mijozga yuborildi ✅' if to_client else 'yangi variant (mijoz hali ko‘rmadi)'}\n"
               f"{html.escape(service_label(o))} · {report}\n💵 ${cost:.2f}")
        sent_fid = None
        for aid in ([] if fix else ADMIN_IDS):
            if to_client and aid == o["user_id"]:
                continue  # o'zi buyurtmachi — fayl pastda mijoz sifatida keladi
            try:
                msg = await bot.send_document(aid, file, caption=cap, reply_markup=kb)
                if msg and msg.document:
                    sent_fid = sent_fid or msg.document.file_id
                    file = msg.document.file_id  # keyingi yuborishlar uchun qayta yuklamaymiz
            except Exception as e:
                logging.warning("Admin nusxasi yuborilmadi: %s", e)
        if to_client:
            msg = await bot.send_document(o["user_id"], file, caption=tr(ul, "file_cap", oid=oid)
                                          + (f"\n\n{cap}" if is_admin(o["user_id"]) else ""),
                                          reply_markup=fmt_kb(name, ul, kb if is_admin(o["user_id"]) else None))
            if msg and msg.document:
                sent_fid = sent_fid or msg.document.file_id
            set_status(oid, "done")
            if grp:  # 👥 tayyor fayl guruhga ham
                try:
                    await bot.send_document(grp["chat"], sent_fid or BufferedInputFile(data, filename=name),
                                            caption=GRP_TX["ready"].format(oid=oid, name=html.escape((o["full_name"] or "").split()[0] if o["full_name"] else ""),
                                                                           topic=html.escape(o["topic"] or "")),
                                            reply_to_message_id=grp.get("mid"), allow_sending_without_reply=True)
                except Exception as e:
                    logging.info("Guruhga fayl #%s: %s", oid, e)
            await bot.send_message(o["user_id"], tr(ul, "done", oid=oid, contact=CONTACT), reply_markup=fix_kb(oid, ul))
            if not is_admin(o["user_id"]) and not fix:
                await ask_review(bot, get_order(oid))
                await ask_namuna(bot, get_order(oid))
                if "[🎁 birinchi bepul]" in (o["details"] or ""):
                    try:
                        await bot.send_message(o["user_id"], FF_TX["up"].get(ul) or FF_TX["up"]["uz"])
                    except Exception:
                        pass
        if sent_fid:
            set_setting(f"ai_file_{oid}", sent_fid)
    except Exception as e:
        state["stage"] = "err"
        if state["tick"]:
            state["tick"].cancel()
        cost = acc[0]
        with db() as con:
            con.execute("UPDATE orders SET auto='fail', ai_cost=COALESCE(ai_cost,0)+? WHERE id=?", (cost, oid))
        logging.warning("Avto #%s xato: %s", oid, e)
        msg = str(e)[:300]
        due = due_time(get_order(oid))
        due_s = fmt_local(due) if due else "—"
        for chat_id, mid, lang in targets:
            if grp and chat_id == grp["chat"]:
                try:
                    await bot.edit_message_text(GRP_TX["fail"].format(oid=oid, name=html.escape((o["full_name"] or "").split()[0] if o["full_name"] else "")),
                                                chat_id=chat_id, message_id=mid)
                except Exception:
                    pass
            if chat_id == o["user_id"] and to_client:
                try:
                    await bot.edit_message_text((LIVE_TX["manual"].get(lang) or LIVE_TX["manual"]["uz"]).format(due=due_s),
                                                chat_id=chat_id, message_id=mid)
                except Exception:
                    pass
        if to_client and not targets:
            try:
                await bot.send_message(o["user_id"], fx(ul, "auto_manual", oid=oid, due=due_s))
            except Exception:
                pass
        head = "💳 <b>API balansi tugagan!</b>" if msg.startswith("BALANS") else "⚠️ <b>Avtomatik bajarilmadi</b> (2 marta urinildi)"
        why = fail_reason(msg)
        await notify_admins(bot, f"{head} — #{oid}\n<code>{html.escape(msg)}</code>\n\n"
                                 + (f"💡 <b>Sababi:</b> {why}\n\n" if why else "")
                                 + (f"Mijozga muddat yozildi. Qayta urinish: «🔁 Qayta yaratish» yoki qo'lda: /yubor_{oid}" if to_client else ""),
                            ikb([[("🔁 Qayta yaratish", f"adm:regen:{oid}", "success")]]))
    await check_low_balance(bot)


async def approve_order(bot: Bot, oid: int, reply_to: Message | None = None, auto_note: str = ""):
    """To'lovni tasdiqlash: admin tugmasi yoki avtomatik chek tekshiruvi."""
    o = get_order(oid)
    with db() as con:
        con.execute("UPDATE orders SET paid_at=? WHERE id=?", (datetime.now().strftime("%Y-%m-%d %H:%M"), oid))
    ul = L(o["user_id"])
    await reward_referrer(bot, o["user_id"])

    async def tell(text, kb=None):
        if reply_to is not None:
            await reply_to.answer(text, reply_markup=kb)
        else:
            await notify_admins(bot, text, kb)

    if o["service"] == "shop":  # tayyor ish — faylni darhol yuboramiz
        await deliver_shop(bot, o)
        await tell(f"#{oid} — do'kon fayli mijozga avtomatik yuborildi ✅")
        return
    if o["service"] == "split":  # 🤝 ulush to'landi
        await split_paid(bot, oid)
        await tell((auto_note + "\n" if auto_note else "") + f"🤝 #{oid} — ulush to'landi")
        return
    sp = split_info(oid)
    if sp and not get_setting(f"splitgo_{oid}"):  # 🤝 egasi to'ladi — qolganlarni kutamiz
        set_setting(f"splitpaid_{oid}", "1")
        done = sum(1 for k in sp["kids"] if (get_order(k) or {"status": ""})["status"] == "done")
        if done < len(sp["kids"]):
            set_status(oid, "wait")
            try:
                await bot.send_message(o["user_id"], _tt(SPLIT_TX["wait_all"], ul).format(k=done + 1, n=sp["n"]))
            except Exception:
                pass
            await tell((auto_note + "\n" if auto_note else "") + f"🤝 #{oid} — egasi to'ladi, {len(sp['kids']) - done} ta ulush kutilmoqda")
            return
    if o["service"] == "sub" and get_setting(f"sem_{oid}"):  # 📦 semestr paketi — kreditlar
        n_ = int(get_setting(f"sem_{oid}"))
        add_credits(o["user_id"], "start", n_)
        set_status(oid, "done")
        try:
            await bot.send_message(o["user_id"], _tt(SEM_TX["ok"], ul).format(n=credits_of(o["user_id"]).get("start", n_)))
        except Exception:
            pass
        await tell((auto_note + "\n" if auto_note else "") + f"📦 #{oid} — semestr paketi: +{n_} ish")
        return
    if o["service"] == "sub" and get_setting(f"team_{oid}"):  # 🏫 kafedra — bir nechta havola
        set_status(oid, "done")
        await team_issue(bot, o, int(get_setting(f"team_{oid}")))
        await tell((auto_note + "\n" if auto_note else "") + f"🏫 #{oid} — kafedra paketi berildi ({get_setting(f'team_{oid}')} ta havola)")
        return
    if o["service"] == "sub" and get_setting(f"gift_{oid}"):  # 🎁 sovg'a — havola beriladi
        set_status(oid, "done")
        await gift_issue(bot, o)
        await tell((auto_note + "\n" if auto_note else "") + f"🎁 #{oid} — sovg'a sertifikati berildi: {o['package']}")
        return
    if o["service"] == "sub":
        s = activate_sub(o)
        set_status(oid, "done")
        await bot.send_message(o["user_id"], SUB_TX["active"][ul].format(
            plan=SUB_TX["name"][ul][o["package"]], till=fmt_local(datetime.strptime(s["ends"], "%Y-%m-%d %H:%M")), n=sub_daily(s)),
            reply_markup=MAIN_KBS[ul])
        await tell((auto_note + "\n" if auto_note else "") + f"💎 #{oid} — obuna faollashtirildi: {o['package']}, kuniga {sub_daily(s)} ta ish.")
        return
    set_status(oid, "work")
    o = get_order(oid)
    due = due_time(o)
    kids = spawn_group(o) if auto_on() else []
    if kids:  # 👥 guruh buyurtmasi — har bir mavzu alohida avtomatik tayyorlanadi
        await tell(f"#{oid} — 👥 guruh: {len(kids)} ta ish avtomatik tayyorlanmoqda: " + ", ".join(f"#{k}" for k in kids))
        try:
            await bot.send_message(o["user_id"], GRP2_TX["start"][ul].format(n=len(kids)))
        except Exception:
            pass
        if (o["qty"] or 1) >= 5 and GROUP_BONUS:
            add_bonus(o["user_id"], GROUP_BONUS)
            await bot.send_message(o["user_id"], fx(ul, "grp_bonus", sum=money(GROUP_BONUS, ul)))

        async def _run_kids():
            for k in kids:
                try:
                    await run_auto(bot, k)
                except Exception as e:
                    logging.warning("guruh #%s: %s", k, e)
            set_status(oid, "done")
        asyncio.create_task(_run_kids())
        return
    if auto_ready(o):
        await tell((auto_note or f"#{oid} — ✅ tasdiqlandi.") + "\n🤖 Ish avtomatik tayyorlanmoqda (1–5 daqiqa), tayyor bo'lgach "
                   "mijozga yuboriladi va sizga nusxasi keladi.",
                   ikb([[("🚩 Soxta chek", f"adm:fake:{oid}", "danger")]]) if auto_note else None)
        asyncio.create_task(run_auto(bot, oid))
        return
    await bot.send_message(o["user_id"], tr(ul, "paid_ok", oid=oid, due=fmt_local(due) if due else "—"))
    if (o["qty"] or 1) >= 5 and GROUP_BONUS:
        add_bonus(o["user_id"], GROUP_BONUS)
        await bot.send_message(o["user_id"], fx(ul, "grp_bonus", sum=money(GROUP_BONUS, ul)))
    await tell(f"#{oid} — ishga olindi ✅ Mijozga muddat yozildi: <b>{fmt_local(due) if due else '—'}</b>\n\n"
               f"Tayyor bo'lgach: tugmani bosing yoki /yubor_{oid} → faylni tashlang → /done", admin_kb(oid, "work"))


def _digits(s) -> str:
    return "".join(ch for ch in str(s or "") if ch.isdigit())


async def check_cheque(bot: Bot, oid: int, file_id: str, unique_id: str, mime: str):
    """🧾 Chekni Claude bilan o'qib tekshiradi: summa, karta, sana, takror chek. Hammasi mos — avtomatik tasdiq."""
    from datetime import timedelta
    acc = AG.cost_tracker()
    reasons, info, soft = [], {}, []   # soft — doimiy mijozda kechirsa bo'ladigan sabablar
    extra_orders = []                  # bitta chek bilan bir nechta buyurtma to'langan bo'lsa
    try:
        if get_setting(f"cheque_{unique_id}"):
            reasons.append("bu chek avval boshqa buyurtmada ishlatilgan")
        buf = io.BytesIO()
        await bot.download(file_id, destination=buf)
        info = await asyncio.wait_for(AG.read_cheque(buf.getvalue(), mime if mime == "application/pdf" else "image/jpeg"), timeout=90)
        o = get_order(oid)
        need = int(o["price"] or 0)
        amount = int(_digits(info.get("amount")) or 0)
        last4 = _digits(info.get("recipient_card_last4"))[-4:]
        mine = _digits(CARD_NUMBER)[-4:]
        if not info.get("is_receipt"):
            reasons.append("rasm to'lov chekiga o'xshamaydi")
        if info.get("success") is False:
            reasons.append("chekda to'lov muvaffaqiyatli emas")
        if info.get("edited_signs"):
            reasons.append("tahrirlangan belgilar bor")
        if not need or amount < need - 500:
            reasons.append(f"summa mos emas ({money(amount) if amount else 'o‘qilmadi'} / kerak {money(need)})")
        elif amount > need * 1.5 + 1000:
            # mijozning boshqa to'lanmagan buyurtmalari bilan birga to'langanmi?
            with db() as con:
                others = con.execute("SELECT id, price FROM orders WHERE user_id=? AND status='new' AND id!=? AND price>0 "
                                     "ORDER BY id", (o["user_id"], oid)).fetchall()
            total, picked = need, []
            for r in others:
                if total + r["price"] <= amount + 500:
                    total += r["price"]; picked.append(r["id"])
            if picked and abs(amount - total) <= 1000:
                extra_orders = picked
            else:
                r_ = f"summa juda katta ({money(amount)} / kerak {money(need)}) — boshqa to'lovning cheki bo'lishi mumkin"
                reasons.append(r_); soft.append(r_)
        if not last4 or last4 != mine:
            reasons.append(f"qabul qiluvchi karta mos emas (*{last4 or '?'} / sizniki *{mine})")
        dt = None
        try:
            dt = datetime.strptime(str(info.get("datetime"))[:16], "%Y-%m-%d %H:%M") - timedelta(hours=TZ_OFFSET)
        except (TypeError, ValueError):
            pass
        if not dt:
            reasons.append("chekda sana o'qilmadi"); soft.append(reasons[-1])
        elif not (datetime.now() - timedelta(hours=36) <= dt <= datetime.now() + timedelta(minutes=30)):
            reasons.append("chek sanasi eski yoki noto'g'ri"); soft.append(reasons[-1])
        else:
            try:  # chek buyurtmadan OLDIN qilingan bo'lsa — eski (boshqa to'lovning) cheki
                created = datetime.strptime(o["created_at"], "%Y-%m-%d %H:%M")
                if dt < created - timedelta(minutes=5):
                    reasons.append(f"chek buyurtmadan oldin qilingan ({info.get('datetime')}) — eski chek bo'lishi mumkin")
                    soft.append(reasons[-1])
            except (TypeError, ValueError):
                pass
    except Exception as e:
        reasons.append(f"chek o'qilmadi ({str(e)[:120]})")
    with db() as con:
        con.execute("UPDATE orders SET ai_cost=COALESCE(ai_cost,0)+? WHERE id=?", (acc[0], oid))
    o = get_order(oid)
    if not o or o["status"] != "paid":  # admin allaqachon qaror qilgan
        return
    trusted = False
    if reasons and len(reasons) == len(soft):  # faqat yumshoq sabablar — doimiy mijozga ishonamiz
        with db() as con:
            trusted = con.execute("SELECT COUNT(*) FROM orders WHERE user_id=? AND id!=? AND status IN ('work','done')",
                                  (o["user_id"], oid)).fetchone()[0] > 0
    if reasons and not trusted:
        await notify_admins(bot, f"🧾 #{oid} — <b>chek avtomatik tasdiqlanmadi</b>:\n• " + "\n• ".join(html.escape(r) for r in reasons)
                            + "\n\n" + who_html(o["user_id"], o["full_name"], o["username"])
                            + (f"\n🎟 Promokod: <code>{html.escape(o['promo'])}</code>" if o["promo"] else "")
                            + "\n\nKartangizni tekshirib, o'zingiz qaror qiling:",
                            with_contact(admin_kb(oid, "paid"), o["user_id"], o["username"]))
        return
    set_setting(f"cheque_{unique_id}", str(oid))
    note = (f"✅ #{oid} — <b>chek avtomatik tasdiqlandi</b>: {money(int(_digits(info.get('amount'))))} → karta "
            f"*{_digits(CARD_NUMBER)[-4:]}, {html.escape(str(info.get('datetime')))}.\nVaqtingiz bo'lganda kartangizga tushganini tekshirib qo'ying.")
    if trusted:
        note += "\n⭐ Doimiy mijoz — kichik farqlar kechirildi:\n• " + "\n• ".join(html.escape(r) for r in reasons)
    if extra_orders:
        note += "\n🧾 Shu chek bilan yana to'landi: " + ", ".join(f"#{x}" for x in extra_orders)
    await approve_order(bot, oid, None, note)
    for x in extra_orders:  # bitta chek — bir nechta buyurtma
        try:
            set_status(x, "paid")
            await approve_order(bot, x, None, f"✅ #{x} — #{oid} bilan bitta chekda to'langan, avtomatik tasdiqlandi.")
        except Exception as e:
            logging.warning("qo'shimcha buyurtma #%s: %s", x, e)


@router.message(Command("avto", "auto"))
async def avto_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip().lower().replace(",", ".")
    if arg in ("on", "yoq", "yoqish"):
        set_setting("auto_mode", "on")
    elif arg in ("off", "o'chir", "ochir"):
        set_setting("auto_mode", "off")
    elif arg in ("chek on", "chek off"):
        set_setting("auto_cheque", arg.split()[1])
    elif arg.startswith("+"):
        try:
            add = float(arg[1:].replace("$", ""))
            top = float(get_setting("api_topup", "0") or 0)
            set_setting("api_topup", f"{top + add:.2f}")
            set_setting("api_low_warned", None)
        except ValueError:
            await m.answer("Masalan: <code>/avto +5</code>")
            return
    elif arg.startswith("balans"):
        try:
            left = float(arg.split()[1].replace("$", ""))
            _, spent, _ = api_balance()
            set_setting("api_topup", f"{spent + left:.2f}")
            set_setting("api_low_warned", None)
        except (IndexError, ValueError):
            await m.answer("Masalan: <code>/avto balans 4.30</code> — platform.claude.com dagi qoldiq")
            return
    top, spent, left = api_balance()
    month = datetime.now().strftime("%Y-%m")
    with db() as con:
        r = con.execute("SELECT COUNT(*), COALESCE(SUM(ai_cost),0) FROM orders WHERE auto='ok' AND substr(paid_at,1,7)=?",
                        (month,)).fetchone()
        fails = con.execute("SELECT COUNT(*) FROM orders WHERE auto='fail' AND substr(paid_at,1,7)=?", (month,)).fetchone()[0]
    state = ("🟢 YOQILGAN" if auto_on() else "🔴 O'CHIRILGAN" if AG.enabled() else "⚪ API kalit yo'q (Railway → Variables → ANTHROPIC_API_KEY)")
    avg = (r[1] / r[0]) if r[0] else 0
    await m.answer(
        f"🤖 <b>Avtomatik bajarish</b>: {state}\n\n"
        f"Bu oy: <b>{r[0]}</b> ta ish avtomatik, {fails} ta qo'lda qoldi\n"
        f"Bu oy sarf: <b>${r[1]:.2f}</b>" + (f" (o'rtacha ${avg:.2f} / ish)" if r[0] else "") + "\n"
        + (f"API balansi: taxminan <b>${max(left, 0):.2f}</b> qoldi (to'ldirilgan ${top:.2f})\n" if left is not None
           else "API balansi: kiritilmagan — <code>/avto +5</code> deb yozing\n")
        + "\n<b>Avtomatik:</b> slayd (talaba), mustaqil ish, kurs ishi, referat, maqola, amaliy ish; ustozlar: taqdimot (Start), "
          "tadbir, maqola, test, dars ishlanmasi.\n<b>Qo'lda:</b> portfolio, O'UM, Boshqa, toshbaqa o'qituvchi, guruh buyurtmalari.\n\n"
          "<code>/avto off</code> — o'chirish · <code>/avto on</code> — yoqish\n"
          f"🧾 Chekni avtomatik tekshirish: <b>{'yoqilgan' if get_setting('auto_cheque', 'on') == 'on' else 'o‘chirilgan'}</b> — "
          "<code>/avto chek off</code> / <code>/avto chek on</code>\n"
          "<code>/avto +5</code> — $5 to'ldirdim · <code>/avto balans 4.30</code> — aniq qoldiq")


# ------------------------------------------------------------------ 💎 obuna
SUB_DAILY = int(os.getenv("SUB_DAILY", "5"))  # haftalik/oylik/yillik obunada kuniga nechta ish (24 soatda yangilanadi)
# (narx, kun, KUNIGA ish) — limit har 24 soatda qayta to'ladi
SUB_PLANS = {"day": (15000, 1, SUB_DAILY), "week": (29000, 7, SUB_DAILY), "month": (69000, 30, SUB_DAILY), "year": (249000, 365, SUB_DAILY)}
SUB_DISC = 30  # obunachilarga qolgan (qo'lda) ishlarga chegirma, %
SUB_TX = {
    "name": {"uz": {"day": "Kunlik obuna", "week": "Haftalik obuna", "month": "Oylik obuna", "year": "Yillik obuna"},
             "ru": {"day": "Подписка на день", "week": "Подписка на неделю", "month": "Подписка на месяц", "year": "Подписка на год"},
             "en": {"day": "Daily plan", "week": "Weekly plan", "month": "Monthly plan", "year": "Yearly plan"}},
    "menu": {"uz": "💎 <b>Obuna — ko'p ish, kam pul</b>\n\nObuna davomida <b>avtomatik ishlar</b> (slayd Start/Pro, mustaqil ish, referat, kurs ishi, maqola, test, dars ishlanmasi) <b>to'lovsiz</b> — bir necha daqiqada tayyor.\nPremium, portfolio, O'UM va boshqa ishlarga — <b>−{pct}%</b>.\n\n{plans}\n\n{status}",
             "ru": "💎 <b>Подписка — больше работ, меньше денег</b>\n\nВо время подписки <b>автоматические работы</b> (слайды Start/Pro, самостоятельная, реферат, курсовая, статья, тест, разработка урока) — <b>без оплаты</b>, готово за минуты.\nНа Premium, портфолио, УМК и др. — <b>−{pct}%</b>.\n\n{plans}\n\n{status}",
             "en": "💎 <b>Subscription — more work, less money</b>\n\nWhile subscribed, <b>automatic works</b> (Start/Pro slides, papers, essays, term papers, articles, tests, lesson plans) are <b>free</b> — ready in minutes.\nPremium, portfolio and other works — <b>−{pct}%</b>.\n\n{plans}\n\n{status}"},
    "plan": {"uz": "• <b>{name}</b> — {price} · kuniga <b>{n}</b> ta ish", "ru": "• <b>{name}</b> — {price} · <b>{n}</b> работ в день",
             "en": "• <b>{name}</b> — {price} · <b>{n}</b> works a day"},
    "rule": {"uz": "🔄 Limit har <b>24 soatda</b> qayta to'ladi: bugungi ishlar tugasa, 24 soatdan keyin yana to'liq limit.\n🔥 <b>Kunlik obunada</b> — Premium 3D dizaynlar ham ochiq!",
             "ru": "🔄 Лимит обновляется каждые <b>24 часа</b>: закончились работы — через 24 часа снова полный лимит.\n🔥 <b>В дневной подписке</b> открыты и Premium 3D дизайны!",
             "en": "🔄 The limit refills every <b>24 hours</b>: used them up — full limit again 24h later.\n🔥 <b>Daily plan</b> also unlocks Premium 3D designs!"},
    "none": {"uz": "Hozir obunangiz yo'q 👇 Tarifni tanlang:", "ru": "Сейчас подписки нет 👇 Выберите тариф:", "en": "No active plan 👇 Pick one:"},
    "have": {"uz": "✅ <b>Faol obuna:</b> {plan}\n⏰ {till} gacha\n📊 Bugun qoldi: <b>{left}/{daily}</b> ta ish{reset}",
             "ru": "✅ <b>Активна:</b> {plan}\n⏰ до {till}\n📊 Сегодня осталось: <b>{left}/{daily}</b>{reset}",
             "en": "✅ <b>Active:</b> {plan}\n⏰ until {till}\n📊 Left today: <b>{left}/{daily}</b>{reset}"},
    "reset": {"uz": " · 🔄 {t} da yangilanadi", "ru": " · 🔄 обновится в {t}", "en": " · 🔄 refills at {t}"},
    "limit": {"uz": "💎 Bugungi obuna limiti tugadi ({daily}/{daily}) · 🔄 {t} da yangilanadi. Hozircha obunachi chegirmasi bilan:",
              "ru": "💎 Дневной лимит подписки исчерпан ({daily}/{daily}) · 🔄 обновится в {t}. Пока — со скидкой подписчика:",
              "en": "💎 Today's plan limit is used up ({daily}/{daily}) · 🔄 refills at {t}. For now — subscriber discount:"},
    "covered": {"uz": "💎 Obuna hisobidan: <b>0 so'm</b> (bugun yana qoladi: {left} ta)", "ru": "💎 По подписке: <b>0 сум</b> (сегодня останется: {left})",
                "en": "💎 Covered by plan: <b>0</b> ({left} left today)"},
    "disc": {"uz": "💎 Obunachi chegirmasi {pct}%: −{sum}", "ru": "💎 Скидка подписчика {pct}%: −{sum}", "en": "💎 Subscriber discount {pct}%: −{sum}"},
    "used_ok": {"uz": "💎 Obuna hisobidan qabul qilindi! Ish hozir tayyorlanmoqda ⚡ (bugun qoldi: {left} ta)", "ru": "💎 Принято по подписке! Работа уже готовится ⚡ (сегодня осталось: {left})",
                "en": "💎 Accepted on your plan! Your work is being prepared ⚡ ({left} left today)"},
    "gone": {"uz": "Obuna tugagan yoki limit tugadi", "ru": "Подписка закончилась или лимит исчерпан", "en": "Plan expired or limit reached"},
    "active": {"uz": "🎉 <b>{plan} faollashtirildi!</b>\n⏰ {till} gacha · kuniga {n} ta ish (har 24 soatda yangilanadi).\nEndi buyurtma berganda avtomatik ishlar to'lovsiz bo'ladi 💎",
               "ru": "🎉 <b>{plan} активирована!</b>\n⏰ до {till} · {n} работ в день (обновляется каждые 24 ч).\nТеперь автоматические работы — без оплаты 💎",
               "en": "🎉 <b>{plan} activated!</b>\n⏰ until {till} · {n} works a day (refills every 24h).\nAutomatic works are now free for you 💎"},
}


def active_sub(uid: int):
    """Muddati tugamagan obuna (kunlik limitdan qat'i nazar)."""
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db() as con:
        return con.execute("SELECT * FROM subs WHERE user_id=? AND ends>? ORDER BY ends DESC LIMIT 1",
                           (uid, now)).fetchone()


def tpl_pkg(uid: int, pkg: str) -> str:
    """🔥 Kunlik obunachiga Premium 3D shablonlar ham ochiq (Start/Pro buyurtmada)."""
    if pkg in ("start", "pro"):
        s = active_sub(uid)
        if s and s["plan"] == "day" and sub_day(s)[0] > 0:
            return "premium"
    return pkg


def sub_daily(s) -> int:
    return (s["daily"] if "daily" in s.keys() and s["daily"] else 0) or SUB_PLANS.get(s["plan"], (0, 0, 3))[2]


def sub_day(s):
    """(bugun qolgan ishlar, yangilanish vaqti yoki None). Oyna — birinchi ishlatilgandan 24 soat."""
    from datetime import timedelta
    daily = sub_daily(s)
    ws = s["win_start"] if "win_start" in s.keys() else ""
    if ws:
        start = datetime.strptime(ws, "%Y-%m-%d %H:%M")
        if datetime.now() < start + timedelta(hours=24):
            return max(daily - (s["win_used"] or 0), 0), start + timedelta(hours=24)
    return daily, None


def sub_take(s):
    """Bitta ishni obunadan yechadi (24 soatlik oyna bilan)."""
    from datetime import timedelta
    now = datetime.now()
    ws = s["win_start"] if "win_start" in s.keys() else ""
    fresh = not ws or now >= datetime.strptime(ws, "%Y-%m-%d %H:%M") + timedelta(hours=24)
    with db() as con:
        if fresh:
            con.execute("UPDATE subs SET used=used+1, win_start=?, win_used=1 WHERE id=?", (now.strftime("%Y-%m-%d %H:%M"), s["id"]))
        else:
            con.execute("UPDATE subs SET used=used+1, win_used=win_used+1 WHERE id=?", (s["id"],))


def sub_covers(aud: str, svc: str, tk, pkg: str = "") -> bool:
    """Obuna faqat avtomatik ishlarni qoplaydi; Premium va toshbaqa — chegirma bilan."""
    return svc in AG.AUTO_SERVICES.get(aud, {}) and not tk and pkg != "premium"


def activate_sub(o):
    from datetime import timedelta
    price, days, quota = SUB_PLANS[o["package"]]
    now = datetime.now()
    with db() as con:
        cur = con.execute("SELECT * FROM subs WHERE user_id=? AND ends>? ORDER BY ends DESC LIMIT 1", (o["user_id"], now.strftime("%Y-%m-%d %H:%M"))).fetchone()
        start = datetime.strptime(cur["ends"], "%Y-%m-%d %H:%M") if cur else now  # uzaytirish — oxiriga qo'shiladi
        ends = (start + timedelta(days=days)).strftime("%Y-%m-%d %H:%M")
        con.execute("INSERT INTO subs(user_id, plan, starts, ends, quota, used, order_id, created_at, daily) VALUES(?,?,?,?,?,0,?,?,?)",
                    (o["user_id"], o["package"], start.strftime("%Y-%m-%d %H:%M"), ends, quota * days, o["id"],
                     now.strftime("%Y-%m-%d %H:%M"), quota))
        return con.execute("SELECT * FROM subs WHERE order_id=?", (o["id"],)).fetchone()


def sub_menu_text(uid: int, lang: str) -> str:
    plans = "\n".join(SUB_TX["plan"][lang].format(name=SUB_TX["name"][lang][k], price=money(p, lang), n=q) for k, (p, d, q) in SUB_PLANS.items())
    s = active_sub(uid)
    if s:
        left, rs = sub_day(s)
        status = SUB_TX["have"][lang].format(plan=SUB_TX["name"][lang][s["plan"]], till=fmt_local(datetime.strptime(s["ends"], "%Y-%m-%d %H:%M")),
                                             left=left, daily=sub_daily(s),
                                             reset=SUB_TX["reset"][lang].format(t=fmt_local(rs)) if rs and left < sub_daily(s) else "")
    else:
        status = SUB_TX["none"][lang]
    return SUB_TX["menu"][lang].format(pct=SUB_DISC, plans=plans + "\n\n" + SUB_TX["rule"][lang], status=status)


def sub_kb(lang: str):
    btns = [(f"{SUB_TX['name'][lang][k]} · {money(p, lang)}", f"sub:{k}", "success" if k == "month" else "primary")
            for k, (p, d, q) in SUB_PLANS.items()]
    return ikb([btns[:2], btns[2:], [(_gt("btn", lang), "giftm", "danger")],
                [(TEAM_TX["btn"].get(lang, TEAM_TX["btn"]["uz"]).format(n=TEAM_SEATS, sum=money(TEAM_PRICE, lang)), "teamb", "success")],
                [(_tt(SEM_TX["btn"], lang).format(n=SEM_N, sum=money(SEM_PRICE, lang)), "semb", "success")]])


# ------------------------------------------------------------------ 👤 profil (titul ma'lumotlari)
PROF_TX = {
    "saved": {"uz": "💾 Titul ma'lumotlaringiz profilga saqlandi — keyingi safar bir bosishda to'ldiriladi. O'zgartirish: /profil",
              "ru": "💾 Данные для титула сохранены в профиль — в следующий раз в одно нажатие. Изменить: /profil",
              "en": "💾 Title-page details saved to your profile — one tap next time. Edit: /profil"},
    "show": {"uz": "👤 <b>Profil</b> (titul uchun):\n\n{p}\n\nHar buyurtmada «👤 ...» tugmasi bilan bir bosishda to'ldiriladi.",
             "ru": "👤 <b>Профиль</b> (для титула):\n\n{p}\n\nВ каждом заказе заполняется кнопкой «👤 ...» в одно нажатие.",
             "en": "👤 <b>Profile</b> (title page):\n\n{p}"},
    "none": {"uz": "👤 Profil hali yo'q. Titul uchun ma'lumotlarni bir qatorda yozing:\n<i>F.I.Sh, guruh, OTM, o'qituvchi</i>",
             "ru": "👤 Профиля пока нет. Напишите в одну строку:\n<i>ФИО, группа, вуз, преподаватель</i>",
             "en": "👤 No profile yet. Write in one line:\n<i>Full name, group, university, teacher</i>"},
    "ask": {"uz": "✏️ Yangi ma'lumotni bir qatorda yozing:\n<i>F.I.Sh, guruh, OTM, o'qituvchi</i>", "ru": "✏️ Напишите новые данные одной строкой:\n<i>ФИО, группа, вуз, преподаватель</i>",
            "en": "✏️ Send new details in one line"},
    "edit": {"uz": "✏️ O'zgartirish", "ru": "✏️ Изменить", "en": "✏️ Edit"},
    "del": {"uz": "🗑 O'chirish", "ru": "🗑 Удалить", "en": "🗑 Delete"},
    "ok": {"uz": "✅ Saqlandi!", "ru": "✅ Сохранено!", "en": "✅ Saved!"},
    "gone": {"uz": "🗑 Profil o'chirildi.", "ru": "🗑 Профиль удалён.", "en": "🗑 Profile deleted."},
}


@router.message(Command("profil", "profile"))
async def profil_cmd(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    p_ = get_setting(f"prof_{m.from_user.id}")
    if not p_:
        await state.set_state(Extra.prof)
        return await m.answer(_tt(PROF_TX["none"], lang))
    await m.answer(_tt(PROF_TX["show"], lang).format(p=html.escape(p_)),
                   reply_markup=ikb([[(_tt(PROF_TX["edit"], lang), "prof:edit", "primary"), (_tt(PROF_TX["del"], lang), "prof:del", "danger")]]))


@router.callback_query(F.data.startswith("prof:"))
async def profil_cb(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await c.answer()
    if c.data == "prof:del":
        set_setting(f"prof_{c.from_user.id}", "")
        return await c.message.answer(_tt(PROF_TX["gone"], lang))
    await state.set_state(Extra.prof)
    await c.message.answer(_tt(PROF_TX["ask"], lang))


@router.message(Extra.prof, F.text, ~F.text.startswith("/"))
async def profil_set(m: Message, state: FSMContext):
    await state.clear()
    set_setting(f"prof_{m.from_user.id}", m.text.strip()[:300])
    await m.answer(_tt(PROF_TX["ok"], L(m.from_user.id)))


# ------------------------------------------------------------------ 📦 semestr paketi — 10 ta ish oldindan arzon
SEM_N, SEM_PRICE = int(os.getenv("SEM_N", "10")), int(os.getenv("SEM_PRICE", "79000"))
SEM_TX = {
    "btn": {"uz": "📦 Semestr paketi: {n} ta ish · {sum}", "ru": "📦 Пакет на семестр: {n} работ · {sum}", "en": "📦 Semester pack: {n} works · {sum}"},
    "info": {"uz": "📦 <b>Semestr paketi</b>\n\n<b>{n} ta ish</b> (slayd Start, mustaqil ish, referat) — jami <b>{sum}</b> (alohida olinsa {full}).\n"
                   "Muddati yo'q — butun semestr davomida xohlagan paytda ishlatasiz. Har buyurtmada avtomatik hisobdan yechiladi ✅",
             "ru": "📦 <b>Пакет на семестр</b>\n\n<b>{n} работ</b> (слайды Start, самостоятельные, рефераты) — всего <b>{sum}</b> (по отдельности {full}).\n"
                   "Без срока — используйте когда угодно в течение семестра. Списывается автоматически ✅",
             "en": "📦 <b>Semester pack</b>\n\n<b>{n} works</b> — <b>{sum}</b> total (separately {full}). No expiry ✅"},
    "buy": {"uz": "✅ Sotib olish", "ru": "✅ Купить", "en": "✅ Buy"},
    "ok": {"uz": "📦 <b>Semestr paketi faollashtirildi!</b> Hisobingizda {n} ta ish bor — keyingi buyurtmalar avtomatik shundan yechiladi 🎉",
           "ru": "📦 <b>Пакет на семестр активирован!</b> На счету {n} работ — следующие заказы спишутся автоматически 🎉",
           "en": "📦 <b>Semester pack activated!</b> {n} works on your balance 🎉"},
}


@router.callback_query(F.data == "semb")
async def sem_info(c: CallbackQuery):
    lang = L(c.from_user.id)
    await c.answer()
    await c.message.answer(_tt(SEM_TX["info"], lang).format(n=SEM_N, sum=money(SEM_PRICE, lang), full=money(SEM_N * 10000, lang)),
                           reply_markup=ikb([[(_tt(SEM_TX["buy"], lang), "semgo", "success")]]))


@router.callback_query(F.data == "semgo")
async def sem_buy(c: CallbackQuery, state: FSMContext, bot: Bot):
    await c.answer()
    await start_sub_purchase(c.message, state, bot, "month", c.from_user, sem=SEM_N)


# ------------------------------------------------------------------ 🤝 guruhdosh bilan bo'lib to'lash
SPLIT_TX = {
    "ask": {"uz": "🤝 Guruh loyihasimi? To'lovni guruhdoshlaringiz bilan <b>bo'lib to'lashingiz</b> mumkin — necha kishi?",
            "ru": "🤝 Групповой проект? Оплату можно <b>разделить с одногруппниками</b> — на сколько человек?",
            "en": "🤝 Group project? You can <b>split the payment</b> — between how many people?"},
    "made": {"uz": "🤝 <b>Bo'lindi: {n} kishi</b>\n\nSizning ulushingiz: <b>{mine}</b> — yuqoridagi karta raqamiga to'lab, chekni shu yerga yuboring.\n\n"
                   "Har bir guruhdoshga bittadan havola yuboring (har biri {share} to'laydi) 👇\n{links}\n\n"
                   "Hamma to'lagach ish avtomatik boshlanadi ✅",
             "ru": "🤝 <b>Разделено: {n} чел.</b>\n\nВаша доля: <b>{mine}</b> — оплатите на карту выше и пришлите чек сюда.\n\n"
                   "Отправьте каждому одногруппнику по ссылке (каждый платит {share}) 👇\n{links}\n\nКогда все оплатят — работа начнётся автоматически ✅",
             "en": "🤝 <b>Split: {n} people</b>\n\nYour share: <b>{mine}</b>. Send each classmate a link (each pays {share}) 👇\n{links}"},
    "share": {"uz": "📤 Guruhdoshlarga yuborish", "ru": "📤 Отправить одногруппникам", "en": "📤 Send to classmates"},
    "share_tx": {"uz": "🤝 «{t}» ishiga ulushingni to'la ({share}) — havolani bos 👇", "ru": "🤝 Оплати свою долю за «{t}» ({share}) — жми ссылку 👇",
                 "en": "🤝 Pay your share for «{t}» ({share}) 👇"},
    "friend": {"uz": "🤝 <b>{who}</b> sizni «{t}» ishiga ulush qo'shishga taklif qildi.", "ru": "🤝 <b>{who}</b> приглашает вас оплатить долю за «{t}».",
               "en": "🤝 <b>{who}</b> invites you to pay a share for «{t}»."},
    "taken": {"uz": "😔 Bu ulush havolasi allaqachon ishlatilgan.", "ru": "😔 Эта ссылка уже использована.", "en": "😔 This link was already used."},
    "paid_one": {"uz": "✅ {who} ulushini to'ladi ({k}/{n}).", "ru": "✅ {who} оплатил(а) долю ({k}/{n}).", "en": "✅ {who} paid ({k}/{n})."},
    "wait_all": {"uz": "✅ Ulushingiz tasdiqlandi! Guruhdoshlar to'lashini kutyapmiz ({k}/{n}) — hamma to'lagach ish darhol boshlanadi.",
                 "ru": "✅ Ваша доля подтверждена! Ждём одногруппников ({k}/{n}) — как только все оплатят, начнём.",
                 "en": "✅ Your share is confirmed! Waiting for classmates ({k}/{n})."},
}


def split_info(oid: int):
    try:
        return json.loads(get_setting(f"split_{oid}") or "null")
    except Exception:
        return None


def split_kb(oid: int, lang: str):
    return ikb([[(f"👥 {n}", f"split:{oid}:{n}", "primary") for n in (2, 3, 4)]])


@router.callback_query(F.data.startswith("split:"))
async def split_make(c: CallbackQuery, state: FSMContext):
    _, oid, n = c.data.split(":")
    oid, n = int(oid), int(n)
    o = get_order(oid)
    lang = L(c.from_user.id)
    if not o or o["user_id"] != c.from_user.id or o["status"] != "new" or split_info(oid) or not (2 <= n <= 4):
        return await c.answer("🙂", show_alert=False)
    await c.answer()
    share = -(-o["price"] // n // 1000) * 1000
    mine = max(0, o["price"] - share * (n - 1))
    kids = []
    for _ in range(n - 1):
        kid = create_order({"aud": o["audience"], "svc": "split", "pkg": "", "price": share, "full_price": share,
                            "topic": f"#{oid} ulushi — {o['topic'][:60]}", "deadline": "normal", "details": f"[split:{oid}]"}, c.from_user)
        set_status(kid, "hold")
        kids.append(kid)
    with db() as con:
        con.execute("UPDATE orders SET price=?, details=details || ? WHERE id=?", (mine, f" [🤝 {n} kishiga bo'lingan]", oid))
    set_setting(f"split_{oid}", json.dumps({"n": n, "kids": kids, "share": share}))
    links = "\n".join(f"{i}. https://t.me/{BOT_USERNAME}?start=split_{k}" for i, k in enumerate(kids, 1))
    share_txt = _tt(SPLIT_TX["share_tx"], lang).format(t=o["topic"][:50], share=money(share, lang))
    url = f"https://t.me/share/url?url={quote(f'https://t.me/{BOT_USERNAME}?start=split_{kids[0]}')}&text={quote(share_txt)}"
    await c.message.answer(_tt(SPLIT_TX["made"], lang).format(n=n, mine=money(mine, lang), share=money(share, lang), links=links),
                           reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=_tt(SPLIT_TX["share"], lang), url=url, style="success")]])
                           if len(kids) == 1 else None, link_preview_options=LinkPreviewOptions(is_disabled=True))


async def split_claim(m: Message, state: FSMContext, kid: int) -> bool:
    o = get_order(kid)
    if not o or o["service"] != "split":
        return False
    uid = m.from_user.id
    lang = L(uid)
    if o["status"] != "hold" and o["user_id"] != uid:
        await m.answer(_tt(SPLIT_TX["taken"], lang))
        return True
    owner = o["user_id"]
    if o["status"] == "hold" and uid == owner:
        await m.answer({"uz": "🙂 Bu havola guruhdoshingiz uchun — unga yuboring.", "ru": "🙂 Эта ссылка для одногруппника — отправьте ему."}.get(lang, "🙂"))
        return True
    if o["status"] == "hold":
        u = get_user(uid)
        with db() as con:
            con.execute("UPDATE orders SET user_id=?, username=?, full_name=?, status='new' WHERE id=?",
                        (uid, m.from_user.username, m.from_user.full_name, kid))
        try:
            set_referrer(uid, owner)
        except Exception:
            pass
    pr = get_order(int(re.search(r"split:(\d+)", o["details"] or "").group(1)))
    await m.answer(_tt(SPLIT_TX["friend"], lang).format(who=html.escape(pr["full_name"] or ""), t=html.escape(pr["topic"] or "")))
    await state.set_state(Order.cheque)
    await state.update_data(order_id=kid)
    await m.answer(payment_text(kid, o["price"], lang))
    return True


async def split_paid(bot: Bot, kid: int):
    """Ulush to'landi — egasiga xabar; hammasi to'langan bo'lsa asosiy buyurtma boshlanadi."""
    o = get_order(kid)
    pid = int(re.search(r"split:(\d+)", o["details"] or "").group(1))
    info = split_info(pid) or {}
    set_status(kid, "done")
    done = sum(1 for k in info.get("kids", []) if (get_order(k) or {"status": ""})["status"] == "done")
    pr = get_order(pid)
    pl = L(pr["user_id"])
    try:
        await bot.send_message(pr["user_id"], _tt(SPLIT_TX["paid_one"], pl).format(who=html.escape(o["full_name"] or ""),
                                                                    k=done + (1 if get_setting(f"splitpaid_{pid}") else 0), n=info.get("n", 2)))
    except Exception:
        pass
    if done == len(info.get("kids", [])) and get_setting(f"splitpaid_{pid}"):
        set_setting(f"splitgo_{pid}", "1")
        await approve_order(bot, pid, None, f"🤝 #{pid} — barcha ulushlar to'landi")


# ------------------------------------------------------------------ 📅 dars jadvali eslatmasi
SCH_TX = {
    "btn": {"uz": "📅 Dars jadvali", "ru": "📅 Расписание", "en": "📅 Timetable"},
    "send": {"uz": "📅 Dars jadvalingiz rasmini (yoki matnini) yuboring — har kuni ertalab o'sha kungi darslarni va har darsdan 15 daqiqa oldin eslatma yuboraman ⏰",
             "ru": "📅 Пришлите фото (или текст) расписания — каждое утро пришлю пары на день и напомню за 15 минут до каждой ⏰",
             "en": "📅 Send a photo (or text) of your timetable — I'll send daily summaries and 15-min reminders ⏰"},
    "saved": {"uz": "✅ <b>Jadval saqlandi!</b>\n\n{t}\n\nEslatmalar yoqildi ⏰ O'chirish: /jadval off", "ru": "✅ <b>Расписание сохранено!</b>\n\n{t}\n\nНапоминания включены ⏰ Выключить: /jadval off",
              "en": "✅ <b>Timetable saved!</b>\n\n{t}\n\nReminders on ⏰ Turn off: /jadval off"},
    "off": {"uz": "🔕 Dars eslatmalari o'chirildi.", "ru": "🔕 Напоминания о парах выключены.", "en": "🔕 Reminders off."},
    "morning": {"uz": "☀️ <b>Bugungi darslar</b>\n\n{t}\n\nOmad! 💪", "ru": "☀️ <b>Пары сегодня</b>\n\n{t}\n\nУдачи! 💪", "en": "☀️ <b>Today's classes</b>\n\n{t}"},
    "soon": {"uz": "⏰ 15 daqiqadan keyin: <b>{s}</b> ({tm}){room}", "ru": "⏰ Через 15 минут: <b>{s}</b> ({tm}){room}", "en": "⏰ In 15 min: <b>{s}</b> ({tm}){room}"},
    "fail": {"uz": "😔 Jadvalni o'qiy olmadim — aniqroq rasm yoki matn yuboring (kun, vaqt, fan).", "ru": "😔 Не смог прочитать — пришлите чётче (день, время, предмет).",
             "en": "😔 Couldn't read it — send a clearer one."},
}
DAYS = {"uz": ["Dushanba", "Seshanba", "Chorshanba", "Payshanba", "Juma", "Shanba", "Yakshanba"],
        "ru": ["Понедельник", "Вторник", "Среда", "Четверг", "Пятница", "Суббота", "Воскресенье"],
        "en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]}


def sch_get(uid: int) -> list:
    try:
        return json.loads(get_setting(f"sched_{uid}") or "[]")
    except Exception:
        return []


def sch_text(items: list, lang: str, day: int | None = None) -> str:
    dn = DAYS.get(lang, DAYS["uz"])
    out, cur = [], None
    for it in sorted(items, key=lambda x: (x["day"], x["time"])):
        if day is not None and it["day"] != day:
            continue
        if day is None and it["day"] != cur:
            cur = it["day"]; out.append(f"\n<b>{dn[cur - 1]}</b>")
        out.append(f"🕐 {it['time']} — {html.escape(it['subject'])}" + (f" · {html.escape(it.get('room', ''))}" if it.get("room") else ""))
    return "\n".join(out).strip()


async def sch_parse(m: Message, bot: Bot, text: str = "", f=None):
    lang = L(m.from_user.id)
    note = await m.answer(TOOL_TX["wait"][lang])
    blocks = []
    if f:
        t2, blocks = await tool_source(bot, [f])
        text = (text + "\n" + t2).strip()
    raw = await tool_ai("Siz dars jadvalini o'qiysiz. Rasm/matndan haftalik jadvalni chiqaring. day: 1=Dushanba ... 6=Shanba, 7=Yakshanba; "
                        "time: boshlanish vaqti HH:MM (24 soat; para raqami berilsa odatiy vaqtni taxmin qiling: 1-para 08:30, 2-para 10:00, 3-para 11:30, "
                        "4-para 13:30, 5-para 15:00); subject: fan nomi qisqa; room: xona (bo'lmasa bo'sh). Faqat JSON: "
                        '{"items": [{"day": 1, "time": "08:30", "subject": "...", "room": "..."}]}',
                        blocks + [{"type": "text", "text": text[:6000] or "Rasmdagi jadval."}], max_tokens=3000)
    js = AG.parse_json(raw) if raw else None
    items = []
    for it in (js or {}).get("items", []):
        try:
            d_ = int(it.get("day")); tm = str(it.get("time", ""))[:5]
            datetime.strptime(tm, "%H:%M")
            if 1 <= d_ <= 7 and it.get("subject"):
                items.append({"day": d_, "time": tm, "subject": str(it["subject"])[:60], "room": str(it.get("room") or "")[:20]})
        except Exception:
            continue
    try:
        await note.delete()
    except Exception:
        pass
    if not items:
        return await m.answer(_tt(SCH_TX["fail"], lang))
    set_setting(f"sched_{m.from_user.id}", json.dumps(items[:60], ensure_ascii=False))
    with db() as con:
        con.execute("CREATE TABLE IF NOT EXISTS sched_users(user_id INTEGER PRIMARY KEY)")
        con.execute("INSERT OR IGNORE INTO sched_users(user_id) VALUES(?)", (m.from_user.id,))
    await m.answer(_tt(SCH_TX["saved"], lang).format(t=sch_text(items, lang)))


@router.message(Command("jadval", "timetable"))
async def jadval_cmd(m: Message, state: FSMContext, command: CommandObject):
    lang = L(m.from_user.id)
    if (command.args or "").strip().lower() == "off":
        set_setting(f"sched_{m.from_user.id}", "[]")
        return await m.answer(_tt(SCH_TX["off"], lang))
    items = sch_get(m.from_user.id)
    await state.set_state(Extra.tool)
    await state.update_data(tool="sch")
    await m.answer((sch_text(items, lang) + "\n\n" if items else "") + _tt(SCH_TX["send"], lang))


async def schedule_loop(bot: Bot):
    await asyncio.sleep(30)
    while True:
        try:
            ln = local_now()
            with db() as con:
                con.execute("CREATE TABLE IF NOT EXISTS sched_users(user_id INTEGER PRIMARY KEY)")
                uids = [r[0] for r in con.execute("SELECT user_id FROM sched_users")]
            wd = ln.isoweekday()
            for uid in uids:
                items = sch_get(uid)
                if not items:
                    continue
                lang = L(uid)
                today = [x for x in items if x["day"] == wd]
                if today and ln.strftime("%H:%M") == "07:00" and get_setting(f"schm_{uid}") != ln.strftime("%Y-%m-%d"):
                    set_setting(f"schm_{uid}", ln.strftime("%Y-%m-%d"))
                    try:
                        await bot.send_message(uid, _tt(SCH_TX["morning"], lang).format(t=sch_text(items, lang, wd)))
                    except Exception:
                        pass
                soon = (ln + timedelta(minutes=15)).strftime("%H:%M")
                for x in today:
                    if x["time"] == soon:
                        k = f"schs_{uid}_{ln:%Y%m%d}_{x['time']}"
                        if not get_setting(k):
                            set_setting(k, "1")
                            try:
                                await bot.send_message(uid, _tt(SCH_TX["soon"], lang).format(
                                    s=html.escape(x["subject"]), tm=x["time"], room=f" · {html.escape(x['room'])}" if x.get("room") else ""))
                            except Exception:
                                pass
        except Exception as e:
            logging.warning("jadval: %s", e)
        await asyncio.sleep(60 - local_now().second + 1)


# ------------------------------------------------------------------ 🏫 kafedra paketi — bitta to'lov, bir nechta ustozga oylik obuna
TEAM_SEATS, TEAM_PRICE = int(os.getenv("TEAM_SEATS", "5")), int(os.getenv("TEAM_PRICE", "249000"))
TEAM_TX = {
    "btn": {"uz": "🏫 Kafedra paketi: {n} ustoz · {sum}", "ru": "🏫 Пакет кафедры: {n} преп. · {sum}", "en": "🏫 Department: {n} seats · {sum}"},
    "info": {"uz": "🏫 <b>Kafedra paketi</b>\n\n{n} ta ustozga <b>oylik obuna</b> — jami <b>{sum}</b> (alohida olinsa {full}).\n"
                   "To'lagach sizga {n} ta shaxsiy havola keladi — har bir hamkasbingizga bittadan yuborasiz, o'zingiz ham bittasini olasiz.",
             "ru": "🏫 <b>Пакет кафедры</b>\n\n<b>Месячная подписка</b> для {n} преподавателей — всего <b>{sum}</b> (по отдельности {full}).\n"
                   "После оплаты придут {n} личных ссылок — по одной каждому коллеге, одну можно взять себе.",
             "en": "🏫 <b>Department pack</b>\n\nMonthly plan for {n} teachers — <b>{sum}</b> total (separately {full}).\nAfter payment you get {n} personal links."},
    "buy": {"uz": "✅ Sotib olish", "ru": "✅ Купить", "en": "✅ Buy"},
    "ready": {"uz": "🏫 <b>Kafedra paketi tayyor!</b> Har bir ustozga bittadan havola yuboring 👇\n\n{links}\n\nHar bir havola bir marta ishlaydi, obuna 30 kun.",
              "ru": "🏫 <b>Пакет кафедры готов!</b> Отправьте каждому преподавателю по одной ссылке 👇\n\n{links}\n\nКаждая ссылка одноразовая, подписка на 30 дней.",
              "en": "🏫 <b>Department pack ready!</b> Send one link to each teacher 👇\n\n{links}"},
}


@router.callback_query(F.data == "teamb")
async def team_info(c: CallbackQuery):
    lang = L(c.from_user.id)
    await c.answer()
    await c.message.answer(TEAM_TX["info"].get(lang, TEAM_TX["info"]["uz"]).format(
        n=TEAM_SEATS, sum=money(TEAM_PRICE, lang), full=money(SUB_PLANS["month"][0] * TEAM_SEATS, lang)),
        reply_markup=ikb([[(TEAM_TX["buy"].get(lang, TEAM_TX["buy"]["uz"]), "teamgo", "success")]]))


@router.callback_query(F.data == "teamgo")
async def team_buy(c: CallbackQuery, state: FSMContext, bot: Bot):
    await c.answer()
    await start_sub_purchase(c.message, state, bot, "month", c.from_user, team=TEAM_SEATS)


async def team_issue(bot: Bot, o, seats: int):
    codes = json.loads(get_setting(f"teamof_{o['id']}") or "[]")
    while len(codes) < seats:
        code = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
        set_setting(f"giftc_{code}", json.dumps({"plan": "month", "from": o["user_id"], "oid": o["id"], "used": 0, "team": 1}))
        codes.append(code)
    set_setting(f"teamof_{o['id']}", json.dumps(codes))
    lang = L(o["user_id"])
    links = "\n".join(f"{i}. https://t.me/{BOT_USERNAME}?start=gift_{c_}" for i, c_ in enumerate(codes, 1))
    await bot.send_message(o["user_id"], TEAM_TX["ready"].get(lang, TEAM_TX["ready"]["uz"]).format(links=links),
                           link_preview_options=LinkPreviewOptions(is_disabled=True))


# ------------------------------------------------------------------ 🎁 sovg'a sertifikati — do'stga obuna sovg'a qilish
GIFT_TX = {
    "btn": {"uz": "🎁 Do'stga sovg'a qilish", "ru": "🎁 Подарить другу", "en": "🎁 Gift to a friend"},
    "pick": {"uz": "🎁 <b>Sovg'a sertifikati</b>\n\nQaysi obunani sovg'a qilasiz? To'lagach sizga <b>maxsus havola</b> keladi — "
                   "uni do'stingizga yuborasiz, u bosishi bilan obuna unga yoqiladi 💝",
             "ru": "🎁 <b>Подарочный сертификат</b>\n\nКакую подписку подарить? После оплаты придёт <b>особая ссылка</b> — "
                   "отправьте её другу, по нажатию подписка активируется у него 💝",
             "en": "🎁 <b>Gift certificate</b>\n\nWhich plan to gift? After payment you get a <b>special link</b> — send it to a friend 💝"},
    "ready": {"uz": "🎁 <b>Sovg'a sertifikati tayyor!</b>\n💎 {name}\n\nShu havolani do'stingizga yuboring 👇\n{link}\n\n"
                    "Do'stingiz bosishi bilan obuna unga yoqiladi va sizga xabar keladi.",
              "ru": "🎁 <b>Сертификат готов!</b>\n💎 {name}\n\nОтправьте другу эту ссылку 👇\n{link}\n\nКак только друг нажмёт — подписка активируется, а вам придёт уведомление.",
              "en": "🎁 <b>Gift certificate ready!</b>\n💎 {name}\n\nSend this link to your friend 👇\n{link}"},
    "share": {"uz": "📤 Do'stga yuborish", "ru": "📤 Отправить другу", "en": "📤 Send to a friend"},
    "share_tx": {"uz": "🎁 Senga sovg'a! Birzumda Tayyorla botida {name} — slayd va mustaqil ishlar bepul. Bosib ol 👇",
                 "ru": "🎁 Тебе подарок! {name} в боте Birzumda Tayyorla — слайды и работы бесплатно. Жми 👇",
                 "en": "🎁 A gift for you! {name} in Birzumda Tayyorla bot. Tap 👇"},
    "used": {"uz": "😔 Bu sovg'a havolasi allaqachon ishlatilgan.", "ru": "😔 Эта подарочная ссылка уже использована.",
             "en": "😔 This gift link has already been used."},
    "self": {"uz": "🙂 O'zingizga sovg'a qila olmaysiz — havolani do'stingizga yuboring!", "ru": "🙂 Себе подарить нельзя — отправьте ссылку другу!",
             "en": "🙂 You can't redeem your own gift — send it to a friend!"},
    "told": {"uz": "💝 Sovg'angiz yetib bordi! {who} {name}ni faollashtirdi. Rahmat! 🙏", "ru": "💝 Подарок получен! {who} активировал(а) {name}. Спасибо! 🙏",
             "en": "💝 Your gift was redeemed by {who}. Thank you! 🙏"},
}


def _gt(k, lang):
    return GIFT_TX[k].get(lang) or GIFT_TX[k]["uz"]


@router.callback_query(F.data == "giftm")
async def gift_menu(c: CallbackQuery):
    lang = L(c.from_user.id)
    btns = [(f"🎁 {SUB_TX['name'][lang][k]} · {money(p, lang)}", f"giftp:{k}", "primary") for k, (p, d, q) in SUB_PLANS.items()]
    await c.answer()
    await c.message.answer(_gt("pick", lang), reply_markup=ikb([btns[:2], btns[2:]]))


@router.callback_query(F.data.startswith("giftp:"))
async def gift_buy(c: CallbackQuery, state: FSMContext, bot: Bot):
    plan = c.data.split(":")[1]
    if plan not in SUB_PLANS:
        return await c.answer()
    await c.answer()
    await start_sub_purchase(c.message, state, bot, plan, c.from_user, gift=True)


async def gift_issue(bot: Bot, o):
    """To'langan sovg'a obunasi → kod va havola (obuna xaridorga emas, havola egasiga yoqiladi)."""
    code = get_setting(f"giftof_{o['id']}")
    if not code:
        code = secrets.token_urlsafe(6).replace("-", "x").replace("_", "y")
        set_setting(f"giftc_{code}", json.dumps({"plan": o["package"], "from": o["user_id"], "oid": o["id"], "used": 0}))
        set_setting(f"giftof_{o['id']}", code)
    lang = L(o["user_id"])
    link = f"https://t.me/{BOT_USERNAME}?start=gift_{code}"
    name = SUB_TX["name"][lang][o["package"]]
    share = f"https://t.me/share/url?url={quote(link)}&text=" + quote(_gt("share_tx", lang).format(name=name))
    await bot.send_message(o["user_id"], _gt("ready", lang).format(name=name, link=link),
                           reply_markup=InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(text=_gt("share", lang), url=share, style="success")]]),
                           link_preview_options=LinkPreviewOptions(is_disabled=True))


async def gift_redeem(m: Message, bot: Bot, code: str) -> bool:
    try:
        g = json.loads(get_setting(f"giftc_{code}") or "null")
    except Exception:
        g = None
    if not g:
        return False
    uid = m.from_user.id
    lang = L(uid)
    if g.get("used"):
        await m.answer(_gt("used", lang))
        return True
    if g["from"] == uid and not g.get("team"):
        await m.answer(_gt("self", lang))
        return True
    g["used"] = uid
    set_setting(f"giftc_{code}", json.dumps(g))
    try:
        set_referrer(uid, g["from"])  # sovg'a qilgan do'st — referal ham bo'ladi
    except Exception:
        pass
    s_ = activate_sub({"user_id": uid, "package": g["plan"], "id": -int(time.time() * 1000)})
    await m.answer(GIFT_SUB_TX.get(lang, GIFT_SUB_TX["uz"]).format(name=SUB_TX["name"][lang][g["plan"]], n=sub_daily(s_),
                                                                     end=fmt_local(datetime.strptime(s_["ends"], "%Y-%m-%d %H:%M"))))
    gl = L(g["from"])
    try:
        if g["from"] != uid:
            await bot.send_message(g["from"], _gt("told", gl).format(who=html.escape(m.from_user.first_name or ""),
                                                                     name=SUB_TX["name"][gl][g["plan"]]))
    except Exception:
        pass
    await notify_admins(bot, f"🎁 Sovg'a #{g['oid']} faollashtirildi: {who_html(uid, m.from_user.full_name, m.from_user.username)}")
    return True


@router.message(F.text.in_(btn_texts("sub")))
@router.message(Command("obuna", "sub", "podpiska"))
async def sub_menu(m: Message):
    lang = L(m.from_user.id)
    await m.answer(sub_menu_text(m.from_user.id, lang), reply_markup=sub_kb(lang))


async def start_sub_purchase(m: Message, state: FSMContext, bot: Bot, plan: str, user=None, gift: bool = False, team: int = 0, sem: int = 0):
    user = user or m.from_user
    lang = L(user.id)
    price = TEAM_PRICE if team else SEM_PRICE if sem else SUB_PLANS[plan][0]
    data = {"aud": "t" if team else "s", "svc": "sub", "pkg": "sem" if sem else plan, "price": price, "full_price": price,
            "topic": (f"🏫 Kafedra paketi ({team} ustoz)" if team else f"📦 Semestr paketi ({sem} ta ish)" if sem
                      else ("🎁 Sovg'a: " if gift else "") + SUB_TX["name"]["uz"][plan]),
            "deadline": "normal"}
    oid = create_order(data, user)
    if sem:
        set_setting(f"sem_{oid}", str(sem))
    if gift:
        set_setting(f"gift_{oid}", "1")
    if team:
        set_setting(f"team_{oid}", str(team))
    await state.set_state(Order.cheque)
    await state.update_data(order_id=oid)
    await m.answer(f"💎 <b>{data['topic'] if (team or sem) else SUB_TX['name'][lang][plan]}</b>\n\n" + payment_text(oid, price, lang), reply_markup=MAIN_KBS[lang])
    await notify_admins(bot, f"💎 Yangi obuna so'rovi #{oid}: {SUB_TX['name']['uz'][plan]} — {money(price)}\n"
                             f"👤 {html.escape(user.full_name)} (<code>{user.id}</code>) — chek kutilmoqda")


@router.callback_query(F.data.startswith("sub:"))
async def sub_buy(c: CallbackQuery, state: FSMContext, bot: Bot):
    plan = c.data.split(":")[1]
    if plan not in SUB_PLANS:
        await c.answer()
        return
    await c.answer()
    await start_sub_purchase(c.message, state, bot, plan, c.from_user)


GIFT_SUB_TX = {
    "uz": "🎁 <b>Sizga sovg'a!</b>\n💎 {name} faollashtirildi — kuniga {n} ta ish to'lovsiz.\n⏳ {end} gacha amal qiladi.",
    "ru": "🎁 <b>Вам подарок!</b>\n💎 {name} активирована — до {n} работ в день бесплатно.\n⏳ Действует до {end}.",
    "en": "🎁 <b>A gift for you!</b>\n💎 {name} is active — up to {n} works a day for free.\n⏳ Valid until {end}.",
}


@router.message(Command("obunaber", "givesub"))
async def give_sub_cmd(m: Message, command: CommandObject, bot: Bot):
    """Admin: /obunaber ID [day|week|month|year] — obunani sovg'a qilish (standart: hafta)."""
    if not is_admin(m.from_user.id):
        return
    parts = (command.args or "").split()
    user = find_user(parts[0]) if parts else None
    plan = (parts[1].lower() if len(parts) > 1 else "week")
    plan = {"kun": "day", "hafta": "week", "oy": "month", "yil": "year"}.get(plan, plan)
    if not user or plan not in SUB_PLANS:
        await m.answer("💎 Obuna sovg'a qilish: <code>/obunaber USER_ID</code> — 1 hafta\n"
                       "Boshqa muddat: <code>/obunaber USER_ID kun|hafta|oy|yil</code>")
        return
    uid = user["user_id"]
    s_ = activate_sub({"user_id": uid, "package": plan, "id": -int(time.time())})
    end = fmt_local(datetime.strptime(s_["ends"], "%Y-%m-%d %H:%M")) if s_ else "—"
    ul = L(uid)
    sent = True
    try:
        await bot.send_message(uid, GIFT_SUB_TX.get(ul, GIFT_SUB_TX["uz"]).format(
            name=SUB_TX["name"].get(ul, SUB_TX["name"]["uz"])[plan], n=sub_daily(s_) if s_ else SUB_DAILY, end=end))
    except Exception:
        sent = False
    await m.answer(f"💎 {html.escape(user['full_name'] or str(uid))} (<code>{uid}</code>): <b>{SUB_TX['name']['uz'][plan]}</b> berildi, "
                   f"{end} gacha.\n" + ("✅ Mijozga xabar yuborildi." if sent else "⚠️ Mijozga xabar yetmadi (botni bloklagan bo'lishi mumkin)."))


@router.message(Command("obunalar"))
async def subs_admin(m: Message):
    if not is_admin(m.from_user.id):
        return
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with db() as con:
        rows = con.execute("SELECT s.*, u.full_name FROM subs s LEFT JOIN users u ON u.user_id=s.user_id WHERE s.ends>? ORDER BY s.ends",
                           (now,)).fetchall()
    if not rows:
        await m.answer("Faol obuna yo'q.")
        return
    lines = [f"• {html.escape(r['full_name'] or str(r['user_id']))} — {r['plan']}, bugun {sub_daily(r) - sub_day(r)[0]}/{sub_daily(r)}, jami {r['used']}, "
             f"{fmt_local(datetime.strptime(r['ends'], '%Y-%m-%d %H:%M'))} gacha" for r in rows]
    await m.answer("💎 <b>Faol obunalar</b>\n\n" + "\n".join(lines))


# ------------------------------------------------------------------ 🎬 reklama, ✏️ tuzatish, 💬 yordam, ❓ FAQ
CX = {
    "fix_btn": {"uz": "✏️ Tuzatish so'rash", "ru": "✏️ Попросить правки", "en": "✏️ Request changes"},
    "fix_ask": {"uz": "✏️ Buyurtma #{oid}: <b>nimani o'zgartirish kerak?</b>\nAniq yozing (masalan: «3-slayddagi rasmni almashtiring, 5-slaydga raqam qo'shing»). Rasm/fayl ham yuborsangiz bo'ladi. Tuzatish <b>bepul</b> 🔁",
                "ru": "✏️ Заказ #{oid}: <b>что нужно изменить?</b>\nНапишите конкретно (например: «замените фото на 3-м слайде»). Можно приложить фото/файл. Правки <b>бесплатно</b> 🔁",
                "en": "✏️ Order #{oid}: <b>what should we change?</b>\nBe specific (e.g. «replace the photo on slide 3»). You can attach a photo/file. Revisions are <b>free</b> 🔁"},
    "fix_ok": {"uz": "✅ Qabul qilindi! Tuzatilgan variant shu chatga keladi.", "ru": "✅ Принято! Исправленный вариант придёт в этот чат.",
               "en": "✅ Got it! The revised version will arrive in this chat."},
    "faq_btn": {"uz": "❓ Savol-javob", "ru": "❓ Вопросы", "en": "❓ FAQ"},
    "sup_btn": {"uz": "💬 Adminga yozish", "ru": "💬 Написать админу", "en": "💬 Message admin"},
    "sup_ask": {"uz": "💬 Savolingizni yozing (rasm ham bo'ladi) — admin shu yerda javob beradi.",
                "ru": "💬 Напишите вопрос (можно с фото) — админ ответит здесь.", "en": "💬 Type your question (photos OK) — the admin will reply here."},
    "sup_ok": {"uz": "✅ Yuborildi! Javob shu chatga keladi.", "ru": "✅ Отправлено! Ответ придёт сюда.", "en": "✅ Sent! The reply will come here."},
    "sup_reply": {"uz": "💬 <b>Admin javobi:</b>\n", "ru": "💬 <b>Ответ админа:</b>\n", "en": "💬 <b>Admin reply:</b>\n"},
    "faq": {"uz": "❓ <b>Ko'p beriladigan savollar</b>\n\n<b>Qanday to'layman?</b> — Buyurtma oxirida karta raqami chiqadi. O'tkazib, chek rasmini yuborasiz.\n\n"
                  "<b>Qancha vaqtda tayyor?</b> — Ko'p ishlar to'lovdan keyin bir necha daqiqada avtomatik keladi. Murakkab ishlar — paketga qarab 3–12 soat.\n\n"
                  "<b>Tuzatish bepulmi?</b> — Ha. Ish kelgach «✏️ Tuzatish so'rash» ni bosing.\n\n"
                  "<b>Rasmlarimni qo'shasizmi?</b> — Ha. Buyurtmada galereyadan yuboring; sifat yo'qolmasin desangiz 📎 Fayl qilib.\n\n"
                  "<b>Qaysi formatda beriladi?</b> — Slayd: PPTX (xohlasangiz PDF), yozma ishlar: Word (DOCX).\n\n"
                  "<b>Lotin yoki kirill?</b> — Qaysi birini tanlasangiz, o'shanda.",
            "ru": "❓ <b>Частые вопросы</b>\n\n<b>Как оплатить?</b> — В конце заказа появится номер карты. Переведите и отправьте фото чека.\n\n"
                  "<b>Когда будет готово?</b> — Большинство работ приходит автоматически через несколько минут после оплаты. Сложные — 3–12 часов по пакету.\n\n"
                  "<b>Правки бесплатно?</b> — Да. После получения нажмите «✏️ Попросить правки».\n\n"
                  "<b>Добавите мои фото?</b> — Да. Отправьте их при заказе; для лучшего качества — через 📎 Файл.\n\n"
                  "<b>Формат?</b> — Слайды: PPTX (по желанию PDF), письменные работы: Word (DOCX).",
            "en": "❓ <b>FAQ</b>\n\n<b>How do I pay?</b> — The card number appears at the end of the order. Transfer and send the receipt photo.\n\n"
                  "<b>How fast?</b> — Most work arrives automatically minutes after payment. Complex work: 3–12 hours by package.\n\n"
                  "<b>Are revisions free?</b> — Yes. Tap «✏️ Request changes» after delivery.\n\n"
                  "<b>Will you add my photos?</b> — Yes. Send them when ordering; for best quality use 📎 File.\n\n"
                  "<b>Format?</b> — Slides: PPTX (PDF on request), papers: Word (DOCX)."},
}


def fix_kb(oid: int, lang: str):
    o = get_order(oid)
    if o and o["audience"] == "t":  # 📈 o'qituvchi rejimi: dars ishlanmasi + test + baholash bir joyda
        return ikb([[(XT_TX["les_btn"][lang], f"xt:les:{oid}", "success"), (XT_TX["test_btn"][lang], f"xt:test:{oid}", "success")],
                    [(XT_TX["rub_btn"][lang], f"xt:rub:{oid}", "success")],
                    [(CX["fix_btn"][lang], f"fix:{oid}", "primary")]])
    return ikb([[(XT_TX["def_btn"][lang], f"xt:def:{oid}", "success"), (XT_TX["test_btn"][lang], f"xt:test:{oid}", "success")],
                [(CX["fix_btn"][lang], f"fix:{oid}", "primary")]])


# ------------------------------------------------------------------ 🎤 himoya yordamchisi · 🧪 test va flesh-kartalar (bepul, Haiku)
XT_TX = {
    "def_btn": {"uz": "🎤 Himoyaga tayyorlanish", "ru": "🎤 Подготовка к защите", "en": "🎤 Defense prep"},
    "test_btn": {"uz": "🧪 Test va kartalar", "ru": "🧪 Тест и карточки", "en": "🧪 Quiz & flashcards"},
    "wait": {"uz": "⏳ Tayyorlanmoqda… 20–40 soniya", "ru": "⏳ Готовлю… 20–40 секунд", "en": "⏳ Preparing… 20–40 seconds"},
    "def_cap": {"uz": "🎤 <b>Himoyaga tayyorlanish</b> — #{oid}\n\nHar bir qism uchun nima deyish kerak + o'qituvchi beradigan 10 ta savol va javoblari. Omad! 🍀",
                "ru": "🎤 <b>Подготовка к защите</b> — #{oid}\n\nЧто говорить по каждой части + 10 вопросов преподавателя с ответами. Удачи! 🍀",
                "en": "🎤 <b>Defense prep</b> — #{oid}\n\nWhat to say for each part + 10 likely teacher questions with answers. Good luck! 🍀"},
    "test_cap": {"uz": "🧪 <b>Test va flesh-kartalar</b> — #{oid}\n\n15 ta test (javoblar oxirida) va 15 ta karta — imtihonga tayyorlaning 💪",
                 "ru": "🧪 <b>Тест и флеш-карточки</b> — #{oid}\n\n15 вопросов (ответы в конце) и 15 карточек — готовьтесь к экзамену 💪",
                 "en": "🧪 <b>Quiz & flashcards</b> — #{oid}\n\n15 questions (answers at the end) and 15 cards — get exam-ready 💪"},
    "les_btn": {"uz": "📝 Dars ishlanmasi", "ru": "📝 План урока", "en": "📝 Lesson plan"},
    "rub_btn": {"uz": "📋 Baholash mezonlari", "ru": "📋 Критерии оценивания", "en": "📋 Grading rubric"},
    "les_cap": {"uz": "📝 <b>Dars ishlanmasi</b> — #{oid}\n\nMaqsad, bosqichlar va vaqt, metodlar, uyga vazifa — darsga tayyor 👩‍🏫",
                "ru": "📝 <b>План урока</b> — #{oid}\n\nЦели, этапы и время, методы, домашнее задание — готово к уроку 👩‍🏫",
                "en": "📝 <b>Lesson plan</b> — #{oid}\n\nGoals, stages and timing, methods, homework — ready to teach 👩‍🏫"},
    "rub_cap": {"uz": "📋 <b>Baholash mezonlari</b> — #{oid}\n\nMezonlar, ballar va «a'lo / yaxshi / qoniqarli» tavsifi — jadval ko'rinishida",
                "ru": "📋 <b>Критерии оценивания</b> — #{oid}\n\nКритерии, баллы и описание «отлично / хорошо / удовл.» — в таблице",
                "en": "📋 <b>Grading rubric</b> — #{oid}\n\nCriteria, points and excellent / good / fair descriptors — as a table"},
    "fail": {"uz": "😔 Hozir tayyorlab bo'lmadi, birozdan keyin qayta bosing.", "ru": "😔 Сейчас не получилось, попробуйте чуть позже.",
             "en": "😔 Couldn't prepare it now, please try again later."},
}
LANG_NAME = {"uz": "o'zbek (lotin)", "ru": "русский", "en": "English", "ky": "кыргыз тили (кирилл)", "kk": "қазақ тілі (кирилл)", "tg": "забони тоҷикӣ (кириллӣ)"}
XT_SCHEMA = {
    "les": {"type": "object", "additionalProperties": False, "required": ["goals", "stages", "homework"], "properties": {
        "goals": {"type": "array", "items": {"type": "string"}},
        "stages": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["name", "minutes", "text"],
                                              "properties": {"name": {"type": "string"}, "minutes": {"type": "integer"}, "text": {"type": "string"}}}},
        "homework": {"type": "string"}}},
    "rub": {"type": "object", "additionalProperties": False, "required": ["criteria"], "properties": {
        "criteria": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                                                "required": ["name", "points", "excellent", "good", "fair"],
                                                "properties": {"name": {"type": "string"}, "points": {"type": "integer"},
                                                               "excellent": {"type": "string"}, "good": {"type": "string"}, "fair": {"type": "string"}}}}}},
    "def": {"type": "object", "additionalProperties": False, "required": ["speech", "questions"], "properties": {
        "speech": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["part", "text"],
                                              "properties": {"part": {"type": "string"}, "text": {"type": "string"}}}},
        "questions": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["q", "a"],
                                                 "properties": {"q": {"type": "string"}, "a": {"type": "string"}}}}}},
    "test": {"type": "object", "additionalProperties": False, "required": ["quiz", "cards"], "properties": {
        "quiz": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["q", "options", "answer"],
                                            "properties": {"q": {"type": "string"}, "options": {"type": "array", "items": {"type": "string"}},
                                                           "answer": {"type": "integer"}}}},
        "cards": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["front", "back"],
                                             "properties": {"front": {"type": "string"}, "back": {"type": "string"}}}}}},
}


def _lg(d: dict, lang: str):
    """Ichki lug'at: til bo'lmasa — qirg'izcha tarjima (kesh) yoki ruscha."""
    if lang in d:
        return d[lang]
    ru = d.get("ru", d.get("uz"))
    return _TRMAP.get(lang, {}).get(ru, ru) if isinstance(ru, str) else ru


def xt_docx(kind: str, d: dict, o, lang: str) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor
    doc = Document()
    st = doc.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(13)
    H = {"les": {"uz": "Dars ishlanmasi", "ru": "План урока", "en": "Lesson plan"},
         "rub": {"uz": "Baholash mezonlari", "ru": "Критерии оценивания", "en": "Grading rubric"},
         "def": {"uz": "Himoyaga tayyorlanish", "ru": "Подготовка к защите", "en": "Defense preparation"},
         "test": {"uz": "Test va flesh-kartalar", "ru": "Тест и флеш-карточки", "en": "Quiz and flashcards"}}
    doc.add_heading(f"{H[kind][lang]}: {o['topic']}", 1)
    if kind == "les":
        doc.add_heading(_lg({"uz": "Dars maqsadlari", "ru": "Цели урока", "en": "Goals"}, lang), 2)
        for g in d.get("goals", []):
            doc.add_paragraph(g, style="List Bullet")
        doc.add_heading(_lg({"uz": "Dars bosqichlari", "ru": "Этапы урока", "en": "Stages"}, lang), 2)
        t = doc.add_table(rows=1, cols=3); t.style = "Table Grid"
        for i, h in enumerate(_lg({"uz": ["Bosqich", "Vaqt", "Mazmun va metod"], "ru": ["Этап", "Время", "Содержание и метод"],
                               "en": ["Stage", "Time", "Content and method"]}, lang)):
            t.rows[0].cells[i].text = h
        for st_ in d.get("stages", []):
            r = t.add_row().cells
            r[0].text = st_.get("name", ""); r[1].text = f"{st_.get('minutes', '')} daq"; r[2].text = st_.get("text", "")
        doc.add_heading(_lg({"uz": "Uyga vazifa", "ru": "Домашнее задание", "en": "Homework"}, lang), 2)
        doc.add_paragraph(d.get("homework", ""))
    elif kind == "rub":
        t = doc.add_table(rows=1, cols=5); t.style = "Table Grid"
        for i, h in enumerate(_lg({"uz": ["Mezon", "Ball", "A'lo", "Yaxshi", "Qoniqarli"], "ru": ["Критерий", "Баллы", "Отлично", "Хорошо", "Удовл."],
                               "en": ["Criterion", "Points", "Excellent", "Good", "Fair"]}, lang)):
            t.rows[0].cells[i].text = h
        tot = 0
        for c_ in d.get("criteria", []):
            r = t.add_row().cells
            r[0].text = c_.get("name", ""); r[1].text = str(c_.get("points", "")); r[2].text = c_.get("excellent", "")
            r[3].text = c_.get("good", ""); r[4].text = c_.get("fair", "")
            tot += int(c_.get("points") or 0)
        doc.add_paragraph(f"{_lg({'uz': 'Jami', 'ru': 'Итого', 'en': 'Total', 'ky': 'Бардыгы'}, lang)}: {tot}")
    elif kind == "def":
        doc.add_heading(_lg({"uz": "Nutq matni", "ru": "Текст выступления", "en": "Speech"}, lang), 2)
        for s_ in d.get("speech", []):
            p = doc.add_paragraph(); r = p.add_run(s_.get("part", "")); r.bold = True; r.font.color.rgb = RGBColor(0x6A, 0x1B, 0x9A)
            doc.add_paragraph(s_.get("text", ""))
        doc.add_heading(_lg({"uz": "Ehtimoliy savollar va javoblar", "ru": "Возможные вопросы и ответы", "en": "Likely questions and answers"}, lang), 2)
        for i, q in enumerate(d.get("questions", []), 1):
            p = doc.add_paragraph(); r = p.add_run(f"{i}. {q.get('q', '')}"); r.bold = True
            doc.add_paragraph("→ " + q.get("a", ""))
    else:
        doc.add_heading(_lg({"uz": "Test", "ru": "Тест", "en": "Quiz"}, lang), 2)
        keys = []
        for i, q in enumerate(d.get("quiz", []), 1):
            p = doc.add_paragraph(); r = p.add_run(f"{i}. {q.get('q', '')}"); r.bold = True
            for j, opt in enumerate(q.get("options", [])[:4]):
                doc.add_paragraph(f"   {'ABCD'[j]}) {opt}")
            a = q.get("answer", 0)
            keys.append(f"{i}-{'ABCD'[a] if isinstance(a, int) and 0 <= a < 4 else '?'}")
        doc.add_heading(_lg({"uz": "Flesh-kartalar", "ru": "Флеш-карточки", "en": "Flashcards"}, lang), 2)
        t = doc.add_table(rows=0, cols=2); t.style = "Table Grid"
        for c_ in d.get("cards", []):
            row = t.add_row().cells
            row[0].text = c_.get("front", ""); row[1].text = c_.get("back", "")
            row[0].paragraphs[0].runs[0].bold = True if row[0].paragraphs[0].runs else False
        doc.add_heading(_lg({"uz": "Javoblar", "ru": "Ответы", "en": "Answer key"}, lang), 2)
        doc.add_paragraph(", ".join(keys))
    out = io.BytesIO(); doc.save(out)
    return out.getvalue()


@router.callback_query(F.data.startswith("xt:"))
async def xt_make(c: CallbackQuery, bot: Bot):
    _, kind, oid = c.data.split(":")
    oid = int(oid)
    o = get_order(oid)
    lang = L(c.from_user.id)
    if not o or (o["user_id"] != c.from_user.id and not is_admin(c.from_user.id)) or kind not in XT_SCHEMA:
        await c.answer()
        return
    key = f"xt_{kind}_{oid}"
    fid = get_setting(key)
    cap = XT_TX[kind + "_cap"][lang].format(oid=oid)
    if fid:  # bir marta tayyorlangan — qayta yuboramiz (pul sarflanmaydi)
        await c.answer()
        await bot.send_document(c.from_user.id, fid, caption=cap,
                                reply_markup=ikb([[(_tt(VID_TX["listen"], lang), f"ttsd:{oid}", "success")]]) if kind == "def" and get_setting(f"xt_speech_{oid}") else None)
        return
    await c.answer(XT_TX["wait"][lang])
    await bot.send_chat_action(c.from_user.id, "upload_document")
    ctx = f"Mavzu: {o['topic']}\nXizmat: {o['service']}\nQo'shimcha: {(o['details'] or '')[:600]}"
    if kind == "les":
        task = ("Shu mavzu bo'yicha 45 daqiqalik dars ishlanmasi: goals — 3 ta maqsad (ta'limiy, tarbiyaviy, rivojlantiruvchi); "
                "stages — 5–7 bosqich (tashkiliy qism, uy vazifasini so'rash, yangi mavzu, mustahkamlash, baholash, uyga vazifa), "
                "minutes yig'indisi 45, text — mazmun va interfaol metod; homework — aniq uy vazifasi.")
    elif kind == "rub":
        task = ("Shu mavzudagi ish/taqdimot/javobni baholash uchun 5–6 mezonli rubrika: har mezon — nomi, ball (jami 100), "
                "a'lo, yaxshi va qoniqarli darajalar uchun 1–2 gapli aniq tavsif.")
    elif kind == "def":
        task = ("Talaba shu mavzudagi taqdimot/ishini himoya qiladi. 1) speech: 6–8 qism (Kirish, asosiy qismlar, Xulosa) — "
                "har biri uchun 3–5 gapli, og'zaki aytishga qulay nutq matni. 2) questions: o'qituvchi berishi ehtimoli yuqori 10 ta savol "
                "va har biriga 2–4 gapli aniq javob.")
    else:
        task = ("Shu mavzu bo'yicha: 1) quiz: 15 ta test, har birida 4 ta variant, answer — to'g'ri variant indeksi (0–3), "
                "to'g'ri javob joyi aralash bo'lsin. 2) cards: 15 ta flesh-karta (front — atama yoki savol, back — qisqa javob).")
    raw = await agent_ask(f"Siz tajribali o'qituvchisiz. Javob tili: {LANG_NAME.get(lang, 'uz')}. Faktlar aniq bo'lsin, o'ylab topma.",
                          f"{ctx}\n\n{task}", 6000, XT_SCHEMA[kind])
    try:
        d = json.loads(raw)
        data = await asyncio.to_thread(xt_docx, kind, d, o, lang)
    except Exception as e:
        logging.warning("xt %s #%s: %s", kind, oid, e)
        await bot.send_message(c.from_user.id, XT_TX["fail"][lang])
        return
    name = {"def": "himoya", "test": "test", "les": "dars_ishlanmasi", "rub": "baholash"}[kind]
    if kind == "def":
        set_setting(f"xt_speech_{oid}", "\n\n".join(f"{x.get('part', '')}. {x.get('text', '')}" for x in d.get("speech", []))[:6000])
    msg = await bot.send_document(c.from_user.id, BufferedInputFile(data, f"{name}_{oid}.docx"), caption=cap,
                                  reply_markup=ikb([[(_tt(VID_TX["listen"], lang), f"ttsd:{oid}", "success")]]) if kind == "def" else None)
    if msg and msg.document:
        set_setting(key, msg.document.file_id)


@router.callback_query(F.data.startswith("fix:"))
async def fix_start(c: CallbackQuery, state: FSMContext):
    oid = int(c.data.split(":")[1])
    o = get_order(oid)
    if not o or o["user_id"] != c.from_user.id:
        await c.answer()
        return
    await c.answer()
    await state.set_state(FixReq.text)
    await state.update_data(fix_oid=oid)
    await c.message.answer(CX["fix_ask"][L(c.from_user.id)].format(oid=oid))


AUTO_FIX_MAX = 1000  # amalda cheksiz — tuzatishlar to'liq avtomatik
FIX_TX = {
    "auto": {"uz": "🤖 Qabul qilindi! Tuzatishni bot hozir o'zi bajaradi — yangi fayl bir necha daqiqada shu chatga keladi.",
             "ru": "🤖 Принято! Бот сейчас сам внесёт правки — новый файл придёт в этот чат через несколько минут.",
             "en": "🤖 Got it! The bot is making the changes now — the new file will arrive here in a few minutes."},
    "need_text": {"uz": "✍️ Iltimos, nimani o'zgartirish kerakligini <b>matn bilan</b> yozing (masalan: «5-slaydga yugurish masofalarini qo'shing»).",
                  "ru": "✍️ Пожалуйста, напишите <b>текстом</b>, что нужно изменить (например: «добавьте на 5-й слайд дистанции бега»).",
                  "en": "✍️ Please describe the changes <b>in text</b> (e.g. «add running distances to slide 5»)."},
}


@router.message(FixReq.text, ~F.text.startswith("/") | ~F.text)
async def fix_got(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data()).get("fix_oid")
    await state.clear()
    o = get_order(oid)
    lang = L(m.from_user.id)
    with db() as con:
        con.execute("UPDATE orders SET status='work' WHERE id=?", (oid,))
    text = (m.text or m.caption or "").strip()
    try:
        n_fix = int(get_setting(f"fix_n_{oid}", "0") or 0)
    except ValueError:
        n_fix = 0
    # avtomatik: bot o'zi yasagan ish, matnli so'rov, rasm/fayl yo'q, limit tugamagan
    auto = bool(o and auto_ready(o) and text and n_fix < AUTO_FIX_MAX)
    if not text and o and auto_ready(o):
        # faqat rasm/fayl, izohsiz — mijozdan nimani o'zgartirishni yozishni so'raymiz
        await state.set_state(FixReq.text)
        await state.update_data(fix_oid=oid)
        await m.answer(FIX_TX["need_text"].get(lang) or FIX_TX["need_text"]["uz"])
        return
    for aid in ([] if auto else ADMIN_IDS):  # avtomatik bo'lsa adminga hech narsa yubormaymiz
        try:
            await bot.send_message(aid, f"✏️ <b>Tuzatish so'raldi</b> — #{oid} {html.escape(service_label(o))}\n"
                                        f"👤 {html.escape(m.from_user.full_name)} (<code>{m.from_user.id}</code>)\n\n"
                                        + (f"🤖 Bot avtomatik tuzatyapti ({n_fix + 1}/{AUTO_FIX_MAX}). "
                                           f"Natija sizga ham keladi; o'zingiz yubormoqchi bo'lsangiz: /yubor_{oid}" if auto else
                                           f"Tuzatilgan faylni yuborish: /yubor_{oid}"))
            await bot.copy_message(aid, m.chat.id, m.message_id)
        except Exception as e:
            logging.warning("Tuzatish so'rovi yuborilmadi: %s", e)
    if auto:
        set_setting(f"fix_n_{oid}", str(n_fix + 1))
        await m.answer(FIX_TX["auto"].get(lang) or FIX_TX["auto"]["uz"], reply_markup=mkb(m.from_user.id))
        asyncio.create_task(run_auto(bot, oid, True, fix=text[:2000]))
        return
    await m.answer(CX["fix_ok"][lang], reply_markup=mkb(m.from_user.id))


@router.callback_query(F.data.startswith("payinfo:"))
async def payinfo_cb(c: CallbackQuery):
    oid = int(c.data.split(":")[1])
    o = get_order(oid)
    lang = L(c.from_user.id)
    await c.answer()
    if not o or o["user_id"] != c.from_user.id:
        return
    if o["status"] != "new":
        await c.message.answer({"uz": "✅ Bu buyurtma to'lovi allaqachon qabul qilingan.",
                                "ru": "✅ Оплата этого заказа уже принята.",
                                "en": "✅ This order is already paid."}.get(lang, "✅"))
        return
    await c.message.answer(payment_text(oid, o["price"], lang))


@router.message(Command("eslatma"))
async def eslatma_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    parts = (m.text or "").split()
    if len(parts) >= 3 and parts[1] in ("chegirma", "skidka") and parts[2].isdigit():
        set_setting("pay_disc", str(max(0, min(50, int(parts[2])))))
    d = pay_disc()
    with db() as con:
        n = con.execute("SELECT COUNT(*) FROM orders WHERE status='new' AND price>0").fetchone()[0]
    await m.answer("⏰ <b>To'lov eslatmalari</b>\n\n"
                   f"• {REMIND_PAY_HOURS} soatdan keyin: «to'lov kutilmoqda» + bepul 1-slayd namunasi + 💳 tugma\n"
                   f"• 24 soatdan keyin (Sotuvchi agent, 10:00–21:00): Instagram taklifi yoki <b>−{d}%</b> chegirma"
                   + (" (o'chiq)" if not d else "") + "\n\n"
                   f"Hozir to'lov kutilayotgan: <b>{n}</b> ta\n\n"
                   "Chegirmani o'zgartirish: <code>/eslatma chegirma 15</code> (0 — o'chirish)")


@router.callback_query(F.data.startswith("help:"))
async def help_cb(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    await c.answer()
    if c.data == "help:faq":
        await c.message.answer(CX["faq"][lang])
    else:
        await state.set_state(Support.text)
        await c.message.answer(CX["sup_ask"][lang])


@router.message(Command("faq", "savol"))
async def faq_cmd(m: Message):
    await m.answer(CX["faq"][L(m.from_user.id)])


@router.message(Command("yordam", "support"))
async def support_cmd(m: Message, state: FSMContext):
    await state.set_state(Support.text)
    await m.answer(CX["sup_ask"][L(m.from_user.id)])


@router.message(Support.text)
async def support_got(m: Message, state: FSMContext, bot: Bot):
    await state.clear()
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, f"💬 <b>Mijozdan savol</b> — {html.escape(m.from_user.full_name)} (<code>{m.from_user.id}</code>)\n"
                                        f"Javob: <code>/javob {m.from_user.id} matn</code>")
            await bot.copy_message(aid, m.chat.id, m.message_id)
        except Exception as e:
            logging.warning("Savol yuborilmadi: %s", e)
    await m.answer(CX["sup_ok"][L(m.from_user.id)], reply_markup=mkb(m.from_user.id))


@router.message(Command("javob"))
async def javob_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    parts = (command.args or "").split(maxsplit=1)
    if len(parts) < 2 or not parts[0].isdigit():
        await m.answer("Ishlatish: <code>/javob 123456789 matn</code>")
        return
    uid = int(parts[0])
    try:
        await bot.send_message(uid, CX["sup_reply"][L(uid)] + html.escape(parts[1]))
        await m.answer("✅ Javob yuborildi")
    except Exception as e:
        await m.answer(f"❌ Yuborilmadi: {html.escape(str(e))[:200]}")


# --- 🎬 reklama video (/start da birinchi marta)
AD_FILE = BASE / "reklama.mp4"


def sync_ad_file():
    """Repodagi reklama.mp4 almashtirilgan bo'lsa — eski file_id ni o'chiradi va hamma uni yana bir marta ko'radi."""
    if not AD_FILE.exists():
        return
    import hashlib
    h = hashlib.md5(AD_FILE.read_bytes()).hexdigest()
    if get_setting("ad_hash") != h:
        set_setting("ad_hash", h)
        set_setting("ad_file_id", None)
        with db() as con:
            con.execute("UPDATE users SET ad_seen=0")
        logging.info("Yangi reklama video aniqlandi — hamma uni bir marta ko'radi")


async def send_ad(m: Message):
    fid = get_setting("ad_file_id")
    try:
        if fid:
            await m.answer_video(fid)
        elif AD_FILE.exists():
            msg = await m.answer_video(FSInputFile(AD_FILE), width=1080, height=1350, supports_streaming=True)
            if msg and msg.video:
                set_setting("ad_file_id", msg.video.file_id)
    except Exception as e:
        logging.warning("Reklama yuborilmadi: %s", e)


@router.message(F.video, F.caption.regexp(r"(?i)^/reklama\b"))
async def set_ad(m: Message):
    if not is_admin(m.from_user.id):
        return
    set_setting("ad_file_id", m.video.file_id)
    if AD_FILE.exists():
        import hashlib
        set_setting("ad_hash", hashlib.md5(AD_FILE.read_bytes()).hexdigest())
    with db() as con:
        con.execute("UPDATE users SET ad_seen=0")
    await m.answer("✅ Reklama video yangilandi. Endi /start bosgan har bir foydalanuvchi uni bir marta ko'radi.")


@router.message(Command("reklama"))
async def show_ad_cmd(m: Message):
    await send_ad(m)


# ------------------------------------------------------------------ ⏰ eslatmalar (muddat va to'lov)
PKG_HOURS = {"oddiy": 1, "start": 3, "pro": 6, "premium": 12}  # to'lovdan keyin, soatda
URGENT_HOURS = 2
OTHER_HOURS = 6                                       # paketsiz xizmatlar (mustaqil ish, referat…)
WORK_FROM, WORK_TO = 10, 22                           # tunda tushsa — ertalab 10:00 ga


def due_time(o):
    """Tayyor bo'lish muddati (UTC). Tunga (22:00–10:00, Toshkent) tushsa — ertalab 10:00."""
    from datetime import timedelta
    start = parse_dt(o["paid_at"] or o["created_at"])
    if not start:
        return None
    hours = URGENT_HOURS if o["deadline"] == "urgent" else PKG_HOURS.get(o["package"] or "", OTHER_HOURS)
    local = start + timedelta(hours=TZ_OFFSET + hours)
    if local.hour >= WORK_TO:
        local = (local + timedelta(days=1)).replace(hour=WORK_FROM, minute=0)
    elif local.hour < WORK_FROM:
        local = local.replace(hour=WORK_FROM, minute=0)
    return local - timedelta(hours=TZ_OFFSET)


def fmt_local(d) -> str:
    from datetime import timedelta
    return (d + timedelta(hours=TZ_OFFSET)).strftime("%d.%m %H:%M")


async def check_reminders(bot: Bot):
    from datetime import timedelta
    now = datetime.now()
    with db() as con:
        unpaid = con.execute("SELECT * FROM orders WHERE status='new' AND remind_pay=0").fetchall()
        working = con.execute("SELECT * FROM orders WHERE status='work' AND remind_adm<2").fetchall()
    for o in unpaid:
        created = parse_dt(o["created_at"])
        if created and now - created >= timedelta(hours=REMIND_PAY_HOURS):
            with db() as con:
                con.execute("UPDATE orders SET remind_pay=1 WHERE id=?", (o["id"],))
            try:
                await bot.send_message(o["user_id"], fx(L(o["user_id"]), "pay_remind", oid=o["id"]),
                                       reply_markup=pay_btn_kb(o["id"], L(o["user_id"])))
                await send_cover_preview(bot, o, L(o["user_id"]))
            except Exception as e:
                logging.info("To'lov eslatmasi yuborilmadi: %s", e)
    for o in working:
        due = due_time(o)
        if not due:
            continue
        level = 2 if now >= due else 1 if now >= due - timedelta(hours=1) else 0
        if level > o["remind_adm"]:
            with db() as con:
                con.execute("UPDATE orders SET remind_adm=? WHERE id=?", (level, o["id"]))
            head = "🔴 <b>Muddat o'tdi!</b>" if level == 2 else "⏰ <b>Muddat yaqin</b> — 1 soatdan kam qoldi"
            await notify_admins(bot, f"{head} — #{o['id']} {html.escape(service_label(o))}\n"
                                     f"📝 {html.escape(o['topic'][:80])}\n🕐 Muddat: {fmt_local(due)}\n📤 Yuborish: /yubor_{o['id']}",
                                admin_kb(o["id"], "work"))


# ====================================================================== 🤖 AGENTLAR
# 📊 Hisobotchi — kunlik hisobot (9:00 kechagi kun, 21:00 bugun) + /hisobot + /savol
# 💰 Sotuvchi   — to'lanmagan buyurtmaga 2-eslatma, buyurtma bermagan yangi mijozga bir martalik taklif
# 📢 Kontentchi — har kuni 10:00 da kanal/Instagram uchun post qoralamasi (admin tasdiqlaydi)
AGENT_MODEL = os.getenv("AGENT_MODEL", "claude-haiku-5-5")   # arzon va tez model
AGENTS = {"rep": "📊 Hisobotchi", "sell": "💰 Sotuvchi", "post": "📢 Kontentchi",
          "qa": "🔍 Sifat nazoratchisi", "topic": "🎓 Mavzu taklifchisi"}
NUDGE_DAYS = (2, 14)       # ro'yxatdan o'tganiga 2–14 kun bo'lgan, hali buyurtma bermagan mijozlar
NUDGE_PER_TICK = 15        # har 5 daqiqada ko'pi bilan shuncha xabar (spam bo'lmasin)


def agent_on(key: str) -> bool:
    return get_setting(f"agent_{key}", "1") == "1"


async def agent_ask(system: str, prompt: str, max_tokens: int = 1200, schema: dict | None = None) -> str:
    """Agentlar uchun Claude chaqiruvi (arzon model). Kalit yo'q bo'lsa — bo'sh qaytaradi."""
    if not AG.API_KEY:
        return ""
    import aiohttp
    body = {"model": AGENT_MODEL, "max_tokens": max_tokens, "system": system,
            "messages": [{"role": "user", "content": prompt}]}
    if schema:
        body["output_config"] = {"format": {"type": "json_schema", "schema": schema}}
    headers = {"x-api-key": AG.API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as s:
            async with s.post(AG.API_URL, json=body, headers=headers) as r:
                data = await r.json(content_type=None)
                if r.status != 200:
                    logging.warning("agent_ask %s: %s", r.status, str(data)[:300])
                    return ""
                return "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text").strip()
    except Exception as e:
        logging.warning("agent_ask: %s", e)
        return ""


def biz_snapshot(start: datetime, end: datetime) -> dict:
    """Davr bo'yicha biznes ko'rsatkichlari (UTC vaqt, bazadagi kabi)."""
    a, b_ = start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M")
    with db() as con:
        q = lambda sql, *p: con.execute(sql, p).fetchone()[0]
        new_users = q("SELECT COUNT(*) FROM users WHERE joined_at>=? AND joined_at<?", a, b_)
        active = q("SELECT COUNT(*) FROM users WHERE last_seen>=? AND last_seen<?", a, b_)
        orders = q("SELECT COUNT(*) FROM orders WHERE created_at>=? AND created_at<?", a, b_)
        paid_rows = con.execute("SELECT * FROM orders WHERE paid_at>=? AND paid_at<? AND status IN ('work','done')",
                                (a, b_)).fetchall()
        by_svc: dict[str, int] = {}
        for o in paid_rows:
            k = service_label(o)
            by_svc[k] = by_svc.get(k, 0) + 1
        snap = {
            "new_users": new_users, "active_users": active, "orders_created": orders,
            "paid_orders": len(paid_rows), "revenue": sum(o["price"] or 0 for o in paid_rows),
            "discounts_given": sum(o["discount"] or 0 for o in paid_rows),
            "top_services": sorted(by_svc.items(), key=lambda x: -x[1])[:5],
            "ai_cost_usd": round(q("SELECT COALESCE(SUM(ai_cost),0) FROM orders WHERE created_at>=? AND created_at<?", a, b_) or 0, 2),
            # hozirgi holat
            "waiting_payment": q("SELECT COUNT(*) FROM orders WHERE status='new'"),
            "cheque_to_check": q("SELECT COUNT(*) FROM orders WHERE status='paid'"),
            "in_work": q("SELECT COUNT(*) FROM orders WHERE status='work'"),
            "price_talk": q("SELECT COUNT(*) FROM orders WHERE status='quote'"),
            "users_total": q("SELECT COUNT(*) FROM users"),
            "blocked_total": q("SELECT COUNT(*) FROM users WHERE blocked=1"),
            "ig_followers": q("SELECT COUNT(*) FROM users WHERE ig_sub='ok'"),
            "conversion_pct": 0,
        }
    if new_users:
        snap["conversion_pct"] = round(100 * len({o["user_id"] for o in paid_rows}) / new_users, 1)
    return snap


def report_text(title: str, s: dict) -> str:
    f = lambda n: f"{n:,}".replace(",", " ")
    top = "\n".join(f"   • {html.escape(k)} — {v}" for k, v in s["top_services"]) or "   —"
    return (f"📊 <b>{title}</b>\n\n"
            f"👥 Yangi mijozlar: <b>{s['new_users']}</b> · faol: <b>{s['active_users']}</b>\n"
            f"📦 Yangi buyurtmalar: <b>{s['orders_created']}</b> · to'langan: <b>{s['paid_orders']}</b>\n"
            f"💰 Tushum: <b>{f(s['revenue'])}</b> so'm · chegirmalar: {f(s['discounts_given'])} so'm\n"
            f"📈 Konversiya (yangi → to'lagan): <b>{s['conversion_pct']}%</b>\n"
            f"🏆 Eng ko'p sotilgan:\n{top}\n\n"
            f"⏳ To'lov kutilmoqda: <b>{s['waiting_payment']}</b> · 🧾 Chek: <b>{s['cheque_to_check']}</b> · "
            f"🛠 Ishda: <b>{s['in_work']}</b> · 💬 Narx: <b>{s['price_talk']}</b>\n"
            f"👤 Jami: {f(s['users_total'])} · 🚫 bloklagan: {s['blocked_total']} · 📸 Instagram: {s['ig_followers']}\n"
            f"🤖 AI xarajati: ${s['ai_cost_usd']}")


AGENT_SYS = ("Sen «Birzumda Tayyorla» biznesining tahlilchi-maslahatchisisan. Biznes: Telegram bot orqali talabalar va "
             "o'qituvchilarga slayd, mustaqil ish, kurs ishi, referat va boshqalarni arzon (5 000–20 000 so'm) tayyorlab beradi. "
             "Egasi — 18 yoshli talaba, maqsadi: mijozlar va faollikni oshirish. Javobni o'zbek tilida (lotin), qisqa, aniq, "
             "raqamlarga tayanib yoz. Faqat berilgan ma'lumotdan foydalan, o'ylab topma. HTML teglar ishlatma, faqat oddiy matn.")


async def report_insight(s: dict) -> str:
    txt = await agent_ask(AGENT_SYS, "Ko'rsatkichlar (JSON):\n" + json.dumps(s, ensure_ascii=False)
                          + "\n\n2–3 ta qisqa xulosa va bugun qilinadigan 1–2 ta aniq amaliy maslahat yoz (jami 600 belgigacha).",
                          max_tokens=500)
    return f"\n\n🧠 <b>Agent xulosasi</b>\n{html.escape(txt)}" if txt else ""


async def send_report(bot: Bot, kind: str):
    now = datetime.now()
    if kind == "morning":
        loc = local_now()
        day0 = (loc - timedelta(days=1)).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=TZ_OFFSET)
        s, title = biz_snapshot(day0, day0 + timedelta(days=1)), "Kechagi kun hisoboti"
    elif kind == "week":
        s, title = biz_snapshot(now - timedelta(days=7), now), "Oxirgi 7 kun"
    elif kind == "month":
        s, title = biz_snapshot(now - timedelta(days=30), now), "Oxirgi 30 kun"
    else:
        day0 = local_now().replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(hours=TZ_OFFSET)
        s, title = biz_snapshot(day0, now), "Bugungi hisobot"
    await notify_admins(bot, report_text(title, s) + await report_insight(s))


@router.message(Command("hisobot", "report"))
async def hisobot_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip().lower()
    kind = {"hafta": "week", "week": "week", "oy": "month", "month": "month", "kecha": "morning"}.get(arg, "today")
    await m.answer("📊 Hisobot tayyorlanyapti…")
    await send_report(bot, kind)


@router.message(Command("savol", "ask"))
async def savol_cmd(m: Message, command: CommandObject):
    if not is_admin(m.from_user.id):
        return
    q_ = (command.args or "").strip()
    if not q_:
        return await m.answer("Masalan: <code>/savol bu hafta qaysi xizmat ko'p sotildi va nima qilsam ko'proq sotiladi?</code>")
    if not AG.API_KEY:
        return await m.answer("⚠️ ANTHROPIC_API_KEY yo'q — Railway → Variables'ga qo'shing.")
    now = datetime.now()
    data = {"oxirgi_24_soat": biz_snapshot(now - timedelta(days=1), now),
            "oxirgi_7_kun": biz_snapshot(now - timedelta(days=7), now),
            "oxirgi_30_kun": biz_snapshot(now - timedelta(days=30), now),
            "narxlar": {aud: {k: (v.get("price") or {p: x[1] for p, x in (v.get("packages") or {}).items()})
                              for k, v in c.get("services", {}).items()} for aud, c in CATALOG.items()},
            "instagram_chegirma_pct": IG_PCT}
    await m.answer("🧠 O'ylayapman…")
    ans = await agent_ask(AGENT_SYS, f"Ma'lumotlar (JSON):\n{json.dumps(data, ensure_ascii=False)}\n\nEgasining savoli: {q_}",
                          max_tokens=900)
    await m.answer(html.escape(ans) if ans else "⚠️ Javob olinmadi, keyinroq urinib ko'ring.")


# --- 💰 Sotuvchi
SELL_TX = {
    "pay3": {"uz": "🎁 #{oid} buyurtmangiz hali kutyapti — siz uchun <b>−{pct}% chegirma</b>!\n\n"
                   "Narx: <s>{old}</s> → <b>{new}</b>\nTo'lovni yuborsangiz, ishni darhol boshlaymiz 👇",
             "ru": "🎁 Ваш заказ #{oid} всё ещё ждёт — для вас <b>скидка −{pct}%</b>!\n\n"
                   "Цена: <s>{old}</s> → <b>{new}</b>\nОплатите — и мы сразу начнём 👇",
             "en": "🎁 Order #{oid} is still waiting — here's <b>−{pct}% off</b> for you!\n\n"
                   "Price: <s>{old}</s> → <b>{new}</b>\nPay and we'll start right away 👇"},
    "pay4": {"uz": "👋 #{oid} buyurtmangiz hali sizni kutyapti! To'lovni yuborsangiz, ishni darhol boshlaymiz 👇",
             "ru": "👋 Ваш заказ #{oid} всё ещё ждёт вас! Оплатите — и мы сразу начнём 👇",
             "en": "👋 Order #{oid} is still waiting for you! Pay and we'll start right away 👇"},
    "pay2": {"uz": "👋 #{oid} buyurtmangiz hali sizni kutyapti!\n\n📸 Instagram sahifamizga obuna bo'lsangiz, narx <b>−{pct}%</b> arzonlashadi — /insta\n"
                   "Savol bo'lsa: @Birzumda_Support_bot",
             "ru": "👋 Ваш заказ #{oid} всё ещё ждёт вас!\n\n📸 Подпишитесь на наш Instagram — цена станет <b>−{pct}%</b> ниже — /insta\n"
                   "Вопросы: @Birzumda_Support_bot",
             "en": "👋 Your order #{oid} is still waiting!\n\n📸 Follow our Instagram and the price drops <b>−{pct}%</b> — /insta\n"
                   "Questions: @Birzumda_Support_bot"},
    "nudge": {"uz": "👋 Salom! Slayd, mustaqil ish yoki referat kerakmi?\n\n"
                    "✨ Oddiy slayd — atigi <b>5 000 so'm</b>, 1 soatda tayyor\n👀 To'lovdan oldin 1-slaydni <b>bepul</b> ko'rasiz\n"
                    "📸 Instagram'ga obuna bo'lsangiz — yana <b>−{pct}%</b> (/insta)\n\nBuyurtma berish uchun tugmani bosing 👇",
              "ru": "👋 Привет! Нужны слайды, самостоятельная или реферат?\n\n"
                    "✨ Простые слайды — всего <b>5 000 сум</b>, готово за 1 час\n👀 Первый слайд вы увидите <b>бесплатно</b> до оплаты\n"
                    "📸 Подписка на Instagram — ещё <b>−{pct}%</b> (/insta)\n\nНажмите кнопку, чтобы заказать 👇",
              "en": "👋 Hi! Need slides, an essay or a paper?\n\n"
                    "✨ Simple slides — just <b>5,000 UZS</b>, ready in 1 hour\n👀 See slide 1 <b>for free</b> before paying\n"
                    "📸 Follow our Instagram — another <b>−{pct}%</b> (/insta)\n\nTap the button to order 👇"},
}


async def sell_tick(bot: Bot):
    now = datetime.now()
    with db() as con:
        unpaid = con.execute("SELECT * FROM orders WHERE status='new' AND remind_pay=1 AND price>0").fetchall()
    for o in unpaid:
        created = parse_dt(o["created_at"])
        if not created or not (timedelta(hours=24) <= now - created <= timedelta(days=5)):
            continue
        with db() as con:
            con.execute("UPDATE orders SET remind_pay=2 WHERE id=?", (o["id"],))
        lang = L(o["user_id"])
        try:
            if not ig_ok(o["user_id"]) and IG_PCT:
                await bot.send_message(o["user_id"], SELL_TX["pay2"][lang].format(oid=o["id"], pct=IG_PCT),
                                       reply_markup=pay_btn_kb(o["id"], lang))
                continue
            d = pay_disc()
            full = o["full_price"] or o["price"]
            if d and not (o["discount"] or 0) and full:
                cut = (full * d // 100) // 1000 * 1000
                if cut > 0:
                    with db() as con:
                        con.execute("UPDATE orders SET discount=?, price=? WHERE id=? AND status='new'", (cut, full - cut, o["id"]))
                    await bot.send_message(o["user_id"], SELL_TX["pay3"][lang].format(oid=o["id"], pct=d, old=money(full, lang),
                                                                                      new=money(full - cut, lang)),
                                           reply_markup=pay_btn_kb(o["id"], lang))
                    continue
            await bot.send_message(o["user_id"], SELL_TX["pay4"][lang].format(oid=o["id"]), reply_markup=pay_btn_kb(o["id"], lang))
        except Exception as e:
            logging.info("sell pay2: %s", e)
    lo = (now - timedelta(days=NUDGE_DAYS[1])).strftime("%Y-%m-%d %H:%M")
    hi = (now - timedelta(days=NUDGE_DAYS[0])).strftime("%Y-%m-%d %H:%M")
    with db() as con:
        rows = con.execute("""SELECT user_id FROM users WHERE nudged=0 AND blocked=0 AND joined_at>=? AND joined_at<=?
                              AND user_id NOT IN (SELECT DISTINCT user_id FROM orders) LIMIT ?""",
                           (lo, hi, NUDGE_PER_TICK)).fetchall()
    for r in rows:
        uid = r["user_id"]
        if is_admin(uid):
            continue
        with db() as con:
            con.execute("UPDATE users SET nudged=1 WHERE user_id=?", (uid,))
        lang = L(uid)
        try:
            await bot.send_message(uid, SELL_TX["nudge"][lang].format(pct=IG_PCT),
                                   reply_markup=ikb([[(b(lang, "order"), "go_order", "success", "order")]]))
        except Exception as e:
            logging.info("sell nudge %s: %s", uid, e)
        await asyncio.sleep(0.1)


# --- 📢 Kontentchi
POST_TOPICS = ["Oddiy slayd atigi 5 000 so'm — 1 soatda tayyor", "Instagram'ga obuna bo'lsang −50% chegirma",
               "🐢 Toshbaqa o'qituvchi — slaydda gapirib tushuntiradi", "To'lovdan oldin 1-slayd bepul namuna",
               "Do'stingni taklif qil — 5 ta do'st = bepul Start slayd", "Kurs ishi va mustaqil ish — tez va arzon",
               "Talabalar uchun foydali maslahat: yaxshi taqdimot qilish sirlari", "O'qituvchilar uchun: O'UM, dars ishlanmasi, testlar",
               "Mijozlar fikri va natijalar", "Imtihon/sessiya oldidan tayyorgarlik — vaqtni tejash"]
POST_SCHEMA = {"type": "object", "additionalProperties": False,
               "properties": {"post": {"type": "string"}, "ig_caption": {"type": "string"}, "story": {"type": "string"}},
               "required": ["post", "ig_caption", "story"]}


async def make_post(bot: Bot, topic: str | None = None):
    loc = local_now()
    topic = topic or POST_TOPICS[loc.timetuple().tm_yday % len(POST_TOPICS)]
    raw = await agent_ask(
        "Sen «Birzumda Tayyorla» (@Birzumda_Tayyorla_bot) uchun SMM-kontentchisan. Auditoriya — O'zbekiston talabalari va "
        "o'qituvchilari. O'zbek tilida (lotin), jonli, emojilar bilan, sotuvchi lekin halol yoz: faqat berilgan faktlar — "
        "narxlar: Oddiy slayd 5 000, Start 10 000, Pro 15 000, Premium 20 000 so'm; referat 10 000, kurs ishi 20 000; "
        "Instagram (birzumda.bots) obunachilariga −50%; 1-slayd bepul namuna; tuzatish bepul. O'ylab topilgan raqam yozma.",
        f"Bugungi mavzu: {topic}.\npost — Telegram kanal uchun (500–700 belgi, oxirida @Birzumda_Tayyorla_bot), "
        "ig_caption — Instagram uchun (400 belgigacha + 8–12 ta heshteg), story — bitta storis g'oyasi (nima tasvir, qanday matn).",
        max_tokens=1200, schema=POST_SCHEMA)
    try:
        d = json.loads(raw)
    except Exception:
        d = {}
    if not d.get("post"):
        return
    set_setting("agent_post_last", json.dumps(d, ensure_ascii=False))
    kb_rows = [[("🔄 Boshqasi", "agp:new", "primary")]]
    if CHANNEL:
        kb_rows.insert(0, [("📢 Kanalga joylash", "agp:pub", "success")])
    await notify_admins(bot, f"📢 <b>Kontentchi — bugungi post</b>\n<i>Mavzu: {html.escape(topic)}</i>\n\n"
                             f"<b>Telegram kanal:</b>\n{html.escape(d['post'])}", ikb(kb_rows))
    await notify_admins(bot, f"📸 <b>Instagram caption:</b>\n<code>{html.escape(d['ig_caption'])}</code>\n\n"
                             f"🎬 <b>Storis g'oyasi:</b>\n{html.escape(d['story'])}")


@admin_router.callback_query(F.data.in_({"agp:pub", "agp:new"}))
async def agent_post_cb(c: CallbackQuery, bot: Bot):
    if c.data == "agp:new":
        await c.answer("Yangisi tayyorlanyapti…")
        import random
        return await make_post(bot, random.choice(POST_TOPICS))
    d = json.loads(get_setting("agent_post_last") or "{}")
    if not d.get("post") or not CHANNEL:
        return await c.answer("Post yoki kanal yo'q", show_alert=True)
    try:
        await bot.send_message(CHANNEL if CHANNEL.startswith("@") or CHANNEL.lstrip("-").isdigit() else "@" + CHANNEL.rstrip("/").split("/")[-1],
                               html.escape(d["post"]))
        await c.answer("✅ Kanalga joylandi")
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception as e:
        await c.answer(f"Xato: {e}"[:190], show_alert=True)


@router.message(Command("post_ai", "kontent"))
async def kontent_cmd(m: Message, command: CommandObject, bot: Bot):
    if not is_admin(m.from_user.id):
        return
    await m.answer("📢 Post tayyorlanyapti…")
    await make_post(bot, (command.args or "").strip() or None)


# --- boshqaruv va jadval
@router.message(Command("agentlar", "agents"))
async def agents_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    await m.answer(agents_text(), reply_markup=agents_kb())


def agents_text() -> str:
    key = "✅ bor" if AG.API_KEY else "❌ yo'q (Railway → ANTHROPIC_API_KEY)"
    return ("🤖 <b>Agentlar</b>\n\n"
            "📊 <b>Hisobotchi</b> — har kuni 9:00 (kecha) va 21:00 (bugun) hisobot. /hisobot [hafta|oy], /savol &lt;savol&gt;\n"
            "💰 <b>Sotuvchi</b> — to'lanmagan buyurtmaga 24 soatdan keyin 2-eslatma (Instagram −50% bilan); "
            "2–14 kun oldin kelib buyurtma bermaganlarga bir martalik taklif\n"
            "📢 <b>Kontentchi</b> — har kuni 10:00 da kanal posti, Instagram caption va storis g'oyasi. /kontent [mavzu]\n\n"
            f"🔑 Claude kaliti: {key} · model: <code>{AGENT_MODEL}</code>")


def agents_kb():
    return ikb([[(f"{'🟢' if agent_on(k) else '🔴'} {n}", f"agt:{k}", "success" if agent_on(k) else "danger")]
                for k, n in AGENTS.items()])


@admin_router.callback_query(F.data.startswith("agt:"))
async def agents_toggle(c: CallbackQuery):
    k = c.data.split(":")[1]
    if k in AGENTS:
        set_setting(f"agent_{k}", "0" if agent_on(k) else "1")
    await c.answer("OK")
    await c.message.edit_text(agents_text(), reply_markup=agents_kb())


async def agents_tick(bot: Bot):
    loc = local_now()
    day = loc.strftime("%Y-%m-%d")
    if agent_on("rep"):
        for hour, kind in ((9, "morning"), (21, "today")):
            if loc.hour == hour and get_setting(f"agent_rep_{kind}") != day:
                set_setting(f"agent_rep_{kind}", day)
                await send_report(bot, kind)
    if agent_on("post") and AG.API_KEY and loc.hour == 10 and get_setting("agent_post_day") != day:
        set_setting("agent_post_day", day)
        await make_post(bot)
    if agent_on("sell") and 10 <= loc.hour < 21:  # mijozlarni kechasi bezovta qilmaymiz
        await sell_tick(bot)


# ================================================================== ⏰ deadline · 🎂 tug'ilgan kun · 🔔 haftalik dayjest
EX_TX = {
    "dl_ask": {"uz": "⏰ <b>Deadline eslatma</b>\n\nIsh nomi va topshirish sanasini yozing, masalan:\n<code>Fizika slayd, 15.12</code>\n\n"
                     "3 kun va 1 kun oldin eslatib, tayyorlashni taklif qilaman 😉",
               "ru": "⏰ <b>Напоминание о дедлайне</b>\n\nНапишите название работы и дату сдачи, например:\n<code>Слайды по физике, 15.12</code>\n\n"
                     "Напомню за 3 дня и за 1 день и предложу подготовить 😉",
               "en": "⏰ <b>Deadline reminder</b>\n\nSend the task name and due date, e.g.:\n<code>Physics slides, 15.12</code>\n\n"
                     "I'll remind you 3 days and 1 day before 😉"},
    "dl_list": {"uz": "📋 <b>Eslatmalaringiz:</b>", "ru": "📋 <b>Ваши напоминания:</b>", "en": "📋 <b>Your reminders:</b>"},
    "dl_ok": {"uz": "✅ Saqlandi: <b>{t}</b> — {d}. 3 kun va 1 kun oldin eslataman ⏰", "ru": "✅ Сохранено: <b>{t}</b> — {d}. Напомню за 3 дня и за 1 день ⏰",
              "en": "✅ Saved: <b>{t}</b> — {d}. I'll remind you 3 days and 1 day before ⏰"},
    "dl_bad": {"uz": "Sanani tushunmadim 🤔 Masalan: <code>Tarix referat, 20.12</code>", "ru": "Не понял дату 🤔 Например: <code>Реферат по истории, 20.12</code>",
               "en": "Couldn't read the date 🤔 E.g.: <code>History essay, 20.12</code>"},
    "dl_rem": {"uz": "⏰ <b>Eslatma:</b> «{t}» topshirishga <b>{n}</b> qoldi ({d})!\n\nHozir tayyorlab beraymi? 5 daqiqada tayyor ⚡",
               "ru": "⏰ <b>Напоминание:</b> до сдачи «{t}» осталось <b>{n}</b> ({d})!\n\nПодготовить сейчас? Готово за 5 минут ⚡",
               "en": "⏰ <b>Reminder:</b> «{t}» is due in <b>{n}</b> ({d})!\n\nShall I prepare it now? Ready in 5 minutes ⚡"},
    "days": {"uz": {3: "3 kun", 1: "1 kun"}, "ru": {3: "3 дня", 1: "1 день"}, "en": {3: "3 days", 1: "1 day"}},
    "go": {"uz": "⚡ Hozir tayyorlash", "ru": "⚡ Подготовить сейчас", "en": "⚡ Prepare now"},
    "add": {"uz": "➕ Yangi eslatma", "ru": "➕ Новое напоминание", "en": "➕ New reminder"},
    "bd_ask": {"uz": "🎂 Tug'ilgan kuningizni yozing (kun.oy), masalan <code>02.03</code>\n\nO'sha kuni sizga <b>−50%</b> sovg'a promokodi yuboraman 🎁",
               "ru": "🎂 Напишите день рождения (день.месяц), например <code>02.03</code>\n\nВ этот день пришлю промокод <b>−50%</b> в подарок 🎁",
               "en": "🎂 Send your birthday (day.month), e.g. <code>02.03</code>\n\nOn that day you'll get a <b>−50%</b> gift promo code 🎁"},
    "bd_ok": {"uz": "🎉 Saqlandi: {d}. O'sha kuni sovg'a kutib turadi 🎁", "ru": "🎉 Сохранено: {d}. В этот день вас ждёт подарок 🎁",
              "en": "🎉 Saved: {d}. A gift will be waiting for you 🎁"},
    "bd_bad": {"uz": "Sanani tushunmadim 🤔 Masalan: <code>02.03</code>", "ru": "Не понял 🤔 Например: <code>02.03</code>", "en": "Couldn't read it 🤔 E.g.: <code>02.03</code>"},
    "bd_gift": {"uz": "🎂 <b>Tug'ilgan kuningiz bilan!</b> 🎉\n\nSizga sovg'a — <b>−50%</b> promokod:\n<code>{code}</code>\n\n3 kun amal qiladi. Buyurtmada promokod so'ralganda yozing 💜",
                "ru": "🎂 <b>С днём рождения!</b> 🎉\n\nВаш подарок — промокод <b>−50%</b>:\n<code>{code}</code>\n\nДействует 3 дня. Введите при заказе 💜",
                "en": "🎂 <b>Happy birthday!</b> 🎉\n\nYour gift — a <b>−50%</b> promo code:\n<code>{code}</code>\n\nValid for 3 days. Enter it when ordering 💜"},
    "digest": {"uz": "🔔 <b>Haftalik dayjest</b> — sizga foydali mavzular 💎\n\n{body}\n\nObunangiz bilan istalganini <b>to'lovsiz</b> tayyorlab beraman ⚡",
               "ru": "🔔 <b>Еженедельный дайджест</b> — полезные темы для вас 💎\n\n{body}\n\nПо подписке любую подготовлю <b>бесплатно</b> ⚡",
               "en": "🔔 <b>Weekly digest</b> — useful topics for you 💎\n\n{body}\n\nWith your plan I'll prepare any of them <b>for free</b> ⚡"},
}


def parse_dm(txt: str):
    """«15.12», «15/12/2026», «15-12» → date (yaqin kelajakdagi)."""
    import datetime as _dt
    m = re.search(r"(\d{1,2})[./-](\d{1,2})(?:[./-](\d{2,4}))?", txt or "")
    if not m:
        return None, txt
    d, mo, y = int(m.group(1)), int(m.group(2)), m.group(3)
    today = local_now().date()
    try:
        if y:
            y = int(y); y = y + 2000 if y < 100 else y
            dt = _dt.date(y, mo, d)
        else:
            dt = _dt.date(today.year, mo, d)
            if dt < today:
                dt = _dt.date(today.year + 1, mo, d)
    except ValueError:
        return None, txt
    title = (txt[:m.start()] + txt[m.end():]).strip(" ,.-—:;\n") or "—"
    return dt, title[:120]


def dl_kb(uid: int, lang: str):
    with db() as con:
        rows = con.execute("SELECT * FROM deadlines WHERE user_id=? AND due>=? ORDER BY due", (uid, local_now().strftime("%Y-%m-%d"))).fetchall()
    btns = [[(f"🗑 {r['title'][:28]} · {r['due'][8:10]}.{r['due'][5:7]}", f"dl:del:{r['id']}", "danger")] for r in rows[:10]]
    btns.append([(EX_TX["add"][lang], "dl:add", "success")])
    return ikb(btns), rows


@router.message(Command("eslatma", "deadline", "napomni"))
async def deadline_cmd(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    kb, rows = dl_kb(m.from_user.id, lang)
    if rows:
        await m.answer(EX_TX["dl_list"][lang], reply_markup=kb)
    await state.set_state(Extra.deadline)
    await m.answer(EX_TX["dl_ask"][lang])


@router.callback_query(F.data.startswith("dl:"))
async def deadline_cb(c: CallbackQuery, state: FSMContext):
    lang = L(c.from_user.id)
    p = c.data.split(":")
    await c.answer()
    if p[1] == "add":
        await state.set_state(Extra.deadline)
        await c.message.answer(EX_TX["dl_ask"][lang])
    elif p[1] == "del":
        with db() as con:
            con.execute("DELETE FROM deadlines WHERE id=? AND user_id=?", (int(p[2]), c.from_user.id))
        kb, rows = dl_kb(c.from_user.id, lang)
        await c.message.edit_reply_markup(reply_markup=kb)
    elif p[1] == "go":
        await state.clear()
        await c.message.answer(tr(lang, "who_for"), reply_markup=audience_kb(lang))


@router.message(Extra.deadline, F.text)
async def deadline_got(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    if m.text.startswith("/"):
        await state.clear()
        return
    dt, title = parse_dm(m.text)
    if not dt:
        await m.answer(EX_TX["dl_bad"][lang])
        return
    await state.clear()
    with db() as con:
        con.execute("INSERT INTO deadlines(user_id, title, due, created_at) VALUES(?,?,?,?)",
                    (m.from_user.id, title, dt.strftime("%Y-%m-%d"), datetime.now().strftime("%Y-%m-%d %H:%M")))
    await m.answer(EX_TX["dl_ok"][lang].format(t=html.escape(title), d=dt.strftime("%d.%m.%Y")), reply_markup=MAIN_KBS[lang])


@router.message(Command("tugilgan", "birthday", "dr"))
async def birthday_cmd(m: Message, state: FSMContext):
    await state.set_state(Extra.birthday)
    await m.answer(EX_TX["bd_ask"][L(m.from_user.id)])


@router.message(Extra.birthday, F.text)
async def birthday_got(m: Message, state: FSMContext):
    lang = L(m.from_user.id)
    if m.text.startswith("/"):
        await state.clear()
        return
    mm = re.search(r"(\d{1,2})[./-](\d{1,2})", m.text)
    if not mm or not (1 <= int(mm.group(2)) <= 12 and 1 <= int(mm.group(1)) <= 31):
        await m.answer(EX_TX["bd_bad"][lang])
        return
    await state.clear()
    d, mo = int(mm.group(1)), int(mm.group(2))
    with db() as con:
        con.execute("UPDATE users SET birthday=? WHERE user_id=?", (f"{mo:02d}-{d:02d}", m.from_user.id))
    await m.answer(EX_TX["bd_ok"][lang].format(d=f"{d:02d}.{mo:02d}"), reply_markup=MAIN_KBS[lang])


async def digest_text(lang: str) -> str:
    """Haftaning foydali mavzulari (har til uchun haftada 1 marta Haiku, keshlanadi)."""
    wk = local_now().strftime("%G-%V")
    key = f"digest_{lang}_{wk}"
    cached = get_setting(key)
    if cached:
        return cached
    mon = local_now().strftime("%d.%m")
    body = await agent_ask(
        f"Siz O'zbekistondagi talabalar va o'qituvchilar uchun maslahatchisiz. Javob tili: {LANG_NAME.get(lang, 'uz')}. Faqat ro'yxat, kirish so'zsiz.",
        f"Bugun {mon}. Shu hafta talabalar va o'qituvchilarga kerak bo'lishi mumkin bo'lgan 6 ta taqdimot/mustaqil ish mavzusi "
        "(mavsumga, bayramlarga, sessiyaga mos) — har biri yangi qatorda, boshida mos emoji, mavzu qisqa (8 so'zgacha).", 500)
    if body:
        set_setting(key, body)
    return body


async def extras_tick(bot: Bot):
    from datetime import timedelta
    loc = local_now()
    today = loc.date()
    day = today.strftime("%Y-%m-%d")
    # ⏰ deadline — soat 10:00 dan keyin, kuniga bir marta tekshiriladi
    if loc.hour >= 10 and get_setting("dl_day") != day:
        set_setting("dl_day", day)
        with db() as con:
            rows = con.execute("SELECT * FROM deadlines WHERE due>=?", (day,)).fetchall()
            con.execute("DELETE FROM deadlines WHERE due<?", ((today - timedelta(days=7)).strftime("%Y-%m-%d"),))
        for r in rows:
            left = (datetime.strptime(r["due"], "%Y-%m-%d").date() - today).days
            col = "r3" if left in (2, 3) and not r["r3"] else "r1" if left in (0, 1) and not r["r1"] else None
            if not col:
                continue
            ul = L(r["user_id"])
            n = EX_TX["days"][ul][3 if col == "r3" else 1]
            try:
                await bot.send_message(r["user_id"], EX_TX["dl_rem"][ul].format(t=html.escape(r["title"]), n=n,
                                                                                d=datetime.strptime(r["due"], "%Y-%m-%d").strftime("%d.%m")),
                                       reply_markup=ikb([[(EX_TX["go"][ul], "dl:go", "success")]]))
            except Exception:
                pass
            with db() as con:
                con.execute(f"UPDATE deadlines SET {col}=1 WHERE id=?", (r["id"],))
    # 🎂 tug'ilgan kun — soat 9:00 dan keyin
    if loc.hour >= 9 and get_setting("bd_day") != day:
        set_setting("bd_day", day)
        with db() as con:
            rows = con.execute("SELECT user_id FROM users WHERE birthday=? AND bday_year<? AND blocked=0",
                               (today.strftime("%m-%d"), today.year)).fetchall()
        for r in rows:
            uid = r["user_id"]
            code = f"TUGILGAN{uid % 100000}{today.year % 100}"
            with db() as con:
                con.execute("INSERT OR REPLACE INTO promos(code, percent, uses_left, used, active, created_at, expires_at) VALUES(?,?,?,0,1,?,?)",
                            (code, 50, 1, datetime.now().strftime("%Y-%m-%d %H:%M"),
                             (datetime.now() + timedelta(days=3)).strftime("%Y-%m-%d %H:%M")))
                con.execute("UPDATE users SET bday_year=? WHERE user_id=?", (today.year, uid))
            ul = L(uid)
            try:
                await bot.send_message(uid, EX_TX["bd_gift"][ul].format(code=code), message_effect_id=EFFECT_PARTY,
                                       reply_markup=ikb([[(EX_TX["go"][ul], "dl:go", "success")]]))
            except Exception:
                pass
    await contest_tick(bot)
    # 🔔 haftalik dayjest — dushanba 11:00, faol obunachilarga
    if loc.weekday() == 0 and loc.hour >= 11 and get_setting("digest_wk") != loc.strftime("%G-%V") and AG.API_KEY:
        set_setting("digest_wk", loc.strftime("%G-%V"))
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        with db() as con:
            uids = [r[0] for r in con.execute("SELECT DISTINCT user_id FROM subs WHERE ends>?", (now,))]
        for uid in uids:
            ul = L(uid)
            body = await digest_text(ul)
            if not body:
                continue
            try:
                await bot.send_message(uid, EX_TX["digest"][ul].format(body=html.escape(body)),
                                       reply_markup=ikb([[(EX_TX["go"][ul], "dl:go", "success")]]))
            except Exception:
                pass
            await asyncio.sleep(0.05)


# ------------------------------------------------------------------ 🏆 hafta tanlovi (eng ko'p do'st chaqirgan — 1 hafta bepul obuna)
CONTEST_TX = {
    "board": {"uz": "🏆 <b>Hafta tanlovi</b> — eng ko'p do'st chaqirgan <b>1 haftalik obuna</b> yutadi 💎\n"
                    "Ball: do'st qo'shildi — 1, do'st buyurtma to'ladi — +3. Natija har dushanba 12:00 da.\n\n{rows}\n\n{me}\n\n🔗 Havolangiz: <code>{link}</code>",
              "ru": "🏆 <b>Конкурс недели</b> — кто пригласит больше всех, выиграет <b>подписку на неделю</b> 💎\n"
                    "Баллы: друг пришёл — 1, друг оплатил заказ — +3. Итоги каждый понедельник в 12:00.\n\n{rows}\n\n{me}\n\n🔗 Ваша ссылка: <code>{link}</code>",
              "en": "🏆 <b>Weekly contest</b> — whoever invites the most wins a <b>1-week plan</b> 💎\n"
                    "Points: friend joined — 1, friend paid — +3. Results every Monday at 12:00.\n\n{rows}\n\n{me}\n\n🔗 Your link: <code>{link}</code>"},
    "empty": {"uz": "Hali hech kim yo'q — birinchi bo'ling! 🚀", "ru": "Пока никого — будьте первым! 🚀", "en": "Nobody yet — be the first! 🚀"},
    "me": {"uz": "Sizning ballingiz: <b>{p}</b>", "ru": "Ваши баллы: <b>{p}</b>", "en": "Your points: <b>{p}</b>"},
    "win": {"uz": "🏆 <b>Tabriklaymiz!</b> Siz hafta tanlovida g'olib bo'ldingiz ({p} ball) 🎉\n💎 1 haftalik obuna faollashtirildi — kuniga {n} ta ish to'lovsiz!",
            "ru": "🏆 <b>Поздравляем!</b> Вы победили в конкурсе недели ({p} баллов) 🎉\n💎 Подписка на неделю активирована — {n} работ в день бесплатно!",
            "en": "🏆 <b>Congratulations!</b> You won the weekly contest ({p} points) 🎉\n💎 A 1-week plan is active — {n} free works a day!"},
}
CONTEST_MIN = int(os.getenv("CONTEST_MIN", "3"))  # g'olib bo'lish uchun kamida shuncha ball


def contest_scores(start: datetime, end: datetime) -> list:
    a, b_ = start.strftime("%Y-%m-%d %H:%M"), end.strftime("%Y-%m-%d %H:%M")
    with db() as con:
        rows = con.execute("SELECT referred_by AS r, COUNT(*) AS n, SUM(CASE WHEN ref_rewarded=1 THEN 1 ELSE 0 END) AS p "
                           "FROM users WHERE referred_by IS NOT NULL AND joined_at>=? AND joined_at<? GROUP BY referred_by",
                           (a, b_)).fetchall()
    sc = sorted(((r["r"], (r["n"] or 0) + 3 * (r["p"] or 0)) for r in rows), key=lambda x: -x[1])
    return [x for x in sc if not is_admin(x[0])]


def week_bounds(loc=None):
    from datetime import timedelta
    loc = loc or local_now()
    mon = (loc - timedelta(days=loc.weekday())).replace(hour=0, minute=0, second=0, microsecond=0)
    return mon - timedelta(hours=5), mon + timedelta(days=7) - timedelta(hours=5)  # bazada UTC


@router.message(Command("reyting", "tanlov", "contest"))
async def contest_cmd(m: Message, bot: Bot):
    lang = L(m.from_user.id)
    a, b_ = week_bounds()
    sc = contest_scores(a, b_)[:10]
    medals = ["🥇", "🥈", "🥉"] + [f"{i}." for i in range(4, 11)]
    rows = []
    for i, (uid, p) in enumerate(sc):
        u = get_user(uid)
        nm = (u["full_name"] or "—") if u else "—"
        nm = nm[:1] + "***" + (nm.split()[-1][:1] if len(nm.split()) > 1 else "")  # maxfiylik: to'liq ism ko'rsatilmaydi
        rows.append(f"{medals[i]} {html.escape(nm)} — <b>{p}</b>")
    mine = next((p for u_, p in contest_scores(a, b_) if u_ == m.from_user.id), 0)
    me = await bot.get_me()
    await m.answer(CONTEST_TX["board"][lang].format(rows="\n".join(rows) or CONTEST_TX["empty"][lang],
                                                    me=CONTEST_TX["me"][lang].format(p=mine),
                                                    link=f"https://t.me/{me.username}?start=ref_{m.from_user.id}"))


async def contest_tick(bot: Bot):
    from datetime import timedelta
    loc = local_now()
    if loc.weekday() != 0 or loc.hour < 12:
        return
    wk = loc.strftime("%G-%V")
    if get_setting("contest_wk") == wk:
        return
    set_setting("contest_wk", wk)
    a, b_ = week_bounds(loc - timedelta(days=7))
    sc = contest_scores(a, b_)
    if not sc or sc[0][1] < CONTEST_MIN:
        return
    uid, p = sc[0]
    s_ = activate_sub({"user_id": uid, "package": "week", "id": -int(wk.replace("-", ""))})
    ul = L(uid)
    got = True
    try:
        await bot.send_message(uid, CONTEST_TX["win"][ul].format(p=p, n=sub_daily(s_)), message_effect_id=EFFECT_PARTY)
    except Exception as e:
        got = False
        logging.warning("tanlov g'olibiga xabar: %s", e)
    u = get_user(uid)
    with db() as con:
        refs = con.execute("SELECT COUNT(*) AS n, SUM(CASE WHEN ref_rewarded=1 THEN 1 ELSE 0 END) AS p FROM users "
                           "WHERE referred_by=? AND joined_at>=? AND joined_at<?",
                           (uid, a.strftime("%Y-%m-%d %H:%M"), b_.strftime("%Y-%m-%d %H:%M"))).fetchone()
    txt = (f"🏆 <b>Hafta tanlovi g'olibi</b> — {p} ball\n"
           + who_html(uid, u["full_name"] if u else None, u["username"] if u else None)
           + f"\n👥 Taklif qilgan do'stlari: {refs['n'] or 0} ta (shundan to'lov qilgan: {refs['p'] or 0} ta)\n"
           "💎 1 haftalik obuna berildi\n"
           + ("✅ G'olibga tabrik xabari yetib bordi" if got else "⚠️ G'olibga xabar yetmadi (botni bloklagan bo'lishi mumkin)"))
    for aid in ADMIN_IDS:
        try:
            await bot.send_message(aid, txt, reply_markup=ikb(contact_rows(uid, u["username"] if u else None)))
        except Exception:
            pass


def tpl_top(pkg: str, n: int = 5) -> list:
    """⭐ Oxirgi 60 kunda eng ko'p tanlangan shablonlar (1 soat keshlanadi)."""
    import time as _t
    c = _TPL_TOP.get("v")
    if not c or _t.time() - c[0] > 3600:
        since = (datetime.now() - __import__("datetime").timedelta(days=60)).strftime("%Y-%m-%d %H:%M")
        cnt = {}
        with db() as con:
            for (b,) in con.execute("SELECT brief FROM orders WHERE created_at>? AND brief LIKE '%№%'", (since,)):
                for mm in re.finditer(r"№\s*(\d{1,3})", b or ""):
                    k = int(mm.group(1)); cnt[k] = cnt.get(k, 0) + 1
        c = (_t.time(), sorted(cnt, key=lambda k: -cnt[k]))
        _TPL_TOP["v"] = c
    ok = set(tpl_allowed(pkg))
    return [k for k in c[1] if k in ok][:n]


_TPL_TOP: dict = {}


async def reminders_loop(bot: Bot):
    await asyncio.sleep(20)
    while True:
        try:
            await check_reminders(bot)
        except Exception as e:
            logging.warning("Eslatmalar xatosi: %s", e)
        try:
            await check_monthly_promo(bot)
        except Exception as e:
            logging.warning("Oylik aksiya xatosi: %s", e)
        try:
            await check_holidays(bot)
        except Exception as e:
            logging.warning("Bayram aksiyasi xatosi: %s", e)
        try:
            await agents_tick(bot)
        except Exception as e:
            logging.warning("Agentlar xatosi: %s", e)
        try:
            await extras_tick(bot)
        except Exception as e:
            logging.warning("Eslatma/tug'ilgan kun/dayjest xatosi: %s", e)
        await asyncio.sleep(300)  # har 5 daqiqada


@router.message(Command("muddat", "deadlines"))
async def muddat_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE status='work'").fetchall()
    items = sorted(((due_time(o), o) for o in rows if due_time(o)), key=lambda x: x[0])
    if not items:
        await m.answer("Hozir ishda buyurtma yo'q ✅")
        return
    now = datetime.now()
    lines = [f"{'🔴' if d <= now else '🟡' if (d - now).total_seconds() < 3600 else '🟢'} #{o['id']} "
             f"{html.escape(service_label(o))} — <b>{fmt_local(d)}</b>  /yubor_{o['id']}" for d, o in items]
    await m.answer("⏰ <b>Ishdagi buyurtmalar muddati</b>\n\n" + "\n".join(lines))


# ------------------------------------------------------------------ 📢 kanalga post
@router.message(Command("post"))
async def post_start(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    if not channel_chat():
        await m.answer("Kanal sozlanmagan (CHANNEL).")
        return
    await state.set_state(AdminSend.post)
    await m.answer(f"📢 {channel_chat()} kanaliga post: matn, rasm yoki video yuboring.\n"
                   "Postga «✨ Buyurtma berish» tugmasi avtomatik qo'shiladi. Bekor qilish: /cancel")


@router.message(AdminSend.post, ~F.text.startswith("/"))
async def post_preview(m: Message, state: FSMContext, bot: Bot):
    await state.update_data(post_chat=m.chat.id, post_msg=m.message_id)
    await state.set_state(AdminSend.post_confirm)
    await bot.copy_message(m.chat.id, m.chat.id, m.message_id, reply_markup=order_button())
    await m.answer("👆 Kanalda shunday ko'rinadi. Yuboraymi?",
                   reply_markup=ikb([[("📢 Kanalga yuborish", "post:go", "success"), ("❌ Bekor", "post:no", "danger")]]))


@router.callback_query(AdminSend.post_confirm, F.data.startswith("post:"))
async def post_go(c: CallbackQuery, state: FSMContext, bot: Bot):
    data = await state.get_data()
    await state.clear()
    await c.answer()
    if c.data == "post:no":
        await c.message.answer("Bekor qilindi.")
        return
    try:
        await bot.copy_message(channel_chat(), data["post_chat"], data["post_msg"], reply_markup=order_button())
        await c.message.answer(f"✅ Post {channel_chat()} kanaliga joylandi!")
    except Exception as e:
        await c.message.answer(f"❌ Yuborilmadi: {html.escape(str(e))[:200]}\n"
                               "Botni kanalga <b>admin</b> qilib qo'shing (xabar yuborish huquqi bilan).")


# ------------------------------------------------------------------ admin yordam
@router.message(Command("buyruqlar", "commands"))
async def admin_help(m: Message):
    if not is_admin(m.from_user.id):
        return
    await m.answer(
        "🛠 <b>Admin buyruqlari</b>\n\n"
        "📊 /daromad — daromad · /stats — statistika · /orders — oxirgi buyurtmalar\n"
        "⏰ /muddat — ishdagi buyurtmalar muddati\n"
        "📤 /yubor 12 — tayyor ishni mijozga yuborish\n"
        "🤖 /avto — avtomatik bajarish, API balansi\n"
        "🗑 /ochir 1 2 — sinov buyurtmalarini o'chirish\n"
        "🎬 Video + izoh /reklama — /start reklamasini almashtirish\n"
        "💬 /javob ID matn — mijoz savoliga javob\n"
        "💎 /obunalar — faol obunalar\n"
        "📋 <code>/tz 12</code> — texnik topshiriq\n"
        "⭐ /reviews — sharhlar\n"
        "📦 /dokon — tayyor ishlar · fayl + <code>/sell 15000 Nomi</code> · rasm + <code>/preview ID</code> · "
        "<code>/delshop ID</code>\n"
        "🎟 <code>/promo KOD FOIZ [SONI] [24h]</code> · /promos · <code>/delpromo KOD</code>\n"
        "🗑 Sinov buyurtmalarini o'chirish: <code>/ochir mening</code> yoki <code>/ochir 8 10</code>\n"
        "👥 Promokodni kim ishlatdi + bog'lanish: <code>/promos KOD</code>\n"
        "⚡ Haftalik promokod (24 soat) + hammaga e'lon: <code>/haftalik 15</code>\n"
        "🗓 Har oy avtomatik aksiya: /oylik\n"
        "🎁 Yangi foydalanuvchiga start bonusi: /startbonus\n"
        "🔥 <code>/aksiya matn</code> · 🎁 <code>/addbonus ID SUMMA</code>\n"
        "🆓 Bepul ish berish: <code>/addstart ID [SONI]</code> · <code>/addprofessional ID [SONI]</code> · "
        "<code>/addpremium ID [SONI]</code> · ko'rish: /credits\n"
        "👑 Siz (admin) buyurtma bersangiz — to'lovsiz va limitsiz, ish darhol boshlanadi\n"
        "📢 /broadcast — hammaga xabar\n"
        "👥 /users — barcha foydalanuvchilar (qidirish: <code>/users ism</code>) · <code>/kim ID</code> — mijoz kartasi\n"
        "💎 <code>/obunaber ID [kun|hafta|oy|yil]</code> — obuna sovg'a qilish\n"
        "🚫 <code>/bepulyoq ID</code> — shu odamga birinchi bepul slayd berilmasin (<code>/bepulha ID</code> — qaytarish)\n"
        "👀 Buyurtmadagi «Namuna yuborish» — to'lovdan oldin suv belgili rasmlar")



# ------------------------------------------------------------------ 🛠 ADMIN PANEL
class _AsMsg:
    """Callback'dan eski /buyruq handlerlarini chaqirish uchun: javob o'sha chatga, egasi — admin."""

    def __init__(self, c: CallbackQuery):
        self.from_user, self.chat, self._m = c.from_user, c.message.chat, c.message

    def __getattr__(self, name):
        return getattr(self._m, name)


class _NoArgs:
    args = None


def panel_text() -> str:
    total, blocked, today, orders, done = user_stats()
    now = datetime.now()
    d0, m0 = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
    with db() as con:
        cnt = dict(con.execute("SELECT status, COUNT(*) FROM orders GROUP BY status").fetchall())
        inc_d = con.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status IN ('work','done') AND created_at LIKE ?",
                            (d0 + "%",)).fetchone()[0]
        inc_m = con.execute("SELECT COALESCE(SUM(price),0) FROM orders WHERE status IN ('work','done') AND created_at LIKE ?",
                            (m0 + "%",)).fetchone()[0]
        subs = con.execute("SELECT COUNT(DISTINCT user_id) FROM subs WHERE ends>?", (now.strftime("%Y-%m-%d %H:%M"),)).fetchone()[0]
        act = con.execute("SELECT COUNT(*) FROM users WHERE last_seen LIKE ?", (d0 + "%",)).fetchone()[0]
    f = lambda n: f"{n:,}".replace(",", " ")
    last = get_setting("last_broadcast")
    e = E
    return (f"{e['tools']} <b>Admin panel</b>\n\n"
            f"{e['users']} Foydalanuvchilar: <b>{f(total)}</b> · {e['new']} bugun: <b>{today}</b> · {e['fire']} bugun faol: <b>{act}</b>\n"
            f"{e['block']} Bloklagan: <b>{blocked}</b> · {e['sub']} Obunachilar: <b>{subs}</b>\n\n"
            f"{e['receipt']} Chek tekshirish kutilmoqda: <b>{cnt.get('paid', 0)}</b>\n"
            f"{e['tools']} Ishda: <b>{cnt.get('work', 0)}</b> · {e['wait']} To'lov kutilmoqda: <b>{cnt.get('new', 0)}</b> · "
            f"{e['chat']} Narx kelishish: <b>{cnt.get('quote', 0)}</b>\n"
            f"{e['ok']} Topshirilgan: <b>{done}</b> / {orders}\n\n"
            f"{e['money']} Bugun: <b>{f(inc_d)}</b> so'm · Shu oy: <b>{f(inc_m)}</b> so'm\n"
            f"{e['bot']} Avto rejim: <b>{'yoqilgan' if auto_on() else 'o' + chr(39) + 'chiq'}</b>"
            + (f"\n{e['send']} Oxirgi xabar: {html.escape(last)}" if last else ""))


# ------------------------------------------------------------------ 📢 Namunalar guruhi (mavzular bo'yicha)
NAMUNA_CHAT = os.getenv("NAMUNA_CHAT", "@Birzumda_namuna")  # @username yoki -100... ID
NAMUNA_REVIEWS = int(os.getenv("NAMUNA_REVIEWS", "17"))
NAMUNA_TOPIC = {"s": {"taqdimot": 3, "mustaqil": 9, "kurs": 10, "referat": 11, "maqola": 12, "amaliy": 14, "portfolio": 15, "bmi": 3, "bmireja": 10},
                "t": {"dars": 3, "tadbir": 3, "portfolio": 15, "maqola": 12, "oum": 16, "ishlanma": 16, "test": 16,
                      "dissertatsiya": 16, "disreja": 16, "bmi": 16, "bmireja": 16}}
try:
    NAMUNA_TOPIC.update(json.loads(os.getenv("NAMUNA_TOPICS") or "{}"))
except Exception:
    pass
NAM_ICON = {3: "📊", 9: "✍️", 10: "📚", 11: "📄", 12: "📰", 14: "🔬", 15: "💼", 16: "🎓"}
NAM_TAG = {3: "#slayd", 9: "#mustaqil_ish", 10: "#kurs_ishi", 11: "#referat", 12: "#maqola", 14: "#amaliy_ish",
           15: "#portfolio", 16: "#ustozlar_uchun"}
_NAM_KIND: dict = {}  # chat → "channel" / "forum" / "group"


async def nam_kind(bot: Bot) -> str:
    """Namunalar joyi kanalmi yoki mavzuli guruhmi (bir marta aniqlanadi)."""
    k = _NAM_KIND.get(NAMUNA_CHAT)
    if k:
        return k
    try:
        ch = await bot.get_chat(NAMUNA_CHAT)
        k = "channel" if ch.type == "channel" else ("forum" if getattr(ch, "is_forum", False) else "group")
    except Exception as e:
        logging.warning("namuna chat: %s", e)
        return "channel"
    _NAM_KIND[NAMUNA_CHAT] = k
    return k


async def nam_thread(bot: Bot, topic: int):
    """Forum guruhda — mavzu ID, kanal/oddiy guruhda — None."""
    return topic if topic and await nam_kind(bot) == "forum" else None
NAM_FLAG = {"uz": "🇺🇿 O'zbekcha", "ru": "🇷🇺 Русский", "en": "🇬🇧 English", "ky": "🇰🇬 Кыргызча"}
NAM_TX = {
    "ask": {"uz": "📢 Ishingiz yoqdimi? Uning <b>ismsiz</b> namunasini (faqat dizayn va 2–3 sahifa, titul va shaxsiy "
                  "ma'lumotlarsiz) namunalar kanalimizda ko'rsatsak maylimi?",
            "ru": "📢 Понравилась работа? Можно показать её <b>анонимный</b> пример (только дизайн и 2–3 страницы, без титула "
                  "и личных данных) в нашем канале примеров?",
            "en": "📢 Like your work? May we show an <b>anonymous</b> sample (design and 2–3 pages only, no title page or "
                  "personal data) in our samples channel?",
            "ky": "📢 Ишиңиз жактыбы? Анын <b>атысыз</b> үлгүсүн (титулсуз, жеке маалыматсыз) каналда көрсөтсөк болобу?"},
    "yes": {"uz": "✅ Ha, mayli", "ru": "✅ Да, можно", "en": "✅ Yes", "ky": "✅ Ооба"},
    "no": {"uz": "❌ Yo'q", "ru": "❌ Нет", "en": "❌ No", "ky": "❌ Жок"},
    "thx": {"uz": "Rahmat! 💜", "ru": "Спасибо! 💜", "en": "Thank you! 💜", "ky": "Рахмат! 💜"},
}


def nam_topic(o) -> int:
    return NAMUNA_TOPIC.get(o["audience"] or "", {}).get(o["service"] or "", 0)


async def ask_namuna(bot: Bot, o):
    """Mijozdan ismsiz namuna sifatida ko'rsatishga rozilik so'raymiz."""
    if not NAMUNA_CHAT or not nam_topic(o) or is_admin(o["user_id"]) or get_setting(f"nam_ok_{o['id']}"):
        return
    lg = L(o["user_id"])
    t = lambda k: NAM_TX[k].get(lg) or NAM_TX[k]["uz"]
    try:
        await bot.send_message(o["user_id"], t("ask"), reply_markup=ikb([[(t("yes"), f"namc:{o['id']}:1", "success"),
                                                                          (t("no"), f"namc:{o['id']}:0", None)]]))
    except Exception:
        pass


@router.callback_query(F.data.startswith("namc:"))
async def namuna_consent(c: CallbackQuery):
    _, oid, yes = c.data.split(":")
    o = get_order(int(oid))
    if not o or o["user_id"] != c.from_user.id:
        await c.answer()
        return
    set_setting(f"nam_ok_{oid}", yes)
    lg = L(c.from_user.id)
    await c.answer(NAM_TX["thx"].get(lg) or NAM_TX["thx"]["uz"])
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass


def nam_files(oid: int) -> list:
    out = []
    try:
        out += [x[0] for x in json.loads(get_setting(f"res_files_{oid}") or "[]")]
    except Exception:
        pass
    if get_setting(f"ai_file_{oid}"):
        out.insert(0, get_setting(f"ai_file_{oid}"))
    return out


def nam_candidates(limit: int = 300) -> list:
    with db() as con:
        rows = con.execute("SELECT * FROM orders WHERE status='done' ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    res = []
    for o in rows:
        if not nam_topic(o) or get_setting(f"nam_{o['id']}") or get_setting(f"nam_ok_{o['id']}") == "0":
            continue
        if nam_files(o["id"]):
            res.append(o)
    return res


_NAM_CACHE: dict = {}


async def nam_build(bot: Bot, o) -> list:
    for fid in nam_files(o["id"]):
        try:
            f = await bot.get_file(fid)
            buf = await bot.download_file(f.file_path)
            imgs = await asyncio.to_thread(NM.previews, f.file_path or "", buf.read())
            if imgs:
                return imgs[:4]
        except Exception as e:
            logging.warning("namuna #%s: %s", o["id"], e)
    return []


def nam_caption(o) -> str:
    tp = nam_topic(o)
    name = svc_tr(o["audience"], o["service"], "uz")[0]
    pkg = (o["package"] or "").capitalize()
    try:
        flag = NAM_FLAG.get(AG.work_lang(o, L(o["user_id"])), "")
    except Exception:
        flag = ""
    topic = html.escape((o["topic"] or "")[:160], quote=False)
    return (f"{NAM_ICON.get(tp, '⭐')} <b>{topic}</b>\n\n📦 {html.escape(name)}" + (f" · {pkg}" if pkg else "") +
            (f"\n{flag}" if flag else "") + f"\n\n👉 Buyurtma | Заказ: @{BOT_USERNAME}"
            + (f"\n\n{NAM_TAG[tp]}" if tp in NAM_TAG else ""))


async def nam_next(bot: Bot, chat_id: int, skip_tries: int = 0):
    cands = nam_candidates()
    if not cands:
        await bot.send_message(chat_id, "📢 Joylanmagan tayyor ish qolmadi ✅")
        return
    o = cands[0]
    imgs = await nam_build(bot, o)
    if not imgs:
        set_setting(f"nam_{o['id']}", "nofile")
        if skip_tries < 15:
            return await nam_next(bot, chat_id, skip_tries + 1)
        await bot.send_message(chat_id, "Ko'rinish yasab bo'lmadi, keyinroq urinib ko'ring.")
        return
    _NAM_CACHE[o["id"]] = imgs
    media = [InputMediaPhoto(media=BufferedInputFile(b_, f"n{i}.jpg")) for i, b_ in enumerate(imgs)]
    await bot.send_media_group(chat_id, media)
    ok = get_setting(f"nam_ok_{o['id']}")
    note = "✅ mijoz rozi" if ok == "1" else "❔ mijozdan so'ralmagan (eski buyurtma) — ismsiz, faqat ichki sahifalar"
    await bot.send_message(chat_id, f"📢 <b>Namuna #{o['id']}</b> · qoldi: {len(cands)}\n{note}\n\n<b>Kanalda shunday chiqadi:</b>\n\n"
                           + nam_caption(o),
                           reply_markup=ikb([[("✅ Joylash", f"nam:y:{o['id']}", "success"),
                                              ("❌ O'tkazish", f"nam:n:{o['id']}", "danger")],
                                             [("⏹ To'xtatish", "nam:stop", None)]]))


@admin_router.callback_query(F.data.startswith("nam:"))
async def nam_cb(c: CallbackQuery, bot: Bot):
    parts = c.data.split(":")
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    if parts[1] == "stop":
        await c.answer("To'xtatildi")
        return
    oid = int(parts[2])
    o = get_order(oid)
    if parts[1] == "n" or not o:
        set_setting(f"nam_{oid}", "skip")
        await c.answer("O'tkazildi")
        return await nam_next(bot, c.message.chat.id)
    await c.answer("⏳")
    imgs = _NAM_CACHE.pop(oid, None) or await nam_build(bot, o)
    if not imgs:
        await c.message.answer("❌ Ko'rinish topilmadi")
        return await nam_next(bot, c.message.chat.id)
    media = [InputMediaPhoto(media=BufferedInputFile(b_, f"n{i}.jpg"), caption=nam_caption(o) if i == 0 else None,
                             parse_mode="HTML") for i, b_ in enumerate(imgs)]
    try:
        await bot.send_media_group(NAMUNA_CHAT, media, message_thread_id=await nam_thread(bot, nam_topic(o)))
    except Exception as e:
        await c.message.answer(f"❌ Guruhga yuborilmadi: {html.escape(str(e))[:200]}\n"
                               "Botni kanal/guruhga <b>admin</b> qilib qo'shing (xabar yuborish huquqi bilan).")
        return
    set_setting(f"nam_{oid}", "ok")
    await c.message.answer(f"✅ #{oid} joylandi")
    await nam_next(bot, c.message.chat.id)


def panel_kb():
    # 🟢 asosiylar — yashil · 🔵 qolganlari — ko'k · 🔴 xavfli — qizil
    return ikb([
        [("📊 Statistika", "ap:stats", "success", "stats"), ("💰 Daromad", "ap:income", "success", "money")],
        [("📦 Buyurtmalar", "ap:orders", "success", "box"), ("⏰ Muddatlar", "ap:due", "success", "clock")],
        [("📢 Xabar yuborish", "ap:bc", "success", "send"), ("👤 Mijozni topish", "ap:find", "success", "user")],
        [("🤖 Avto / API", "ap:auto", "primary", "bot"), ("💎 Obunalar", "ap:subs", "primary", "sub")],
        [("⭐ Sharhlar", "ap:reviews", "primary", "rating"), ("🎟 Promokodlar", "ap:promos", "primary", "promo")],
        [("🛍 Do'kon", "ap:shop", "primary", "shop"), ("🎬 Reklama", "ap:ad", "primary", "ad")],
        [("🚫 Bloklaganlar", "ap:blok", "danger", "block"), ("📋 Barcha buyruqlar", "ap:help", "primary", "list")],
        [("😀 Premium emoji", "ap:emoji", "primary", "star"), ("📢 Namunalar", "ap:nam", "success", "send")],
        [("🔄 Yangilash", "ap:home", "danger", "refresh")],
    ])


@admin_router.message(Command("admin", "panel"))
@admin_router.message(F.text == ADMIN_BTN)
async def admin_panel(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(panel_text(), reply_markup=panel_kb())


@admin_router.callback_query(F.data.startswith("ap:"))
async def admin_panel_cb(c: CallbackQuery, state: FSMContext, bot: Bot):
    act = c.data[3:]
    await c.answer()
    am = _AsMsg(c)
    if act == "nam":
        n = len(nam_candidates())
        await c.message.answer(f"📢 <b>Namunalar kanali</b>\nJoylanmagan tayyor ishlar: <b>{n}</b> ta.\n"
                               "Har birini ko'rib, ✅ yoki ❌ bosasiz.")
        await nam_next(bot, c.message.chat.id)
        return
    if act == "home":
        try:
            await c.message.edit_text(panel_text(), reply_markup=panel_kb())
        except Exception:
            await c.message.answer(panel_text(), reply_markup=panel_kb())
    elif act == "stats":
        await stats_cmd(am)
    elif act == "income":
        await daromad_cmd(am)
    elif act == "orders":
        await admin_orders(am)
    elif act == "due":
        await muddat_cmd(am)
    elif act == "bc":
        await broadcast_start(am, state)
    elif act == "find":
        await state.set_state(AdminPanel.find)
        await c.message.answer("👤 Mijozning <b>ID</b>, <b>@username</b>, ismi yoki <b>buyurtma raqami</b> (#12) ni yozing.\n"
                               "Bekor qilish: /cancel")
    elif act == "auto":
        await avto_cmd(am, _NoArgs(), bot)
    elif act == "subs":
        await subs_admin(am)
    elif act == "reviews":
        await reviews_cmd(am)
    elif act == "promos":
        await promo_list(am)
    elif act == "blok":
        await blocked_list(am)
    elif act == "emoji":
        await emoji_help(am)
    elif act == "shop":
        await shop_admin_list(am)
    elif act == "ad":
        await c.message.answer("🎬 <b>Reklama video</b>\n\nHozirgisini ko'rish — pastda 👇\n"
                               "Almashtirish: yangi videoni botga yuboring, izohiga <code>/reklama</code> yozing — "
                               "hamma foydalanuvchi uni /start da bir marta ko'radi.")
        await send_ad(am)
    elif act == "post":
        await post_start(am, state)
    elif act == "help":
        await admin_help(am)


def find_users(q: str):
    q = q.strip()
    with db() as con:
        if q.lstrip("#").isdigit() and q.startswith("#"):
            r = con.execute("SELECT user_id FROM orders WHERE id=?", (int(q[1:]),)).fetchone()
            return [r[0]] if r else []
        if q.isdigit():
            return [int(q)] if con.execute("SELECT 1 FROM users WHERE user_id=?", (int(q),)).fetchone() else []
        like = f"%{q.lstrip('@')}%"
        return [r[0] for r in con.execute("SELECT user_id FROM users WHERE username LIKE ? OR full_name LIKE ? "
                                          "ORDER BY last_seen DESC LIMIT 8", (like, like))]


def user_card(uid: int) -> str:
    with db() as con:
        u = con.execute("SELECT * FROM users WHERE user_id=?", (uid,)).fetchone()
        os_ = con.execute("SELECT COUNT(*), COALESCE(SUM(CASE WHEN status IN ('work','done') THEN price END),0) "
                          "FROM orders WHERE user_id=?", (uid,)).fetchone()
        last = con.execute("SELECT id, service, status FROM orders WHERE user_id=? ORDER BY id DESC LIMIT 5", (uid,)).fetchall()
    if not u:
        return "Topilmadi."
    keys = u.keys()
    sub = active_sub(uid)
    with db() as con:
        ph = con.execute("SELECT phone FROM orders WHERE user_id=? AND phone!='' ORDER BY id DESC LIMIT 1", (uid,)).fetchone()
    lines = [f'👤 <a href="tg://user?id={uid}"><b>{html.escape(u["full_name"] or "—")}</b></a>'
             + (f" · @{html.escape(u['username'])}" if u["username"] else " · username yo'q")
             + (f"\n📞 <code>{html.escape(ph['phone'])}</code>" if ph else ""),
             f"🆔 <code>{uid}</code> · 🌐 {L(uid)}",
             f"📅 Qo'shilgan: {u['joined_at']} · 👀 Oxirgi: {u['last_seen']}",
             f"📦 Buyurtmalar: <b>{os_[0]}</b> · 💰 To'lagan: <b>{(os_[1] or 0):,}</b> so'm".replace(",", " ")]
    if "bonus" in keys:
        lines.append(f"🎁 Bonus: <b>{(u['bonus'] or 0):,}</b> so'm".replace(",", " "))
    if sub:
        lines.append(f"💎 Obuna: {sub['plan']} · bugun {sub_daily(sub) - sub_day(sub)[0]}/{sub_daily(sub)} · jami {sub['used']} · {sub['ends']} gacha")
    if u["blocked"]:
        lines.append("🚫 Botni bloklagan")
    if last:
        lines.append("\n<b>Oxirgi buyurtmalar:</b>")
        lines += [f"#{r['id']} · {html.escape(str(r['service']))} · {STATUS.get(r['status'], r['status'])}" for r in last]
    return "\n".join(lines)


@admin_router.message(AdminPanel.find, ~F.text.startswith("/"))
async def admin_find(m: Message, state: FSMContext):
    ids = find_users(m.text or "")
    if not ids:
        await m.answer("Hech kim topilmadi. Boshqacha yozib ko'ring yoki /cancel")
        return
    await state.clear()
    if len(ids) > 1:
        with db() as con:
            rows = [con.execute("SELECT user_id, full_name, username FROM users WHERE user_id=?", (i,)).fetchone() for i in ids]
        await m.answer("Bir nechta odam topildi — tanlang:",
                       reply_markup=ikb([[(f"{r['full_name'] or r['user_id']}" + (f" @{r['username']}" if r["username"] else ""),
                                           f"au:card:{r['user_id']}", None)] for r in rows if r]))
        return
    await m.answer(user_card(ids[0]), reply_markup=user_kb(ids[0]))


def user_kb(uid: int, profile: bool = True):
    u = get_user(uid)
    rows = []
    if u and u["username"]:
        rows.append([InlineKeyboardButton(text=f"💬 @{u['username']} — Telegramda yozish", url=f"https://t.me/{u['username']}",
                                          style="success")])
    elif profile:  # username yo'q — profilni ID orqali ochamiz (mijoz maxfiylik sozlamasi ruxsat bersa)
        rows.append([InlineKeyboardButton(text="👤 Profilini ochish", url=f"tg://user?id={uid}", style="success")])
    rows.append([ibtn("✉️ Bot orqali yozish", f"au:msg:{uid}", "primary"), ibtn("📞 Raqamini so'rash", f"au:tel:{uid}", None)])
    rows.append([ibtn("🔄 Yangilash", f"au:card:{uid}", None)])
    return InlineKeyboardMarkup(inline_keyboard=rows)


async def send_user_card(target: Message, uid: int):
    """Mijoz kartasi; «Profilini ochish» tugmasini Telegram rad etsa (maxfiylik) — tugmasiz qayta yuboradi."""
    try:
        await target.answer(user_card(uid), reply_markup=user_kb(uid))
    except Exception as e:
        logging.info("profil tugmasi rad etildi: %s", e)
        await target.answer(user_card(uid) + "\n\n🔒 <i>Mijoz profilini yopiq qilgan — bot orqali yozing yoki raqamini so'rang.</i>",
                            reply_markup=user_kb(uid, profile=False))


@admin_router.message(Command("kim", "mijoz", "who"))
async def kim_cmd(m: Message, command: CommandObject):
    """Admin: /kim 8498976493 — ID bo'yicha mijoz kartasi."""
    if not is_admin(m.from_user.id):
        return
    arg = (command.args or "").strip().lstrip("@")
    if arg.isdigit():
        uid = int(arg)
    else:
        with db() as con:
            r = con.execute("SELECT user_id FROM users WHERE lower(username)=lower(?)", (arg,)).fetchone() if arg else None
        uid = r["user_id"] if r else None
    if not uid or not get_user(uid):
        await m.answer("Ishlatish: <code>/kim 8498976493</code> yoki <code>/kim username</code> — bunday mijoz topilmadi.")
        return
    await send_user_card(m, uid)


@admin_router.callback_query(F.data.startswith("au:"))
async def admin_user_cb(c: CallbackQuery, state: FSMContext):
    _, act, uid = c.data.split(":")
    uid = int(uid)
    await c.answer()
    if act == "card":
        await send_user_card(c.message, uid)
    elif act == "tel":
        ul = L(uid)
        try:
            await c.bot.send_message(uid, TEL_TX["ask"].get(ul, TEL_TX["ask"]["uz"]), reply_markup=ReplyKeyboardMarkup(
                keyboard=[[KeyboardButton(text=TEL_TX["btn"].get(ul, TEL_TX["btn"]["uz"]), request_contact=True)]],
                resize_keyboard=True, one_time_keyboard=True))
            await c.message.answer("📞 Mijozdan raqami so'raldi. Yuborsa — shu yerga keladi.")
        except Exception as e:
            await c.message.answer(f"⚠️ Yuborib bo'lmadi: {html.escape(str(e))[:150]}")
    elif act == "msg":
        await state.set_state(AdminPanel.msg)
        await state.update_data(to_uid=uid)
        await c.message.answer("✉️ Mijozga yuboriladigan xabarni yozing (matn, rasm, fayl...) yoki tayyor javobni tanlang. Bekor qilish: /cancel",
                               reply_markup=ikb([[(QR_TX[k]["btn"], f"qr:{k}:{uid}", None) for k in row] for row in QR_ROWS]))


QR_TX = {
    "thx": {"btn": "🤍 Rahmat",
            "uz": "Assalomu alaykum! Ishonchingiz uchun chin dildan rahmat 🤍 Biz uchun eng katta mukofot — sizning mamnunligingiz. O'qishlaringizga omad! 😊",
            "ru": "Здравствуйте! Огромное спасибо за доверие 🤍 Ваша радость — лучшая награда для нас. Удачи в учёбе! 😊",
            "en": "Hello! Thank you so much for your trust 🤍 Your satisfaction is our best reward. Good luck! 😊"},
    "sorry": {"btn": "🙏 Uzr",
              "uz": "Assalomu alaykum! Noqulaylik uchun chin dildan uzr so'raymiz 🙏 Hammasini tez orada to'g'rilab, sizga yuboramiz. Sabringiz uchun rahmat 🤍",
              "ru": "Здравствуйте! Приносим искренние извинения за неудобства 🙏 Скоро всё исправим и отправим. Спасибо за терпение 🤍",
              "en": "Hello! We sincerely apologize for the inconvenience 🙏 We'll fix everything and send it soon. Thanks for your patience 🤍"},
    "work": {"btn": "⏳ Tayyorlanmoqda",
             "uz": "Assalomu alaykum! Ishingiz ustida ishlayapmiz ⏳ Sifatli bo'lishi uchun ozgina vaqt kerak — tayyor bo'lishi bilan shu chatga yuboramiz 🤍",
             "ru": "Здравствуйте! Мы работаем над вашим заказом ⏳ Нужно немного времени, чтобы всё было качественно — пришлём сюда, как только будет готово 🤍",
             "en": "Hello! We're working on your order ⏳ It takes a little time to do it well — we'll send it here as soon as it's ready 🤍"},
    "gift": {"btn": "🎁 Sovg'a",
             "uz": "Assalomu alaykum! Siz bizning qadrli mijozimizsiz 🤍 Minnatdorchilik belgisi sifatida sizga kichik sovg'a tayyorladik 🎁 Omad!",
             "ru": "Здравствуйте! Вы наш ценный клиент 🤍 В знак благодарности мы приготовили для вас небольшой подарок 🎁 Удачи!",
             "en": "Hello! You're a valued client 🤍 As a thank-you, we've prepared a small gift for you 🎁 Good luck!"},
    "back": {"btn": "👋 Sog'indik",
             "uz": "Assalomu alaykum! Sizni sog'indik 🤍 Yangi topshiriqlar bo'lsa, bemalol yozing — tez va sifatli tayyorlab beramiz 😊",
             "ru": "Здравствуйте! Мы соскучились 🤍 Если появятся новые задания — пишите, сделаем быстро и качественно 😊",
             "en": "Hello! We've missed you 🤍 If you have new tasks, just write — we'll do them fast and well 😊"},
    "exam": {"btn": "🍀 Omad",
             "uz": "Assalomu alaykum! Imtihon va himoyalaringizga omad tilaymiz 🍀 Ishonamizki, eng yuqori bahoni olasiz! 🎓🤍",
             "ru": "Здравствуйте! Желаем удачи на экзаменах и защите 🍀 Уверены, вы получите высший балл! 🎓🤍",
             "en": "Hello! Good luck with your exams and defense 🍀 We're sure you'll get top marks! 🎓🤍"},
}
QR_ROWS = [("thx", "sorry", "work"), ("gift", "back", "exam")]


@admin_router.callback_query(F.data.startswith("qr:"))
async def quick_reply(c: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(c.from_user.id):
        return await c.answer()
    _, k, uid = c.data.split(":")
    uid = int(uid)
    tx = QR_TX.get(k)
    if not tx:
        return await c.answer()
    await state.clear()
    try:
        await bot.send_message(uid, tx.get(L(uid), tx["uz"]))
        await c.answer("✅ Yuborildi")
        await c.message.answer(f"✅ «{tx['btn']}» yuborildi:\n\n{html.escape(tx.get(L(uid), tx['uz']))}", reply_markup=user_kb(uid))
    except Exception as e:
        await c.message.answer(f"❌ Yuborilmadi: {html.escape(str(e))[:150]}")


@admin_router.message(AdminPanel.msg, ~F.text.startswith("/"))
async def admin_user_msg(m: Message, state: FSMContext, bot: Bot):
    uid = (await state.get_data()).get("to_uid")
    await state.clear()
    try:
        await bot.send_message(uid, "📩 <b>Admindan xabar:</b>")
        await bot.copy_message(uid, m.chat.id, m.message_id)
        await m.answer("✅ Yuborildi.", reply_markup=user_kb(uid))
    except Exception as e:
        await m.answer(f"❌ Yuborilmadi: {html.escape(str(e))[:150]}")


# ------------------------------------------------------------------ admin
@router.callback_query(F.data.startswith("adm:"))
async def admin_action(c: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(c.from_user.id):
        await c.answer("Ruxsat yo'q", show_alert=True)
        return
    _, act, oid = c.data.split(":")
    oid = int(oid)
    o = get_order(oid)
    if not o:
        await c.answer("Buyurtma topilmadi", show_alert=True)
        return
    if act == "ok":
        if o["status"] != "paid":
            await c.answer(f"Holat: {STATUS.get(o['status'], o['status'])}", show_alert=True)
            return
        await approve_order(bot, oid, c.message)
    elif act == "fake":
        set_status(oid, "rejected")
        try:
            await bot.send_message(o["user_id"], tr(L(o["user_id"]), "rejected", oid=oid, contact=CONTACT))
        except Exception:
            pass
        await c.message.answer(f"🚩 #{oid} — soxta chek deb belgilandi, mijozga xabar yuborildi.\n\n"
                               + who_html(o["user_id"], o["full_name"], o["username"]),
                               reply_markup=with_contact(None, o["user_id"], o["username"]))
    elif act == "no":
        if o["status"] in ("rejected", "done"):
            await c.answer("Bu buyurtma allaqachon yopilgan", show_alert=True)
            return
        set_status(oid, "rejected")
        refund_discounts(o)
        await bot.send_message(o["user_id"], tr(L(o["user_id"]), "rejected", oid=oid, contact=CONTACT))
        await c.message.answer(f"❌ #{oid} — rad etildi, mijozga xabar ketdi.\n\n"
                               + who_html(o["user_id"], o["full_name"], o["username"])
                               + (f"\n🎟 Promokod: <code>{html.escape(o['promo'])}</code>" if o["promo"] else "")
                               + "\n\nSababini tushuntirish uchun mijozga yozing 👇",
                               reply_markup=with_contact(None, o["user_id"], o["username"]))
    elif act == "price":
        await state.set_state(AdminSend.price)
        await state.update_data(price_oid=oid)
        await c.message.answer(f"#{oid} uchun narxni yozing (faqat raqam, masalan 150000):")
    elif act == "prev":
        await state.set_state(AdminSend.preview)
        await state.update_data(prev_oid=oid, prev_n=0)
        await c.message.answer(f"#{oid} uchun 2–3 ta slayd rasmini (skrinshot) yuboring — bot ularga «NAMUNA» suv belgisini "
                               "qo'yib mijozga yuboradi. Tugatgach /done yozing.")
    elif act == "rvpub":
        await publish_review(c, bot, oid)
    elif act == "regen":
        await c.message.answer(f"🔁 #{oid} qayta yaratilmoqda… Tayyor bo'lgach avval sizga keladi (mijozga emas).")
        asyncio.create_task(run_auto(bot, oid, to_client=False))
    elif act == "pushai":
        fid = get_setting(f"ai_file_{oid}")
        if not fid:
            await c.answer("Fayl topilmadi", show_alert=True)
            return
        ul = L(o["user_id"])
        await bot.send_document(o["user_id"], fid, caption=tr(ul, "file_cap", oid=oid) + " (yangilangan)")
        if o["status"] != "done":
            set_status(oid, "done")
        await c.message.answer(f"#{oid} — yangi variant mijozga yuborildi ✅")
    elif act == "send":
        await state.set_state(AdminSend.file)
        await state.update_data(send_oid=oid)
        await c.message.answer(f"#{oid} uchun tayyor faylni yuboring (bir nechta bo'lishi mumkin). "
                               "Tugatgach /done yozing.")
    await c.answer()


@router.message(AdminSend.price, F.text)
async def admin_price(m: Message, state: FSMContext, bot: Bot):
    digits = "".join(ch for ch in m.text if ch.isdigit())
    if not digits:
        await m.answer("Faqat raqam yozing, masalan 150000")
        return
    price = int(digits)
    oid = (await state.get_data())["price_oid"]
    await state.clear()
    with db() as con:
        con.execute("UPDATE orders SET price=?, full_price=?, status='new' WHERE id=?", (price, price, oid))
    o = get_order(oid)
    ul = L(o["user_id"])
    await bot.send_message(o["user_id"], tr(ul, "price_set", oid=oid) + payment_text(oid, price, ul))
    await send_trust(bot, o["user_id"], ul)
    await m.answer(f"#{oid} — narx {money(price)} mijozga yuborildi ✅")


async def start_send(m: Message, state: FSMContext, arg: str):
    """Admin: tayyor ishni yuborish rejimi (tugmani qidirmasdan)."""
    o = get_order(int(arg)) if arg.isdigit() else None
    if not o:
        with db() as con:
            rows = con.execute("SELECT id, topic FROM orders WHERE status='work' ORDER BY id").fetchall()
        lst = "\n".join(f"/yubor_{r['id']} — {html.escape((r['topic'] or '')[:40])}" for r in rows) or "Ishdagi buyurtma yo'q ✅"
        await m.answer("Qaysi buyurtma? Masalan: <code>/yubor 12</code>\n\n<b>Ishdagilar:</b>\n" + lst)
        return
    if o["status"] in ("new", "quote"):
        await m.answer(f"#{o['id']} hali to'lanmagan ({STATUS.get(o['status'], o['status'])}). Avval to'lovni tasdiqlang.")
        return
    await state.set_state(AdminSend.file)
    await state.update_data(send_oid=o["id"])
    await m.answer(f"📤 #{o['id']} — <b>{html.escape(service_label(o))}</b>\n📝 {html.escape(o['topic'][:80])}\n\n"
                   "Tayyor fayl(lar)ni shu yerga tashlang (PPTX, DOCX, PDF…), keyin /done yozing.")


@router.message(Command("yubor", "send"))
async def yubor_cmd(m: Message, command: CommandObject, state: FSMContext):
    if is_admin(m.from_user.id):
        await start_send(m, state, (command.args or "").strip().lstrip("#"))


@router.message(F.text.regexp(r"^/yubor_\d+"))
async def yubor_link(m: Message, state: FSMContext):
    if is_admin(m.from_user.id):
        await start_send(m, state, m.text.split("_", 1)[1].split("@")[0].strip())


@router.message(AdminSend.file, Command("done"))
async def admin_done(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data())["send_oid"]
    set_status(oid, "done")
    await state.clear()
    o = get_order(oid)
    await bot.send_message(o["user_id"], tr(L(o["user_id"]), "done", oid=oid, contact=CONTACT), reply_markup=fix_kb(oid, L(o["user_id"])))
    await ask_review(bot, o)
    await ask_namuna(bot, o)
    await m.answer(f"#{oid} — topshirildi ✅ Mijozdan baho so'raldi.")


@router.message(AdminSend.file, F.document | F.photo | F.video)
async def admin_file(m: Message, state: FSMContext, bot: Bot):
    oid = (await state.get_data())["send_oid"]
    o = get_order(oid)
    cap = tr(L(o["user_id"]), "file_cap", oid=oid)
    if m.document:
        await bot.send_document(o["user_id"], m.document.file_id, caption=cap,
                                reply_markup=fmt_kb(m.document.file_name or "", L(o["user_id"])))
        try:  # 📢 namunalar uchun eslab qolamiz
            lst = json.loads(get_setting(f"res_files_{oid}") or "[]")
            lst.append([m.document.file_id, m.document.file_name or ""])
            set_setting(f"res_files_{oid}", json.dumps(lst[-5:], ensure_ascii=False))
        except Exception:
            pass
    elif m.video:
        await bot.send_video(o["user_id"], m.video.file_id, caption=cap)
    else:
        await bot.send_photo(o["user_id"], m.photo[-1].file_id, caption=cap)
    await m.answer("Yuborildi. Yana fayl bo'lsa yuboring yoki /done.")


@router.message(Command("stats"))
async def stats_cmd(m: Message):
    if not is_admin(m.from_user.id):
        return
    total, blocked, today, orders, done = user_stats()
    with db() as con:
        refs = con.execute("SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL").fetchone()[0]
        bonus_sum = con.execute("SELECT COALESCE(SUM(bonus),0) FROM users").fetchone()[0]
    await m.answer(f"📊 <b>Statistika</b>\n\n👥 Foydalanuvchilar: <b>{total}</b>\n🆕 Bugun: <b>{today}</b>\n"
                   f"🚫 Botni bloklagan: <b>{blocked}</b>\n🤝 Referal orqali kelgan: <b>{refs}</b>\n"
                   f"💰 Mijozlardagi bonuslar: <b>{bonus_sum:,}</b> so'm\n\n"
                   f"📦 Buyurtmalar: <b>{orders}</b>\n✅ Topshirilgan: <b>{done}</b>".replace(",", " "))


BC_AUD = {
    "all": "👥 Hammaga",
    "s": "🎓 Talabalar (buyurtma bergan)",
    "t": "👩‍🏫 Ustozlar (buyurtma bergan)",
    "buy": "💳 Xarid qilganlar",
    "nobuy": "🆕 Hali buyurtma bermaganlar",
    "sub": "💎 Faol obunachilar",
    "act": "🔥 Oxirgi 7 kunda faol",
}


def audience_ids(aud: str) -> list:
    week = (datetime.now() - timedelta(days=7)).strftime("%Y-%m-%d %H:%M")
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    q = {
        "all": ("SELECT user_id FROM users WHERE blocked=0", ()),
        "s": ("SELECT DISTINCT u.user_id FROM users u JOIN orders o ON o.user_id=u.user_id WHERE u.blocked=0 AND o.audience='s'", ()),
        "t": ("SELECT DISTINCT u.user_id FROM users u JOIN orders o ON o.user_id=u.user_id WHERE u.blocked=0 AND o.audience='t'", ()),
        "buy": ("SELECT DISTINCT u.user_id FROM users u JOIN orders o ON o.user_id=u.user_id WHERE u.blocked=0 "
                "AND o.status IN ('paid','work','done')", ()),
        "nobuy": ("SELECT user_id FROM users WHERE blocked=0 AND user_id NOT IN (SELECT user_id FROM orders)", ()),
        "sub": ("SELECT DISTINCT u.user_id FROM users u JOIN subs s ON s.user_id=u.user_id WHERE u.blocked=0 AND s.ends>?", (now,)),
        "act": ("SELECT user_id FROM users WHERE blocked=0 AND last_seen>=?", (week,)),
    }.get(aud)
    if not q:
        return []
    with db() as con:
        return [r[0] for r in con.execute(*q)]


def bc_aud_kb():
    rows = [[(f"{v} · {len(audience_ids(k))}", f"bca:{k}", "primary" if k == "all" else None)] for k, v in BC_AUD.items()]
    rows.append([("❌ Bekor", "bc:no", "danger")])
    return ikb(rows)


def bc_confirm_kb(btn: bool):
    return ikb([[("✅ Yuborish", "bc:go", "success", "ok")],
                [(("✅" if btn else "⬜") + " «✨ Buyurtma berish» tugmasi", "bc:btn", None)],
                [("❌ Bekor", "bc:no", "danger", "cancel")]])


@router.message(Command("broadcast"))
async def broadcast_start(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id):
        return
    await state.clear()
    await m.answer("📢 <b>Xabar yuborish</b>\n\nKimga yuboramiz? (yonidagi son — nechta odam)", reply_markup=bc_aud_kb())


@router.callback_query(F.data.startswith("bca:"))
async def broadcast_aud(c: CallbackQuery, state: FSMContext):
    if not is_admin(c.from_user.id):
        return
    aud = c.data[4:]
    await c.answer()
    await state.set_state(AdminSend.broadcast)
    await state.update_data(bc_aud=aud, bc_btn=False)
    await c.message.answer(f"Auditoriya: <b>{BC_AUD.get(aud, aud)}</b> — {len(audience_ids(aud))} ta odam.\n\n"
                           "Endi xabarni yuboring: matn, rasm, video, fayl yoki ovozli xabar — xuddi shu ko'rinishda boradi.\n"
                           "Bekor qilish: /cancel")


@router.message(Command("cancel"))
async def cancel_cmd(m: Message, state: FSMContext):
    await state.clear()
    await m.answer(tr(L(m.from_user.id), "cancel_cmd"), reply_markup=mkb(m.from_user.id))


@router.message(AdminSend.broadcast)
async def broadcast_preview(m: Message, state: FSMContext):
    data = await state.get_data()
    aud = data.get("bc_aud", "all")
    await state.update_data(bc_chat=m.chat.id, bc_msg=m.message_id)
    await state.set_state(AdminSend.broadcast_confirm)
    await m.answer(f"👆 Shu xabar <b>{BC_AUD.get(aud, aud)}</b> — <b>{len(audience_ids(aud))}</b> ta foydalanuvchiga yuborilsinmi?",
                   reply_markup=bc_confirm_kb(bool(data.get("bc_btn"))))


@router.callback_query(AdminSend.broadcast_confirm, F.data.startswith("bc:"))
@router.callback_query(F.data == "bc:no")
async def broadcast_go(c: CallbackQuery, state: FSMContext, bot: Bot):
    if not is_admin(c.from_user.id):
        return
    data = await state.get_data()
    await c.answer()
    if c.data == "bc:btn":
        btn = not data.get("bc_btn")
        await state.update_data(bc_btn=btn)
        try:
            await c.message.edit_reply_markup(reply_markup=bc_confirm_kb(btn))
        except Exception:
            pass
        return
    await state.clear()
    if c.data == "bc:no":
        await c.message.answer("Bekor qilindi.")
        return
    ids = audience_ids(data.get("bc_aud", "all"))
    try:
        await c.message.edit_reply_markup(reply_markup=None)
    except Exception:
        pass
    status = await c.message.answer(f"📤 Yuborilmoqda... 0 / {len(ids)}")
    asyncio.create_task(run_broadcast(bot, ids, data["bc_chat"], data["bc_msg"], status,
                                      order_button() if data.get("bc_btn") else None))


async def run_broadcast(bot: Bot, ids, from_chat, msg_id, status_msg, markup=None):
    from aiogram.exceptions import TelegramForbiddenError, TelegramRetryAfter, TelegramBadRequest
    ok = fail = 0
    for n, uid in enumerate(ids, 1):
        try:
            await bot.copy_message(uid, from_chat, msg_id, reply_markup=markup)
            ok += 1
        except TelegramRetryAfter as e:
            await asyncio.sleep(e.retry_after + 1)
            try:
                await bot.copy_message(uid, from_chat, msg_id, reply_markup=markup)
                ok += 1
            except Exception:
                fail += 1
        except (TelegramForbiddenError, TelegramBadRequest):
            mark_blocked(uid)
            fail += 1
        except Exception as e:
            logging.warning("Broadcast %s: %s", uid, e)
            fail += 1
        await asyncio.sleep(0.05)  # ~20 ta xabar/soniya — Telegram limitidan past
        if n % 50 == 0:
            try:
                await status_msg.edit_text(f"📤 Yuborilmoqda... {n} / {len(ids)}")
            except Exception:
                pass
    set_setting("last_bc_ts", datetime.now().strftime("%Y-%m-%d %H:%M"))
    set_setting("last_broadcast", f"{datetime.now() + timedelta(hours=TZ_OFFSET):%d.%m %H:%M} — {ok} ta yetkazildi, {fail} ta yo'q")
    await status_msg.edit_text(f"✅ <b>Tayyor!</b>\n\n📨 Yetkazildi: <b>{ok}</b>\n🚫 Yetkazilmadi (bloklagan): <b>{fail}</b>")


@router.my_chat_member()
async def on_block(ev, bot: Bot):
    """Foydalanuvchi botni bloklasa/qayta yoqsa — Telegram darhol xabar beradi."""
    try:
        st = ev.new_chat_member.status
        if ev.chat.type != "private":
            return
        uid = ev.chat.id
        if st == "kicked":
            mark_blocked(uid, exact=True)
        elif st == "member":
            with db() as con:
                con.execute("UPDATE users SET blocked=0 WHERE user_id=?", (uid,))
    except Exception as e:
        logging.warning("my_chat_member: %s", e)


@router.message(StateFilter(None), F.photo | F.document)
async def loose_cheque(m: Message, bot: Bot):
    row = awaiting_payment(m.from_user.id)
    if row:
        await accept_cheque(m, bot, row["id"])
        return
    # 📸 rasm / 📄 Word-PDF — shundan ish tayyorlashni taklif qilamiz
    lang = L(m.from_user.id)
    if m.photo:
        f = {"type": "photo", "id": m.photo[-1].file_id}
    else:
        name = (m.document.file_name or "")[:60]
        mime = m.document.mime_type or ""
        if name.lower().endswith((".xlsx", ".csv")):  # 📊 jadval — grafikli slayd taklif qilamiz
            _PRE_FILES[m.from_user.id] = [{"type": "doc", "id": m.document.file_id, "name": name}]
            return await m.answer(_tt(TOOL_SIMPLE["xls"]["send2"], lang), reply_markup=ikb([[(tool_btn("xls", lang), "pf:xls", "success")]]))
        if not (mime.startswith("image/") or name.lower().endswith((".pdf", ".docx", ".pptx", ".txt"))):
            await m.answer(tr(lang, "loose_file"), reply_markup=mkb(m.from_user.id))
            return
        f = {"type": "doc", "id": m.document.file_id, "name": name}
        if mime.startswith("image/"):
            f["img"] = 1
    f.update(role="src", mid=m.message_id)
    if m.caption:
        f["cap"] = m.caption[:200]
    lst = _PRE_FILES.setdefault(m.from_user.id, [])
    if len(lst) >= 10:
        lst.pop(0)
    lst.append(f)
    if m.media_group_id:
        if m.media_group_id in _ALBUM_ACK:
            return
        _ALBUM_ACK.add(m.media_group_id)
        await asyncio.sleep(1.2)
    await m.answer(TOOL_TX["pre"][lang].format(n=len(_PRE_FILES.get(m.from_user.id, []))), reply_markup=ikb([
        [(TOOL_TX["b_order"][lang], "pf:order", "success")],
        [(tool_btn("kon", lang), "pf:kon", "success"), (tool_btn("ocr", lang), "pf:ocr", "success")],
        [(tool_btn("mas", lang), "pf:mas", "primary"), (tool_btn("ann", lang), "pf:ann", "primary")],
        [(tool_btn("imp", lang), "pf:imp", "primary"), (tool_btn("tr", lang), "pf:tr", "primary")],
        [(tool_btn("lat", lang), "pf:lat", "primary")]]))


# ================================================================== 🎙 ovozli buyurtma (Groq Whisper → matn)
GROQ_KEY = os.getenv("GROQ_API_KEY", "")
VOICE_TX = {
    "off": {"uz": "🎙 Ovozli xabar hozircha qabul qilinmaydi — iltimos, matn bilan yozing ✍️", "ru": "🎙 Голосовые пока не принимаются — напишите текстом ✍️",
            "en": "🎙 Voice messages aren't supported yet — please type ✍️"},
    "wait": {"uz": "🎙 Eshityapman…", "ru": "🎙 Слушаю…", "en": "🎙 Listening…"},
    "fail": {"uz": "😔 Ovozni tushunolmadim — qaytadan aniqroq ayting yoki yozing.", "ru": "😔 Не разобрал — повторите чётче или напишите.",
             "en": "😔 Couldn't make it out — try again or type it."},
    "heard": {"uz": "🎙 Tushundim: «<i>{t}</i>»\n\nShu mavzuda nima tayyorlay? 👇", "ru": "🎙 Понял: «<i>{t}</i>»\n\nЧто подготовить по этой теме? 👇",
              "en": "🎙 Got it: «<i>{t}</i>»\n\nWhat should I make on this topic? 👇"},
    "b_slayd": {"uz": "📊 Slayd", "ru": "📊 Слайды", "en": "📊 Slides"},
    "b_mus": {"uz": "✍️ Mustaqil ish", "ru": "✍️ Самостоятельная", "en": "✍️ Essay"},
    "b_ref": {"uz": "📄 Referat", "ru": "📄 Реферат", "en": "📄 Report"},
}
_DP = {}


async def transcribe(bot: Bot, file_id: str) -> str:
    import aiohttp
    buf = io.BytesIO()
    await bot.download(file_id, destination=buf)
    form = aiohttp.FormData()
    form.add_field("file", buf.getvalue(), filename="voice.ogg", content_type="audio/ogg")
    form.add_field("model", os.getenv("GROQ_STT_MODEL", "whisper-large-v3"))
    form.add_field("response_format", "json")
    form.add_field("prompt", "O'zbekcha yoki ruscha: slayd, mustaqil ish, referat, mavzu, taqdimot.")
    async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=90)) as s_:
        async with s_.post("https://api.groq.com/openai/v1/audio/transcriptions", data=form,
                           headers={"Authorization": f"Bearer {GROQ_KEY}"}) as r:
            data = await r.json(content_type=None)
            if r.status != 200:
                logging.warning("groq %s: %s", r.status, str(data)[:300])
                return ""
            return (data.get("text") or "").strip()


@router.message(F.voice | F.audio | F.video_note)
async def voice_msg(m: Message, state: FSMContext, bot: Bot):
    lang = L(m.from_user.id)
    tx = lambda k: VOICE_TX[k].get(lang) or VOICE_TX[k]["uz"]
    if not GROQ_KEY:
        return await m.answer(tx("off"))
    media = m.voice or m.audio or m.video_note
    if await state.get_state() == Extra.tool.state and (await state.get_data()).get("tool") == "stt":
        await state.clear()
        if (media.file_size or 0) > 25 * 1024 * 1024:
            return await m.answer(tx("fail"))
        return await stt_run(m, bot, media.file_id)
    if (media.duration or 0) > 180:
        return await m.answer(tx("fail"))
    note = await m.answer(tx("wait"))
    try:
        text = await transcribe(bot, media.file_id)
    except Exception as e:
        logging.warning("transcribe: %s", e)
        text = ""
    try:
        await note.delete()
    except Exception:
        pass
    if len(text) < 2:
        return await m.answer(tx("fail"))
    st = await state.get_state()
    if st and _DP.get("dp"):  # buyurtma jarayonida — xuddi matn yozgandek davom etadi
        from aiogram.types import Update
        await m.answer(f"🎙 «<i>{html.escape(text[:300])}</i>»")
        nm = m.model_copy(update={"text": text, "voice": None, "audio": None, "video_note": None})
        await _DP["dp"].feed_update(bot, Update(update_id=0, message=nm))
        return
    set_setting(f"vt_{m.from_user.id}", text[:150])
    await m.answer(tx("heard").format(t=html.escape(text[:300])), reply_markup=ikb([
        [(tx("b_slayd"), "vo:taqdimot", "success")], [(tx("b_mus"), "vo:mustaqil", "primary"), (tx("b_ref"), "vo:referat", "primary")]]))


@router.callback_query(F.data.startswith("vo:"))
async def voice_pick(c: CallbackQuery, state: FSMContext):
    svc = c.data.split(":")[1]
    lang = L(c.from_user.id)
    await c.answer()
    await start_svc_flow(c.message, state, "s", svc, lang, get_setting(f"vt_{c.from_user.id}") or "", user=c.from_user)


# ================================================================== 🛠 asboblar: 📸 rasm/fayldan ish · ✍️ matnni yaxshilash · 🌐 tarjima
_PRE_FILES: dict = {}
TOOL_FREE = int(os.getenv("TOOL_FREE", "5"))  # kuniga bepul (obunachiga ×4)
TOOL_TX = {
    "pre": {"uz": "📸 <b>Qabul qildim</b> ({n} ta). Shundan nima qilay?\n\n📊 Slayd, mustaqil ish, referat — mazmunni shu rasm/fayldan olaman\n"
                  "✍️ Matnini xatosiz va chiroyli qilib beraman\n🌐 Boshqa tilga o'giraman",
            "ru": "📸 <b>Получил</b> ({n}). Что сделать?\n\n📊 Слайды, СРС, реферат — содержание возьму из этого фото/файла\n"
                  "✍️ Исправлю и улучшу текст\n🌐 Переведу на другой язык",
            "en": "📸 <b>Got it</b> ({n}). What should I do?\n\n📊 Slides, essay, report — content taken from this photo/file\n"
                  "✍️ Fix and polish the text\n🌐 Translate it"},
    "b_order": {"uz": "📊 Shundan ish tayyorlash", "ru": "📊 Сделать работу по нему", "en": "📊 Make a work from it"},
    "b_imp": {"uz": "✍️ Matnni yaxshilash", "ru": "✍️ Улучшить текст", "en": "✍️ Improve text"},
    "b_tr": {"uz": "🌐 Tarjima", "ru": "🌐 Перевод", "en": "🌐 Translate"},
    "b_kon": {"uz": "📖 Konspekt qilish", "ru": "📖 Сделать конспект", "en": "📖 Make notes"},
    "done_kon": {"uz": "📖 <b>Konspekt tayyor!</b> Asosiy fikrlar, atamalar va o'zini tekshirish savollari 💪",
                 "ru": "📖 <b>Конспект готов!</b> Главные мысли, термины и вопросы для самопроверки 💪",
                 "en": "📖 <b>Notes ready!</b> Key ideas, terms and self-check questions 💪"},
    "pre_added": {"uz": "📎 Oldin yuborgan {n} ta rasm/fayl <b>manba</b> sifatida qo'shildi ✅ Yana qo'shishingiz mumkin.",
                  "ru": "📎 Ранее отправленные {n} фото/файлов добавлены как <b>источник</b> ✅ Можно добавить ещё.",
                  "en": "📎 Your {n} earlier photo/file(s) were added as the <b>source</b> ✅ You can add more."},
    "menu": {"uz": "🛠 <b>Asboblar</b> — tez va bepul (AI asboblar kuniga {n} marta, obunachilarga ×4)\n\n"
                   "📖 Konspekt · 📸 Rasmdan matn · 🧮 Masala yechish · 🧑‍🏫 Repetitor\n🇬🇧 Esse/IELTS · 📰 Annotatsiya · 📕 Kitob xulosasi · 📋 Anketa\n"
                   "✍️ Matnni yaxshilash · 🌐 Tarjima · 🔤 Kirill↔Lotin · 🔳 QR · 🎙 Ovozni matnga\n\n👇 Keraklisini tanlang",
             "ru": "🛠 <b>Инструменты</b> — быстро и бесплатно (AI-инструменты {n} раз в день, подписчикам ×4)\n\n"
                   "📖 Конспект · 📸 Текст с фото · 🧮 Задачи · 🧑‍🏫 Репетитор\n🇬🇧 Эссе/IELTS · 📰 Аннотация · 📕 Книги · 📋 Анкета\n"
                   "✍️ Улучшить текст · 🌐 Перевод · 🔤 Кирилл↔Латин · 🔳 QR · 🎙 Голос в текст\n\n👇 Выберите",
             "en": "🛠 <b>Tools</b> — fast and free (AI tools {n}/day, subscribers ×4)\n\n👇 Pick one"},
    "send": {"uz": "Matnni yuboring (yoki rasm / Word / PDF fayl) 👇", "ru": "Пришлите текст (или фото / Word / PDF) 👇", "en": "Send the text (or a photo / Word / PDF) 👇"},
    "to": {"uz": "Qaysi tilga o'giray?", "ru": "На какой язык перевести?", "en": "Translate into which language?"},
    "wait": {"uz": "⏳ Ishlayapman… 10–30 soniya", "ru": "⏳ Обрабатываю… 10–30 секунд", "en": "⏳ Working… 10–30 seconds"},
    "limit": {"uz": "Bugungi bepul limit tugadi ({n}/{n}) 🙏 Ertaga yana mumkin, obunachilarga — ko'proq 💎",
              "ru": "Бесплатный лимит на сегодня исчерпан ({n}/{n}) 🙏 Завтра снова, подписчикам — больше 💎",
              "en": "Today's free limit is used up ({n}/{n}) 🙏 Try tomorrow, subscribers get more 💎"},
    "empty": {"uz": "Matn topa olmadim 😔 Boshqa rasm yoki fayl yuboring.", "ru": "Не нашёл текста 😔 Пришлите другое фото или файл.",
              "en": "Couldn't find any text 😔 Send another photo or file."},
    "done_imp": {"uz": "✍️ <b>Yaxshilangan matn</b>", "ru": "✍️ <b>Улучшенный текст</b>", "en": "✍️ <b>Improved text</b>"},
    "done_tr": {"uz": "🌐 <b>Tarjima</b>", "ru": "🌐 <b>Перевод</b>", "en": "🌐 <b>Translation</b>"},
}
TR_LANG = {"uz": "🇺🇿 O'zbek", "ru": "🇷🇺 Русский", "en": "🇬🇧 English", "ky": "🇰🇬 Кыргызча", "kk": "🇰🇿 Қазақша", "tg": "🇹🇯 Тоҷикӣ"}


def tool_btn(k: str, lang: str) -> str:
    if k == "tr":
        return TOOL_TX["b_tr"].get(lang) or TOOL_TX["b_tr"]["uz"]
    d = TOOL_JOBS.get(k) or TOOL_SIMPLE.get(k)
    return _tt(d["btn"], lang)


def tool_kb(lang):
    return ikb([[(tool_btn(k, lang), f"pf:{k}", "success" if i % 2 == 0 else "primary") for k in row] for i, row in enumerate(TOOL_LAYOUT)])


@router.message(Command("asbob", "tools", "instrument"))
async def tools_cmd(m: Message, state: FSMContext):
    await state.clear()
    lang = L(m.from_user.id)
    await m.answer(TOOL_TX["menu"][lang].format(n=TOOL_FREE), reply_markup=tool_kb(lang))


@router.callback_query(F.data.startswith("pf:"))
async def tools_cb(c: CallbackQuery, state: FSMContext, bot: Bot):
    lang = L(c.from_user.id)
    act = c.data.split(":", 1)[1]
    await c.answer()
    if act == "order":
        await state.clear()
        await c.message.answer(tr(lang, "who_for"), reply_markup=audience_kb(lang))
        return
    await tool_open(c.message, c.from_user.id, state, bot, act)


TOOL_KEYS = lambda: {k for row in TOOL_LAYOUT for k in row}  # noqa: E731


async def tool_open(msg: Message, uid: int, state: FSMContext, bot: Bot, act: str):
    """🛠 Asbobni ishga tushirish — bot tugmasi, Mini App (cmd=tool) va t.me/...?start=tool_xx uchun umumiy."""
    lang = L(uid)
    if act == "tr":
        await msg.answer(TOOL_TX["to"][lang], reply_markup=ikb([[(v, f"pf:to:{k}", "primary") for k, v in list(TR_LANG.items())[:2]],
                                                               [(v, f"pf:to:{k}", "primary") for k, v in list(TR_LANG.items())[2:]]]))
        return
    job = act  # kon | ocr | mas | esse | ann | kitob | anketa | imp | to:xx | lat | qr | stt | rep
    base = job.split(":")[0]
    pre = _PRE_FILES.get(uid)
    if pre and (base in TOOL_JOBS or base in ("to", "lat", "xls")):  # fayl allaqachon bor — darhol ishlaymiz
        await state.clear()
        _PRE_FILES.pop(uid, None)
        if base == "xls":
            return await xls_run(msg, bot, pre[0], uid)
        if base == "lat":
            return await lat_run(msg, bot, files=list(pre))
        await tool_run(msg, bot, uid, job, files=list(pre))
        return
    await state.set_state(Extra.tool)
    await state.update_data(tool=job, hist=[])
    spec = TOOL_JOBS.get(base) or TOOL_SIMPLE.get(base)
    kb = ikb([[(REP_TX["end"].get(lang) or REP_TX["end"]["uz"], "rep:end", "danger")]]) if base == "rep" else None
    await msg.answer(_tt(spec["send"], lang) if spec else TOOL_TX["send"][lang], reply_markup=kb)


REP_TX = {"end": {"uz": "✅ Tugatish", "ru": "✅ Завершить", "en": "✅ Finish"},
          "bye": {"uz": "👍 Repetitor yakunlandi. Yana kerak bo'lsa — /asbob", "ru": "👍 Репетитор завершён. Снова — /asbob", "en": "👍 Tutor closed. Again — /asbob"}}
REP_SYS = ("Siz mehribon va aniq repetitorsiz (istalgan fan). Talabaga SODDA tilda, misollar bilan tushuntiring; kerak bo'lsa bosqichma-bosqich. "
           "Javob qisqa-lo'nda (odatda 120–250 so'z), oxirida tushunganini tekshirish uchun 1 ta kichik savol bering. "
           "Talaba qaysi tilda yozsa, o'sha tilda javob bering. Aniq bilmagan narsani uydirmang. Tayyor uy vazifasini shunchaki ko'chirtirib bermang — "
           "yechimni tushuntirib bering. Formatlashda faqat oddiy matn ishlating (markdown belgilarsiz).")


@router.callback_query(F.data == "rep:end")
async def rep_end(c: CallbackQuery, state: FSMContext):
    await state.clear()
    await c.answer()
    await c.message.answer(_tt(REP_TX["bye"], L(c.from_user.id)))


@router.message(Extra.tool, F.text | F.photo | F.document)
async def tools_got(m: Message, state: FSMContext, bot: Bot):
    if m.text and m.text.startswith("/"):
        await state.clear()
        return
    d = await state.get_data()
    job = d.get("tool", "imp")
    base = job.split(":")[0]
    lang = L(m.from_user.id)
    f = None
    if m.photo:
        f = {"type": "photo", "id": m.photo[-1].file_id}
    elif m.document:
        f = {"type": "doc", "id": m.document.file_id, "name": (m.document.file_name or "")[:60],
             "img": 1 if (m.document.mime_type or "").startswith("image/") else 0}
    if base == "rep":  # 🧑‍🏫 suhbat davom etadi
        return await rep_turn(m, state, bot, d, f)
    if base == "stt":
        if m.text:
            return await m.answer(_tt(TOOL_SIMPLE["stt"]["send"], lang))
        await state.clear()
        if f and f.get("name", "").lower().endswith((".mp3", ".m4a", ".ogg", ".wav", ".opus", ".aac")):
            return await stt_run(m, bot, f["id"])
        return await m.answer(_tt(TOOL_SIMPLE["stt"]["send"], lang))
    if base == "pdf":  # 📎 fayllar yig'iladi
        if not f:
            return await m.answer(_tt(TOOL_SIMPLE["pdf"]["send"], lang))
        async with _FILE_LOCKS.setdefault(m.from_user.id, asyncio.Lock()):
            fl = (await state.get_data()).get("pfiles", []) + [f]
            await state.update_data(pfiles=fl[-20:])
        if m.media_group_id and m.media_group_id in _ALBUM_ACK:
            return
        if m.media_group_id:
            _ALBUM_ACK.add(m.media_group_id)
            await asyncio.sleep(1.2)
            fl = (await state.get_data()).get("pfiles", [])
        return await m.answer(PDF_TX["got"].get(lang, PDF_TX["got"]["uz"]).format(n=len(fl)), reply_markup=ikb([
            [(PDF_TX["merge"].get(lang, PDF_TX["merge"]["uz"]), "pdfx:merge", "success"),
             (PDF_TX["comp"].get(lang, PDF_TX["comp"]["uz"]), "pdfx:comp", "primary")]]))
    await state.clear()
    if base == "bg":
        if not f or not (f["type"] == "photo" or f.get("img")):
            return await m.answer(_tt(TOOL_SIMPLE["bg"]["send"], lang))
        return await bg_run(m, bot, f)
    if base in ("kros", "mind"):
        return await gen_run(m, bot, base, text=m.text or m.caption or "", files=[f] if f else None)
    if base == "sch":
        return await sch_parse(m, bot, text=m.text or "", f=f)
    if base == "xls":
        if not f or not (f.get("name") or "").lower().endswith((".xlsx", ".csv")):
            return await m.answer(_tt(TOOL_SIMPLE["xls"]["send"], lang))
        return await xls_run(m, bot, f, m.from_user.id)
    if base == "tts":
        txt = m.text or ""
        if f and (f.get("name") or "").lower().endswith((".docx", ".pdf", ".txt", ".pptx")):
            txt, _ = await tool_source(bot, [f])
        return await tts_send(m, txt)
    if base == "qr":
        return await qr_run(m, m.text or (m.caption or ""))
    if base == "lat":
        return await lat_run(m, bot, text=m.text or "", files=[f] if f else None)
    if m.text:
        return await tool_run(m, bot, m.from_user.id, job, text=m.text)
    await tool_run(m, bot, m.from_user.id, job, files=[f])


# ------------------------------------------------------------------ 🧑‍🏫 repetitor · 🎙 ovozni matnga · 🔳 QR · 🔤 kirill↔lotin
async def tool_ai_msgs(system: str, messages: list, max_tokens: int = 1500) -> str:
    if not AG.API_KEY:
        return ""
    import aiohttp
    body = {"model": AGENT_MODEL, "max_tokens": max_tokens, "system": system, "messages": messages}
    headers = {"x-api-key": AG.API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s_:
            async with s_.post(AG.API_URL, json=body, headers=headers) as r:
                data = await r.json(content_type=None)
                if r.status != 200:
                    logging.warning("tool_ai_msgs %s: %s", r.status, str(data)[:300])
                    return ""
                return "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text").strip()
    except Exception as e:
        logging.warning("tool_ai_msgs: %s", e)
        return ""


def tool_quota(uid: int):
    key = f"tool_{uid}_{local_now():%Y-%m-%d}"
    used = int(get_setting(key) or 0)
    lim = TOOL_FREE * (4 if active_sub(uid) else 1)
    return key, used, lim


async def rep_turn(m: Message, state: FSMContext, bot: Bot, d: dict, f):
    uid = m.from_user.id
    lang = L(uid)
    key, used, lim = tool_quota(uid)
    if not is_admin(uid) and used >= lim * 3:  # repetitor: savollar soni limitning 3 baravari
        await state.clear()
        return await m.answer(TOOL_TX["limit"][lang].format(n=lim * 3))
    blocks = []
    if f:
        _, blocks = await tool_source(bot, [f])
    q = (m.text or m.caption or "").strip()[:3000] or "Rasmdagi savolni tushuntirib bering."
    hist = d.get("hist", [])[-8:]
    msgs = [{"role": h["r"], "content": h["t"]} for h in hist] + [{"role": "user", "content": blocks + [{"type": "text", "text": q}]}]
    await bot.send_chat_action(m.chat.id, "typing")
    out = await tool_ai_msgs(REP_SYS, msgs)
    if not out:
        return await m.answer(XT_TX["fail"][lang])
    set_setting(key, str(used + 1))
    hist += [{"r": "user", "t": q}, {"r": "assistant", "t": out[:3000]}]
    await state.update_data(hist=hist[-8:])
    for i in range(0, len(out), 3800):
        await m.answer(html.escape(out[i:i + 3800]),
                       reply_markup=ikb([[(REP_TX["end"].get(lang) or REP_TX["end"]["uz"], "rep:end", "danger")]]) if i + 3800 >= len(out) else None)


PDF_TX = {
    "got": {"uz": "📎 Qabul qilindi: {n} ta fayl. Yana yuborishingiz yoki tanlashingiz mumkin 👇", "ru": "📎 Получено файлов: {n}. Можно добавить ещё или выбрать 👇",
            "en": "📎 Received {n} file(s). Add more or choose 👇"},
    "merge": {"uz": "📎 Birlashtirish", "ru": "📎 Объединить", "en": "📎 Merge"},
    "comp": {"uz": "🗜 Siqish", "ru": "🗜 Сжать", "en": "🗜 Compress"},
    "done": {"uz": "✅ Tayyor — {a} → {b}", "ru": "✅ Готово — {a} → {b}", "en": "✅ Done — {a} → {b}"},
    "same": {"uz": "ℹ️ Bu PDF allaqachon ixcham — kichraytirib bo'lmadi.", "ru": "ℹ️ PDF уже компактный — сжать не удалось.", "en": "ℹ️ Already compact."},
}


def _mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB" if n >= 1048576 else f"{max(1, n // 1024)} KB"


@router.callback_query(F.data.startswith("pdfx:"))
async def pdf_do(c: CallbackQuery, state: FSMContext, bot: Bot):
    act = c.data.split(":")[1]
    lang = L(c.from_user.id)
    fl = (await state.get_data()).get("pfiles", [])
    if not fl:
        return await c.answer("📎", show_alert=False)
    await c.answer("⏳")
    await state.clear()
    note = await c.message.answer(TOOL_TX["wait"][lang])
    try:
        files = []
        for f in fl:
            buf = io.BytesIO(); await bot.download(f["id"], destination=buf)
            files.append((buf.getvalue(), f.get("name") or "rasm.jpg"))
        if act == "merge":
            out = await asyncio.to_thread(T2.pdf_merge, files)
            fn, cap = "birlashtirilgan.pdf", PDF_TX["done"].get(lang, PDF_TX["done"]["uz"]).format(a=f"{len(files)} ta fayl", b=_mb(len(out)))
        else:
            src = await asyncio.to_thread(T2.pdf_merge, files) if len(files) > 1 or not files[0][1].lower().endswith(".pdf") else files[0][0]
            out = await asyncio.to_thread(T2.pdf_compress, src)
            if len(out) >= len(src):
                await note.edit_text(PDF_TX["same"].get(lang, PDF_TX["same"]["uz"]))
                return
            base = os.path.splitext(files[0][1])[0] if len(files) == 1 else "fayl"
            fn, cap = f"{base}_siqilgan.pdf", PDF_TX["done"].get(lang, PDF_TX["done"]["uz"]).format(a=_mb(len(src)), b=_mb(len(out)))
        await c.message.answer_document(BufferedInputFile(out, fn), caption=cap)
        await note.delete()
    except Exception as e:
        logging.warning("pdf: %s", e)
        await note.edit_text(XT_TX["fail"][lang])


async def bg_run(m: Message, bot: Bot, f: dict):
    lang = L(m.from_user.id)
    note = await m.answer(TOOL_TX["wait"][lang])
    try:
        buf = io.BytesIO(); await bot.download(f["id"], destination=buf)
        png = await asyncio.to_thread(T2.remove_bg, buf.getvalue())
        white = await asyncio.to_thread(T2.remove_bg, buf.getvalue(), True)
        await m.answer_document(BufferedInputFile(png, "fonsiz.png"),
                                caption={"uz": "🖼 Shaffof fon (PNG) — slayd va portfolioga", "ru": "🖼 Прозрачный фон (PNG)", "en": "🖼 Transparent PNG"}.get(lang, "🖼"))
        await m.answer_document(BufferedInputFile(white, "oq_fon.png"),
                                caption={"uz": "⬜ Oq fonli variant", "ru": "⬜ На белом фоне", "en": "⬜ White background"}.get(lang, "⬜"))
        await note.delete()
    except Exception as e:
        logging.warning("bg: %s", e)
        await note.edit_text(XT_TX["fail"][lang])


GEN_SYS = {
    "kros": ("Siz o'qituvchilar uchun krossvord tuzuvchisiz. Mavzu (yoki berilgan matn/rasm) bo'yicha 14 ta muhim atama va ularga aniq, qisqa savol tuzing. "
             "So'zlar BITTA so'zdan iborat bo'lsin (bo'shliq va chiziqchasiz), 3–12 harf, savol tilida; o'zbekcha bo'lsa lotinda, tutuq belgisiz yozing (masalan OZBEKISTON). "
             "Savol javobni o'z ichiga olmasin. Faqat JSON qaytaring: {\"title\": \"mavzu\", \"words\": [{\"w\": \"SO'Z\", \"q\": \"savol\"}]}"),
    "mind": ("Siz aqliy xarita (mind-map) tuzuvchisiz. Mavzu yoki berilgan matn bo'yicha: markaz — mavzu nomi (qisqa), 5–7 ta asosiy tarmoq, har birida 2–4 ta "
             "qisqa band (2–5 so'z). Mavzu tilida yozing. Faqat JSON qaytaring: {\"center\": \"...\", \"branches\": [{\"name\": \"...\", \"children\": [\"...\"]}]}"),
}


async def gen_run(m: Message, bot: Bot, kind: str, text: str = "", files: list | None = None):
    uid = m.from_user.id
    lang = L(uid)
    key, used, lim = tool_quota(uid)
    if not is_admin(uid) and used >= lim:
        return await m.answer(TOOL_TX["limit"][lang].format(n=lim))
    note = await m.answer(TOOL_TX["wait"][lang])
    blocks = []
    if files:
        text2, blocks = await tool_source(bot, files)
        text = (text + "\n" + text2).strip()
    if not text and not blocks:
        return await note.edit_text(TOOL_TX["empty"][lang])
    raw = await tool_ai(GEN_SYS[kind], blocks + [{"type": "text", "text": text[:15000] or "Rasmdagi mavzu."}], max_tokens=3000)
    js = AG.parse_json(raw) if raw else None
    try:
        if kind == "kros":
            pairs = [(x.get("w", ""), x.get("q", "")) for x in (js or {}).get("words", [])]
            grid, placed = await asyncio.to_thread(T2.crossword_layout, pairs)
            if len(placed) < 5:
                raise ValueError("kam so'z")
            title = (js.get("title") or text[:40] or "Krossvord").strip()
            docx_ = await asyncio.to_thread(T2.crossword_docx, title, grid, placed)
            png = await asyncio.to_thread(T2.crossword_png, grid, placed)
            set_setting(key, str(used + 1))
            await note.delete()
            await m.answer_photo(BufferedInputFile(png, "krossvord.png"),
                                 caption={"uz": f"🧩 <b>Krossvord: {html.escape(title)}</b> — {len(placed)} ta so'z",
                                          "ru": f"🧩 <b>Кроссворд: {html.escape(title)}</b> — {len(placed)} слов"}.get(lang, f"🧩 {html.escape(title)}"))
            await m.answer_document(BufferedInputFile(docx_, "krossvord.docx"),
                                    caption={"uz": "📄 Chop etish uchun Word: savollar + javoblar alohida sahifada",
                                             "ru": "📄 Word для печати: вопросы + ответы на отдельной странице"}.get(lang, "📄"),
                                    reply_markup=fmt_kb("krossvord.docx", lang))
        else:
            if not js or not js.get("branches"):
                raise ValueError("bo'sh")
            png = await asyncio.to_thread(T2.mindmap_png, js)
            set_setting(key, str(used + 1))
            await note.delete()
            await m.answer_document(BufferedInputFile(png, "aqliy_xarita.png"),
                                    caption={"uz": f"🧠 <b>Aqliy xarita: {html.escape(js.get('center', ''))}</b>",
                                             "ru": f"🧠 <b>Ментальная карта: {html.escape(js.get('center', ''))}</b>"}.get(lang, "🧠"))
    except Exception as e:
        logging.warning("gen %s: %s", kind, e)
        await note.edit_text(XT_TX["fail"][lang])


VID_TX = {
    "b0": {"uz": "🎥 Video (MP4)", "ru": "🎥 Видео (MP4)", "en": "🎥 Video (MP4)"},
    "b1": {"uz": "🎙 Ovozli video", "ru": "🎙 Видео с озвучкой", "en": "🎙 Narrated video"},
    "listen": {"uz": "🔊 Ovozli tinglash", "ru": "🔊 Прослушать", "en": "🔊 Listen"},
    "wait": {"uz": "🎬 Video tayyorlanmoqda… 1–3 daqiqa", "ru": "🎬 Готовлю видео… 1–3 минуты", "en": "🎬 Making the video… 1–3 min"},
    "wait1": {"uz": "🎙 Har bir slayd uchun nutq yozilib, ovozga aylantirilmoqda… 2–4 daqiqa",
              "ru": "🎙 Пишу и озвучиваю текст для каждого слайда… 2–4 минуты", "en": "🎙 Writing and voicing each slide… 2–4 min"},
    "done0": {"uz": "🎥 <b>Taqdimot videosi</b> — har slayd 5 soniya. Telegram, Instagram yoki ekranda ko'rsatish uchun 👍",
              "ru": "🎥 <b>Видео презентации</b> — по 5 секунд на слайд 👍", "en": "🎥 <b>Presentation video</b> 👍"},
    "done1": {"uz": "🎙 <b>Ovozli taqdimot videosi</b> — har slaydni diktor tushuntiradi 🎧", "ru": "🎙 <b>Видео с озвучкой</b> — диктор объясняет каждый слайд 🎧",
              "en": "🎙 <b>Narrated video</b> 🎧"},
    "limit": {"uz": "⏳ Bugun video limiti tugadi ({n} ta) — ertaga yana 🙂", "ru": "⏳ Лимит видео на сегодня ({n}) исчерпан 🙂", "en": "⏳ Video limit reached ({n}) 🙂"},
    "audio": {"uz": "🔊 Ovozli variant — quloqchinda tinglab, yodlab oling 🎧", "ru": "🔊 Аудиоверсия — слушайте и запоминайте 🎧", "en": "🔊 Audio version 🎧"},
}
VID_DAY = int(os.getenv("VID_DAY", "3"))
NARR_SYS = ("Siz diktorsiz. Har bir slayd matni asosida o'sha slaydni tushuntiruvchi og'zaki nutq yozing: 2–4 gap (25–60 so'z), jonli va sodda, "
            "slayd matnini so'zma-so'z takrorlamang. 1-slaydda salomlashib mavzuni ayting, oxirgisida rahmat ayting. Taqdimot tilida yozing. "
            "Faqat JSON qaytaring: {\"slides\": [\"1-slayd nutqi\", \"2-slayd nutqi\", ...]} — slaydlar soni aynan berilgancha.")


@router.callback_query(F.data.startswith("vid:"))
async def vid_cb(c: CallbackQuery, bot: Bot):
    voiced = c.data.endswith(":1")
    doc = c.message.document if c.message else None
    uid = c.from_user.id
    lang = L(uid)
    if not doc:
        return await c.answer()
    ck = f"vidf_{doc.file_unique_id}_{int(voiced)}"
    if get_setting(ck):
        await c.answer()
        return await bot.send_video(uid, get_setting(ck), caption=_tt(VID_TX["done1" if voiced else "done0"], lang))
    dk = f"vid_{uid}_{local_now():%Y-%m-%d}"
    n = int(get_setting(dk) or 0)
    if n >= VID_DAY and not is_admin(uid):
        return await c.answer(_tt(VID_TX["limit"], lang).format(n=VID_DAY), show_alert=True)
    await c.answer("⏳")
    note = await c.message.answer(_tt(VID_TX["wait1" if voiced else "wait"], lang))
    try:
        f = await bot.get_file(doc.file_id)
        data = (await bot.download_file(f.file_path)).read()
        pdf = await CV.to_pdf(data, doc.file_name or "a.pptx")
        pages = await asyncio.to_thread(CV._pdf_pages, pdf, 110)
        if not pages:
            raise RuntimeError("sahifa yo'q")
        pages = pages[:30]
        audio = None
        if voiced:
            from pptx import Presentation
            prs = Presentation(io.BytesIO(data))
            st = []
            for i, sl in enumerate(prs.slides, 1):
                t = " | ".join(sh.text_frame.text.strip()[:400] for sh in sl.shapes if sh.has_text_frame and sh.text_frame.text.strip())
                st.append(f"{i}-slayd: {t[:900]}")
            raw = await tool_ai(NARR_SYS, [{"type": "text", "text": "\n".join(st[:len(pages)])}], max_tokens=6000)
            sp = (AG.parse_json(raw) or {}).get("slides") or []
            if not sp:
                raise RuntimeError("nutq yo'q")
            lg = T2.guess_lang(" ".join(sp[:3]))
            audio = []
            for t in sp[:len(pages)]:
                try:
                    audio.append(await T2.tts(t, lg))
                except Exception as e:
                    logging.info("tts slayd: %s", e)
                    audio.append(None)
            if not any(audio):
                raise RuntimeError("ovoz yo'q")
        mp4 = await asyncio.to_thread(T2.slides_video, pages, 5.0, 1280, 720, audio)
        set_setting(dk, str(n + 1))
        base = os.path.splitext(doc.file_name or "taqdimot")[0]
        msg = await bot.send_video(uid, BufferedInputFile(mp4, f"{base}{'_ovozli' if voiced else ''}.mp4"),
                                   caption=_tt(VID_TX["done1" if voiced else "done0"], lang), width=1280, height=720, supports_streaming=True)
        if msg and msg.video:
            set_setting(ck, msg.video.file_id)
        await note.delete()
    except Exception as e:
        logging.warning("video: %s", e)
        try:
            await note.edit_text(XT_TX["fail"][lang])
        except Exception:
            pass


async def xls_run(m: Message, bot: Bot, f: dict, uid: int):
    lang = L(uid)
    key, used, lim = tool_quota(uid)
    if not is_admin(uid) and used >= lim:
        return await m.answer(TOOL_TX["limit"][lang].format(n=lim))
    note = await m.answer(TOOL_TX["wait"][lang])
    try:
        buf = io.BytesIO(); await bot.download(f["id"], destination=buf)
        tables = await asyncio.to_thread(T2.excel_tables, buf.getvalue(), f.get("name") or "a.xlsx")
        if not tables:
            return await note.edit_text({"uz": "😔 Jadvalda raqamli ustun topilmadi. Birinchi ustun — nomlar, keyingilari — sonlar bo'lsin.",
                                         "ru": "😔 Не нашёл числовых столбцов. Первый столбец — названия, дальше — числа.",
                                         "en": "😔 No numeric columns found."}.get(lang, "😔"))
        raw = await tool_ai("Siz ma'lumotlar tahlilchisisiz. Jadval(lar)ga qarab: taqdimot uchun qisqa sarlavha va 4–6 ta aniq kuzatuv/xulosa "
                            f"(raqamlar bilan, {UI_LANG_NAME.get(lang, 'o‘zbek')} tilida, har biri 1 gap). Faqat JSON: "
                            '{"title": "...", "insights": ["..."]}', [{"type": "text", "text": T2.excel_text(tables)}], max_tokens=1500)
        js = AG.parse_json(raw) if raw else None
        title = (js or {}).get("title") or os.path.splitext(f.get("name") or "Jadval")[0]
        deck = await asyncio.to_thread(T2.excel_deck, tables, title, (js or {}).get("insights"))
        set_setting(key, str(used + 1))
        fn = re.sub(r"[^\w\-]+", "_", title)[:40].strip("_") + ".pptx"
        await m.answer_document(BufferedInputFile(deck, fn), caption={"uz": "📊 <b>Grafikli taqdimot tayyor!</b> Diagrammalarni PowerPoint'da tahrirlash mumkin",
                                                                      "ru": "📊 <b>Презентация с диаграммами готова!</b> Диаграммы можно редактировать в PowerPoint",
                                                                      "en": "📊 <b>Chart deck ready!</b>"}.get(lang, "📊"), reply_markup=fmt_kb(fn, lang))
        await note.delete()
    except Exception as e:
        logging.warning("xls: %s", e)
        await note.edit_text(XT_TX["fail"][lang])


async def tts_send(m: Message, text: str):
    lang = L(m.from_user.id)
    text = (text or "").strip()
    if len(text) < 3:
        return await m.answer(_tt(TOOL_SIMPLE["tts"]["send"], lang))
    note = await m.answer(TOOL_TX["wait"][lang])
    try:
        mp3 = await T2.tts(text[:6000])
        await m.answer_audio(BufferedInputFile(mp3, "ovoz.mp3"), caption=_tt(VID_TX["audio"], lang), title="Birzumda", performer="Tayyorla")
        await note.delete()
    except Exception as e:
        logging.warning("tts: %s", e)
        await note.edit_text(XT_TX["fail"][lang])


@router.callback_query(F.data.startswith("ttsd:"))
async def tts_def(c: CallbackQuery):
    oid = int(c.data.split(":")[1])
    o = get_order(oid)
    if not o or (o["user_id"] != c.from_user.id and not is_admin(c.from_user.id)):
        return await c.answer()
    await c.answer("🔊")
    fid = get_setting(f"ttsf_{oid}")
    if fid:
        return await c.message.answer_audio(fid, caption=_tt(VID_TX["audio"], L(c.from_user.id)))
    txt = get_setting(f"xt_speech_{oid}") or ""
    lang = L(c.from_user.id)
    note = await c.message.answer(TOOL_TX["wait"][lang])
    try:
        mp3 = await T2.tts(txt)
        msg = await c.message.answer_audio(BufferedInputFile(mp3, f"himoya_{oid}.mp3"), caption=_tt(VID_TX["audio"], lang), title=(o["topic"] or "")[:60],
                                           performer="Birzumda Tayyorla")
        if msg and msg.audio:
            set_setting(f"ttsf_{oid}", msg.audio.file_id)
        await note.delete()
    except Exception as e:
        logging.warning("tts def: %s", e)
        await note.edit_text(XT_TX["fail"][lang])


async def stt_run(m: Message, bot: Bot, file_id: str):
    lang = L(m.from_user.id)
    tx = lambda k: VOICE_TX[k].get(lang) or VOICE_TX[k]["uz"]
    if not GROQ_KEY:
        return await m.answer(tx("off"))
    note = await m.answer(tx("wait"))
    try:
        text = await transcribe(bot, file_id)
    except Exception as e:
        logging.warning("stt: %s", e)
        text = ""
    try:
        await note.delete()
    except Exception:
        pass
    if not text:
        return await m.answer(tx("fail"))
    head = {"uz": "🎙 <b>Matn</b>", "ru": "🎙 <b>Текст</b>", "en": "🎙 <b>Transcript</b>"}.get(lang, "🎙 <b>Matn</b>")
    _PRE_FILES[m.from_user.id] = [{"type": "txt", "id": "", "text": text}]
    kb = ikb([[(tool_btn("kon", lang), "pf:kon", "success"), (tool_btn("imp", lang), "pf:imp", "primary")]])
    if len(text) <= 3500:
        await m.answer(f"{head}\n\n{html.escape(text)}", reply_markup=kb)
    else:
        await m.answer_document(BufferedInputFile(await asyncio.to_thread(konspekt_docx, text), "ovozdan_matn.docx"), caption=head, reply_markup=kb)


async def qr_run(m: Message, data: str):
    data = (data or "").strip()
    lang = L(m.from_user.id)
    if not data:
        return await m.answer(_tt(TOOL_SIMPLE["qr"]["send"], lang))
    import qrcode
    from PIL import Image as _Im, ImageDraw as _Dr
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_M, box_size=18, border=3)
    q.add_data(data[:1500]); q.make(fit=True)
    img = q.make_image(fill_color=(30, 30, 70), back_color="white").convert("RGB")
    buf = io.BytesIO(); img.save(buf, "PNG")
    cap = {"uz": "🔳 QR kod tayyor — chop etish yoki slaydga qo'yish mumkin", "ru": "🔳 QR-код готов — можно печатать или вставить в слайд",
           "en": "🔳 QR code ready"}.get(lang, "🔳 QR kod")
    await m.answer_document(BufferedInputFile(buf.getvalue(), "qr_kod.png"), caption=cap)


_CY2LA = {"ё": "yo", "ю": "yu", "я": "ya", "ш": "sh", "ч": "ch", "ц": "ts", "щ": "sh", "ў": "o‘", "ғ": "g‘", "қ": "q", "ҳ": "h",
          "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ж": "j", "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m",
          "н": "n", "о": "o", "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "x", "ы": "i", "э": "e", "ъ": "’", "ь": ""}


def cyr2lat(t: str) -> str:
    out = []
    for i, ch in enumerate(t):
        lo = ch.lower()
        if lo == "е":  # so'z boshida va unlidan keyin — ye
            prev = t[i - 1].lower() if i else " "
            r = "ye" if (not prev.isalpha() or prev in "аеёиоуўэюяъь") else "e"
        elif lo in _CY2LA:
            r = _CY2LA[lo]
        else:
            out.append(ch); continue
        if ch != lo and r:
            nxt = t[i + 1] if i + 1 < len(t) else ""
            r = r.upper() if (nxt and nxt.isupper()) else r[0].upper() + r[1:]
        out.append(r)
    return "".join(out)


_LA2CY = [("o‘", "ў"), ("o'", "ў"), ("o`", "ў"), ("oʻ", "ў"), ("g‘", "ғ"), ("g'", "ғ"), ("g`", "ғ"), ("gʻ", "ғ"), ("sh", "ш"), ("ch", "ч"),
          ("yo", "ё"), ("yu", "ю"), ("ya", "я"), ("ye", "е"), ("ng", "нг"), ("a", "а"), ("b", "б"), ("d", "д"), ("e", "е"), ("f", "ф"), ("g", "г"),
          ("h", "ҳ"), ("i", "и"), ("j", "ж"), ("k", "к"), ("l", "л"), ("m", "м"), ("n", "н"), ("o", "о"), ("p", "п"), ("q", "қ"), ("r", "р"),
          ("s", "с"), ("t", "т"), ("u", "у"), ("v", "в"), ("x", "х"), ("y", "й"), ("z", "з"), ("’", "ъ"), ("'", "ъ"), ("ʼ", "ъ")]


def lat2cyr(t: str) -> str:
    out, i, low = [], 0, t.lower()
    while i < len(t):
        for la, cy in _LA2CY:
            if low.startswith(la, i):
                seg = t[i:i + len(la)]
                if la == "e" and (i == 0 or not t[i - 1].isalpha()):
                    cy = "э"
                out.append(cy.upper() if seg[:1].isupper() and (len(seg) == 1 or seg[1:].isupper() or seg.isupper()) else
                           (cy[0].upper() + cy[1:] if seg[:1].isupper() else cy))
                i += len(la)
                break
        else:
            out.append(t[i]); i += 1
    return "".join(out)


def lat_convert(t: str) -> str:
    cy = sum(1 for ch in t if "а" <= ch.lower() <= "я" or ch.lower() in "ёўғқҳ")
    la = sum(1 for ch in t if "a" <= ch.lower() <= "z")
    return cyr2lat(t) if cy >= la else lat2cyr(t)


async def lat_run(m: Message, bot: Bot, text: str = "", files: list | None = None):
    lang = L(m.from_user.id)
    f = (files or [None])[0]
    if f and (f.get("name") or "").lower().endswith(".docx"):
        from docx import Document
        buf = io.BytesIO(); await bot.download(f["id"], destination=buf)
        d = Document(io.BytesIO(buf.getvalue()))
        sample = " ".join(p.text for p in d.paragraphs[:60])
        fn = cyr2lat if sum(1 for ch in sample if "а" <= ch.lower() <= "я") >= sum(1 for ch in sample if "a" <= ch.lower() <= "z") else lat2cyr
        for el in d.element.body.iter():
            if el.tag.endswith("}t") and el.text:
                el.text = fn(el.text)
        out = io.BytesIO(); d.save(out)
        return await m.answer_document(BufferedInputFile(out.getvalue(), "ogirilgan_" + (f.get("name") or "fayl.docx")), caption="🔤 ✅")
    if f and f.get("type") == "txt":
        text = f.get("text", "")
    if not text:
        return await m.answer(_tt(TOOL_SIMPLE["lat"]["send"], lang))
    res = lat_convert(text)
    if len(res) <= 3800:
        return await m.answer(html.escape(res))
    await m.answer_document(BufferedInputFile(res.encode("utf-8"), "matn.txt"), caption="🔤 ✅")


async def tool_ai(system: str, content, max_tokens: int = 6000) -> str:
    """Asboblar uchun Claude (arzon model) — matn yoki rasm bloklari."""
    if not AG.API_KEY:
        return ""
    import aiohttp
    body = {"model": AGENT_MODEL, "max_tokens": max_tokens, "system": system, "messages": [{"role": "user", "content": content}]}
    headers = {"x-api-key": AG.API_KEY, "anthropic-version": "2023-06-01", "content-type": "application/json"}
    try:
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=120)) as s_:
            async with s_.post(AG.API_URL, json=body, headers=headers) as r:
                data = await r.json(content_type=None)
                if r.status != 200:
                    logging.warning("tool_ai %s: %s", r.status, str(data)[:300])
                    return ""
                return "".join(x.get("text", "") for x in data.get("content", []) if x.get("type") == "text").strip()
    except Exception as e:
        logging.warning("tool_ai: %s", e)
        return ""


async def tool_source(bot: Bot, files: list) -> tuple:
    """Fayllardan: (matn, rasm bloklari)."""
    import base64
    texts, blocks = [], []
    for f in files[:6]:
        if f["type"] == "txt":
            texts.append(f.get("text", ""))
            continue
        try:
            buf = io.BytesIO()
            await bot.download(f["id"], destination=buf)
            data = buf.getvalue()
            name = (f.get("name") or "").lower()
            if f["type"] == "photo" or f.get("img"):
                from PIL import Image as _Im
                im = _Im.open(io.BytesIO(data)).convert("RGB"); im.thumbnail((1600, 1600))
                out = io.BytesIO(); im.save(out, "JPEG", quality=85)
                blocks.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg",
                                                            "data": base64.b64encode(out.getvalue()).decode()}})
            elif name.endswith(".pdf"):
                texts.append("\n".join(AG.pdf_pages(data)))
            elif name.endswith(".docx"):
                texts.append("\n".join(p.text for p in AG.DocxDocument(io.BytesIO(data)).paragraphs if p.text.strip()))
            elif name.endswith(".pptx"):
                texts.append(AG.pptx_text(data))
            elif name.endswith(".txt"):
                texts.append(data.decode("utf-8", "ignore"))
        except Exception as e:
            logging.warning("asbob fayli: %s", e)
    return "\n\n".join(texts)[:20000], blocks


UI_LANG_NAME = {"uz": "o‘zbek", "ru": "rus", "en": "ingliz", "ky": "qirg‘iz", "kk": "qozoq", "tg": "tojik"}


def _tt(d: dict, lang: str) -> str:
    return d.get(lang) or d.get("uz")


# AI asboblar: tizim ko'rsatmasi, natija ko'rinishi, matnlar
TOOL_JOBS = {
    "kon": dict(mode="docx", file="konspekt.docx",
                btn={"uz": "📖 Konspekt", "ru": "📖 Конспект", "en": "📖 Notes"},
                send={"uz": "📖 Darslik/ma'ruza rasmini, PDF yoki Word faylni (yoki matnni) yuboring 👇",
                      "ru": "📖 Пришлите фото учебника/лекции, PDF, Word или текст 👇", "en": "📖 Send a textbook photo, PDF, Word or text 👇"},
                done={"uz": "📖 <b>Konspekt tayyor!</b> Asosiy fikrlar, atamalar va o'zini tekshirish savollari 💪",
                      "ru": "📖 <b>Конспект готов!</b> Главные мысли, термины и вопросы для самопроверки 💪",
                      "en": "📖 <b>Notes ready!</b> Key ideas, terms and self-check questions 💪"},
                sys=("Siz talabalarga konspekt tuzib beruvchi tajribali o'qituvchisiz. Berilgan matn yoki rasmdagi (darslik, ma'ruza) "
                     "mazmun asosida ASL TILDA aniq, tartibli konspekt tuzing. Format qat'iy:\n# Mavzu nomi\n## Bo'lim nomi\n- asosiy fikr (qisqa, 1–2 gap)\n"
                     "Oxirida: «## Asosiy atamalar» (- atama — ta'rifi) va «## O'zini tekshirish savollari» (5 ta, - bilan). "
                     "Faqat manbadagi ma'lumot, yangi fakt qo'shmang, suvsiz yozing. Faqat konspektni qaytaring.")),
    "ocr": dict(mode="docx", file="rasmdan_matn.docx",
                btn={"uz": "📸 Rasmdan matn", "ru": "📸 Текст с фото", "en": "📸 Photo to text"},
                send={"uz": "📸 Kitob, daftar yoki hujjat rasmini yuboring (bir nechta bo'lsa — albom qilib) 👇",
                      "ru": "📸 Пришлите фото книги, тетради или документа (можно альбомом) 👇", "en": "📸 Send photos of pages 👇"},
                done={"uz": "📸 <b>Rasmdagi matn</b> — tahrirlanadigan Word fayl ✅", "ru": "📸 <b>Текст с фото</b> — редактируемый Word ✅",
                      "en": "📸 <b>Text from photo</b> — editable Word ✅"},
                sys=("Siz aniq OCR mutaxassisisiz. Rasm(lar)dagi matnni ASL TILDA, so'zma-so'z va xatosiz ko'chiring; qo'shimcha, izoh yoki tarjima qo'shmang. "
                     "Tuzilmani saqlang: sarlavhalar «# », kichik sarlavhalar «## », ro'yxat bandlari «- » bilan, oddiy xatboshilar oddiy qator. "
                     "O'qib bo'lmaydigan joyni [...] deb belgilang. Faqat matnni qaytaring.")),
    "mas": dict(mode="text", file="masala_yechimi.docx",
                btn={"uz": "🧮 Masala yechish", "ru": "🧮 Решить задачу", "en": "🧮 Solve a problem"},
                send={"uz": "🧮 Masala rasmini yoki shartini yozib yuboring 👇", "ru": "🧮 Пришлите фото задачи или её условие 👇",
                      "en": "🧮 Send a photo or the text of the problem 👇"},
                done={"uz": "🧮 <b>Yechim</b> — bosqichma-bosqich", "ru": "🧮 <b>Решение</b> — по шагам", "en": "🧮 <b>Solution</b> — step by step"},
                sys=("Siz sabrli va aniq o'qituvchisiz (matematika, fizika, kimyo, iqtisod va boshqalar). Masalani bosqichma-bosqich yeching va o'rgating: "
                     "«Berilgan», «Topish kerak», «Yechim» (1., 2., 3. — har qadamda nima uchun shunday qilinishi qisqa tushuntiriladi), «Javob». "
                     "Formulalarni oddiy matnda yozing (x², √, ·, /). Hisob-kitobni ikki marta tekshiring. Masala noaniq bo'lsa — taxminni aytib yeching. "
                     "Oxirida 1 gapda: shunga o'xshash masalani qanday yechish kerakligi.")),
    "esse": dict(mode="docx", file="esse_tekshiruvi.docx",
                 btn={"uz": "🇬🇧 Esse/IELTS tekshiruvi", "ru": "🇬🇧 Проверка эссе/IELTS", "en": "🇬🇧 Essay/IELTS check"},
                 send={"uz": "🇬🇧 Esse yoki IELTS Writing matnini yuboring (savol/topshiriqni ham birinchi qatorga yozsangiz yaxshi) 👇",
                       "ru": "🇬🇧 Пришлите эссе или IELTS Writing (задание — первой строкой, если есть) 👇",
                       "en": "🇬🇧 Send your essay or IELTS Writing (put the task on the first line if you have it) 👇"},
                 done={"uz": "🇬🇧 <b>Esse tekshiruvi</b> — baho, xatolar va tuzatilgan variant", "ru": "🇬🇧 <b>Проверка эссе</b> — оценка, ошибки и исправленный вариант",
                       "en": "🇬🇧 <b>Essay review</b> — score, errors and corrected version"},
                 sys=("Siz tajribali IELTS examiner va yozma ish tekshiruvchisisiz. Agar matn inglizcha esse/IELTS Writing bo'lsa: Task Response/Achievement, "
                      "Coherence and Cohesion, Lexical Resource, Grammatical Range and Accuracy bo'yicha band (0–9, 0.5 qadam) va umumiy TAXMINIY band bering. "
                      "Boshqa tildagi insho bo'lsa: 100 ballik taxminiy baho va mezonlar. So'ng: «## Kuchli tomonlar», «## Asosiy xatolar» "
                      "(5–12 ta, «- xato → to'g'ri — qisqa sabab»), «## Bahoni oshirish uchun maslahatlar», «## Tuzatilgan variant» (to'liq matn, asl tilda, "
                      "muallif fikrini saqlab). Sarlavhalar «# » / «## » bilan. Bu rasmiy baho emasligini bir gapda ayting.")),
    "ann": dict(mode="docx", file="annotatsiya.docx",
                btn={"uz": "📰 Annotatsiya", "ru": "📰 Аннотация", "en": "📰 Abstract"},
                send={"uz": "📰 Maqola matnini, PDF yoki Word faylni yuboring 👇", "ru": "📰 Пришлите текст статьи, PDF или Word 👇",
                      "en": "📰 Send the article text, PDF or Word 👇"},
                done={"uz": "📰 <b>Annotatsiya</b> — o'zbek, rus, ingliz tillarida + kalit so'zlar", "ru": "📰 <b>Аннотация</b> — на узбекском, русском, английском + ключевые слова",
                      "en": "📰 <b>Abstract</b> — in Uzbek, Russian, English + keywords"},
                sys=("Siz ilmiy jurnal muharririsiz. Berilgan maqola asosida uch tilda annotatsiya yozing: «# Annotatsiya» (o'zbekcha, lotin), "
                     "«# Аннотация» (ruscha), «# Abstract» (inglizcha). Har biri 120–180 so'z: dolzarblik, maqsad, usul, asosiy natija, xulosa — "
                     "ilmiy uslubda, faqat maqoladagi ma'lumot. Har biridan keyin alohida qatorda: «Kalit so'zlar: ...», «Ключевые слова: ...», «Keywords: ...» (5–8 ta). "
                     "Agar matn kichik bo'lsa ham, mavjud ma'lumotdan yozing.")),
    "kitob": dict(mode="docx", file="kitob_xulosasi.docx",
                  btn={"uz": "📕 Kitob xulosasi", "ru": "📕 Краткое содержание книги", "en": "📕 Book summary"},
                  send={"uz": "📕 Kitob nomi va muallifini yozing yoki PDF/Word faylini yuboring 👇", "ru": "📕 Напишите название и автора книги или пришлите PDF/Word 👇",
                        "en": "📕 Write the book title and author, or send a PDF/Word 👇"},
                  done={"uz": "📕 <b>Kitob xulosasi</b>", "ru": "📕 <b>Краткое содержание книги</b>", "en": "📕 <b>Book summary</b>"},
                  sys=("Siz kitobxonlarga yordam beruvchi adabiyotshunossiz. Kitob haqida tartibli xulosa yozing: «# Kitob nomi — muallif», «## Qisqacha», "
                       "«## Asosiy g'oya va mavzular», «## Bo'limlar/syujet bo'yicha qisqa mazmun», «## Asosiy saboqlar» (5–7 ta, - bilan), "
                       "«## Kimga foydali», «## Muhokama uchun savollar» (5 ta). Hammasini O'Z SO'ZLARINGIZ bilan yozing, kitobdan katta parchalar ko'chirmang. "
                       "Agar kitobni aniq bilmasangiz yoki matn berilmagan bo'lsa — buni ochiq ayting va faqat ishonchli ma'lumotni yozing, uydirmang.")),
    "anketa": dict(mode="docx", file="anketa.docx",
                   btn={"uz": "📋 Anketa tuzish", "ru": "📋 Составить анкету", "en": "📋 Make a survey"},
                   send={"uz": "📋 So'rovnoma mavzusi va maqsadini yozing (kimlar uchun, nima bilmoqchisiz) 👇",
                         "ru": "📋 Напишите тему и цель опроса (для кого, что хотите узнать) 👇", "en": "📋 Write the survey topic and goal 👇"},
                   done={"uz": "📋 <b>Anketa tayyor</b> — Google Forms'ga ko'chirishga qulay", "ru": "📋 <b>Анкета готова</b> — удобно перенести в Google Forms",
                         "en": "📋 <b>Survey ready</b> — easy to copy into Google Forms"},
                   sys=("Siz sotsiolog va pedagogik tadqiqotchisiz. Mavzu bo'yicha 12–16 savollik professional so'rovnoma tuzing (so'rov tilida): "
                        "«# Anketa nomi», qisqa kirish (maqsad, anonimlik), «## 1-bo'lim: ...» kabi bo'limlar. Har savol: «- 1. Savol matni [tur]» va keyingi qatorlarda "
                        "variantlar «- a) ...». Turlar: bitta tanlov, bir nechta tanlov, shkala 1–5, ochiq javob. Yo'naltiruvchi (leading) savollar bo'lmasin. "
                        "Oxirida «## Natijalarni tahlil qilish bo'yicha maslahat» (3–4 band).")),
    "imp": dict(mode="text", file="tuzatilgan_matn.docx",
                btn={"uz": "✍️ Matnni yaxshilash", "ru": "✍️ Улучшить текст", "en": "✍️ Improve text"},
                send={"uz": "Matnni yuboring (yoki rasm / Word / PDF fayl) 👇", "ru": "Пришлите текст (или фото / Word / PDF) 👇", "en": "Send the text (or a photo / Word / PDF) 👇"},
                done={"uz": "✍️ <b>Yaxshilangan matn</b>", "ru": "✍️ <b>Улучшенный текст</b>", "en": "✍️ <b>Improved text</b>"},
                sys=("Siz tajribali muharrirsiz. Matnni o'sha tilda qoldirib: imlo va tinish xatolarini tuzating, gaplarni ravon va "
                     "ilmiy-uslubga mos qiling, ma'nosini o'zgartirmang va yangi fakt qo'shmang. Faqat tayyor matnni qaytaring, izohsiz. "
                     "Rasm berilsa — undagi matnni o'qib, tuzatilgan holda qaytaring.")),
}
# AI'siz asboblar (limitga kirmaydi) va maxsus asboblar
TOOL_SIMPLE = {
    "lat": dict(btn={"uz": "🔤 Kirill ↔ Lotin", "ru": "🔤 Кириллица ↔ латиница", "en": "🔤 Cyrillic ↔ Latin"},
                send={"uz": "🔤 Matn yoki Word faylni yuboring — kirill bo'lsa lotinga, lotin bo'lsa kirillga o'giraman 👇",
                      "ru": "🔤 Пришлите текст или Word — кириллицу переведу в латиницу и наоборот (узбекский) 👇",
                      "en": "🔤 Send Uzbek text or Word — Cyrillic ↔ Latin 👇"}),
    "qr": dict(btn={"uz": "🔳 QR kod", "ru": "🔳 QR-код", "en": "🔳 QR code"},
               send={"uz": "🔳 Havola yoki matnni yuboring — QR kod rasmini yasayman 👇", "ru": "🔳 Пришлите ссылку или текст — сделаю QR-код 👇",
                     "en": "🔳 Send a link or text — I'll make a QR code 👇"}),
    "stt": dict(btn={"uz": "🎙 Ovozni matnga", "ru": "🎙 Голос в текст", "en": "🎙 Voice to text"},
                send={"uz": "🎙 Ovozli xabar yoki ma'ruza yozuvini (audio fayl, 25 MB gacha) yuboring 👇",
                      "ru": "🎙 Пришлите голосовое или запись лекции (аудио, до 25 МБ) 👇", "en": "🎙 Send a voice message or lecture audio (up to 25 MB) 👇"}),
    "rep": dict(btn={"uz": "🧑‍🏫 AI repetitor", "ru": "🧑‍🏫 AI-репетитор", "en": "🧑‍🏫 AI tutor"},
                send={"uz": "🧑‍🏫 <b>AI repetitor</b> — istalgan fan bo'yicha savol bering, sodda qilib tushuntiraman. Rasm ham yuborsangiz bo'ladi.\n"
                            "Tugatish uchun «✅ Tugatish» ni bosing.",
                      "ru": "🧑‍🏫 <b>AI-репетитор</b> — задавайте вопросы по любому предмету, объясню просто. Можно присылать фото.\nЧтобы закончить — «✅ Завершить».",
                      "en": "🧑‍🏫 <b>AI tutor</b> — ask about any subject, I'll explain simply. Photos are welcome.\nTap «✅ Finish» to end."}),
}
TOOL_SIMPLE.update({
    "kros": dict(btn={"uz": "🧩 Krossvord", "ru": "🧩 Кроссворд", "en": "🧩 Crossword"},
                 send={"uz": "🧩 Krossvord mavzusini yozing (masalan: «Fotosintez, 7-sinf») yoki dars matni/rasmini yuboring 👇",
                       "ru": "🧩 Напишите тему кроссворда (например «Фотосинтез, 7 класс») или пришлите текст/фото урока 👇",
                       "en": "🧩 Write the crossword topic or send lesson text/photo 👇"}),
    "mind": dict(btn={"uz": "🧠 Aqliy xarita", "ru": "🧠 Ментальная карта", "en": "🧠 Mind map"},
                 send={"uz": "🧠 Mavzuni yozing yoki matn/rasm yuboring — aqliy xarita (mind-map) chizaman 👇",
                       "ru": "🧠 Напишите тему или пришлите текст/фото — нарисую ментальную карту 👇", "en": "🧠 Write a topic or send text/photo 👇"}),
    "pdf": dict(btn={"uz": "📎 PDF asboblari", "ru": "📎 PDF-инструменты", "en": "📎 PDF tools"},
                send={"uz": "📎 PDF fayllar yoki rasmlarni yuboring (bir nechta bo'lsa — ketma-ket). Keyin tugmani tanlaysiz:\n"
                            "📎 Birlashtirish — hammasi bitta PDF · 🗜 Siqish — hajmini kichraytirish",
                      "ru": "📎 Пришлите PDF или фото (можно несколько). Потом выберите:\n📎 Объединить — в один PDF · 🗜 Сжать — уменьшить размер",
                      "en": "📎 Send PDFs or photos, then choose: merge or compress"}),
    "bg": dict(btn={"uz": "🖼 Fonni olib tashlash", "ru": "🖼 Удалить фон", "en": "🖼 Remove background"},
               send={"uz": "🖼 Rasmni yuboring — fonini olib tashlayman (shaffof PNG + oq fonli variant) 👇",
                     "ru": "🖼 Пришлите фото — удалю фон (прозрачный PNG + на белом фоне) 👇", "en": "🖼 Send a photo — I'll remove the background 👇"}),
})
TOOL_SIMPLE["tts"] = dict(btn={"uz": "🔊 Matnni ovozga", "ru": "🔊 Текст в голос", "en": "🔊 Text to speech"},
                          send={"uz": "🔊 Matnni yuboring (yoki Word fayl) — o'qib beraman (o'zbek, rus, ingliz) 🎧",
                                "ru": "🔊 Пришлите текст (или Word) — озвучу (узбекский, русский, английский) 🎧",
                                "en": "🔊 Send text (or Word) — I'll read it aloud 🎧"})
TOOL_SIMPLE["xls"] = dict(btn={"uz": "📊 Excel'dan slayd", "ru": "📊 Слайды из Excel", "en": "📊 Slides from Excel"},
                          send={"uz": "📊 Excel (.xlsx) yoki CSV faylni yuboring — diagrammali taqdimot yasayman (grafiklarni PowerPoint'da tahrirlash mumkin) 👇",
                                "ru": "📊 Пришлите Excel (.xlsx) или CSV — сделаю презентацию с диаграммами (редактируемыми в PowerPoint) 👇",
                                "en": "📊 Send an Excel (.xlsx) or CSV — I'll make a deck with editable charts 👇"},
                          send2={"uz": "📊 Jadval qabul qilindi! Undan grafikli taqdimot yasaymi? 👇", "ru": "📊 Таблица получена! Сделать из неё презентацию с диаграммами? 👇",
                                 "en": "📊 Got the table! Make a chart deck from it? 👇"})
TOOL_LAYOUT = [["kon", "ocr"], ["mas", "rep"], ["esse", "ann"], ["kitob", "anketa"], ["kros", "mind"], ["imp", "tr"], ["lat", "qr"],
               ["pdf", "bg"], ["stt", "tts"], ["xls", "sch"]]
TOOL_SIMPLE["sch"] = dict(btn=SCH_TX["btn"], send=SCH_TX["send"])


def konspekt_docx(md: str) -> bytes:
    """«# / ## / -» belgili konspektni chiroyli Word faylga."""
    from docx import Document
    from docx.shared import Pt, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    d = Document()
    st = d.styles["Normal"]; st.font.name = "Times New Roman"; st.font.size = Pt(13)
    for line in md.splitlines():
        t = line.strip()
        if not t:
            continue
        clean = t.lstrip("#").strip().replace("**", "")
        if t.startswith("# "):
            p = d.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r = p.add_run(clean.upper()); r.bold = True; r.font.size = Pt(16); r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x8A)
        elif t.startswith("#"):
            p = d.add_paragraph(); r = p.add_run(clean); r.bold = True; r.font.size = Pt(14); r.font.color.rgb = RGBColor(0x1F, 0x3A, 0x8A)
            p.paragraph_format.space_before = Pt(10)
        elif t[:1] in "-•*":
            body = t[1:].strip().replace("**", "")
            p = d.add_paragraph(style="List Bullet")
            if " — " in body and len(body.split(" — ")[0]) < 50:
                a, b_ = body.split(" — ", 1); p.add_run(a).bold = True; p.add_run(" — " + b_)
            else:
                p.add_run(body)
        else:
            d.add_paragraph(clean)
    buf = io.BytesIO(); d.save(buf)
    return buf.getvalue()


async def tool_run(m: Message, bot: Bot, uid: int, job: str, text: str = "", files: list | None = None):
    lang = L(uid)
    day = local_now().strftime("%Y-%m-%d")
    key = f"tool_{uid}_{day}"
    used = int(get_setting(key) or 0)
    lim = TOOL_FREE * (4 if active_sub(uid) else 1)
    if not is_admin(uid) and used >= lim:
        await m.answer(TOOL_TX["limit"][lang].format(n=lim))
        return
    note = await m.answer(TOOL_TX["wait"][lang])
    blocks = []
    if files:
        text, blocks = await tool_source(bot, files)
    text = (text or "").strip()[:20000]
    if not text and not blocks:
        await note.edit_text(TOOL_TX["empty"][lang])
        return
    spec = TOOL_JOBS.get(job.split(":")[0])
    if job.startswith("to:"):
        to = job.split(":")[1]
        tname = {"uz": "o'zbek tili (lotin yozuvi)", "ru": "rus tili", "en": "ingliz tili", "ky": "qirg'iz tili (kirill yozuvi)",
                 "kk": "qozoq tili", "tg": "tojik tili (kirill yozuvi)"}.get(to, to)
        system = (f"Siz professional tarjimonsiz. Matnni {tname}ga aniq, tabiiy va savodli tarjima qiling; atamalarni to'g'ri bering, "
                  "formatlash (sarlavha, ro'yxat) saqlansin. Faqat tarjimani qaytaring, izohsiz. Rasm berilsa — undagi matnni tarjima qiling.")
        head, mode, fname = TOOL_TX["done_tr"][lang] + f" → {TR_LANG.get(to, to)}", "text", "tarjima.docx"
    else:
        system, mode, fname = spec["sys"], spec["mode"], spec.get("file", "matn.docx")
        head = _tt(spec["done"], lang)
    system += f" Izoh/maslahat qismlarini foydalanuvchi tilida ({UI_LANG_NAME.get(lang, 'o‘zbek')} tilida) yozing, agar yuqorida boshqacha aytilmagan bo'lsa."
    content = blocks + ([{"type": "text", "text": text}] if text else [{"type": "text", "text": "Rasmdagi matn."}])
    out = await tool_ai(system, content, max_tokens=8000)
    if not out:
        await note.edit_text(XT_TX["fail"][lang])
        return
    set_setting(key, str(used + 1))
    try:
        await note.delete()
    except Exception:
        pass
    await tool_send(m, out, head, mode, fname)


async def tool_send(m: Message, out: str, head: str, mode: str, fname: str = "matn.docx"):
    """Natijani yuborish: qisqa matn — xabarda, uzun yoki 'docx' — chiroyli Word faylda."""
    if mode == "text" and len(out) <= 3500:
        await m.answer(f"{head}\n\n{html.escape(out)}")
        return
    await m.answer_document(BufferedInputFile(await asyncio.to_thread(konspekt_docx, out), fname), caption=head)


@router.message(Command("orders"))
async def admin_orders(m: Message):
    if not is_admin(m.from_user.id):
        return
    rows = last_orders()
    if not rows:
        await m.answer("Buyurtmalar yo'q.")
        return
    for o in rows:
        await m.answer(order_text(o, True), reply_markup=admin_kb(o["id"], o["status"]))


def emoji_status_text() -> str:
    rows = []
    for k, fb in E_FALLBACK.items():
        rows.append(f"{pe(k, fb)} <code>{k}</code>" + ("" if EMOJI_IDS.get(k) else " ▫️"))
    return ("😀 <b>Premium emoji</b>\n\n"
            "Qanday almashtiriladi: menga bitta xabar yuboring — <b>kalit so'z, keyin premium emoji</b>:\n"
            "<code>n1</code> 1️⃣ <code>n2</code> 2️⃣ <code>n3</code> 3️⃣ <code>n4</code> 4️⃣\n"
            "(emojilar o'rniga Telegram Premium paketidagi emojini qo'ying). Bir xabarda nechta bo'lsa ham bo'ladi.\n"
            "Darhol ishlaydi — botni qayta ishga tushirish shart emas.\n"
            "O'chirish (oddiy emojiga qaytarish): <code>/emoji reset n1</code>\n\n"
            "▫️ — hali premium qo'yilmagan\n\n" + "  ".join(rows))


_EMOJI_MODE: dict = {}  # admin_id -> qachongacha emoji sozlash rejimi (10 daqiqa)


def emoji_mode_on(uid: int) -> bool:
    return _EMOJI_MODE.get(uid, 0) > time.time()


@router.message(Command("emoji"))
async def emoji_help(m: Message, command: CommandObject | None = None):
    if not is_admin(m.chat.id):
        return
    _EMOJI_MODE[m.chat.id] = time.time() + 600
    args = ((command.args if command else "") or "").split()
    if len(args) >= 2 and args[0].lower() == "reset":
        try:
            saved = json.loads(get_setting("emoji_ids", "{}") or "{}")
        except json.JSONDecodeError:
            saved = {}
        for k in args[1:]:
            saved.pop(k, None)
            if k in DEFAULT_EMOJI_IDS:
                EMOJI_IDS[k] = DEFAULT_EMOJI_IDS[k]
            else:
                EMOJI_IDS.pop(k, None)
        set_setting("emoji_ids", json.dumps(saved))
        refresh_emoji()
        await m.answer("♻️ Qaytarildi: " + ", ".join(args[1:]), reply_markup=mkb(m.chat.id))
        return
    await m.answer(emoji_status_text())


def _utf16_prefix(text: str, offset: int) -> str:
    return text.encode("utf-16-le")[:offset * 2].decode("utf-16-le", errors="ignore")


@router.message(lambda m: bool(m.entities) and any(e.type == "custom_emoji" for e in m.entities)
                and m.from_user is not None and emoji_mode_on(m.from_user.id))
async def emoji_ids(m: Message, state: FSMContext):
    if not is_admin(m.from_user.id) or await state.get_state() is not None:
        return
    text = m.text or ""
    found, ids = {}, []
    for ent in m.entities:
        if ent.type != "custom_emoji":
            continue
        ids.append(ent.custom_emoji_id)
        words = _utf16_prefix(text, ent.offset).split()
        key = words[-1].strip(":=-—").lower() if words else ""
        alt = _utf16_prefix(text, ent.offset + ent.length)[len(_utf16_prefix(text, ent.offset)):]
        if key == "n" and alt[:1].isdigit():  # «n 1️⃣» deb yozilsa ham — raqam emojining o'zidan olinadi
            key = "n" + alt[:1]
        if key in E_FALLBACK or key in DEFAULT_EMOJI_IDS:
            found[key] = ent.custom_emoji_id
    if not found:
        await m.answer("Emoji ID'lari:\n" + "\n".join(f"<code>{i}</code>" for i in dict.fromkeys(ids))
                       + "\n\nBotga qo'yish uchun oldiga kalit yozing, masalan: <code>n1</code> 😀 — ro'yxat: /emoji\n"
                       "<i>Emoji sozlash rejimi 10 daqiqa ishlaydi, keyin oddiy xabarlaringizga javob bermaydi.</i>")
        return
    try:
        saved = json.loads(get_setting("emoji_ids", "{}") or "{}")
    except json.JSONDecodeError:
        saved = {}
    saved.update(found)
    set_setting("emoji_ids", json.dumps(saved))
    EMOJI_IDS.update(found)
    refresh_emoji()
    await m.answer("✅ Saqlandi: " + "  ".join(f"{pe(k, E_FALLBACK.get(k, '•'))} <code>{k}</code>" for k in found)
                   + "\n\nMatnlar va tugmalarda darhol ishlaydi (pastki tugmalar — keyingi /start dan keyin).",
                   reply_markup=mkb(m.from_user.id))


@router.message(Command("privacy"))
async def privacy_cmd(m: Message):
    url = f"{WEBAPP_URL}/privacy.html" if WEBAPP_URL else None
    await m.answer(tr(L(m.from_user.id), "privacy", url=url or CONTACT))


@router.message(Command("myid"))
async def myid(m: Message):
    await m.answer(tr(L(m.from_user.id), "myid", id=m.from_user.id))


THANKS_RE = re.compile(r"(rahmat|raxmat|rahmet|rakhmat|tashakkur|minnatdor|спасиб|спс\b|благодар|thank|thx|zo'?r|zor\b|ajoyib|super|"
                       r"молодц|класс|отличн|супер|yoqdi|yoqibdi|ko'?nglimdek|konglimdek|baraka|barakalla|omad|zo['’]r|alo\b|a'lo|"
                       r"hudo h|xudo x|inshaallo|insha allo)", re.I)
WARM_TX = {
    "uz": ["Sizga ham katta rahmat! 🤍 Ishonchingiz biz uchun eng katta mukofot. Omad tilaymiz, o'qishlaringiz doim a'lo bo'lsin! 😊",
           "Bunday iliq so'zlar uchun rahmat! 🥰 Sizga yoqqanidan juda xursandmiz. Keyingi ishlaringizda ham doim yoningizdamiz 💪",
           "Rahmat sizga! 🤍 Biz uchun eng muhimi — sizning mamnunligingiz. Inshaalloh, hammasi bundan ham yaxshi bo'ladi ✨",
           "Xursand qildingiz! 😊 Rahmat! Savol yoki taklifingiz bo'lsa, bemalol yozing — doim shu yerdamiz 🤍",
           "Katta rahmat! 🌸 Ishingiz yaxshi baholanishini tilaymiz. O'qishingiz tugaguncha birga bo'lamiz, inshaalloh 🎓",
           "Sizdek mijozlar uchun ishlash yoqimli! 🤍 Rahmat va omad! 😊",
           "Rahmat, juda xursandmiz! ✨ Do'stlaringizga ham tavsiya qilsangiz, ularga ham yordam beramiz 🤝",
           "Sizga ham rahmat! 🥰 Har bir ishingizni yuragimizdan tayyorlaymiz. Omad yor bo'lsin! 🍀"],
    "ru": ["Вам тоже огромное спасибо! 🤍 Ваше доверие — лучшая награда для нас. Удачи в учёбе! 😊",
           "Спасибо за тёплые слова! 🥰 Очень рады, что вам понравилось. Всегда готовы помочь 💪",
           "Благодарим вас! 🤍 Будут вопросы или пожелания — пишите, мы рядом ✨",
           "Очень приятно! 😊 Спасибо! Желаем отличных оценок 🎓",
           "Спасибо вам! 🌸 Будем рады помочь и в следующий раз 🤝"],
    "en": ["Thank you too! 🤍 Your trust means a lot to us. Good luck with your studies! 😊",
           "Thanks for the kind words! 🥰 So glad you liked it. We're always here to help 💪",
           "Thank you! ✨ Any questions or ideas — just write, we're here 🤍"],
}


@router.message(F.text)
async def fallback(m: Message, state: FSMContext, bot: Bot):
    if await state.get_state() is None:
        t = (m.text or "").strip()
        if len(t) <= 300 and "?" not in t and THANKS_RE.search(t) and not is_admin(m.from_user.id):  # 🤍 samimiy avto-javob
            lang = L(m.from_user.id)
            await m.answer(random.choice(WARM_TX.get(lang, WARM_TX["uz"])), reply_markup=mkb(m.from_user.id))
            u = m.from_user
            await notify_admins(bot, f"🤍 <b>Mijoz fikri</b> — {who_html(u.id, u.full_name, u.username)}\n«{html.escape(t[:300])}»\n"
                                     "<i>Bot samimiy javob qaytardi.</i>")
            return
        await m.answer(tr(L(m.from_user.id), "menu"), reply_markup=mkb(m.from_user.id))


# ------------------------------------------------------------------ ishga tushirish
# ------------------------------------------------------------------ veb-server (Mini ilova)
def catalog_json():
    """Mini ilova uchun: s/t — o'zbekcha (eski versiya bilan mos), i18n — ru/en tarjimalar."""
    return {"urgent": URGENT_EXTRA, "turtle": TURTLE_ADDON,
            **{a: {"title": v["title"], "services": v["services"]} for a, v in CATALOG.items()},
            "i18n": CAT_TR}


# ------------------------------------------------------------------ saytdan buyurtma (mybirzumda.uz)
SITE_TX = {
    "start_bot": {"uz": "Avval botga /start bosing", "ru": "Сначала нажмите /start в боте", "en": "Press /start in the bot first"},
    "got": {"uz": "🌐 Saytdan buyurtma <b>#{oid}</b> qabul qilindi.\n\n{pay}",
            "ru": "🌐 Заказ с сайта <b>#{oid}</b> принят.\n\n{pay}",
            "en": "🌐 Order <b>#{oid}</b> from the website received.\n\n{pay}"},
    "quote": {"uz": "🌐 Saytdan so'rov <b>#{oid}</b> qabul qilindi. Narxni tez orada yozamiz.",
              "ru": "🌐 Запрос с сайта <b>#{oid}</b> принят. Скоро сообщим цену.",
              "en": "🌐 Request <b>#{oid}</b> from the website received. We'll send the price soon."},
}


def site_order_price(uid: int, aud: str, svc: str, pkg: str, urgent: bool, turtle: bool, promo: str) -> dict | None:
    """Saytdagi buyurtma narxi — botdagi show_confirm bilan bir xil hisob (obuna/bepul ishlarsiz)."""
    s = CATALOG.get(aud, {}).get("services", {}).get(svc)
    if not s or ("packages" in s and pkg not in s["packages"]):
        return None
    pkg = pkg if "packages" in s else ""
    base = s["packages"][pkg][1] if pkg else s.get("price")
    price = 0
    if base:
        price = int(base * (1 + URGENT_EXTRA)) if urgent else base
        price = round(price / 1000) * 1000
    tk = turtle_kind(aud, svc, pkg, turtle)
    if price and tk == "add":
        price += TURTLE_ADDON
    p = get_promo(promo) if promo else None
    calc = calc_price(uid, price, p["percent"] if p else 0, bonus_auto(uid), 1)
    calc.update(pkg=pkg, promo=promo if p else "", promo_ok=bool(p), quote=not price, turtle=bool(turtle))
    return calc


def register_site_orders(app: web.Application, bot: Bot, read_token):
    async def body(request):
        try:
            return await request.json()
        except Exception:
            raise web.HTTPBadRequest(text='{"error":"json"}', content_type="application/json")

    def parse(d):
        return (str(d.get("aud", "")), str(d.get("svc", "")), str(d.get("pkg", "") or ""), d.get("deadline") == "urgent",
                bool(d.get("turtle")), str(d.get("promo", "")).strip().upper()[:32])

    async def quote_price(request):  # narxni oldindan ko'rsatish
        uid = read_token(request)
        aud, svc, pkg, urgent, turtle, promo = parse(await body(request))
        calc = site_order_price(uid, aud, svc, pkg, urgent, turtle, promo)
        if calc is None:
            return web.json_response({"error": "not_found"}, status=404)
        return web.json_response({k: calc[k] for k in ("price", "full_price", "discount", "promo_ok", "quote", "loyalty_off",
                                                        "welcome", "promo_off", "bonus_used")})

    async def create(request):
        uid = read_token(request)
        d = await body(request)
        u = get_user(uid)
        if not u:
            return web.json_response({"error": "start_bot"}, status=409)
        aud, svc, pkg, urgent, turtle, promo = parse(d)
        topic = str(d.get("topic", "")).strip()[:300]
        if len(topic) < 2:
            return web.json_response({"error": "topic"}, status=400)
        calc = site_order_price(uid, aud, svc, pkg, urgent, turtle, promo)
        if calc is None:
            return web.json_response({"error": "not_found"}, status=404)
        lang = L(uid)
        user = type("SiteUser", (), {"id": uid, "username": u["username"] or "", "full_name": u["full_name"] or ""})()
        data = dict(aud=aud, svc=svc, pkg=calc["pkg"], topic=topic, details=(str(d.get("details", "")).strip()[:1000] + " [🌐 sayt]").strip(),
                    deadline="urgent" if urgent else "normal", turtle=turtle, price=calc["price"], full_price=calc["full_price"],
                    discount=calc["discount"], promo=calc["promo"], bonus_used=calc["bonus_used"], welcome=calc["welcome"])
        if calc["quote"]:
            data.update(price=0, full_price=0, discount=0, bonus_used=0, welcome=0, promo="")
        if data["bonus_used"] and not take_bonus(uid, data["bonus_used"]):  # balans o'zgargan — bonussiz
            data.update(price=data["price"] + data["bonus_used"], discount=data["discount"] - data["bonus_used"], bonus_used=0)
        oid = create_order(data, user)
        if data["promo"]:
            use_promo(data["promo"])
        if data["welcome"]:
            with db() as con:
                con.execute("UPDATE users SET welcome_used=1 WHERE user_id=?", (uid,))
        if calc["quote"]:
            set_status(oid, "quote")
        o = get_order(oid)
        head = ("🌐 Saytdan so'rov — NARX BELGILANG" if calc["quote"] else "🌐 Saytdan buyurtma (to'lov kutilmoqda)") + f"\n🌐 Mijoz tili: {LANGS[lang]}"
        await notify_admins(bot, head + "\n\n" + order_text(o, True), admin_kb(oid, o["status"]))
        try:
            await send_tz(bot, o)
        except Exception as e:
            logging.warning("send_tz (sayt): %s", e)
        try:
            msg = SITE_TX["quote"][lang].format(oid=oid) if calc["quote"] else \
                SITE_TX["got"][lang].format(oid=oid, pay=payment_text(oid, data["price"], lang))
            await bot.send_message(uid, msg)
            if not calc["quote"] and o["price"]:
                await send_cover_preview(bot, o, lang)
        except Exception as e:
            logging.info("Mijozga sayt xabari yuborilmadi: %s", e)
        return web.json_response({"oid": oid, "quote": calc["quote"], "price": data["price"], "full_price": data["full_price"],
                                  "discount": data["discount"], "card": CARD_NUMBER, "owner": CARD_OWNER})

    async def cheque(request):
        uid = read_token(request)
        oid = int(request.match_info["oid"])
        o = get_order(oid)
        if not o or o["user_id"] != uid:
            return web.json_response({"error": "not_found"}, status=404)
        if o["status"] != "new":
            return web.json_response({"error": "status", "status": o["status"]}, status=409)
        form = await request.post()
        f = form.get("file")
        if f is None or not hasattr(f, "file"):
            return web.json_response({"error": "file"}, status=400)
        raw = f.file.read()
        mime = (f.content_type or "").lower()
        if not raw or len(raw) > 10 * 1024 * 1024 or not (mime.startswith("image/") or mime == "application/pdf"):
            return web.json_response({"error": "file"}, status=400)
        set_status(oid, "paid")
        o = get_order(oid)
        text = "🧾 Chek keldi! (🌐 saytdan)\n\n" + order_text(o, True)
        smart = auto_ready(o) and get_setting("auto_cheque", "on") == "on"
        if smart:
            text += "\n\n🤖 <b>Chek avtomatik tekshirilmoqda…</b> To'g'ri bo'lsa, ish o'zi boshlanadi — sizga xabar keladi."
        elif auto_ready(o):
            text += "\n\n🤖 <b>Tasdiqlasangiz — ish avtomatik tayyorlanib, mijozga darhol yuboriladi.</b>"
        is_pdf = mime == "application/pdf"
        file_id = unique_id = None
        for aid in ADMIN_IDS:  # birinchi yuborishda file_id olamiz, keyingilarga shu bilan
            try:
                media = file_id or BufferedInputFile(raw, filename=f"chek_{oid}.{'pdf' if is_pdf else 'jpg'}")
                if is_pdf:
                    msg = await bot.send_document(aid, media, caption=text, reply_markup=admin_kb(oid, "paid"))
                    if not file_id:
                        file_id, unique_id = msg.document.file_id, msg.document.file_unique_id
                else:
                    msg = await bot.send_photo(aid, media, caption=text, reply_markup=admin_kb(oid, "paid"))
                    if not file_id:
                        file_id, unique_id = msg.photo[-1].file_id, msg.photo[-1].file_unique_id
            except Exception as e:
                logging.warning("Adminga sayt cheki yuborilmadi %s: %s", aid, e)
        lang = L(uid)
        try:
            await bot.send_message(uid, tr(lang, "cheque_ok"), reply_markup=mkb(uid))
        except Exception:
            pass
        if smart and file_id:
            asyncio.create_task(check_cheque(bot, oid, file_id, unique_id, "application/pdf" if is_pdf else "image/jpeg"))
        return web.json_response({"ok": True, "status": "paid"})

    r = app.router
    r.add_post("/api/site/price", quote_price)
    r.add_post("/api/site/order", create)
    r.add_post("/api/site/order/{oid:\\d+}/cheque", cheque)


def make_web_app(bot: Bot | None = None):
    app = web.Application(client_max_size=12 * 1024 * 1024)

    async def index(_):
        return web.FileResponse(WEBAPP_DIR / "index.html")

    async def catalog(_):
        return web.json_response(catalog_json())

    async def health(_):
        return web.Response(text="ok")

    app.router.add_get("/", index)
    async def privacy(_):
        return web.FileResponse(WEBAPP_DIR / "privacy.html")

    app.router.add_get("/privacy", privacy)
    app.router.add_get("/api/catalog", catalog)
    app.router.add_get("/health", health)
    hujjatlar.register_web(app)
    allowed = {p.name: p for p in sample_files()}

    async def sample(request):
        p = allowed.get(request.match_info["name"])
        if not p:
            raise web.HTTPNotFound()
        return web.FileResponse(p)

    app.router.add_get("/samples/{name}", sample)

    async def catalog_file(_):
        return web.json_response(catalog_json())

    async def video(_):
        return web.FileResponse(SAMPLES / "4_Reklama.mp4")

    app.router.add_get("/catalog.json", catalog_file)
    if (SAMPLES / "4_Reklama.mp4").exists():
        app.router.add_get("/4_Reklama.mp4", video)
    app.router.add_get("/privacy.html", privacy)

    # 🛠 Slayd konstruktor (Mini App sahifasi + API)
    async def builder_page(_):
        return web.FileResponse(WEBAPP_DIR / "builder.html")

    app.router.add_get("/builder", builder_page)
    app.router.add_post("/api/ky", ky_api)
    app.router.add_post("/api/tr", ky_api)
    app.router.add_get("/builder.html", builder_page)
    if bot is not None:
        def _cors(h):
            async def w(r):
                if r.method == "OPTIONS":
                    resp = web.Response(status=204)
                else:
                    resp = await h(r)
                resp.headers["Access-Control-Allow-Origin"] = "*"  # auth — initData (body'da), cookie yo'q
                resp.headers["Access-Control-Allow-Headers"] = "Content-Type"
                resp.headers["Access-Control-Allow-Methods"] = "POST, OPTIONS"
                return resp
            return w
        for path, h in (("/api/builder", lambda r: builder_api(r, bot)), ("/api/builder/ai", builder_ai), ("/api/ff", ff_api)):
            app.router.add_post(path, _cors(h))
            app.router.add_route("OPTIONS", path, _cors(h))
    # mybirzumda.uz sayti uchun API (/api/site/...)
    try:
        import site_api
        helpers = site_api.register(app, db=db, bot_token=BOT_TOKEN, admin_ids=ADMIN_IDS, ref_link=ref_link,
                          ref_stats=ref_stats, bonus_balance=bonus_balance, service_label=service_label,
                          status_tr=ST_TR, get_setting=get_setting, catalog_json=catalog_json,
                          sub_plans=SUB_PLANS, sub_names=SUB_TX["name"], sub_disc=SUB_DISC,
                          login_tokens=[t for t in os.getenv("SITE_LOGIN_BOT_TOKEN", "").split(",") if t.strip()])
        if bot is not None:
            register_site_orders(app, bot, helpers["read_token"])
    except Exception as e:
        logging.warning("site_api ulanmadi: %s", e)
    return app


# ================================================================== 🛠 slayd konstruktor: Mini App → PPTX
BUILDER_TX = {"cap": {"uz": "🛠 <b>Konstruktorda yasalgan taqdimot</b> — {n} ta slayd ✨\n\nMatnlarni PowerPoint'da bemalol tahrirlashingiz mumkin.",
                      "ru": "🛠 <b>Презентация из конструктора</b> — {n} слайдов ✨\n\nТексты можно свободно редактировать в PowerPoint.",
                      "en": "🛠 <b>Presentation from the builder</b> — {n} slides ✨\n\nAll texts are editable in PowerPoint."},
              "btn": {"uz": "🛠 Slayd konstruktor", "ru": "🛠 Конструктор слайдов", "en": "🛠 Slide builder"},
              "intro": {"uz": "🛠 <b>Slayd konstruktor</b> — slaydni o'zingiz yig'ing!\n\n🎨 12 ta mavzu (PowerPoint uslubida) · 🌈 istalgan rang\n"
                                "🔤 shrift va o'lchamlar (slayder bilan) · 📐 7 ta maket · 🖼 o'z rasmingiz\n"
                                "👀 Har bir o'zgarish tepada darhol ko'rinadi. Tayyor bo'lgach — PPTX fayl shu yerga keladi. <b>Bepul!</b>",
                        "ru": "🛠 <b>Конструктор слайдов</b> — соберите слайды сами!\n\n🎨 12 тем (в стиле PowerPoint) · 🌈 любой цвет\n"
                                "🔤 шрифт и размеры (ползунками) · 📐 7 макетов · 🖼 своё фото\n"
                                "👀 Каждое изменение сразу видно сверху. Готово — PPTX придёт сюда. <b>Бесплатно!</b>",
                        "en": "🛠 <b>Slide builder</b> — make the slides yourself!\n\n🎨 12 themes (PowerPoint style) · 🌈 any color\n"
                                "🔤 fonts and sizes (sliders) · 📐 7 layouts · 🖼 your own photo\n"
                                "👀 Every change shows on top instantly. When done — the PPTX comes here. <b>Free!</b>"}}
BUILDER_DAY = int(os.getenv("BUILDER_DAY", "200"))  # konstruktor bepul; faqat suiiste'molga qarshi chegara


def webapp_user(init_data: str):
    """Telegram Mini App initData ni tekshiradi → user dict yoki None."""
    import hashlib
    import hmac
    from urllib.parse import parse_qsl
    try:
        pairs = dict(parse_qsl(init_data or "", keep_blank_values=True))
        h = pairs.pop("hash", "")
        dcs = "\n".join(f"{k}={pairs[k]}" for k in sorted(pairs))
        secret = hmac.new(b"WebAppData", BOT_TOKEN.encode(), hashlib.sha256).digest()
        if not hmac.compare_digest(hmac.new(secret, dcs.encode(), hashlib.sha256).hexdigest(), h):
            return None
        if time.time() - int(pairs.get("auth_date", "0")) > 86400:
            return None
        return json.loads(pairs.get("user", "{}"))
    except Exception:
        return None


def builder_pptx(slides: list) -> bytes:
    import base64
    from pptx import Presentation as _P
    from pptx.util import Inches as _In, Pt as _Pt
    from pptx.dml.color import RGBColor as _RGB
    from pptx.enum.text import PP_ALIGN as _AL, MSO_ANCHOR as _AN
    prs = _P()
    prs.slide_width, prs.slide_height = _In(13.333), _In(7.5)
    W, H = prs.slide_width, prs.slide_height
    for sl in slides[:40]:
        s = prs.slides.add_slide(prs.slide_layouts[6])
        bg = str(sl.get("bg") or "")
        if bg.startswith("data:image/jpeg;base64,"):
            raw = base64.b64decode(bg.split(",", 1)[1])
            if len(raw) < 3_000_000:
                s.shapes.add_picture(io.BytesIO(raw), 0, 0, W, H).name = "Fon"
        font = str(sl.get("font") or "Arial")[:40]
        for tx in (sl.get("texts") or [])[:8]:
            try:
                x, y, w, h = (float(tx[k]) for k in ("x", "y", "w", "h"))
                box = s.shapes.add_textbox(int(W * x), int(H * y), int(W * w), int(H * h))
                tf = box.text_frame
                tf.word_wrap = True
                tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
                k = tx.get("k")
                v = tx.get("v") or ("b" if k == "t" and (sl.get("mid") or sl.get("full")) else "t")
                tf.vertical_anchor = {"b": _AN.BOTTOM, "m": _AN.MIDDLE}.get(v, _AN.TOP)
                lines = str(tx.get("text") or "")[:4000].split("\n")
                if tx.get("bul"):
                    lines = ["• " + ln.strip() for ln in lines if ln.strip()]
                col = str(tx.get("color") or "#000000").lstrip("#")[:6]
                for i, ln in enumerate(lines):
                    p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
                    p.alignment = [_AL.LEFT, _AL.CENTER, _AL.RIGHT][int(tx.get("align") or 0) % 3]
                    p.line_spacing = 1.1
                    if tx.get("bul"):
                        p.space_after = _Pt(6)
                    r = p.add_run(); r.text = ln
                    r.font.size = _Pt(max(8, min(96, float(tx.get("pt") or 18))))
                    r.font.name = font; r.font.bold = bool(tx.get("bold"))
                    r.font.color.rgb = _RGB.from_string(col.upper() if len(col) == 6 else "000000")
            except Exception as e:
                logging.warning("konstruktor matni: %s", e)
    out = io.BytesIO(); prs.save(out)
    return out.getvalue()


_BLD_STAGE: dict = {}  # tok -> (vaqt, slides, name) — pastki tugmadan ochilgan konstruktor uchun


async def builder_deliver(bot: Bot, uid: int, slides: list, name: str, lang: str):
    """Konstruktor slaydlaridan PPTX yasab foydalanuvchiga yuboradi. Natija: None yoki xato kodi."""
    key = f"bld_{uid}_{local_now():%Y-%m-%d}"
    n = int(get_setting(key) or 0)
    if n >= BUILDER_DAY and not is_admin(uid):
        return "limit"
    try:
        data = await asyncio.to_thread(builder_pptx, slides)
        name = re.sub(r"[^\w\- ]+", "", str(name or "Taqdimot"))[:50].strip() or "Taqdimot"
        await bot.send_document(uid, BufferedInputFile(data, f"{name}.pptx"),
                                caption=BUILDER_TX["cap"].get(lang, BUILDER_TX["cap"]["uz"]).format(n=len(slides[:40])),
                                reply_markup=fmt_kb(f"{name}.pptx", lang))
    except Exception as e:
        logging.warning("konstruktor: %s", e)
        return "build"
    set_setting(key, str(n + 1))
    return None


async def builder_api(request, bot: Bot):
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "bad_json"}, status=400)
    slides = body.get("slides") or []
    if not isinstance(slides, list) or not slides:
        return web.json_response({"error": "empty"}, status=400)
    u = webapp_user(body.get("initData"))
    if not u:
        # pastki klaviaturadagi tugmadan ochilgan — initData yo'q: vaqtincha saqlaymiz, fayl sendData orqali bot chatida beriladi
        now = time.time()
        for k in [k for k, v in _BLD_STAGE.items() if now - v[0] > 1800]:
            _BLD_STAGE.pop(k, None)
        if len(_BLD_STAGE) > 200:
            return web.json_response({"error": "busy"}, status=503)
        tok = secrets.token_urlsafe(12)
        _BLD_STAGE[tok] = (now, slides[:40], str(body.get("name") or "Taqdimot"))
        return web.json_response({"tok": tok})
    uid = int(u["id"])
    lang = body.get("lang") if body.get("lang") in LANGS else L(uid)
    err = await builder_deliver(bot, uid, slides, body.get("name"), lang)
    if err:
        return web.json_response({"error": err}, status=429 if err == "limit" else 500)
    return web.json_response({"ok": True})


async def ff_api(request):
    """Mini App: bu odamga birinchi bepul slayd tegishlimi?"""
    try:
        body = await request.json()
    except Exception:
        body = {}
    u = webapp_user(body.get("initData"))
    if not u:
        return web.json_response({"ff": False})
    ok = first_free_ok(int(u["id"]), {"aud": "s", "svc": "taqdimot", "pkg": "start", "qty": 1, "deadline": "normal"})
    return web.json_response({"ff": ok})


async def builder_ai(request):
    """✨ Konstruktorda: sarlavhaga 4–5 ta qisqa punkt (Haiku, asboblar limiti bilan)."""
    try:
        body = await request.json()
    except Exception:
        return web.json_response({"error": "bad_json"}, status=400)
    u = webapp_user(body.get("initData"))
    lang = body.get("lang") if body.get("lang") in LANGS else "uz"
    if u:
        uid = int(u["id"])
        key = f"tool_{uid}_{local_now():%Y-%m-%d}"
        lim = TOOL_FREE * 2 * (4 if active_sub(uid) else 1)
    else:  # pastki tugmadan ochilgan — IP bo'yicha limit
        uid = 0
        ip = (request.headers.get("X-Forwarded-For") or request.remote or "?").split(",")[0].strip()
        key = f"toolip_{ip}_{local_now():%Y-%m-%d}"
        lim = TOOL_FREE * 2
    used = int(get_setting(key) or 0)
    if used >= lim and not (uid and is_admin(uid)):
        return web.json_response({"error": "limit"}, status=429)
    title = str(body.get("title") or "")[:200]
    deck = str(body.get("deck") or "")[:200]
    txt = await tool_ai(f"Siz o'qituvchisiz. Javob tili: {LANG_NAME.get(lang, 'uz')}. Faqat punktlar, har biri yangi qatorda, "
                        "belgisiz va raqamsiz, kirish so'zsiz.",
                        f"Taqdimot mavzusi: {deck}\nSlayd sarlavhasi: {title}\n\nShu slayd uchun 4–5 ta qisqa, aniq punkt yoz "
                        "(har biri 1 gap, 15 so'zgacha). Faktlar to'g'ri bo'lsin.", 600)
    if not txt:
        return web.json_response({"error": "ai"}, status=502)
    set_setting(key, str(used + 1))
    lines = [re.sub(r"^[\-•*\d.)\s]+", "", ln).strip() for ln in txt.splitlines()]
    return web.json_response({"text": "\n".join(ln for ln in lines if ln)[:1500]})


@router.message(Command("konstruktor", "builder", "konstruktor_slayd"))
async def builder_cmd(m: Message):
    from aiogram.types import WebAppInfo, InlineKeyboardButton, InlineKeyboardMarkup
    lang = L(m.from_user.id)
    if not WEBAPP_URL:
        await m.answer("Mini ilova manzili sozlanmagan.")
        return
    kb = InlineKeyboardMarkup(inline_keyboard=[[InlineKeyboardButton(
        text=BUILDER_TX["btn"][lang], web_app=WebAppInfo(url=f"{WEBAPP_URL}/builder.html?lang={lang}"), style="success")]])
    await m.answer(BUILDER_TX["intro"][lang], reply_markup=kb)


class RetryMiddleware:
    """Telegram'ga ulanish uzilsa (Connection reset), so'rovni 3 martagacha qayta yuboradi."""

    async def __call__(self, make_request, bot, method):
        from aiogram.exceptions import TelegramNetworkError
        for attempt in range(3):
            try:
                return await make_request(bot, method)
            except TelegramNetworkError as e:
                if attempt == 2:
                    raise
                logging.warning("Tarmoq xatosi, qayta urinish %s: %s", attempt + 1, e)
                await asyncio.sleep(1 + attempt * 2)


# ================================================================== 🇰🇬 qirg'iz tili: matnlar avtomatik tarjima (bir marta, keshlanadi)
KY_KEY = "ky_map_v1"
AUTO_LANGS = {  # 🇰🇬🇰🇿🇹🇯 ruschadan avtomatik tarjima qilinadigan tillar
    "ky": ("ky_map_v1", "Сен кесипкөй котормочусуң. Берилген орусча тексттерди КЫРГЫЗ тилине (кирилл) которуп бер."),
    "kk": ("kk_map_v1", "Сен кәсіби аудармашысың. Берілген орысша мәтіндерді ҚАЗАҚ тіліне (кирилл) аудар."),
    "tg": ("tg_map_v1", "Ту тарҷумони касбӣ ҳастӣ. Матнҳои русиро ба забони ТОҶИКӢ (кириллӣ) тарҷума кун."),
}
AUTO_RULES = (" Эрежелер / Rules: HTML tags (<b>, <i>, <code>, <a ...>), {placeholders}, emoji, commands (/start) and numbers must stay UNCHANGED; "
              "do not translate names (Birzumda, Telegram, Payme, Click, PowerPoint, Word, PDF, Excel). Natural, simple language. "
              "Return ONLY a JSON array — each element is the translation of the corresponding input, same order.")
_TRMAP: dict = {lg: {} for lg in AUTO_LANGS}
_KY_MAP = _TRMAP["ky"]
_AUTO_IDS: set = set()


def _ky_walk(obj, fn, depth=0):
    """uz/ru kalitli barcha lug'atlarni topib, fn(d) ni chaqiradi (ichma-ich ham)."""
    if depth > 6:
        return
    if isinstance(obj, dict):
        if "ru" in obj and "uz" in obj:
            fn(obj)
        for v in list(obj.values()):
            if isinstance(v, (dict, list, tuple)):
                _ky_walk(v, fn, depth + 1)
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            if isinstance(v, (dict, list, tuple)):
                _ky_walk(v, fn, depth + 1)


def _ky_roots():
    import texts as _T
    out = []
    for mod in (_T, sys.modules[__name__]):
        for nm, v in vars(mod).items():
            if nm.isupper() and isinstance(v, (dict, list, tuple)) and nm not in ("LANGS", "COMMANDS", "AUTO_LANGS", "_TRMAP"):
                out.append(v)
    return out


def _tr_val(ru, mp: dict):
    if isinstance(ru, str):
        return mp.get(ru, ru)
    if isinstance(ru, list):
        return [mp.get(x, x) if isinstance(x, str) else x for x in ru]
    if isinstance(ru, tuple):
        return tuple(mp.get(x, x) if isinstance(x, str) else x for x in ru)
    return ru


def auto_fill(lg: str, force: bool = False):
    """Har bir lug'atga lg qo'shadi: tarjima bo'lsa — tarjima, bo'lmasa — ruscha (vaqtincha)."""
    mp = _TRMAP[lg]

    def f(d):
        if lg not in d or (force and (lg, id(d)) in _AUTO_IDS):
            d[lg] = _tr_val(d["ru"], mp)
            _AUTO_IDS.add((lg, id(d)))  # belgi lug'at ichiga yozilmaydi (aks holda .items() buziladi)
    for r in _ky_roots():
        _ky_walk(r, f)
    COMMANDS[lg] = [(c, mp.get(dd, dd)) for c, dd in COMMANDS.get("ru", [])]
    MAIN_KBS[lg] = main_kb(lg)
    _ADMIN_KBS.pop(lg, None)
    btn_sets_refresh()


def ky_fill(force: bool = False):
    for lg in AUTO_LANGS:
        auto_fill(lg, force)


def _auto_strings(lg: str) -> list:
    acc, mp = set(), _TRMAP[lg]

    def f(d):
        ru = d.get("ru")
        for x in ([ru] if isinstance(ru, str) else list(ru) if isinstance(ru, (list, tuple)) else []):
            if isinstance(x, str) and x.strip() and x not in mp and re.search(r"[А-Яа-яЁё]", x):
                acc.add(x)
    for r in _ky_roots():
        _ky_walk(r, f)
    for _, dd in COMMANDS.get("ru", []):
        if dd not in mp:
            acc.add(dd)
    return sorted(acc)


def auto_load():
    for lg, (key, _) in AUTO_LANGS.items():
        try:
            _TRMAP[lg].update(json.loads(get_setting(key) or "{}"))
        except Exception:
            pass


async def ky_translate(bot: Bot | None = None):
    """Ruscha matnlarni ky/kk/tg ga (arzon model) — faqat yangilarini; natija bazada saqlanadi."""
    auto_load()
    ky_fill(force=True)
    if not AG.API_KEY:
        return
    for lg in AUTO_LANGS:
        todo = _auto_strings(lg)
        if not todo:
            continue
        logging.info("🌐 %s tarjima: %s ta matn", lg, len(todo))
        await ky_batch(todo, lg)
        auto_fill(lg, force=True)
        logging.info("🌐 %s tarjima tayyor: %s ta", lg, len(_TRMAP[lg]))
    if bot:
        await set_commands(bot)


async def ky_batch(todo: list, lg: str = "ky"):
    """Ruscha matnlar ro'yxatini lg tiliga (40 tadan) — _TRMAP[lg] ga yozadi va bazada saqlaydi."""
    key, head = AUTO_LANGS[lg]
    mp = _TRMAP[lg]
    for i in range(0, len(todo), 40):
        chunk = todo[i:i + 40]
        raw = await tool_ai(head + AUTO_RULES, json.dumps(chunk, ensure_ascii=False), 8000)
        try:
            arr = json.loads(raw[raw.index("["): raw.rindex("]") + 1])
        except Exception:
            logging.warning("%s tarjima: JSON emas (%s)", lg, (raw or "")[:120])
            continue
        if len(arr) != len(chunk):
            continue
        for ru, tx in zip(chunk, arr):
            if isinstance(tx, str) and tx.strip() and set(re.findall(r"\{\w*\}", ru)) == set(re.findall(r"\{\w*\}", tx)) \
                    and ru.count("<") == tx.count("<"):
                mp[ru] = tx
        set_setting(key, json.dumps(mp, ensure_ascii=False))
        await asyncio.sleep(0.5)


async def ky_api(request):
    """🌐 Mini App matnlari uchun: ruscha → ky/kk/tg (kesh + yangilarini tarjima, kunlik chegara)."""
    try:
        body = await request.json()
        strings = [x for x in (body.get("strings") or []) if isinstance(x, str) and 0 < len(x) <= 800][:1500]
        lg = body.get("lang") or request.query.get("lang") or "ky"
    except Exception:
        return web.json_response({"error": "bad"}, status=400)
    if lg not in AUTO_LANGS:
        lg = "ky"
    mp = _TRMAP[lg]
    need = [x for x in strings if x not in mp and re.search(r"[А-Яа-яЁё]", x)]
    key = f"{lg}_api_{local_now():%Y-%m-%d}"
    used = int(get_setting(key) or 0)
    if need and used < 3000 and AG.API_KEY:
        need = need[:3000 - used]
        set_setting(key, str(used + len(need)))
        await ky_batch(need, lg)
    resp = web.json_response({"map": {x: mp[x] for x in strings if x in mp}})
    resp.headers["Access-Control-Allow-Origin"] = "*"
    return resp


async def set_commands(bot: Bot):
    """Chap pastdagi «Menu» ro'yxati — har bir til uchun alohida."""
    from aiogram.types import BotCommand
    try:
        for lang, cmds in COMMANDS.items():
            if lang not in LANGS:
                continue
            items = [BotCommand(command=c, description=d[:256]) for c, d in cmds]
            await bot.set_my_commands(items, language_code=lang)
            if lang == DEFAULT_LANG:
                await bot.set_my_commands(items)  # boshqa tildagi foydalanuvchilar uchun
    except Exception as e:
        logging.warning("set_my_commands: %s", e)
    # adminlar uchun alohida «Menu»: oddiy buyruqlar + admin buyruqlari
    from aiogram.types import BotCommandScopeChat
    admin_extra = [("admin", "🛠 Barcha admin buyruqlari"), ("reklama", "🎬 Reklama videoni ko'rish (almashtirish: video + /reklama)"),
                   ("orders", "📋 Oxirgi buyurtmalar"), ("daromad", "📊 Daromad"), ("avto", "🤖 Avto rejim va API balansi"),
                   ("addpremium", "🎁 Bepul Premium ish berish: ID [soni]"), ("addprofessional", "🎁 Bepul Professional ish: ID [soni]"),
                   ("addstart", "🎁 Bepul Start ish: ID [soni]"), ("credits", "🎁 Kimda nechta bepul ish bor"),
                   ("haftalik", "⚡ Haftalik promokod 24 soat + e'lon: FOIZ"), ("oylik", "🗓 Har oylik avtomatik aksiya"), ("promo", "🎟 Promokod: KOD FOIZ [SONI] [24h]"),
                   ("broadcast", "📢 Hammaga xabar")]
    base = [(c, d) for c, d in COMMANDS.get(DEFAULT_LANG, [])]
    for aid in ADMIN_IDS:
        try:
            await bot.set_my_commands([BotCommand(command=c, description=d) for c, d in admin_extra + base],
                                      scope=BotCommandScopeChat(chat_id=aid))
        except Exception as e:
            logging.warning("admin menu %s: %s", aid, e)
    # bot profilidagi tavsif — hamma ko'radi («Bu bot nima qila oladi?» va bio)
    for lang in DESCRIPTION:
        if lang not in LANGS:
            continue
        ch = (CHANNEL_LINE.get(lang) or CHANNEL_LINE["ru"]).format(ch=channel_name()) if channel_url() else ""
        desc = DESCRIPTION[lang].format(channel_line=ch, contact=CONTACT, yukla=OTHER_BOTS)[:512]
        short = SHORT_DESC[lang].format(contact=CONTACT)[:120]
        try:
            for code in ([lang, None] if lang == DEFAULT_LANG else [lang]):
                await bot.set_my_description(description=desc, language_code=code)
                await bot.set_my_short_description(short_description=short, language_code=code)
        except Exception as e:
            logging.warning("set_my_description %s: %s", lang, e)


async def main():
    if not BOT_TOKEN:
        raise SystemExit("BOT_TOKEN o'rnatilmagan")
    init_db()
    load_saved_emoji()
    sync_ad_file()
    bot = Bot(BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    bot.session.middleware(RetryMiddleware())
    dp = Dispatcher(storage=SQLiteStorage())
    _DP["dp"] = dp

    @dp.update.outer_middleware()
    async def remember_user(handler, event, data):
        user = data.get("event_from_user")
        if user and not user.is_bot:
            try:
                touch_user(user)
            except Exception as e:
                logging.warning("touch_user: %s", e)
        return await handler(event, data)

    hujjatlar.router.message.filter(F.chat.type == "private")
    dp.include_router(group_router)
    dp.include_router(admin_router)
    dp.include_router(hujjatlar.router)
    dp.include_router(router)
    auto_load()
    ky_fill(force=True)
    await set_commands(bot)
    asyncio.create_task(ky_translate(bot))
    asyncio.create_task(reminders_loop(bot))
    asyncio.create_task(schedule_loop(bot))
    global BOT_USERNAME
    try:
        BOT_USERNAME = (await bot.get_me()).username or BOT_USERNAME
    except Exception as e:
        logging.warning("get_me: %s", e)
    runner = web.AppRunner(make_web_app(bot))
    await runner.setup()
    await web.TCPSite(runner, "0.0.0.0", PORT).start()
    logging.info("Mini ilova serveri %s portda ishga tushdi", PORT)
    await bot.delete_webhook(drop_pending_updates=False)  # qayta ishga tushganda xabarlar yo'qolmasin
    tasks = [dp.start_polling(bot)]
    try:  # @MyBirzumda_bot — saytga kirish boti (shu jarayonda, PENDING umumiy)
        import login_bot
        lbot, ldp = login_bot.build()
        if lbot:
            await lbot.delete_webhook(drop_pending_updates=True)
            tasks.append(ldp.start_polling(lbot, handle_signals=False))
    except Exception as e:
        logging.warning("login bot ishga tushmadi: %s", e)
    try:
        await asyncio.gather(*tasks)
    finally:
        await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(main())
