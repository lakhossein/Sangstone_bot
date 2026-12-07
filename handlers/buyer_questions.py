"""Buyer questions: list + 3 ready draft replies per question.

DB-first: questions are read from SQLite (filled by the background
refresh job), never from Digikala on a click. Drafts are ONLY shown for
the seller to choose/copy — nothing is ever sent to a buyer automatically.
"""
from __future__ import annotations

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from config import settings
from db import freshness_line, get_question_cache, list_questions_cache
from utils import fa_num

DRAFT_TEMPLATES = [
    "سلام و وقت بخیر 🌸 بله، {title} اصل است و با ضمانت اصالت ارسال می‌شود. در خدمتم برای هر سوال دیگری.",
    "سلام! {title} موجود است و ارسال آن معمولاً ۱ تا ۲ روز کاری طول می‌کشد. خوشحال می‌شوم سفارشتان را ثبت کنید.",
    "سلام و ممنون از پیامتان 🙏 درباره {title} اگر سوال دیگری دارید بفرمایید؛ با کمال میل راهنمایی می‌کنم.",
]


def drafts_for(title: str) -> list[str]:
    return [t.format(title=title) for t in DRAFT_TEMPLATES]


async def _fresh() -> str:
    return await freshness_line(settings.database_path, "questions")


async def questions_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    questions = await list_questions_cache(settings.database_path)
    fresh = await _fresh()
    if not questions:
        await update.message.reply_text(f"سوال بی‌پاسخی نیست. 🎉\n\n{fresh}")
        return
    rows = [[InlineKeyboardButton(f"{q['product_title']} — {q['question'][:30]}", callback_data=f"q:{q['question_id']}")] for q in questions]
    rows.append([InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                 InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    await update.message.reply_text(
        f"<b>❓ {len(questions)} سوال بی‌پاسخ داری:</b>\n\n{fresh}",
        reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML",
    )


async def question_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    await query.answer()
    data = query.data or ""
    if data == "q:list":
        questions = await list_questions_cache(settings.database_path)
        fresh = await _fresh()
        if not questions:
            await query.edit_message_text(f"سوال بی‌پاسخی نیست. 🎉\n\n{fresh}")
            return
        rows = [[InlineKeyboardButton(f"{q['product_title']} — {q['question'][:30]}", callback_data=f"q:{q['question_id']}")] for q in questions]
        rows.append([InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
                     InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
        await query.edit_message_text(
            f"<b>❓ {len(questions)} سوال بی‌پاسخ داری:</b>\n\n{fresh}",
            reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML",
        )
        return
    if data.startswith("draft:"):
        _, qid, idx = data.split(":")
        await query.edit_message_text(f"✅ پیش‌نویس {fa_num(int(idx)+1)} انتخاب شد. متن آن در پیام قبلی است؛ پیش از ارسال به مشتری، آن را بررسی کن.")
        return
    qid = data.split(":", 1)[1]
    q = await get_question_cache(settings.database_path, qid)
    if not q:
        await query.edit_message_text("این سوال پیدا نشد.")
        return
    drafts = drafts_for(q["product_title"])
    text = f"<b>❓ {q['question']}</b>\n📦 {q['product_title']}\n\n<b>۳ پیش‌نویس آماده:</b>\n\n" + "\n\n---\n\n".join(
        f"{fa_num(i+1)}. {d}" for i, d in enumerate(drafts)
    )
    rows = [[InlineKeyboardButton(f"انتخاب پیش‌نویس {fa_num(i+1)}", callback_data=f"draft:{qid}:{i}")] for i in range(3)]
    rows.append([InlineKeyboardButton("🔙 سوال‌ها", callback_data="q:list"),
                 InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")])
    await query.edit_message_text(text, reply_markup=InlineKeyboardMarkup(rows), parse_mode="HTML")
