"""Persian voice messages — BLOCKED, no transcription engine (v1.1.0).

The user asked for transcription by Muse itself, NOT locally. Tested
2026-12-07: a Muse agent given a real Persian voice file, told to
listen directly with no STT software of any kind, answered plainly
"I cannot hear audio files" — a Muse agent cannot listen to audio
files. The only transcription route on this machine is local
faster-whisper (transcribe-recordings skill), which the user
explicitly forbade, and no cloud STT service (OpenAI Whisper API,
Google STT, …) is connected and no API key exists. So the bot CANNOT
transcribe voice messages today — and it must not promise that it can.

What the bot does now: it downloads the voice file and saves it under
data/voice_queue/<id>.ogg with a metadata JSON (platform, chat id,
user id, received time, status "pending"), and replies HONESTLY that
transcription is not yet available. The queued files are preserved so
they can be processed the moment a transcription service is connected.

Proposed design (needs the user's decision): connect a cloud STT API —
e.g. an OpenAI API key for the Whisper API (Persian supported) — and a
scheduled worker (every 2 min) sends each queued file to that API,
delivers the Persian transcription with tools/send_bot_message.py,
plus the bot's Q&A answer for the transcribed text when one exists
(tools/answer_text.py), marks the item done and deletes the audio.
No local STT model is installed, downloaded or run anywhere here.
"""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from handlers.format import home_row, title

QUEUE_DIR = Path(__file__).resolve().parent.parent / "data" / "voice_queue"
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def queue_voice(platform: str, chat_id: int, user_id: int, username: str | None,
                file_bytes: bytes, suffix: str = ".ogg") -> str:
    """Save audio + metadata to the queue. Returns the queue item id."""
    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    item_id = uuid.uuid4().hex[:12]
    audio_path = QUEUE_DIR / f"{item_id}{suffix}"
    audio_path.write_bytes(file_bytes)
    meta = {
        "id": item_id,
        "platform": platform,
        "chat_id": chat_id,
        "user_id": user_id,
        "username": username,
        "received_at": datetime.now(TEHRAN).isoformat(timespec="seconds"),
        "audio_file": audio_path.name,
        "status": "pending",
    }
    (QUEUE_DIR / f"{item_id}.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return item_id


async def voice_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    msg = update.message
    voice = msg.voice or msg.audio
    if voice is None:
        # v1.1.2 (audit P2-14): error replies now have buttons.
        await msg.reply_text("🎙 پیام صوتی دریافت نشد؛ دوباره بفرست.",
                             reply_markup=InlineKeyboardMarkup([home_row()]))
        return
    platform = context.application.bot_data.get("platform", "telegram")
    try:
        tg_file = await voice.get_file()
        data = bytes(await tg_file.download_as_bytearray())
    except Exception as exc:
        await msg.reply_text(f"🎙 دانلود پیام صوتی نشد ({exc})؛ دوباره بفرست.",
                             reply_markup=InlineKeyboardMarkup([home_row()]))
        return
    if not data:
        await msg.reply_text("🎙 فایل صوتی خالی است؛ دوباره بفرست.",
                             reply_markup=InlineKeyboardMarkup([home_row()]))
        return
    suffix = ".ogg" if msg.voice else ".mp3"
    item_id = queue_voice(platform, msg.chat.id, msg.from_user.id if msg.from_user else 0,
                          msg.from_user.username if msg.from_user else None, data, suffix)
    await msg.reply_text(
        f"{title('🎙', 'پیام صوتی دریافت شد')}\n"
        "پیام صوتی‌ات ذخیره شد، اما رونویسی فارسی آن فعلاً ممکن نیست؛ "
        "Muse نمی‌تواند فایل صوتی را مستقیم بشنود و سرویس رونویسی ابری "
        "هم هنوز وصل نیست؛ برای پیگیری، متن پیامت را تایپ کن.",
        reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML",
    )
