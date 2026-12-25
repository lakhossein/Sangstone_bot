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
# stock 10, beads 20, target price) handed to the
# variant-creation pipeline. All stock code/tables stay intact;
# re-enable by flipping this ONE flag to True and shipping a patch.
STOCK_CONFIRMATION_ENABLED = False


def is_stock_chat(platform: str | None, chat_id: int | None) -> bool:
    return (platform, chat_id) in STOCK_USER_SET


async def _notify_chats(notifier, chats, text: str,
                        reply_markup=None) -> dict:
    """Send `text` to each (platform, chat_id) once (deduped, order
    preserved). Returns {(platform, chat_id): bool}."""
    jobs = []
    for platform, chat_id in dict.fromkeys(chats):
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


async def notify_stock_users(notifier, text: str, reply_markup=None) -> dict:
    """Send `text` to every stock-confirmation user (v1.8.0).
    Empty allowlist = no sends. Returns {(platform, chat_id): bool}."""
    return await _notify_chats(notifier, STOCK_USERS, text, reply_markup)


async def notify_admins(notifier, text: str, reply_markup=None,
                        exclude: tuple[str, int] | None = None) -> dict:
    """Send `text` to every admin chat (optionally excluding one,
    e.g. the requester's own chat). Returns {(platform, chat_id):
    bool} per recipient actually attempted."""
    chats = [c for c in ADMIN_CHATS if c != exclude]
    return await _notify_chats(notifier, chats, text, reply_markup)


# v1.18.2: Ekhtesasi 2026-12-21 «هشدار ثبت سفارش و لغو رو به کاربر
# میلاد هم اضافه کن.» New-order and order-cancellation alerts ALSO go
# to the stock user (Milad, Bale) so he can do supply work; every
# other manager alert (login code, low stock, match, sync, release
# notes, other status changes) stays managers-only. Milad remains a
# non-manager everywhere else — this routing grants no access.
ORDER_ALERT_KINDS = frozenset({"new_order", "order_canceled"})


def alert_recipients(kind: str) -> tuple:
    """Recipient chats for an alert kind, deduped. Order kinds:
    managers + stock user (Milad). Anything else: managers only."""
    chats = list(ADMIN_CHATS)
    if kind in ORDER_ALERT_KINDS:
        chats += list(STOCK_USERS)
    return tuple(dict.fromkeys(chats))


async def notify_order_alert(notifier, text: str, kind: str,
                             order_id=None, reply_markup=None,
                             bot_db=None) -> dict:
    """Send a new-order / cancellation alert to managers + Milad
    (deduped) and log a monitoring event (no chat IDs logged)."""
    result = await _notify_chats(notifier, alert_recipients(kind),
                                 text, reply_markup)
    try:
        from eventlog import log_event
        log_event("bot", "alert_sent", actor="system",
                  entity=str(order_id) if order_id else None,
                  outcome="ok" if result and all(result.values())
                  else "partial",
                  detail={"alert_kind": kind,
                          "recipients": len(result),
                          "count": sum(1 for ok in result.values() if ok),
                          "order_id": str(order_id) if order_id else None},
                  bot_db=bot_db)
    except Exception as _le_exc:
        import logging as _logging
        _logging.getLogger(__name__).warning(
            "alert_sent event log failed: %s", _le_exc)
    return result
