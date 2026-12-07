"""Reply-keyboard dispatch (v1.0 UI): Persian button labels on the main
reply keyboard map to the matching command handlers. Simple commands run
directly (they are DB-first and reply instantly). Conversation entries
(price / discount / neworder / feature) are registered as Regex entry
points in their ConversationHandlers, so a tap enters the conversation.
Unknown text falls through to the Q&A fallback (qa.py).
"""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from handlers import (
    analytics,
    buyer_questions,
    goal,
    level,
    menu,
    orders,
    reorder,
    refresh,
    returns,
    settlement,
)

_SIMPLE = {
    "📦 سفارش‌ها": orders.orders_command,
    "❓ سوال‌های مشتری": buyer_questions.questions_command,
    "📊 تحلیل‌ها": analytics.analytics_command,
    "🎯 هدف": goal.goal_command,
    "↩️ مرجوعی‌ها": returns.returns_command,
    "🏅 سطح": level.level_command,
    "💰 تسویه‌ها": settlement.settlement_command,
    "🛒 سفارش مجدد": reorder.reorder_command,
    "🔄 به‌روزرسانی": refresh.refresh_command,
}


async def text_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    if text in ("➕ بیشتر", "🔙 بازگشت"):
        await update.message.reply_text("➕ بیشتر — صفحه ۱ از ۳", reply_markup=menu.more_menu_keyboard(1))
        return
    if text in ("🏠 منوی اصلی",):
        await update.message.reply_text(menu.MAIN_TEXT + menu._version_line(), reply_markup=menu.main_menu_keyboard())
        return
    fn = _SIMPLE.get(text)
    if fn is not None:
        context.args = []
        await fn(update, context)
        return
    # Not a menu label — let the Q&A fallback handle it.
    from handlers.qa import qa_fallback
    await qa_fallback(update, context)
