"""Core order capabilities (report-only for status) — Design B, v1.1.1.

Card screens: bold title → key line → • label:value lines → freshness.
No <pre> tables (Design D). Max 5 items per page (Design C). Page
indicator is plain text, never a noop button (audit M1). Order detail
shows the order date (M3) and the timeline reads «از … به …» (M4);
the dead timeline button is gone (M2). Refresh re-renders the current
view via format.remember_view (H1).

Manual order registration (/neworder) was REMOVED in v1.1.0: only real
Digikala orders are shown. Order status is REPORT-ONLY (seller
instruction 2026-12-07): the bot never changes an order's status.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import (
    freshness_line,
    get_order,
    list_orders,
    list_status_history,
    orders_summary,
    search_orders_db,
)
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, empty_state, home_row, kv,
    last_view, page_text, remember_view, title,
)
from utils import fa_num, fmt_toman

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
    if not value:
        return "—"
    from handlers.format import fmt_jalali
    return fmt_jalali(value)


def _is_digikala(o: dict) -> bool:
    return o.get("source") != "manual" and not str(o.get("order_id") or "").startswith("LOCAL-")


def _order_line(o: dict) -> str:
    """One line per order (Design C): id isolated, amount + status."""
    return (f"• سفارش <code>{escape(str(o['order_id']))}</code> — "
            f"{fmt_toman(o.get('amount') or 0)} — {_status_fa(o.get('status'))}")


def _detail_text(o: dict, timeline: list[dict]) -> str:
    from handlers.format import fmt_jalali_dt
    lines = [
        kv("کالا", o.get("product_title") or "—"),
        kv("تعداد", fa_num(o.get("quantity") or 1)),
        kv("قیمت واحد", fmt_toman(o.get("unit_price") or 0)),
        kv("مبلغ کل", fmt_toman(o.get("amount") or 0)),
        kv("وضعیت", _status_fa(o.get("status"))),
        kv("نوع ارسال", o.get("shipping_type") or "—"),
        kv("مهلت ارسال", _deadline_short(o.get("ship_deadline"))),
    ]
    if o.get("created_at"):
        lines.append(kv("ثبت", fmt_jalali_dt(o.get("created_at"))))
    if o.get("order_item_id"):
        lines.append(kv("شناسه قلم", str(o["order_item_id"])))
    if timeline:
        lines.append("")
        lines.append("<b>🕐 خط زمانی وضعیت:</b>")
        for h in reversed(timeline):
            old = _status_fa(h.get("old_status")) if h.get("old_status") else "—"
            # RTL-safe: «از … به …», no arrow (audit M4).
            lines.append(f"  {fmt_jalali_dt(h.get('changed_at', ''))}: از {old} به {_status_fa(h.get('new_status'))}")
    return card(
        "📦", f"سفارش {o['order_id']}",
        key=f"مبلغ کل: <b>{fmt_toman(o.get('amount') or 0)}</b>",
        lines=lines,
    )


async def _maybe_refresh(context) -> None:
    from cache import request_refresh
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    if client is not None:
        await request_refresh(client, notifier)


def _list_keyboard(rows: list[dict], page: int, has_next: bool, total_pages: int) -> InlineKeyboardMarkup:
    kb_rows = [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
    nav = []
    if page > 0:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"orders:page:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"orders:page:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.append(home_row())
    return InlineKeyboardMarkup(kb_rows)


async def _orders_page_text(page: int) -> tuple[str, list[dict], bool, int]:
    # v1.1.3 (performance): SQL-side pagination — the old code fetched
    # 1000 rows and filtered/sliced in Python on every page click
    # (SCAN + TEMP B-TREE; 15 ms at 10k rows, growing linearly).
    # The header counts come from one SQL aggregate instead.
    summary = await orders_summary(settings.database_path, "digikala")
    total = summary["total"]
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = await list_orders(settings.database_path, limit=PAGE_SIZE,
                             offset=page * PAGE_SIZE, source="digikala")
    has_next = page < total_pages - 1
    fresh = await freshness_line(settings.database_path, "orders")
    if not rows:
        return empty_state("📦", "سفارش‌ها", "سفارشی ثبت نشده است.", fresh), rows, has_next, total_pages
    open_count = summary["open"]
    text = card(
        "📦", "سفارش‌ها",
        key=f"سفارش‌های باز: <b>{fa_num(open_count)}</b> — از {fa_num(total)} سفارش",
        lines=[_order_line(o) for o in rows] + [page_text(page + 1, total_pages)],
        fresh=fresh,
        crumb=breadcrumb("home", "سفارش‌ها"),
    )
    return text, rows, has_next, total_pages


async def _send_orders_page(message, page: int) -> None:
    text, rows, has_next, total_pages = await _orders_page_text(page)
    await message.reply_text(text, reply_markup=_list_keyboard(rows, page, has_next, total_pages), parse_mode="HTML")


async def orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if args:
        await order_command(update, context)
        return
    await _maybe_refresh(context)
    remember_view(context, "orders", 0)
    await _send_orders_page(update.message, 0)


async def order_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if not args:
        # v1.1.2 (audit P2-14): no-arg reply now has buttons, not bare text.
        await update.message.reply_text(
            "شناسه سفارش را بفرست: /order <شناسه>\nمثال: /order 393606467",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
                home_row(),
            ]))
        return
    order_id = str(args[0]).strip()
    stored = await get_order(settings.database_path, order_id)
    if not stored or not _is_digikala(stored):
        hits = [h for h in await search_orders_db(settings.database_path, order_id) if _is_digikala(h)]
        stored = hits[0] if hits else None
    if not stored:
        await update.message.reply_text(
            f"سفارش {order_id} پیدا نشد.\nفهرست سفارش‌ها: /orders",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
                home_row(),
            ]))
        return
    await _maybe_refresh(context)
    remember_view(context, "order_detail", 0, order_id)
    timeline = await list_status_history(settings.database_path, order_id)
    fresh = await freshness_line(settings.database_path, "orders")
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
        home_row(),
    ])
    await update.message.reply_text(_detail_text(stored, timeline) + f"\n\n<i>{escape(fresh)}</i>", reply_markup=kb, parse_mode="HTML")


async def orders_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data.startswith("orders:page:"):
        page = int(data.rsplit(":", 1)[1])
        remember_view(context, "orders", page)
        text, rows, has_next, total_pages = await _orders_page_text(page)
        await query.edit_message_text(text, reply_markup=_list_keyboard(rows, page, has_next, total_pages), parse_mode="HTML")
        return
    if data.startswith("orders:detail:"):
        order_id = data.rsplit(":", 1)[1]
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            # v1.1.2 (audit P1-4): error edits used to strip all buttons.
            await query.edit_message_text(
                "سفارش پیدا نشد.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
                    home_row(),
                ]))
            return
        remember_view(context, "order_detail", 0, order_id)
        timeline = await list_status_history(settings.database_path, order_id)
        fresh = await freshness_line(settings.database_path, "orders")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:page:0")],
            home_row(),
        ])
        await query.edit_message_text(_detail_text(stored, timeline) + f"\n\n<i>{escape(fresh)}</i>", reply_markup=kb, parse_mode="HTML")
        return
