"""Products section + manual Basalam-link matching (v1.4.0;
access widened to Heydar in v1.4.1).

Browses every registered Digikala product by its exact panel status
(تایید شده / در حال بررسی / نیاز به ویرایش / …) — ALL products, with
«بدون تطبیق» / «دارای تطبیق» as list filters. An allowed user
(owner or Heydar) taps a product, sends the
Basalam link, sees a confirm card (photo/title/Toman price/stock/
shop), and confirms — the match is written to manual_matches,
digikala_catalog and basalam_map at once (so the order-detail
«اطلاعات در باسلام» button resolves immediately) and appended to
data/manual_matches.jsonl for sync into the repo matching overlay.

Guards: the hardcoded admin allowlist (admins.py — owner
Telegram/Bale plus Heydar on Bale, co-manager since v1.4.1;
matching changes data); the Basalam product
must belong to javaheri_masih; a pid already matched to another
product is a conflict card with an explicit move button — never a
silent steal. Lists are DB-first (seeded catalog), 5 per page.

v1.5.1: the link-flow state is persisted in pending_link_flows
(not only PTB user_data), so a bot restart mid-flow — a VM
replacement killed the in-memory conversation on 2026-12-18
~21:38 and the registration silently never saved — resumes from
the DB: the link text and the confirm/move/cancel callbacks are
claimed by DB-backed fallback handlers when no live conversation
exists. Every successful match is announced to the other admin
chats («هر یه دونه که ثبت شد، پیام بده در کانال که ثبت شد»).

v1.6.0: the detail screen shows the Digikala product photo
(digikala_images.py — seller-list image_src, cached file) so
unmatched products can be matched visually («برای تطبیق نشده‌ها
عکسش کالای ثبت شده در دیجی‌کالا هم بذار تا بشه تطبیق داد»).
Cache-first; a miss with a known URL acks instantly and fetches
async; drafts and the 18 old approved rows without an image_src
show an honest unavailable note.

v1.6.2/v1.6.3: 18 approved rows verified live in the seller panel
(2026-12-18 22:22-22:31 Tehran) to not exist there at all — stale
catalog rows («ghost» products, ghost_products.json) whose public
DKP now belongs to other sellers. User 2026-12-18 23:24: «اگه تو
پنل نیست اصلا نباید نمایش داده بشه» — not-in-panel rows are
hidden ENTIRELY (lists, filters, counts; db not_in_panel flag),
and the catalog re-syncs with the panel every 6h + in the daily
03:00 full refresh (catalog_sync.py). Every DISPLAYED unmatched
product carries the «🔗 ثبت لینک باسلام» button.
"""
from __future__ import annotations

import asyncio
import logging
import re
from html import escape
from pathlib import Path

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import (
    CallbackQueryHandler, CommandHandler, ContextTypes,
    ConversationHandler, MessageHandler, filters,
)

from admins import ADMIN_CHATS, is_admin_chat, notify_admins
from basalam_live import (
    cache_is_fresh, cached_basalam_image_path, download_basalam_photo,
    fetch_product, get_or_fetch_basalam_info,
)
from config import settings
from db import (
    catalog_status_counts, count_low_stock_variants,
    delete_pending_link_flow, find_basalam_pid_holders,
    get_basalam_cache, get_cache_meta, get_catalog_by_dkp,
    get_catalog_product, get_digikala_image_url,
    get_pending_link_flow, list_catalog, list_low_stock_variants,
    list_unmatched_catalog, pending_link_flow_expired,
    get_duplicate_case_for_product, record_duplicate_case,
    record_manual_match, save_pending_link_flow, upsert_basalam_cache,
)
from digikala_images import (
    GHOST_DKPS, cached_digikala_image_path, fetch_digikala_image,
    is_ghost_dkp,
)
from handlers.format import (
    PAGE_SIZE, answer_query, breadcrumb, card, delete_message_quietly,
    footer_rows, home_row, is_photo_message, join_blocks, kv, kv_html,
    page_text, remember_view, rich, section, short_label, trim_caption,
    truncate_words,
)
from match_suggest import (
    candidate_reason, get_match_candidates, match_probability,
)
from utils import fa_num, fmt_jalali_dt, fmt_rial, fmt_toman

# Products access = the admin allowlist (admins.py, v1.4.1):
# owner Telegram/Bale + Heydar Bale. Authorization is NEVER read
# from the users table.
PRODUCTS_ALLOWED_CHATS = set(ADMIN_CHATS)
EXPECTED_VENDOR = "javaheri_masih"

# Exact Digikala panel statuses, in the seller's priority order.
STATUS_ORDER = [
    "approved", "in_review", "needs_edit", "needs_reedit",
    "incomplete_draft", "duplicate", "deleted",
]
STATUS_FA = {
    "approved": "تایید شده",
    "in_review": "در حال بررسی",
    "needs_edit": "نیاز به ویرایش",
    "needs_reedit": "نیاز به ویرایش مجدد",
    "incomplete_draft": "تکمیل‌نشده",
    "duplicate": "کالای تکراری",
    "deleted": "حذف شده",
}

WAIT_LINK, WAIT_CONFIRM = range(2)
_LINK_TIMEOUT = 300  # seconds to send the link / confirm
EXPIRED_TEXT = "این درخواست منقضی شده؛ از بخش محصولات دوباره لینک را ثبت کن"
logger = logging.getLogger(__name__)

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_BASALAM_URL_RE = re.compile(
    r"basalam\.com/(?:[^\s?#]*?/)?(?:product|p)/(\d+)", re.IGNORECASE)


def parse_basalam_pid(text: str | None) -> int | None:
    """Basalam pid from a sent link or bare number.

    Accepts basalam.com/p/<pid>, basalam.com/javaheri_masih/
    product/<pid>, any basalam URL with /product/<pid> or /p/<pid>,
    and bare digits. Persian/Arabic digits are normalized. Anything
    else (including non-Basalam URLs) is None."""
    cleaned = str(text or "").translate(_DIGIT_MAP).strip()
    if not cleaned:
        return None
    match = _BASALAM_URL_RE.search(cleaned)
    if match:
        return int(match.group(1))
    bare = cleaned.replace(",", "").replace("٬", "").replace(" ", "")
    if bare.isdigit() and 4 <= len(bare) <= 12:
        return int(bare)
    return None


def _platform(context) -> str:
    try:
        return context.bot_data.get("platform", "telegram")
    except Exception:
        return "telegram"


def _chat_id(update) -> int | None:
    chat = getattr(update, "effective_chat", None)
    if chat is not None and getattr(chat, "id", None) is not None:
        return int(chat.id)
    query = getattr(update, "callback_query", None)
    if query is not None:
        qchat = getattr(getattr(query, "message", None), "chat", None)
        if qchat is not None and getattr(qchat, "id", None) is not None:
            return int(qchat.id)
    user = getattr(update, "effective_user", None)
    return int(user.id) if user is not None and getattr(user, "id", None) else None


def is_products_allowed(update, context) -> bool:
    return is_admin_chat(_platform(context), _chat_id(update))


_REFUSAL = "بخش محصولات برای شما فعال نیست."


# -- restart-safe link-flow state (v1.5.1) --------------------------------
# pending_link_flows is the source of truth; context.user_data only
# mirrors back_cb/origin for the current process. After a restart
# user_data is empty and everything below still works from the DB.

def _flow_product_key(flow: dict | None) -> str:
    if not flow:
        return ""
    if flow.get("dkp"):
        return f"d{flow['dkp']}"
    if flow.get("draft_id") is not None:
        return f"r{flow['draft_id']}"
    return ""


