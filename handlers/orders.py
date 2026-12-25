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

v1.5.1 (Back in one tap): the list renderer is photo-aware — Back
from a single-photo detail deletes the photo and sends the list
(edit_message_text on a photo message is rejected, so the tap
appeared to do nothing), and Back from an album detail deletes
the tracked album messages while the buttons message becomes the
list, so one tap visibly returns instead of leaving the album
above the list. Same version: every order item line also carries
its Digikala product link (DKP joined from products_cache by
variant id; unknown DKP → no link, never guessed).

v1.5.2 (item pagination): many-item orders show 5 items per page
(album + caption + per-item Basalam buttons for that page only),
with item-page navigation; no item/photo/link is dropped to fit.

v1.9.0 (non-manager orders): every non-manager user (Milad and any
new user) sees ONLY the «برای ارسال» list + «📄 دانلود PDF» (same
open-orders PDF), detail for awaiting-shipment orders only, no
Basalam button, no other status filter. Managers unchanged.

v1.9.6 (per-order PDF): order detail carries «📄 PDF این سفارش»
(managers any status; non-managers awaiting-shipment only, same
guard as detail) — a PDF of that single order with every item,
same layout as its page-set in the all-open-orders PDF.

v1.12.0 (procurement-split PDFs): «📄 PDF تأمین‌نشده‌ها» and
«📄 PDF تأمین‌شده‌ها» beside the open-orders PDF (manager +
non-manager, same access); the open-orders PDF itself is split
into unprocured / procured sections.

v1.13.1 (procurement priority): orders home rows are
[⏳ تأمین‌نشده‌ها | 📄 PDF تأمین‌نشده‌ها],
[✅ تأمین‌شده‌ها | 📄 PDF تأمین‌شده‌ها],
[🚚 برای ارسال | 📄 PDF سفارش‌های باز] (manager + non-manager);
«تأمین‌شده‌ها» lists ship-scope orders holding ≥1 procured item.
Every order detail button carries its procurement state
(⏳ تأمین‌نشده / ✅ تأمین‌شده / ◐ ناقص (X از Y)).

v1.16.0 (unprocured list product + purchase price): each order
block in «⏳ تأمین‌نشده‌ها» also lists its unprocured item(s) —
full product name and purchase price in Rial («—» when unmatched,
never guessed), quantity and line total when qty > 1.

Manual order registration (/neworder) was REMOVED in v1.1.0: only real
Digikala orders are shown. Order status is REPORT-ONLY (seller
instruction 2026-12-07): the bot never changes an order's status.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputMediaPhoto, Update
from telegram.ext import ContextTypes

