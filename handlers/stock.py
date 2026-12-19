"""Restricted stock-confirmation role (v1.8.0).

Ekhtesasi 2026-12-19: a new user (Milad, Bale) whose ONLY access is
confirming stock — after a product is approved on Digikala and
before its variant is created, he sees the queue ONE product at a
time (photo, title, Digikala link, sale price), sets the stock
(default 10, ➖/➕ buttons incl. ±5, or typing the number with a
Persian/Arabic/English keyboard), may correct the price, then
confirms or says «موجودی ندارم»; the next product appears at once.
He sees exactly one button («📦 اعلام موجودی») and nothing else:
stock_gate (handler group -1) stops every other update from a
stock chat before any other handler runs. Managers keep every
feature; strangers are unchanged.

Decisions are recorded in stock_confirmations + appended to
data/stock_decisions.jsonl, announced to the 3 managers, and handed
to the Muse pipeline by the sangstone-stock-decision-sync hook,
which creates the variant with the confirmed stock/price under the
confirmed rules (like manual matches). Typed 0 is accepted as a
no-stock decision. Flow state lives in stock_flow_state (DB), so a
restart mid-card resumes the same product and numbers.
"""
from __future__ import annotations

import json
import logging
from html import escape
from pathlib import Path

from telegram import (
    InlineKeyboardButton, InlineKeyboardMarkup, KeyboardButton,
    ReplyKeyboardMarkup, Update,
)
from telegram.ext import ApplicationHandlerStop, ContextTypes

from admins import is_stock_chat, notify_admins
from config import settings
from db import (
    decide_stock_confirmation, delete_stock_flow_state,
    get_basalam_cache, get_stock_confirmation, get_stock_flow_state,
    list_pending_stock_confirmations, save_stock_flow_state,
    skip_stock_confirmation,
)
from digikala_images import cached_digikala_image_path
from handlers.format import answer_query, delete_message_quietly, is_photo_message
from utils import fa_num, fmt_rial, fmt_toman, tehran_now_jalali

logger = logging.getLogger(__name__)

STOCK_BUTTON = "📦 اعلام موجودی"
DEFAULT_STOCK = 10
MAX_STOCK = 100_000
MIN_PRICE_RIAL = 10_000
MAX_PRICE_RIAL = 10**12

STOCK_WELCOME = (
    "سلام! 👋\n"
    "دسترسی شما در این ربات فقط «📦 اعلام موجودی» است.\n"
    "هر کالایی که در دیجی‌کالا تایید شود و هنوز تنوع نداشته باشد، "
    "اینجا دانه‌دانه برایتان می‌آید تا موجودی‌اش را اعلام کنید. "
    "موجودی پیش‌فرض ۱۰ تاست؛ با دکمه‌های کم‌وزیاد یا نوشتن عدد "
    "(فارسی یا انگلیسی) می‌توانید تغییرش بدهید و قیمت فروش را هم "
    "اگر اشتباه بود اصلاح کنید."
)

_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def parse_typed_number(text: str | None) -> int | None:
    """A typed stock/price number: Persian, Arabic or English
    digits, thousands separators and spaces stripped. None when the
    text is not a plain non-negative integer."""
    cleaned = str(text or "").translate(_DIGIT_MAP).strip()
    for sep in (",", "٬", " ", "‌", "_"):
        cleaned = cleaned.replace(sep, "")
    if not cleaned.isdigit():
        return None
    return int(cleaned)


def stock_keyboard() -> ReplyKeyboardMarkup:
    """The stock user's whole menu: exactly one button."""
    return ReplyKeyboardMarkup(
        [[KeyboardButton(STOCK_BUTTON)]],
        resize_keyboard=True, is_persistent=True)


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


def is_stock_user(update, context) -> bool:
    return is_stock_chat(_platform(context), _chat_id(update))