async def _load_flow(update, context) -> tuple[dict | None, bool]:
    """(flow, expired) from the DB for this platform+chat."""
    chat_id = _chat_id(update)
    if chat_id is None:
        return None, False
    flow = await get_pending_link_flow(
        settings.database_path, _platform(context), chat_id)
    if not flow:
        return None, False
    return flow, pending_link_flow_expired(flow)


async def _clear_flow(update, context) -> None:
    chat_id = _chat_id(update)
    if chat_id is not None:
        await delete_pending_link_flow(
            settings.database_path, _platform(context), chat_id)
    try:
        context.user_data.pop("products_match", None)
    except Exception:
        pass


def _flow_back_cb(context, product: dict) -> str:
    state = {}
    try:
        state = context.user_data.get("products_match") or {}
    except Exception:
        state = {}
    if state.get("product_key") == product.get("product_key") \
            and state.get("back_cb"):
        return state["back_cb"]
    status = product.get("panel_status") or "approved"
    return f"products:detail:{status}:all:0:{product['product_key']}"


def _flow_origin(context, product: dict) -> str:
    try:
        state = context.user_data.get("products_match") or {}
    except Exception:
        state = {}
    if state.get("product_key") == product.get("product_key"):
        return state.get("origin") or "products"
    return "products"


def _matcher_label(update, context) -> str:
    """Who registered the match, for the admin announcement."""
    user = getattr(update, "effective_user", None)
    name = ""
    if user is not None:
        name = " ".join(
            str(getattr(user, attr, "") or "").strip()
            for attr in ("first_name", "last_name")).strip()
        if not name and getattr(user, "username", None):
            name = f"@{user.username}"
    if not name:
        # Known admin chats (admins.py): Heydar is on Bale; the two
        # owner chats are Ekhtesasi. A real update always carries
        # first_name, so this is only a fallback.
        name = "حیدر" if (_platform(context), _chat_id(update)) == \
            ("bale", __import__('admins').ADMIN_CHATS[2][1]) else "مدیر فروشگاه"
    platform_fa = "بله" if _platform(context) == "bale" else "تلگرام"
    return f"{name} ({platform_fa})"


def _product_id_label(product: dict) -> str:
    if product.get("dkp"):
        return f"DKP-{product['dkp']}"
    return f"پیش‌نویس {product.get('draft_id')}"


def _short(text: str, limit: int) -> str:
    # v1.13.0: word-boundary truncation only — never mid-word.
    return truncate_words(text, limit)


# -- views ---------------------------------------------------------------

async def _home_view() -> tuple[str, InlineKeyboardMarkup]:
    counts = {c["panel_status"]: c
              for c in await catalog_status_counts(settings.database_path)}
    total = sum(c["total"] for c in counts.values())
    matched = sum(c["matched"] for c in counts.values())
    unmatched = sum(c["unmatched"] for c in counts.values())
    rows = []
    # v1.5.0: low-stock variants (active, stock < 3) surface here
    # whenever any exist; the alert itself is messaged on crossing.
    low_count = await count_low_stock_variants(settings.database_path)
    if low_count:
        rows.append([InlineKeyboardButton(
            f"⚠️ موجودی کم (کمتر از ۳) • {fa_num(low_count)}",
            callback_data="products:lowstock:0")])
    # v1.14.1 (seller correction): NO separate «مبهم‌ها» section —
    # match suggestions live inside each unmatched product's
    # detail, within its status list below.
    for status in STATUS_ORDER:
        c = counts.get(status)
        if not c:
            continue  # chips only for statuses present in the seed
        rows.append([InlineKeyboardButton(
            f"{STATUS_FA[status]} • {fa_num(c['total'])}"
            f" ({fa_num(c['unmatched'])} بدون تطبیق)",
            callback_data=f"products:status:{status}:all:0")])
    rows.append(home_row())
    home_lines = ["وضعیت کالا در دیجی‌کالا را انتخاب کن؛ همه کالاها دیده "
                  "می‌شوند و «بدون تطبیق» یک فیلتر داخل فهرست است."]
    # v1.8.0: stock-confirmation queue visibility for managers.
    try:
        from db import stock_queue_counts
        _sq = await stock_queue_counts(settings.database_path)
        if _sq:
            home_lines.append(
                "📦 صف ثبت تنوع: "
                f"{fa_num(_sq.get('pending_creation', 0))} در انتظار ثبت، "
                f"{fa_num(_sq.get('pending', 0))} در انتظار اعلام موجودی، "
                f"{fa_num(_sq.get('done', 0))} ثبت‌شده، "
                f"{fa_num(_sq.get('blocked_no_variant', 0) + _sq.get('blocked_title_mismatch', 0))} مسدود")
    except Exception:
        pass
    _dup_total = sum(c.get("duplicate_pending", 0)
                     for c in counts.values())
    if _dup_total:
        home_lines.append(
            f"⏳ تکراری در انتظار تصمیم فروشنده: {fa_num(_dup_total)} کالا")
    # v1.6.3: freshness is visible — last catalog sync with panel.
    _sync_meta = await get_cache_meta(settings.database_path, "catalog_sync")
    if _sync_meta and _sync_meta.get("last_updated_at"):
        home_lines.append(
            "آخرین همگام‌سازی با پنل: "
            + fmt_jalali_dt(_sync_meta["last_updated_at"]))
    text = card(
        "🗂", "محصولات",
        key=(f"کل کالاهای ثبت‌شده: <b>{fa_num(total)}</b>\n"
             f"دارای تطبیق: {fa_num(matched)} — "
             f"بدون تطبیق: {fa_num(unmatched)}"),
        lines=home_lines,
        crumb=breadcrumb("home", "محصولات"),
    )
    return text, InlineKeyboardMarkup(rows)


