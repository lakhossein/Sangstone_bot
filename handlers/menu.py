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
    "از اینجا پیام‌های دیجی‌کالا، سوال مشتری‌ها، پیشنهاد قیمت، تسویه و تحلیل فروش را دنبال کن.\n"
    "پاسخ‌ها از دیتابیس خوانده می‌شوند؛ یعنی لحظه‌ای و بدون انتظار."
)

# Capability guide (current version only — no removed features: no manual orders,
# no version change, no price change, no discount creation, no returns,
# no search-ads, no seller level, no bundles). One shared text: /start
# sends WELCOME_TEXT (welcome + guide) and «❓ راهنما» sends GUIDE_TEXT,
# so the two never drift. No dates in the guide; any date shown
# elsewhere in the bot is Shamsi.
GUIDE_TEXT = (
    "❓ <b>راهنمای ربات</b>\n\n"
    "📦 <b>سفارش‌ها</b> — فهرست و جزئیات سفارش‌ها؛ در جزئیات هر سفارش، دکمه «اطلاعات در باسلام» عکس، عنوان و قیمت همان کالا در باسلام را نشان می‌دهد؛ دکمه «گزارش PDF سفارش‌های باز» همه سفارش‌های باز و اقلامشان را در یک فایل PDF می‌فرستد و در جزئیات هر سفارش، دکمه «📄 PDF این سفارش» فایل PDF همان یک سفارش با تمام اقلامش را می‌دهد: /orders\n"
    "🗂 <b>محصولات</b> — همه کالاهای دیجی‌کالا بر اساس وضعیت؛ در جزئیات هر کالا عکسش در دیجی‌کالا دیده می‌شود؛ بدون‌تطبیق‌ها را فیلتر کن و با فرستادن لینک باسلام همان‌جا تطبیق بده؛ اگر موجودی تنوعی کمتر از ۳ شود هشدار موجودی کم می‌آید: /products\n"
    "❓ <b>سوال‌های مشتری</b> — سوال‌های بی‌پاسخ + پیش‌نویس پاسخ: /questions\n"
    "💡 <b>پیشنهاد قیمت</b> — فقط پیشنهاد است؛ قیمت هیچ کالایی تغییر نمی‌کند: /suggest\n"
    "📊 <b>تحلیل‌ها</b> — فروش، پیش‌بینی، سود و کالاهای ترند: /analytics\n"
    "🎯 <b>هدف ماهانه</b> — هدف فروش ماه را بگذار و پیشرفت را ببین: /goal\n"
    "💰 <b>تسویه‌ها</b> — تسویه بعدی: /settlement\n"
    "🛒 <b>سفارش مجدد</b> — پیشنهاد شارژ کالا بر اساس فروش و موجودی: /reorder\n"
    "🔄 <b>تازه‌کردن</b> — تازه‌کردن داده‌ها از دیجی‌کالا: /refresh\n"
    "📝 <b>درخواست فیچر</b> — ایده یا قابلیت جدید بخواه: /feature\n"
    "📅 <b>گزارش هفتگی</b> — هر شنبه ساعت ۹ صبح به‌صورت خودکار می‌آید\n"
    "📦 <b>اعلام موجودی</b> — کالای تاییدشدهٔ بدون تنوع اول برای کاربر اعلام موجودی می‌رود تا موجودی و قیمت را تایید کند، بعد تنوعش ثبت می‌شود؛ صف و تصمیم‌ها در صفحه «محصولات» دیده می‌شود\n"
    "📊 <b>گزارش روزانه محصولات</b> — هر روز ساعت ۹ صبح تغییرات وضعیت محصولات (جدیدها، تاییدشده‌ها و …) به‌صورت خودکار می‌آید\n"
    "🔐 <b>کد ورود دیجی‌کالا</b> — فقط وقتی خودت بخواهی، جیمیل بررسی می‌شود: /logincode — اگر کسی در ربات درخواست کد بدهد، کد به‌صورت خودکار خوانده و برایش فرستاده می‌شود؛ اگر ارسال خودکار انجام نشد، مدیرها خبر می‌شوند و کد را برایش می‌فرستند"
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
    # page 1 — same order as the main menu (v1.1.2, audit P2-11):
    # orders, questions, suggest, analytics, settlement.
    [
        ("📦 سفارش‌ها", "more:orders"),
        ("❓ سوال‌های مشتری", "more:questions"),
        ("💡 پیشنهاد قیمت", "more:suggest"),
        ("📊 تحلیل‌ها", "more:analytics"),
        ("💰 تسویه‌ها", "more:settlement"),
    ],
    # page 2 — 📝 for feature (v1.1.2: 💡 belongs to suggest only).
    [
        ("🛒 سفارش مجدد", "more:reorder"),
        ("🎯 هدف فروش ماهانه", "more:goal"),
        ("📝 درخواست فیچر", "more:feature"),
        ("📅 گزارش هفتگی", "more:weekly"),
    ],
    # page 3 — voice row REMOVED in v1.1.1 (audit M11): transcription is
    # ON HOLD and the row advertised a broken feature.
    # 📖 for help (v1.1.2: ❓ belongs to questions only).
    [
        ("🔐 کد ورود دیجی‌کالا", "more:logincode"),
        ("📖 راهنما", "more:help"),
    ],
]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    # v1.2.6: «🔐 کد ورود دیجی‌کالا» is row 2, full width, one tap from
    # /start (was 4 taps: بیشتر → بعدی → بعدی → logincode). Orders stays
    # row 1 — the orders-first layout is untouched. The label is wired
    # already (handlers/text_menu.py:35), so no dispatch change.
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📦 سفارش‌ها"), KeyboardButton("❓ سوال‌های مشتری")],
            [KeyboardButton("🔐 کد ورود دیجی‌کالا")],
            [KeyboardButton("🗂 محصولات")],
            [KeyboardButton("💡 پیشنهاد قیمت"), KeyboardButton("📊 تحلیل‌ها")],
            [KeyboardButton("🎯 هدف فروش"), KeyboardButton("💰 تسویه‌ها")],
            [KeyboardButton("🛒 سفارش مجدد"), KeyboardButton("🔄 تازه‌کردن")],
            [KeyboardButton("➕ بیشتر")],
        ],
        resize_keyboard=True,
        is_persistent=True,
    )


