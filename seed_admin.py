"""Seed the bot admin from a chat id observed in the bot's own getUpdates.

Usage: python seed_admin.py bale <chat_id> [username]
The Bale admin (chat id recorded 2026-12-07 from Bale getUpdates: two
/start updates from the store owner) is seeded with:
  python seed_admin.py bale __import__('admins').ADMIN_CHATS[1][1] hossein_lak
Telegram admin is NOT seeded: Telegram getUpdates was empty on
2026-12-07, so the owner must send /start to @sangstonebot on Telegram
first; menu.start then records them automatically.
"""
import asyncio
import sys

sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.abspath(__file__)))

from config import settings
from db import init_db, list_users, upsert_user


async def main() -> None:
    platform, chat_id = sys.argv[1], int(sys.argv[2])
    username = sys.argv[3] if len(sys.argv) > 3 else None
    await init_db(settings.database_path)
    await upsert_user(settings.database_path, chat_id, platform, username, None)
    print("users now:", await list_users(settings.database_path))


if __name__ == "__main__":
    asyncio.run(main())
