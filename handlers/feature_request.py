"""In-bot feature requests (v1.1): stored in SQLite, acknowledged to user."""
from __future__ import annotations

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import CommandHandler, ContextTypes, ConversationHandler, MessageHandler, filters

from handlers.format import home_row

from config import settings
from db import add_feature_request

ASK_TEXT = 1


async def feature_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("💡 فیچرت را بنویس؛ ذخیره می‌شود و در نسخه‌های بعدی بررسی می‌شود.")
    return ASK_TEXT


async def feature_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if not text:
        await update.message.reply_text("متن خالی است؛ دوباره بنویس یا /cancel را بزن.")
        return ASK_TEXT
    rid = await add_feature_request(settings.database_path, update.effective_user.id, text)
    await update.message.reply_text(f"✅ ثبت شد (شماره {rid}). ممنون از پیشنهادت!", reply_markup=InlineKeyboardMarkup([home_row()]))
    return ConversationHandler.END


async def cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("لغو شد.", reply_markup=InlineKeyboardMarkup([home_row()]))
    return ConversationHandler.END


def feature_conversation():
    return ConversationHandler(
        entry_points=[CommandHandler("feature", feature_command),
                      MessageHandler(filters.Regex(r"^💡 درخواست فیچر$"), feature_command)],
        states={ASK_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, feature_received)]},
        fallbacks=[CommandHandler("cancel", cancel)],
    )
