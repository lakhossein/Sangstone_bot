"""Sales analyses (v1.1: 12 pages) + v1.4 forecast / profit / trends / ads.

DB-first: every page reads from SQLite (filled by the background refresh
job), never from Digikala on a click. Each page shows a freshness line.

/analytics shows page 1; «بعدی/قبلی» paginates through all 12 pages:
1 خلاصه فروش، 2 فروش روزانه، 3 پرفروش‌ترین‌ها، 4 پیش‌بینی ۷ روزه،
5 پیش‌بینی ۳۰ روزه، 6 سود هر کالا، 7 کالاهای ترند، 8 تبلیغات جستجو،
9 موجودی و شارژ، 10 مرجوعی‌ها، 11 تسویه‌ها، 12 هدف ماهانه.
"""
from __future__ import annotations

from datetime import date
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from charts import forecast_chart, sales_chart
from config import settings
from db import (
    freshness_line,
    get_cache_meta,
    get_goal,
    list_products_cache,
    list_promotions_cache,
    list_returns_cache,
    list_sales_history_db,
    list_search_ads_cache,
    list_settlements_cache,
    monthly_sales_total,
)
from forecast import forecast, forecast_series
from pricing import profit_after_commission
from utils import fa_num, fmt_toman

ANALYSIS_TITLES = [
    "۱. خلاصه فروش", "۲. فروش روزانه", "۳. پرفروش‌ترین‌ها", "۴. پیش‌بینی ۷ روزه",
    "۵. پیش‌بینی ۳۰ روزه", "۶. سود هر کالا", "۷. کالاهای ترند", "۸. تبلیغات جستجو",
    "۹. موجودی و شارژ", "۱۰. مرجوعی‌ها", "۱۱. تسویه‌ها", "۱۲. هدف ماهانه",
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
        chart = sales_chart([h["day"][-5:] for h in history[-14:]], amounts[-14:], "Daily sales (last 14 days)")
        return (f"<b>📊 {ANALYSIS_TITLES[1]}</b>\nنمودار فروش ۱۴ روز گذشته ضمیمه شد.\n\n{fresh}", chart)
    if page == 3:
        top = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)
        lines = [f"{escape(p['title'])} — {fa_num(p.get('sales_per_day') or 0)} در روز" for p in top]
        return (f"<b>📊 {ANALYSIS_TITLES[2]}</b>\n" + "\n".join(lines) + f"\n\n{fresh}", None)
    if page == 4:
        return (f"<b>🔮 {ANALYSIS_TITLES[3]}</b>\nپیش‌بینی فروش ۷ روز آینده: <b>{fmt_toman(f['total_7d'])}</b>\n"
                f"(میانگین روزانه {fmt_toman(f['daily_forecast'])})\n\n{fresh}", None)
    if page == 5:
        chart = forecast_chart(amounts, forecast_series(amounts, 7), "Sales forecast (7 days)")
        return (f"<b>🔮 {ANALYSIS_TITLES[4]}</b>\nپیش‌بینی فروش ۳۰ روز آینده: <b>{fmt_toman(f['total_30d'])}</b>\n"
                f"نمودار پیش‌بینی ضمیمه شد.\n\n{fresh}", chart)
    if page == 6:
        lines = []
        for p in products:
            profit = profit_after_commission(p["price"], p.get("cost") or 0, p.get("commission_rate") or 0.25)
            lines.append(f"{escape(p['title'])}\n  قیمت: {fmt_toman(p['price'])} — سود پس از کمیسیون: {fmt_toman(profit)}")
        return (f"<b>💹 {ANALYSIS_TITLES[5]}</b>\n" + "\n\n".join(lines) + f"\n\n{fresh}", None)
    if page == 7:
        trending = sorted(products, key=lambda p: p.get("sales_per_day") or 0, reverse=True)[:3]
        lines = [f"💎 {escape(p['title'])} — {fa_num(p.get('sales_per_day') or 0)} در روز" for p in trending]
        return (f"<b>💎 {ANALYSIS_TITLES[6]}</b>\n" + "\n".join(lines) + f"\n\n{fresh}", None)
    if page == 8:
        ads = await list_search_ads_cache(db_path)
        meta = await get_cache_meta(db_path, "search_ads")
        if meta and meta.get("note"):
            return (f"<b>📣 {ANALYSIS_TITLES[7]}</b>\nتبلیغات جستجو در Open API دیجی‌کالا مسیر ندارد؛ آمار آن فقط در پنل دیده می‌شود.\n\n{fresh}", None)
        if not ads:
            return (f"<b>📣 {ANALYSIS_TITLES[7]}</b>\nکمپین فعالی ثبت نشده است.\n\n{fresh}", None)
        lines = [f"📣 {escape(a['campaign'])}\n  نمایش: {fa_num(a['impressions'])} — کلیک: {fa_num(a['clicks'])} — هزینه: {fmt_toman(a['spend'])}" for a in ads]
        return (f"<b>📣 {ANALYSIS_TITLES[7]}</b>\n" + "\n\n".join(lines) + f"\n\n{fresh}", None)
    if page == 9:
        lines = []
        for p in products:
            need = "⚠️ نیاز به شارژ" if (p.get("stock") or 0) <= 3 else "✅ کافی"
            lines.append(f"{escape(p['title'])} — موجودی: {fa_num(p.get('stock') or 0)} ({need})")
        return (f"<b>📦 {ANALYSIS_TITLES[8]}</b>\n" + "\n".join(lines) + f"\n\n{await _fresh('products')}", None)
    if page == 10:
        returns = await list_returns_cache(db_path)
        meta = await get_cache_meta(db_path, "returns")
        if not returns and meta and meta.get("note"):
            return (f"<b>↩️ {ANALYSIS_TITLES[9]}</b>\nمرجوعی‌ها در Open API دیجی‌کالا مسیر ندارند؛ در پنل دیده می‌شوند.\n\n{fresh}", None)
        return (f"<b>↩️ {ANALYSIS_TITLES[9]}</b>\nتعداد مرجوعی فعال: {fa_num(len(returns))}\n\n{fresh}", None)
    if page == 11:
        settlements = await list_settlements_cache(db_path)
        lines = [f"{s['due_date']}: {fmt_toman(s['amount'])}" for s in settlements]
        return (f"<b>💰 {ANALYSIS_TITLES[10]}</b>\n" + ("\n".join(lines) if lines else "تسویه‌ای ثبت نشده است.") + f"\n\n{await _fresh('settlements')}", None)
    # page 12
    month = date.today().strftime("%Y-%m")
    goal = await get_goal(settings.database_path, 0, month)  # placeholder user; real progress in /goal
    total = await monthly_sales_total(settings.database_path, month)
    return (f"<b>🎯 {ANALYSIS_TITLES[11]}</b>\nفروش این ماه (ثبت‌شده): {fmt_toman(total)}\n"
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
