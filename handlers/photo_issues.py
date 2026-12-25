"""«🖼 عکس‌های مشکل‌دار» (v1.23.0, park retakes v1.24.0) — problematic Basalam photos for Milad.

Seller 2026-12-22: score every Basalam javaheri_masih photo 0..1 for
Digikala main-photo suitability (digikala/score_basalam_photos.py,
canonical basalam_photo_scores), pick the best per product as the
main-photo candidate (basalam_product_main_photo), and show Milad the
products where NO photo is acceptable — including no-photo products as
a separate reason — so he can retake them. Managers see the same list;
other non-managers never see or reach it (access_gate + in-handler
check). Milad stays a non-manager; the disabled stock-confirmation
flow is untouched.

Read-only, canonical-first, indexed queries (worst best-score first),
5 items per page, one block per item (readability rules v1.13.0).
"""
from __future__ import annotations

import json
import sqlite3
from dbconn import connect_sync
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

from canonical_sync import canonical_path, readonly_uri
from handlers.access import chat_id_of, is_manager, platform_of
from handlers.format import answer_query, page_text
from admins import is_stock_chat
from utils import fa_num

PHOTO_ISSUES_BUTTON = "🖼 عکس‌های مشکل‌دار"
PAGE_SIZE = 5
FILTERS = [("all", "همه"), ("nophoto", "بدون عکس"),
           ("lowscore", "عکس کم‌امتیاز"),
           ("retake", "عکس تازه لازم")]

REASON_FA = {
    "no_photo": "بدون عکس",
    "unreadable_file": "فایل عکس خوانا نیست",
    "background_not_white": "پس‌زمینه سفید خالص نیست",
    "background_busy": "پس‌زمینه شلوغ/ناهمگون است",
    "shadow_gradient": "سایه یا گرادیان در پس‌زمینه",
    "hand_or_model": "دست یا مدلینگ در عکس",
    "skin_tones": "رنگ پوست/دست دیده می‌شود",
    "text_or_watermark": "متن/واترمارک/قاب احتمالی",
    "collage_or_frame": "کلاژ یا قاب‌بندی احتمالی",
    "extra_objects": "شیء اضافه کنار کالا",
    "cropped_or_touching_edge": "کالا بریده یا چسبیده به لبه کادر",
    "too_small_in_frame": "کالا در کادر کوچک است",
    "too_large_in_frame": "کالا بیش از حد قاب را پر کرده",
    "off_center": "کالا وسط کادر نیست",
    "multiple_units": "چند واحد/چند کالا در یک عکس",
    "unit_mismatch": "تعداد واحد با عنوان نمی‌خواند",
    "blurry": "عکس تار/کم‌وضوح است",
    "low_resolution": "رزولوشن کمتر از ۶۰۰×۶۰۰",
    "not_square": "قاب مربعی نیست",
    "reflection_risk": "بازتاب شدید/برق‌زدگی احتمالی",
    "color_cast": "ته‌رنگ نور/رنگ غیرطبیعی",
    "dark_or_uneven_light": "نور کم یا ناهمگون",
}

# Reasons that matter most for a retake, shown first.
_REASON_ORDER = ["no_photo", "unreadable_file", "hand_or_model",
                 "multiple_units", "unit_mismatch",
                 "cropped_or_touching_edge", "text_or_watermark",
                 "collage_or_frame", "extra_objects", "background_busy",
                 "shadow_gradient", "blurry", "low_resolution",
                 "too_small_in_frame", "off_center", "reflection_risk",
                 "background_not_white", "skin_tones", "not_square",
                 "color_cast", "dark_or_uneven_light",
                 "too_large_in_frame"]


def can_see_photo_issues(update, context) -> bool:
    """Managers + Milad (stock chat) only — independent of the disabled
    stock-confirmation flow."""
    if is_manager(update, context):
        return True
    return is_stock_chat(platform_of(context), chat_id_of(update))


def _connect():
    db = connect_sync(readonly_uri(canonical_path()), uri=True)
    db.row_factory = sqlite3.Row
    return db


def _has_park_table(db) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' "
        "AND name='basalam_registration_park_tags'").fetchone() is not None


