"""Admin allowlist (v1.16.7 privacy fix).

Manager/stock chat IDs are NOT in source (public repo): they load
from secrets/admin_chats.json (local, gitignored, 0600) or the
SANGSTONE_ADMIN_CHATS / SANGSTONE_STOCK_USERS env vars
("telegram:123,bale:456"). Managers are exactly Ekhtesasi
(Telegram+Bale) + Heydar (Bale); stock user is Milad (Bale).
Authorization is NEVER read from the users table.
"""
from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path


def _load_chats(env_name: str, key: str) -> tuple:
    raw = os.environ.get(env_name, "").strip()
    if raw:
        out = []
        for part in raw.split(","):
            platform, _, cid = part.strip().partition(":")
            if platform and cid.strip().lstrip("-").isdigit():
                out.append((platform.strip(), int(cid)))
        return tuple(out)
    path = Path(__file__).resolve().parent / "secrets" / "admin_chats.json"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return tuple((str(a), int(b)) for a, b in data.get(key, []))
    except Exception:
        return ()


ADMIN_CHATS = _load_chats("SANGSTONE_ADMIN_CHATS", "admin_chats")
ADMIN_CHAT_SET = frozenset(ADMIN_CHATS)


def is_admin_chat(platform: str | None, chat_id: int | None) -> bool:
    return (platform, chat_id) in ADMIN_CHAT_SET


STOCK_USERS = _load_chats("SANGSTONE_STOCK_USERS", "stock_users")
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