# Inline version of the main menu (v1.1.2, audit P0-1): the inline
# «🏠 منوی اصلی» button must edit in place, and edit_message_text
# only accepts an InlineKeyboardMarkup — the old code passed the
# ReplyKeyboardMarkup here and Telegram rejected the edit. Same 10
# actions, same order, as inline callbacks. v1.2.6: logincode is row 2
# here too (same one-tap placement as the reply keyboard).
HOME_INLINE: list[list[tuple[str, str]]] = [
    [("📦 سفارش‌ها", "more:orders"), ("❓ سوال‌های مشتری", "more:questions")],
    [("🔐 کد ورود دیجی‌کالا", "more:logincode")],
    [("🗂 محصولات", "more:products")],
    [("💡 پیشنهاد قیمت", "more:suggest"), ("📊 تحلیل‌ها", "more:analytics")],
    [("🎯 هدف فروش", "more:goal"), ("💰 تسویه‌ها", "more:settlement")],
    [("🛒 سفارش مجدد", "more:reorder"), ("🔄 تازه‌کردن", "refresh:now")],
    [("➕ بیشتر", "more:page:1")],
]


def home_inline_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(label, callback_data=cb) for label, cb in row]
         for row in HOME_INLINE])


def more_menu_keyboard(page: int) -> InlineKeyboardMarkup:
    # v1.1.1: page indicator is plain text in the message (audit M1) —
    # the middle «صفحه N از ۳» button was a dead noop button.
    page = max(1, min(3, page))
    rows = [[InlineKeyboardButton(label, callback_data=cb)] for label, cb in MORE_PAGES[page - 1]]
    nav = []
    if page > 1:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"more:page:{page-1}"))
    if page < 3:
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
    from handlers.access import keyboard_for_role, role_of, welcome_for_role
    role = role_of(update, context)
    if role != "manager":
        # v1.9.0: non-managers get the normal welcome/guide and
        # only their own buttons — never the manager guide/menu.
        await update.message.reply_text(
            welcome_for_role(role), reply_markup=keyboard_for_role(role),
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

    from handlers.access import guide_for_role, keyboard_for_role, role_of
    _role = role_of(update, context)
    if _role != "manager" and data in ("more:home", "more:help"):
        await query.message.reply_text(
            guide_for_role(_role) if data == "more:help"
            else "منوی اصلی — یک گزینه را انتخاب کن.",
            reply_markup=keyboard_for_role(_role), parse_mode="HTML")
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
        await _say_text(f"➕ بیشتر — صفحه {page} از ۳", more_menu_keyboard(page))
        return
    # Section shortcuts — open the section itself, not just a description.
    from handlers import analytics, buyer_questions, goal, logincode, orders, products, reorder, settlement, suggest
    sections = {
        "more:orders": orders.orders_command,
        "more:products": products.products_command,
        "more:questions": buyer_questions.questions_command,
        "more:settlement": settlement.settlement_command,
        "more:reorder": reorder.reorder_command,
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
    if data == "more:weekly":
        await _say_text(
            "📅 <b>گزارش هفتگی</b>\nهر شنبه ساعت ۹ صبح (به وقت تهران) به‌صورت خودکار ارسال می‌شود.",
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
    from handlers.access import guide_for_role, keyboard_for_role, role_of
    role = role_of(update, context)
    if role != "manager":
        await update.message.reply_text(
            guide_for_role(role), reply_markup=keyboard_for_role(role),
            parse_mode="HTML")
        return
    await update.message.reply_text(GUIDE_TEXT, reply_markup=main_menu_keyboard(), parse_mode="HTML")


async def unknown_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """v1.1.1 (audit H6): unknown commands used to get no reply at all.
    (Non-manager chats never reach here — access_gate stops them.)"""
    await update.message.reply_text(
        "این دستور را نمی‌شناسم. از منوی اصلی یک گزینه را انتخاب کن، یا /help را بزن.",
        reply_markup=main_menu_keyboard(),
    )


async def user_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """v1.9.0 inline home/help for non-manager screens: sends the
    role's reply keyboard (an inline edit cannot carry one)."""
    from handlers.access import guide_for_role, keyboard_for_role, role_of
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
            guide_for_role(role), reply_markup=keyboard_for_role(role),
            parse_mode="HTML")
        return
    await query.message.reply_text(
        "منوی اصلی — یک گزینه را انتخاب کن.",
        reply_markup=keyboard_for_role(role))
