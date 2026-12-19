"""/refresh + «🔄 تازه‌کردن» button (v1.0, DB-first).

Triggers the background refresh job immediately (rate-limited to once
per 2 minutes) and replies INSTANTLY from the cache saying a refresh is
running — no handler ever awaits a live Digikala call before replying.
When the refresh finishes, the bot sends the new last-updated time.

Design B, v1.1.1 (audit H1 + M5): the completion message now uses
PERSIAN dataset labels (no raw English names) and carries a
«👀 دیدن داده‌های تازه» button that re-renders the section the user
was viewing (format.remember_view/last_view) instead of leaving the
user on a stale screen.
"""
from __future__ import annotations

from types import SimpleNamespace

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from cache import request_refresh
from config import settings
from db import list_cache_meta
from handlers.format import delete_message_quietly, home_row, is_photo_message, last_view, title
from handlers.format import answer_query
from utils import fa_num, tehran_now_jalali

DATASET_FA = {
    "orders": "سفارش‌ها", "orders_open": "سفارش‌های باز",
    "orders_history": "سابقه سفارش‌ها", "products": "کالاها",
    "products_seller": "کل کالاهای فروشنده", "questions": "سوال‌ها",
    "packages": "بسته‌ها", "shipments": "محموله‌ها",
    "settlements": "تسویه‌ها", "sales_history": "تاریخچه فروش",
    "performance": "عملکرد فروشنده", "promotions": "پروموشن‌ها",
}


async def _on_done(counts: dict, chat_id: int, context: ContextTypes.DEFAULT_TYPE) -> None:
    try:
        meta = await list_cache_meta(settings.database_path)
        lines = [f"• {DATASET_FA.get(m['dataset'], m['dataset'])}: {fa_num(m['row_count'])} ردیف" for m in meta]
        await context.bot.send_message(
            chat_id=chat_id,
            text=f"{title('✅', 'تازه‌کردن کامل شد')} — {tehran_now_jalali()}\n" + "\n".join(lines),
            # v1.1.2 (audit P1-9): completion now has Home too, not only
            # «دیدن داده‌های تازه».
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("👀 دیدن داده‌های تازه", callback_data="refresh:reopen")],
                [InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
            ]),
            parse_mode="HTML",
        )
    except Exception:
        pass


