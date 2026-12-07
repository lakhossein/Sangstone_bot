"""Returns (v1.5): /returns — list with reason, amount, status.
DB-first: reads from returns_cache. The Digikala Open API has no returns
route (404), so the cache holds the known-empty state and the reply says
so instead of pretending there are no returns. Auto alerts on new
returns / status changes are sent by the background refresh job.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_cache_meta, list_returns_cache
from utils import fmt_toman


async def returns_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    returns = await list_returns_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "returns")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]])
    if not returns:
        meta = await get_cache_meta(settings.database_path, "returns")
        if meta and meta.get("note"):
            await update.message.reply_text(
                f"<b>↩️ مرجوعی‌ها</b>\nمرجوعی‌ها در Open API دیجی‌کالا مسیر ندارند؛ در پنل فروشنده دیده می‌شوند.\n\n{fresh}",
                reply_markup=kb, parse_mode="HTML")
        else:
            await update.message.reply_text(f"مرجوعی فعالی نداری. 🎉\n\n{fresh}", reply_markup=kb)
        return
    lines = [
        f"↩️ <b>{r['product_title']}</b>\n  دلیل: {r['reason']}\n  مبلغ: {fmt_toman(r['amount'])}\n  وضعیت: {r['status']}"
        for r in returns
    ]
    await update.message.reply_text(
        "<b>مرجوعی‌ها:</b>\n\n" + "\n\n".join(lines) + f"\n\n{fresh}",
        reply_markup=kb, parse_mode="HTML")