def photo_issue_counts(db=None) -> dict:
    own = db is None
    db = db or _connect()
    try:
        row = db.execute(
            """SELECT
                 SUM(CASE WHEN reason='no_photo' THEN 1 ELSE 0 END)
                   AS nophoto,
                 SUM(CASE WHEN reason='best_below_threshold'
                          THEN 1 ELSE 0 END) AS lowscore
               FROM basalam_product_photo_tags
               WHERE tag='digikala_photo_unregistrable' AND active=1"""
            ).fetchone()
        nophoto = int(row["nophoto"] or 0)
        lowscore = int(row["lowscore"] or 0)
        # Parked needs-new-photo products (batch 276): high score but
        # no usable angle/unit photo — Milad retakes these too. Count
        # only those not already in the unregistrable list (no double).
        retake = 0
        if _has_park_table(db):
            retake = int(db.execute(
                """SELECT COUNT(*) FROM basalam_registration_park_tags pk
                   WHERE pk.active=1
                     AND pk.reason_category='needs_new_photo'
                     AND NOT EXISTS (
                       SELECT 1 FROM basalam_product_photo_tags t
                       WHERE t.pid=pk.pid AND t.active=1
                         AND t.tag='digikala_photo_unregistrable')"""
                ).fetchone()[0])
        return {"all": nophoto + lowscore + retake,
                "nophoto": nophoto, "lowscore": lowscore,
                "retake": retake}
    finally:
        if own:
            db.close()


def list_photo_issues(filter_key: str = "all", page: int = 0,
                      page_size: int = PAGE_SIZE, db=None):
    """(rows, total, counts) — worst best-score first; no-photo first
    inside «همه» (score NULL sorts as -1)."""
    own = db is None
    db = db or _connect()
    try:
        counts = photo_issue_counts(db)
        total = counts.get(filter_key, counts["all"])
        park_join = park_cols = park_union = ""
        if _has_park_table(db):
            park_join = (
                " LEFT JOIN basalam_registration_park_tags pk"
                " ON pk.pid=b.pid AND pk.active=1"
                " AND pk.reason_category='needs_new_photo'")
            park_cols = ", pk.detail_fa AS park_detail," \
                        " pk.needed_fa AS park_needed"
            if filter_key in ("all", "retake"):
                park_union = """
                UNION ALL
                SELECT b.pid, b.title, b.url, b.photo_count,
                       b.main_photo_id, b.best_score,
                       ph.url AS best_photo_url, s.reasons_json,
                       m.dkp AS match_dkp, dk.panel_status AS dk_status,
                       pk.detail_fa AS park_detail,
                       pk.needed_fa AS park_needed,
                       COALESCE(pk.best_score, b.best_score, -1)
                         AS sort_score
                FROM basalam_registration_park_tags pk
                JOIN v_basalam_product_photo_best b ON b.pid = pk.pid
                LEFT JOIN basalam_photos ph ON ph.id = b.main_photo_id
                LEFT JOIN basalam_photo_scores s
                       ON s.photo_id = b.main_photo_id
                LEFT JOIN matches m
                       ON m.basalam_pid = b.pid AND m.deleted_at IS NULL
                LEFT JOIN dk_products dk ON dk.dkp = m.dkp
                WHERE pk.active=1
                  AND pk.reason_category='needs_new_photo'
                  AND NOT EXISTS (
                    SELECT 1 FROM basalam_product_photo_tags t2
                    WHERE t2.pid=pk.pid AND t2.active=1
                      AND t2.tag='digikala_photo_unregistrable')"""
        where = {
            "all": "1=1",
            "nophoto": "t.reason='no_photo'",
            "lowscore": "t.reason='best_below_threshold'",
            # retake rows come from the UNION branch only
            "retake": "1=0",
        }.get(filter_key, "1=1")
        rows = db.execute(
            f"""SELECT * FROM (
                SELECT b.pid, b.title, b.url, b.photo_count,
                       b.main_photo_id, b.best_score,
                       ph.url AS best_photo_url,
                       s.reasons_json,
                       m.dkp AS match_dkp, dk.panel_status AS dk_status
                       {park_cols},
                       COALESCE(t.best_score, -1) AS sort_score
                FROM basalam_product_photo_tags t
                JOIN v_basalam_product_photo_best b ON b.pid = t.pid
                LEFT JOIN basalam_photos ph ON ph.id = b.main_photo_id
                LEFT JOIN basalam_photo_scores s
                       ON s.photo_id = b.main_photo_id
                LEFT JOIN matches m
                       ON m.basalam_pid = b.pid AND m.deleted_at IS NULL
                LEFT JOIN dk_products dk ON dk.dkp = m.dkp
                {park_join}
                WHERE t.tag='digikala_photo_unregistrable'
                  AND t.active=1 AND {where}
                {park_union}
                ) ORDER BY sort_score ASC, pid ASC
                LIMIT ? OFFSET ?""",
            (page_size, page * page_size)).fetchall()
        return [dict(r) for r in rows], total, counts
    finally:
        if own:
            db.close()


def _reasons_fa(row: dict) -> str:
    if not row.get("photo_count"):
        return REASON_FA["no_photo"]
    try:
        codes = json.loads(row.get("reasons_json") or "[]")
    except Exception:
        codes = []
    codes = [c for c in _REASON_ORDER if c in codes]
    if not codes:
        return "امتیاز بهترین عکس زیر حد قابل‌قبول است"
    return "، ".join(REASON_FA.get(c, c) for c in codes[:3])


