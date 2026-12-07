"""Settlements (v1.5): /settlement — next settlement + amount-mismatch warning.
DB-first: reads from the settlements cache."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_settlements_cache
from handlers.format import fmt_jalali
from utils import fmt_toman


async def settlement_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settlements = await list_settlements_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "settlements")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]])
    if not settlements:
        await update.message.reply_text(f"تسویه‌ای ثبت نشده است.\n\n{fresh}", reply_markup=kb)
        return
    lines = []
    for s in settlements:
        line = f"💰 <b>تسویه {fmt_jalali(s['due_date'])}</b>: {fmt_toman(s['amount'])} — {s['status']}"
        if s.get("expected_amount") is not None and s["expected_amount"] != s["amount"]:
            line += f"\n⚠️ اختلاف مبلغ! مبلغ مورد انتظار: {fmt_toman(s['expected_amount'])}"
        lines.append(line)
    await update.message.reply_text(
        "<b>تسویه‌ها:</b>\n\n" + "\n\n".join(lines) + f"\n\n{fresh}",
        reply_markup=kb, parse_mode="HTML")
