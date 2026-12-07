"""Reorder suggestions (v1.5): /reorder — from Basalam (javaheri_masih)
by sales speed and stock.

DB-first, v1.1.1 (audit M13): the old handler did a LIVE per-product
Basalam stock lookup BEFORE replying, breaking the DB-first rule.
Now it replies instantly from the cached Digikala stock (the source
is labelled in the text) and caps the list at 5 (Design C).
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from basalam_client import SHOP as BASALAM_SHOP
from basalam_client import BasalamClient
from config import settings
from db import freshness_line, list_products_cache
from handlers.format import (
    PAGE_SIZE, breadcrumb, card, empty_state, home_row, kv, remember_view,
)
from utils import fa_num


async def reorder_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    products = await list_products_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    remember_view(context, "reorder", 0)
    kb = InlineKeyboardMarkup([home_row()])
    if not products:
        await update.message.reply_text(
            empty_state("🛒", "سفارش مجدد", "هنوز کالایی در دیتابیس نیست — دکمه به‌روزرسانی را بزن.", fresh),
            reply_markup=kb, parse_mode="HTML")
        return
    basalam = BasalamClient(mock_mode=settings.mock_mode, api_key=settings.basalam_api_key)
    # Cached stock only — no live Basalam lookup before replying.
    sales = [{
        "product_id": p["product_id"], "title": p["title"],
        "sales_per_day": p.get("sales_per_day") or 0, "stock": p.get("stock") or 0,
    } for p in products]
    suggestions = (await basalam.suggest_reorder(sales))[:PAGE_SIZE]
    if not suggestions:
        await update.message.reply_text(
            card("🛒", "سفارش مجدد",
                 lines=["فعلاً چیزی برای سفارش مجدد پیشنهاد نمی‌شود؛ موجودی‌ها کافی است."],
                 fresh=fresh, crumb=breadcrumb("home", "سفارش مجدد")),
            reply_markup=kb, parse_mode="HTML")
        return
    lines = []
    for s in suggestions:
        lines.append(f"• <b>{escape(s['title'][:28])}</b>")
        lines.append(f"  {kv('موجودی دیجی‌کالا (ذخیره‌شده)', fa_num(s['stock']))}")
        lines.append(f"  {kv('فروش روزانه', fa_num(round(float(s['sales_per_day'] or 0), 1)))}")
        lines.append(f"  {kv('پیشنهاد سفارش', f'{fa_num(s['suggested_qty'])} عدد از باسلام (فروشگاه {BASALAM_SHOP}) — حدود {fa_num(s['days_left'])} روز موجودی مانده')}")
    await update.message.reply_text(
        card("🛒", "پیشنهاد سفارش مجدد از باسلام", lines=lines, fresh=fresh,
             crumb=breadcrumb("home", "سفارش مجدد")),
        reply_markup=kb, parse_mode="HTML")
