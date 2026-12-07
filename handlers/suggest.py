"""Smart price suggestion (suggestion ONLY — v1.1.0).

/suggest computes a suggested price per product from the cached
buy-box price + sales speed. It NEVER changes a price: there is no
apply button and no write path (the live price-change endpoint was
never verified, so the whole /price change flow was removed in
v1.1.0). The reply says so explicitly.

Design B, v1.1.1: top 5 only (Design C cap), label:value lines
(Design D) — the old reply rendered the ENTIRE product list as a
<pre> table + a reasons list (audit H7, ~2,800 chars for 26 variants,
would hit the 4096-char limit as the store grows).
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, list_products_cache
from digikala_client import Product
from handlers.format import breadcrumb, card, empty_state, home_row, kv
from pricing import smart_price_suggestion
from utils import fa_num, fmt_toman

TOP_N = 5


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
            empty_state("💡", "پیشنهاد قیمت", "هنوز کالایی در دیتابیس نیست.", fresh),
            reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
        return
    scored = []
    for row in products:
        p = _to_product(row)
        s = smart_price_suggestion(p.price, p.buybox_price, p.sales_per_day, p.cost)
        scored.append((p, s))
    scored.sort(key=lambda ps: (ps[0].sales_per_day or 0), reverse=True)
    top = scored[:TOP_N]
    lines = []
    for p, s in top:
        lines.append(f"• <b>{escape(p.title[:28])}</b>")
        lines.append(f"  {kv('قیمت فعلی', fmt_toman(p.price))}")
        lines.append(f"  {kv('پیشنهاد', fmt_toman(s.suggested_price))} — {escape(s.reason)}")
    text = card(
        "💡", "پیشنهاد قیمت هوشمند",
        key=f"⚠️ فقط پیشنهاد است — قیمت هیچ کالایی تغییر نمی‌کند. (پرفروش‌ترین {fa_num(TOP_N)} کالا از {fa_num(len(products))})",
        lines=lines, fresh=fresh, crumb=breadcrumb("home", "پیشنهاد قیمت"),
    )
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup([home_row()]), parse_mode="HTML")
