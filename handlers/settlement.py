"""Settlements (v1.5): /settlement — next settlement.

DB-first: reads from the settlements cache. Design B, v1.1.1.

Audit H5 fix: the old «اختلاف مبلغ» warning could never fire live —
get_settlements sets amount and expected_amount to the same
invoice_total_amount, so the comparison was always equal. The dead
line is removed; only the next settlement (bold) and the list remain.
"""
from __future__ import annotations

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_settlements_cache
from handlers.format import (
    PAGE_SIZE, breadcrumb, card, empty_state, fmt_jalali, home_row,
    join_blocks, kv, page_text, remember_view,
)
from utils import fa_num
from utils import fmt_rial


async def settlement_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    settlements = await list_settlements_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "settlements")
    remember_view(context, "settlement", 0)
    kb = InlineKeyboardMarkup([home_row()])
    if not settlements:
        await update.message.reply_text(
            empty_state("💰", "تسویه‌ها", "تسویه‌ای ثبت نشده است.", fresh),
            reply_markup=kb, parse_mode="HTML")
        return
    blocks = []
    for i, s in enumerate(settlements[:PAGE_SIZE], start=1):
        head = (f"<b>{fa_num(i)}. تسویه بعدی — {fmt_jalali(s['due_date'])}</b>"
                if i == 1 else
                f"<b>{fa_num(i)}. تسویه {fmt_jalali(s['due_date'])}</b>")
        blocks.append("\n".join([
            head,
            kv("مبلغ", fmt_rial(s['amount'])),
            kv("وضعیت", str(s['status']))]))
    lines = join_blocks(blocks)
    if len(settlements) > PAGE_SIZE:
        lines += ["", f"و {fa_num(len(settlements) - PAGE_SIZE)} تسویه دیگر"]
    lines += ["", page_text(1, 1, len(settlements))]
    await update.message.reply_text(
        card("💰", "تسویه‌ها",
             key=f"<b>{fa_num(len(settlements))} تسویه</b> ثبت شده است",
             lines=lines, fresh=fresh, crumb=breadcrumb("home", "تسویه‌ها")),
        reply_markup=kb, parse_mode="HTML")
