"""Role-based access (v1.9.0).

Ekhtesasi 2026-12-19: «می‌خوام دکمه‌های زیر رو به میلاد و کلا
کاربران جدید ربات اضافه کنی. یعنی غیر مدیرها بقیه این‌ها رو ببینن:
از دکمه سفارش‌ها، برای ارسال و دانلود pdf. دکمه راهنما. البته
راهنمای مدیر و عادی باید فرق کنه.»

Roles:
- manager: exactly Ekhtesasi (Telegram+Bale) + Heydar (Bale) —
  every feature, manager guide. Unchanged.
- stock: Milad (Bale) — «📦 اعلام موجودی» (v1.8.0 flow, unchanged)
  PLUS the non-manager buttons below.
- user: every other chat that /starts — «🧾 سفارش‌ها» limited to
  the «برای ارسال» list + open-orders PDF download, and
  «❓ راهنما» (normal guide). «📦 اعلام موجودی» stays stock-only.

access_gate (handler group -1) stops every non-manager update
outside that allowlist before any other handler runs: manager
sections, alerts, login code, products/matching, low-stock and the
daily report never reach a non-manager. Authorization comes only
from the hardcoded allowlists in admins.py, never the users table.
"""
from __future__ import annotations

from telegram import KeyboardButton, ReplyKeyboardMarkup, Update
from telegram.ext import ApplicationHandlerStop, ContextTypes

import admins
from admins import is_admin_chat, is_stock_chat
from config import settings
from db import get_stock_flow_state
from handlers.format import answer_query

STOCK_BUTTON = "📦 اعلام موجودی"
ORDERS_BUTTON = "🧾 سفارش‌ها"
HELP_BUTTON = "❓ راهنما"

_ORDERS_GUIDE = (
    "🧾 <b>سفارش‌ها</b> — سفارش‌های «برای ارسال» را می‌بینی: "
    "شمارش قلم و سفارش، و با زدن «جزئیات» هر سفارش، همه اقلامش "
    "با عکس، تعداد، قیمت به ریال و لینک دیجی‌کالا می‌آید.\n"
    "📄 <b>دانلود PDF</b> — در همان صفحه سفارش‌ها، گزارش PDF همه "
    "سفارش‌های باز با تفکیک تأمین‌نشده‌ها و تأمین‌شده‌ها و عکس و "
    "مشخصات تمام اقلام را می‌فرستد؛ دکمه‌های «📄 PDF تأمین‌نشده‌ها» "
    "و «📄 PDF تأمین‌شده‌ها» هم هر بخش را جدا می‌دهند؛ در "
    "جزئیات هر سفارش هم دکمه «📄 PDF این سفارش» فایل PDF همان یک "
    "سفارش با تمام اقلامش را می‌دهد.\n"
    "✅ <b>تأمین اقلام</b> — کنار هر قلم مشخص است «⏳ تأمین‌نشده» "
    "است یا «✅ تأمین‌شده»؛ مدیرها و میلاد می‌توانند در جزئیات "
    "سفارش هر قلم را جدا یا کل سفارش را با دکمه «✅ کل سفارش "
    "تأمین شد» علامت بزنند. فیلتر «⏳ تأمین‌نشده‌ها» فقط "
    "سفارش‌هایی را نشان می‌دهد که هنوز قلم تأمین‌نشده دارند؛ "
    "سفارش تازه خودکار تأمین‌نشده است.\n"
    "❓ <b>راهنما</b> — همین راهنما."
)

USER_GUIDE_TEXT = "❓ <b>راهنمای ربات</b>\n\n" + _ORDERS_GUIDE

STOCK_GUIDE_TEXT = (
    "❓ <b>راهنمای ربات</b>\n\n"
    "📦 <b>اعلام موجودی</b> — هر کالایی که در دیجی‌کالا تایید شود و "
    "هنوز تنوع نداشته باشد، دانه‌دانه اینجا می‌آید: عکس، عنوان، "
    "لینک دیجی‌کالا و قیمت فروش را می‌بینی و موجودی را اعلام "
    "می‌کنی. موجودی پیش‌فرض ۱۰ تاست؛ با دکمه‌های کم‌وزیاد یا "
    "نوشتن عدد (فارسی یا انگلیسی) تغییرش بده، قیمت را هم اگر "
    "اشتباه بود با «✏️ اصلاح قیمت» درست کن، بعد «✅ تایید موجودی» "
    "را بزن. اگر موجودی نداری «❌ موجودی ندارم» و اگر خواستی "
    "بعداً برگردی «⏭ بعدی».\n"
    + _ORDERS_GUIDE
)

USER_WELCOME_TEXT = (
    "سلام! ربات «پیام‌های دیجی‌کالا» — فروشگاه سنگستوون 👋\n\n"
    + USER_GUIDE_TEXT
)

