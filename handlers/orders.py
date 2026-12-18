"""Core order capabilities (report-only for status) — Design B, v1.1.1.

Card screens: bold title → key line → • label:value lines → freshness.
No <pre> tables (Design D). Max 5 items per page (Design C). Page
indicator is plain text, never a noop button (audit M1). Order detail
shows the order date (M3) and the timeline reads «از … به …» (M4);
the dead timeline button is gone (M2). Refresh re-renders the current
view via format.remember_view (H1).

v1.2.0 (orders filter): /orders is filterable by status — five chips
(همه / 🚚 برای ارسال / پردازش / لغوشده / مرجوع‌شده) with live counts
from one SQL aggregate. «برای ارسال» is the primary view: the new
orders that must be shipped, sorted by ship deadline (soonest first).
Order detail shows more real info: registration with weekday, ship
deadline with weekday + time remaining (only for open orders, only
when Digikala actually provides a deadline — never invented), and the
variant id. Detail Back preserves the filter + page the user came
from. Filtering is DB-first (one aggregate + one page query, no live
Digikala call on tap).

v1.3.0 (Basalam info): order detail carries «🛍 اطلاعات در باسلام»
below [Back, Refresh]; it resolves variant -> DKP -> Basalam pid
(exact-title fallback only) and shows the Basalam photo, title and
Toman price from cache/prefetch, fetching live only when stale.

v1.4.3 (all item photos): a multi-item order detail shows the
photo of EVERY item as an album (sendMediaGroup, supported by both
Telegram and Bale tapi.bale.ai), caption = full detail card on the
first photo; media groups cannot carry inline buttons, so the
keyboard rides on a short follow-up text message. Items whose
photo is not cached yet are counted in a caption note and fetched
by the background refresh pass — never inline on a tap.

Manual order registration (/neworder) was REMOVED in v1.1.0: only real
Digikala orders are shown. Order status is REPORT-ONLY (seller
instruction 2026-12-07): the bot never changes an order's status.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.ext import ContextTypes

from config import settings
from basalam_live import (
    cache_is_fresh, cached_basalam_image_path, get_or_fetch_basalam_info,
)
from db import (
    freshness_line,
    get_basalam_cache,
    get_catalog_by_dkp,
    get_order,
    get_product_cache,
    resolve_basalam_pid,
    list_order_items,
    list_orders,
    list_status_history,
    orders_summary,
    search_orders_db,
)
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, delete_message_quietly, edit_text_or_caption,
    empty_state, footer_rows, home_row, is_photo_message, kv,
    last_view, page_text, remember_view, title,
)
from order_images import resolve_item_image_paths, resolve_order_image_path
from utils import (
    fa_num, fmt_jalali_dt_weekday, fmt_jalali_short, fmt_jalali_weekday_date,
    fmt_time_remaining, fmt_rial, fmt_toman,
)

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

# v1.2.0 — filter groups. Ten raw statuses would be unusable as chips,
# so they are grouped by what the seller must DO. Grouping of statuses
# never seen live (awaited_drop_off, delayed_drop_off, rejected,
# edited, pending, processing) is a judgement call, not data.
FILTERS: dict[str, dict] = {
    "all": {
        "label": "همه", "statuses": None,
        "crumb": None, "key_noun": None,
        "empty": "سفارشی ثبت نشده است.",
    },
    "ship": {
        # Primary: the new orders that must be shipped.
        "label": "🚚 برای ارسال",
        "statuses": ("awaiting_shipment", "awaited_drop_off", "delayed_drop_off"),
        "crumb": "برای ارسال", "key_noun": "برای ارسال",
        "empty": "سفارشی برای ارسال نیست.",
    },
    "proc": {
        "label": "پردازش",
        "statuses": ("pending", "processing", "processed", "edited"),
        "crumb": "پردازش", "key_noun": "در پردازش",
        "empty": "سفارشی در حال پردازش نیست.",
    },
    "cancel": {
        "label": "لغوشده",
        "statuses": ("canceled", "rejected"),
        "crumb": "لغوشده", "key_noun": "لغوشده",
        "empty": "سفارش لغوشده‌ای نیست.",
    },
    "return": {
        "label": "مرجوع‌شده",
        "statuses": ("returned",),
        "crumb": "مرجوع‌شده", "key_noun": "مرجوع‌شده",
        "empty": "سفارش مرجوع‌شده‌ای نیست.",
    },
}
FILTER_ORDER = ["ship", "all", "proc", "cancel", "return"]

# Statuses for which a ship deadline is applicable. Closed orders
# (processed / canceled / returned / rejected) never show deadline
# lines — a deadline is meaningless once the order is closed, and
# history rows carry no commitment_date anyway (only the 2 open
# orders have ship_deadline in the live DB).
OPEN_STATUSES = (
    "awaiting_shipment", "awaited_drop_off", "delayed_drop_off",
    "pending", "processing",
)


def _valid_filter(value: str | None) -> str:
    return value if value in FILTERS else "all"


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


def _deadline_short(value: str | None) -> str:
    if not value:
        return "—"
    from handlers.format import fmt_jalali
    return fmt_jalali(value)


def _is_digikala(o: dict) -> bool:
    return o.get("source") != "manual" and not str(o.get("order_id") or "").startswith("LOCAL-")


def _order_line(o: dict, filter_key: str = "all") -> str:
    """One line per order (Design C): id isolated, amount + one
    trailing field that varies by view — status in «همه» (redundant
    inside a single-status view), ship deadline in «برای ارسال»,
    registration date in the other filtered views."""
    base = (f"• سفارش <code>{escape(str(o['order_id']))}</code> — "
            f"{fmt_rial(o.get('amount') or 0)}")
    # v1.4.2: multi-item orders say so — the panel counts items.
    if int(o.get("item_count") or 1) > 1:
        base += f" — {fa_num(o['item_count'])} قلم"
    if filter_key == "ship":
        if o.get("ship_deadline"):
            return base + f" — مهلت {fmt_jalali_short(o['ship_deadline'])}"
        return base + " — مهلت ثبت نشده"
    if filter_key != "all":
        if o.get("created_at"):
            return base + f" — ثبت {fmt_jalali_short(o['created_at'])}"
        return base
    return base + f" — {_status_fa(o.get('status'))}"


def _detail_text(o: dict, timeline: list[dict], items: list[dict] | None = None,
                 items_total: int | None = None) -> str:
    # v1.4.2: multi-item order — list every item (title, qty, amount)
    # instead of pretending the order is its first item. Single-item
    # and pre-v1.4.2 rows (no order_items yet) keep the old layout.
    multi = bool(items) and len(items) > 1
    if multi:
        lines = [
            kv("وضعیت", _status_fa(o.get("status"))),
            kv("نوع ارسال", o.get("shipping_type") or "—"),
            "",
            f"<b>🧺 اقلام سفارش ({fa_num(items_total or len(items))} قلم):</b>",
        ]
        for it in items:
            qty = int(it.get("quantity") or 1)
            lines.append(
                f"• {escape(str(it.get('product_title') or '—'))}"
                + (f" ×{fa_num(qty)}" if qty > 1 else "")
                + f" — {fmt_rial(it.get('amount') or 0)}")
        lines.append(kv("تعداد کل", fa_num(o.get("quantity") or 1)))
    else:
        lines = [
            kv("کالا", o.get("product_title") or "—"),
            kv("تعداد", fa_num(o.get("quantity") or 1)),
            kv("قیمت واحد", fmt_rial(o.get("unit_price") or 0)),
            kv("مبلغ کل", fmt_rial(o.get("amount") or 0)),
            kv("وضعیت", _status_fa(o.get("status"))),
            kv("نوع ارسال", o.get("shipping_type") or "—"),
        ]
    if o.get("created_at"):
        # v1.2.0: registration with weekday («شنبه ۱۴ آذر ۱۴۰۵، ساعت ۰۷:۱۱»).
        lines.append(kv("ثبت", fmt_jalali_dt_weekday(o.get("created_at"))))
    if not multi and o.get("product_variant_id"):
        lines.append(kv("شناسه تنوع", str(o["product_variant_id"])))
    if not multi and o.get("order_item_id"):
        lines.append(kv("شناسه قلم", str(o["order_item_id"])))
    if o.get("status") in OPEN_STATUSES:
        # v1.2.0: deadline is Digikala's real commitment_date, copied
        # verbatim into ship_deadline — never computed, never invented.
        # The stored value is always midnight, so the date is shown
        # with weekday and no time.
        if o.get("ship_deadline"):
            lines.append(kv("مهلت ارسال", fmt_jalali_weekday_date(o.get("ship_deadline"))))
            remaining = fmt_time_remaining(o.get("ship_deadline"))
            if remaining:
                lines.append(kv("زمان باقی‌مانده", remaining))
        else:
            lines.append(kv("مهلت ارسال", "مهلت ارسال در دیجی‌کالا ثبت نشده است"))
    # Closed orders (processed / canceled / returned / rejected) show
    # no deadline lines at all — not applicable, and history rows
    # carry no deadline in the API.
    if timeline:
        lines.append("")
        lines.append("<b>🕐 خط زمانی وضعیت:</b>")
        for h in reversed(timeline):
            old = _status_fa(h.get("old_status")) if h.get("old_status") else "—"
            # RTL-safe: «از … به …», no arrow (audit M4).
            lines.append(f"  {fmt_jalali_dt_weekday(h.get('changed_at', ''))}: از {old} به {_status_fa(h.get('new_status'))}")
    return card(
        "📦", f"سفارش {o['order_id']}",
        key=f"مبلغ کل: <b>{fmt_rial(o.get('amount') or 0)}</b>",
        lines=lines,
    )


# v1.2.2 (order images): photo captions are capped at 1024 chars by
# Telegram (Bale's limit is undocumented — assume the same). The full
# detail card fits today (354 chars, 496 with a 2-entry timeline),
# but a long title + long status history can exceed it.
CAPTION_MAX_CHARS = 900


def _detail_caption(o: dict, timeline: list[dict], fresh: str,
                    items: list[dict] | None = None, note: str = "") -> str:
    """Order detail as a photo caption: the full card, trimmed to the
    caption budget. Timeline lines are dropped oldest-first (they are
    the least useful part); then item lines are dropped from the end
    with a «… و N قلم دیگر» note (v1.4.2 multi-item orders); the
    result is never cut mid-line. The text detail (_detail_text) is
    never capped — only captions are. `note` (v1.4.3 photo-count
    line) is part of the budget and survives trimming."""
    from html import escape as _escape

    def _with_note(text: str) -> str:
        return text + (f"\n\n<i>{_escape(note)}</i>" if note else "")

    text = _with_note(_detail_text(o, timeline, items))
    timeline = list(timeline or [])
    while len(text) + len(fresh) + 2 > CAPTION_MAX_CHARS and timeline:
        timeline = timeline[1:]
        text = _with_note(_detail_text(o, timeline, items))
    shown = list(items or [])
    while len(text) + len(fresh) + 2 > CAPTION_MAX_CHARS and len(shown) > 1:
        shown = shown[:-1]
        text = _detail_text(o, timeline, shown, items_total=len(items or []))
        if len(shown) < len(items or []):
            text += f"\n• … و {fa_num(len(items) - len(shown))} قلم دیگر"
        text = _with_note(text)
    caption = text + (f"\n\n<i>{_escape(fresh)}</i>" if fresh else "")
    if len(caption) > CAPTION_MAX_CHARS:
        cut = caption[:CAPTION_MAX_CHARS].rsplit("\n", 1)[0]
        caption = (cut if cut else caption[:CAPTION_MAX_CHARS]) + "…"
    return caption


async def _order_image(order: dict):
    """Cached product photo for an order (Path), or None.

    DB-first: the file was downloaded by the background refresh
    round. A miss returns None — the caller shows the text detail.
    Never downloads inline (that would put network in the handler
    path and break the 500 ms KPI)."""
    try:
        return await resolve_order_image_path(
            settings.database_path, settings.data_dir(), order)
    except Exception:
        return None


# v1.4.3: album cap — Telegram and Bale both accept 2-10 media per
# sendMediaGroup.
ALBUM_MAX_PHOTOS = 10


def _detail_photos(order: dict, items: list[dict]) -> tuple[list, int, int]:
    """(cached photo paths in item order, missing count, overflow).

    Multi-item orders resolve one cached photo per item; single-item
    (or pre-v1.4.2, no order_items rows) orders keep the aggregate
    row's variant photo. Missing = items whose photo the background
    refresh has not cached yet; overflow = cached photos beyond the
    album cap. Sync file stats only — no downloads on a tap."""
    if items and len(items) > 1:
        paths = resolve_item_image_paths(settings.data_dir(), items)
        have = [p for p in paths if p is not None]
        missing = len(paths) - len(have)
    else:
        from order_images import cached_image_path
        single = cached_image_path(
            settings.data_dir(), str(order.get("product_variant_id") or ""))
        have = [single] if single is not None else []
        missing = 0
    overflow = max(0, len(have) - ALBUM_MAX_PHOTOS)
    return have[:ALBUM_MAX_PHOTOS], missing, overflow


def _photo_note(missing: int, overflow: int) -> str:
    parts = []
    if missing:
        parts.append(f"عکس {fa_num(missing)} قلم در حال آماده‌سازی است؛ "
                     "با تازه‌کردن نمایش داده می‌شود.")
    if overflow:
        parts.append(f"عکس {fa_num(overflow)} قلم دیگر در آلبوم جا نشد.")
    return " ".join(parts)


async def _send_detail_photos(message, order: dict, timeline: list[dict],
                              fresh: str, items: list[dict], kb) -> bool:
    """Send the order detail with EVERY item photo (v1.4.3).

    ≥2 cached photos → album (caption = full detail card on the
    first photo) + a short follow-up text carrying the keyboard
    (media groups cannot carry inline buttons on either platform).
    Exactly 1 → the v1.2.2 single photo + caption + keyboard.
    0 → returns False; the caller sends the text detail.
    An album send failure falls back to sequential photos so the
    user still sees every item."""
    photos, missing, overflow = _detail_photos(order, items)
    if not photos:
        return False
    note = _photo_note(missing, overflow)
    caption = _detail_caption(order, timeline, fresh, items, note=note)
    if len(photos) == 1:
        await message.reply_photo(photo=photos[0].read_bytes(),
                                  caption=caption,
                                  reply_markup=kb, parse_mode="HTML")
        return True
    media = [InputMediaPhoto(media=photos[0].read_bytes(),
                             caption=caption, parse_mode="HTML")]
    media += [InputMediaPhoto(media=p.read_bytes()) for p in photos[1:]]
    try:
        await message.reply_media_group(media=media)
    except Exception:
        # Album rejected (platform quirk) — sequential photos still
        # show every item; keyboard on the first.
        for idx, path in enumerate(photos):
            await message.reply_photo(
                photo=path.read_bytes(),
                caption=caption if idx == 0 else None,
                reply_markup=kb if idx == 0 else None,
                parse_mode="HTML")
        return True
    total = len(items) if items else len(photos)
    await message.reply_text(
        f"📦 سفارش <code>{escape(str(order['order_id']))}</code> — "
        f"{fa_num(total)} قلم، عکس همه قلم‌ها در آلبوم بالا 👆",
        reply_markup=kb, parse_mode="HTML")
    return True


async def _reply_order_detail(message, order: dict, timeline: list[dict],
                              fresh: str, filter_key: str = "all", page: int = 0) -> None:
    """Send order detail as a NEW message (/order command): every
    item photo (album when multi-item) + caption, else text."""
    items = await list_order_items(settings.database_path, order.get("order_id"))
    kb = _detail_keyboard(filter_key, page, order.get("order_id"), items)
    if await _send_detail_photos(message, order, timeline, fresh, items, kb):
        return
    from html import escape as _escape
    _, missing, overflow = _detail_photos(order, items)
    note = _photo_note(missing, overflow)
    text = _detail_text(order, timeline, items)
    if note:
        text += f"\n\n<i>{_escape(note)}</i>"
    await message.reply_text(
        text + (f"\n\n<i>{_escape(fresh)}</i>" if fresh else ""),
        reply_markup=kb, parse_mode="HTML")


async def _edit_order_detail(query, order: dict, timeline: list[dict],
                             fresh: str, filter_key: str = "all", page: int = 0) -> None:
    """Show order detail on the CURRENT message (callback / refresh
    reopen). An album cannot be edited into an existing message, so
    a multi-photo detail always deletes the current message and
    sends album + keyboard message (v1.4.3). Single-photo detail
    keeps the v1.2.2 transitions: photo→photo caption edit in
    place, text→photo delete + photo, photo→text delete + text,
    text→text edit in place."""
    items = await list_order_items(settings.database_path, order.get("order_id"))
    kb = _detail_keyboard(filter_key, page, order.get("order_id"), items)
    photos, missing, overflow = _detail_photos(order, items)
    msg = query.message
    if len(photos) >= 2:
        await delete_message_quietly(msg)
        await _send_detail_photos(msg, order, timeline, fresh, items, kb)
        return
    if len(photos) == 1:
        note = _photo_note(missing, overflow)
        caption = _detail_caption(order, timeline, fresh, items, note=note)
        if is_photo_message(msg):
            await query.edit_message_caption(
                caption=caption, reply_markup=kb, parse_mode="HTML")
            return
        await delete_message_quietly(msg)
        await msg.reply_photo(photo=photos[0].read_bytes(),
                              caption=caption,
                              reply_markup=kb, parse_mode="HTML")
        return
    from html import escape as _escape
    note = _photo_note(missing, overflow)
    text = _detail_text(order, timeline, items)
    if note:
        text += f"\n\n<i>{_escape(note)}</i>"
    text += f"\n\n<i>{_escape(fresh)}</i>" if fresh else ""
    if is_photo_message(msg):
        await delete_message_quietly(msg)
        await msg.reply_text(text, reply_markup=kb, parse_mode="HTML")
        return
    await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")


async def _edit_order_not_found(query, filter_key: str = "all", page: int = 0) -> None:
    """'Order not found' on the current message — photo-aware
    (v1.1.2 P1-4: error edits used to strip all buttons)."""
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:f:all:0")],
        home_row(),
    ])
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text("سفارش پیدا نشد.", reply_markup=kb)
        return
    await query.edit_message_text("سفارش پیدا نشد.", reply_markup=kb)


async def _maybe_refresh(context) -> None:
    from cache import request_refresh
    client = context.bot_data.get("digikala")
    notifier = context.bot_data.get("notifier")
    if client is not None:
        await request_refresh(client, notifier)


def _filter_chip(filter_key: str, active: str, counts: dict | None) -> InlineKeyboardButton:
    """One filter chip: label + live count. The active chip gets a ✓
    prefix (redundant cue — never colour/style alone, old Bale
    clients ignore style). Tapping the active chip re-renders page 0
    — a real action, never a noop/disabled button (Bale has none)."""
    n = (counts or {}).get(filter_key, 0)
    label = FILTERS[filter_key]["label"]
    text = ("✓ " if filter_key == active else "") + f"{label} • {fa_num(n)}"
    return InlineKeyboardButton(text, callback_data=f"orders:f:{filter_key}:0")


def _list_keyboard(rows: list[dict], page: int, has_next: bool, total_pages: int,
                   filter_key: str = "all", counts: dict | None = None) -> InlineKeyboardMarkup:
    # v1.2.0 filter chips (Design B + button Design B): primary
    # «برای ارسال» full-width on row 1, the rest 2 per row. All five
    # chips always show, including • ۰ — stable layout, and a zero
    # count is information ("nothing to ship").
    kb_rows: list[list[InlineKeyboardButton]] = [
        [_filter_chip("ship", filter_key, counts)],
        [_filter_chip("all", filter_key, counts), _filter_chip("proc", filter_key, counts)],
        [_filter_chip("cancel", filter_key, counts), _filter_chip("return", filter_key, counts)],
    ]
    kb_rows += [[InlineKeyboardButton(f"جزئیات {o['order_id']}", callback_data=f"orders:detail:{o['order_id']}")] for o in rows]
    nav = []
    if page > 0:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"orders:f:{filter_key}:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"orders:f:{filter_key}:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.append(home_row())
    return InlineKeyboardMarkup(kb_rows)


async def _orders_page_text(page: int, filter_key: str = "all") -> tuple[str, list[dict], bool, int, dict]:
    # v1.1.3 (performance): SQL-side pagination — the old code fetched
    # 1000 rows and filtered/sliced in Python on every page click
    # (SCAN + TEMP B-TREE; 15 ms at 10k rows, growing linearly).
    # The header counts come from one SQL aggregate instead.
    # v1.2.0: the same single aggregate also yields the per-filter
    # group counts, and the page query filters by status in SQL.
    filter_key = _valid_filter(filter_key)
    summary = await orders_summary(settings.database_path, "digikala")
    counts = summary["groups"]  # v1.4.2: ITEM counts, like the panel
    total = summary["group_orders"][filter_key]  # pagination counts orders
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = await list_orders(settings.database_path, limit=PAGE_SIZE,
                             offset=page * PAGE_SIZE, source="digikala",
                             statuses=FILTERS[filter_key]["statuses"],
                             order_by_deadline=(filter_key == "ship"))
    has_next = page < total_pages - 1
    fresh = await freshness_line(settings.database_path, "orders")
    if not rows:
        return empty_state("📦", "سفارش‌ها", FILTERS[filter_key]["empty"], fresh), rows, has_next, total_pages, counts
    if filter_key == "all":
        key = (f"سفارش‌های باز: <b>{fa_num(summary['open'])} قلم در "
               f"{fa_num(summary['open_orders'])} سفارش</b>"
               f" — از {fa_num(summary['total'])} سفارش")
        crumb = breadcrumb("home", "سفارش‌ها")
    else:
        key = (f"<b>{fa_num(counts[filter_key])} قلم در {fa_num(total)} سفارش "
               f"{FILTERS[filter_key]['key_noun']}</b>"
               f" — از {fa_num(summary['total'])} سفارش")
        crumb = breadcrumb("home", "سفارش‌ها", FILTERS[filter_key]["crumb"])
    text = card(
        "📦", "سفارش‌ها",
        key=key,
        lines=[_order_line(o, filter_key) for o in rows] + [page_text(page + 1, total_pages)],
        fresh=fresh,
        crumb=crumb,
    )
    return text, rows, has_next, total_pages, counts


async def _send_orders_page(message, page: int, filter_key: str = "all") -> None:
    text, rows, has_next, total_pages, counts = await _orders_page_text(page, filter_key)
    await message.reply_text(text, reply_markup=_list_keyboard(rows, page, has_next, total_pages, filter_key, counts), parse_mode="HTML")


def _detail_keyboard(filter_key: str = "all", page: int = 0,
                     order_id: str | None = None,
                     items: list[dict] | None = None) -> InlineKeyboardMarkup:
    """Detail footer: Back returns to the exact filtered page the user
    came from (v1.2.0), not hard-wired to page 0 of «همه». v1.3.0:
    «🛍 اطلاعات در باسلام» sits in its own row below
    [Back, Refresh] and above [Home]. v1.4.2: a multi-item order
    gets one Basalam button per item (callback carries the item
    index) — each item is a different product."""
    rows = footer_rows(f"orders:f:{_valid_filter(filter_key)}:{max(0, page)}")
    if order_id and items and len(items) > 1:
        for idx, it in enumerate(items):
            label = str(it.get("product_title") or "کالا").strip()
            if len(label) > 38:
                label = label[:37].rstrip() + "…"
            rows.insert(1 + idx, [InlineKeyboardButton(
                f"🛍 باسلام: {label}",
                callback_data=f"orders:basalam:{order_id}:{idx}")])
    elif order_id:
        rows.insert(1, [InlineKeyboardButton(
            "🛍 اطلاعات در باسلام", callback_data=f"orders:basalam:{order_id}")])
    return InlineKeyboardMarkup(rows)


def _basalam_keyboard(order_id: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("▶ بازگشت به سفارش",
                              callback_data=f"orders:detail:{order_id}")],
        [InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
    ])


def _basalam_caption(info: dict, pid: int) -> str:
    """Basalam listing caption: bold title, Toman price (Basalam's
    own display unit), pre-discount price when discounted, stock,
    and the product link. Capped well under the photo-caption limit."""
    title_text = str(info.get("title") or "کالای باسلام").strip()
    if len(title_text) > 500:
        title_text = title_text[:499].rstrip() + "…"
    lines = [f"<b>🛍 {escape(title_text)}</b>", ""]
    price = int(info.get("price_toman") or 0)
    primary = int(info.get("primary_price_toman") or 0)
    if price:
        lines.append(f"• قیمت در باسلام: {fmt_toman(price)}")
    if primary and price and primary > price:
        lines.append(f"• قیمت بدون تخفیف: {fmt_toman(primary)}")
    stock = int(info.get("stock") or 0)
    if info.get("is_available") and stock > 0:
        lines.append(f"• موجودی در باسلام: {fa_num(stock)}")
    else:
        lines.append("• موجودی در باسلام: ناموجود")
    lines.append("")
    lines.append(f"https://basalam.com/p/{int(pid)}")
    caption = "\n".join(lines)
    return caption[:900].rstrip()


async def _send_basalam_info(query, order: dict, context=None) -> None:
    """«🛍 اطلاعات در باسلام» (v1.3.0): photo + title + Basalam price
    for the order's product, as a NEW message. Fresh cache answers
    instantly; stale/missing fetches live after the callback answer.
    Unmapped products are reported plainly — never guessed."""
    order_id = str(order["order_id"])
    kb = _basalam_keyboard(order_id)
    pid = await resolve_basalam_pid(
        settings.database_path, order.get("product_variant_id"),
        order.get("product_title"))
    if not pid:
        # v1.4.0/v1.4.1: an allowed user (owner/Heydar) can match
        # it right here by sending the
        # Basalam link, when the order variant's DKP is known and
        # the catalog row is still unmatched.
        rows = []
        try:
            from handlers.products import is_products_allowed as _products_allowed
            variant = await get_product_cache(
                settings.database_path, str(order.get("product_variant_id") or ""))
            dkp = str((variant or {}).get("dkp") or "").strip()
            catalog = await get_catalog_by_dkp(settings.database_path, dkp) if dkp else None
            if (context is not None and dkp and catalog
                    and not catalog.get("basalam_pid")
                    and _products_allowed(
                        type("U", (), {"callback_query": query,
                                       "effective_chat": getattr(query.message, "chat", None),
                                       "effective_user": query.from_user})(),
                        context)):
                rows.append([InlineKeyboardButton(
                    "🔗 ثبت لینک باسلام",
                    callback_data=f"products:orderlink:{order_id}:{dkp}")])
        except Exception:
            rows = []
        rows.extend(kb.inline_keyboard)
        await query.message.reply_text(
            "معادل این کالا در باسلام پیدا نشد.",
            reply_markup=InlineKeyboardMarkup(rows))
        return
    cached = await get_basalam_cache(settings.database_path, pid)
    photo_path = cached_basalam_image_path(settings.data_dir(), pid)
    if cached and cache_is_fresh(cached) and photo_path is not None:
        info = {**cached, "photo_path": photo_path}
    else:
        await query.message.reply_text("در حال دریافت از باسلام…")
        info = await get_or_fetch_basalam_info(
            settings.database_path, settings.data_dir(), pid)
    if not info:
        await query.message.reply_text(
            "اطلاعات باسلام دریافت نشد؛ کمی بعد دوباره تلاش کن.",
            reply_markup=kb)
        return
    caption = _basalam_caption(info, pid)
    photo_path = info.get("photo_path") or cached_basalam_image_path(
        settings.data_dir(), pid)
    if photo_path is not None:
        try:
            await query.message.reply_photo(
                photo=photo_path.read_bytes(), caption=caption,
                reply_markup=kb, parse_mode="HTML")
            return
        except Exception:
            pass  # photo send failed — text below still answers
    await query.message.reply_text(caption, reply_markup=kb, parse_mode="HTML")


def _view_filter_page(context) -> tuple[str, int]:
    """Filter + page of the list view the user is currently on (for
    the detail Back button). Defaults to «همه» page 0 — e.g. scheduler
    deep links and /order <id> have no list context."""
    view = last_view(context) or {}
    if view.get("kind") == "orders":
        return _valid_filter(view.get("arg")), int(view.get("page") or 0)
    return "all", 0


async def orders_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if args:
        await order_command(update, context)
        return
    await _maybe_refresh(context)
    remember_view(context, "orders", 0, "all")
    await _send_orders_page(update.message, 0, "all")


async def order_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    args = context.args or []
    if not args:
        # v1.1.2 (audit P2-14): no-arg reply now has buttons, not bare text.
        await update.message.reply_text(
            "شناسه سفارش را بفرست: /order <شناسه>\nمثال: /order 393606467",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:f:all:0")],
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
                [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:f:all:0")],
                home_row(),
            ]))
        return
    await _maybe_refresh(context)
    remember_view(context, "order_detail", 0, order_id)
    timeline = await list_status_history(settings.database_path, order_id)
    fresh = await freshness_line(settings.database_path, "orders")
    # v1.2.2: photo + caption when a cached product image exists,
    # else the text detail exactly as before.
    await _reply_order_detail(update.message, stored, timeline, fresh)


async def orders_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data.startswith("orders:f:"):
        parts = data.split(":")
        filter_key = _valid_filter(parts[2] if len(parts) > 2 else None)
        try:
            page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            page = 0
        remember_view(context, "orders", page, filter_key)
        text, rows, has_next, total_pages, counts = await _orders_page_text(page, filter_key)
        await query.edit_message_text(text, reply_markup=_list_keyboard(rows, page, has_next, total_pages, filter_key, counts), parse_mode="HTML")
        return
    if data.startswith("orders:page:"):
        # Legacy callback (old messages, preflight/smoke): same as «همه».
        try:
            page = int(data.rsplit(":", 1)[1])
        except ValueError:
            page = 0
        remember_view(context, "orders", page, "all")
        text, rows, has_next, total_pages, counts = await _orders_page_text(page, "all")
        await query.edit_message_text(text, reply_markup=_list_keyboard(rows, page, has_next, total_pages, "all", counts), parse_mode="HTML")
        return
    if data.startswith("orders:basalam:"):
        parts = data.split(":")
        order_id = parts[2] if len(parts) > 2 else ""
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await _edit_order_not_found(query)
            return
        if len(parts) > 3:  # v1.4.2: per-item Basalam lookup
            try:
                idx = int(parts[3])
            except ValueError:
                idx = -1
            items = await list_order_items(settings.database_path, order_id)
            if 0 <= idx < len(items):
                stored = {**stored,
                          "product_variant_id": items[idx].get("product_variant_id"),
                          "product_title": items[idx].get("product_title")}
        await _send_basalam_info(query, stored, context)
        return
    if data.startswith("orders:detail:"):
        order_id = data.rsplit(":", 1)[1]
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await _edit_order_not_found(query)
            return
        filter_key, page = _view_filter_page(context)
        # arg carries "order_id|filter:page" so refresh-reopen can
        # rebuild the same filter-preserving Back button.
        remember_view(context, "order_detail", 0, f"{order_id}|{filter_key}:{page}")
        timeline = await list_status_history(settings.database_path, order_id)
        fresh = await freshness_line(settings.database_path, "orders")
        # v1.2.2: photo + caption when a cached product image exists
        # (text list → delete + photo; photo → caption edit in place),
        # else the text detail exactly as before.
        await _edit_order_detail(query, stored, timeline, fresh, filter_key, page)
        return