def render_photo_issues(filter_key: str, page: int):
    rows, total, counts = list_photo_issues(filter_key, page)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    if page and not rows:
        rows, total, counts = list_photo_issues(filter_key, page)
    label = dict(FILTERS).get(filter_key, "همه")
    lines = [
        "🖼 <b>عکس‌های مشکل‌دار</b>",
        "کالاهایی که عکس باسلامشان برای عکس اصلی دیجی‌کالا "
        "قابل‌قبول نیست یا عکس تازهٔ مشخص لازم دارند؛ "
        "بدترین امتیاز اول.",
        f"• همه: {fa_num(counts['all'])} کالا "
        f"(بدون عکس: {fa_num(counts['nophoto'])}، "
        f"عکس کم‌امتیاز: {fa_num(counts['lowscore'])}، "
        f"عکس تازه لازم: {fa_num(counts.get('retake', 0))})",
        f"• فیلتر: {label}",
        "",
    ]
    if not rows:
        lines.append("🎉 در این فیلتر کالای مشکل‌داری نیست.")
    for i, row in enumerate(rows, start=page * PAGE_SIZE + 1):
        title = escape((row.get("title") or "بدون عنوان").strip())
        url = row.get("url") or f"https://basalam.com/p/{row['pid']}"
        lines.append(f"{fa_num(i)}. <b>{title}</b>")
        lines.append(f"• باسلام: <a href=\"{escape(url, quote=True)}\">"
                     f"{fa_num(row['pid'])}</a>")
        if row.get("photo_count"):
            pct = round((row.get("best_score") or 0) * 100)
            lines.append(
                f"• بهترین عکس: {fa_num(pct)}٪ "
                f"(از {fa_num(row['photo_count'])} عکس)")
            if row.get("best_photo_url"):
                lines.append(
                    "• <a href=\""
                    f"{escape(row['best_photo_url'], quote=True)}\">"
                    "دیدن بهترین عکس فعلی</a>")
        else:
            lines.append("• بهترین عکس: بدون عکس")
        if row.get("park_detail"):
            lines.append(
                f"• مشکل اصلی: {escape(row['park_detail'])}")
            if row.get("park_needed"):
                lines.append(
                    f"• 📷 عکس لازم: {escape(row['park_needed'])}")
        else:
            lines.append(f"• مشکل اصلی: {_reasons_fa(row)}")
        if row.get("match_dkp"):
            status = f" — {escape(row['dk_status'])}" \
                if row.get("dk_status") else ""
            lines.append(f"• دیجی‌کالا: {escape(str(row['match_dkp']))}"
                         f"{status}")
        lines.append("")
    lines.append(page_text(page + 1, pages, total))
    _btns = [
        InlineKeyboardButton(
            ("✅ " if key == filter_key else "")
            + f"{lbl} ({fa_num(counts.get(key, 0))})",
            callback_data=f"photoissues:{key}:0")
        for key, lbl in FILTERS]
    kb_rows = [_btns[:2], _btns[2:]]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶", callback_data=f"photoissues:{filter_key}:{page-1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی", callback_data=f"photoissues:{filter_key}:{page+1}"))
    if nav:
        kb_rows.append(nav)
    return "\n".join(lines).rstrip(), InlineKeyboardMarkup(kb_rows)


async def _deny(update, context) -> bool:
    if can_see_photo_issues(update, context):
        return False
    query = getattr(update, "callback_query", None)
    if query is not None:
        answer_query(query, "این بخش برای شما فعال نیست.")
    else:
        message = getattr(update, "effective_message", None)
        if message is not None:
            from handlers.access import keyboard_for_chat
            await message.reply_text(
                "این بخش برای شما فعال نیست؛ از دکمه‌های پایین استفاده کن.",
                reply_markup=keyboard_for_chat(update, context))
    return True


async def photo_issues_command(update: Update,
                               context: ContextTypes.DEFAULT_TYPE) -> None:
    if await _deny(update, context):
        return
    text, kb = render_photo_issues("all", 0)
    await update.message.reply_text(text, reply_markup=kb,
                                    parse_mode="HTML",
                                    disable_web_page_preview=True)


async def photo_issues_callback(update: Update,
                                context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    if await _deny(update, context):
        return
    parts = (query.data or "").split(":")
    filter_key = parts[1] if len(parts) > 1 else "all"
    if filter_key not in dict(FILTERS):
        filter_key = "all"
    try:
        page = int(parts[2]) if len(parts) > 2 else 0
    except ValueError:
        page = 0
    text, kb = render_photo_issues(filter_key, max(0, page))
    try:
        await query.edit_message_text(text, reply_markup=kb,
                                      parse_mode="HTML",
                                      disable_web_page_preview=True)
    except Exception:
        await query.message.reply_text(text, reply_markup=kb,
                                       parse_mode="HTML",
                                       disable_web_page_preview=True)
