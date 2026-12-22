"""Reply-keyboard dispatch (v1.1.0 UI): Persian button labels on the main
reply keyboard map to the matching command handlers. Simple commands run
directly (they are DB-first and reply instantly). Conversation entries
(feature) are registered as Regex entry points in their
ConversationHandler, so a tap enters the conversation.
Unknown text falls through to the Q&A fallback (qa.py).
"""
from __future__ import annotations

from telegram import Update
from telegram.ext import ContextTypes

from handlers import (
    analytics,
    basalam_analytics,
    buyer_questions,
    goal,
    logincode,
    menu,
    orders,
    photo_issues,
    products,
    refresh,
    settlement,
    suggest,
)

_SIMPLE = {
    "📦 سفارش‌ها": orders.orders_command,
    "🧾 سفارش‌ها": orders.orders_command,
    "❓ راهنما": menu.help_command,
    "🗂 محصولات": products.products_command,
    "❓ سوال‌های مشتری": buyer_questions.questions_command,
    "💡 بررسی قیمت": suggest.price_audit_command,
    "💡 پیشنهاد قیمت": suggest.price_audit_command,  # old keyboard label
    "📊 تحلیل‌ها": analytics.analytics_command,
    "🎯 هدف فروش": goal.goal_command,
    "💰 تسویه‌ها": settlement.settlement_command,
    "🔄 تازه‌کردن": refresh.refresh_command,
    "🔐 کد ورود دیجی‌کالا": logincode.logincode_command,
    "🖼 عکس‌های مشکل‌دار": photo_issues.photo_issues_command,
    "📊 تحلیل باسلام": basalam_analytics.basalam_analytics_command,
}


async def text_menu_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text = (update.message.text or "").strip()
    # Internal guard (review P0 defense in depth): non-managers may
    # only reach orders/help labels here; every manager label and
    # the Q&A fallback are manager-only.
    if text not in ("🧾 سفارش‌ها", "📦 سفارش‌ها", "❓ راهنما",
                    "🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"):
        from handlers.access import deny_non_manager
        if await deny_non_manager(update, context):
            return
    if text == "➕ بیشتر":
        await update.message.reply_text("➕ بیشتر", reply_markup=menu.more_menu_keyboard(1))
        return
    if text in ("🏠 منوی اصلی",):
        await update.message.reply_text("منوی اصلی سنگستوون — یک گزینه را انتخاب کن.",
                                        reply_markup=menu.main_menu_keyboard())
        return
    if text == "🛒 سفارش مجدد":
        # v1.10.0: removed feature — old reply keyboard label.
        await update.message.reply_text(
            "بخش سفارش مجدد حذف شده است.",
            reply_markup=menu.main_menu_keyboard())
        return
    fn = _SIMPLE.get(text)
    if fn is not None:
        context.args = []
        await fn(update, context)
        return
    # Not a menu label — let the Q&A fallback handle it.
    from handlers.qa import qa_fallback
    await qa_fallback(update, context)
