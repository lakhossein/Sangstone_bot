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
# v1.23.0: Milad + managers only (seller 2026-12-22).
PHOTO_ISSUES_BUTTON = "🖼 عکس‌های مشکل‌دار"
# v1.25.0: Basalam-only analytics — Milad + managers only
# (seller 2026-12-22: Milad sees ONLY Basalam analytics).
BASALAM_ANALYTICS_BUTTON = "📊 تحلیل باسلام"

_BASALAM_ANALYTICS_GUIDE = (
    "📊 <b>تحلیل باسلام</b>\n"
    "• تحلیل فروشگاه جواهری مسیح: پرفروش‌ها، رکود، قیمت راکد، "
    "تغییر قیمت، موجودی، تخفیف و امتیاز سلامت کالا\n"
    "• گزارش صبحگاهی هر روز حدود ساعت ۹ و گزارش عمیق شنبه‌ها\n"
    "• هشدارها سقف دارند: حداکثر یک پیام تجمیعی در روز با "
    "حداکثر ۵ مورد مهم‌تر؛ بقیه در «هشدارها»ی همین بخش است و با "
    "«دیده شد» ساکت می‌شود\n\n"
)

_ORDERS_GUIDE = (
    "🧾 <b>سفارش‌ها</b>\n"
    "• سفارش‌های «برای ارسال» با شمارش قلم و سفارش\n"
    "• جزئیات هر سفارش: همه اقلام با عکس، تعداد، قیمت ریال و لینک دیجی‌کالا\n\n"
    "📄 <b>دانلود PDF</b>\n"
    "• PDF همه سفارش‌های باز با تفکیک تأمین‌نشده/تأمین‌شده\n"
    "• «📄 PDF تأمین‌نشده‌ها» و «📄 PDF تأمین‌شده‌ها» جدا\n"
    "• در جزئیات هر سفارش: «📄 PDF این سفارش»\n\n"
    "✅ <b>تأمین اقلام</b>\n"
    "• کنار هر قلم: «⏳ تأمین‌نشده» یا «✅ تأمین‌شده»\n"
    "• مدیرها و میلاد تکی یا کل سفارش را علامت می‌زنند\n"
    "• فیلترهای «⏳ تأمین‌نشده‌ها» و «✅ تأمین‌شده‌ها» بالای فهرست سفارش‌ها\n"
    "• کنار شماره هر سفارش وضعیت تأمینش نوشته شده و سفارش تازه خودکار تأمین‌نشده است\n\n"
    "❓ <b>راهنما</b> — همین راهنما."
)

_PHOTO_ISSUES_GUIDE = (
    "🖼 <b>عکس‌های مشکل‌دار</b>\n"
    "• کالاهایی که هیچ عکس باسلامشان برای عکس اصلی قابل‌قبول "
    "نیست (بدون عکس جدا شمرده می‌شود)\n"
    "• بدترین امتیاز اول؛ برای هر کالا موجودی باسلام، تعداد عکس، "
    "بهترین امتیاز، مشکل اصلی، «📷 عکس درست» و لینک باسلام\n"
    "• دو فیلتر با هم کار می‌کنند: موجودی باسلام (همه / زیر ۵ / "
    "دقیقاً ۵ / بالای ۵) و دلیل مشکل عکس (همه دلیل‌ها / بدون عکس / "
    "تک‌عکس / پس‌زمینه بد / دست/مدل / بریده/قاب‌بندی / چند کالا / "
    "کیفیت/نور / متن/کلاژ / عکس تازه لازم)؛ روی هر دکمه تعدادش "
    "نوشته شده و یک کالا ممکن است در چند دلیل شمرده شود\n\n"
)

USER_GUIDE_TEXT = ("❓ <b>راهنمای ربات</b>\n"
                   "──────────────────\n\n" + _ORDERS_GUIDE)

STOCK_GUIDE_TEXT = (
    "❓ <b>راهنمای ربات</b>\n"
    "──────────────────\n\n"
    "📦 <b>اعلام موجودی</b> — هر کالایی که در دیجی‌کالا تایید شود و "
    "هنوز تنوع نداشته باشد، دانه‌دانه اینجا می‌آید: عکس، عنوان، "
    "لینک دیجی‌کالا و قیمت فروش را می‌بینی و موجودی را اعلام "
    "می‌کنی. موجودی پیش‌فرض ۱۰ تاست؛ با دکمه‌های کم‌وزیاد یا "
    "نوشتن عدد (فارسی یا انگلیسی) تغییرش بده، قیمت را هم اگر "
    "اشتباه بود با «✏️ اصلاح قیمت» درست کن، بعد «✅ تایید موجودی» "
    "را بزن. اگر موجودی نداری «❌ موجودی ندارم» و اگر خواستی "
    "بعداً برگردی «⏭ بعدی».\n\n"
    + _PHOTO_ISSUES_GUIDE + _BASALAM_ANALYTICS_GUIDE
    + _ORDERS_GUIDE
)