STOCK_WELCOME_TEXT = (
    "سلام! 👋\n\n" + STOCK_GUIDE_TEXT
)


def platform_of(context) -> str:
    try:
        return context.bot_data.get("platform", "telegram")
    except Exception:
        return "telegram"


def chat_id_of(update) -> int | None:
    chat = getattr(update, "effective_chat", None)
    if chat is not None and getattr(chat, "id", None) is not None:
        return int(chat.id)
    query = getattr(update, "callback_query", None)
    if query is not None:
        qchat = getattr(getattr(query, "message", None), "chat", None)
        if qchat is not None and getattr(qchat, "id", None) is not None:
            return int(qchat.id)
    user = getattr(update, "effective_user", None)
    return int(user.id) if user is not None and getattr(user, "id", None) else None


def role_of(update, context) -> str:
    """'manager' | 'stock' | 'user' for this update's chat."""
    platform, chat_id = platform_of(context), chat_id_of(update)
    if is_admin_chat(platform, chat_id):
        return "manager"
    if admins.STOCK_CONFIRMATION_ENABLED and is_stock_chat(platform, chat_id):
        return "stock"
    return "user"


def is_manager(update, context) -> bool:
    return role_of(update, context) == "manager"


def can_mark_procurement(update, context) -> bool:
    """v1.11.0: managers + Milad (STOCK_USERS) may mark order
    items procured; other non-managers only see the status.
    Independent of STOCK_CONFIRMATION_ENABLED — Milad's role is
    'user' while that flow is disabled, but marking is his job."""
    if is_manager(update, context):
        return True
    return is_stock_chat(platform_of(context), chat_id_of(update))


def user_keyboard() -> ReplyKeyboardMarkup:
    """A normal (non-manager) user's whole menu."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(ORDERS_BUTTON), KeyboardButton(HELP_BUTTON)]],
        resize_keyboard=True, is_persistent=True)


def stock_keyboard() -> ReplyKeyboardMarkup:
    """Milad's menu: stock confirmation + the non-manager buttons."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(STOCK_BUTTON)],
         [KeyboardButton(ORDERS_BUTTON), KeyboardButton(HELP_BUTTON)]],
        resize_keyboard=True, is_persistent=True)


def keyboard_for_role(role: str) -> ReplyKeyboardMarkup:
    return stock_keyboard() if role == "stock" else user_keyboard()


def guide_for_role(role: str) -> str:
    return STOCK_GUIDE_TEXT if role == "stock" else USER_GUIDE_TEXT


def welcome_for_role(role: str) -> str:
    return STOCK_WELCOME_TEXT if role == "stock" else USER_WELCOME_TEXT


async def access_gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Group -1 gate. Managers pass untouched. A non-manager may
    only /start, /help, /orders, /order, tap «🧾 سفارش‌ها» /
    «❓ راهنما», and use orders:/user: callbacks (validated again
    inside the orders handler: «برای ارسال» only, no Basalam
    button). The stock user additionally keeps /cancel, the
    «📦 اعلام موجودی» button, stock: callbacks and typed numbers
    while a card is open. Everything else is stopped here with
    the role's own keyboard."""
    role = role_of(update, context)
    if not admins.STOCK_CONFIRMATION_ENABLED:
        # v1.9.1: stock flow disabled for everyone, managers too.
        _q = getattr(update, "callback_query", None)
        if _q is not None and (_q.data or "").startswith("stock:"):
            answer_query(_q, "این بخش برای شما فعال نیست.")
            raise ApplicationHandlerStop
    if role == "manager":
        return
    query = getattr(update, "callback_query", None)
    if query is not None:
        data = query.data or ""
        if data.startswith(("orders:", "user:")):
            return
        if role == "stock" and data.startswith("stock:"):
            return
        answer_query(query, "این بخش برای شما فعال نیست.")
        raise ApplicationHandlerStop
    message = getattr(update, "effective_message", None)
    text = (getattr(message, "text", None) or "").strip()
    if text.startswith("/"):
        command = text.split()[0].split("@")[0].lower()
        allowed = {"/start", "/help", "/orders", "/order"}
        if role == "stock":
            allowed.add("/cancel")
        if command in allowed:
            return
    elif text in (ORDERS_BUTTON, HELP_BUTTON):
        return
    elif role == "stock" and text == STOCK_BUTTON:
        return
    elif role == "stock" and text:
        flow = await get_stock_flow_state(
            settings.database_path, platform_of(context),
            chat_id_of(update) or 0)
        if flow and flow.get("dkp"):
            return  # typed stock/price or «لغو» — stock text handler
    if message is not None:
        try:
            await message.reply_text(
                "این بخش برای شما فعال نیست؛ از دکمه‌های پایین استفاده کن.",
                reply_markup=keyboard_for_role(role))
        except Exception:
            pass
    raise ApplicationHandlerStop
