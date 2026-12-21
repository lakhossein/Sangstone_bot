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

_FINAL_MARKERS = ("پرداخت شد", "پرداخت‌شده", "تسویه شد", "تسویه‌شده",
                  "paid", "final", "لغو", "cancel")


def classify_settlements(rows: list[dict], today: str) -> dict:
    """Split settlements for display (review 2026-12-21).

    Final (paid/cancelled) rows are never «next»; non-final rows
    past due are overdue and shown separately; «next» is the
    earliest non-final row due today or later."""
    final, overdue, upcoming = [], [], []
    for r in sorted(rows, key=lambda x: str(x.get("due_date") or "")):
        status = str(r.get("status") or "").lower()
        if any(m in status for m in _FINAL_MARKERS):
            final.append(r)
        elif str(r.get("due_date") or "") < today:
            overdue.append(r)
        else:
            upcoming.append(r)
    return {"final": final, "overdue": overdue, "upcoming": upcoming,
            "next": upcoming[0] if upcoming else None}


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
    from datetime import datetime
    from zoneinfo import ZoneInfo
    _today = datetime.now(ZoneInfo("Asia/Tehran")).date().isoformat()
    _cls = classify_settlements(settlements, _today)
    _ordered = ([("معوق", s) for s in _cls["overdue"]]
                + [("بعدی" if i == 0 else "", s)
                   for i, s in enumerate(_cls["upcoming"])]
                + [("", s) for s in _cls["final"]])
    blocks = []
    for i, (_tag, s) in enumerate(_ordered[:PAGE_SIZE], start=1):
        head = (f"<b>{fa_num(i)}. تسویه {_tag} — {fmt_jalali(s['due_date'])}</b>"
                if _tag else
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