async def _reopen_view(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Re-render the section the user was viewing (audit H1)."""
    # v1.2.0 fix: this imported a non-existent `handlers.questions`
    # module (the module is `buyer_questions`, imported below) — the
    # ImportError meant «دیدن داده‌های تازه» crashed on EVERY reopen,
    # so the filtered view could never be re-rendered. The live smoke
    # test never exercised _reopen_view, which is why it went unnoticed.
    from handlers import analytics, goal, orders, products, settlement, suggest
    from handlers import buyer_questions
    view = last_view(context)
    query = update.callback_query
    if not view:
        await query.edit_message_text("داده‌ها تازه شد؛ از منوی اصلی یک بخش را انتخاب کن.",
                                      reply_markup=InlineKeyboardMarkup([[
                                          InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]))
        return
    kind, page, arg = view.get("kind"), view.get("page", 0), view.get("arg", "")
    msg = query.message
    upd = SimpleNamespace(message=msg, effective_user=query.from_user,
                          effective_chat=msg.chat if hasattr(msg, "chat") else None)
    if kind == "orders":
        # v1.2.0: the remembered view arg carries the filter, so
        # «دیدن داده‌های تازه» re-renders the FILTERED view instead
        # of dropping the filter (audit H1, filter edition).
        # v1.2.2: the current message may be a photo detail if the
        # user refreshed from there — edit caption, else text.
        filter_key = orders._valid_filter(arg) if arg else "all"
        text, rows, has_next, total_pages, counts = await orders._orders_page_text(page, filter_key)
        kb = orders._list_keyboard(rows, page, has_next, total_pages, filter_key, counts)
        if is_photo_message(query.message):
            # A list is always text: delete the photo, send the list.
            await delete_message_quietly(query.message)
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
        else:
            await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    elif kind == "order_detail" and arg:
        from db import get_order, list_status_history
        # v1.2.0: arg is "order_id|filter:page" (plain order_id from
        # older views still works — filter defaults to «همه» page 0).
        order_id, _, back = arg.partition("|")
        filter_key, _, back_page = (back or "all:0").partition(":")
        try:
            back_page_n = int(back_page)
        except ValueError:
            back_page_n = 0
        stored = await get_order(settings.database_path, order_id)
        if stored:
            timeline = await list_status_history(settings.database_path, order_id)
            fresh = await orders.freshness_line(settings.database_path, "orders")
            # v1.2.2: photo-aware re-render — caption edit when the
            # detail is already a photo, delete + photo when a text
            # detail gains an image, delete + text when it loses one.
            from handlers.access import can_mark_procurement as _can_mark
            await orders._edit_order_detail(
                query, stored, timeline, fresh, filter_key, back_page_n,
                context, item_page=int(page or 0),
                can_mark=_can_mark(update, context))
        else:
            # v1.1.2 (audit P1-4): error edits used to strip all buttons.
            await orders._edit_order_not_found(query)
    elif kind == "products":
        # v1.4.0: re-render products home or the remembered status page.
        _status, _, _filter = (arg or "").partition(":")
        if _status in products.STATUS_FA:
            text, kb = await products._status_view(
                _status, page, products._valid_match_filter(_filter))
        else:
            text, kb = await products._home_view()
        if is_photo_message(query.message):
            await delete_message_quietly(query.message)
            await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
        else:
            await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    elif kind == "analytics":
        text, chart = await analytics._page_text(page, context)
        if chart:
            try:
                await query.message.delete()
            except Exception:
                pass
            await query.message.reply_photo(photo=chart, caption=text, reply_markup=analytics._keyboard(page), parse_mode="HTML")
        else:
            # v1.1.2 (audit P0-2): current message may be a chart photo.
            await analytics._edit_text_or_caption(query, text, analytics._keyboard(page))
    elif kind == "questions":
        rows, has_next, total_pages, total, unans, start = \
            await buyer_questions._page_rows_full(page)
        fresh = await buyer_questions._fresh()
        await query.edit_message_text(
            buyer_questions._list_text(rows, page, total_pages, fresh,
                                       total_all=total,
                                       unanswered_all=unans, start=start),
            reply_markup=buyer_questions._list_keyboard(
                rows, page, has_next, start=start), parse_mode="HTML")
    elif kind == "question_detail" and arg:
        from db import get_question_cache
        q = await get_question_cache(settings.database_path, arg)
        if q:
            fresh = await buyer_questions._fresh()
            await query.edit_message_text(buyer_questions._detail_text(q, fresh),
                                          reply_markup=buyer_questions._detail_keyboard(q), parse_mode="HTML")
        else:
            # v1.1.2 (audit P1-4): error edits used to strip all buttons.
            await query.edit_message_text(
                "سوال پیدا نشد.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 فهرست سوال‌ها", callback_data="q:list")],
                    home_row(),
                ]))
    elif kind == "goal":
        await goal.goal_command(upd, context)
    elif kind == "settlement":
        await settlement.settlement_command(upd, context)
    elif kind == "suggest":
        await suggest.suggest_command(upd, context)
    else:
        await query.edit_message_text("داده‌ها تازه شد؛ از منوی اصلی یک بخش را انتخاب کن.",
                                      reply_markup=InlineKeyboardMarkup([[
                                          InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]))


async def refresh_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    chat_id = update.effective_chat.id
    if client is None:
        await update.message.reply_text("تازه‌کردن در دسترس نیست.")
        return

    async def _done(counts: dict) -> None:
        await _on_done(counts, chat_id, context)

    started = await request_refresh(client, notifier, on_done=_done)
    if started:
        await update.message.reply_text(
            "🔄 تازه‌کردن داده‌ها شروع شد؛ نتیجه همین‌جا اعلام می‌شود.\n"
            "تا آماده شدن، پاسخ‌ها از آخرین داده‌های ذخیره‌شده داده می‌شود."
        )
    else:
        await update.message.reply_text(
            "🔄 یک تازه‌کردن همین حالا در جریان است (یا کمتر از ۲ دقیقه پیش انجام شده)؛ لطفاً کمی صبر کن."
        )


async def refresh_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data == "refresh:reopen":
        await _reopen_view(update, context)
        return
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    chat_id = update.effective_chat.id
    if client is None:
        await query.edit_message_text(
            "تازه‌کردن در دسترس نیست.",
            reply_markup=InlineKeyboardMarkup([home_row()]))
        return

    async def _done(counts: dict) -> None:
        await _on_done(counts, chat_id, context)

    started = await request_refresh(client, notifier, on_done=_done)
    if started:
        await query.message.reply_text(
            "🔄 تازه‌کردن داده‌ها شروع شد؛ نتیجه همین‌جا اعلام می‌شود.",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]]),
        )
    else:
        # v1.1.2 (audit P2-14): rate-limited reply now has buttons.
        await query.message.reply_text(
            "🔄 یک تازه‌کردن همین حالا در جریان است؛ لطفاً کمی صبر کن.",
            reply_markup=InlineKeyboardMarkup([home_row()]),
        )
