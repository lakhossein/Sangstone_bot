"""«🖼 عکس‌های مشکل‌دار» (v1.23.0, park retakes v1.24.0,
stock+reason filters v1.26.0) — problematic Basalam photos.

Seller 2026-12-22: score every Basalam javaheri_masih photo 0..1 for
main-photo suitability (canonical basalam_photo_scores), pick the
best per product, and show the products where NO photo is acceptable
so they can be retaken. Managers + Milad (stock chat) see the list;
other non-managers never see or reach it (access_gate + in-handler
check). Milad stays a non-manager and Basalam-only: no Digikala
code/status/link is rendered for non-managers (v1.26.0 leak fix —
the match line is manager-only now).

v1.26.0 (seller 2026-12-31): two combinable filter dimensions so a
retake round can be planned by stock and by exact problem —
  stock:  همه موجودی‌ها | زیر ۵ | دقیقاً ۵ | بالای ۵
          (literal split; NULL stock only under «همه», shown نامشخص)
  reason: همه دلیل‌ها | بدون عکس | تک‌عکس | پس‌زمینه بد | دست/مدل |
          بریده/قاب‌بندی | چند کالا/شیء اضافه | کیفیت/نور |
          متن/کلاژ | عکس تازه لازم (park retakes)
Reason buckets match the best photo's reasons_json codes and overlap
(a product can count under several reasons); counts on each button
are live within the other dimension's current selection. Every item
shows Basalam stock, photo count, the main problem and a
«📷 عکس درست:» line naming the exact shot to retake.
Callback: photoissues:<stock>:<reason>:<page>; the old
photoissues:<filter>:<page> buttons in chat history still resolve
(all/nophoto/lowscore/retake mapped onto the new dimensions).

Read-only, canonical-first, worst best-score first, 5 per page.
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

STOCK_FILTERS = [("all", "همه موجودی‌ها"), ("lt5", "زیر ۵"),
                 ("eq5", "دقیقاً ۵"), ("gt5", "بالای ۵")]
REASON_FILTERS = [("all", "همه دلیل‌ها"), ("nophoto", "بدون عکس"),
                  ("single", "تک‌عکس"), ("bg", "پس‌زمینه بد"),
                  ("hand", "دست/مدل"), ("frame", "بریده/قاب‌بندی"),
                  ("multi", "چند کالا/شیء اضافه"),
                  ("quality", "کیفیت/نور"), ("text", "متن/کلاژ"),
                  ("retake", "عکس تازه لازم")]
# Old single-dimension filters (chat-history buttons + compat API).
FILTERS = [("all", "همه"), ("nophoto", "بدون عکس"),
           ("lowscore", "عکس کم‌امتیاز"),
           ("retake", "عکس تازه لازم")]
_OLD_TO_NEW = {"all": ("all", "all"), "nophoto": ("all", "nophoto"),
               "lowscore": ("all", "lowscore"),
               "retake": ("all", "retake")}

# Reason bucket -> best-photo reasons_json codes (overlap allowed).
BUCKET_CODES = {
    "bg": ("background_not_white", "background_busy",
           "shadow_gradient"),
    "hand": ("hand_or_model", "skin_tones"),
    "frame": ("cropped_or_touching_edge", "too_large_in_frame",
              "too_small_in_frame", "off_center"),
    "multi": ("multiple_units", "unit_mismatch", "extra_objects"),
    "quality": ("blurry", "low_resolution", "reflection_risk",
                "color_cast", "dark_or_uneven_light", "not_square",
                "unreadable_file"),
    "text": ("text_or_watermark", "collage_or_frame"),
}

# The exact shot to retake, per primary bucket (priority order).
_SHOT_ORDER = ["nophoto", "single", "bg", "hand", "frame", "multi",
               "quality", "text"]
SHOT_FA = {
    "nophoto": "عکس اصلی تک‌کالا روی پس‌زمینهٔ سفید خالص + یک عکس "
               "دوم متفاوت",
    "single": "حداقل یک عکس دوم متفاوت؛ عکس اصلی تک‌کالا روی "
              "پس‌زمینهٔ سفید خالص",
    "bg": "پس‌زمینهٔ سفید خالص، بدون سایه و اشیای اطراف",
    "hand": "بدون دست و مدل؛ کالا تنها روی سطح سفید",
    "frame": "کل کالا داخل کادر مربعی با حاشیهٔ سفید؛ نه بریده، "
             "نه چسبیده به لبه",
    "multi": "فقط یک واحد کالا در عکس اصلی، روی پس‌زمینهٔ سفید خالص",
    "quality": "نور یکنواخت بدون برق‌زدگی، وضوح بالا، قاب مربعی "
               "حداقل ۶۰۰×۶۰۰",
    "text": "بدون متن، واترمارک، قاب و کلاژ؛ عکس سادهٔ کالا روی "
            "سفید",
    "generic": "عکس اصلی تک‌کالا روی پس‌زمینهٔ سفید خالص، مربعی و "
               "واضح + یک عکس دوم متفاوت",
}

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


def _base_sql(has_park: bool) -> str:
    """Unified problem-photo set: unregistrable-tagged products plus
    park retakes not already tagged (is_retake=1 only for the park
    branch, so retakes appear under همه دلیل‌ها + عکس تازه لازم only).
    Stock comes from basalam_products.stock (NULL stays NULL)."""
    park_join = park_cols = park_union = ""
    if has_park:
        park_join = (
            " LEFT JOIN basalam_registration_park_tags pk"
            " ON pk.pid=b.pid AND pk.active=1"
            " AND pk.reason_category='needs_new_photo'")
        park_cols = ", pk.detail_fa AS park_detail," \
                    " pk.needed_fa AS park_needed"
        park_union = """
            UNION ALL
            SELECT b.pid, b.title, b.url, b.photo_count,
                   b.main_photo_id, b.best_score,
                   ph.url AS best_photo_url, s.reasons_json,
                   m.dkp AS match_dkp, dk.panel_status AS dk_status,
                   pk.detail_fa AS park_detail,
                   pk.needed_fa AS park_needed,
                   COALESCE(pk.best_score, b.best_score, -1)
                     AS sort_score,
                   p.stock AS stock, 1 AS is_retake
            FROM basalam_registration_park_tags pk
            JOIN v_basalam_product_photo_best b ON b.pid = pk.pid
            JOIN basalam_products p ON p.pid = b.pid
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
    else:
        park_cols = ", NULL AS park_detail, NULL AS park_needed"
    return f"""
        SELECT b.pid, b.title, b.url, b.photo_count,
               b.main_photo_id, b.best_score,
               ph.url AS best_photo_url, s.reasons_json,
               m.dkp AS match_dkp, dk.panel_status AS dk_status
               {park_cols},
               COALESCE(t.best_score, -1) AS sort_score,
               p.stock AS stock, 0 AS is_retake
        FROM basalam_product_photo_tags t
        JOIN v_basalam_product_photo_best b ON b.pid = t.pid
        JOIN basalam_products p ON p.pid = b.pid
        LEFT JOIN basalam_photos ph ON ph.id = b.main_photo_id
        LEFT JOIN basalam_photo_scores s
               ON s.photo_id = b.main_photo_id
        LEFT JOIN matches m
               ON m.basalam_pid = b.pid AND m.deleted_at IS NULL
        LEFT JOIN dk_products dk ON dk.dkp = m.dkp
        {park_join}
        WHERE t.tag='digikala_photo_unregistrable' AND t.active=1
        {park_union}"""


