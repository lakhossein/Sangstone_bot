"""Monthly sales goal (v1.3): /goal shows progress, /goal <amount> sets it.
Daily progress + behind/reached alerts are sent by scheduler.py.

Design B, v1.1.1: setting a goal now shows the progress card (audit
M14 — the old reply was a bare confirmation with no progress and no
way back). Percentages use one decimal (utils.fa_num fix).
"""
from __future__ import annotations

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_goal, monthly_sales_total, set_goal
from handlers.format import (
    breadcrumb, card, empty_state, fmt_jalali_month, home_row, kv,
    remember_view,
)
from utils import fa_num, fmt_rial, month_key_today, parse_price


async def _progress_text(update, context, month: str, month_fa: str) -> tuple[str, bool]:
    """Returns (text, has_goal)."""
    goal = await get_goal(settings.database_path, update.effective_user.id, month)
    fresh = await freshness_line(settings.database_path, "sales_history")
    if not goal:
        return empty_state(
            "🎯", f"هدف {month_fa}",
            "هنوز هدفی برای این ماه نگذاشته‌ای. مثال: /goal 50000000 ریال",
            fresh), False
    total = await monthly_sales_total(settings.database_path, month)
    target = goal["target_amount"]
    pct = (total / target * 100) if target else 0
    status = "🎉 به هدف رسیدی!" if total >= target else ("⚠️ از هدف عقبی." if pct < 50 else "در مسیر هدف هستی.")
    remaining = max(0, target - total)
    return card(
        "🎯", f"هدف {month_fa}",
        key=f"پیشرفت: <b>{fa_num(round(pct, 1))}٪</b>",
        lines=[
            kv("فروش تا امروز", fmt_rial(total)),
            kv("هدف ماه", fmt_rial(target)),
            kv("مانده تا هدف", fmt_rial(remaining)),
            kv("وضعیت", status),
        ],
        fresh=fresh, crumb=breadcrumb("home", "هدف"),
    ), True


async def goal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    month = month_key_today()  # internal «YYYY-MM» key; display is Shamsi
    month_fa = fmt_jalali_month(month)
    args = context.args or []
    if args:
        target = parse_price(" ".join(args))
        if target is None:
            # v1.1.2 (audit P2-14): invalid-amount reply now has buttons.
            await update.message.reply_text(
                "هدف معتبر نیست؛ مثلاً: /goal 50000000 ریال",
                reply_markup=InlineKeyboardMarkup([home_row()]))
            return
        await set_goal(settings.database_path, user_id, month, target)
        remember_view(context, "goal", 0)
        text, _ = await _progress_text(update, context, month, month_fa)
        # Keep the exact «هدف فروش … ثبت شد» line (smoke) as the key line.
        await update.message.reply_text(
            f"🎯 هدف فروش {month_fa} ثبت شد: {fmt_rial(target)}\n\n{text}",
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML",
        )
        return
    remember_view(context, "goal", 0)
    text, _ = await _progress_text(update, context, month, month_fa)
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
