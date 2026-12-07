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

Design B, v1.1.1 (audit H4 + M15): the reply EDITs the
«در حال بررسی…» message in place (one message, not two), and the
sender address is extracted/escaped — the old code interpolated
`Digikala Info <info@digikala.com>` raw, which broke on Bale and
risked Telegram HTML parsing.
"""
from __future__ import annotations

import re
from html import escape

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from handlers.format import fmt_jalali_dt, home_row, title
from login_code_watcher import _load_seen, _save_seen, _search_code_emails

_EMAIL_RE = re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+")


def _safe_sender(raw: str) -> str:
    """Show only the bare email address, HTML-escaped — never a raw
    «Name <addr>» string (angle brackets break Bale/Telegram)."""
    m = _EMAIL_RE.search(raw or "")
    return escape(m.group(0)) if m else escape(raw or "—")


async def _deliver(update: Update, sent, text: str, kb) -> None:
    """Edit the «در حال بررسی…» message in place; if the sent message
    object is unavailable (test doubles), send a fresh reply instead."""
    if sent is not None:
        await sent.edit_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def logincode_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    sent = await update.message.reply_text("🔐 در حال بررسی جیمیل…")
    emails = _search_code_emails(since_days=2)
    seen = _load_seen()
    new = [e for e in emails if e["id"] and e["id"] not in seen]
    kb = InlineKeyboardMarkup([home_row()])
    if not new:
        await _deliver(update, sent,
            f"{title('🔐', 'کد ورود دیجی‌کالا')}\nکد جدیدی نرسیده است.", kb)
        return
    e = new[0]
    seen.add(e["id"])
    _save_seen(seen)
    await _deliver(update, sent,
        f"{title('🔐', 'کد ورود دیجی‌کالا رسید')}\n"
        f"فرستنده: {_safe_sender(e['from'])}\n"
        f"زمان: {fmt_jalali_dt(e['date'])}\n\n"
        "کد در ایمیل است؛ لطفاً جیمیل را باز کن و کد را از آنجا بردار.", kb)
