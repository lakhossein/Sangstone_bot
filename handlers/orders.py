"""Core order capabilities (report-only for status).

/orders — list open Digikala orders + local manual orders, paginated,
each expandable to full detail.
/order <id> — full detail of one order (items, amounts, deadlines,
status, timeline from order_status_history).
/neworder — LOCAL manual order registration only. Digikala has no
seller order-creation endpoint (POST /orders does not exist in the
spec), so a manual order is stored in the bot DB only, marked
"manual", and never sent to Digikala. It appears in /orders lists
and in shipping reminders.

Order status is REPORT-ONLY (seller instruction 2026-12-07): the bot
never changes an order's status. scheduler.orders_poll detects
changes in Digikala, records them and notifies the admin.
"""
from __future__ import annotations

from datetime import datetime, timedelta

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler, MessageHandler, filters

from config import settings
from db import (
    freshness_line,
    get_order,
    insert_manual_order,
    list_orders,
    list_status_history,
    search_orders_db,
)
from utils import fa_num, fmt_toman, parse_price

PAGE_SIZE = 5

STATUS_FA = {
    "awaiting_shipment": "در انتظار ارسال",
    "processed": "پردازش‌شده",
    "canceled": "لغوشده",
    "returned": "مرجوع‌شده",
    "registered_locally": "ثبت محلی (دستی)",
    "pending": "در انتظار",
    "processing": "در حال پردازش",
    "edited": "ویرایش‌شده",
    "rejected": "ردشده",
    "awaited_drop_off": "در انتظار تحویل",
    "delayed_drop_off": "تاخیر در تحویل",
}

# /neworder conversation states
NO_TITLE, NO_QTY, NO_AMOUNT, NO_DEADLINE, NO_CUSTOMER, NO_CONFIRM = range(6)


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


def _deadline_short(value: str | None) -> str:
    if not value:
        return "—"
    return str(value)[:10]


def _order_lines(o: dict) -> str:
    return (
        f"📦 سفارش {o['order_id']}\n"
        f"کالا: {o.get('product_title') or '—'}\n"
        f"تعداد: {fa_num(o.get('quantity') or 1)} • مبلغ: {fmt_toman(o.get('amount') or 0)}\n"
        f"وضعیت: {_status_fa(o.get('status'))}\n"
        f"مهلت ارسال: {_deadline_short(o.get('ship_deadline'))}"
    )


def _detail_text(o: dict, timeline: list[dict]) -> str:
    lines = [
        f"📦 سفارش {o['order_id']}",
        f"کالا: {o.get('product_title') or '—'}",
        f"تعداد: {fa_num(o.get('quantity') or 1)}",
        f"قیمت واحد: {fmt_toman(o.get('unit_price') or 0)}",
        f"مبلغ کل: {fmt_toman(o.get('amount') or 0)}",
        f"وضعیت: {_status_fa(o.get('status'))}",
        f"نوع ارسال: {o.get('shipping_type') or '—'}",
        f"ثبت: {o.get('created_at') or '—'}",
        f"مهلت ارسال: {_deadline_short(o.get('ship_deadline'))}",
        f"منبع: {'دیجی‌کالا' if o.get('source') == 'digikala' else 'ثبت دستی (محلی)'}",
    ]
    if o.get("order_item_id"):
        lines.append(f"شناسه قلم: {o['order_item_id']}")
    if o.get("customer_name"):
        lines.append(f"مشتری: {o['customer_name']}")
    if o.get("notes"):
        lines.append(f"یادداشت: {o['notes']}")
    if timeline:
        lines.append("\n🕐 خط زمانی وضعیت:")
        for h in reversed(timeline):
            old = _status_fa(h.get("old_status")) if h.get("old_status") else "—"
            lines.append(f"  {h.get('changed_at', '')[:16]}: {old} ← {_status_fa(h.get('new_status'))}")
    return "\n".join(lines)


async def _maybe_refresh(context) -> None:
    """Trigger a background refresh (rate-limited) if the DB has no
    orders yet — never block the reply on a live call."""
    from cache import request_refresh
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    if client is not None:
        await request_refresh(client, notifier)


async def orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    # DB-first: reply instantly from stored orders; the background
    # refresh job keeps them fresh. No live call is awaited here.
    args = context.args or []
    if args:
        await order_command(update, context)
        return
    await _maybe_refresh(context)
    await _send_orders_page(update.message, 0)


