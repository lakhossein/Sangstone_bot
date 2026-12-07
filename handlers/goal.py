"""Monthly sales goal (v1.3): /goal shows progress, /goal <amount> sets it.
Daily progress + behind/reached alerts are sent by scheduler.py.
"""
from __future__ import annotations

from datetime import date

from telegram import Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_goal, monthly_sales_total, set_goal
from utils import fa_num, fmt_toman, parse_price


async def goal_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    user_id = update.effective_user.id
    month = date.today().strftime("%Y-%m")
    args = context.args or []
    if args:
        target = parse_price(" ".join(args))
        if target is None:
            await update.message.reply_text("هدف معتبر نیست؛ مثلاً: /goal 50000000")
            return
        await set_goal(settings.database_path, user_id, month, target)
        await update.message.reply_text(f"🎯 هدف فروش {month} ثبت شد: {fmt_toman(target)}")
        return
    goal = await get_goal(settings.database_path, user_id, month)
    fresh = await freshness_line(settings.database_path, "sales_history")
    if not goal:
        await update.message.reply_text(f"🎯 هنوز هدفی برای این ماه نگذاشته‌ای.\nمثال: /goal 50000000\n\n{fresh}")
        return
    total = await monthly_sales_total(settings.database_path, month)
    target = goal["target_amount"]
    pct = (total / target * 100) if target else 0
    status = "🎉 به هدف رسیدی!" if total >= target else ("⚠️ از هدف عقبی." if pct < 50 else "در مسیر هدف هستی.")
    await update.message.reply_text(
        f"🎯 <b>هدف {month}: {fmt_toman(target)}</b>\n"
        f"فروش تا امروز: {fmt_toman(total)} ({fa_num(round(pct, 1))}٪)\n{status}\n\n{fresh}",
        parse_mode="HTML",
    )
