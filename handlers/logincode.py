"""On-demand Digikala login-code check (v1.1.0).

ON-DEMAND ONLY (user decision 2026-12-07 17:07, «هر وقت خودم در ربات
گفتم»): NO automatic Gmail polling at any interval. The user triggers
the check himself in the bot — /logincode, or the «🔐 کد ورود
دیجی‌کالا» button in «➕ بیشتر» — and the bot checks Gmail ONCE under
the one-time authorization (2026-12-07 17:00), with ZERO per-check
approvals required.

Alert-only: if a NEW Digikala code email is found, the bot replies in
this chat with sender + time and tells the user to open Gmail for the
code itself. The code digits are never forwarded, stored or logged
(Gmail redacts them to a [credential] placeholder in every output
path — verified on the 2026-11-16 email). If there is no new code
email, the bot says so. Deduplication by Gmail message id, same as
the watcher (login_code_watcher.py).
"""
from __future__ import annotations

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from handlers.format import fmt_jalali_dt, home_row, title
from login_code_watcher import _load_seen, _save_seen, _search_code_emails


async def logincode_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    await update.message.reply_text("🔐 در حال بررسی جیمیل…")
    emails = _search_code_emails(since_days=2)
    seen = _load_seen()
    new = [e for e in emails if e["id"] and e["id"] not in seen]
    if not new:
        await update.message.reply_text(
            f"{title('🔐', 'کد ورود دیجی‌کالا')}\nکد جدیدی نرسیده است.",
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    e = new[0]
    seen.add(e["id"])
    _save_seen(seen)
    await update.message.reply_text(
        f"{title('🔐', 'کد ورود دیجی‌کالا رسید')}\n"
        f"فرستنده: {e['from']}\n"
        f"زمان: {fmt_jalali_dt(e['date'])}\n\n"
        "کد در ایمیل است؛ لطفاً جیمیل را باز کن و کد را از آنجا بردار.",
        reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