from config import settings
from handlers.access import can_mark_procurement, chat_id_of, platform_of, role_of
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
    set_item_procurement,
    set_order_procurement,
    unprocured_items_by_order,
    orders_summary,
    search_orders_db,
    shipments_for_order,
    list_shipments,
    shipment_status_counts,
)
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, delete_message_quietly, edit_text_or_caption,
    empty_state, footer_rows, home_row, is_photo_message, join_blocks,
    kv, last_view, page_text, remember_view, rich, section, short_label,
    title, truncate_words,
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
    "warehouse_received": "تحویل انبار شده",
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
    "unproc": {
        # v1.11.0: ship-status orders still holding unprocured
        # items — the pending procurement round after new orders
        # arrive on top of already-procured ones.
        "label": "⏳ تأمین‌نشده‌ها",
        "statuses": ("awaiting_shipment", "awaited_drop_off", "delayed_drop_off"),
        "crumb": "تأمین‌نشده‌ها", "key_noun": "با قلم تأمین‌نشده",
        "empty": "همه اقلام سفارش‌های برای ارسال تأمین شده‌اند. 🎉",
    },
    "procdone": {
        # v1.13.1: ship-status orders holding at least one procured
        # item (key is NOT "proc" — that is the پردازش filter).
        "label": "✅ تأمین‌شده‌ها",
        "statuses": ("awaiting_shipment", "awaited_drop_off", "delayed_drop_off"),
        "crumb": "تأمین‌شده‌ها", "key_noun": "با قلم تأمین‌شده",
        "empty": "هنوز قلمی از سفارش‌های برای ارسال تأمین نشده است.",
    },
    "proc": {
        "label": "پردازش",
        "statuses": ("pending", "processing", "processed", "edited",
                     "warehouse_received"),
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
# v1.13.1 importance order (user): تأمین‌نشده‌ها, تأمین‌شده‌ها,
# برای ارسال, then همه, پردازش, مرجوع, لغو (PDFs ride beside the
# first three in _list_keyboard).
FILTER_ORDER = ["unproc", "procdone", "ship", "all", "proc",
                "return", "cancel"]
# Filters a non-manager may open (ship scope + procurement views).
RESTRICTED_FILTERS = ("ship", "unproc", "procdone")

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


SHIP_STATUSES = FILTERS["ship"]["statuses"]


def _restricted(update, context) -> bool:
    return role_of(update, context) != "manager"


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


def _deadline_short(value: str | None) -> str:
    if not value:
        return "—"
    from handlers.format import fmt_jalali
    return fmt_jalali(value)


def _is_digikala(o: dict) -> bool:
    return o.get("source") != "manual" and not str(o.get("order_id") or "").startswith("LOCAL-")


def _unproc_item_lines(items: list[dict], cap: int = 5) -> list[str]:
    """v1.16.0: product name + purchase price lines for the
    unprocured items of one order («تأمین‌نشده‌ها» list). Full
    titles (v1.13.0 readability), purchase price in Rial like the
    order detail/PDF (Basalam info stays Toman — never mixed),
    quantity + line total when qty > 1, «—» when the item has no
    Basalam match (never guessed). At most `cap` items inline
    (Design C); the rest are counted, never silently dropped —
    the order detail pages through every item."""
    lines = []
    multi = len(items) > 1
    for idx, it in enumerate(items[:cap], start=1):
        suffix = f" {fa_num(idx)}" if multi else ""
        lines.append(kv(f"محصول{suffix}",
                        _trim_title(it.get("product_title"), None)))
        qty = int(it.get("quantity") or 1)
        unit = it.get("purchase_price_rial")
        if unit:
            price = fmt_rial(int(unit))
            if qty > 1:
                price += (f" × {fa_num(qty)} عدد = "
                          f"{fmt_rial(int(unit) * qty)}")
        else:
            price = "— (نامشخص)"
            if qty > 1:
                price += f" — {fa_num(qty)} عدد"
        lines.append(kv(f"قیمت خرید{suffix}", price))
    if len(items) > cap:
        lines.append(kv(
            "بقیه اقلام",
            f"{fa_num(len(items) - cap)} قلم تأمین‌نشده دیگر "
            "در جزئیات سفارش"))
    return lines


def _order_line(o: dict, filter_key: str = "all",
                unproc_items: list[dict] | None = None,
                unproc_cap: int = 5) -> str:
    """One BLOCK per order (v1.13.0 readability): bold order id on
    its own line, then label:value lines — amount/items, then the
    view-specific field (procurement + deadline in «برای ارسال»,
    registration date in filtered views, status in «همه»).
    v1.16.0: the «تأمین‌نشده‌ها» block also carries each
    unprocured item's product name + purchase price."""
    lines = [f"<b>📦 سفارش {rich(o['order_id'])}</b>",
             kv("مبلغ", fmt_rial(o.get('amount') or 0))]
    if int(o.get("item_count") or 1) > 1:
        lines.append(kv("اقلام", f"{fa_num(o['item_count'])} قلم"))
    if filter_key in ("ship", "unproc", "procdone"):
        total = int(o.get("proc_total") or o.get("item_count") or 1)
        done = int(o.get("proc_done") or 0)
        badge = ("✅ کامل" if done >= total else
                 "🆕 تازه" if done == 0 else "⏳ ناقص")
        lines.append(kv("تأمین",
                        f"{fa_num(done)} از {fa_num(total)} قلم ({badge})"))
        lines.append(kv("مهلت ارسال",
                        fmt_jalali_short(o['ship_deadline'])
                        if o.get("ship_deadline") else "ثبت نشده"))
        if filter_key == "unproc" and unproc_items:
            lines += _unproc_item_lines(unproc_items, cap=unproc_cap)
    elif filter_key != "all":
        if o.get("created_at"):
            lines.append(kv("ثبت سفارش",
                            fmt_jalali_short(o['created_at'])))
    else:
        lines.append(kv("وضعیت", _status_fa(o.get('status'))))
    return "\n".join(lines)


def _digikala_link(dkp, short: bool = False) -> str:
    """HTML link to the item's Digikala product page (v1.5.1), or
    "" when the DKP is unknown/non-numeric — never fabricated.
    Bale conversion turns <a href> into [text](url) Markdown."""
    num = str(dkp or "").removeprefix("DKP-").strip()
    if not num.isdigit():
        return ""
    label = "🔗" if short else "🔗 دیجی‌کالا"
    return (f'<a href="https://www.digikala.com/product/dkp-{num}/">'
            f"{label}</a>")


def _trim_title(title: str, limit: int | None) -> str:
    title = " ".join(str(title or "—").split())
    if limit and len(title) > limit:
        return truncate_words(title, limit)
    return title


ITEM_PAGE_SIZE = 5  # v1.5.2: items per detail page (Design C cap).


def _item_pagination(items: list[dict], item_page: int = 0):
    """(page_items, clamped_page, total_pages, start_index).

    v1.5.2: a many-item order is paged 5 items at a time so the
    album, caption and Basalam buttons all fit one screen and no
    item is dropped. Out-of-range pages clamp to the last page
    (refresh after items shrink keeps a valid page)."""
    total = len(items or [])
    pages = max(1, (total + ITEM_PAGE_SIZE - 1) // ITEM_PAGE_SIZE)
    page = max(0, min(int(item_page or 0), pages - 1))
    start = page * ITEM_PAGE_SIZE
    return list(items or [])[start:start + ITEM_PAGE_SIZE], page, pages, start


def _procurement_label(item: dict, plain: bool = False) -> str:
    """«⏳ تأمین‌نشده» / «✅ تأمین‌شده (تاریخ، نام)» for one item."""
    if not item.get("procured_at"):
        return "⏳ تأمین‌نشده"
    when = fmt_jalali_short(item["procured_at"])
    who = str(item.get("procured_by_name") or "").strip()
    who_text = who if plain else escape(who)
    return "✅ تأمین‌شده" + (f" ({when}" + (f"، {who_text}" if who else "") + ")")



def _shipment_lines(shipments: list[dict] | None,
                    compact: bool = False) -> list[str]:
    """v1.19.0 «محموله‌ها» section for order detail."""
    if not shipments:
        return []
    type_fa = {"warehouse_delivery": "تحویل به انبار",
               "customer_parcel": "مرسوله مشتری"}
    lines = ["", "<b>📦 محموله‌ها:</b>"]
    for sh in shipments:
        num = sh.get("external_number") or sh.get("shipment_id")
        status = sh.get("status_title") or _status_fa(sh.get("status_key"))
        when = (sh.get("received_at") or sh.get("shipped_at")
                or sh.get("created_at") or "")
        parts = [f"{type_fa.get(sh.get('shipment_type'), 'محموله')} {num}",
                 status]
        if sh.get("warehouse_title"):
            parts.append(str(sh["warehouse_title"]))
        if when and not compact:
            parts.append(fmt_jalali_dt_weekday(when))
        if sh.get("covered_units"):
            parts.append(f"{fa_num(sh['covered_units'])} واحد از این سفارش")
        lines.append("• " + " — ".join(parts))
    return lines


def _detail_text(o: dict, timeline: list[dict], items: list[dict] | None = None,
                 items_total: int | None = None,
                 title_limit: int | None = None,
                 item_page: int = 0, item_pages: int = 1,
                 item_start: int = 0, compact: bool = False,
                 shipments: list[dict] | None = None) -> str:
    # v1.4.2: multi-item order — list every item (title, qty, amount)
    # instead of pretending the order is its first item. Single-item
    # and pre-v1.4.2 rows (no order_items yet) keep the old layout.
    # v1.5.2: `items` is the current page slice; multi-ness comes
    # from items_total so a 1-item last page keeps the item layout.
    total_items = items_total if items_total is not None else len(items or [])
    multi = total_items > 1
    if multi:
        if item_pages > 1:
            header = (f"<b>🧺 اقلام سفارش ({fa_num(total_items)} قلم) — "
                      f"قلم‌های {fa_num(item_start + 1)} تا "
                      f"{fa_num(item_start + len(items or []))}:</b>")
        else:
            header = f"<b>🧺 اقلام سفارش ({fa_num(total_items)} قلم):</b>"
        lines = [kv("وضعیت", _status_fa(o.get("status")))]
        if not compact:
            lines.append(kv("نوع ارسال", o.get("shipping_type") or "—"))
        lines += ["", header]
        blocks = []
        for idx, it in enumerate(items, start=item_start + 1):
            qty = int(it.get("quantity") or 1)
            link = _digikala_link(it.get("dkp"), short=compact)
            if compact:
                # Photo-caption fallback (900-char cap): title line +
                # one meta line; links/procurement never dropped.
                meta = (f"• {fa_num(qty)} عدد — "
                        f"{fmt_rial(it.get('amount') or 0)} — "
                        f"{_procurement_label(it, plain=True)}")
                if link:
                    meta += f" — {link}"
                blocks.append(
                    f"<b>{fa_num(idx)}. "
                    f"{rich(_trim_title(it.get('product_title'), title_limit))}</b>\n"
                    + meta)
                continue
            block = [f"<b>{fa_num(idx)}. "
                     f"{rich(_trim_title(it.get('product_title'), title_limit))}</b>",
                     kv("تعداد و مبلغ",
                        f"{fa_num(qty)} عدد — {fmt_rial(it.get('amount') or 0)}"),
                     kv("تأمین", _procurement_label(it, plain=True))]
            if link:
                block.append(f"• لینک دیجی‌کالا: {link}")
            blocks.append("\n".join(block))
        lines += (blocks if compact else join_blocks(blocks))
        if item_pages > 1:
            lines += [page_text(item_page + 1, item_pages, total_items)]
        if not compact:
            lines.append(kv("تعداد کل اقلام", fa_num(o.get("quantity") or 1)))
    else:
        lines = [
            kv("کالا", _trim_title(o.get("product_title"), title_limit)),
            kv("تعداد", fa_num(o.get("quantity") or 1)),
            kv("قیمت واحد", fmt_rial(o.get("unit_price") or 0)),
            kv("مبلغ کل", fmt_rial(o.get("amount") or 0)),
            kv("وضعیت", _status_fa(o.get("status"))),
            kv("نوع ارسال", o.get("shipping_type") or "—"),
        ]
        if items:
            lines.append(kv("تأمین", _procurement_label(items[0],
                                                        plain=True)))
        single_dkp = (items[0].get("dkp") if items else None) or o.get("dkp")
        link = _digikala_link(single_dkp)
        if link:
            lines.insert(1, f"• لینک دیجی‌کالا: {link}")
    if o.get("created_at") and not compact:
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
            if remaining and not compact:
                lines.append(kv("زمان باقی‌مانده", remaining))
        else:
            lines.append(kv("مهلت ارسال",
                            "ثبت نشده" if compact else
                            "مهلت ارسال در دیجی‌کالا ثبت نشده است"))
    # Closed orders (processed / canceled / returned / rejected) show
    # no deadline lines at all — not applicable, and history rows
    # carry no deadline in the API.
    lines += _shipment_lines(shipments, compact=compact)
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
CAPTION_MAX_CHARS = 899


def _detail_caption(o: dict, timeline: list[dict], fresh: str,
                    items: list[dict] | None = None, note: str = "",
                    items_total: int | None = None,
                    item_page: int = 0, item_pages: int = 1,
                    item_start: int = 0,
                    shipments: list[dict] | None = None) -> str:
    """Order detail as a photo caption under 900 chars.

    v1.5.2: `items` is one page (≤5), so trimming only drops the
    timeline oldest-first and then shortens item TITLES — item
    lines and their Digikala links are never dropped to fit.
    `note` (photo-count line) survives trimming."""
    from html import escape as _escape

    items = list(items or [])
    fresh_suffix = f"\n\n<i>{_escape(fresh)}</i>" if fresh else ""

    def _build(timeline_, title_limit=None, compact=False) -> str:
        text = _detail_text(o, timeline_, items,
                            items_total=items_total if items_total is not None else len(items),
                            title_limit=title_limit,
                            item_page=item_page, item_pages=item_pages,
                            item_start=item_start, compact=compact,
                            shipments=shipments)
        if note:
            text += f"\n\n<i>{_escape(note)}</i>"
        return text + fresh_suffix

    timeline = list(timeline or [])
    caption = _build(timeline)
    while len(caption) > CAPTION_MAX_CHARS and timeline:
        timeline = timeline[1:]
        caption = _build(timeline)
    if len(caption) > CAPTION_MAX_CHARS:
        # v1.13.0: compact item blocks before shortening any title.
        caption = _build(timeline, compact=True)
    if len(caption) > CAPTION_MAX_CHARS:
        for limit in [80, 60, 45, 32, 24, 16, 10]:
            caption = _build(timeline, limit, compact=True)
            if len(caption) <= CAPTION_MAX_CHARS:
                break
    if len(caption) > CAPTION_MAX_CHARS:
        cut = caption[:CAPTION_MAX_CHARS - 1].rsplit("\n", 1)[0]
        caption = (cut if cut else caption[:CAPTION_MAX_CHARS - 1]) + "…"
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


def _detail_photos(order: dict, items: list[dict],
                   items_total: int | None = None) -> tuple[list, int, int]:
    """(cached photo paths in item order, missing count, overflow).

    v1.5.2: `items` is the current page slice (≤5 photos, inside
    the album cap); missing counts this page only. Multi-ness comes
    from items_total so a 1-item last page still resolves that
    item's photo. Single-item orders keep the aggregate row's
    variant photo. Sync file stats only — no downloads on a tap."""
    if (items_total if items_total is not None else len(items or [])) > 1:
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


def _message_id(message) -> int | None:
    mid = getattr(message, "message_id", None)
    return int(mid) if mid is not None else None


def _remember_detail_album(context, order_id, chat_id,
                           message_ids, buttons_message_id) -> None:
    """Track the album + buttons message ids (v1.5.1) so Back can
    delete the album in the same tap that turns the buttons
    message into the list. Best effort: fake/None ids in tests and
    a missing context simply track nothing."""
    if context is None:
        return
    ids = [int(i) for i in (message_ids or []) if i is not None]
    try:
        if ids and buttons_message_id is not None:
            context.user_data["order_detail_album"] = {
                "order_id": str(order_id),
                "chat_id": int(chat_id) if chat_id is not None else None,
                "message_ids": ids,
                "buttons_message_id": int(buttons_message_id),
            }
        else:
            context.user_data.pop("order_detail_album", None)
    except Exception:
        pass


async def _delete_detail_album(context, query) -> None:
    """Delete the tracked album messages when the tapped button
    belongs to that detail's buttons message (v1.5.1)."""
    if context is None:
        return
    try:
        state = context.user_data.get("order_detail_album") or {}
    except Exception:
        return
    if not state:
        return
    current_id = _message_id(getattr(query, "message", None))
    if state.get("buttons_message_id") != current_id:
        return  # an older detail's button — not ours to delete
    try:
        context.user_data.pop("order_detail_album", None)
    except Exception:
        pass
    chat_id = state.get("chat_id")
    if chat_id is None:
        chat = getattr(getattr(query, "message", None), "chat", None)
        chat_id = getattr(chat, "id", None)
    bot = getattr(context, "bot", None)
    if bot is None or chat_id is None:
        return
    for mid in state.get("message_ids") or []:
        if mid == current_id:
            continue
        try:
            await bot.delete_message(chat_id=chat_id, message_id=mid)
        except Exception:
            pass  # already gone / too old — Back still proceeds


async def _send_detail_photos(message, order: dict, timeline: list[dict],
                              fresh: str, items: list[dict], kb,
                              context=None, items_total: int | None = None,
                              item_page: int = 0, item_pages: int = 1,
                              item_start: int = 0,
                              shipments: list[dict] | None = None) -> bool:
    """Send the order detail with EVERY item photo (v1.4.3).

    ≥2 cached photos → album (caption = full detail card on the
    first photo) + a short follow-up text carrying the keyboard
    (media groups cannot carry inline buttons on either platform).
    Exactly 1 → the v1.2.2 single photo + caption + keyboard.
    0 → returns False; the caller sends the text detail.
    An album send failure falls back to sequential photos so the
    user still sees every item."""
    photos, missing, overflow = _detail_photos(order, items, items_total)
    if not photos:
        _remember_detail_album(context, order.get("order_id"), None, [], None)
        return False
    note = _photo_note(missing, overflow)
    caption = _detail_caption(order, timeline, fresh, items, note=note,
                              items_total=items_total, item_page=item_page,
                              item_pages=item_pages, item_start=item_start,
                              shipments=shipments)
    chat_id = getattr(getattr(message, "chat", None), "id", None)
    if len(photos) == 1:
        _remember_detail_album(context, order.get("order_id"), chat_id, [], None)
        await message.reply_photo(photo=photos[0].read_bytes(),
                                  caption=caption,
                                  reply_markup=kb, parse_mode="HTML")
        return True
    media = [InputMediaPhoto(media=photos[0].read_bytes(),
                             caption=caption, parse_mode="HTML")]
    media += [InputMediaPhoto(media=p.read_bytes()) for p in photos[1:]]
    try:
        album_msgs = await message.reply_media_group(media=media)
    except Exception:
        # Album rejected (platform quirk) — sequential photos still
        # show every item; keyboard on the first. Track every photo
        # message so Back deletes them all in one tap (v1.5.1).
        sent_ids = []
        for idx, path in enumerate(photos):
            sent = await message.reply_photo(
                photo=path.read_bytes(),
                caption=caption if idx == 0 else None,
                reply_markup=kb if idx == 0 else None,
                parse_mode="HTML")
            sent_ids.append(_message_id(sent))
        _remember_detail_album(
            context, order.get("order_id"), chat_id,
            sent_ids, sent_ids[0] if sent_ids else None)
        return True
    total = items_total if items_total is not None else (len(items) if items else len(photos))
    if item_pages > 1:
        buttons_text = (
            f"📦 سفارش <code>{escape(str(order['order_id']))}</code> — "
            f"قلم‌های {fa_num(item_start + 1)} تا {fa_num(item_start + len(items))} "
            f"از {fa_num(total)} قلم (صفحه {fa_num(item_page + 1)} از "
            f"{fa_num(item_pages)})، عکس‌های این صفحه در آلبوم بالا 👆")
    else:
        buttons_text = (
            f"📦 سفارش <code>{escape(str(order['order_id']))}</code> — "
            f"{fa_num(total)} قلم، عکس همه قلم‌ها در آلبوم بالا 👆")
    buttons_msg = await message.reply_text(
        buttons_text, reply_markup=kb, parse_mode="HTML")
    if isinstance(album_msgs, (list, tuple)):
        album_ids = [_message_id(m) for m in album_msgs]
    else:
        album_ids = [_message_id(album_msgs)]
    _remember_detail_album(
        context, order.get("order_id"), chat_id,
        album_ids, _message_id(buttons_msg))
    return True


async def _detail_items(order: dict) -> list[dict]:
    """Items for the detail view, each with its DKP (joined in
    list_order_items). Single-item / pre-v1.4.2 orders with no
    item DKP fall back to the aggregate variant's products_cache
    row so the Digikala link still shows (v1.5.1)."""
    items = await list_order_items(settings.database_path, order.get("order_id"))
    if len(items) <= 1 and not (items and items[0].get("dkp")) \
            and not order.get("dkp") and order.get("product_variant_id"):
        try:
            variant = await get_product_cache(
                settings.database_path, str(order["product_variant_id"]))
            if variant and variant.get("dkp"):
                order["dkp"] = variant["dkp"]
        except Exception:
            pass
    return items


async def _reply_order_detail(message, order: dict, timeline: list[dict],
                              fresh: str, filter_key: str = "all", page: int = 0,
                              context=None, item_page: int = 0,
                              restricted: bool = False,
                              can_mark: bool = False) -> None:
    """Send order detail as a NEW message (/order command): this
    item page's photos (album when ≥2 cached) + caption, else text."""
    items = await _detail_items(order)
    _ships = await shipments_for_order(
        settings.database_path, order.get("order_id"))
    page_items, item_page, item_pages, item_start = _item_pagination(items, item_page)
    kb = _detail_keyboard(
        filter_key, page, order.get("order_id"), page_items,
        item_page=item_page, item_pages=item_pages,
        item_start=item_start, restricted=restricted,
        can_mark=can_mark,
        proc_done=sum(1 for i in items if i.get("procured_at")),
        proc_total=len(items))
    if await _send_detail_photos(message, order, timeline, fresh, page_items, kb,
                                 context, items_total=len(items),
                                 item_page=item_page, item_pages=item_pages,
                                 item_start=item_start, shipments=_ships):
        return
    from html import escape as _escape
    _, missing, overflow = _detail_photos(order, page_items, len(items))
    note = _photo_note(missing, overflow)
    text = _detail_text(order, timeline, page_items, items_total=len(items),
                        item_page=item_page, item_pages=item_pages,
                        item_start=item_start, shipments=_ships)
    if note:
        text += f"\n\n<i>{_escape(note)}</i>"
    await message.reply_text(
        text + (f"\n\n<i>{_escape(fresh)}</i>" if fresh else ""),
        reply_markup=kb, parse_mode="HTML")


async def _edit_order_detail(query, order: dict, timeline: list[dict],
                             fresh: str, filter_key: str = "all", page: int = 0,
                             context=None, item_page: int = 0,
                             restricted: bool = False,
                             can_mark: bool = False) -> None:
    """Show order detail on the CURRENT message (callback / refresh
    reopen / item-page nav). An album cannot be edited into an
    existing message, so a multi-photo page always deletes the
    tracked album + current message and sends the new page's album
    + keyboard message (v1.4.3/v1.5.2). Single-photo page keeps
    the v1.2.2 transitions. Returns the clamped item page."""
    items = await _detail_items(order)
    _ships = await shipments_for_order(
        settings.database_path, order.get("order_id"))
    page_items, item_page, item_pages, item_start = _item_pagination(items, item_page)
    kb = _detail_keyboard(
        filter_key, page, order.get("order_id"), page_items,
        item_page=item_page, item_pages=item_pages,
        item_start=item_start, restricted=restricted,
        can_mark=can_mark,
        proc_done=sum(1 for i in items if i.get("procured_at")),
        proc_total=len(items))
    photos, missing, overflow = _detail_photos(order, page_items, len(items))
    msg = query.message
    if len(photos) >= 2:
        await _delete_detail_album(context, query)
        await delete_message_quietly(msg)
        await _send_detail_photos(msg, order, timeline, fresh, page_items, kb,
                                  context, items_total=len(items),
                                  item_page=item_page, item_pages=item_pages,
                                  item_start=item_start, shipments=_ships)
        return item_page
    await _delete_detail_album(context, query)
    _remember_detail_album(context, order.get("order_id"), None, [], None)
    if len(photos) == 1:
        note = _photo_note(missing, overflow)
        caption = _detail_caption(order, timeline, fresh, page_items, note=note,
                                  items_total=len(items), item_page=item_page,
                                  item_pages=item_pages, item_start=item_start,
                                  shipments=_ships)
        if is_photo_message(msg):
            await query.edit_message_caption(
                caption=caption, reply_markup=kb, parse_mode="HTML")
            return item_page
        await delete_message_quietly(msg)
        await msg.reply_photo(photo=photos[0].read_bytes(),
                              caption=caption,
                              reply_markup=kb, parse_mode="HTML")
        return item_page
    from html import escape as _escape
    note = _photo_note(missing, overflow)
    text = _detail_text(order, timeline, page_items, items_total=len(items),
                        item_page=item_page, item_pages=item_pages,
                        item_start=item_start, shipments=_ships)
    if note:
        text += f"\n\n<i>{_escape(note)}</i>"
    text += f"\n\n<i>{_escape(fresh)}</i>" if fresh else ""
    if is_photo_message(msg):
        await delete_message_quietly(msg)
        await msg.reply_text(text, reply_markup=kb, parse_mode="HTML")
        return item_page
    await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    return item_page


async def _edit_order_not_found(query, filter_key: str = "all", page: int = 0,
                                restricted: bool = False,
                                text: str = "سفارش پیدا نشد.") -> None:
    """'Order not found' on the current message — photo-aware
    (v1.1.2 P1-4: error edits used to strip all buttons)."""
    if restricted:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🧾 سفارش‌های برای ارسال",
                                  callback_data="orders:f:ship:0")],
            [InlineKeyboardButton("🏠 منوی اصلی", callback_data="user:home")],
        ])
    else:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📦 فهرست سفارش‌ها", callback_data="orders:f:ship:0")],
            home_row(),
        ])
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text(text, reply_markup=kb)
        return
    await query.edit_message_text(text, reply_markup=kb)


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
    if isinstance(n, (tuple, list)):  # (items, orders) — panel-style
        count = f"{fa_num(n[0])} قلم / {fa_num(n[1])} سفارش"
    else:
        count = fa_num(n)
    text = ("✓ " if filter_key == active else "") + f"{label} • {count}"
    return InlineKeyboardButton(text, callback_data=f"orders:f:{filter_key}:0")