def _stock_pred(key: str) -> str:
    return {
        "all": "1=1",
        "lt5": "x.stock IS NOT NULL AND x.stock < 5",
        "eq5": "x.stock = 5",
        "gt5": "x.stock > 5",
    }[key]


def _reason_pred(key: str) -> str:
    if key == "all":
        return "1=1"
    if key == "retake":
        return "x.is_retake = 1"
    if key == "nophoto":
        return "x.is_retake = 0 AND COALESCE(x.photo_count, 0) = 0"
    if key == "single":
        return "x.is_retake = 0 AND x.photo_count = 1"
    if key == "lowscore":  # old filter: tagged, has photos
        return "x.is_retake = 0 AND COALESCE(x.photo_count, 0) > 0"
    codes = BUCKET_CODES[key]  # fixed internal codes only
    likes = " OR ".join(
        f"x.reasons_json LIKE '%\"{c}\"%' " for c in codes)
    return f"x.is_retake = 0 AND ({likes})"


def _norm(stock: str, reason: str) -> tuple[str, str]:
    if stock not in dict(STOCK_FILTERS):
        stock = "all"
    if reason not in dict(REASON_FILTERS) and reason != "lowscore":
        reason = "all"
    return stock, reason


def photo_filter_counts(stock: str = "all", reason: str = "all",
                        db=None) -> dict:
    """Live counts: stock buttons within the current reason, reason
    buttons within the current stock, current total, grand total.
    One aggregate scan over the unified set."""
    stock, reason = _norm(stock, reason)
    own = db is None
    db = db or _connect()
    try:
        base = _base_sql(_has_park_table(db))
        cols, names = [], []
        for key, _lbl in STOCK_FILTERS:
            cols.append(
                f"SUM(CASE WHEN ({_stock_pred(key)}) AND "
                f"({_reason_pred(reason)}) THEN 1 ELSE 0 END)")
            names.append(f"stock_{key}")
        for key, _lbl in REASON_FILTERS:
            cols.append(
                f"SUM(CASE WHEN ({_stock_pred(stock)}) AND "
                f"({_reason_pred(key)}) THEN 1 ELSE 0 END)")
            names.append(f"reason_{key}")
        cols.append(
            f"SUM(CASE WHEN ({_stock_pred(stock)}) AND "
            f"({_reason_pred(reason)}) THEN 1 ELSE 0 END)")
        names.append("total")
        cols.append("COUNT(*)")
        names.append("grand")
        select = ", ".join(f"COALESCE({c}, 0) AS {n}"
                           for c, n in zip(cols, names))
        row = db.execute(
            f"SELECT {select} FROM ({base}) x").fetchone()
        return {
            "stock": {k: int(row[f"stock_{k}"])
                      for k, _ in STOCK_FILTERS},
            "reason": {k: int(row[f"reason_{k}"])
                       for k, _ in REASON_FILTERS},
            "total": int(row["total"]),
            "grand": int(row["grand"]),
        }
    finally:
        if own:
            db.close()


