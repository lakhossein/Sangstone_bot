"""Main menu + «➕ بیشتر» menu. Persian UI throughout.

UI v1.1.0: the main menu is a persistent REPLY keyboard — the most-used
features on the first screen, 2 taps max to any core feature. Every
submenu ends with «🔄 تازه‌کردن» / «🏠 منوی اصلی». Replies use the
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
from handlers.format import answer_query

from config import settings

MAIN_TEXT = (
    "سلام! ربات «پیام‌های دیجی‌کالا» — فروشگاه سنگستوون 👋\n"
    "از اینجا پیام‌های دیجی‌کالا، سوال مشتری‌ها، بررسی قیمت، تسویه و تحلیل فروش را دنبال کن.\n"
    "پاسخ‌ها از دیتابیس خوانده می‌شوند؛ یعنی لحظه‌ای و بدون انتظار."
)

# Capability guide (current version only — no removed features: no manual orders,
# no version change, no price change, no discount creation, no returns,
# no search-ads, no seller level, no bundles). One shared text: /start
# sends WELCOME_TEXT (welcome + guide) and «❓ راهنما» sends GUIDE_TEXT,
# so the two never drift. No dates in the guide; any date shown
# elsewhere in the bot is Shamsi.
GUIDE_TEXT = (
    "❓ <b>راهنمای ربات</b>\n"
    "──────────────────\n\n"
    "📦 <b>سفارش‌ها</b> — /orders\n"
    "• فهرست و جزئیات سفارش‌ها، از جدیدترین به قدیمی‌ترین\n"
    "• در جزئیات: «اطلاعات در باسلام» و «📄 PDF این سفارش»\n"
    "• گزارش PDF سفارش‌های باز با تفکیک تأمین‌نشده/تأمین‌شده، و PDF جدا برای هر بخش\n"
    "• هر قلم وضعیت تأمین دارد؛ مدیرها و میلاد تکی یا کل سفارش را علامت می‌زنند\n"
    "• فیلترهای «⏳ تأمین‌نشده‌ها» و «✅ تأمین‌شده‌ها» بالای فهرست سفارش‌ها\n"
    "• کنار شماره هر سفارش وضعیت تأمینش نوشته شده است\n\n"
    "🗂 <b>محصولات</b> — /products\n"
    "• همه کالاها بر اساس وضعیت؛ در جزئیات هر کالا عکسش در دیجی‌کالا دیده می‌شود\n"
    "• فیلتر بدون‌تطبیق و تطبیق با فرستادن لینک باسلام\n"
    "• در جزئیات کالای بدون تطبیق، «💡 پیشنهادهای تطبیق» گزینه‌های نزدیک "
    "جواهری مسیح را به ترتیب احتمال نشان می‌دهد؛ عکس‌ها را مقایسه کن و انتخاب کن\n"
    "• هشدار موجودی کم وقتی موجودی تنوعی کمتر از ۳ شود\n\n"
    "🔐 <b>کد ورود دیجی‌کالا</b> — /logincode\n"
    "• فقط وقتی خودت بخواهی، جیمیل بررسی می‌شود\n"
    "• درخواست کد در ربات، خودکار خوانده و برای درخواست‌کننده فرستاده می‌شود\n\n"
    "❓ <b>سوال‌های مشتری</b> — /questions\n"
    "• سوال‌های بی‌پاسخ با پیش‌نویس پاسخ\n\n"
    "📊 <b>تحلیل‌ها</b> — /analytics\n"
    "• فروش، پیش‌بینی، سود و کالاهای ترند\n\n"
    "📊 <b>تحلیل باسلام</b> — /basalam\n"
    "• تحلیل فقط‌باسلام جواهری مسیح برای میلاد و مدیرها؛ گزارش "
    "صبحگاهی و هشدار سقف‌دار برای میلاد\n\n"
    "🖼 <b>عکس‌های مشکل‌دار</b>\n"
    "• کالاهایی که هیچ عکس باسلامشان برای عکس اصلی دیجی‌کالا "
    "قابل‌قبول نیست؛ همان فهرستی که میلاد می‌بیند\n"
    "• فیلتر ترکیبی موجودی باسلام (زیر ۵ / دقیقاً ۵ / بالای ۵) و "
    "دلیل مشکل عکس (بدون عکس، تک‌عکس، پس‌زمینه بد، دست/مدل و…)؛ "
    "برای هر کالا موجودی، تعداد عکس، مشکل اصلی و «📷 عکس درست» "
    "نوشته شده\n\n"
    "💡 <b>بررسی قیمت</b> — /priceaudit\n"
    "• فقط کالاهای مشکل‌دار قیمتی؛ قیمت هیچ کالایی تغییر نمی‌کند\n\n"
    "💰 <b>تسویه‌ها</b> — /settlement\n"
    "• تسویه بعدی و فهرست تسویه‌ها\n\n"
    "🎯 <b>هدف ماهانه</b> — /goal\n"
    "• هدف فروش ماه و پیشرفت آن\n\n"
    "🔄 <b>تازه‌کردن</b> — /refresh\n"
    "• تازه‌کردن داده‌ها از دیجی‌کالا\n\n"
    "📝 <b>درخواست فیچر</b> — /feature\n"
    "• ایده یا قابلیت جدید بخواه\n\n"
    "📊 <b>گزارش روزانه محصولات</b>\n"
    "• هر روز ساعت ۹ صبح تغییرات وضعیت محصولات می‌آید\n"
    "• شنبه‌ها بخش فروش هفتگی هم به همان گزارش اضافه می‌شود\n"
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
    # v1.10.1: «بیشتر» holds only what is NOT on the main menu
    # (feature request + help) — no duplicated main buttons.
    [
        ("📝 درخواست فیچر", "more:feature"),
        ("📖 راهنما", "more:help"),
    ],
]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    # v1.10.1: manager layout by importance (Ekhtesasi's order):
    # orders (full width, most important), products + login code,
    # customer questions + analytics, price audit + settlements,
    # sales goal + refresh, more. RTL: first in row = rightmost.
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📦 سفارش‌ها")],
            [KeyboardButton("🗂 محصولات"), KeyboardButton("🔐 کد ورود دیجی‌کالا")],
            [KeyboardButton("❓ سوال‌های مشتری"), KeyboardButton("📊 تحلیل‌ها")],
            [KeyboardButton("💡 بررسی قیمت"), KeyboardButton("💰 تسویه‌ها")],
            [KeyboardButton("🎯 هدف فروش"), KeyboardButton("🔄 تازه‌کردن")],
            [KeyboardButton("🖼 عکس‌های مشکل‌دار"),
             KeyboardButton("📊 تحلیل باسلام")],
            [KeyboardButton("➕ بیشتر")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


# Inline version of the main menu (v1.1.2, audit P0-1): the inline
# «🏠 منوی اصلی» button must edit in place, and edit_message_text
# only accepts an InlineKeyboardMarkup — the old code passed the
# ReplyKeyboardMarkup here and Telegram rejected the edit. Same
# actions, same order, as inline callbacks. v1.10.1: identical
# importance layout to the reply keyboard above.
HOME_INLINE: list[list[tuple[str, str]]] = [
    [("📦 سفارش‌ها", "more:orders")],
    [("🗂 محصولات", "more:products"), ("🔐 کد ورود دیجی‌کالا", "more:logincode")],
    [("❓ سوال‌های مشتری", "more:questions"), ("📊 تحلیل‌ها", "more:analytics")],
    [("💡 بررسی قیمت", "more:suggest"), ("💰 تسویه‌ها", "more:settlement")],
    [("🎯 هدف فروش", "more:goal"), ("🔄 تازه‌کردن", "refresh:now")],
    [("🖼 عکس‌های مشکل‌دار", "photoissues:all:all:0"),
     ("📊 تحلیل باسلام", "basalamanalytics:menu:-:0")],
    [("➕ بیشتر", "more:page:1")],
]


def home_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=cb) for label, cb in row]
         for row in HOME_INLINE])


def more_menu_keyboard(page: int) -> InlineKeyboardMarkup:
    # v1.1.1: page indicator is plain text in the message (audit M1) —
    # the middle page-indicator button was a dead noop button.
    page = max(1, min(len(MORE_PAGES), page))
    rows = [[InlineKeyboardButton(label, callback_data=cb)] for label, cb in MORE_PAGES[page - 1]]
    nav = []
    if page > 1:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"more:page:{page-1}"))
    if page < len(MORE_PAGES):
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"more:page:{page+1}"))
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    return InlineKeyboardMarkup(rows)


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Every /start (not only the first) sends a welcome + the
    capability guide for the chat's role (v1.9.0): managers the
    full guide + main menu, the stock user the normal guide with
    the stock section + his buttons, other users the normal guide
    + «🧾 سفارش‌ها»/«❓ راهنما»."""
    user = update.effective_user
    if user:
        from db import upsert_user
        from handlers.access import platform_of
        platform = platform_of(context)
        await upsert_user(settings.database_path, user.id, platform, user.username, user.first_name)
    from handlers.access import keyboard_for_chat, role_of, welcome_for_chat
    role = role_of(update, context)
    if role != "manager":
        # v1.9.0: non-managers get the normal welcome/guide and
        # only their own buttons — never the manager guide/menu.
        await update.message.reply_text(
            welcome_for_chat(update, context), reply_markup=keyboard_for_chat(update, context),
            parse_mode="HTML")
        return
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
    answer_query(query)
    data = query.data or ""
    # v1.2.2 (order images): Home / «بیشتر» buttons also sit under a
    # photo detail message, and edit_message_text fails on a photo.
    # Delete the photo and send the menu as a new text message.
    from handlers.format import delete_message_quietly, is_photo_message

    async def _say_text(text: str, markup) -> None:
        # v1.5.1: Home from an album detail's buttons message also
        # deletes the tracked album, so one tap visibly leaves.
        try:
            from handlers.orders import _delete_detail_album
            await _delete_detail_album(context, query)
        except Exception:
            pass
        if is_photo_message(query.message):
            await delete_message_quietly(query.message)
            await query.message.reply_text(text, reply_markup=markup, parse_mode="HTML")
        else:
            await query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")

    from handlers.access import guide_for_chat, keyboard_for_chat, role_of
    _role = role_of(update, context)
    if _role != "manager" and data in ("more:home", "more:help"):
        await query.message.reply_text(
            guide_for_chat(update, context) if data == "more:help"
            else "منوی اصلی — یک گزینه را انتخاب کن.",
            reply_markup=keyboard_for_chat(update, context), parse_mode="HTML")
        return
    if data == "more:home":
        # v1.1.2 (audit P0-1): edit in place with an INLINE keyboard —
        # the old code passed main_menu_keyboard() (ReplyKeyboardMarkup)
        # to edit_message_text and Telegram rejected the edit.
        await _say_text(
            "منوی اصلی سنگستوون — یک گزینه را انتخاب کن.",
            home_inline_keyboard(),
        )
        return
    if data.startswith("more:page:"):
        page = int(data.rsplit(":", 1)[1])
        await _say_text("➕ بیشتر", more_menu_keyboard(page))
        return
    # Section shortcuts — open the section itself, not just a description.
    from handlers import analytics, buyer_questions, goal, logincode, orders, products, settlement, suggest
    sections = {
        "more:orders": orders.orders_command,
        "more:products": products.products_command,
        "more:questions": buyer_questions.questions_command,
        "more:settlement": settlement.settlement_command,
        "more:goal": goal.goal_command,
        "more:analytics": analytics.analytics_command,
        "more:suggest": suggest.suggest_command,
        "more:logincode": logincode.logincode_command,
    }
    if data in sections:
        # v1.1.2 (audit P1-3): the old code edited this message to
        # «در حال باز کردن…» and left it as a permanent stub above the
        # section's new message. The stub is deleted after the section
        # opens — but ONLY when this message IS a «➕ بیشتر» menu:
        # scheduler alerts carry content and must not be deleted.
        # (Capture the text BEFORE editing it to «در حال باز کردن…».)
        was_more_menu = (query.message.text or "").startswith("➕ بیشتر")
        if is_photo_message(query.message):
            # v1.2.2: a photo message cannot be edited to
            # «در حال باز کردن…» — delete it and open the section
            # directly (no stub message left behind).
            await delete_message_quietly(query.message)
            await _run_simple_command(sections[data], update, context)
            return
        await query.edit_message_text("در حال باز کردن…")
        try:
            await _run_simple_command(sections[data], update, context)
        finally:
            try:
                if was_more_menu:
                    await query.message.delete()
            except Exception:
                pass
        return
    if data == "more:feature":
        await _say_text(
            "📝 <b>درخواست فیچر</b>\n\nدرخواستی که داری را با دستور /feature بفرست؛ در ربات ثبت می‌شود.",
            InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
        )
        return
    if data in ("more:weekly", "more:reorder"):
        # v1.10.0: removed features — old buttons in chat history
        # answer politely instead of dying silently.
        await _say_text(
            "این بخش حذف شده است. گزارش فروش هفتگی شنبه‌ها در گزارش روزانه ساعت ۹ صبح می‌آید.",
            InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
        )
        return
    if data == "more:help":
        # Same GUIDE_TEXT as /start — the two never drift.
        await _say_text(
            GUIDE_TEXT,
            InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
        )
        return
    await query.edit_message_text("منوی اصلی", reply_markup=more_menu_keyboard(1))


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """v1.1.1 (audit H6): /help used to get no reply at all.
    v1.9.0: manager guide and normal guide differ — each role
    gets its own text and keyboard."""
    from handlers.access import guide_for_chat, keyboard_for_chat, role_of
    role = role_of(update, context)
    if role != "manager":
        await update.message.reply_text(
            guide_for_chat(update, context), reply_markup=keyboard_for_chat(update, context),
            parse_mode="HTML")
        return
    await update.message.reply_text(GUIDE_TEXT, reply_markup=main_menu_keyboard(), parse_mode="HTML")


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """v1.1.1 (audit H6): unknown commands used to get no reply at all.
    (Non-manager chats never reach here — access_gate stops them.)"""
    from handlers.access import is_manager, keyboard_for_chat
    _kb = (main_menu_keyboard() if is_manager(update, context)
           else keyboard_for_chat(update, context))
    await update.message.reply_text(
        "این دستور را نمی‌شناسم. از منوی اصلی یک گزینه را انتخاب کن، یا /help را بزن.",
        reply_markup=_kb,
    )


async def user_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """v1.9.0 inline home/help for non-manager screens: sends the
    role's reply keyboard (an inline edit cannot carry one)."""
    from handlers.access import guide_for_chat, keyboard_for_chat, role_of
    from handlers.format import answer_query as _answer
    query = update.callback_query
    _answer(query)
    role = role_of(update, context)
    if role == "manager":
        await query.message.reply_text(
            "منوی اصلی سنگستوون — یک گزینه را انتخاب کن.",
            reply_markup=main_menu_keyboard())
        return
    if (query.data or "") == "user:help":
        await query.message.reply_text(
            guide_for_chat(update, context), reply_markup=keyboard_for_chat(update, context),
            parse_mode="HTML")
        return
    await query.message.reply_text(
        "منوی اصلی — یک گزینه را انتخاب کن.",
        reply_markup=keyboard_for_chat(update, context))