async def stock_gate(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Group -1 gate: a stock chat may ONLY /start, /help, /cancel,
    tap «📦 اعلام موجودی», use stock: callbacks, and type a number /
    «لغو» while a card is open. Everything else is stopped here with
    the one-button keyboard — no other section, menu or alert ever
    reaches the stock user. Managers/strangers pass untouched."""
    if not is_stock_user(update, context):
        return
    query = getattr(update, "callback_query", None)
    if query is not None:
        if (query.data or "").startswith("stock:"):
            return
        answer_query(query, "دسترسی شما فقط «📦 اعلام موجودی» است.")
        raise ApplicationHandlerStop
    message = getattr(update, "effective_message", None)
    text = (getattr(message, "text", None) or "").strip()
    if text.startswith("/"):
        command = text.split()[0].split("@")[0].lower()
        if command in ("/start", "/help", "/cancel"):
            return
    elif text == STOCK_BUTTON:
        return
    elif text:
        flow = await get_stock_flow_state(
            settings.database_path, _platform(context), _chat_id(update) or 0)
        if flow and flow.get("dkp"):
            return  # typed stock/price or «لغو» — stock text handler
    if message is not None:
        try:
            await message.reply_text(
                "دسترسی شما فقط «📦 اعلام موجودی» است.",
                reply_markup=stock_keyboard())
        except Exception:
            pass
    raise ApplicationHandlerStop


# -- card rendering ---------------------------------------------------

def _toman_of_rial(rial: int) -> str:
    toman = rial / 10
    return fmt_toman(int(toman) if toman == int(toman) else toman)


async def _card_text(row: dict, selected_stock: int,
                     selected_price: int, position: int,
                     total: int) -> str:
    dkp = str(row["dkp"])
    lines = [
        f"📦 <b>اعلام موجودی</b> — محصول {fa_num(position)} از {fa_num(total)}",
        "",
        f"<b>{escape(' '.join(str(row.get('title') or '').split()))}</b>",
        f"شناسه: DKP-{dkp}",
        f'لینک دیجی‌کالا: <a href="https://www.digikala.com/product/dkp-{dkp}/">مشاهده در دیجی‌کالا</a>',
    ]
    pid = row.get("basalam_pid")
    if pid:
        basalam_title = row.get("basalam_title")
        if not basalam_title:
            cached = await get_basalam_cache(settings.database_path, int(pid))
            basalam_title = (cached or {}).get("title")
        if basalam_title:
            lines.append(
                f"در باسلام: {escape(' '.join(str(basalam_title).split()))}")
        lines.append(f'لینک باسلام: <a href="https://basalam.com/p/{int(pid)}">مشاهده در باسلام</a>')
    lines += [
        "",
        f"💰 قیمت فروش: <b>{fmt_rial(selected_price)}</b>"
        f" ({_toman_of_rial(selected_price)})",
        f"📦 موجودی انتخاب‌شده: <b>{fa_num(selected_stock)} تا</b>",
        "",
        "با دکمه‌های کم‌وزیاد موجودی را تنظیم کن، یا عدد موجودی را "
        "همین‌جا بنویس و بفرست (فارسی یا انگلیسی).",
    ]
    return "\n".join(lines)[:900].rstrip()


def _card_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("➖۵", callback_data="stock:adj:-5"),
         InlineKeyboardButton("➖۱", callback_data="stock:adj:-1"),
         InlineKeyboardButton("➕۱", callback_data="stock:adj:1"),
         InlineKeyboardButton("➕۵", callback_data="stock:adj:5")],
        [InlineKeyboardButton("✅ تایید موجودی", callback_data="stock:confirm")],
        [InlineKeyboardButton("✏️ اصلاح قیمت", callback_data="stock:price"),
         InlineKeyboardButton("❌ موجودی ندارم", callback_data="stock:nostock")],
        [InlineKeyboardButton("⏭ بعدی", callback_data="stock:skip")],
    ])


async def _current_card(update, context):
    """(row, selected_stock, selected_price, position, total) for the
    card this chat should see now, resuming persisted flow state.
    (None, ...) when the queue is empty."""
    platform, chat_id = _platform(context), _chat_id(update) or 0
    pending = await list_pending_stock_confirmations(settings.database_path)
    if not pending:
        await delete_stock_flow_state(settings.database_path, platform, chat_id)
        return None, DEFAULT_STOCK, 0, 0, 0
    flow = await get_stock_flow_state(settings.database_path, platform, chat_id)
    row = None
    if flow and flow.get("dkp"):
        for i, candidate in enumerate(pending):
            if str(candidate["dkp"]) == str(flow["dkp"]):
                row, position = candidate, i + 1
                break
    if row is None:
        row, position = pending[0], 1
        flow = None
    if flow:
        selected_stock = int(flow.get("selected_stock") or DEFAULT_STOCK)
        selected_price = int(flow.get("selected_price_rial")
                             or row["proposed_price_rial"])
        mode = flow.get("mode") or "card"
    else:
        selected_stock = DEFAULT_STOCK
        selected_price = int(row["proposed_price_rial"])
        mode = "card"
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            selected_stock, selected_price, mode)
    return row, selected_stock, selected_price, position, len(pending)


async def _send_card(message, update, context, prefix: str = "") -> None:
    row, stock, price, position, total = await _current_card(update, context)
    if row is None:
        await message.reply_text(
            (prefix + "\n\n" if prefix else "")
            + "🎉 همه محصولات اعلام موجودی شدند. محصول تازه‌ای که "
              "تایید شود، همین‌جا خبرتان می‌کنیم.",
            reply_markup=stock_keyboard(), parse_mode="HTML")
        return
    text = await _card_text(row, stock, price, position, total)
    if prefix:
        text = (prefix + "\n\n" + text)[:900].rstrip()
    kb = _card_keyboard()
    photo_path = cached_digikala_image_path(settings.data_dir(), row["dkp"])
    if photo_path is not None:
        try:
            await message.reply_photo(
                photo=Path(photo_path).read_bytes(), caption=text,
                reply_markup=kb, parse_mode="HTML")
            return
        except Exception:
            logger.warning("stock card photo send failed", exc_info=True)
    await message.reply_text(text, reply_markup=kb, parse_mode="HTML")


async def _refresh_card(query, update, context) -> None:
    """Edit the current card in place after ➖/➕ (photo caption or
    text); fall back to a fresh card message."""
    row, stock, price, position, total = await _current_card(update, context)
    if row is None:
        await _send_card(query.message, update, context)
        return
    text = await _card_text(row, stock, price, position, total)
    kb = _card_keyboard()
    try:
        if is_photo_message(query.message):
            await query.edit_message_caption(
                caption=text, reply_markup=kb, parse_mode="HTML")
        else:
            await query.edit_message_text(
                text, reply_markup=kb, parse_mode="HTML")
    except Exception:
        await _send_card(query.message, update, context)


# -- decision recording ------------------------------------------------

def _append_decision_jsonl(row: dict) -> None:
    try:
        path = settings.data_dir() / "stock_decisions.jsonl"
        path.parent.mkdir(parents=True, exist_ok=True)
        record = {
            "dkp": row.get("dkp"), "title": row.get("title"),
            "basalam_pid": row.get("basalam_pid"),
            "status": row.get("status"),
            "confirmed_stock": row.get("confirmed_stock"),
            "confirmed_price_rial": row.get("confirmed_price_rial"),
            "proposed_price_rial": row.get("proposed_price_rial"),
            "decided_by_platform": row.get("decided_by_platform"),
            "decided_by_chat_id": row.get("decided_by_chat_id"),
            "decided_at": row.get("decided_at"),
            "decision_seq": row.get("decision_seq"),
        }
        with path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        logger.warning("stock decision jsonl append failed", exc_info=True)


async def _record_decision(update, context, row: dict, status: str,
                           stock: int | None, price: int | None) -> dict | None:
    decided = await decide_stock_confirmation(
        settings.database_path, str(row["dkp"]), status, stock, price,
        _platform(context), _chat_id(update) or 0)
    if decided is None:
        return None
    _append_decision_jsonl(decided)
    await delete_stock_flow_state(
        settings.database_path, _platform(context), _chat_id(update) or 0)
    title = escape(" ".join(str(decided.get("title") or "").split()))
    if status == "confirmed":
        text = (f"📦 <b>اعلام موجودی</b>: {title} — DKP-{decided['dkp']}\n"
                f"موجودی {fa_num(stock or 0)} تا، قیمت {fmt_rial(price or 0)}")
    else:
        text = (f"📦 <b>اعلام موجودی</b>: {title} — DKP-{decided['dkp']}\n"
                "موجودی ندارد")
    notifier = context.bot_data.get("notifier")
    if notifier is not None:
        await notify_admins(notifier, text)
    return decided


# -- entry points -------------------------------------------------------

async def stock_start(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Minimal /start for the stock user: welcome + the one button."""
    await update.message.reply_text(
        STOCK_WELCOME, reply_markup=stock_keyboard(), parse_mode="HTML")


async def stock_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """«📦 اعلام موجودی» tap: show the next pending product, one by one."""
    if not is_stock_user(update, context):
        await update.message.reply_text("بخش اعلام موجودی برای شما فعال نیست.")
        return
    await _send_card(update.message, update, context)


async def stock_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    if not is_stock_user(update, context):
        # Managers keep their link-flow /cancel exactly as before.
        from handlers.products import products_pending_cancel
        await products_pending_cancel(update, context)
        return
    await delete_stock_flow_state(
        settings.database_path, _platform(context), _chat_id(update) or 0)
    await update.message.reply_text(
        "باشه؛ هر وقت آماده بودی دکمه «📦 اعلام موجودی» را بزن.",
        reply_markup=stock_keyboard())


async def stock_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    if not is_stock_user(update, context):
        await query.message.reply_text("بخش اعلام موجودی برای شما فعال نیست.")
        return
    data = query.data or ""
    platform, chat_id = _platform(context), _chat_id(update) or 0
    row, stock, price, _pos, _total = await _current_card(update, context)
    if row is None:
        await _send_card(query.message, update, context)
        return
    if data.startswith("stock:adj:"):
        try:
            delta = int(data.rsplit(":", 1)[1])
        except ValueError:
            delta = 0
        stock = max(1, min(MAX_STOCK, stock + delta))
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            stock, price, "card")
        await _refresh_card(query, update, context)
        return
    if data == "stock:confirm":
        decided = await _record_decision(
            update, context, row, "confirmed", stock, price)
        prefix = ("✅ ثبت شد: موجودی "
                  f"{fa_num(stock)} تا با قیمت {fmt_rial(price)}."
                  if decided else "این محصول قبلاً تعیین تکلیف شده بود.")
        await delete_message_quietly(query.message)
        await _send_card(query.message, update, context, prefix=prefix)
        return
    if data == "stock:nostock":
        decided = await _record_decision(
            update, context, row, "no_stock", 0, None)
        prefix = ("❌ ثبت شد: موجودی ندارد." if decided
                  else "این محصول قبلاً تعیین تکلیف شده بود.")
        await delete_message_quietly(query.message)
        await _send_card(query.message, update, context, prefix=prefix)
        return
    if data == "stock:skip":
        await skip_stock_confirmation(settings.database_path, str(row["dkp"]))
        await delete_stock_flow_state(settings.database_path, platform, chat_id)
        await delete_message_quietly(query.message)
        await _send_card(query.message, update, context,
                         prefix="⏭ به آخر صف رفت؛ بعداً دوباره می‌آید.")
        return
    if data == "stock:price":
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            stock, price, "price")
        kb = InlineKeyboardMarkup([[
            InlineKeyboardButton("لغو", callback_data="stock:cancelprice")]])
        await query.message.reply_text(
            f"✏️ قیمت فروش فعلی: <b>{fmt_rial(price)}</b> "
            f"({_toman_of_rial(price)})\n"
            "قیمت درست را به <b>ریال</b> بنویس و بفرست "
            "(عدد فارسی یا انگلیسی)؛ یا «لغو» را بزن.",
            reply_markup=kb, parse_mode="HTML")
        return
    if data == "stock:cancelprice":
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            stock, price, "card")
        await delete_message_quietly(query.message)
        await _send_card(query.message, update, context)
        return


