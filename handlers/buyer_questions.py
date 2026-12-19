"""Buyer questions + draft replies (drafts are DRAFTS only — nothing is
ever sent to a buyer automatically).

Readability redesign v1.13.0 (user 2026-12-20: «نحوهٔ نمایش بخش
سؤال‌های مشتری هم خیلی بده. کلا داده‌ها تو هم تو هم رفته و اصلا
خوانایی نداره»): one clear block per question — number + status
icon, product title on its own line (full, wraps), question text on
its own line truncated only at a word boundary — blank-line
separators, unanswered first / newest first, header counts over ALL
questions (not the page), short buttons «❓ سوال ۱ — <محصول>», and a
detail screen split into headed sections (کالا / متن سوال / وضعیت و
تاریخ / پیش‌نویس‌ها) with the Digikala link when the DKP is known.

Audit H3 fix (kept): choosing a draft SENDS the chosen draft as a
SEPARATE message (so the seller can copy it) and KEEPS the question
detail with all drafts visible.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_question_cache, list_questions_cache
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, empty_state, fmt_jalali_dt, home_row,
    join_blocks, kv, page_text, remember_view, rich, section,
    short_label, truncate_words,
)
from utils import fa_num

DRAFT_TEMPLATES = [
    "سلام و وقت بخیر 🌸 بله، {title} اصل است و با ضمانت اصالت ارسال می‌شود. در خدمتم برای هر سوال دیگری.",
    "سلام! {title} موجود است و ارسال آن معمولاً ۱ تا ۲ روز کاری طول می‌کشد. خوشحال می‌شوم سفارشتان را ثبت کنید.",
    "سلام و ممنون از پیامتان 🙏 درباره {title} اگر سوال دیگری دارید بفرمایید؛ با کمال میل راهنمایی می‌کنم.",
]

ANSWER_GUIDANCE = (
    "این پیش‌نویس فقط پیشنهاد است؛ قبل از ارسال، متن را با مشخصات واقعی کالا تطبیق بده. "
    "برای هر محصول تضمینی نده که مطمئن نیستی."
)


def drafts_for(title: str) -> list[str]:
    return [t.format(title=title) for t in DRAFT_TEMPLATES]


async def _fresh() -> str:
    return await freshness_line(settings.database_path, "questions")


def _sorted(rows: list[dict]) -> list[dict]:
    """Unanswered first, newest (largest id) first within each group."""
    def key(q: dict):
        qid = str(q.get("question_id") or "")
        return (0 if q.get("status") == "unanswered" else 1,
                -(int(qid) if qid.isdigit() else 0))
    return sorted(rows, key=key)


def _status_icon(q: dict) -> str:
    return "❓" if q.get("status") == "unanswered" else "✅"


def _status_fa(q: dict) -> str:
    return "بی‌پاسخ" if q.get("status") == "unanswered" else "پاسخ‌داده‌شده"


def _detail_text(q: dict, fresh: str) -> str:
    product = " ".join(str(q.get("product_title") or "—").split())
    question = " ".join(str(q.get("question") or "—").split())
    lines: list[str] = [section("🛍 کالا"), rich(product)]
    dkp = str(q.get("dkp") or "").removeprefix("DKP-").strip()
    if dkp.isdigit():
        lines.append(kv("شناسه", f"DKP-{dkp}"))
        lines.append(
            f'• لینک دیجی‌کالا: <a href="https://www.digikala.com/'
            f'product/dkp-{dkp}/">مشاهده در دیجی‌کالا</a>')
    lines += ["", section("💬 متن سوال"), rich(question),
              "", section("📌 وضعیت و تاریخ"),
              kv("وضعیت", _status_fa(q))]
    if q.get("created_at"):
        lines.append(kv("تاریخ سوال", fmt_jalali_dt(q["created_at"])))
    lines += ["", section("✍️ پیش‌نویس‌های پاسخ"),
              "فقط پیشنهاد است — چیزی خودکار برای مشتری ارسال نمی‌شود."]
    blocks = []
    for i, d in enumerate(drafts_for(product)):
        blocks.append(f"<b>پیش‌نویس {fa_num(i + 1)}</b>\n{rich(d)}")
    lines += [""] + join_blocks(blocks)
    return card("❓", "جزئیات سوال مشتری", lines=lines, fresh=fresh,
                crumb=breadcrumb("home", "سوال‌ها"))


def _detail_keyboard(q: dict) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(f"✍️ پیش‌نویس {fa_num(i + 1)}", callback_data=f"draft:{q['question_id']}:{i}")]
            for i in range(3)]
    dkp = str(q.get("dkp") or "").removeprefix("DKP-").strip()
    if dkp.isdigit():
        rows.append([InlineKeyboardButton(
            "🌐 مشاهده در دیجی‌کالا",
            url=f"https://www.digikala.com/product/dkp-{dkp}/")])
    rows.append([InlineKeyboardButton("📋 فهرست سوال‌ها", callback_data="q:list")])
    rows.append(home_row())
    return InlineKeyboardMarkup(rows)


def _list_text(rows: list[dict], page: int, total_pages: int, fresh: str,
               total_all: int | None = None,
               unanswered_all: int | None = None,
               start: int = 0) -> str:
    if not rows:
        return empty_state("❓", "سوال‌های مشتری", "سوال بی‌پاسخی نیست.", fresh)
    total_all = len(rows) if total_all is None else total_all
    unanswered_all = (sum(1 for q in rows if q.get("status") == "unanswered")
                      if unanswered_all is None else unanswered_all)
    blocks = []
    for i, q in enumerate(rows, start=start + 1):
        product = " ".join(str(q.get("product_title") or "—").split())
        question = truncate_words(q.get("question") or "—", 120)
        block = [f"<b>{fa_num(i)}. {_status_icon(q)} {_status_fa(q)}</b>",
                 rich(product),
                 f"💬 {rich(question)}"]
        if q.get("created_at"):
            block.append(f"🗓 {fmt_jalali_dt(q['created_at'])}")
        blocks.append("\n".join(block))
    lines = join_blocks(blocks)
    lines += ["", page_text(page + 1, total_pages, total_all)]
    return card("❓", "سوال‌های مشتری",
                key=(f"<b>{fa_num(unanswered_all)} سوال بی‌پاسخ</b> "
                     f"از {fa_num(total_all)} سوال"),
                lines=lines, fresh=fresh, crumb=breadcrumb("home", "سوال‌ها"))


def _list_keyboard(rows: list[dict], page: int, has_next: bool,
                   start: int = 0) -> InlineKeyboardMarkup:
    kb = []
    for i, q in enumerate(rows, start=start + 1):
        product = short_label(q.get("product_title") or "—", 26)
        kb.append([InlineKeyboardButton(
            f"{_status_icon(q)} سوال {fa_num(i)} — {product}",
            callback_data=f"q:{q['question_id']}")])
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"q:page:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"q:page:{page + 1}"))
    if nav:
        kb.append(nav)
    kb.append(home_row())
    return InlineKeyboardMarkup(kb)


async def _page_rows(page: int) -> tuple[list[dict], bool, int]:
    rows, has_next, total_pages, _total, _unans, _start = \
        await _page_rows_full(page)
    return rows, has_next, total_pages


async def _page_rows_full(page: int):
    all_rows = _sorted(await list_questions_cache(settings.database_path))
    total_pages = max(1, (len(all_rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    start = page * PAGE_SIZE
    unanswered = sum(1 for q in all_rows if q.get("status") == "unanswered")
    return (all_rows[start:start + PAGE_SIZE], page < total_pages - 1,
            total_pages, len(all_rows), unanswered, start)


async def _show_list(message_or_query, page: int, edit: bool) -> None:
    rows, has_next, total_pages, total, unans, start = \
        await _page_rows_full(page)
    fresh = await _fresh()
    text = _list_text(rows, page, total_pages, fresh,
                      total_all=total, unanswered_all=unans, start=start)
    kb = _list_keyboard(rows, page, has_next, start=start)
    if edit:
        await message_or_query.edit_message_text(
            text, reply_markup=kb, parse_mode="HTML")
    else:
        await message_or_query.reply_text(
            text, reply_markup=kb, parse_mode="HTML")


async def questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    remember_view(context, "questions", 0)
    await _show_list(update.message, 0, edit=False)


async def question_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data == "q:list":
        remember_view(context, "questions", 0)
        await _show_list(query, 0, edit=True)
        return
    if data.startswith("q:page:"):
        page = int(data.rsplit(":", 1)[1])
        remember_view(context, "questions", page)
        await _show_list(query, page, edit=True)
        return
    if data.startswith("draft:"):
        _, qid, idx = data.split(":")
        q = await get_question_cache(settings.database_path, qid)
        if not q:
            await query.edit_message_text(
                "این سوال پیدا نشد.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📋 فهرست سوال‌ها", callback_data="q:list")],
                    home_row(),
                ]))
            return
        chosen = drafts_for(q.get("product_title") or "—")[int(idx)]
        await query.message.reply_text(
            f"✅ پیش‌نویس {fa_num(int(idx) + 1)} انتخاب شد — متن آن:\n\n{escape(chosen)}\n\n<i>{escape(ANSWER_GUIDANCE)}</i>",
            parse_mode="HTML",
        )
        answer_query(query, f"پیش‌نویس {fa_num(int(idx) + 1)} انتخاب شد — متن آن در پیام جداگانه آمد")
        return
    qid = data.split(":", 1)[1]
    q = await get_question_cache(settings.database_path, qid)
    if not q:
        await query.edit_message_text(
            "این سوال پیدا نشد.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("📋 فهرست سوال‌ها", callback_data="q:list")],
                home_row(),
            ]))
        return
    remember_view(context, "question_detail", 0, qid)
    fresh = await _fresh()
    await query.edit_message_text(_detail_text(q, fresh), reply_markup=_detail_keyboard(q), parse_mode="HTML")