async def _low_stock_view(page: int = 0) -> tuple[str, InlineKeyboardMarkup]:
    """Active variants with stock < 3 (v1.5.0), worst first."""
    variants = await list_low_stock_variants(settings.database_path)
    total_pages = max(1, (len(variants) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = variants[page * PAGE_SIZE:(page + 1) * PAGE_SIZE]
    kb_rows = []
    if not variants:
        text = card("⚠️", "موجودی کم",
                    lines=["هیچ تنوع فعالی موجودی کمتر از ۳ ندارد 🎉"],
                    crumb=breadcrumb("home", "محصولات", "موجودی کم"))
        kb_rows.extend(footer_rows("products:home"))
        return text, InlineKeyboardMarkup(kb_rows)
    blocks = []
    for i, v in enumerate(rows, start=page * PAGE_SIZE + 1):
        dkp = f"DKP-{v['dkp']}" if v.get("dkp") else f"تنوع {v['variant_id']}"
        block = [f"<b>{fa_num(i)}. {rich(v.get('title') or '—')}</b>",
                 kv("شناسه", dkp),
                 kv("موجودی دیجی‌کالا", fa_num(v.get('stock') or 0)),
                 kv("قیمت", fmt_rial(v.get('price') or 0))]
        if v.get("basalam_stock") is not None:
            block.append(kv("موجودی باسلام", fa_num(v['basalam_stock'])))
        blocks.append("\n".join(block))
        if v.get("product_key"):
            status = v.get("panel_status") or "approved"
            kb_rows.append([InlineKeyboardButton(
                _short(f"⚠️ {v.get('title') or ''} • {dkp}", 44),
                callback_data=f"products:detail:{status}:all:0:{v['product_key']}")])
    lines = join_blocks(blocks)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶", callback_data=f"products:lowstock:{page - 1}"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی", callback_data=f"products:lowstock:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.extend(footer_rows("products:home"))
    text = card(
        "⚠️", "موجودی کم",
        key=f"<b>{fa_num(len(variants))} تنوع فعال</b> موجودی کمتر از ۳ دارد",
        lines=lines + ["", page_text(page + 1, total_pages, len(variants))],
        crumb=breadcrumb("home", "محصولات", "موجودی کم"))
    return text, InlineKeyboardMarkup(kb_rows)


MATCH_FILTERS = {
    "all": "همه",
    "unmatched": "بدون تطبیق",
    "matched": "دارای تطبیق",
}


def _valid_match_filter(value: str | None) -> str:
    return value if value in MATCH_FILTERS else "all"


async def _status_view(status: str, page: int,
                       match_filter: str = "all") -> tuple[str, InlineKeyboardMarkup]:
    match_filter = _valid_match_filter(match_filter)
    counts = {c["panel_status"]: c
              for c in await catalog_status_counts(settings.database_path)}
    c = counts.get(status) or {"total": 0, "matched": 0, "unmatched": 0}
    shown = {"all": c["total"], "unmatched": c["unmatched"],
             "matched": c["matched"]}[match_filter]
    total_pages = max(1, (shown + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    rows = await list_catalog(
        settings.database_path, status, match_filter,
        PAGE_SIZE, page * PAGE_SIZE)
    label = STATUS_FA.get(status, status)
    # Filter chips: همه / بدون تطبیق / دارای تطبیق, active marked ✓.
    chip_counts = {"all": c["total"], "unmatched": c["unmatched"],
                   "matched": c["matched"]}
    chips = []
    for key in ("all", "unmatched", "matched"):
        mark = "✓ " if key == match_filter else ""
        chips.append(InlineKeyboardButton(
            f"{mark}{MATCH_FILTERS[key]} • {fa_num(chip_counts[key])}",
            callback_data=f"products:status:{status}:{key}:0"))
    kb_rows = [chips]
    if not rows:
        empty = {
            "unmatched": f"همه کالاهای «{label}» تطبیق باسلام دارند 🎉",
            "matched": f"در وضعیت «{label}» کالای دارای تطبیق نیست.",
            "all": f"در وضعیت «{label}» کالایی ثبت نشده است.",
        }[match_filter]
        text = card("🗂", f"محصولات — {label}", lines=[empty],
                    crumb=breadcrumb("home", "محصولات", label))
        kb_rows.extend(footer_rows("products:home"))
        return text, InlineKeyboardMarkup(kb_rows)
    blocks = []
    for i, prod in enumerate(rows, start=page * PAGE_SIZE + 1):
        marker = "🔗" if prod.get("basalam_pid") else "⚠️"
        match_fa = "دارای تطبیق باسلام" if prod.get("basalam_pid") \
            else "بدون تطبیق باسلام"
        blocks.append(
            f"<b>{fa_num(i)}. {marker} {rich(prod.get('title') or '—')}</b>\n"
            + kv("شناسه", _product_id_label(prod)) + "\n"
            + kv("تطبیق", match_fa))
        btn = _short(f"{marker} {prod.get('title') or ''} • "
                     f"{_product_id_label(prod)}", 44)
        kb_rows.append([InlineKeyboardButton(
            btn,
            callback_data=(f"products:detail:{status}:{match_filter}:{page}"
                           f":{prod['product_key']}"))])
    lines = join_blocks(blocks)
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶", callback_data=f"products:status:{status}:{match_filter}:{page - 1}"))
    if page < total_pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی", callback_data=f"products:status:{status}:{match_filter}:{page + 1}"))
    if nav:
        kb_rows.append(nav)
    kb_rows.extend(footer_rows("products:home"))
    text = card(
        "🗂", f"محصولات — {label}",
        key=(f"<b>{fa_num(shown)} کالا</b> از {fa_num(c['total'])} کالای "
             f"این وضعیت\nبدون تطبیق: {fa_num(c['unmatched'])} کالا"),
        lines=lines + ["", page_text(page + 1, total_pages, shown)],
        crumb=breadcrumb("home", "محصولات", label))
    return text, InlineKeyboardMarkup(kb_rows)


async def _detail_view(product: dict, status: str, page: int,
                       match_filter: str = "all") -> tuple[str, InlineKeyboardMarkup]:
    label = STATUS_FA.get(product.get("panel_status"), product.get("panel_status") or "—")
    lines = [
        section("🛍 کالا"),
        rich(product.get("title") or "—"),
        kv("شناسه", _product_id_label(product)),
        "",
        section("📌 وضعیت"),
        kv("وضعیت در دیجی‌کالا", label),
    ]
    # v1.6.1 (user 2026-12-18 22:16): Digikala product link in the
    # detail, matched and unmatched alike. Drafts have no DKP and
    # get no link — never fabricated. v1.6.2: ghost products get
    # NO link either — their public DKP now belongs to another
    # seller, so the link would point to the wrong product.
    _dkp = str(product.get("dkp") or "").removeprefix("DKP-").strip()
    ghost = is_ghost_dkp(_dkp)
    digikala_url = None
    if _dkp.isdigit() and not ghost:
        digikala_url = f"https://www.digikala.com/product/dkp-{_dkp}/"
        # v1.6.4: kv_html, NOT kv — kv() escaped the <a> tag, so
        # Telegram showed it literally and Bale stripped it to
        # plain untappable text (user screenshot 2026-12-18 23:38).
        lines.append(kv_html(
            "لینک دیجی‌کالا",
            f'<a href="{digikala_url}">مشاهده در دیجی‌کالا</a>'))
    if ghost:
        lines.append(
            "⚠️ این کالا در پنل فروشنده پیدا نشد؛ احتمالاً رکورد "
            "قدیمی است.")
    rows = []
    if digikala_url:
        # URL button as well: tappable on both platforms even if a
        # client does not render caption Markdown links.
        rows.append([InlineKeyboardButton(
            "🌐 مشاهده در دیجی‌کالا", url=digikala_url)])
    pid = product.get("basalam_pid")
    if pid:
        lines += ["", section("🔗 تطبیق باسلام"),
                  kv("لینک باسلام", f"https://basalam.com/p/{pid}")]
        cached = await get_basalam_cache(settings.database_path, int(pid))
        if cached and cached.get("title"):
            lines.append(kv("عنوان در باسلام", cached["title"]))
            if cached.get("price_toman"):
                lines.append(kv("قیمت در باسلام",
                                fmt_toman(int(cached["price_toman"]))))
        rows.append([InlineKeyboardButton(
            "🛍 اطلاعات در باسلام",
            callback_data=f"products:basalam:{product['product_key']}")])
        rows.append([InlineKeyboardButton(
            "🔗 تغییر لینک باسلام",
            callback_data=(f"products:link:{status}:{match_filter}:{page}"
                           f":{product['product_key']}"))])
    else:
        # v1.14.2: duplicate-pending claimant is shown as such, not
        # as plain unmatched inviting a re-entry loop.
        _dup = await get_duplicate_case_for_product(
            settings.database_path, product["product_key"])
        if _dup:
            lines += ["", section("🔗 تطبیق باسلام"),
                      kv("وضعیت تطبیق",
                         "⏳ تکراری — در انتظار تصمیم فروشنده"),
                      kv("کالای باسلام",
                         f"https://basalam.com/p/{_dup['basalam_pid']}")]
            if _dup.get("holder_dkp"):
                lines.append(kv("تطبیق فعلی روی",
                                f"DKP-{_dup['holder_dkp']}"))
        else:
            lines += ["", section("🔗 تطبیق باسلام"),
                      kv("وضعیت تطبیق", "⚠️ ندارد")]
        # v1.6.3 (user 2026-12-18 23:23): register-link button
        # stays on ghost products too — matching them by Basalam
        # link is the admin's call; only the wrong Digikala
        # link/photo are suppressed.
        rows.append([InlineKeyboardButton(
            "🔗 ثبت لینک باسلام",
            callback_data=(f"products:link:{status}:{match_filter}:{page}"
                           f":{product['product_key']}"))])
        # v1.14.0: match suggestions inside the product detail.
        rows.append([InlineKeyboardButton(
            "💡 پیشنهادهای تطبیق",
            callback_data=f"products:suggest:{product['product_key']}")])
    rows.extend(footer_rows(f"products:status:{status}:{match_filter}:{page}"))
    text = card("🗂", "جزئیات کالا", lines=lines,
                crumb=breadcrumb("home", "محصولات", label))
    return text, InlineKeyboardMarkup(rows)


# -- v1.14.0/v1.14.1: match suggestions in product detail --------
# Suggestions only, never certain: each candidate shows photo,
# full title, Toman price, stock, Basalam link and why it stayed
# ambiguous. Picking one enters the EXISTING confirmation flow
# (products:pick -> _show_confirm_card) with every guard intact.

def _candidate_blocks(candidates: list[dict]) -> list[str]:
    blocks = []
    for i, cand in enumerate(candidates, start=1):
        _prob = cand.get("probability") or 0
        _pct = (min(95, int(_prob * 100 + 0.5)) if _prob
                else match_probability(cand.get('score') or 0))
        lines = [f"<b>گزینه {fa_num(i)}: {rich(cand.get('title') or '—')}</b>",
                 kv("احتمال تطبیق",
                    f"{fa_num(_pct)}٪"
                    + ("" if _prob else " (بر اساس شباهت عنوان)"))]
        price = int(cand.get("price_toman") or 0)
        original = int(cand.get("original_price_toman") or 0)
        if price:
            lines.append(kv("قیمت در باسلام", fmt_toman(price)))
        if original and price and original > price:
            lines.append(kv("قیمت بدون تخفیف", fmt_toman(original)))
        stock = int(cand.get("stock") or 0)
        lines.append(kv("موجودی در باسلام",
                        fa_num(stock) if stock > 0 else "ناموجود"))
        lines.append(kv("چرا مبهم است",
                        candidate_reason(cand, candidates)))
        if cand.get("holder_key"):
            holder = cand.get("holder_title") or "—"
            if cand.get("holder_dkp"):
                holder += f" — DKP-{cand['holder_dkp']}"
            lines.append(kv("تطبیق فعلی", holder))
        lines.append(kv_html(
            "لینک باسلام",
            f'<a href="https://basalam.com/p/{int(cand["pid"])}">'
            "مشاهده در باسلام</a>"))
        blocks.append("\n".join(lines))
    return blocks


def _suggest_kb(product: dict,
                candidates: list[dict]) -> InlineKeyboardMarkup:
    rows = []
    for i, cand in enumerate(candidates, start=1):
        rows.append([
            InlineKeyboardButton(
                f"✅ انتخاب گزینه {fa_num(i)}",
                callback_data=(f"products:pick:{product['product_key']}"
                               f":{int(cand['pid'])}")),
            InlineKeyboardButton(
                f"🌐 باسلام {fa_num(i)}",
                url=f"https://basalam.com/p/{int(cand['pid'])}"),
        ])
    status = product.get("panel_status") or "approved"
    rows.append([InlineKeyboardButton(
        "🔗 ثبت لینک باسلام",
        callback_data=(f"products:link:{status}:unmatched:0"
                       f":{product['product_key']}"))])
    rows.extend(footer_rows("products:home"))
    return InlineKeyboardMarkup(rows)


async def _suggest_view(product: dict,
                        ) -> tuple[str, InlineKeyboardMarkup, list[dict]]:
    candidates = await get_match_candidates(
        settings.database_path, product["product_key"])
    label = STATUS_FA.get(product.get("panel_status"),
                          product.get("panel_status") or "—")
    lines = [
        section("🛍 کالای دیجی‌کالا"),
        rich(product.get("title") or "—"),
        kv("شناسه", _product_id_label(product)),
        kv("وضعیت در دیجی‌کالا", label),
    ]
    _dkp = str(product.get("dkp") or "").removeprefix("DKP-").strip()
    if _dkp.isdigit() and not is_ghost_dkp(_dkp):
        lines.append(kv_html(
            "لینک دیجی‌کالا",
            f'<a href="https://www.digikala.com/product/dkp-{_dkp}/">'
            "مشاهده در دیجی‌کالا</a>"))
    lines += ["", section("💡 پیشنهادهای تطبیق")]
    if candidates:
        lines.append(
            "این‌ها فقط پیشنهادند و هیچ‌کدام قطعی نیست؛ عکس کالای "
            "دیجی‌کالا را با عکس گزینه‌ها مقایسه کن و اگر مطمئن "
            "شدی انتخابش کن. قبل از ثبت، کارت تأیید می‌آید.")
        lines += [""] + join_blocks(_candidate_blocks(candidates))
    else:
        lines.append(
            "برای این کالا گزینه قابل اعتمادی در باسلام پیدا نشد؛ "
            "اگر معادلش را می‌شناسی، لینکش را دستی ثبت کن.")
    text = card("💡", "پیشنهادهای تطبیق", lines=lines,
                crumb=breadcrumb("home", "محصولات",
                                 "💡 پیشنهادهای تطبیق"))
    return text, _suggest_kb(product, candidates), candidates


async def _send_suggest(query, product: dict) -> None:
    """Candidate photos first (one media group, best-effort), then
    the card — with the Digikala photo when cached."""
    from telegram import InputMediaPhoto
    text, kb, candidates = await _suggest_view(product)
    photos = [c for c in candidates if c.get("photo_url")]
    if photos:
        try:
            await query.message.reply_media_group([
                InputMediaPhoto(
                    media=c["photo_url"],
                    caption=trim_caption(
                        f"گزینه {fa_num(i)}: {c.get('title') or ''}"))
                for i, c in enumerate(photos, start=1)])
        except Exception:
            logger.warning("suggest: candidate photos failed",
                           exc_info=True)
    dkp = product.get("dkp")
    photo_path = cached_digikala_image_path(settings.data_dir(), dkp) \
        if dkp and not is_ghost_dkp(dkp) else None
    await delete_message_quietly(query.message)
    if photo_path is not None and await _send_photo_detail(
            query.message, photo_path, text, kb):
        return
    await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


def _basalam_info_caption(info: dict, pid: int) -> str:
    title_text = _short(info.get("title") or "کالای باسلام", 300)
    lines = [f"<b>🛍 {rich(title_text)}</b>", ""]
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
    return trim_caption("\n".join(lines))


async def _edit_or_send(query, text: str, kb: InlineKeyboardMarkup) -> None:
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")


# -- v1.6.0: Digikala photo on the detail screen ---------------------
# Cache-first instant photo; a miss with a known image_src acks
# instantly («در حال دریافت عکس کالا…») and fetches async, then
# replaces the ack with the photo detail — the tap never blocks on
# a download. Drafts (no DKP, no public page) and products without
# an image_src get the text detail plus an honest note.

async def _send_photo_detail(message, photo_path, text: str,
                             kb: InlineKeyboardMarkup) -> bool:
    try:
        await message.reply_photo(
            photo=Path(photo_path).read_bytes(), caption=trim_caption(text),
            reply_markup=kb, parse_mode="HTML")
        return True
    except Exception:
        logger.warning("products detail: photo send failed", exc_info=True)
        return False


async def _finish_detail_photo(ack, product: dict, text: str,
                               kb: InlineKeyboardMarkup) -> None:
    """Async tail of a cache-miss detail: download, then replace
    the ack with the photo detail (or the text detail + note)."""
    try:
        photo_path = await fetch_digikala_image(
            settings.database_path, settings.data_dir(), product.get("dkp"))
    except Exception:
        photo_path = None
    if photo_path is not None and await _send_photo_detail(
            ack, photo_path, text, kb):
        await delete_message_quietly(ack)
        return
    try:
        await ack.edit_text(
            text + "\n\n📷 عکس کالا در دسترس نیست.",
            reply_markup=kb, parse_mode="HTML")
    except Exception:
        await ack.reply_text(
            text + "\n\n📷 عکس کالا در دسترس نیست.",
            reply_markup=kb, parse_mode="HTML")


async def _send_detail(query, product: dict, status: str, page: int,
                       match_filter: str = "all") -> None:
    text, kb = await _detail_view(product, status, page, match_filter)
    dkp = product.get("dkp")
    if is_ghost_dkp(dkp):
        # v1.6.2: verified not in panel — no photo fetch attempt;
        # _detail_view already carries the ghost explanation.
        await _edit_or_send(query, text, kb)
        return
    if not dkp:
        await _edit_or_send(
            query, text + "\n\n📷 عکس برای پیش‌نویس در دسترس نیست.", kb)
        return
    photo_path = cached_digikala_image_path(settings.data_dir(), dkp)
    if photo_path is not None:
        await delete_message_quietly(query.message)
        if await _send_photo_detail(query.message, photo_path, text, kb):
            return
        await query.message.reply_text(
            text + "\n\n📷 عکس کالا در دسترس نیست.",
            reply_markup=kb, parse_mode="HTML")
        return
    # v1.6.1: even with no stored URL, try the title-verified
    # public fallback async (fetch_digikala_image) before giving
    # the unavailable note.
    ack = await query.message.reply_text("در حال دریافت عکس کالا…")
    await delete_message_quietly(query.message)
    asyncio.get_running_loop().create_task(
        _finish_detail_photo(ack, product, text, kb))


# -- entry points ----------------------------------------------------------

async def products_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_products_allowed(update, context):
        await update.message.reply_text(_REFUSAL)
        return
    remember_view(context, "products", 0, "home")
    text, kb = await _home_view()
    await update.message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def products_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    if not is_products_allowed(update, context):
        await query.message.reply_text(_REFUSAL)
        return
    data = query.data or ""
    if data == "products:home":
        remember_view(context, "products", 0, "home")
        text, kb = await _home_view()
        await _edit_or_send(query, text, kb)
        return
    if data.startswith("products:lowstock:"):
        try:
            page = int(data.rsplit(":", 1)[1])
        except ValueError:
            page = 0
        remember_view(context, "products", page, "lowstock")
        text, kb = await _low_stock_view(page)
        await _edit_or_send(query, text, kb)
        return
    if data.startswith("products:status:"):
        parts = data.split(":")
        status = parts[2] if len(parts) > 2 else "approved"
        match_filter = _valid_match_filter(parts[3] if len(parts) > 3 else None)
        try:
            page = int(parts[4]) if len(parts) > 4 else 0
        except ValueError:
            page = 0
        if status not in STATUS_FA:
            status = "approved"
        remember_view(context, "products", page, f"{status}:{match_filter}")
        text, kb = await _status_view(status, page, match_filter)
        await _edit_or_send(query, text, kb)
        return
    if data.startswith("products:detail:"):
        parts = data.split(":")
        status = parts[2] if len(parts) > 2 else "approved"
        match_filter = _valid_match_filter(parts[3] if len(parts) > 3 else None)
        try:
            page = int(parts[4]) if len(parts) > 4 else 0
        except ValueError:
            page = 0
        key = parts[5] if len(parts) > 5 else ""
        product = await get_catalog_product(settings.database_path, key)
        if not product:
            await query.message.reply_text("کالا پیدا نشد.")
            return
        await _send_detail(query, product, status, page, match_filter)
        return
    if data.startswith("products:basalam:"):
        key = data.rsplit(":", 1)[1]
        product = await get_catalog_product(settings.database_path, key)
        if not product or not product.get("basalam_pid"):
            await query.message.reply_text("معادل این کالا در باسلام پیدا نشد.")
            return
        pid = int(product["basalam_pid"])
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton(
                "▶ بازگشت به کالا",
                callback_data=(f"products:detail:{product.get('panel_status') or 'approved'}"
                               f":all:0:{key}"))],
            [InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
        ])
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
        caption = _basalam_info_caption(info, pid)
        photo_path = info.get("photo_path") or cached_basalam_image_path(
            settings.data_dir(), pid)
        if photo_path is not None:
            try:
                await query.message.reply_photo(
                    photo=Path(photo_path).read_bytes(), caption=caption,
                    reply_markup=kb, parse_mode="HTML")
                return
            except Exception:
                pass
        await query.message.reply_text(caption, reply_markup=kb, parse_mode="HTML")
        return
    if data.startswith("products:next:"):
        status = data.rsplit(":", 1)[1]
        if status not in STATUS_FA:
            status = "approved"
        rows = await list_unmatched_catalog(settings.database_path, status, 1, 0)
        if not rows:
            text, kb = await _status_view(status, 0, "unmatched")
            await _edit_or_send(query, text, kb)
            return
        await _send_detail(query, rows[0], status, 0, "unmatched")
        return
    # v1.14.1: the «🔀 مبهم‌ها» section was removed at the
    # seller's correction; old buttons in chat history answer
    # politely and point at the in-product suggestions.
    if data == "products:ambig" or data == "products:ambreset" \
            or data.startswith("products:ambskip:"):
        await query.message.reply_text(
            "بخش «مبهم‌ها» حذف شد؛ پیشنهادهای تطبیق داخل جزئیات هر "
            "کالای بدون تطبیق، در همان وضعیتش، آمده است.")
        return
    # v1.14.0: match suggestions (managers only — the access gate
    # stops every products: callback for non-managers, and
    # is_products_allowed above re-checks).
    if data.startswith("products:suggest:"):
        key = data.rsplit(":", 1)[1]
        product = await get_catalog_product(settings.database_path, key)
        if not product:
            await query.message.reply_text("کالا پیدا نشد.")
            return
        if product.get("basalam_pid"):
            await query.message.reply_text(
                "این کالا همین حالا تطبیق باسلام دارد.")
            return
        await _send_suggest(query, product)
        return


# -- link-matching conversation ---------------------------------------------

def _cancel_kb(back_cb: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("❌ لغو", callback_data="products:cancel")],
        [InlineKeyboardButton("▶ بازگشت", callback_data=back_cb)],
    ])