def _procurement_state_label(o: dict) -> str:
    """Whole-order procurement state for list buttons (v1.13.1):
    «⏳ تأمین‌نشده» (none), «✅ تأمین‌شده» (all) or
    «◐ ناقص (X از Y)» (mixed). Rows without item rows fall back
    to item_count, all unprocured (same as list_orders)."""
    total = int(o.get("proc_total") or o.get("item_count") or 1)
    done = int(o.get("proc_done") or 0)
    if done >= total:
        return "✅ تأمین‌شده"
    if done == 0:
        return "⏳ تأمین‌نشده"
    return f"◐ ناقص ({fa_num(done)} از {fa_num(total)})"


def _detail_button(o: dict) -> InlineKeyboardButton:
    """Order detail button carrying the procurement state beside
    the order number (v1.13.1, user: «کنار دکمه جزئیات (شماره
    سفارش) هم ذکر بشه که تامین نشده است یا شده»)."""
    return InlineKeyboardButton(
        f"جزئیات {o['order_id']} — {_procurement_state_label(o)}",
        callback_data=f"orders:detail:{o['order_id']}")


def _list_keyboard(rows: list[dict], page: int, has_next: bool, total_pages: int,
                   filter_key: str = "all", counts: dict | None = None,
                   restricted: bool = False) -> InlineKeyboardMarkup:
    # v1.13.1 importance order (user): procurement first —
    # [⏳ تأمین‌نشده‌ها | 📄 PDF تأمین‌نشده‌ها],
    # [✅ تأمین‌شده‌ها | 📄 PDF تأمین‌شده‌ها],
    # [🚚 برای ارسال | 📄 PDF سفارش‌های باز]; managers then get
    # [همه | پردازش] and [مرجوع‌شده | لغوشده].
    kb_rows: list[list[InlineKeyboardButton]] = [
        [_filter_chip("unproc", filter_key, counts),
         InlineKeyboardButton(
             "📄 PDF تأمین‌نشده‌ها", callback_data="orders:pdf:unproc")],
        [_filter_chip("procdone", filter_key, counts),
         InlineKeyboardButton(
             "📄 PDF تأمین‌شده‌ها", callback_data="orders:pdf:proc")],
        [_filter_chip("ship", filter_key, counts),
         InlineKeyboardButton(
             "📄 PDF سفارش‌های باز", callback_data="orders:pdf")],
        [InlineKeyboardButton(
            "📦 محموله‌ها", callback_data="orders:shipments:0")],
    ]
    if restricted:
        # v1.9.0 non-manager list: ship scope + procurement views
        # + PDFs only — no other status chips.
        kb_rows += [[_detail_button(o)] for o in rows]
        nav = []
        if page > 0:
            nav.append(InlineKeyboardButton(
                "قبلی ▶", callback_data=f"orders:f:{filter_key}:{page - 1}"))
        if has_next:
            nav.append(InlineKeyboardButton(
                "◀ بعدی", callback_data=f"orders:f:{filter_key}:{page + 1}"))
        if nav:
            kb_rows.append(nav)
        kb_rows.append([InlineKeyboardButton(
            "🏠 منوی اصلی", callback_data="user:home")])
        return InlineKeyboardMarkup(kb_rows)
    # Manager rows 4–5; all chips always show, incl. zero counts.
    kb_rows += [
        [_filter_chip("all", filter_key, counts), _filter_chip("proc", filter_key, counts)],
        [_filter_chip("return", filter_key, counts), _filter_chip("cancel", filter_key, counts)],
    ]
    kb_rows += [[_detail_button(o)] for o in rows]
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


