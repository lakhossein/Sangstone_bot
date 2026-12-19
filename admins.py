"""Admin allowlist — the single source of truth (v1.4.1).

Ekhtesasi ruled 2026-12-18: «هر دو مدیر هستیم. باید به تمام
قابلیت‌ها جفت‌مون دسترسی داشته باشیم» — Heydar is co-manager with
access to ALL bot features. The admins are exactly three hardcoded
(platform, chat_id) pairs: the owner on Telegram + Bale, and Heydar
on Bale. Heydar has NO Telegram chat with the bot (he never sent
/start to @sangstonebot on Telegram, and Telegram forbids messaging
a user who never started the bot); if he ever does, his Telegram id
is NOT auto-added here — adding it is a deliberate one-line patch.

Authorization is NEVER read from the users table: that table is an
open registry (every /start adds a row), so a table query would
grant admin access to any future stranger who starts the bot.
"""
from __future__ import annotations

import asyncio

ADMIN_CHATS = (
    ("telegram", 2031059511),  # owner (Ekhtesasi)
    ("bale", 2128791021),      # owner (Ekhtesasi)
    ("bale", 1549620209),      # Heydar (co-manager) — Bale only
)
ADMIN_CHAT_SET = frozenset(ADMIN_CHATS)


def is_admin_chat(platform: str | None, chat_id: int | None) -> bool:
    return (platform, chat_id) in ADMIN_CHAT_SET


# v1.8.0: restricted stock-confirmation role. Ekhtesasi 2026-12-19:
# a new user who, after a product is approved on Digikala and before
# its variant is created, confirms stock (and may correct the price)
# one product at a time. v1.9.0: like every non-manager he also
# sees «🧾 سفارش‌ها» (برای ارسال + PDF) and «❓ راهنما»; the stock
# button itself stays his alone. No alert or release note.
# The stock user is Milad (Bale @milad_adrapana, identified by
# Ekhtesasi 2026-12-19; he had already /start-ed the bot, so his
# chat id is known). To change/add a stock user: they /start the
# bot once (so their chat id is known), then edit ONE line here,
# e.g. ("bale", 123456789) or ("telegram", 123456789), and ship a
# patch release. Never read this from the users table.
STOCK_USERS = (
    ("bale", 1346735843),  # Milad (@milad_adrapana) — stock role only
)
STOCK_USER_SET = frozenset(STOCK_USERS)

# v1.9.1: Ekhtesasi 2026-12-19 «اینکه کاربر میلاد بیاد تایید کنه رو
# فعلا در فلو غیرفعال کن. یعنی مثل قبل مستقیم تایید شد، تنوع ثبت
# کنه.» The Milad confirmation step is DISABLED FOR NOW: approved
# variant-less products go straight to an auto decision (default
# stock 10, beads 20, Basalam undiscounted x1.7) handed to the
# variant-creation pipeline. All stock code/tables stay intact;
# re-enable by flipping this ONE flag to True and shipping a patch.
STOCK_CONFIRMATION_ENABLED = False


def is_stock_chat(platform: str | None, chat_id: int | None) -> bool:
    return (platform, chat_id) in STOCK_USER_SET


async def notify_stock_users(notifier, text: str, reply_markup=None) -> dict:
    """Send `text` to every stock-confirmation user (v1.8.0).
    Empty allowlist = no sends. Returns {(platform, chat_id): bool}."""
    jobs = []
    for platform, chat_id in STOCK_USERS:
        if platform == "telegram":
            jobs.append(((platform, chat_id),
                         notifier.send_telegram(chat_id, text, reply_markup)))
        else:
            jobs.append(((platform, chat_id),
                         notifier.send_bale(chat_id, text, reply_markup)))
    if not jobs:
        return {}
    outcomes = await asyncio.gather(*(j[1] for j in jobs),
                                     return_exceptions=True)
    return {key: ok is True for (key, _), ok in zip(jobs, outcomes)}


async def notify_admins(notifier, text: str, reply_markup=None,
                        exclude: tuple[str, int] | None = None) -> dict:
    """Send `text` to every admin chat (optionally excluding one,
    e.g. the requester's own chat). Returns {(platform, chat_id):
    bool} per recipient actually attempted."""
    jobs = []
    for platform, chat_id in ADMIN_CHATS:
        if exclude is not None and (platform, chat_id) == exclude:
            continue
        if platform == "telegram":
            jobs.append(((platform, chat_id),
                         notifier.send_telegram(chat_id, text, reply_markup)))
        else:
            jobs.append(((platform, chat_id),
                         notifier.send_bale(chat_id, text, reply_markup)))
    if not jobs:
        return {}
    outcomes = await asyncio.gather(*(j[1] for j in jobs),
                                     return_exceptions=True)
    return {key: ok is True for (key, _), ok in zip(jobs, outcomes)}