def photo_issue_counts(db=None) -> dict:
    """Legacy aggregate (preflight + any old caller)."""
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


def list_photo_issues(stock: str = "all", reason="all", page: int = 0,
                      page_size: int = PAGE_SIZE, db=None):
    """(rows, total, counts) — worst best-score first; no-photo first
    inside «همه دلیل‌ها» (score NULL sorts as -1).
    Compat: list_photo_issues(old_filter, page) still works."""
    if isinstance(reason, int):  # old (filter, page) call
        page = int(reason)
        stock, reason = _OLD_TO_NEW.get(stock, ("all", "all"))
    stock, reason = _norm(stock, reason)
    own = db is None
    db = db or _connect()
    try:
        counts = photo_filter_counts(stock, reason, db=db)
        base = _base_sql(_has_park_table(db))
        rows = db.execute(
            f"""SELECT * FROM ({base}) x
                WHERE ({_stock_pred(stock)}) AND ({_reason_pred(reason)})
                ORDER BY x.sort_score ASC, x.pid ASC
                LIMIT ? OFFSET ?""",
            (page_size, page * page_size)).fetchall()
        return [dict(r) for r in rows], counts["total"], counts
    finally:
        if own:
            db.close()


def _codes(row: dict) -> list:
    try:
        codes = json.loads(row.get("reasons_json") or "[]")
    except Exception:
        codes = []
    return codes if isinstance(codes, list) else []


def _reasons_fa(row: dict) -> str:
    if not row.get("photo_count"):
        return REASON_FA["no_photo"]
    codes = [c for c in _REASON_ORDER if c in _codes(row)]
    if not codes:
        return "امتیاز بهترین عکس زیر حد قابل‌قبول است"
    return "، ".join(REASON_FA.get(c, c) for c in codes[:3])


def _shot_fa(row: dict) -> str:
    """Exact retake shot: park instruction wins, else primary bucket
    in priority order, else the generic correct shot."""
    if row.get("park_needed"):
        return row["park_needed"]
    count = row.get("photo_count") or 0
    if count == 0:
        return SHOT_FA["nophoto"]
    if count == 1:
        return SHOT_FA["single"]
    codes = set(_codes(row))
    for bucket in _SHOT_ORDER[2:]:
        if codes & set(BUCKET_CODES[bucket]):
            return SHOT_FA[bucket]
    return SHOT_FA["generic"]


