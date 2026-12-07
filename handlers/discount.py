"""Create a discount code from the bot (v1.4): code -> percent -> confirm
-> DigikalaClient.create_discount_code (mock creates locally; live is a panel TODO).
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler, MessageHandler, filters

ASK_CODE, ASK_PERCENT, CONFIRM = range(3)


async def discount_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text("🎟 کد تخفیف را بفرست (مثلاً SANG10):")
    return ASK_CODE


async def discount_code(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    code = (update.message.text or "").strip().upper()
    if not code or len(code) < 3:
        await update.message.reply_text("کد کوتاه است؛ یک کد حداقل ۳ حرفی بفرست.")
        return ASK_CODE
    context.user_data["discount_code"] = code
    await update.message.reply_text("درصد تخفیف را بفرست (۱ تا ۹۰):")
    return ASK_PERCENT


async def discount_percent(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    raw = (update.message.text or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if not raw.isdigit() or not (1 <= int(raw) <= 90):
        await update.message.reply_text("درصد باید عددی بین ۱ تا ۹۰ باشد.")
        return ASK_PERCENT
    context.user_data["discount_percent"] = int(raw)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید و ساخت", callback_data="discount:confirm"),
         InlineKeyboardButton("❌ لغو", callback_data="discount:cancel")]
    ])
    await update.message.reply_text(
        f"کد «{context.user_data['discount_code']}» با {context.user_data['discount_percent']}٪ تخفیف ساخته شود؟",
        reply_markup=kb,
    )
    return CONFIRM


async def discount_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if query.data == "discount:cancel":
        await query.edit_message_text("❌ ساخت کد تخفیف لغو شد.")
        return ConversationHandler.END
    client = context.bot_data["digikala"]
    try:
        result = await client.create_discount_code(
            context.user_data["discount_code"], context.user_data["discount_percent"]
        )
        await query.edit_message_text(
            f"✅ کد تخفیف ساخته شد ({result.get('mode', 'live')}):\n🎟 {result['code']} — {result['percent']}٪"
        )
    except Exception as exc:
        await query.edit_message_text(f"⚠️ ساخت کد تخفیف انجام نشد.\nدلیل: {exc}")
    return ConversationHandler.END


def discount_conversation():
    from telegram.ext import CallbackQueryHandler, CommandHandler
    return ConversationHandler(
        entry_points=[CommandHandler("discount", discount_command),
                      MessageHandler(filters.Regex(r"^🎟 کد تخفیف$"), discount_command)],
        states={
            ASK_CODE: [MessageHandler(filters.TEXT & ~filters.COMMAND, discount_code)],
            ASK_PERCENT: [MessageHandler(filters.TEXT & ~filters.COMMAND, discount_percent)],
            CONFIRM: [CallbackQueryHandler(discount_confirm, pattern=r"^discount:(confirm|cancel)$")],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
