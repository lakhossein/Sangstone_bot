"""Digikala login-code arrival watcher (v1.0.0 follow-up).

How Digikala login codes arrive for this seller (verified 2026-12-07):
Gmail account ekhtesasiyek@gmail.com, sender "Digikala Info
<info@digikala.com>", subject "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
body "لطفا از این کد برای اعتبارسنجی ایمیل خود استفاده نمایید: …"
(seen 2026-08-24 … 2026-11-16, roughly one per seller-panel login).

HONEST LIMITATION — read this before expecting the code in the bot:
the Gmail connector replaces the code digits with a
"[credential:<uuid>]" placeholder in EVERY output path (triage snippet,
raw message body, and the Markdown copy saved on disk — all verified on
the 2026-11-16 email). No code running on this machine through that
connector can see the digits, so this watcher CANNOT forward the code
itself. What it does: it detects a NEW code email within minutes of
arrival and alerts the admin chats (Telegram + Bale) with the sender
and time, so the user knows to open Gmail. The code itself is never
read, stored, logged or sent anywhere by this module — by design it
only ever looks at message metadata (id, date, subject, sender).

AUTOMATIC SEND (v1.2.6): the digits ARE obtainable — but only from
the Gmail WEB UI in the live browser (mail.google.com), never from
this connector. A hook (hooks/sangstone-logincode-watch.sh) watches
the bot's local login_code_requests table (DB only, never Gmail) and
wakes a worker that reads the code in the browser and sends it once
to the requester; the v1.2.3 manual flow stays as the fallback.
See handlers/logincode.py and hooks/LOGINCODE_AUTO_WORKER.md.

Dedup: only Gmail message ids are stored, in
data/login_code_seen.json (never a code). A message id is marked seen
only after its alert was sent (or in dry-run, never).

Run:  python login_code_watcher.py --dry-run [--since-days 30]
Live: ON-DEMAND ONLY (user decision 2026-12-07 17:07, «هر وقت خودم در
ربات گفتم»). No automatic polling at any interval — the 2-min poll
and the 15-min check were both cancelled. Trigger: /logincode or the
«🔐 کد ورود دیجی‌کالا» button (handlers/logincode.py), which checks
Gmail ONCE under the one-time authorization, with zero per-check
approvals from the user. scheduler.login_code_watch() is the same
check, kept for the handler to call — it is not a scheduled job.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

BASE = Path(__file__).resolve().parent
STATE_FILE = BASE / "data" / "login_code_seen.json"
GMAIL_CLI = "/opt/hatch/bin/hatch_gws_cli"
SENDER = "info@digikala.com"
SUBJECT = "اعتبارسنجی"


def _load_seen() -> set[str]:
    try:
        return set(json.loads(STATE_FILE.read_text()).get("seen_message_ids", []))
    except Exception:
        return set()


def _save_seen(seen: set[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps({"seen_message_ids": sorted(seen)}, ensure_ascii=False))


def _search_code_emails(since_days: int = 2) -> list[dict]:
    """List recent Digikala verification-code emails (metadata only).
    Returns [{id, date, subject, from}]. Never reads a body."""
    query = f"from:{SENDER} subject:{SUBJECT} newer_than:{since_days}d"
    cmd = [GMAIL_CLI, "gmail", "+triage", "--query", query, "--max", "5", "--format", "json"]
    env = dict(os.environ)
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=60, env=env)
    except Exception as exc:
        logger.warning("login-code watcher: gmail CLI failed: %s", exc)
        return []
    if proc.returncode != 0:
        logger.warning("login-code watcher: gmail CLI exit %s: %s", proc.returncode, proc.stderr[:300])
        return []
    try:
        data = json.loads(proc.stdout)
    except Exception:
        logger.warning("login-code watcher: could not parse gmail output")
        return []
    out = []
    for m in data.get("messages", []):
        sent = (m.get("message_sent_at") or {}).get("user_local") or m.get("date") or ""
        out.append({
            "id": str(m.get("id") or ""),
            "date": sent,
            "subject": m.get("subject") or "",
            "from": m.get("from") or "",
        })
    return out


async def check_and_alert(notifier, dry_run: bool = False, since_days: int = 2) -> list[dict]:
    """Check for new code emails; alert bound admins for each new one.
    Returns the list of new emails found (empty if none)."""
    from db import list_users
    from config import settings

    # v1.1.3: the Gmail CLI is a sync subprocess — never run it inline
    # in the async loop (see handlers/logincode.py).
    emails = await asyncio.to_thread(_search_code_emails, since_days)
    if not emails:
        return []
    seen = _load_seen()
    new = [e for e in emails if e["id"] and e["id"] not in seen]
    if not new:
        return []
    users = await list_users(settings.database_path)
    telegram_id = next((u["user_id"] for u in users if u.get("platform") == "telegram"), None)
    bale_id = next((u["user_id"] for u in users if u.get("platform") == "bale"), None)
    from utils import fmt_jalali_dt
    for e in new:
        text = (
            "🔐 <b>کد ورود دیجی‌کالا رسید</b>\n"
            f"فرستنده: {e['from']}\n"
            f"زمان: {fmt_jalali_dt(e['date'])}\n\n"
            "کد در ایمیل است؛ لطفاً جیمیل را باز کن و کد را از آنجا بردار.\n"
            "(ربات به متن کد دسترسی ندارد — جیمیل کد را نشان نمی‌دهد.)"
        )
        if dry_run:
            logger.info("DRY RUN: would alert about code email %s (%s)", e["id"], e["date"])
            continue
        result = await notifier.notify_all(telegram_id, bale_id, text)
        logger.info("login-code alert sent for %s: %s", e["id"], result)
        seen.add(e["id"])
    if not dry_run:
        _save_seen(seen)
    return new


async def _dry_run(since_days: int) -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    emails = _search_code_emails(since_days)
    seen = _load_seen()
    print(f"found {len(emails)} code email(s) in the last {since_days} day(s); seen ids stored: {len(seen)}")
    for e in emails:
        print(f"  - {e['date']} | {e['subject']} | id={e['id']} | {'ALREADY SEEN' if e['id'] in seen else 'WOULD ALERT (dry run, nothing sent)'}")
    print("Dry run: no message sent, no state changed, no email body read.")


if __name__ == "__main__":
    args = sys.argv[1:]
    dry = "--dry-run" in args
    days = 2
    if "--since-days" in args:
        try:
            days = int(args[args.index("--since-days") + 1])
        except Exception:
            pass
    asyncio.run(_dry_run(days))
