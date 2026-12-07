"""Buyer questions + draft replies (drafts are DRAFTS only — nothing is
ever sent to a buyer automatically) — Design B, v1.1.1.

Card screens, max 5 questions per page, page indicator as plain text
(never a noop button). Freshness line on every screen including the
question detail (audit M8).

Audit H3 fix: choosing a draft now SENDS the chosen draft as a
SEPARATE message (so the seller can copy it) and KEEPS the question
detail with all three drafts visible — the old code edited the detail
into «✅ پیش‌نویس ۱ انتخاب شد. متن آن در پیام قبلی است» and destroyed
the draft text (there was no previous message containing it).
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_question_cache, list_questions_cache
from handlers.format import (
    answer_query,
    PAGE_SIZE, breadcrumb, card, empty_state, home_row, kv,
    page_text, remember_view,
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


def _detail_text(q: dict, fresh: str) -> str:
    product = q.get("product_title") or "—"
    drafts = drafts_for(product)
    lines = [
        kv("کالا", product),
        kv("متن سوال", (q.get("question") or "—")[:300]),
        kv("وضعیت", "بی‌پاسخ" if q.get("status") == "unanswered" else "پاسخ‌داده‌شده"),
        "",
        "<b>✍️ پیش‌نویس‌های پاسخ (فقط پیشنهاد — چیزی خودکار ارسال نمی‌شود):</b>",
    ]
    for i, d in enumerate(drafts):
        lines.append(f"<b>پیش‌نویس {fa_num(i + 1)}:</b> {escape(d)}")
    return card("❓", f"سوال {q['question_id']}", lines=lines, fresh=fresh,
                crumb=breadcrumb("home", "سوال‌ها"))


def _detail_keyboard(q: dict) -> InlineKeyboardMarkup:
    rows = [[InlineKeyboardButton(f"✍️ پیش‌نویس {fa_num(i + 1)}", callback_data=f"draft:{q['question_id']}:{i}")]
            for i in range(3)]
    rows.append([InlineKeyboardButton("📋 فهرست سوال‌ها", callback_data="q:list")])
    rows.append(home_row())
    return InlineKeyboardMarkup(rows)


def _list_text(rows: list[dict], page: int, total_pages: int, fresh: str) -> str:
    if not rows:
        return empty_state("❓", "سوال‌های مشتری", "سوال بی‌پاسخی نیست.", fresh)
    unanswered = sum(1 for q in rows if q.get("status") == "unanswered")
    lines = [f"• {escape((q.get('product_title') or '—')[:22])} — {escape((q.get('question') or '')[:20])}…"
             for q in rows]
    lines.append(page_text(page + 1, total_pages))
    return card("❓", "سوال‌های مشتری",
                key=f"<b>{fa_num(unanswered)} سوال بی‌پاسخ</b> از {fa_num(len(rows))} سوال",
                lines=lines, fresh=fresh, crumb=breadcrumb("home", "سوال‌ها"))


def _list_keyboard(rows: list[dict], page: int, has_next: bool) -> InlineKeyboardMarkup:
    # v1.1.2 (audit P2-12): list buttons now show answered/unanswered
    # status (❓/✅) so two questions on one product are distinguishable.
    kb = [[InlineKeyboardButton(
        f"{'❓' if q.get('status') == 'unanswered' else '✅'} "
        f"{(q.get('product_title') or '—')[:20]} — {(q.get('question') or '')[:18]}…",
        callback_data=f"q:{q['question_id']}",
    )] for q in rows]
    nav = []
    if page > 0:
        # RTL arrows (v1.1.2): back points right, forward points left.
        nav.append(InlineKeyboardButton("قبلی ▶", callback_data=f"q:page:{page - 1}"))
    if has_next:
        nav.append(InlineKeyboardButton("◀ بعدی", callback_data=f"q:page:{page + 1}"))
    if nav:
        kb.append(nav)
    kb.append(home_row())
    return InlineKeyboardMarkup(kb)


async def _page_rows(page: int) -> tuple[list[dict], bool, int]:
    all_rows = await list_questions_cache(settings.database_path)
    total_pages = max(1, (len(all_rows) + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, total_pages - 1))
    return all_rows[page * PAGE_SIZE:(page + 1) * PAGE_SIZE], page < total_pages - 1, total_pages


async def questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    remember_view(context, "questions", 0)
    rows, has_next, total_pages = await _page_rows(0)
    fresh = await _fresh()
    text = _list_text(rows, 0, total_pages, fresh)
    await update.message.reply_text(text, reply_markup=_list_keyboard(rows, 0, has_next), parse_mode="HTML")


async def question_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    data = query.data or ""
    if data == "q:list":
        remember_view(context, "questions", 0)
        rows, has_next, total_pages = await _page_rows(0)
        fresh = await _fresh()
        await query.edit_message_text(_list_text(rows, 0, total_pages, fresh),
                                      reply_markup=_list_keyboard(rows, 0, has_next), parse_mode="HTML")
        return
    if data.startswith("q:page:"):
        page = int(data.rsplit(":", 1)[1])
        remember_view(context, "questions", page)
        rows, has_next, total_pages = await _page_rows(page)
        fresh = await _fresh()
        await query.edit_message_text(_list_text(rows, page, total_pages, fresh),
                                      reply_markup=_list_keyboard(rows, page, has_next), parse_mode="HTML")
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
        # H3 fix: send the chosen draft as a SEPARATE message (so the
        # seller can copy it) and leave the detail message — with all
        # three drafts — untouched. Never edit the drafts away.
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