async def _orders_page_text(page: int, filter_key: str = "all",
                            restricted: bool = False) -> tuple[str, list[dict], bool, int, dict]:
    # v1.1.3 (performance): SQL-side pagination — the old code fetched
    # 1000 rows and filtered/sliced in Python on every page click
    # (SCAN + TEMP B-TREE; 15 ms at 10k rows, growing linearly).
    # The header counts come from one SQL aggregate instead.
    # v1.2.0: the same single aggregate also yields the per-filter
    # group counts, and the page query filters by status in SQL.
    if restricted:
        filter_key = filter_key if filter_key in RESTRICTED_FILTERS else "ship"
    else:
        filter_key = _valid_filter(filter_key)
    summary = await orders_summary(settings.database_path, "digikala")
    # v1.10.2: chips carry items + orders, like the panel counts.
    counts = {k: (summary["groups"].get(k, 0),
                  summary["group_orders"].get(k, 0))
              for k in FILTERS}
    total = summary["group_orders"][filter_key]  # pagination counts orders
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = await list_orders(settings.database_path, limit=PAGE_SIZE,
                             offset=page * PAGE_SIZE, source="digikala",
                             statuses=FILTERS[filter_key]["statuses"],
                             unprocured_only=(filter_key == "unproc"),
                             procured_only=(filter_key == "procdone"))
    has_next = page < total_pages - 1
    # v1.16.0: unprocured items (name + purchase price) for this
    # page's orders only — one grouped query, list stays ≤500ms.
    unproc_items = {}
    if filter_key == "unproc" and rows:
        unproc_items = await unprocured_items_by_order(
            settings.database_path, [o["order_id"] for o in rows])
    fresh = await freshness_line(settings.database_path, "orders")
    if not rows:
        return empty_state("📦", "سفارش‌ها", FILTERS[filter_key]["empty"], fresh), rows, has_next, total_pages, counts
    if restricted and filter_key == "ship":
        key = (f"<b>{fa_num(counts['ship'][0])} قلم در {fa_num(total)} سفارش "
               "برای ارسال</b>")
        crumb = breadcrumb("home", "سفارش‌ها", "برای ارسال")
    elif restricted:
        _word = "تأمین‌شده" if filter_key == "procdone" else "تأمین‌نشده"
        key = (f"<b>{fa_num(counts[filter_key][0])} قلم {_word} در "
               f"{fa_num(total)} سفارش</b>")
        crumb = breadcrumb("home", "سفارش‌ها",
                           FILTERS[filter_key]["crumb"])
    elif filter_key == "all":
        key = (f"سفارش‌های باز: <b>{fa_num(summary['open'])} قلم در "
               f"{fa_num(summary['open_orders'])} سفارش</b>"
               f" — از {fa_num(summary['total'])} سفارش")
        crumb = breadcrumb("home", "سفارش‌ها")
    else:
        key = (f"<b>{fa_num(counts[filter_key][0])} قلم در {fa_num(total)} سفارش "
               f"{FILTERS[filter_key]['key_noun']}</b>"
               f" — از {fa_num(summary['total'])} سفارش")
        crumb = breadcrumb("home", "سفارش‌ها", FILTERS[filter_key]["crumb"])
    # v1.16.0: with item name+price lines a page of many-item
    # orders could exceed the 4096-char message cap (Telegram;
    # Bale assumed same) — shrink the per-order item cap until
    # the page fits; every order keeps ≥1 named item + remainder
    # count, nothing is silently dropped.
    text = ""
    for cap in (5, 3, 2, 1):
        text = card(
            "🧾" if restricted else "📦", "سفارش‌ها",
            key=key,
            lines=join_blocks([
                _order_line(o, filter_key,
                            unproc_items.get(str(o["order_id"])),
                            unproc_cap=cap)
                for o in rows])
            + ["", page_text(page + 1, total_pages, total)],
            fresh=fresh,
            crumb=crumb,
        )
        if len(text) <= 3900:
            break
    return text, rows, has_next, total_pages, counts