async def stock_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Typed input while a card is open: a number sets the stock
    (0 = no-stock decision), or the price in price-edit mode.
    «لغو» returns to the card. Anything else gets a Persian hint and
    the flow stays open. Non-stock chats fall through to the normal
    text menu (this handler is registered before it)."""
    text = (update.message.text or "").strip()
    if text == STOCK_BUTTON:
        await stock_command(update, context)
        return
    if not is_stock_user(update, context):
        from handlers.products import products_pending_text
        await products_pending_text(update, context)
        return
    platform, chat_id = _platform(context), _chat_id(update) or 0
    flow = await get_stock_flow_state(settings.database_path, platform, chat_id)
    if not flow or not flow.get("dkp"):
        await update.message.reply_text(
            "دکمه «📦 اعلام موجودی» را بزن تا محصول بعدی بیاید.",
            reply_markup=stock_keyboard())
        return
    row, stock, price, _pos, _total = await _current_card(update, context)
    if row is None:
        await _send_card(update.message, update, context)
        return
    if text in ("لغو", "انصراف"):
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            stock, price, "card")
        await _send_card(update.message, update, context)
        return
    value = parse_typed_number(text)
    if (flow.get("mode") or "card") == "price":
        if value is None or not (MIN_PRICE_RIAL <= value <= MAX_PRICE_RIAL):
            await update.message.reply_text(
                "قیمت را فقط با عدد و به ریال بنویس؛ مثلاً "
                f"{fa_num(price)} — یا «لغو» را بزن.")
            return
        await save_stock_flow_state(
            settings.database_path, platform, chat_id, str(row["dkp"]),
            stock, value, "card")
        await _send_card(
            update.message, update, context,
            prefix=f"✏️ قیمت شد {fmt_rial(value)} ({_toman_of_rial(value)}). "
                   "اگر درست است «✅ تایید موجودی» را بزن.")
        return
    if value is None or value > MAX_STOCK:
        await update.message.reply_text(
            "موجودی را فقط با عدد بنویس؛ مثلاً ۱۰ یا 10. "
            "اگر موجودی نداری دکمه «❌ موجودی ندارم» را بزن.")
        return
    if value == 0:
        decided = await _record_decision(
            update, context, row, "no_stock", 0, None)
        prefix = ("❌ ثبت شد: موجودی ندارد." if decided
                  else "این محصول قبلاً تعیین تکلیف شده بود.")
        await _send_card(update.message, update, context, prefix=prefix)
        return
    await save_stock_flow_state(
        settings.database_path, platform, chat_id, str(row["dkp"]),
        value, price, "card")
    await _send_card(
        update.message, update, context,
        prefix=f"📦 موجودی شد {fa_num(value)} تا. "
               "اگر درست است «✅ تایید موجودی» را بزن.")
