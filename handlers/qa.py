"""Free-text Q&A (v1.1.0): «تسویه بعدی کیه؟» «چی رو دوباره سفارش بدم؟»
— DB-first: answered from the SQLite cache, never from a live
Digikala call on a click.

The «مرجوعی دارم؟» and «سطحم چیه؟» questions were removed in v1.1.0
with /returns and /level (no API routes for either).
"""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_settlements_cache
from handlers.format import fmt_jalali
from utils import fmt_toman


async def qa_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True if the message was a known Q&A question (handled)."""
    text = (update.message.text or "").strip()
    db_path = settings.database_path
    if "تسویه" in text:
        settlements = await list_settlements_cache(db_path)
        fresh = await freshness_line(db_path, "settlements")
        if not settlements:
            await update.message.reply_text(f"تسویه‌ای در راه نیست.\n\n{fresh}")
        else:
            s = settlements[0]
            await update.message.reply_text(
                f"💰 <b>تسویه بعدی: {fmt_jalali(s['due_date'])}</b>\nمبلغ: {fmt_toman(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}",
                parse_mode="HTML",
            )
        return True
    if "سفارش" in text and ("دوباره" in text or "چی" in text):
        await update.message.reply_text("برای پیشنهاد سفارش مجدد، /reorder را بزن — بر اساس فروش و موجودی باسلام محاسبه می‌شود.")
        return True
    return False


async def qa_fallback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if await qa_message(update, context):
        return
    await update.message.reply_text(
        "متوجه نشدم. می‌توانی بپرسی: «تسویه بعدی کیه؟» «چی رو دوباره سفارش بدم؟»\n"
        "یا از منوی اصلی استفاده کنی."
    )