async def _send_orders_page(message, page: int, filter_key: str = "all",
                            restricted: bool = False) -> None:
    text, rows, has_next, total_pages, counts = await _orders_page_text(
        page, filter_key, restricted=restricted)
    await message.reply_text(
        text, reply_markup=_list_keyboard(
            rows, page, has_next, total_pages, filter_key, counts,
            restricted=restricted), parse_mode="HTML")


async def _show_orders_list(query, page: int, filter_key: str = "all",
                            context=None, restricted: bool = False) -> None:
    """Render the list on the tapped message — photo-aware (v1.5.1).

    Back from a single-photo detail: the photo message cannot be
    edited into text (Telegram rejects it; the tap looked dead and
    users tapped twice), so delete it and send the list. Back from
    an album detail: delete the tracked album messages first, then
    the buttons message becomes the list — one tap, visibly back.
    Text list/filter taps edit in place as before."""
    text, rows, has_next, total_pages, counts = await _orders_page_text(
        page, filter_key, restricted=restricted)
    kb = _list_keyboard(rows, page, has_next, total_pages, filter_key,
                        counts, restricted=restricted)
    await _delete_detail_album(context, query)
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
        return
    await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")


def _detail_keyboard(filter_key: str = "all", page: int = 0,
                     order_id: str | None = None,
                     items: list[dict] | None = None,
                     item_page: int = 0, item_pages: int = 1,
                     item_start: int = 0,
                     restricted: bool = False,
                     can_mark: bool = False,
                     proc_done: int = 0,
                     proc_total: int = 0) -> InlineKeyboardMarkup:
    """Detail footer: Back returns to the exact filtered page the user
    came from (v1.2.0). «🛍 اطلاعات در باسلام» below [Back, Refresh],
    above [Home] (v1.3.0); a multi-item order gets one Basalam
    button per item ON THE CURRENT PAGE with its global index
    (v1.4.2/v1.5.2). Item-page nav (RTL arrows, v1.1.2 convention:
    قبلی ▶ / ◀ بعدی) shows only when the order has >1 item page,
    each direction hidden at its end."""
    if restricted:
        # v1.9.0: back to the «برای ارسال» page + user home; the
        # Basalam buttons below are skipped entirely.
        _back_filter = filter_key if filter_key in RESTRICTED_FILTERS else "ship"
        rows = [[InlineKeyboardButton(
                    "▶ بازگشت", callback_data=f"orders:f:{_back_filter}:{max(0, page)}")],
                [InlineKeyboardButton(
                    "🏠 منوی اصلی", callback_data="user:home")]]
    else:
        rows = footer_rows(f"orders:f:{_valid_filter(filter_key)}:{max(0, page)}")
    insert_at = 1
    if order_id:
        # v1.9.6: per-order PDF, right below [Back, Refresh] —
        # managers and non-managers alike (the callback re-checks
        # the awaiting-shipment guard for non-managers).
        rows.insert(insert_at, [InlineKeyboardButton(
            "📄 PDF این سفارش",
            callback_data=f"orders:orderpdf:{order_id}")])
        insert_at += 1
    if order_id and can_mark:
        # v1.11.0: whole-order procure is the PRIMARY action
        # (user: «بشه کل سفارش رو هم با یه دکمه تأمین کرد»), then
        # per-item toggles for this page.
        if proc_total and proc_done >= proc_total:
            rows.insert(insert_at, [InlineKeyboardButton(
                "↩️ برگرداندن تأمین کل سفارش",
                callback_data=f"orders:procall:{order_id}:0")])
        else:
            rows.insert(insert_at, [InlineKeyboardButton(
                "✅ کل سفارش تأمین شد",
                callback_data=f"orders:procall:{order_id}:1")])
        insert_at += 1
        for idx, it in enumerate(items or []):
            label = short_label(it.get("product_title") or "کالا", 34)
            if it.get("procured_at"):
                text = f"↩️ تأمین نشده: {label}"
            else:
                text = f"✅ تأمین شد: {label}"
            rows.insert(insert_at + idx, [InlineKeyboardButton(
                text,
                callback_data=f"orders:proc:{order_id}:{item_start + idx}")])
        insert_at += len(items or [])
    if order_id and item_pages > 1:
        nav = []
        if item_page > 0:
            nav.append(InlineKeyboardButton(
                "قلم‌های قبلی ▶",
                callback_data=f"orders:items:{order_id}:{item_page - 1}"))
        if item_page < item_pages - 1:
            nav.append(InlineKeyboardButton(
                "◀ قلم‌های بعدی",
                callback_data=f"orders:items:{order_id}:{item_page + 1}"))
        if nav:
            rows.insert(insert_at, nav)
            insert_at += 1
    if restricted:
        pass  # no «🛍 اطلاعات در باسلام» for non-managers
    elif order_id and items and (len(items) > 1 or item_pages > 1):
        for idx, it in enumerate(items):
            label = short_label(it.get("product_title") or "کالا", 38)
            rows.insert(insert_at + idx, [InlineKeyboardButton(
                f"🛍 باسلام: {label}",
                callback_data=f"orders:basalam:{order_id}:{item_start + idx}")])
    elif order_id:
        rows.insert(insert_at, [InlineKeyboardButton(
            "🛍 اطلاعات در باسلام", callback_data=f"orders:basalam:{order_id}")])
    return InlineKeyboardMarkup(rows)


