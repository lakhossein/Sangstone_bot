"""Sales analyses (v1.1.0: 11 pages) + forecast / profit / trends.

DB-first: every page reads from SQLite (filled by the background refresh
job), never from Digikala on a click. Each page shows a freshness line.

/analytics shows page 1; «بعدی/قبلی» paginates through all 11 pages:
1 خلاصه فروش، 2 فروش روزانه، 3 پرفروش‌ترین‌ها، 4 پیش‌بینی ۷ روزه،
5 پیش‌بینی ۳۰ روزه، 6 سود هر کالا، 7 کالاهای ترند، 8 موجودی و شارژ،
9 مرجوعی‌ها (فقط ارجاع به پنل — مسیر API ندارد)، 10 تسویه‌ها، 11 هدف ماهانه.
The search-ads page was removed in v1.1.0 (Open API 404, empty stub).
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from charts import forecast_chart, sales_chart
from config import settings
from handlers.format import fmt_jalali, fmt_jalali_month, fmt_jalali_short, fmt_table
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
from utils import fa_num, fmt_toman, month_key_today

ANALYSIS_TITLES = [
    "۱. خلاصه فروش", "۲. فروش روزانه", "۳. پرفروش‌ترین‌ها", "۴. پیش‌بینی ۷ روزه",
    "۵. پیش‌بینی ۳۰ روزه", "۶. سود هر کالا", "۷. کالاهای ترند",
    "۸. موجودی و شارژ", "۹. مرجوعی‌ها", "۱۰. تسویه‌ها", "۱۱. هدف ماهانه",
]
N_PAGES = len(ANALYSIS_TITLES)


def _keyboard(page: int) -> InlineKeyboardMarkup:
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("◀️ قبلی", callback_data=f"analytics:{page-1}"))
    nav.append(InlineKeyboardButton(f"{fa_num(page)} از {fa_num(N_PAGES)}", callback_data="noop"))
    if page < N_PAGES:
        nav.append(InlineKeyboardButton("بعدی ▶️", callback_data=f"analytics:{page+1}"))
    return InlineKeyboardMarkup([
        nav,
        [InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
         InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")],
    ])


async def _fresh(dataset: str = "sales_history") -> str:
    return await freshness_line(settings.database_path, dataset)


async def _page_text(page: int, context: ContextTypes.DEFAULT_TYPE) -> tuple[str, bytes | None]:
    db_path = settings.database_path
    history = await list_sales_history_db(db_path, 30)
    amounts = [float(h["amount"]) for h in history]
    f = forecast(amounts)
    products = await list_products_cache(db_path)
    fresh = await _fresh("sales_history")
    chart = None
    if page == 1:
        total = sum(amounts)
        meta = await get_cache_meta(db_path, "products_seller")
        seller_total = f"\nکالاهای فروشنده: {fa_num(meta['row_count'])}" if meta else ""
        text = (f"<b>📊 {ANALYSIS_TITLES[0]}</b>\n"
                f"فروش ۳۰ روز گذشته: <b>{fmt_toman(total)}</b>\n"
                f"میانگین روزانه: {fmt_toman(f['avg_7d'])}\n"
                f"تعداد کالا: {fa_num(len(products))}{seller_total}\n\n{ fresh}")
        return (text, None)
    if page == 2:
        chart = sales_chart([fmt_jalali_short(h["day"]) for h in history[-14:]], amounts[-14:], "فروش روزانه — ۱۴ روز گذشته")
        return (f"<b>📊 {ANALYSIS_TITLES[1]}</b>\nنمودار فروش ۱۴ روز گذشته ضمیمه شد.\n\n{fresh}", chart)
    if page == 3:
        top = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)
        table = fmt_table(["کالا", "فروش/روز", "موجودی"],
                          [[p["title"][:20], fa_num(p.get("sales_per_day") or 0), fa_num(p.get("stock") or 0)] for p in top])
        return (f"<b>📊 {ANALYSIS_TITLES[2]}</b>\n\n{table}\n\n{fresh}", None)
    if page == 4:
        return (f"<b>🔮 {ANALYSIS_TITLES[3]}</b>\nپیش‌بینی فروش ۷ روز آینده: <b>{fmt_toman(f['total_7d'])}</b>\n"
                f"(میانگین روزانه {fmt_toman(f['daily_forecast'])})\n\n{fresh}", None)
    if page == 5:
        chart = forecast_chart(amounts, forecast_series(amounts, 7), "پیش‌بینی فروش — ۷ روز آینده")
        return (f"<b>🔮 {ANALYSIS_TITLES[4]}</b>\nپیش‌بینی فروش ۳۰ روز آینده: <b>{fmt_toman(f['total_30d'])}</b>\n"
                f"نمودار پیش‌بینی ضمیمه شد.\n\n{fresh}", chart)
    if page == 6:
        rows = []
        for p in products:
            profit = profit_after_commission(p["price"], p.get("cost") or 0, p.get("commission_rate") or 0.25)
            rows.append([p["title"][:20], fmt_toman(p["price"]), fmt_toman(profit)])
        table = fmt_table(["کالا", "قیمت", "سود پس از کمیسیون"], rows)
        return (f"<b>💹 {ANALYSIS_TITLES[5]}</b>\n\n{table}\n\n{fresh}", None)
    if page == 7:
        trending = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)[:3]
        lines = [f"💎 {escape(p['title'])} — {fa_num(p.get('sales_per_day') or 0)} در روز" for p in trending]
        return (f"<b>💎 {ANALYSIS_TITLES[6]}</b>\n" + "\n".join(lines) + f"\n\n{fresh}", None)
    if page == 8:
        lines = []
        for p in products:
            need = "⚠️ نیاز به شارژ" if (p.get("stock") or 0) <= 3 else "✅ کافی"
            lines.append(f"{escape(p['title'])} — موجودی: {fa_num(p.get('stock') or 0)} ({need})")
        return (f"<b>📦 {ANALYSIS_TITLES[7]}</b>\n" + "\n".join(lines) + f"\n\n{await _fresh('products')}", None)
    if page == 9:
        # Returns were removed in v1.1.0 (no Open API route); this page
        # now points the seller to the panel instead of showing an empty stub.
        return (f"<b>↩️ {ANALYSIS_TITLES[8]}</b>\nمرجوعی‌ها در Open API دیجی‌کالا مسیر ندارند؛ در پنل فروشنده دیده می‌شوند.\n\n{fresh}", None)
    if page == 10:
        settlements = await list_settlements_cache(db_path)
        lines = [f"{fmt_jalali(s['due_date'])}: {fmt_toman(s['amount'])}" for s in settlements]
        return (f"<b>💰 {ANALYSIS_TITLES[9]}</b>\n" + ("\n".join(lines) if lines else "تسویه‌ای ثبت نشده است.") + f"\n\n{await _fresh('settlements')}", None)
    # page 11
    month = month_key_today()
    month_fa = fmt_jalali_month(month)
    total = await monthly_sales_total(settings.database_path, month)
    return (f"<b>🎯 {ANALYSIS_TITLES[10]}</b>\nفروش {month_fa} (ثبت‌شده): {fmt_toman(total)}\n"
            f"برای هدف شخصی خودت /goal را بزن.\n\n{fresh}", None)


async def analytics_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    text, chart = await _page_text(1, context)
    if chart:
        await update.message.reply_photo(photo=chart, caption=text, reply_markup=_keyboard(1), parse_mode="HTML")
    else:
        await update.message.reply_text(text, reply_markup=_keyboard(1), parse_mode="HTML")


async def analytics_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    page = int((query.data or "analytics:1").split(":")[1])
    page = max(1, min(N_PAGES, page))
    text, chart = await _page_text(page, context)
    if chart:
        await query.message.reply_photo(photo=chart, caption=text, reply_markup=_keyboard(page), parse_mode="HTML")
        await query.edit_message_text(f"📊 {ANALYSIS_TITLES[page-1]} — نمودار در پیام بعدی است.", reply_markup=_keyboard(page))
    else:
        await query.edit_message_text(text, reply_markup=_keyboard(page), parse_mode="HTML")
