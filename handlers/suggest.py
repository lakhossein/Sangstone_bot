"""Smart price suggestion (suggestion ONLY — v1.1.0).

/suggest computes a suggested price per product from the cached
buy-box price + sales speed. It NEVER changes a price: there is no
apply button and no write path (the live price-change endpoint was
never verified, so the whole /price change flow was removed in
v1.1.0). The reply says so explicitly.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_products_cache
from digikala_client import Product
from handlers.format import fmt_table, home_row, title
from pricing import smart_price_suggestion
from utils import fmt_toman


def _to_product(row: dict) -> Product:
    return Product(
        product_id=row["product_id"], title=row["title"], price=int(row["price"] or 0),
        stock=int(row.get("stock") or 0), buybox_price=row.get("buybox_price"),
        sales_per_day=float(row.get("sales_per_day") or 0), cost=int(row.get("cost") or 0),
        commission_rate=float(row.get("commission_rate") or 0.25),
    )


async def suggest_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    products = await list_products_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    if not products:
        await update.message.reply_text(
            f"{title('💡', 'پیشنهاد قیمت')}\nهنوز کالایی در دیتابیس نیست.\n\n{fresh}",
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    rows = []
    for row in products:
        p = _to_product(row)
        s = smart_price_suggestion(p.price, p.buybox_price, p.sales_per_day, p.cost)
        rows.append([p.title[:22], fmt_toman(p.price), fmt_toman(s.suggested_price)])
    table = fmt_table(["کالا", "فعلی", "پیشنهاد"], rows)
    reasons = "\n".join(
        f"• {p_title[:28]}: {reason}"
        for p_title, reason in (
            (_to_product(r).title,
             smart_price_suggestion(_to_product(r).price, _to_product(r).buybox_price,
                                    _to_product(r).sales_per_day, _to_product(r).cost).reason)
            for r in products
        )
    )
    text = (
        f"{title('💡', 'پیشنهاد قیمت هوشمند')}\n"
        f"⚠️ فقط پیشنهاد است — قیمت هیچ کالایی تغییر نمی‌کند.\n\n"
        f"{table}\n\n{reasons}\n\n{fresh}"
    )
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