def _basalam_keyboard(order_id: str, item_page: int = 0) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("▶ بازگشت به سفارش",
                              callback_data=f"orders:detail:{order_id}:{max(0, item_page)}")],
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


async def _send_basalam_info(query, order: dict, context=None,
                             item_page: int = 0) -> None:
    """«🛍 اطلاعات در باسلام» (v1.3.0): photo + title + Basalam price
    for the order's product, as a NEW message. Fresh cache answers
    instantly; stale/missing fetches live after the callback answer.
    Unmapped products are reported plainly — never guessed."""
    order_id = str(order["order_id"])
    kb = _basalam_keyboard(order_id, item_page)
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
    restricted = _restricted(update, context)
    if not restricted:
        await _maybe_refresh(context)
    # v1.10.2: everyone lands on «برای ارسال»; v1.13.1 put the
    # procurement buttons above it in the keyboard.
    remember_view(context, "orders", 0, "ship")
    await _send_orders_page(update.message, 0, "ship",
                            restricted=restricted)


async def order_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    restricted = _restricted(update, context)
    args = context.args or []
    if not args:
        # v1.1.2 (audit P2-14): no-arg reply now has buttons, not bare text.
        await update.message.reply_text(
            "شناسه سفارش را بفرست: /order <شناسه>\nمثال: /order 393606467",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "🧾 سفارش‌های برای ارسال" if restricted else "📦 فهرست سفارش‌ها",
                    callback_data="orders:f:ship:0")],
                [InlineKeyboardButton("🏠 منوی اصلی", callback_data="user:home")]
                if restricted else home_row(),
            ]))
        return
    order_id = str(args[0]).strip()
    stored = await get_order(settings.database_path, order_id)
    if not stored or not _is_digikala(stored):
        hits = [h for h in await search_orders_db(settings.database_path, order_id) if _is_digikala(h)]
        stored = hits[0] if hits else None
    if not stored or (restricted and stored.get("status") not in SHIP_STATUSES):
        # v1.9.0: a non-manager only ever sees awaiting-shipment
        # orders; anything else is politely not available.
        await update.message.reply_text(
            (f"سفارش {order_id} در فهرست «برای ارسال» نیست."
             if stored and restricted else
             f"سفارش {order_id} پیدا نشد.\nفهرست سفارش‌ها: /orders"),
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton(
                    "🧾 سفارش‌های برای ارسال" if restricted else "📦 فهرست سفارش‌ها",
                    callback_data="orders:f:ship:0")],
                [InlineKeyboardButton("🏠 منوی اصلی", callback_data="user:home")]
                if restricted else home_row(),
            ]))
        return
    if not restricted:
        await _maybe_refresh(context)
    remember_view(context, "order_detail", 0, order_id)
    timeline = await list_status_history(settings.database_path, order_id)
    fresh = await freshness_line(settings.database_path, "orders")
    # v1.2.2: photo + caption when a cached product image exists,
    # else the text detail exactly as before.
    await _reply_order_detail(update.message, stored, timeline, fresh,
                              filter_key="ship" if restricted else "all",
                              context=context, restricted=restricted,
                              can_mark=can_mark_procurement(update, context))


async def _fill_missing_purchase_prices(orders: list[dict]) -> None:
    """v1.9.4: items still NULL after update_purchase_prices
    (mapping known but Basalam price not cached) resolve+fetch
    bounded, compute 70% Basalam undiscounted and STORE in place
    + DB. Callers run update_purchase_prices BEFORE listing, so
    listed items already carry cached values."""
    import asyncio

    from reports import purchase_price_rial

    _missing = {}
    for _o in orders:
        for _i in _o.get("items") or []:
            if not _i.get("purchase_price_rial"):
                _key = (str(_i.get("product_variant_id") or ""),
                        str(_i.get("product_title") or ""))
                _missing.setdefault(_key, []).append(_i)
    if _missing:
        from dbconn import connect as _db_connect
        _sem = asyncio.Semaphore(5)

        async def _fill(_key, _items):
            async with _sem:
                _pid = await resolve_basalam_pid(
                    settings.database_path, _key[0] or None,
                    _key[1] or None)
                if not _pid:
                    return
                _info = await get_or_fetch_basalam_info(
                    settings.database_path, settings.data_dir(), _pid)
                _price = purchase_price_rial(
                    (_info or {}).get("primary_price_toman"))
                if not _price:
                    return
                for _i in _items:
                    _i["purchase_price_rial"] = _price
                async with _db_connect(
                        settings.database_path) as _db:
                    await _db.execute(
                        "UPDATE order_items SET purchase_price_rial=?"
                        " WHERE product_variant_id=?",
                        (_price, _key[0]))
                    await _db.execute(
                        "UPDATE products_cache SET purchase_price_rial=?"
                        " WHERE product_id=?", (_price, _key[0]))
                    await _db.commit()

        await asyncio.gather(
            *(_fill(k, v) for k, v in _missing.items()),
            return_exceptions=True)


