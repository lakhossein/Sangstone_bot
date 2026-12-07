"""/version — bot version, last update date and a short changelog line.
Versioning rule (2026-12-07): this release is v1.0; every later update
bumps by 0.1 (1.1, 1.2, …) and is snapshotted under releases/ so it can
be rolled back with rollback.sh.
"""
from __future__ import annotations

from pathlib import Path

from telegram import Update
from telegram.ext import ContextTypes

BASE = Path(__file__).resolve().parent.parent


def read_version() -> str:
    try:
        return (BASE / "VERSION").read_text().strip()
    except Exception:
        return "؟"


def changelog_head(n: int = 8) -> list[str]:
    try:
        lines = (BASE / "CHANGELOG.md").read_text().splitlines()
        return [l for l in lines if l.strip()][:n]
    except Exception:
        return []


async def version_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    lines = changelog_head(6)
    text = f"🤖 <b>ربات پیام‌های دیجی‌کالا — نسخه {read_version()}</b>\n\n"
    if lines:
        text += "\n".join(lines)
    await update.message.reply_text(text, parse_mode="HTML")
