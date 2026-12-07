"""Reorder suggestions (v1.5): /reorder — from Basalam (javaheri_masih)
by sales speed and stock. DB-first: products and sales speed come from
the products cache; Basalam stock is fetched per product (live Basalam
stock lookup is still a TODO — on failure the Digikala stock from the
cache is used as a fallback so the reply is still instant).
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from basalam_client import SHOP as BASALAM_SHOP
from basalam_client import BasalamClient
from config import settings
from db import freshness_line, list_products_cache
from utils import fa_num


async def reorder_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    products = await list_products_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                                InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]])
    if not products:
        await update.message.reply_text(f"🛒 هنوز کالایی در دیتابیس نیست.\n\n{fresh}\nدکمه به‌روزرسانی را بزن.", reply_markup=kb)
        return
    basalam = BasalamClient(mock_mode=settings.mock_mode, api_key=settings.basalam_api_key)
    sales = []
    for p in products:
        try:
            stock_info = await basalam.get_stock(p["product_id"])
            stock = stock_info["stock"]
        except Exception:
            stock = p.get("stock") or 0
        sales.append({
            "product_id": p["product_id"], "title": p["title"],
            "sales_per_day": p.get("sales_per_day") or 0, "stock": stock,
        })
    suggestions = await basalam.suggest_reorder(sales)
    if not suggestions:
        await update.message.reply_text(
            f"🛒 فعلاً چیزی برای سفارش مجدد پیشنهاد نمی‌شود؛ موجودی‌ها کافی است.\n\n{fresh}", reply_markup=kb)
        return
    lines = [
        f"🛒 <b>{s['title']}</b>\n  موجودی: {fa_num(s['stock'])} — فروش روزانه: {fa_num(s['sales_per_day'])}\n"
        f"  حدود {fa_num(s['days_left'])} روز موجودی مانده — پیشنهاد سفارش: {fa_num(s['suggested_qty'])} عدد از باسلام (فروشگاه {BASALAM_SHOP})"
        for s in suggestions
    ]
    await update.message.reply_text(
        "<b>🛒 پیشنهاد سفارش مجدد از باسلام:</b>\n\n" + "\n\n".join(lines) + f"\n\n{fresh}",
        reply_markup=kb, parse_mode="HTML")