async def _send_open_orders_pdf(update, context, query,
                                procurement: bool | None = None) -> None:
    """v1.7.0: PDF of ALL open orders to whoever tapped (v1.9.0:
    managers and non-managers alike), split into unprocured /
    procured sections since v1.12.0. procurement=True/False
    sends only that state's items («📄 PDF تأمین‌شده‌ها» /
    «📄 PDF تأمین‌نشده‌ها», same access). The tap was already
    acked; generation runs in a thread so the handler path stays
    under the 500 ms KPI. Nothing to show -> clear message, no
    empty file."""
    import asyncio
    import io
    from datetime import datetime

    from telegram import InputFile

    from db import list_open_orders_with_items, update_purchase_prices
    from reports import build_open_orders_pdf, build_procurement_pdf
    from utils import TEHRAN_TZ

    await update_purchase_prices(settings.database_path)
    orders = await list_open_orders_with_items(
        settings.database_path, OPEN_STATUSES)
    if not orders:
        await query.message.reply_text("سفارش بازی نیست.")
        return
    if procurement is not None:
        has = any(bool(i.get("procured_at")) is procurement
                  for o in orders for i in o.get("items") or [])
        if not has:
            label = "تأمین‌شده" if procurement else "تأمین‌نشده"
            await query.message.reply_text(
                f"قلم {label}‌ای در سفارش‌های باز نیست.")
            return
    await _fill_missing_purchase_prices(orders)
    now = datetime.now(TEHRAN_TZ)
    if procurement is None:
        pdf, stats = await asyncio.to_thread(
            build_open_orders_pdf, orders, now, settings.data_dir())
        filename = f"open-orders-{now:%Y%m%d-%H%M}.pdf"
        caption = (
            f"📄 گزارش سفارش‌های باز (فهرست تأمین‌شده و نشده) — "
            f"{fa_num(stats['items'])} قلم در "
            f"{fa_num(stats['orders'])} سفارش — "
            f"تأمین‌نشده: {fa_num(stats['unprocured_items'])} قلم — "
            f"تأمین‌شده: {fa_num(stats['procured_items'])} قلم — "
            f"جمع فروش: {fmt_rial(stats['grand_total'])} — "
            f"جمع خرید: {fmt_rial(stats['grand_purchase_total'])}")
    else:
        pdf, stats = await asyncio.to_thread(
            build_procurement_pdf, orders, procurement, now,
            settings.data_dir())
        label = "تأمین‌شده" if procurement else "تأمین‌نشده"
        kind = "procured" if procurement else "unprocured"
        filename = f"{kind}-orders-{now:%Y%m%d-%H%M}.pdf"
        caption = (
            f"📄 گزارش سفارش‌های {label} — "
            f"{fa_num(stats['items'])} قلم {label} در "
            f"{fa_num(stats['orders'])} سفارش — "
            f"جمع فروش: {fmt_rial(stats['grand_total'])} — "
            f"جمع خرید: {fmt_rial(stats['grand_purchase_total'])}")
    await query.message.reply_document(
        document=InputFile(io.BytesIO(pdf), filename=filename),
        caption=caption, parse_mode="HTML")


async def _send_order_pdf(update, context, query, order_id: str,
                          restricted: bool = False) -> None:
    """v1.9.6: PDF of ONE order with EVERY item («📄 PDF این سفارش»
    in order detail). Managers: any status. Non-managers: the
    same awaiting-shipment guard as the detail view — a forged
    callback for another status gets no file. Tap already acked;
    generation in a thread (500 ms KPI)."""
    import asyncio
    import io
    from datetime import datetime

    from telegram import InputFile

    from db import update_purchase_prices
    from reports import build_order_pdf
    from utils import TEHRAN_TZ

    stored = await get_order(settings.database_path, order_id)
    if not stored or not _is_digikala(stored):
        await query.message.reply_text("سفارش پیدا نشد.")
        return
    if restricted and stored.get("status") not in SHIP_STATUSES:
        await query.message.reply_text(
            "این سفارش دیگر در فهرست «برای ارسال» نیست.")
        return
    await update_purchase_prices(settings.database_path)
    items = await list_order_items(settings.database_path, order_id)
    if not items:
        # Pre-v1.4.2 aggregate row as the single item — never dropped
        # (same fallback as list_open_orders_with_items).
        items = [{
            "order_item_id": stored.get("order_item_id"),
            "product_title": stored.get("product_title"),
            "product_variant_id": stored.get("product_variant_id"),
            "quantity": stored.get("quantity") or 1,
            "unit_price": stored.get("unit_price") or 0,
            "amount": stored.get("amount") or 0,
            "dkp": stored.get("dkp"),
            "procured_at": None,
        }]
        from db import procurement_item_key as _pkey
        from dbconn import connect as _db_connect
        async with _db_connect(settings.database_path) as _db:
            async with _db.execute(
                    "SELECT procured_at FROM order_item_procurement"
                    " WHERE order_id=? AND item_key=?",
                    (order_id, _pkey(items[0]))) as _cur:
                _row = await _cur.fetchone()
        if _row:
            items[0]["procured_at"] = _row[0]
    order = {**stored, "items": items}
    await _fill_missing_purchase_prices([order])
    now = datetime.now(TEHRAN_TZ)
    pdf, stats = await asyncio.to_thread(
        build_order_pdf, order, now, settings.data_dir())
    filename = f"order-{order_id}-{now:%Y%m%d-%H%M}.pdf"
    caption = (f"📄 سفارش {order_id} — {fa_num(stats['items'])} قلم — "
               f"جمع فروش: {fmt_rial(stats['grand_total'])} — "
               f"جمع خرید: {fmt_rial(stats['grand_purchase_total'])}")
    await query.message.reply_document(
        document=InputFile(io.BytesIO(pdf), filename=filename),
        caption=caption, parse_mode="HTML")



def _shipment_filter_rows(counts: dict, current: str | None) -> list:
    """v1.22.0 status filter buttons: همه + full Digikala status
    set (zero-count included) with live counts, 2 per row."""
    from shipments import SHIPMENT_STATUS_FILTERS
    total = sum(counts.values())
    btns = [InlineKeyboardButton(
        ("✅ " if not current else "") + f"همه ({fa_num(total)})",
        callback_data="orders:shipments:all:0")]
    for key, label, _type in SHIPMENT_STATUS_FILTERS:
        btns.append(InlineKeyboardButton(
            ("✅ " if current == key else "")
            + f"{label} ({fa_num(counts.get(key, 0))})",
            callback_data=f"orders:shipments:{key}:0"))
    return [btns[i:i + 2] for i in range(0, len(btns), 2)]


async def _show_shipments_list(query, page: int = 0, context=None,
                               restricted: bool = False,
                               status: str | None = None) -> None:
    """Shipments list (managers + Milad), v1.22.0 status filter."""
    from shipments import SHIPMENT_STATUS_FILTERS
    valid = {k for k, _l, _t in SHIPMENT_STATUS_FILTERS}
    if status not in valid:
        status = None
    page = max(0, page)
    rows, total = await list_shipments(
        settings.database_path, limit=PAGE_SIZE,
        offset=page * PAGE_SIZE, status=status)
    total_pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    if page >= total_pages:
        page = total_pages - 1
        rows, total = await list_shipments(
            settings.database_path, limit=PAGE_SIZE,
            offset=page * PAGE_SIZE, status=status)
    counts = await shipment_status_counts(settings.database_path)
    type_fa = {"warehouse_delivery": "تحویل به انبار",
               "customer_parcel": "مرسوله مشتری"}
    blocks = []
    for sh in rows:
        num = sh.get("external_number") or sh.get("shipment_id")
        status = sh.get("status_title") or _status_fa(sh.get("status_key"))
        when = (sh.get("received_at") or sh.get("shipped_at")
                or sh.get("created_at") or "")
        lines = [f"<b>📦 {type_fa.get(sh.get('shipment_type'), 'محموله')} "
                 f"{escape(str(num))}</b>",
                 kv("وضعیت", status)]
        if sh.get("warehouse_title"):
            lines.append(kv("انبار", sh["warehouse_title"]))
        if when:
            lines.append(kv("زمان", fmt_jalali_dt_weekday(when)))
        lines.append(kv("پوشش", f"{fa_num(sh.get('covered_units') or 0)} واحد"
                        + (f" از {fa_num(sh['order_count'])} سفارش"
                           if sh.get("order_count") else "")))
        if sh.get("order_id"):
            lines.append(kv("سفارش", str(sh["order_id"])))
        blocks.append("\n".join(lines))
    fresh = await freshness_line(settings.database_path, "shipments")
    text = card("📦", "محموله‌ها",
                key=f"مجموع <b>{fa_num(total)}</b> محموله",
                lines=(join_blocks(blocks) if blocks
                       else ["محموله‌ای با این وضعیت نیست."])
                + ["", page_text(page + 1, total_pages, total)],
                fresh=fresh, crumb=breadcrumb("home", "سفارش‌ها", "محموله‌ها"))
    kb_rows = _shipment_filter_rows(counts, status)
    _flt = status or "all"
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶",
            callback_data=f"orders:shipments:{_flt}:{page - 1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton(
            "◀ بعدی",
            callback_data=f"orders:shipments:{_flt}:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.append([InlineKeyboardButton(
        "🧾 سفارش‌ها", callback_data="orders:f:ship:0")])
    if restricted:
        kb_rows.append([InlineKeyboardButton(
            "🏠 منوی اصلی", callback_data="user:home")])
    else:
        kb_rows.append(home_row())
    kb = InlineKeyboardMarkup(kb_rows)
    await _delete_detail_album(context, query)
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text(text, reply_markup=kb,
                                       parse_mode="HTML")
        return
    await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")