async def _send_orders_page(message, page: int) -> None:
    offset = page * PAGE_SIZE
    rows = await list_orders(settings.database_path, limit=PAGE_SIZE + 1, offset=offset)
    has_next = len(rows) > PAGE_SIZE
    rows = rows[:PAGE_SIZE]
    fresh = await freshness_line(settings.database_path, "orders")
    if not rows:
        await message.reply_text(f"سفارشی ثبت نشده است.\nسفارش دستی: /neworder\n\n{fresh}")
        return
    lines = [_order_lines(o) for o in rows]
    kb_rows = [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"orders:page:{page - 1}"))
    nav.append(InlineKeyboardButton(f"صفحه {fa_num(page + 1)}", callback_data="noop"))
    if has_next:
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"orders:page:{page + 1}"))
    kb_rows.append(nav)
    kb_rows.append([InlineKeyboardButton("➕ ثبت سفارش دستی", callback_data="orders:new"),
                    InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now")])
    kb_rows.append([InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    await message.reply_text(
        f"<b>📦 سفارش‌ها:</b>\n\n" + "\n\n".join(lines) + f"\n\n{fresh}",
        reply_markup=InlineKeyboardMarkup(kb_rows), parse_mode="HTML",
    )


async def order_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Usage: /order <order_id> — full detail, or /orders <order_id>."""
    args = context.args or []
    if not args:
        await update.message.reply_text("شناسه سفارش را بفرست: /order <شناسه>\nمثال: /order 393606467")
        return
    order_id = str(args[0]).strip()
    # DB-first: search stored orders by id or title, no live call.
    stored = await get_order(settings.database_path, order_id)
    if not stored:
        hits = await search_orders_db(settings.database_path, order_id)
        stored = hits[0] if hits else None
    if not stored:
        await update.message.reply_text(f"سفارش {order_id} پیدا نشد.\nفهرست سفارش‌ها: /orders")
        return
    await _maybe_refresh(context)
    timeline = await list_status_history(settings.database_path, order_id)
    fresh = await freshness_line(settings.database_path, "orders")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🕐 خط زمانی", callback_data=f"orders:timeline:{order_id}")],
        [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
        [InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
         InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
    ])
    await update.message.reply_text(_detail_text(stored, timeline) + f"\n\n{fresh}", reply_markup=kb)


async def orders_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data == "orders:new":
        await query.edit_message_text("برای ثبت سفارش دستی، دستور /neworder را بفرست.")
        return
    if data.startswith("orders:page:"):
        page = int(data.rsplit(":", 1)[1])
        rows = await list_orders(settings.database_path, limit=PAGE_SIZE + 1, offset=page * PAGE_SIZE)
        has_next = len(rows) > PAGE_SIZE
        rows = rows[:PAGE_SIZE]
        if not rows and page > 0:
            await query.edit_message_text("صفحه‌ای نیست.")
            return
        lines = [_order_lines(o) for o in rows]
        kb_rows = [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"orders:page:{page - 1}"))
        nav.append(InlineKeyboardButton(f"صفحه {fa_num(page + 1)}", callback_data="noop"))
        if has_next:
            nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"orders:page:{page + 1}"))
        kb_rows.append(nav)
        await query.edit_message_text("📦 سفارش‌ها:\n\n" + "\n\n".join(lines), reply_markup=InlineKeyboardMarkup(kb_rows))
        return
    if data.startswith("orders:detail:") or data.startswith("orders:timeline:"):
        order_id = data.rsplit(":", 1)[1]
        stored = await get_order(settings.database_path, order_id)
        if not stored:
            await query.edit_message_text("سفارش پیدا نشد.")
            return
        timeline = await list_status_history(settings.database_path, order_id)
        kb = InlineKeyboardMarkup([[InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")]])
        await query.edit_message_text(_detail_text(stored, timeline), reply_markup=kb)
        return


# -- /neworder: local manual registration ------------------------------
async def neworder_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await update.message.reply_text(
        "➕ ثبت سفارش دستی (فقط در ربات، به دیجی‌کالا فرستاده نمی‌شود).\n"
        "نام کالا را بفرست:"
    )
    return NO_TITLE


async def _neworder_title(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    context.user_data["neworder"] = {"product_title": (update.message.text or "").strip()}
    await update.message.reply_text("تعداد را بفرست (عدد):")
    return NO_QTY


async def _neworder_qty(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip().translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
    if not text.isdigit() or int(text) <= 0:
        await update.message.reply_text("تعداد معتبر نیست؛ فقط عدد بفرست.")
        return NO_QTY
    context.user_data["neworder"]["quantity"] = int(text)
    await update.message.reply_text("مبلغ کل را بفرست (فقط عدد، به تومان):")
    return NO_AMOUNT


async def _neworder_amount(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    amount = parse_price(update.message.text or "")
    if amount is None:
        await update.message.reply_text("مبلغ معتبر نیست؛ فقط عدد بفرست.")
        return NO_AMOUNT
    context.user_data["neworder"]["amount"] = amount
    context.user_data["neworder"]["unit_price"] = amount // max(1, context.user_data["neworder"]["quantity"])
    await update.message.reply_text(
        "مهلت ارسال را بفرست (YYYY-MM-DD، مثلاً 2026-12-10) یا «-» برای ۳ روز دیگر:"
    )
    return NO_DEADLINE


async def _neworder_deadline(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    if text in ("-", "—"):
        deadline = (datetime.now() + timedelta(days=3)).date().isoformat()
    else:
        try:
            deadline = datetime.strptime(text, "%Y-%m-%d").date().isoformat()
        except ValueError:
            await update.message.reply_text("تاریخ معتبر نیست؛ به شکل YYYY-MM-DD بفرست (مثلاً 2026-12-10) یا «-».")
            return NO_DEADLINE
    context.user_data["neworder"]["ship_deadline"] = deadline
    await update.message.reply_text("نام مشتری (اختیاری) را بفرست یا «-» برای رد شدن:")
    return NO_CUSTOMER


async def _neworder_customer(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    text = (update.message.text or "").strip()
    context.user_data["neworder"]["customer_name"] = None if text in ("-", "—") else text
    o = context.user_data["neworder"]
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید و ثبت", callback_data="neworder:confirm"),
         InlineKeyboardButton("❌ لغو", callback_data="neworder:cancel")]
    ])
    await update.message.reply_text(
        "تایید می‌کنی؟ (ثبت محلی — به دیجی‌کالا فرستاده نمی‌شود)\n"
        f"📦 {o['product_title']}\nتعداد: {fa_num(o['quantity'])} • مبلغ: {fmt_toman(o['amount'])}\n"
        f"مهلت ارسال: {o['ship_deadline']}"
        + (f"\nمشتری: {o['customer_name']}" if o.get("customer_name") else ""),
        reply_markup=kb,
    )
    return NO_CONFIRM


async def _neworder_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if query.data == "neworder:cancel":
        await query.edit_message_text("❌ ثبت سفارش دستی لغو شد.")
        return ConversationHandler.END
    o = context.user_data.get("neworder", {})
    oid = await insert_manual_order(settings.database_path, query.from_user.id, o)
    await query.edit_message_text(
        f"✅ سفارش دستی ثبت شد (فقط در ربات).\nشناسه: {oid}\n📦 {o.get('product_title')}\n"
        f"مبلغ: {fmt_toman(o.get('amount') or 0)} • مهلت ارسال: {o.get('ship_deadline')}"
    )
    return ConversationHandler.END


def neworder_conversation():
    from telegram.ext import CallbackQueryHandler, CommandHandler
    return ConversationHandler(
        entry_points=[CommandHandler("neworder", neworder_command),
                      MessageHandler(filters.Regex(r"^➕ ثبت سفارش دستی$"), neworder_command)],
        states={
            NO_TITLE: [MessageHandler(filters.TEXT & ~filters.COMMAND, _neworder_title)],
            NO_QTY: [MessageHandler(filters.TEXT & ~filters.COMMAND, _neworder_qty)],
            NO_AMOUNT: [MessageHandler(filters.TEXT & ~filters.COMMAND, _neworder_amount)],
            NO_DEADLINE: [MessageHandler(filters.TEXT & ~filters.COMMAND, _neworder_deadline)],
            NO_CUSTOMER: [MessageHandler(filters.TEXT & ~filters.COMMAND, _neworder_customer)],
            NO_CONFIRM: [CallbackQueryHandler(_neworder_confirm, pattern=r"^neworder:(confirm|cancel)$")],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
