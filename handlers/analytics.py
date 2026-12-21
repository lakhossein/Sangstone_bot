"""Sales analyses (v1.1.1: 10 pages) + forecast / profit / trends.

DB-first: every page reads from SQLite (filled by the background refresh
job), never from Digikala on a click. Each page shows a freshness line.

/analytics shows page 1; «بعدی/قبلی» paginates through all 10 pages:
1 خلاصه فروش، 2 فروش روزانه، 3 پرفروش‌ترین‌ها، 4 پیش‌بینی ۷ روزه،
5 پیش‌بینی ۳۰ روزه، 6 سود هر کالا، 7 کالاهای ترند، 8 موجودی و شارژ،
9 تسویه‌ها، 10 هدف ماهانه.
The search-ads page was removed in v1.1.0 (Open API 404, empty stub);
the returns page was removed in v1.1.1 (audit H10: dead-end stub, no
API route — returns live in the seller panel).

Design B, v1.1.1: no <pre> tables (label:value lines, audit H11);
lists capped at 5 (Design C); page indicator as plain text, never a
noop button (M1); chart pages DELETE the old message and send the
chart photo as the only message (audit H9 — the old code left a dead
stub «نمودار در پیام بعدی است»); page 5 chart is now the 30-day
forecast (audit H8 — it was built with the 7-day series).
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from charts import forecast_chart, get_chart_png, sales_chart
from config import settings
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, fmt_jalali, fmt_jalali_month,
    home_row, join_blocks, kv, page_text, remember_view, rich,
)
from db import (
    freshness_line,
    get_cache_meta,
    get_goal,
    list_products_cache,
    list_promotions_cache,
    list_sales_history_db,
    list_settlements_cache,
    monthly_sales_total,
)
from forecast import forecast, forecast_series
from pricing import profit_after_commission
from utils import fa_num, fmt_chart_date, fmt_rial, month_key_today

ANALYSIS_TITLES = [
    "۱. خلاصه فروش", "۲. فروش روزانه", "۳. پرفروش‌ترین‌ها", "۴. پیش‌بینی ۷ روزه",
    "۵. پیش‌بینی ۳۰ روزه", "۶. سود هر کالا", "۷. کالاهای ترند",
    "۸. موجودی و شارژ", "۹. تسویه‌ها", "۱۰. هدف ماهانه", "۱۱. سلامت سیستم", "۱۲. رویدادهای سیستم",
]
N_PAGES = len(ANALYSIS_TITLES)
STOCK_LOW_THRESHOLD = 3  # L5: threshold now labelled in the text


def _keyboard(page: int) -> InlineKeyboardMarkup:
    nav = []
    if page > 1:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"analytics:{page-1}"))
    if page < N_PAGES:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"analytics:{page+1}"))
    rows = [nav] if nav else []
    # v1.1.2 (audit P1-7, Design E jump): 9 taps to reach p.10 becomes
    # 1+1 — the jump list shows all 10 pages, 5 per page.
    rows.append([InlineKeyboardButton("📋 فهرست تحلیل‌ها", callback_data="analytics:list")])
    if page == N_PAGES:
        rows.append([InlineKeyboardButton("🎯 هدف فروش", callback_data="more:goal")])
    rows.append(home_row())
    return InlineKeyboardMarkup(rows)


def _list_keyboard(page: int) -> InlineKeyboardMarkup:
    """Jump list: all 10 analysis pages, 5 per page, single column."""
    total = (N_PAGES + 4) // 5
    page = max(1, min(total, page))
    start = (page - 1) * 5
    rows = [[InlineKeyboardButton(ANALYSIS_TITLES[i], callback_data=f"analytics:{i + 1}")]
            for i in range(start, min(start + 5, N_PAGES))]
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"analytics:list:{page - 1}"))
    if page < total:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"analytics:list:{page + 1}"))
    if nav:
        rows.append(nav)
    rows.append(home_row())
    return InlineKeyboardMarkup(rows)


def _list_text(page: int) -> str:
    return card("📊", "فهرست تحلیل‌ها",
                lines=[page_text(page, (N_PAGES + 4) // 5, N_PAGES)],
                crumb=breadcrumb("home", "تحلیل‌ها"))


async def _fresh(dataset: str = "sales_history") -> str:
    return await freshness_line(settings.database_path, dataset)


async def _page_text(page: int, context: ContextTypes.DEFAULT_TYPE) -> tuple[str, bytes | None]:
    db_path = settings.database_path
    history = await list_sales_history_db(db_path, 30)
    amounts = [float(h["amount"]) for h in history]
    f = forecast(amounts)
    products = await list_products_cache(db_path)
    fresh = await _fresh("sales_history")
    # v1.1.3: the chart-cache stamp — the sales_history meta time the
    # cached PNGs were rendered from. A stamp mismatch means "render
    # again (off-loop)"; a match means "serve the file (~1 ms)".
    _meta = await get_cache_meta(db_path, "sales_history")
    chart_stamp = _meta["last_updated_at"] if _meta else None
    crumb = breadcrumb("home", "تحلیل‌ها")
    page_line = page_text(page, N_PAGES)

    if page == 12:
        from eventlog import events_text
        return (events_text(db_path) + "\nآخرین به‌روزرسانی: زنده", None)
    if page == 11:
        from monitoring import health_text, load_snapshot
        _at, _find = load_snapshot(db_path)
        return (health_text(_find, bot_db=db_path) + f"\nآخرین به‌روزرسانی: {_at or '—'}", None)
    if page == 1:
        total = sum(amounts)
        meta = await get_cache_meta(db_path, "products_seller")
        lines = [
            kv("فروش ۳۰ روز گذشته", fmt_rial(total)),
            kv("میانگین روزانه", fmt_rial(f["avg_7d"])),
            kv("کالاهای فعال", fa_num(len(products))),
        ]
        if meta:
            lines.append(kv("کل کالاهای فروشنده", fa_num(meta["row_count"])))
        lines.append(page_line)
        return (card("📊", ANALYSIS_TITLES[0], lines=lines, fresh=fresh, crumb=crumb), None)
    if page == 2:
        # v1.1.3: serve the pre-rendered PNG (refresh round) — render
        # in a thread only on a cache miss, never in the event loop.
        # v1.1.4: chart fallback renders English too («Dec 7» ticks,
        # «Daily Sales» title) — same strings as the pre-render.
        chart = await get_chart_png(
            "sales", chart_stamp,
            lambda: sales_chart([fmt_chart_date(h["day"]) for h in history[-14:]],
                                amounts[-14:], "Daily Sales — Last 14 Days"))
        text = card("📊", ANALYSIS_TITLES[1], lines=[page_line], fresh=fresh, crumb=crumb)
        return (text, chart)
    if page == 3:
        top = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)[:PAGE_SIZE]
        blocks = []
        for i, p in enumerate(top, start=1):
            blocks.append("\n".join([
                f"<b>{fa_num(i)}. {rich(p['title'] or '—')}</b>",
                kv('فروش روزانه', fa_num(round(float(p.get('sales_per_day') or 0), 1))),
                kv('موجودی', fa_num(p.get('stock') or 0))]))
        lines = join_blocks(blocks) + ["", page_line]
        return (card("📊", ANALYSIS_TITLES[2], lines=lines, fresh=fresh, crumb=crumb), None)
    if page == 4:
        lines = [
            kv("پیش‌بینی فروش ۷ روز آینده", fmt_rial(f["total_7d"])),
            kv("میانگین روزانه", fmt_rial(f["daily_forecast"])),
            page_line,
        ]
        return (card("🔮", ANALYSIS_TITLES[3], lines=lines, fresh=fresh, crumb=crumb), None)
    if page == 5:
        # H8 fix: 30-day page now built with the 30-day series.
        # v1.1.3: cached PNG (see page 2) instead of inline rendering.
        # v1.1.4: chart fallback renders English too.
        chart = await get_chart_png(
            "forecast", chart_stamp,
            lambda: forecast_chart(amounts, forecast_series(amounts, 30), "Sales Forecast — Next 30 Days"))
        lines = [
            kv("پیش‌بینی فروش ۳۰ روز آینده", fmt_rial(f["total_30d"])),
            page_line,
        ]
        return (card("🔮", ANALYSIS_TITLES[4], lines=lines, fresh=fresh, crumb=crumb), chart)
    if page == 6:
        rows = sorted(products, key=lambda p: profit_after_commission(p["price"], p.get("cost") or 0, p.get("commission_rate") or 0.25), reverse=True)[:PAGE_SIZE]
        blocks = []
        for i, p in enumerate(rows, start=1):
            profit = profit_after_commission(p["price"], p.get("cost") or 0, p.get("commission_rate") or 0.25)
            blocks.append("\n".join([
                f"<b>{fa_num(i)}. {rich(p['title'] or '—')}</b>",
                kv('قیمت', fmt_rial(p['price'])),
                kv('سود پس از کمیسیون', fmt_rial(profit))]))
        lines = join_blocks(blocks) + ["", page_line]
        return (card("💹", ANALYSIS_TITLES[5], lines=lines, fresh=fresh, crumb=crumb), None)
    if page == 7:
        trending = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)[:3]
        blocks = ["\n".join([
            f"<b>{fa_num(i)}. {rich(p['title'] or '—')}</b>",
            kv('فروش روزانه', fa_num(round(float(p.get('sales_per_day') or 0), 1)))])
            for i, p in enumerate(trending, start=1)]
        lines = join_blocks(blocks) + ["", page_line]
        return (card("💎", ANALYSIS_TITLES[6], lines=lines, fresh=fresh, crumb=crumb), None)
    if page == 8:
        top = sorted(products, key=lambda p: p.get("stock") or 0)[:PAGE_SIZE]
        blocks = []
        for i, p in enumerate(top, start=1):
            stock = p.get("stock") or 0
            need = "⚠️ نیاز به شارژ" if stock <= STOCK_LOW_THRESHOLD else "✅ کافی"
            blocks.append("\n".join([
                f"<b>{fa_num(i)}. {rich(p['title'] or '—')}</b>",
                kv('موجودی', fa_num(stock)),
                kv('وضعیت شارژ', need)]))
        lines = join_blocks(blocks) + [
            "", f"آستانه شارژ: موجودی {fa_num(STOCK_LOW_THRESHOLD)} یا کمتر",
            page_line]
        return (card("📦", ANALYSIS_TITLES[7], lines=lines, fresh=await _fresh("products"), crumb=crumb), None)
    if page == 9:
        settlements = await list_settlements_cache(db_path)
        blocks = ["\n".join([
            f"<b>{fa_num(i)}. تسویه {fmt_jalali(s['due_date'])}</b>",
            kv('مبلغ', fmt_rial(s['amount']))])
            for i, s in enumerate(settlements[:PAGE_SIZE], start=1)]
        lines = join_blocks(blocks) if blocks else ["تسویه‌ای ثبت نشده است."]
        if len(settlements) > PAGE_SIZE:
            lines += ["", f"و {fa_num(len(settlements) - PAGE_SIZE)} تسویه دیگر"]
        lines += ["", page_line]
        return (card("💰", ANALYSIS_TITLES[8], lines=lines, fresh=await _fresh("settlements"), crumb=crumb), None)
    # page 10
    month = month_key_today()
    month_fa = fmt_jalali_month(month)
    total = await monthly_sales_total(settings.database_path, month)
    lines = [kv(f"فروش {month_fa} (ثبت‌شده)", fmt_rial(total)),
             "برای هدف شخصی خودت /goal را بزن.",
             page_line]
    return (card("🎯", ANALYSIS_TITLES[9], lines=lines, fresh=fresh, crumb=crumb), None)


async def analytics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    remember_view(context, "analytics", 1)
    text, chart = await _page_text(1, context)
    if chart:
        await update.message.reply_photo(photo=chart, caption=text, reply_markup=_keyboard(1), parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=_keyboard(1), parse_mode="HTML")


async def analytics_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data.startswith("analytics:list"):
        parts = data.split(":")
        page = int(parts[2]) if len(parts) > 2 else 1
        await _edit_text_or_caption(query, _list_text(page), _list_keyboard(page))
        return
    page = int((query.data or "analytics:1").split(":")[1])
    page = max(1, min(N_PAGES, page))
    remember_view(context, "analytics", page)
    text, chart = await _page_text(page, context)
    if chart:
        # H9 fix: delete the old message and send the chart photo as the
        # only message — no dead stub left behind.
        try:
            await query.message.delete()
        except Exception:
            pass
        await query.message.reply_photo(photo=chart, caption=text, reply_markup=_keyboard(page), parse_mode="HTML")
    else:
        # v1.1.2 (audit P0-2): the current message may be a chart PHOTO
        # (pp. 2, 5) — edit_message_text on it fails; edit the caption.
        await _edit_text_or_caption(query, text, _keyboard(page))


async def _edit_text_or_caption(query, text: str, markup) -> None:
    """Edit a message that may be text or a chart photo (v1.1.2 P0-2)."""
    msg = query.message
    if getattr(msg, "photo", None):
        try:
            await query.edit_message_caption(caption=text, reply_markup=markup, parse_mode="HTML")
            return
        except Exception:
            pass
    await query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")