async def _start_link_flow(update, context, product: dict,
                           back_cb: str, origin: str) -> int:
    # Persist FIRST (v1.5.1): if the bot restarts before the link
    # arrives, the DB row is what lets the flow resume.
    await save_pending_link_flow(
        settings.database_path, _platform(context), _chat_id(update) or 0,
        product, "awaiting_link", ttl_seconds=_LINK_TIMEOUT)
    context.user_data["products_match"] = {
        "product_key": product["product_key"],
        "status": product.get("panel_status") or "",
        "back_cb": back_cb,
        "origin": origin,
    }
    heading = "تغییر تطبیق باسلام" if product.get("basalam_pid") else "ثبت تطبیق باسلام"
    text = (
        f"🔗 <b>{heading}</b>\n\n"
        f"کالای دیجی‌کالا: {escape(_short(product.get('title'), 160))}\n"
        f"شناسه: {_product_id_label(product)}\n\n"
        "لینک کالای باسلام را بفرست (یا فقط شناسه عددی آن را). "
        "۵ دقیقه فرصت داری؛ برای لغو /cancel را بزن."
    )
    query = getattr(update, "callback_query", None)
    if query is not None:
        await _edit_or_send(query, text, _cancel_kb(back_cb))
    else:
        await update.message.reply_text(
            text, reply_markup=_cancel_kb(back_cb), parse_mode="HTML")
    return WAIT_LINK


