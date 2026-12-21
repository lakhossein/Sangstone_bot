"""Send a message to a bound admin chat via the bot's own notifier.

Used by the voice-transcription worker cron (and by one-off
announcements). Tokens come from the Secure Vault (USE_VAULT_TOKENS=1)
— never put a real token here or in any argument.

Usage:
  python tools/send_bot_message.py --platform both --telegram-id __import__('admins').ADMIN_CHATS[0][1] \
      --bale-id __import__('admins').ADMIN_CHATS[1][1] --text-file /tmp/msg.txt
  python tools/send_bot_message.py --platform telegram --telegram-id 1 --text "hi" --dry-run
"""
from __future__ import annotations

import argparse
import asyncio
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--platform", choices=["telegram", "bale", "both"], default="both")
    ap.add_argument("--telegram-id", type=int, default=None)
    ap.add_argument("--bale-id", type=int, default=None)
    ap.add_argument("--text", default=None)
    ap.add_argument("--text-file", default=None)
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.text_file:
        text = open(args.text_file, encoding="utf-8").read()
    else:
        text = args.text or ""
    if not text.strip():
        print("empty text; nothing to send")
        return
    if args.dry_run:
        print(f"DRY RUN: would send to telegram={args.telegram_id} bale={args.bale_id} "
              f"platform={args.platform} chars={len(text)}")
        return
    os.environ.setdefault("USE_VAULT_TOKENS", "1")
    from config import settings
    from notifier import DualNotifier

    notifier = DualNotifier(settings.telegram_token, settings.bale_token, settings.database_path)
    tg = args.telegram_id if args.platform in ("telegram", "both") else None
    bale = args.bale_id if args.platform in ("bale", "both") else None
    result = await notifier.notify_all(tg, bale, text)
    print("send result:", result)


if __name__ == "__main__":
    asyncio.run(main())
