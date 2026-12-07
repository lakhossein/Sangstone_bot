"""Free-text Q&A (v1.1.0): «تسویه بعدی کیه؟» «چی رو دوباره سفارش بدم؟»
— DB-first: answered from the SQLite cache, never from a live
Digikala call on a click.

The «مرجوعی دارم؟» and «سطحم چیه؟» questions were removed in v1.1.0
with /returns and /level (no API routes for either).

Design B, v1.1.1 (audit M16): the fallback is no longer a dead end —
it offers tappable buttons for the two answerable questions.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_settlements_cache
from handlers.format import fmt_jalali, home_row
from handlers.format import answer_query
from utils import fmt_toman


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
            s = settlements[0]
            await update.message.reply_text(
                f"💰 <b>تسویه بعدی: {fmt_jalali(s['due_date'])}</b>\nمبلغ: {fmt_toman(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}",
                reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML",
            )
        return True
    if "سفارش" in text and ("دوباره" in text or "چی" in text):
        await update.message.reply_text(
            "برای پیشنهاد سفارش مجدد، /reorder را بزن — بر اساس فروش و موجودی باسلام محاسبه می‌شود.",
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
            [InlineKeyboardButton("🛒 سفارش مجدد", callback_data="qa:reorder")],
            home_row(),
        ]),
    )


async def qa_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Button form of the two answerable questions (fallback buttons)."""
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data == "qa:settlement":
        settlements = await list_settlements_cache(settings.database_path)
        fresh = await freshness_line(settings.database_path, "settlements")
        if not settlements:
            text = f"تسویه‌ای در راه نیست.\n\n{fresh}"
        else:
            s = settlements[0]
            text = (f"💰 <b>تسویه بعدی: {fmt_jalali(s['due_date'])}</b>\n"
                    f"مبلغ: {fmt_toman(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}")
        await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    if data == "qa:reorder":
        from handlers.reorder import reorder_command
        from types import SimpleNamespace
        upd = SimpleNamespace(message=query.message, effective_user=query.from_user,
                              effective_chat=query.message.chat if hasattr(query.message, "chat") else None)
        context.args = []
        await reorder_command(upd, context)
        # v1.1.2: the fallback message's buttons stay live after the
        # reorder reply — remove its keyboard so a repeat tap cannot
        # re-send the same answer.
        try:
            await query.edit_message_reply_markup(reply_markup=None)
        except Exception:
            pass
        return