async def products_link_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Conversation entry: products:link:<status>:<page>:<key> from the
    Products section, or products:orderlink:<order_id>:<dkp> from the
    order-detail not-found message."""
    query = update.callback_query
    answer_query(query)
    if not is_products_allowed(update, context):
        await query.message.reply_text(_REFUSAL)
        return ConversationHandler.END
    data = query.data or ""
    if data.startswith("products:orderlink:"):
        parts = data.split(":")
        order_id = parts[2] if len(parts) > 2 else ""
        dkp = parts[3] if len(parts) > 3 else ""
        product = await get_catalog_by_dkp(settings.database_path, dkp)
        if not product:
            await query.message.reply_text("این کالا در کاتالوگ پیدا نشد.")
            return ConversationHandler.END
        return await _start_link_flow(
            update, context, product, f"orders:detail:{order_id}", "order")
    parts = data.split(":")
    status = parts[2] if len(parts) > 2 else "approved"
    match_filter = _valid_match_filter(parts[3] if len(parts) > 3 else None)
    try:
        page = int(parts[4]) if len(parts) > 4 else 0
    except ValueError:
        page = 0
    key = parts[5] if len(parts) > 5 else ""
    product = await get_catalog_product(settings.database_path, key)
    if not product:
        await query.message.reply_text("کالا پیدا نشد.")
        return ConversationHandler.END
    return await _start_link_flow(
        update, context, product,
        f"products:detail:{status}:{match_filter}:{page}:{key}", "products")


def _confirm_caption(product: dict, info: dict, conflict: dict | None) -> str:
    lines = []
    if conflict:
        lines.append("<b>⚠️ این کالای باسلام قبلاً تطبیق دارد</b>")
        lines.append("")
        lines.append(f"تطبیق فعلی: {escape(_short(conflict.get('title'), 140))}"
                     f" — {_product_id_label(conflict)}")
        lines.append("")
    else:
        lines.append("<b>🔗 تأیید تطبیق</b>")
        lines.append("")
    lines.append(f"دیجی‌کالا: {escape(_short(product.get('title'), 160))}"
                 f" — {_product_id_label(product)}")
    lines.append(f"باسلام: {escape(_short(info.get('title'), 160))}")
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
    if info.get("vendor_name"):
        lines.append(f"• فروشگاه: {escape(str(info['vendor_name']))}")
    lines.append("")
    lines.append(f"https://basalam.com/p/{int(info['basalam_pid'])}")
    if conflict:
        lines.append("")
        lines.append("تطبیق کالای قبلی سر جایش می‌ماند و منتقل نمی‌شود؛ این مورد در تکراری‌ها ثبت می‌شود تا فروشنده یک‌جا تعیین تکلیف کند.")
    return trim_caption("\n".join(lines))


async def products_link_received(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    if not is_products_allowed(update, context):
        await update.message.reply_text(_REFUSAL)
        return ConversationHandler.END
    flow, expired = await _load_flow(update, context)
    if not flow or expired:
        await _clear_flow(update, context)
        await update.message.reply_text(EXPIRED_TEXT)
        return ConversationHandler.END
    if flow.get("stage") != "awaiting_link":
        await update.message.reply_text(
            "لینک دریافت شده است؛ برای ثبت تطبیق، دکمه «✅ ثبت تطبیق» "
            "را بزن یا لغو کن.")
        return WAIT_CONFIRM
    product = await get_catalog_product(
        settings.database_path, _flow_product_key(flow))
    if not product:
        await _clear_flow(update, context)
        await update.message.reply_text("کالا پیدا نشد؛ از بخش محصولات دوباره شروع کن.")
        return ConversationHandler.END
    back_cb = _flow_back_cb(context, product)

    async def _stay_waiting() -> int:
        # Every transition rewrites the DB row (fresh 5-min expiry).
        await save_pending_link_flow(
            settings.database_path, _platform(context),
            _chat_id(update) or 0, product, "awaiting_link",
            ttl_seconds=_LINK_TIMEOUT)
        return WAIT_LINK

    pid = parse_basalam_pid(update.message.text)
    if not pid:
        await _stay_waiting()
        await update.message.reply_text(
            "لینک معتبر نیست. لینک کالای باسلام را بفرست، مثل:\n"
            "https://basalam.com/p/18048336\n"
            "یا فقط شناسه عددی کالا را بفرست. برای لغو /cancel را بزن.",
            reply_markup=_cancel_kb(back_cb))
        return WAIT_LINK
    if product.get("basalam_pid") and int(product["basalam_pid"]) == pid:
        await _stay_waiting()
        await update.message.reply_text(
            "این کالا همین حالا به همین کالای باسلام وصل است؛ تغییری لازم نیست.",
            reply_markup=_cancel_kb(back_cb))
        return WAIT_LINK
    return await _show_confirm_card(
        update, context, product, pid, back_cb,
        _flow_origin(context, product), update.message,
        failure_state=WAIT_LINK, stay_waiting=_stay_waiting)


async def _show_confirm_card(update, context, product: dict, pid: int,
                             back_cb: str, origin: str, message,
                             failure_state: int, stay_waiting=None) -> int:
    """Live-verify a Basalam pid and show the confirm/move card.

    Shared by the sent-link flow and the v1.14.0 suggestion pick:
    vendor guard (javaheri_masih only), conflict card with an
    explicit move tap, pending flow persisted BEFORE the card so
    a restart resumes. On a guard failure the message is sent and
    failure_state returned (link flow keeps waiting for a link;
    a suggestion pick ends)."""
    await message.reply_text("در حال بررسی لینک باسلام…")
    info = await fetch_product(pid)
    if not info:
        if stay_waiting is not None:
            await stay_waiting()
        await message.reply_text(
            "اطلاعات این کالای باسلام دریافت نشد؛ لینک را بررسی کن و دوباره بفرست، "
            "یا /cancel را بزن.",
            reply_markup=_cancel_kb(back_cb))
        return failure_state
    if info.get("vendor_id") != EXPECTED_VENDOR:
        if stay_waiting is not None:
            await stay_waiting()
        shop = info.get("vendor_name") or info.get("vendor_id") or "نامشخص"
        await message.reply_text(
            f"⛔ این کالا از فروشگاه «{shop}» است، نه جواهری مسیح. "
            "معادل باسلام باید از فروشگاه خودت باشد؛ لینک درست را بفرست یا /cancel را بزن.",
            reply_markup=_cancel_kb(back_cb))
        return failure_state
    await upsert_basalam_cache(settings.database_path, info)
    photo_path = cached_basalam_image_path(settings.data_dir(), pid)
    if photo_path is None and info.get("photo_url"):
        photo_path = await download_basalam_photo(
            settings.data_dir(), pid, info["photo_url"])
    holders = [h for h in await find_basalam_pid_holders(settings.database_path, pid)
               if h["product_key"] != product["product_key"]]
    conflict = holders[0] if holders else None
    # Persist the confirm stage BEFORE showing the card: a restart
    # between here and the confirm tap resumes from this row.
    await save_pending_link_flow(
        settings.database_path, _platform(context), _chat_id(update) or 0,
        product, "awaiting_confirm", basalam_pid=pid,
        ttl_seconds=_LINK_TIMEOUT)
    state = {}
    try:
        state = context.user_data.get("products_match") or {}
    except Exception:
        state = {}
    state.update({
        "product_key": product["product_key"],
        "status": product.get("panel_status") or "",
        "back_cb": back_cb,
        "origin": origin,
        "pid": pid,
        "conflict_key": conflict["product_key"] if conflict else None,
    })
    context.user_data["products_match"] = state
    caption = _confirm_caption(product, info, conflict)
    if conflict:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("📋 ثبت در تکراری‌ها",
                                  callback_data=f"products:dup:{pid}")],
            [InlineKeyboardButton("❌ لغو", callback_data="products:cancel")],
        ])
    else:
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ ثبت تطبیق",
                                  callback_data=f"products:confirm:{pid}")],
            [InlineKeyboardButton("❌ لغو", callback_data="products:cancel")],
        ])
    if photo_path is not None:
        try:
            await message.reply_photo(
                photo=Path(photo_path).read_bytes(), caption=caption,
                reply_markup=kb, parse_mode="HTML")
            return WAIT_CONFIRM
        except Exception:
            pass
    await message.reply_text(caption, reply_markup=kb, parse_mode="HTML")
    return WAIT_CONFIRM


async def products_pick_entry(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """v1.14.0: a suggested candidate was tapped. Goes through the
    SAME confirmation flow as a sent link — live vendor guard,
    explicit-tap conflict move, announce, repo sync — nothing is
    registered by the pick itself."""
    query = update.callback_query
    answer_query(query)
    if not is_products_allowed(update, context):
        await query.message.reply_text(_REFUSAL)
        return ConversationHandler.END
    parts = (query.data or "").split(":")
    key = parts[2] if len(parts) > 2 else ""
    try:
        pid = int(parts[3]) if len(parts) > 3 else 0
    except ValueError:
        pid = 0
    product = await get_catalog_product(settings.database_path, key)
    if not product or not pid:
        await query.message.reply_text("کالا پیدا نشد.")
        return ConversationHandler.END
    if product.get("basalam_pid") and int(product["basalam_pid"]) == pid:
        await query.message.reply_text(
            "این کالا همین حالا به همین کالای باسلام وصل است؛ تغییری لازم نیست.")
        return ConversationHandler.END
    if product.get("basalam_pid"):
        await query.message.reply_text(
            "این کالا همین حالا تطبیق باسلام دارد.")
        return ConversationHandler.END
    await save_pending_link_flow(
        settings.database_path, _platform(context), _chat_id(update) or 0,
        product, "awaiting_link", ttl_seconds=_LINK_TIMEOUT)
    context.user_data["products_match"] = {
        "product_key": product["product_key"],
        "status": product.get("panel_status") or "",
        "back_cb": f"products:suggest:{product['product_key']}",
        "origin": "suggest",
    }
    return await _show_confirm_card(
        update, context, product, pid,
        f"products:suggest:{product['product_key']}", "suggest",
        query.message, failure_state=ConversationHandler.END)


async def _announce_match(update, context, product: dict, pid: int,
                          remaining: int, status: str,
                          moved_from: dict | None = None,
                          previous_pid: int | None = None) -> dict:
    """Announce one registered match to every OTHER admin chat
    (v1.5.1, user: «هر یه دونه که ثبت شد، پیام بده در کانال که
    ثبت شد»). The matcher already sees the success card, so their
    own chat is excluded. A notify failure is logged and swallowed
    — it must never roll back a recorded match."""
    try:
        notifier = context.bot_data.get("notifier")
    except Exception:
        notifier = None
    if notifier is None:
        logger.warning("match announcement skipped: no notifier in bot_data")
        return {}
    cached = await get_basalam_cache(settings.database_path, pid)
    basalam_title = _short((cached or {}).get("title"), 160)
    label = STATUS_FA.get(status, status)
    if moved_from:
        heading = "✅ <b>تطبیق جابه‌جا شد</b>"
    else:
        heading = "✅ <b>تطبیق ثبت شد</b>"
    lines = [
        heading,
        "",
        f"دیجی‌کالا: {escape(_short(product.get('title'), 160))}"
        f" — {_product_id_label(product)}",
    ]
    if basalam_title:
        lines.append(f"باسلام: {escape(basalam_title)}")
    lines.append(f"https://basalam.com/p/{pid}")
    if moved_from:
        lines.append(
            f"از کالا: {escape(_short(moved_from.get('title'), 140))}"
            f" — {_product_id_label(moved_from)}")
    elif previous_pid and int(previous_pid) != pid:
        lines.append("لینک تطبیق این کالا به‌روز شد.")
    lines.append(f"ثبت‌کننده: {escape(_matcher_label(update, context))}")
    lines.append(
        f"در وضعیت «{label}» هنوز {fa_num(remaining)} کالای بدون تطبیق مانده است.")
    text = "\n".join(lines)
    try:
        return await notify_admins(
            notifier, text,
            exclude=(_platform(context), _chat_id(update) or 0))
    except Exception:
        logger.exception("match announcement failed (match kept)")
        return {}


async def _finish_match(update, context, move: bool) -> int:
    query = update.callback_query
    answer_query(query)
    if not is_products_allowed(update, context):
        await query.message.reply_text(_REFUSAL)
        return ConversationHandler.END
    flow, expired = await _load_flow(update, context)
    try:
        pid = int((query.data or "").rsplit(":", 1)[1])
    except ValueError:
        pid = 0
    if not flow or expired or not pid \
            or flow.get("stage") != "awaiting_confirm" \
            or int(flow.get("basalam_pid") or 0) != pid:
        # Orphan/expired confirm (e.g. tapped after a restart that
        # outlived the 5-minute window): answer helpfully, never
        # silence. A live awaiting_link flow is left untouched —
        # this button belongs to an older, dead confirm card.
        if expired:
            await _clear_flow(update, context)
        await query.message.reply_text(EXPIRED_TEXT)
        return ConversationHandler.END
    product = await get_catalog_product(
        settings.database_path, _flow_product_key(flow))
    if not product:
        await _clear_flow(update, context)
        await query.message.reply_text("کالا پیدا نشد.")
        return ConversationHandler.END
    previous_pid = product.get("basalam_pid")
    if previous_pid and int(previous_pid) == pid:
        await _clear_flow(update, context)
        await query.message.reply_text("این کالا همین حالا به همین کالای باسلام وصل است.")
        return ConversationHandler.END
    holders = [h for h in await find_basalam_pid_holders(settings.database_path, pid)
               if h["product_key"] != product["product_key"]]
    moved_from = None
    if holders:
        # v1.14.2 (seller rule 2026-12-20 11:57): NEVER transfer a
        # match from the previous product — that loops forever.
        # Keep the existing mapping, record a duplicate case for
        # the seller's one-time decision, announce, done. Old
        # «جابه‌جایی» buttons in chat history land here too.
        holder = holders[0]
        case = await record_duplicate_case(
            settings.database_path, product, holder, pid,
            _platform(context), _chat_id(update) or 0,
            export_path=str(settings.data_dir() / "duplicate_cases.jsonl"))
        await _clear_flow(update, context)
        status = product.get("panel_status") or ""
        label = STATUS_FA.get(status, status)
        try:
            notifier = context.bot_data.get("notifier")
        except Exception:
            notifier = None
        if notifier is not None:
            try:
                await notify_admins(
                    notifier,
                    "📋 <b>در تکراری‌ها ثبت شد</b>\n\n"
                    f"دیجی‌کالا: {escape(_short(product.get('title'), 160))}"
                    f" — {_product_id_label(product)}\n"
                    f"تطبیق فعلی روی: {escape(_short(holder.get('title'), 140))}"
                    f" — {_product_id_label(holder)}\n"
                    f"https://basalam.com/p/{pid}\n"
                    f"ثبت‌کننده: {escape(_matcher_label(update, context))}\n"
                    "تطبیق قبلی منتقل نشد؛ در انتظار تصمیم فروشنده است.",
                    exclude=(_platform(context), _chat_id(update) or 0))
            except Exception:
                logger.exception("duplicate announcement failed (case kept)")
        text = (
            "📋 <b>در تکراری‌ها ثبت شد</b>\n\n"
            f"{escape(_short(product.get('title'), 140))}"
            f" — {_product_id_label(product)}\n"
            f"این کالای باسلام روی کالای دیگری تطبیق دارد "
            f"({_product_id_label(holder)}) و تطبیقش منتقل نمی‌شود.\n"
            f"https://basalam.com/p/{pid}\n\n"
            "این مورد برای تعیین تکلیف یک‌جای فروشنده ثبت شد و "
            "کالا با نشان «تکراری — در انتظار تصمیم» دیده می‌شود."
        )
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🗂 محصولات",
                                  callback_data="products:home")],
            [InlineKeyboardButton("🏠 منوی اصلی",
                                  callback_data="more:home")],
        ])
        if is_photo_message(query.message):
            await delete_message_quietly(query.message)
            await query.message.reply_text(text, reply_markup=kb,
                                           parse_mode="HTML")
        else:
            await query.edit_message_text(text, reply_markup=kb,
                                          parse_mode="HTML")
        return ConversationHandler.END
    origin = _flow_origin(context, product)
    back_cb = _flow_back_cb(context, product)
    export_path = str(settings.data_dir() / "manual_matches.jsonl")
    await record_manual_match(
        settings.database_path, product, pid, _platform(context),
        _chat_id(update) or 0, moved_from=moved_from,
        export_path=export_path)
    try:
        from eventlog import log_event as _le
        _le("match", "manual", actor=_platform(context),
            entity=product.get("dkp") or product.get("product_key"),
            outcome="recorded", detail={"pid": pid},
            bot_db=settings.database_path)
    except Exception:
        pass
    await _clear_flow(update, context)
    status = product.get("panel_status") or ""
    counts = {c["panel_status"]: c
              for c in await catalog_status_counts(settings.database_path)}
    remaining = (counts.get(status) or {}).get("unmatched", 0)
    label = STATUS_FA.get(status, status)
    # Announce to the other admins (v1.5.1); failure never rolls
    # back the recorded match.
    await _announce_match(
        update, context, product, pid, remaining, status,
        moved_from=moved_from, previous_pid=previous_pid)
    heading = "تطبیق جابه‌جا شد" if moved_from else "تطبیق ثبت شد"
    text = (
        f"✅ <b>{heading}</b>\n\n"
        f"{escape(_short(product.get('title'), 140))} — {_product_id_label(product)}\n"
        f"https://basalam.com/p/{pid}\n\n"
        f"در وضعیت «{label}» هنوز {fa_num(remaining)} کالای بدون تطبیق مانده است."
    )
    rows = []
    if remaining > 0 and status in STATUS_FA:
        rows.append([InlineKeyboardButton(
            "⏭ کالای بعدی", callback_data=f"products:next:{status}")])
    if origin == "order" and back_cb:
        rows.append([InlineKeyboardButton(
            "▶ بازگشت به سفارش", callback_data=back_cb)])
    rows.append([InlineKeyboardButton("🗂 محصولات", callback_data="products:home")])
    rows.append([InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    kb = InlineKeyboardMarkup(rows)
    if is_photo_message(query.message):
        await delete_message_quietly(query.message)
        await query.message.reply_text(text, reply_markup=kb, parse_mode="HTML")
    else:
        await query.edit_message_text(text, reply_markup=kb, parse_mode="HTML")
    return ConversationHandler.END


async def products_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _finish_match(update, context, move=False)


async def products_move(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    # Legacy «جابه‌جایی» button (pre-v1.14.2 cards): no transfer —
    # _finish_match records a duplicate case instead.
    return await _finish_match(update, context, move=True)


async def products_dup(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    return await _finish_match(update, context, move=True)


async def products_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    await _clear_flow(update, context)
    query = getattr(update, "callback_query", None)
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🗂 محصولات", callback_data="products:home")],
        [InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
    ])
    if query is not None:
        answer_query(query)
        await _edit_or_send(query, "لغو شد.", kb)
    else:
        await update.message.reply_text("لغو شد.", reply_markup=kb)
    return ConversationHandler.END


async def products_orphan_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """Confirm/move/cancel tapped with NO live ConversationHandler
    (bot restarted mid-flow, v1.5.1). Registered right after the
    conversation: when a conversation is active it claims these
    callbacks first; otherwise this DB-backed path resumes the
    flow — or answers helpfully when it expired, never silence."""
    query = update.callback_query
    data = query.data or ""
    if data == "products:cancel":
        if not is_products_allowed(update, context):
            answer_query(query)
            await query.message.reply_text(_REFUSAL)
            return ConversationHandler.END
        flow, expired = await _load_flow(update, context)
        if not flow or expired:
            await _clear_flow(update, context)
            answer_query(query)
            await query.message.reply_text(EXPIRED_TEXT)
            return ConversationHandler.END
        return await products_cancel(update, context)
    if data.startswith("products:move:"):
        return await products_move(update, context)
    if data.startswith("products:dup:"):
        return await products_dup(update, context)
    return await products_confirm(update, context)


async def products_pending_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Text routing after a restart (v1.5.1): an admin with a live
    awaiting_link flow in the DB has their next text treated as the
    Basalam link, exactly as the in-memory conversation would.
    Everyone else (and awaiting_confirm, where text is not part of
    the flow) falls through to the normal text menu."""
    if is_products_allowed(update, context):
        flow, expired = await _load_flow(update, context)
        if flow and flow.get("stage") == "awaiting_link":
            if expired:
                await _clear_flow(update, context)
                await update.message.reply_text(EXPIRED_TEXT)
                return
            await products_link_received(update, context)
            return
    from handlers.text_menu import text_menu_handler
    await text_menu_handler(update, context)


