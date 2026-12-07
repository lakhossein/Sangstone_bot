"""Free-text Q&A (v1.5): «مرجوعی دارم؟» «سطحم چیه؟» «تسویه بعدی کیه؟»
«چی رو دوباره سفارش بدم؟» — DB-first: answered from the SQLite cache,
never from a live Digikala call on a click.
"""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from config import settings
from db import (
    freshness_line,
    get_cache_meta,
    get_seller_performance,
    list_returns_cache,
    list_settlements_cache,
)
from utils import fa_num, fmt_toman


async def qa_message(update: Update, context: ContextTypes.DEFAULT_TYPE) -> bool:
    """Return True if the message was a known Q&A question (handled)."""
    text = (update.message.text or "").strip()
    db_path = settings.database_path
    if "مرجوعی" in text:
        returns = await list_returns_cache(db_path)
        fresh = await freshness_line(db_path, "returns")
        if not returns:
            meta = await get_cache_meta(db_path, "returns")
            if meta and meta.get("note"):
                await update.message.reply_text(
                    f"مرجوعی‌ها در Open API دیجی‌کالا مسیر ندارند؛ در پنل فروشنده دیده می‌شوند.\n\n{fresh}")
            else:
                await update.message.reply_text(f"مرجوعی فعالی نداری. 🎉\n\n{fresh}")
        else:
            lines = [f"↩️ {r['product_title']} — {r['status']} — {fmt_toman(r['amount'])}" for r in returns]
            await update.message.reply_text("مرجوعی‌ها:\n" + "\n".join(lines) + f"\n\n{fresh}")
        return True
    if "سطح" in text:
        perf = await get_seller_performance(db_path)
        fresh = await freshness_line(db_path, "performance")
        if not perf:
            await update.message.reply_text(f"🏅 سطح فروشنده هنوز در دیتابیس نیست.\n\n{fresh}")
        else:
            await update.message.reply_text(
                f"🏅 سطح فعلی: {perf['level']}\nامتیاز: {fa_num(perf['score'])}\n"
                f"تا {perf['next_level']}: {fa_num(perf['points_to_next'])} امتیاز مانده.\n\n{fresh}"
            )
        return True
    if "تسویه" in text:
        settlements = await list_settlements_cache(db_path)
        fresh = await freshness_line(db_path, "settlements")
        if not settlements:
            await update.message.reply_text(f"تسویه‌ای در راه نیست.\n\n{fresh}")
        else:
            s = settlements[0]
            await update.message.reply_text(
                f"💰 تسویه بعدی: {s['due_date']}\nمبلغ: {fmt_toman(s['amount'])} — وضعیت: {s['status']}\n\n{fresh}"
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
        "متوجه نشدم. می‌توانی بپرسی: «مرجوعی دارم؟» «سطحم چیه؟» «تسویه بعدی کیه؟» «چی رو دوباره سفارش بدم؟»\n"
        "یا از منوی اصلی استفاده کنی."
    )
