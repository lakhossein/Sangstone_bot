"""In-bot feature requests (v1.1): stored in SQLite, acknowledged to user."""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler, CommandHandler, ContextTypes, ConversationHandler,
    MessageHandler, filters,
)

from handlers.format import home_row
from handlers.format import answer_query

from config import settings
from db import add_feature_request
from handlers.access import deny_non_manager

ASK_TEXT = 1

CANCEL_KB = InlineKeyboardMarkup([[
    InlineKeyboardButton("❌ لغو", callback_data="feature:cancel")]])


async def feature_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if await deny_non_manager(update, context):
        return ConversationHandler.END
    # v1.1.2 (audit P1-5): the prompt now has a Cancel button — the
    # old prompt had no keyboard and any main-menu tap while waiting
    # was swallowed as the feature text.
    await update.message.reply_text(
        "📝 فیچرت را بنویس؛ ذخیره می‌شود و در نسخه‌های بعدی بررسی می‌شود.",
        reply_markup=CANCEL_KB)
    return ASK_TEXT


async def feature_cancel_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Inline «❌ لغو» — ends the conversation, same as /cancel."""
    query = update.callback_query
    answer_query(query)
    await query.edit_message_text("لغو شد.", reply_markup=InlineKeyboardMarkup([home_row()]))
    return ConversationHandler.END


async def feature_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if await deny_non_manager(update, context):
        return ConversationHandler.END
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
                      MessageHandler(filters.Regex(r"^📝 درخواست فیچر$"), feature_command)],
        states={ASK_TEXT: [MessageHandler(filters.TEXT & ~filters.COMMAND, feature_received),
                           CallbackQueryHandler(feature_cancel_callback, pattern=r"^feature:cancel$")]},
        fallbacks=[CommandHandler("cancel", cancel)],
    )