async def products_pending_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    """/cancel with no live conversation (after a restart): clear
    the DB flow if one exists, else explain it expired."""
    if not is_products_allowed(update, context):
        from handlers.menu import unknown_command
        await unknown_command(update, context)
        return ConversationHandler.END
    flow, expired = await _load_flow(update, context)
    if not flow or expired:
        await _clear_flow(update, context)
        await update.message.reply_text(EXPIRED_TEXT)
        return ConversationHandler.END
    return await products_cancel(update, context)


def products_conversation() -> ConversationHandler:
    return ConversationHandler(
        entry_points=[
            CallbackQueryHandler(
                products_link_entry,
                pattern=r"^products:(link|orderlink):"),
            # v1.14.0: suggestion pick enters the same confirm flow.
            CallbackQueryHandler(
                products_pick_entry,
                pattern=r"^products:pick:"),
        ],
        states={
            WAIT_LINK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND,
                               products_link_received),
                CallbackQueryHandler(products_cancel,
                                     pattern=r"^products:cancel$"),
            ],
            WAIT_CONFIRM: [
                CallbackQueryHandler(products_confirm,
                                     pattern=r"^products:confirm:\d+$"),
                CallbackQueryHandler(products_move,
                                     pattern=r"^products:(move|dup):\d+$"),
                CallbackQueryHandler(products_cancel,
                                     pattern=r"^products:cancel$"),
            ],
        },
        fallbacks=[CommandHandler("cancel", products_cancel)],
        conversation_timeout=_LINK_TIMEOUT,
    )