def render_photo_issues(stock: str = "all", reason="all", page: int = 0,
                        manager: bool = False):
    """(text, keyboard). Compat: render_photo_issues(old_filter, page).
    manager=False (Milad) renders Basalam-only: no Digikala line."""
    if isinstance(reason, int):  # old (filter, page) call
        page = int(reason)
        stock, reason = _OLD_TO_NEW.get(stock, ("all", "all"))
    stock, reason = _norm(stock, reason)
    rows, total, counts = list_photo_issues(stock, reason, page)
    pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
    page = max(0, min(page, pages - 1))
    if page and not rows:
        rows, total, counts = list_photo_issues(stock, reason, page)
    stock_label = dict(STOCK_FILTERS)[stock]
    reason_label = dict(REASON_FILTERS).get(reason, "عکس کم‌امتیاز")
    lines = [
        "🖼 <b>عکس‌های مشکل‌دار</b>",
        "کالاهایی که هیچ عکس باسلامشان برای عکس اصلی قابل‌قبول نیست "
        "یا عکس تازهٔ مشخص لازم دارند؛ بدترین امتیاز اول. "
        "یک کالا ممکن است در چند دلیل شمرده شود.",
        f"• مجموع همه: {fa_num(counts['grand'])} کالا",
        f"• موجودی باسلام: {stock_label} — دلیل: {reason_label} "
        f"({fa_num(total)} کالا)",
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
        stock_val = row.get("stock")
        lines.append("• موجودی باسلام: "
                     + (fa_num(stock_val) if stock_val is not None
                        else "نامشخص"))
        if row.get("photo_count"):
            pct = round((row.get("best_score") or 0) * 100)
            lines.append(
                f"• تعداد عکس: {fa_num(row['photo_count'])} — "
                f"بهترین عکس: {fa_num(pct)}٪")
            if row.get("best_photo_url"):
                lines.append(
                    "• <a href=\""
                    f"{escape(row['best_photo_url'], quote=True)}\">"
                    "دیدن بهترین عکس فعلی</a>")
        else:
            lines.append("• تعداد عکس: ۰ — بدون عکس")
        if row.get("park_detail"):
            lines.append(
                f"• مشکل اصلی: {escape(row['park_detail'])}")
        else:
            lines.append(f"• مشکل اصلی: {_reasons_fa(row)}")
        lines.append(f"• 📷 عکس درست: {escape(_shot_fa(row))}")
        if manager and row.get("match_dkp"):
            status = f" — {escape(row['dk_status'])}" \
                if row.get("dk_status") else ""
            lines.append(f"• دیجی‌کالا: {escape(str(row['match_dkp']))}"
                         f"{status}")
        lines.append("")
    lines.append(page_text(page + 1, pages, total))

    def _btn(label, count, active, cb):
        return InlineKeyboardButton(
            ("✅ " if active else "") + f"{label} ({fa_num(count)})",
            callback_data=cb)

    stock_btns = [
        _btn(lbl, counts["stock"][key], key == stock,
             f"photoissues:{key}:{reason}:0")
        for key, lbl in STOCK_FILTERS]
    reason_btns = [
        _btn(lbl, counts["reason"][key], key == reason,
             f"photoissues:{stock}:{key}:0")
        for key, lbl in REASON_FILTERS]
    kb_rows = [stock_btns[:2], stock_btns[2:]]
    kb_rows += [reason_btns[i:i + 2]
                for i in range(0, len(reason_btns), 2)]
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶",
            callback_data=f"photoissues:{stock}:{reason}:{page-1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی",
            callback_data=f"photoissues:{stock}:{reason}:{page+1}"))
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
    text, kb = render_photo_issues(
        "all", "all", 0, manager=is_manager(update, context))
    await update.message.reply_text(text, reply_markup=kb,
                                    parse_mode="HTML",
                                    disable_web_page_preview=True)


def parse_callback(data: str) -> tuple[str, str, int]:
    """New photoissues:<stock>:<reason>:<page> and old
    photoissues:<filter>:<page> (chat-history buttons)."""
    parts = (data or "").split(":")
    stock, reason, page = "all", "all", 0
    if len(parts) >= 4:
        stock, reason = parts[1], parts[2]
        try:
            page = int(parts[3])
        except ValueError:
            page = 0
    elif len(parts) == 3:
        stock, reason = _OLD_TO_NEW.get(parts[1], ("all", "all"))
        try:
            page = int(parts[2])
        except ValueError:
            page = 0
    stock, reason = _norm(stock, reason)
    return stock, reason, max(0, page)


async def photo_issues_callback(update: Update,
                                context: ContextTypes.DEFAULT_TYPE) -> None:
    query = update.callback_query
    answer_query(query)
    if await _deny(update, context):
        return
    stock, reason, page = parse_callback(query.data or "")
    text, kb = render_photo_issues(
        stock, reason, page, manager=is_manager(update, context))
    try:
        await query.edit_message_text(text, reply_markup=kb,
                                      parse_mode="HTML",
                                      disable_web_page_preview=True)
    except Exception:
        await query.message.reply_text(text, reply_markup=kb,
                                       parse_mode="HTML",
                                       disable_web_page_preview=True)
