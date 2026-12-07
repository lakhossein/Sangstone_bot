"""Main menu + «➕ بیشتر» menu. Persian UI throughout.

UI v1.1.0: the main menu is a persistent REPLY keyboard — the most-used
features on the first screen, 2 taps max to any core feature. Every
submenu ends with «🔄 به‌روزرسانی» / «🏠 منوی اصلی». Replies use the
shared formatting in handlers/format.py (bold titles, tables, freshness
line). No version information is shown in the bot: version changes
happen only from the main chat (VERSION file / rollback.sh on this VM).
"""
from __future__ import annotations

from types import SimpleNamespace

from telegram import (
    InlineKeyboardButton,
    InlineKeyboardMarkup,
    KeyboardButton,
    ReplyKeyboardMarkup,
    Update,
)
from telegram.ext import ContextTypes

from config import settings

MAIN_TEXT = (
    "سلام! ربات «پیام‌های دیجی‌کالا» — فروشگاه سنگستوون 👋\n"
    "از اینجا پیام‌های دیجی‌کالا، سوال مشتری‌ها، پیشنهاد قیمت، تسویه و تحلیل فروش را دنبال کن.\n"
    "پاسخ‌ها از دیتابیس خوانده می‌شوند؛ یعنی لحظه‌ای و بدون انتظار."
)

# Capability guide (v1.1.0 only — no removed features: no manual orders,
# no version change, no price change, no discount creation, no returns,
# no search-ads, no seller level, no bundles). One shared text: /start
# sends WELCOME_TEXT (welcome + guide) and «❓ راهنما» sends GUIDE_TEXT,
# so the two never drift. No dates in the guide; any date shown
# elsewhere in the bot is Shamsi.
GUIDE_TEXT = (
    "❓ <b>راهنمای ربات</b>\n\n"
    "📦 <b>سفارش‌ها</b> — فهرست و جزئیات سفارش‌ها: /orders\n"
    "❓ <b>سوال‌های مشتری</b> — سوال‌های بی‌پاسخ + پیش‌نویس پاسخ: /questions\n"
    "💡 <b>پیشنهاد قیمت</b> — فقط پیشنهاد است؛ قیمت هیچ کالایی تغییر نمی‌کند: /suggest\n"
    "📊 <b>تحلیل‌ها</b> — فروش، پیش‌بینی، سود و کالاهای ترند: /analytics\n"
    "🎯 <b>هدف ماهانه</b> — هدف فروش ماه را بگذار و پیشرفت را ببین: /goal\n"
    "💰 <b>تسویه‌ها</b> — تسویه بعدی و اختلاف مبلغ: /settlement\n"
    "🛒 <b>سفارش مجدد</b> — پیشنهاد شارژ کالا بر اساس فروش و موجودی: /reorder\n"
    "🔄 <b>به‌روزرسانی</b> — تازه‌کردن داده‌ها از دیجی‌کالا: /refresh\n"
    "💡 <b>درخواست فیچر</b> — ایده یا قابلیت جدید بخواه: /feature\n"
    "📅 <b>گزارش هفتگی</b> — هر شنبه ساعت ۹ صبح به‌صورت خودکار می‌آید\n"
    "🔐 <b>کد ورود دیجی‌کالا</b> — فقط وقتی خودت بخواهی، جیمیل بررسی می‌شود: /logincode"
    # NOTE: no voice-transcription line — transcription is BLOCKED
    # (Muse cannot hear audio files; see handlers/voice.py), so it is
    # not listed as a working capability.
)

WELCOME_TEXT = (
    "سلام! ربات «پیام‌های دیجی‌کالا» — فروشگاه سنگستوون 👋\n"
    "پاسخ‌ها از دیتابیس خوانده می‌شوند؛ یعنی لحظه‌ای و بدون انتظار.\n\n"
    + GUIDE_TEXT
)

