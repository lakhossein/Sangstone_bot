"""Seller level (v1.5): /level — current level, score, distance to next.
DB-first: reads the performance snapshot stored by the refresh job."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_seller_performance
from utils import fa_num


async def level_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    perf = await get_seller_performance(settings.database_path)
    fresh = await freshness_line(settings.database_path, "performance")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]])
    if not perf:
        await update.message.reply_text(
            f"🏅 سطح فروشنده هنوز در دیتابیس نیست.\n\n{fresh}\nدکمه به‌روزرسانی را بزن.",
            reply_markup=kb)
        return
    text = (
        f"<b>🏅 سطح فعلی: {perf['level']}</b>\n"
        f"امتیاز: {fa_num(perf['score'])}\n"
        f"سطح بعدی: {perf['next_level']} — {fa_num(perf['points_to_next'])} امتیاز مانده.\n\n{fresh}"
    )
    await update.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
