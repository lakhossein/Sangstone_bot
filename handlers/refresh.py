"""/refresh + «🔄 به‌روزرسانی» button (v1.0, DB-first).

Triggers the background refresh job immediately (rate-limited to once
per 2 minutes) and replies INSTANTLY from the cache saying a refresh is
running — no handler ever awaits a live Digikala call before replying.
When the refresh finishes, the bot sends the new last-updated time.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from cache import request_refresh
from config import settings
from db import list_cache_meta
from utils import tehran_now_jalali


async def _on_done(counts: dict, chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        meta = await list_cache_meta(settings.database_path)
        lines = [f"• {m['dataset']}: {m['row_count']} ردیف" for m in meta]
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"✅ به‌روزرسانی کامل شد — {tehran_now_jalali()}\n" + "\n".join(lines),
        )
    except Exception:
        pass


async def refresh_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    chat_id = update.effective_chat.id
    if client is None:
        await update.message.reply_text("به‌روزرسانی در دسترس نیست.")
        return

    async def _done(counts: dict) -> None:
        await _on_done(counts, chat_id, context)

    started = await request_refresh(client, notifier, on_done=_done)
    if started:
        await update.message.reply_text(
            "🔄 به‌روزرسانی داده‌ها شروع شد؛ نتیجه همین‌جا اعلام می‌شود.\n"
            "تا آماده شدن، پاسخ‌ها از آخرین داده‌های ذخیره‌شده داده می‌شود."
        )
    else:
        await update.message.reply_text(
            "🔄 یک به‌روزرسانی همین حالا در جریان است (یا کمتر از ۲ دقیقه پیش انجام شده)؛ لطفاً کمی صبر کن."
        )


async def refresh_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    chat_id = update.effective_chat.id
    if client is None:
        await query.edit_message_text("به‌روزرسانی در دسترس نیست.")
        return

    async def _done(counts: dict) -> None:
        await _on_done(counts, chat_id, context)

    started = await request_refresh(client, notifier, on_done=_done)
    if started:
        await query.message.reply_text(
            "🔄 به‌روزرسانی داده‌ها شروع شد؛ نتیجه همین‌جا اعلام می‌شود.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
        )
    else:
        await query.message.reply_text("🔄 یک به‌روزرسانی همین حالا در جریان است؛ لطفاً کمی صبر کن.")
