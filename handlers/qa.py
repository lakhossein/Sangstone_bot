"""Free-text Q&A (v1.1.0): «تسویه بعدی کیه؟» (reorder removed v1.10.0)
— DB-first: answered from the SQLite cache, never from a live
Digikala call on a click.

The «مرجوعی دارم؟» and «سطحم چیه؟» questions were removed in v1.1.0
with /returns and /level (no API routes for either).

Design B, v1.1.1 (audit M16): the fallback is no longer a dead end —
it offers a tappable button for the answerable question.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_settlements_cache
from handlers.format import fmt_jalali, home_row
from handlers.format import answer_query
from utils import fmt_rial


def _next_settlement_text(settlements, fresh):
    from datetime import datetime
    from zoneinfo import ZoneInfo
    from handlers.settlement import classify_settlements
    today = datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
    cls = classify_settlements(settlements, today)
    if cls["next"] is not None:
        s = cls["next"]
        return (f"💰 <b>تسویه بعدی: {fmt_jalali(s['due_date'])}</b>\n"
                f"مبلغ: {fmt_rial(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}")
    if cls["overdue"]:
        s = cls["overdue"][0]
        return (f"💰 <b>تسویه معوق: {fmt_jalali(s['due_date'])}</b>\n"
                f"مبلغ: {fmt_rial(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}")
    return f"تسویه‌ای در راه نیست.\n\n{fresh}"


async def qa_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True if the message was a known Q&A question (handled)."""
    text = (update.message.text or "").strip()
    db_path = settings.database_path
    if "تسویه" in text:
        settlements = await list_settlements_cache(db_path)
        fresh = await freshness_line(db_path, "settlements")
        if not settlements:
            await update.message.reply_text(
                f"تسویه‌ای در راه نیست.\n\n{fresh}",
                reply_markup=InlineKeyboardMarkup([home_row()]))
        else:
            await update.message.reply_text(
                _next_settlement_text(settlements, fresh),
                reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML",
            )
        return True
    if "سفارش" in text and ("دوباره" in text or "چی" in text):
        await update.message.reply_text(
            "بخش سفارش مجدد حذف شده است.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        return True
    return False


async def qa_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await qa_message(update, context):
        return
    await update.message.reply_text(
        "متوجه نشدم. می‌توانی یکی را انتخاب کنی:",
        reply_markup=InlineKeyboardMarkup([
            # v1.1.2: question-form labels → verb/noun form (glossary).
            [InlineKeyboardButton("💰 تسویه بعدی", callback_data="qa:settlement")],
            home_row(),
        ]),
    )


async def qa_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Button form of the answerable question (fallback button)."""
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data == "qa:settlement":
        settlements = await list_settlements_cache(settings.database_path)
        fresh = await freshness_line(settings.database_path, "settlements")
        if not settlements:
            text = f"تسویه‌ای در راه نیست.\n\n{fresh}"
        else:
            text = _next_settlement_text(settlements, fresh)
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    if data == "qa:reorder":
        # v1.10.0: removed feature — old button answers politely.
        await query.edit_message_text(
            "بخش سفارش مجدد حذف شده است.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        return