MORE_PAGES: list[list[tuple[str, str]]] = [
    # page 1
    [
        ("📦 سفارش‌ها", "more:orders"),
        ("💡 پیشنهاد قیمت", "more:suggest"),
        ("📊 تحلیل‌ها", "more:analytics"),
        ("❓ سوال‌های مشتری", "more:questions"),
        ("💰 تسویه‌ها", "more:settlement"),
    ],
    # page 2
    [
        ("🛒 سفارش مجدد", "more:reorder"),
        ("🎯 هدف فروش ماهانه", "more:goal"),
        ("💡 درخواست فیچر", "more:feature"),
        ("📅 گزارش هفتگی", "more:weekly"),
    ],
    # page 3
    [
        ("🎙 پیام صوتی", "more:voice"),
        ("🔐 کد ورود دیجی‌کالا", "more:logincode"),
        ("❓ راهنما", "more:help"),
    ],
]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📦 سفارش‌ها"), KeyboardButton("❓ سوال‌های مشتری")],
            [KeyboardButton("💡 پیشنهاد قیمت"), KeyboardButton("📊 تحلیل‌ها")],
            [KeyboardButton("🎯 هدف"), KeyboardButton("💰 تسویه‌ها")],
            [KeyboardButton("🛒 سفارش مجدد"), KeyboardButton("🔄 به‌روزرسانی")],
            [KeyboardButton("➕ بیشتر")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


def more_menu_keyboard(page: int) -> InlineKeyboardMarkup:
    page = max(1, min(3, page))
    rows = [[InlineKeyboardButton(label, callback_data=cb)] for label, cb in MORE_PAGES[page - 1]]
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"more:page:{page-1}"))
    nav.append(InlineKeyboardButton(f"صفحه {page} از ۳", callback_data="noop"))
    if page < 3:
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"more:page:{page+1}"))
    rows.append(nav)
    rows.append([InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Every /start (not only the first) sends a welcome + the full
    capability guide, then shows the main menu keyboard."""
    user = update.effective_user
    if user:
        from db import upsert_user
        platform = context.application.bot_data.get("platform", "telegram")
        await upsert_user(settings.database_path, user.id, platform, user.username, user.first_name)
    await update.message.reply_text(WELCOME_TEXT, reply_markup=main_menu_keyboard(), parse_mode="HTML")


async def _run_simple_command(fn, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Run a plain (non-conversation) command handler from an inline
    callback: the handler only needs update.message / effective_user."""
    query = update.callback_query
    shim = SimpleNamespace(message=query.message, effective_user=query.from_user,
                           callback_query=query, effective_chat=query.message.chat)
    context.args = []
    await fn(shim, context)


async def more_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data == "more:home":
        await query.edit_message_text("منوی اصلی ⬇️")
        await query.message.reply_text(MAIN_TEXT, reply_markup=main_menu_keyboard())
        return
    if data.startswith("more:page:"):
        page = int(data.rsplit(":", 1)[1])
        await query.edit_message_text(f"➕ بیشتر — صفحه {page} از ۳", reply_markup=more_menu_keyboard(page))
        return
    # Section shortcuts — open the section itself, not just a description.
    from handlers import analytics, buyer_questions, goal, logincode, orders, reorder, settlement, suggest
    sections = {
        "more:orders": orders.orders_command,
        "more:questions": buyer_questions.questions_command,
        "more:settlement": settlement.settlement_command,
        "more:reorder": reorder.reorder_command,
        "more:goal": goal.goal_command,
        "more:analytics": analytics.analytics_command,
        "more:suggest": suggest.suggest_command,
        "more:logincode": logincode.logincode_command,
    }
    if data in sections:
        await query.edit_message_text("در حال باز کردن…")
        await _run_simple_command(sections[data], update, context)
        return
    if data == "more:feature":
        await query.edit_message_text(
            "💡 <b>درخواست فیچر</b>\n\nدرخواستی که داری را با دستور /feature بفرست؛ در ربات ثبت می‌شود.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    if data == "more:weekly":
        await query.edit_message_text(
            "📅 <b>گزارش هفتگی</b>\nهر شنبه ساعت ۹ صبح (به وقت تهران) به‌صورت خودکار ارسال می‌شود.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    if data == "more:voice":
        await query.edit_message_text(
            "🎙 <b>پیام صوتی</b>\n\nپیام صوتی‌ات ذخیره می‌شود، اما رونویسی فارسی آن فعلاً ممکن نیست؛ "
            "Muse نمی‌تواند فایل صوتی را مستقیم بشنود و سرویس رونویسی ابری هم هنوز وصل نیست.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    if data == "more:help":
        # Same GUIDE_TEXT as /start — the two never drift.
        await query.edit_message_text(
            GUIDE_TEXT,
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    await query.edit_message_text("منوی اصلی", reply_markup=more_menu_keyboard(1))
