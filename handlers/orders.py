"""Core order capabilities (report-only for status) — v1.1.0.

/orders — paginated list of Digikala orders from the DB cache.
/order <id> — full detail of one order (items, amounts, deadlines,
status, timeline from order_status_history).

Manual order registration (/neworder) was REMOVED in v1.1.0: the bot
only shows real Digikala orders. Rows with source='manual' (if any
exist in the DB — 0 at removal time, 2026-12-07) are excluded from
every view, never deleted. Order status is REPORT-ONLY (seller
instruction 2026-12-07): the bot never changes an order's status.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import (
    freshness_line,
    get_order,
    list_orders,
    list_status_history,
    search_orders_db,
)
from handlers.format import fmt_jalali, fmt_jalali_dt, fmt_table, home_row, title
from utils import fa_num, fmt_toman

PAGE_SIZE = 5

STATUS_FA = {
    "awaiting_shipment": "در انتظار ارسال",
    "processed": "پردازش‌شده",
    "canceled": "لغوشده",
    "returned": "مرجوع‌شده",
    "pending": "در انتظار",
    "processing": "در حال پردازش",
    "edited": "ویرایش‌شده",
    "rejected": "ردشده",
    "awaited_drop_off": "در انتظار تحویل",
    "delayed_drop_off": "تاخیر در تحویل",
}


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


def _deadline_short(value: str | None) -> str:
    """Ship deadline as a Shamsi date, e.g. «۱۸ آذر ۱۴۰۵»."""
    if not value:
        return "—"
    return fmt_jalali(value)


def _is_digikala(o: dict) -> bool:
    """Only real Digikala orders are shown (manual rows excluded)."""
    return o.get("source") != "manual" and not str(o.get("order_id") or "").startswith("LOCAL-")


def _order_table(rows: list[dict]) -> str:
    return fmt_table(
        ["شناسه", "کالا", "مبلغ", "وضعیت"],
        [[str(o["order_id"])[-6:], (o.get("product_title") or "—")[:18],
          fmt_toman(o.get("amount") or 0), _status_fa(o.get("status"))] for o in rows],
    )


def _detail_text(o: dict, timeline: list[dict]) -> str:
    lines = [
        title("📦", f"سفارش {o['order_id']}"),
        f"کالا: {o.get('product_title') or '—'}",
        f"تعداد: {fa_num(o.get('quantity') or 1)}",
        f"قیمت واحد: {fmt_toman(o.get('unit_price') or 0)}",
        f"مبلغ کل: {fmt_toman(o.get('amount') or 0)}",
        f"وضعیت: {_status_fa(o.get('status'))}",
        f"نوع ارسال: {o.get('shipping_type') or '—'}",
        f"مهلت ارسال: {_deadline_short(o.get('ship_deadline'))}",
    ]
    if o.get("order_item_id"):
        lines.append(f"شناسه قلم: {o['order_item_id']}")
    if timeline:
        lines.append("\n🕐 <b>خط زمانی وضعیت:</b>")
        for h in reversed(timeline):
            old = _status_fa(h.get("old_status")) if h.get("old_status") else "—"
            lines.append(f"  {fmt_jalali_dt(h.get('changed_at', ''))}: {old} ← {_status_fa(h.get('new_status'))}")
    return "\n".join(lines)


async def _maybe_refresh(context) -> None:
    """Trigger a background refresh (rate-limited) — never block the
    reply on a live call."""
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
    rows = [o for o in await list_orders(settings.database_path, limit=PAGE_SIZE + 1, offset=offset) if _is_digikala(o)]
    has_next = len(rows) > PAGE_SIZE
    rows = rows[:PAGE_SIZE]
    fresh = await freshness_line(settings.database_path, "orders")
    if not rows:
        await message.reply_text(f"{title('📦', 'سفارش‌ها')}\nسفارشی ثبت نشده است.\n\n{fresh}",
                                 reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    kb_rows = [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"orders:page:{page - 1}"))
    nav.append(InlineKeyboardButton(f"صفحه {fa_num(page + 1)}", callback_data="noop"))
    if has_next:
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"orders:page:{page + 1}"))
    kb_rows.append(nav)
    kb_rows.append(home_row())
    await message.reply_text(
        f"{title('📦', 'سفارش‌ها')}\n\n{_order_table(rows)}\n\n{fresh}",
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
    if not stored or not _is_digikala(stored):
        hits = [h for h in await search_orders_db(settings.database_path, order_id) if _is_digikala(h)]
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
        home_row(),
    ])
    await update.message.reply_text(_detail_text(stored, timeline) + f"\n\n{fresh}", reply_markup=kb, parse_mode="HTML")


async def orders_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data.startswith("orders:page:"):
        page = int(data.rsplit(":", 1)[1])
        rows = [o for o in await list_orders(settings.database_path, limit=PAGE_SIZE + 1, offset=page * PAGE_SIZE) if _is_digikala(o)]
        has_next = len(rows) > PAGE_SIZE
        rows = rows[:PAGE_SIZE]
        if not rows and page > 0:
            await query.edit_message_text("صفحه‌ای نیست.")
            return
        fresh = await freshness_line(settings.database_path, "orders")
        kb_rows = [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"orders:page:{page - 1}"))
        nav.append(InlineKeyboardButton(f"صفحه {fa_num(page + 1)}", callback_data="noop"))
        if has_next:
            nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"orders:page:{page + 1}"))
        kb_rows.append(nav)
        kb_rows.append(home_row())
        await query.edit_message_text(f"{title('📦', 'سفارش‌ها')}\n\n{_order_table(rows)}\n\n{fresh}",
                                      reply_markup=InlineKeyboardMarkup(kb_rows), parse_mode="HTML")
        return
    if data.startswith("orders:detail:") or data.startswith("orders:timeline:"):
        order_id = data.rsplit(":", 1)[1]
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await query.edit_message_text("سفارش پیدا نشد.")
            return
        timeline = await list_status_history(settings.database_path, order_id)
        fresh = await freshness_line(settings.database_path, "orders")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
            home_row(),
        ])
        await query.edit_message_text(_detail_text(stored, timeline) + f"\n\n{fresh}", reply_markup=kb, parse_mode="HTML")
        return
