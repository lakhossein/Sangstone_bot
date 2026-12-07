"""Change price from the bot (v1.3) + smart suggestion + price-change queue.

Flow: /price -> pick product -> send new price -> confirm -> queue in DB
-> apply via DigikalaClient (mock applies instantly; live is a panel TODO)
-> result is notified. Smart suggestion: /suggest.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes, ConversationHandler, MessageHandler, filters

from config import settings
from db import (
    freshness_line,
    get_product_cache,
    list_price_changes,
    list_products_cache,
    queue_price_change,
    set_price_change_status,
)
from digikala_client import Product
from pricing import smart_price_suggestion
from utils import fa_num, fmt_toman, parse_price

SELECT_PRODUCT, ENTER_PRICE, CONFIRM = range(3)


def _to_product(row: dict) -> Product:
    return Product(
        product_id=row["product_id"], title=row["title"], price=int(row["price"] or 0),
        stock=int(row.get("stock") or 0), buybox_price=row.get("buybox_price"),
        sales_per_day=float(row.get("sales_per_day") or 0), cost=int(row.get("cost") or 0),
        commission_rate=float(row.get("commission_rate") or 0.25),
    )


async def price_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    # DB-first: the product list comes from the cache, never a live call.
    products = await list_products_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    if not products:
        await update.message.reply_text(f"💰 هنوز کالایی در دیتابیس نیست.\n\n{fresh}\nدکمه 🔄 به‌روزرسانی را بزن.")
        return ConversationHandler.END
    rows = [[InlineKeyboardButton(f"{p['title']} — {fmt_toman(p['price'])}", callback_data=f"price:{p['product_id']}")] for p in products]
    rows.append([InlineKeyboardButton("📋 صف تغییر قیمت", callback_data="price:queue")])
    rows.append([InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                 InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    await update.message.reply_text(
        f"💰 <b>کالا را برای تغییر قیمت انتخاب کن:</b>\n\n{fresh}",
        reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")
    return SELECT_PRODUCT


async def price_pick(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if query.data == "price:queue":
        changes = await list_price_changes(settings.database_path)
        if not changes:
            await query.edit_message_text("صف تغییر قیمت خالی است.")
        else:
            lines = [f"{c['product_title']}: {fmt_toman(c['old_price'])} ← {fmt_toman(c['new_price'])} — {c['status']}" for c in changes]
            await query.edit_message_text("📋 صف تغییر قیمت:\n" + "\n".join(lines))
        return ConversationHandler.END
    pid = query.data.split(":", 1)[1]
    row = await get_product_cache(settings.database_path, pid)
    if not row:
        await query.edit_message_text("کالا پیدا نشد.")
        return ConversationHandler.END
    product = _to_product(row)
    context.user_data["price_product"] = product
    suggestion = smart_price_suggestion(product.price, product.buybox_price, product.sales_per_day, product.cost)
    await query.edit_message_text(
        f"📦 {product.title}\nقیمت فعلی: {fmt_toman(product.price)}\n"
        f"💡 پیشنهاد هوشمند: {fmt_toman(suggestion.suggested_price)} — {suggestion.reason}\n\n"
        "قیمت جدید را بفرست (فقط عدد، به تومان):"
    )
    return ENTER_PRICE


async def price_entered(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    new_price = parse_price(update.message.text or "")
    if new_price is None:
        await update.message.reply_text("قیمت معتبر نیست؛ فقط عدد بفرست (مثلاً ۴۵۰۰۰۰).")
        return ENTER_PRICE
    context.user_data["price_new"] = new_price
    product = context.user_data["price_product"]
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("✅ تایید و اعمال", callback_data="price:confirm"),
         InlineKeyboardButton("❌ لغو", callback_data="price:cancel")]
    ])
    await update.message.reply_text(
        f"تایید می‌کنی؟\n📦 {product.title}\n{fmt_toman(product.price)} ← {fmt_toman(new_price)}",
        reply_markup=kb,
    )
    return CONFIRM


async def price_confirm(update: Update, context: ContextTypes.DEFAULT_TYPE) -> int:
    query = update.callback_query
    await query.answer()
    if query.data == "price:cancel":
        await query.edit_message_text("❌ تغییر قیمت لغو شد.")
        return ConversationHandler.END
    product = context.user_data["price_product"]
    new_price = context.user_data["price_new"]
    change_id = await queue_price_change(settings.database_path, query.from_user.id, product.product_id, product.title, product.price, new_price)
    client = context.bot_data["digikala"]
    try:
        result = await client.change_price(product.product_id, new_price)
        await set_price_change_status(settings.database_path, change_id, "applied")
        await query.edit_message_text(
            f"✅ قیمت اعمال شد ({result.get('mode', 'live')}):\n📦 {product.title}\n{fmt_toman(product.price)} ← {fmt_toman(new_price)}"
        )
    except Exception as exc:
        await set_price_change_status(settings.database_path, change_id, "failed")
        await query.edit_message_text(f"⚠️ تغییر قیمت انجام نشد و در صف ماند (شناسه {change_id}).\nدلیل: {exc}")
    return ConversationHandler.END


async def suggest_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    products = await list_products_cache(settings.database_path)
    fresh = await freshness_line(settings.database_path, "products")
    if not products:
        await update.message.reply_text(f"💡 هنوز کالایی در دیتابیس نیست.\n\n{fresh}")
        return
    lines = []
    for row in products:
        p = _to_product(row)
        s = smart_price_suggestion(p.price, p.buybox_price, p.sales_per_day, p.cost)
        lines.append(f"📦 {p.title}\n  فعلی: {fmt_toman(p.price)} — پیشنهاد: {fmt_toman(s.suggested_price)}\n  💡 {s.reason}")
    await update.message.reply_text("💡 پیشنهاد قیمت هوشمند:\n\n" + "\n\n".join(lines) + f"\n\n{fresh}")


async def queue_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    changes = await list_price_changes(settings.database_path)
    if not changes:
        await update.message.reply_text("صف تغییر قیمت خالی است.")
        return
    lines = [f"{c['product_title']}: {fmt_toman(c['old_price'])} ← {fmt_toman(c['new_price'])} — {c['status']}" for c in changes]
    await update.message.reply_text("📋 صف تغییر قیمت:\n" + "\n".join(lines))


def price_conversation():
    from telegram.ext import CallbackQueryHandler, CommandHandler
    return ConversationHandler(
        entry_points=[CommandHandler("price", price_command),
                      MessageHandler(filters.Regex(r"^💰 قیمت$"), price_command)],
        states={
            SELECT_PRODUCT: [CallbackQueryHandler(price_pick, pattern=r"^price:")],
            ENTER_PRICE: [MessageHandler(filters.TEXT & ~filters.COMMAND, price_entered)],
            CONFIRM: [CallbackQueryHandler(price_confirm, pattern=r"^price:(confirm|cancel)$")],
        },
        fallbacks=[CommandHandler("cancel", lambda u, c: ConversationHandler.END)],
    )
