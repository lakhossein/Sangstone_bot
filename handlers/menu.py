"""Main menu + 3-page «➕ بیشتر» menu. Persian UI throughout.

UI v1.0 (2026-12-07): the main menu is a persistent REPLY keyboard —
the most-used features on the first screen, 2 taps max to any core
feature. Every submenu ends with «🔄 به‌روزرسانی» / «🏠 منوی اصلی».
Inline «➕ بیشتر» pages still exist for the less-used features.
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
    "از اینجا پیام‌های دیجی‌کالا، سوال مشتری‌ها، قیمت، مرجوعی، تسویه و تحلیل فروش را دنبال کن.\n"
    "پاسخ‌ها از دیتابیس خوانده می‌شوند؛ یعنی لحظه‌ای و بدون انتظار."
)

MORE_PAGES: list[list[tuple[str, str]]] = [
    # page 1
    [
        ("📦 سفارش‌ها", "more:orders"),
        ("💰 قیمت و تخفیف", "more:price"),
        ("📊 تحلیل‌ها", "more:analytics"),
        ("❓ سوال‌های مشتری", "more:questions"),
        ("↩️ مرجوعی‌ها", "more:returns"),
    ],
    # page 2
    [
        ("🏅 سطح فروشنده", "more:level"),
        ("💰 تسویه‌ها", "more:settlement"),
        ("🛒 سفارش مجدد", "more:reorder"),
        ("🎯 هدف فروش ماهانه", "more:goal"),
    ],
    # page 3
    [
        ("💡 درخواست فیچر", "more:feature"),
        ("📅 گزارش هفتگی", "more:weekly"),
        ("🎙 پیام صوتی", "more:voice"),
        ("❓ راهنما", "more:help"),
    ],
]


def main_menu_keyboard() -> ReplyKeyboardMarkup:
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("📦 سفارش‌ها"), KeyboardButton("❓ سوال‌های مشتری")],
            [KeyboardButton("💰 قیمت"), KeyboardButton("📊 تحلیل‌ها")],
            [KeyboardButton("🎯 هدف"), KeyboardButton("↩️ مرجوعی‌ها")],
            [KeyboardButton("🏅 سطح"), KeyboardButton("💰 تسویه‌ها")],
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


def _version_line() -> str:
    try:
        from pathlib import Path
        version = (Path(__file__).resolve().parent.parent / "VERSION").read_text().strip()
        return f"\n\nنسخه ربات: {version}"
    except Exception:
        return ""


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user = update.effective_user
    if user:
        from db import upsert_user
        platform = context.application.bot_data.get("platform", "telegram")
        await upsert_user(settings.database_path, user.id, platform, user.username, user.first_name)
    await update.message.reply_text(MAIN_TEXT + _version_line(), reply_markup=main_menu_keyboard())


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
        await query.message.reply_text(MAIN_TEXT + _version_line(), reply_markup=main_menu_keyboard())
        return
    if data.startswith("more:page:"):
        page = int(data.rsplit(":", 1)[1])
        await query.edit_message_text(f"➕ بیشتر — صفحه {page} از ۳", reply_markup=more_menu_keyboard(page))
        return
    # Section shortcuts — open the section itself, not just a description.
    from handlers import analytics, buyer_questions, goal, level, reorder, returns, settlement, orders
    sections = {
        "more:orders": orders.orders_command,
        "more:questions": buyer_questions.questions_command,
        "more:returns": returns.returns_command,
        "more:level": level.level_command,
        "more:settlement": settlement.settlement_command,
        "more:reorder": reorder.reorder_command,
        "more:goal": goal.goal_command,
        "more:analytics": analytics.analytics_command,
    }
    if data in sections:
        await query.edit_message_text("در حال باز کردن…")
        await _run_simple_command(sections[data], update, context)
        return
    if data == "more:price":
        await query.edit_message_text(
            "💰 <b>قیمت و تخفیف</b>\n\n"
            "• تغییر قیمت: دکمه «💰 قیمت» در منوی اصلی\n"
            "• پیشنهاد هوشمند: /suggest\n"
            "• صف تغییر قیمت: /queue\n"
            "• کد تخفیف: /discount",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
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
            "🎙 <b>پیام صوتی</b>\nرونویسی فارسی پیام صوتی به‌زودی اضافه می‌شود (در حال حاضر فقط متن پشتیبانی می‌شود).",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    if data == "more:help":
        await query.edit_message_text(
            "❓ <b>راهنما</b>\n"
            "/orders سفارش‌ها • /order &lt;شناسه&gt; جزئیات سفارش • /neworder ثبت سفارش دستی\n"
            "/returns مرجوعی‌ها • /level سطح فروشنده • /settlement تسویه‌ها • /reorder سفارش مجدد\n"
            "/goal هدف ماهانه • /price تغییر قیمت • /discount کد تخفیف • /analytics تحلیل‌ها\n"
            "/questions سوال مشتری • /feature درخواست فیچر • /refresh به‌روزرسانی • /version نسخه ربات",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
            parse_mode="HTML")
        return
    await query.edit_message_text("منوی اصلی", reply_markup=more_menu_keyboard(1))