# v1.23.0: Milad while stock confirmation is disabled — normal user
# guide + photo-issues section (he is NOT a manager and the stock
# section stays out while that flow is off).
MILAD_GUIDE_TEXT = ("❓ <b>راهنمای ربات</b>\n"
                    "──────────────────\n\n"
                    + _PHOTO_ISSUES_GUIDE + _BASALAM_ANALYTICS_GUIDE
                    + _ORDERS_GUIDE)
MILAD_WELCOME_TEXT = (
    "سلام! ربات «پیام‌های دیجی‌کالا» — فروشگاه سنگستوون 👋\n\n"
    + MILAD_GUIDE_TEXT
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


async def deny_non_manager(update, context) -> bool:
    """Internal sensitive-handler check (v1.16.7 review P0).

    Defense in depth behind access_gate: returns True (caller must
    stop) for every non-manager, answering only the generic denial
    with the role's own keyboard — never manager data."""
    if is_manager(update, context):
        return False
    role = role_of(update, context)
    query = getattr(update, "callback_query", None)
    if query is not None:
        answer_query(query, "این بخش برای شما فعال نیست.")
    else:
        message = getattr(update, "effective_message", None)
        if message is not None:
            try:
                await message.reply_text(
                    "این بخش برای شما فعال نیست؛ از دکمه‌های پایین استفاده کن.",
                    reply_markup=keyboard_for_chat(update, context))
            except Exception:
                pass
    return True


def manager_only(fn):
    """Wrap a sensitive handler: non-managers never reach it."""
    import functools

    @functools.wraps(fn)
    async def _wrapped(update, context, *args, **kwargs):
        if await deny_non_manager(update, context):
            return None
        return await fn(update, context, *args, **kwargs)
    return _wrapped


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
    """Milad's menu: stock confirmation + photo issues + the
    non-manager buttons."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(STOCK_BUTTON)],
         [KeyboardButton(PHOTO_ISSUES_BUTTON),
          KeyboardButton(BASALAM_ANALYTICS_BUTTON)],
         [KeyboardButton(ORDERS_BUTTON), KeyboardButton(HELP_BUTTON)]],
        resize_keyboard=True, is_persistent=True)


def milad_keyboard() -> ReplyKeyboardMarkup:
    """v1.23.0: Milad while stock confirmation is disabled — orders,
    photo issues and help; never the manager menu.
    v1.25.0: + Basalam-only analytics."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(ORDERS_BUTTON), KeyboardButton(HELP_BUTTON)],
         [KeyboardButton(PHOTO_ISSUES_BUTTON),
          KeyboardButton(BASALAM_ANALYTICS_BUTTON)]],
        resize_keyboard=True, is_persistent=True)


def is_milad(update, context) -> bool:
    return is_stock_chat(platform_of(context), chat_id_of(update))


def keyboard_for_chat(update, context) -> ReplyKeyboardMarkup:
    """Role keyboard for this exact chat: Milad keeps his photo-issues
    button even while his role is 'user' (stock flow disabled)."""
    role = role_of(update, context)
    if role == "stock":
        return stock_keyboard()
    if role != "manager" and is_milad(update, context):
        return milad_keyboard()
    return user_keyboard()


def guide_for_chat(update, context) -> str:
    role = role_of(update, context)
    if role == "stock":
        return STOCK_GUIDE_TEXT
    if role != "manager" and is_milad(update, context):
        return MILAD_GUIDE_TEXT
    return USER_GUIDE_TEXT


def welcome_for_chat(update, context) -> str:
    role = role_of(update, context)
    if role == "stock":
        return STOCK_WELCOME_TEXT
    if role != "manager" and is_milad(update, context):
        return MILAD_WELCOME_TEXT
    return USER_WELCOME_TEXT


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
        if data.startswith("photoissues:") and is_milad(update, context):
            return
        if data.startswith("basalamanalytics:") and is_milad(update, context):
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
        if is_milad(update, context):
            allowed.add("/basalam")
        if role == "stock":
            allowed.add("/cancel")
        if command in allowed:
            return
    elif text in (ORDERS_BUTTON, HELP_BUTTON):
        return
    elif text == PHOTO_ISSUES_BUTTON and is_milad(update, context):
        return
    elif text == BASALAM_ANALYTICS_BUTTON and is_milad(update, context):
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
                reply_markup=keyboard_for_chat(update, context))
        except Exception:
            pass
    raise ApplicationHandlerStop