async def orders_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    restricted = _restricted(update, context)
    if data.startswith("orders:shipments:"):
        _parts = data.split(":")
        _sstatus = None
        try:
            _spage = int(_parts[-1])
        except ValueError:
            _spage = 0
        if len(_parts) >= 4 and _parts[2] != "all":
            _sstatus = _parts[2]
        await _show_shipments_list(query, _spage, context,
                                   restricted=restricted,
                                   status=_sstatus)
        return
    if data == "orders:pdf":
        await _send_open_orders_pdf(update, context, query)
        return
    if data in ("orders:pdf:unproc", "orders:pdf:proc"):
        await _send_open_orders_pdf(
            update, context, query,
            procurement=(data == "orders:pdf:proc"))
        return
    if data.startswith("orders:orderpdf:"):
        order_id = data.split(":", 2)[2] if len(data.split(":", 2)) > 2 else ""
        await _send_order_pdf(update, context, query, order_id,
                              restricted=restricted)
        return
    if data.startswith("orders:f:"):
        parts = data.split(":")
        filter_key = _valid_filter(parts[2] if len(parts) > 2 else None)
        try:
            page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            page = 0
        if restricted and filter_key not in RESTRICTED_FILTERS:
            filter_key = "ship"  # v1.9.0: ship scope only (+unproc v1.11.0)
        remember_view(context, "orders", page, filter_key)
        await _show_orders_list(query, page, filter_key, context,
                                restricted=restricted)
        return
    if data.startswith("orders:page:"):
        # Legacy callback (old messages, preflight/smoke): same as «همه».
        try:
            page = int(data.rsplit(":", 1)[1])
        except ValueError:
            page = 0
        remember_view(context, "orders", page,
                      "ship" if restricted else "all")
        await _show_orders_list(query, page,
                                "ship" if restricted else "all", context,
                                restricted=restricted)
        return
    if data.startswith("orders:basalam:"):
        if restricted:
            await query.message.reply_text(
                "اطلاعات باسلام برای شما فعال نیست.")
            return
        parts = data.split(":")
        order_id = parts[2] if len(parts) > 2 else ""
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await _edit_order_not_found(query)
            return
        item_page = 0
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
                item_page = idx // ITEM_PAGE_SIZE  # back to same item page
        await _send_basalam_info(query, stored, context, item_page=item_page)
        return
    if data.startswith("orders:proc:") or data.startswith("orders:procall:"):
        # v1.11.0 per-item / whole-order procurement marking.
        # Managers + Milad only; other non-managers see status.
        if not can_mark_procurement(update, context):
            await query.message.reply_text(
                "علامت‌زدن تأمین برای شما فعال نیست.")
            return
        parts = data.split(":")
        order_id = parts[2] if len(parts) > 2 else ""
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await _edit_order_not_found(query, restricted=restricted)
            return
        if restricted and stored.get("status") not in SHIP_STATUSES:
            await _edit_order_not_found(
                query, restricted=True,
                text="این سفارش دیگر در فهرست «برای ارسال» نیست.")
            return
        user = getattr(update, "effective_user", None)
        name = (getattr(user, "first_name", None)
                or getattr(user, "username", None) or "")
        platform = platform_of(context)
        chat_id = chat_id_of(update)
        item_page = 0
        if data.startswith("orders:procall:"):
            procured = len(parts) > 3 and parts[3] == "1"
            await set_order_procurement(
                settings.database_path, order_id, procured,
                platform, chat_id, name)
            try:
                from eventlog import log_event as _le
                _le("order", "supply_marked", actor=platform,
                    entity=str(order_id),
                    outcome="supplied" if procured else "unsupplied",
                    bot_db=settings.database_path)
            except Exception:
                pass
        else:
            try:
                idx = int(parts[3]) if len(parts) > 3 else -1
            except ValueError:
                idx = -1
            items = await list_order_items(
                settings.database_path, order_id)
            if not items:
                items = [{
                    "order_item_id": stored.get("order_item_id"),
                    "product_variant_id":
                        stored.get("product_variant_id"),
                    "product_title": stored.get("product_title"),
                    "procured_at": None}]
                # aggregate fallback: read current mark
                from db import procurement_item_key as _pkey
                from dbconn import connect as _db_connect
                async with _db_connect(
                        settings.database_path) as _db:
                    async with _db.execute(
                            "SELECT procured_at FROM"
                            " order_item_procurement WHERE order_id=?"
                            " AND item_key=?",
                            (order_id, _pkey(items[0]))) as _cur:
                        _row = await _cur.fetchone()
                if _row:
                    items[0]["procured_at"] = _row[0]
            if not (0 <= idx < len(items)):
                await query.message.reply_text("قلم پیدا نشد.")
                return
            item = items[idx]
            item_page = idx // ITEM_PAGE_SIZE
            await set_item_procurement(
                settings.database_path, order_id, item,
                not bool(item.get("procured_at")),
                platform, chat_id, name)
        # Re-render detail on same item page, back context kept.
        view = last_view(context) or {}
        filter_key, page = _view_filter_page(context)
        if view.get("kind") == "order_detail" and "|" in str(view.get("arg") or ""):
            _oid, _, _back = str(view["arg"]).partition("|")
            if _oid == order_id:
                filter_key, _, _bp = (_back or "all:0").partition(":")
                filter_key = _valid_filter(filter_key)
                try:
                    page = int(_bp)
                except ValueError:
                    page = 0
                item_page = int(view.get("page") or item_page)
        if restricted and filter_key not in RESTRICTED_FILTERS:
            filter_key = "ship"
        timeline = await list_status_history(
            settings.database_path, order_id)
        fresh = await freshness_line(settings.database_path, "orders")
        shown_page = await _edit_order_detail(
            query, stored, timeline, fresh, filter_key, page, context,
            item_page=item_page, restricted=restricted, can_mark=True)
        remember_view(context, "order_detail", shown_page or 0,
                      f"{order_id}|{filter_key}:{page}")
        return
    if data.startswith("orders:detail:") or data.startswith("orders:items:"):
        parts = data.split(":")
        order_id = parts[2] if len(parts) > 2 else ""
        try:
            item_page = int(parts[3]) if len(parts) > 3 else 0
        except ValueError:
            item_page = 0
        stored = await get_order(settings.database_path, order_id)
        if not stored or not _is_digikala(stored):
            await _edit_order_not_found(query, restricted=restricted)
            return
        if restricted and stored.get("status") not in SHIP_STATUSES:
            await _edit_order_not_found(
                query, restricted=True,
                text="این سفارش دیگر در فهرست «برای ارسال» نیست.")
            return
        # Back context: from the list view, or from the remembered
        # detail view when paging items / returning from Basalam.
        view = last_view(context) or {}
        if view.get("kind") == "order_detail" and "|" in str(view.get("arg") or ""):
            _oid, _, _back = str(view["arg"]).partition("|")
            if _oid == order_id:
                filter_key, _, _bp = (_back or "all:0").partition(":")
                filter_key = _valid_filter(filter_key)
                try:
                    page = int(_bp)
                except ValueError:
                    page = 0
            else:
                filter_key, page = _view_filter_page(context)
        else:
            filter_key, page = _view_filter_page(context)
        timeline = await list_status_history(settings.database_path, order_id)
        fresh = await freshness_line(settings.database_path, "orders")
        if restricted and filter_key not in RESTRICTED_FILTERS:
            filter_key = "ship"
        shown_page = await _edit_order_detail(
            query, stored, timeline, fresh, filter_key, page, context,
            item_page=item_page, restricted=restricted,
            can_mark=can_mark_procurement(update, context))
        # arg carries "order_id|filter:page"; view page = item page,
        # so refresh-reopen keeps the current item page (v1.5.2).
        remember_view(context, "order_detail", shown_page or 0,
                      f"{order_id}|{filter_key}:{page}")
        return
