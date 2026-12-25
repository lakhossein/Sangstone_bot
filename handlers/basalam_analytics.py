"""«📊 تحلیل باسلام» (v1.25.0) — Basalam-only analytics for Milad.

Seller 2026-12-22: Milad sees ONLY javaheri_masih (Basalam)
analytics — this section, the morning/weekly reports and the
capped alerts. No Digikala data is read or rendered here
(basalam_analytics.py queries basalam_* tables only). Milad +
managers only (access_gate + in-handler check, photo-issues
pattern); Milad stays a non-manager, other non-managers/strangers
are denied. Read-only canonical queries, 5 items per page, one
block per item, Persian numbers, Shamsi dates, freshness line.
The only write is the alert «دیده شد» ack.
"""
from __future__ import annotations

import sqlite3
from dbconn import connect_sync
from datetime import date
from html import escape

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

import basalam_analytics as ba
from admins import is_stock_chat
from canonical_sync import canonical_path, readonly_uri
from handlers.access import chat_id_of, is_manager, platform_of
from handlers.format import answer_query, page_text
from utils import fa_num, fmt_jalali, fmt_toman

BASALAM_ANALYTICS_BUTTON = "📊 تحلیل باسلام"
PAGE_SIZE = 5

SECTIONS = [
    ("overview", "نمای کلی فروشگاه"),
    ("best", "پرفروش‌ترین‌ها"),
    ("trend", "در حال رشد فروش"),
    ("zero", "رکود و بدون‌فروش‌ها"),
    ("stale", "قیمت راکد"),
    ("changes", "تغییر قیمت‌ها"),
    ("stock", "موجودی و اتمام آن"),
    ("discount", "تخفیف‌ها"),
    ("newremoved", "تازه‌ترین و حذف‌شده‌ها"),
    ("category", "دسته و بازه قیمت"),
    ("health", "امتیاز سلامت کالا"),
    ("quality", "کیفیت داده"),
    ("alerts", "هشدارها"),
]
SECTION_FA = dict(SECTIONS)
ALERT_FILTERS = [("new", "جدید"), ("seen", "دیده‌شده"),
                 ("resolved", "حل‌شده")]


def can_see_basalam_analytics(update, context) -> bool:
    """Managers + Milad (stock chat) only — independent of the
    disabled stock-confirmation flow."""
    if is_manager(update, context):
        return True
    return is_stock_chat(platform_of(context), chat_id_of(update))


def _connect():
    db = connect_sync(readonly_uri(canonical_path()), uri=True)
    db.row_factory = sqlite3.Row
    return db


def _freshness(db) -> str:
    row = db.execute(
        "SELECT MAX(fetched_at) FROM basalam_products").fetchone()
    dates = ba.snapshot_dates(db)
    snap = f" — اسنپ‌شات روزانه: {fmt_jalali(dates[-1])}" if dates \
        else " — اسنپ‌شات روزانه هنوز ثبت نشده است"
    return (f"آخرین به‌روزرسانی داده باسلام: "
            f"{fmt_jalali(row[0]) if row and row[0] else 'نامشخص'}"
            f"{snap}")


def _item(i: int, row, extra_lines=()) -> str:
    title = escape((row["title"] or "بدون عنوان").strip())
    url = row["url"] or f"https://basalam.com/p/{row['pid']}"
    lines = [f"{fa_num(i)}. <b>{title}</b>"]
    lines += [f"• {line}" for line in extra_lines]
    lines.append(f"• <a href=\"{escape(url, quote=True)}\">"
                 f"مشاهده در باسلام</a>")
    return "\n".join(lines)


def _nav(page_key: str, arg: str, page: int, pages: int):
    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton(
            "قبلی ▶",
            callback_data=f"basalamanalytics:{page_key}:{arg}:{page-1}"))
    if page < pages - 1:
        nav.append(InlineKeyboardButton(
            "◀ بعدی",
            callback_data=f"basalamanalytics:{page_key}:{arg}:{page+1}"))
    return nav


def _kb(page_key="menu", arg="-", page=0, pages=1, extra_rows=()):
    rows = [list(r) for r in extra_rows]
    nav = _nav(page_key, arg, page, pages)
    if nav:
        rows.append(nav)
    rows.append([InlineKeyboardButton(
        "📋 فهرست تحلیل باسلام",
        callback_data="basalamanalytics:menu:-:0")])
    return InlineKeyboardMarkup(rows)


def render_menu(db=None):
    own = db is None
    db = db or _connect()
    try:
        ov = ba.overview(db)
        _, n_alerts = ba.pending_alerts(db, "new", 0, 1) \
            if _has_alerts(db) else ([], 0)
        lines = ["📊 <b>تحلیل باسلام — جواهری مسیح</b>",
                 f"• کالای زنده: {fa_num(ov['live'])} — فروش‌دار: "
                 f"{fa_num(ov['with_sales'])} — بدون فروش: "
                 f"{fa_num(ov['zero_sales'])}",
                 f"• هشدار جدید بررسی‌نشده: {fa_num(n_alerts)}",
                 _freshness(db), "", "یک بخش را انتخاب کن:"]
        rows = []
        for key, label in SECTIONS:
            suffix = f" ({fa_num(n_alerts)})" if key == "alerts" \
                and n_alerts else ""
            rows.append([InlineKeyboardButton(
                label + suffix,
                callback_data=f"basalamanalytics:{key}:-:0")])
        return "\n".join(lines), InlineKeyboardMarkup(rows)
    finally:
        if own:
            db.close()


def _has_alerts(db) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND"
        " name='basalam_alerts'").fetchone() is not None


def render_page(page_key: str, arg: str = "-", page: int = 0, db=None):
    own = db is None
    db = db or _connect()
    try:
        if page_key == "menu" or page_key not in SECTION_FA:
            return render_menu(db)
        today = date.today()
        head = [f"📊 <b>{SECTION_FA[page_key]} — جواهری مسیح</b>",
                _freshness(db), ""]
        blocks: list[str] = []
        extra_rows = []
        pages = 1
        total = None

        if page_key == "overview":
            ov = ba.overview(db, today)
            blocks = [
                f"• کالای زنده: {fa_num(ov['live'])}"
                + (f" (اسنپ‌شات قبلی {fa_num(ov['live_yesterday'])})"
                   if ov.get("live_yesterday") is not None else ""),
                f"• فروش‌دار: {fa_num(ov['with_sales'])} — "
                f"بدون فروش: {fa_num(ov['zero_sales'])}",
                f"• مجموع فروش ثبت‌شده: {fa_num(ov['total_sales'])}"
                + (f" (تغییر نسبت به اسنپ‌شات قبلی: "
                   f"{fa_num(ov['total_sales'] - (ov['sales_yesterday'] or 0))})"
                   if ov.get("sales_yesterday") is not None else ""),
                f"• روزهای اسنپ‌شات روزانه: "
                f"{fa_num(ov['snapshot_days'])}",
                "",
                "گزارش صبحگاهی هر روز حدود ساعت ۹ و گزارش عمیق "
                "شنبه‌ها ارسال می‌شود؛ هشدار فوری حداکثر یک پیام "
                "تجمیعی در روز با حداکثر ۵ مورد است.",
            ]
        elif page_key == "best":
            total = db.execute(
                "SELECT COUNT(*) FROM basalam_products"
                " WHERE deleted_at IS NULL AND COALESCE(sales_count,0)>0"
            ).fetchone()[0]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            page = max(0, min(page, pages - 1))
            rows = db.execute(
                "SELECT * FROM basalam_products WHERE deleted_at IS NULL"
                " AND COALESCE(sales_count,0)>0"
                " ORDER BY sales_count DESC, pid LIMIT ? OFFSET ?",
                (PAGE_SIZE, page * PAGE_SIZE)).fetchall()
            blocks = [_item(page * PAGE_SIZE + i, r, [
                f"فروش ثبت‌شده: {fa_num(r['sales_count'])}",
                f"قیمت: {fmt_toman(r['price_toman'])} — موجودی: "
                f"{fa_num(r['stock'] if r['stock'] is not None else 'نامشخص')}",
            ]) for i, r in enumerate(rows, 1)]
        elif page_key == "trend":
            trend = ba.trending(db, PAGE_SIZE)
            if trend:
                blocks = [_item(i, r, [
                    f"سرعت فروش: حدود {fa_num(round(v, 1))} در روز",
                    f"فروش ثبت‌شده: {fa_num(r['sales_count'] or 0)} — "
                    f"{fmt_toman(r['price_toman'])}",
                ]) for i, (r, v) in enumerate(trend, 1)]
            else:
                blocks = ["سرعت فروش از اسنپ‌شات‌های روزانه ساخته "
                          "می‌شود؛ هنوز دست‌کم دو روز اسنپ‌شات لازم "
                          "است تا روند واقعی نشان داده شود."]
        elif page_key == "zero":
            ov = ba.overview(db, today)
            total = ov["zero_sales"]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            page = max(0, min(page, pages - 1))
            rows = db.execute(
                "SELECT *, COALESCE(stock,0)*COALESCE(price_toman,0)"
                " AS tied FROM basalam_products"
                " WHERE deleted_at IS NULL"
                " AND COALESCE(sales_count,0)=0"
                " ORDER BY tied DESC, pid LIMIT ? OFFSET ?",
                (PAGE_SIZE, page * PAGE_SIZE)).fetchall()
            blocks = [f"• بدون فروش: {fa_num(total)} کالا از "
                      f"{fa_num(ov['live'])} — مهم‌ترین‌ها از نظر "
                      f"ارزش موجودی درگیر اول:", ""]
            blocks += [_item(page * PAGE_SIZE + i, r, [
                f"قیمت: {fmt_toman(r['price_toman'])} — موجودی: "
                f"{fa_num(r['stock'] or 0)}",
                f"دسته: {escape(r['category_path'] or 'نامشخص')}",
            ]) for i, r in enumerate(rows, 1)]
        elif page_key == "stale":
            min_days = int(arg) if arg.isdigit() else 14
            rows, total = ba.stale_price_rows(
                db, today, min_days, PAGE_SIZE * (page + 1))
            rows = rows[page * PAGE_SIZE:]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            extra_rows = [[
                InlineKeyboardButton(
                    ("✅ " if min_days == d else "") + f"دست‌کم {fa_num(d)} روز",
                    callback_data=f"basalamanalytics:stale:{d}:0")
                for d in (14, 30, 60, 90)]]
            blocks = [
                f"• {fa_num(total)} کالا دست‌کم {fa_num(min_days)} روز "
                f"بدون تغییر قیمت (مبنا: از {ba.BASELINE_FA} بدون "
                f"تغییر؛ تاریخچه قیمت از همان روز ثبت شده است).",
                "راکد و بدون فروش = کاندید تخفیف/بازبینی قیمت؛ "
                "راکد و فروش‌دار = شاید جای افزایش قیمت.", ""]
            blocks += [_item(page * PAGE_SIZE + i, r, [
                f"{fa_num(d)} روز بدون تغییر قیمت — "
                f"{fmt_toman(r['price_toman'])}",
                f"فروش ثبت‌شده: {fa_num(r['sales_count'] or 0)}",
            ]) for i, (d, r) in enumerate(rows, 1)]
            arg = str(min_days)
        elif page_key == "changes":
            changes, total = ba.price_changes(db, PAGE_SIZE)
            blocks = [f"• تغییر قیمت بین دو اسنپ‌شات آخر: "
                      f"{fa_num(total)} کالا", ""]
            if changes:
                blocks += [_item(i, r, [
                    f"{fmt_toman(old)} ← {fmt_toman(new)} "
                    f"({fa_num(round(pct))}٪)",
                    f"فروش ثبت‌شده: {fa_num(r['sales_count'] or 0)}",
                ]) for i, (r, old, new, pct) in enumerate(changes, 1)]
            else:
                blocks.append("تغییر قیمتی بین دو اسنپ‌شات آخر ثبت "
                              "نشده است.")
        elif page_key == "stock":
            dq = ba.data_quality(db, today)
            vel = ba.velocity_map(db)
            rows = []
            if vel:
                marks = ",".join("?" * len(vel))
                rows = [r for r in db.execute(
                    "SELECT pid, title, url, price_toman, sales_count,"
                    " stock FROM basalam_products"
                    f" WHERE deleted_at IS NULL AND pid IN ({marks})"
                    " AND stock IS NOT NULL", list(vel)).fetchall()
                    if vel.get(r["pid"], 0) > 0]
            rows.sort(key=lambda r: r["stock"] / vel[r["pid"]])
            blocks = [
                f"• موجودی «۱» برای {fa_num(dq['stock_one'])} کالا "
                f"ثبت شده است.",
            ]
            if dq["stock_alert_enabled"]:
                blocks.append("• معنای موجودی راستی‌آزمایی شده و "
                              "هشدار اتمام موجودی فعال است.")
            else:
                blocks.append(
                    "• هشدار اتمام موجودی هنوز فعال نیست: معنای "
                    "موجودی «۱» باید اول زنده راستی‌آزمایی شود تا "
                    "هشدار نویز نشود."
                    + (f" {escape(dq['stock_note'])}"
                       if dq["stock_note"] else ""))
            blocks.append("")
            if rows:
                blocks += [_item(i, r, [
                    f"موجودی: {fa_num(r['stock'])} — سرعت فروش حدود "
                    f"{fa_num(round(vel[r['pid']], 1))} در روز — پوشش "
                    f"حدود {fa_num(round(r['stock'] / vel[r['pid']], 1))} روز",
                ]) for i, r in enumerate(rows[:PAGE_SIZE], 1)]
            else:
                blocks.append("پوشش موجودی از سرعت فروش اسنپ‌شات‌ها "
                              "ساخته می‌شود؛ هنوز داده کافی نیست.")
        elif page_key == "discount":
            dq = ba.data_quality(db, today)
            rows = db.execute(
                "SELECT * FROM basalam_products WHERE deleted_at IS NULL"
                " AND COALESCE(discount_pct,0)>0"
                " AND discount_ends IS NOT NULL"
                " AND date(discount_ends)>=date('now')"
                " ORDER BY discount_ends, sales_count DESC LIMIT ?",
                (PAGE_SIZE,)).fetchall()
            blocks = [
                f"• تخفیف کهنه (تاریخ پایان گذشته): "
                f"{fa_num(dq['stale_discount'])} کالا.",
            ]
            if dq["discount_alert_enabled"]:
                blocks.append("• داده تخفیف راستی‌آزمایی شده و هشدار "
                              "پایان تخفیف فعال است.")
            else:
                blocks.append(
                    "• هشدار پایان تخفیف هنوز فعال نیست: داده تخفیف "
                    "کهنه است و باید اول اصلاح/راستی‌آزمایی شود."
                    + (f" {escape(dq['discount_note'])}"
                       if dq["discount_note"] else ""))
            blocks.append("")
            if rows:
                blocks += [_item(i, r, [
                    f"تخفیف {fa_num(r['discount_pct'])}٪ تا "
                    f"{fmt_jalali(r['discount_ends'])} — فروش "
                    f"{fa_num(r['sales_count'] or 0)}",
                    f"قیمت: {fmt_toman(r['price_toman'])}",
                ]) for i, r in enumerate(rows, 1)]
            else:
                blocks.append("تخفیف جاری با تاریخ پایان آینده در "
                              "داده نیست.")
        elif page_key == "newremoved":
            newest, removed = ba.newest_removed(db, PAGE_SIZE)
            blocks = ["🆕 <b>تازه‌ترین‌ها</b> (از شروع اسنپ‌شات روزانه)"]
            if newest:
                blocks += [_item(i, r, [
                    f"اولین مشاهده: {fmt_jalali(r['first_seen_at'])} — "
                    f"{fmt_toman(r['price_toman'])}",
                ]) for i, r in enumerate(newest, 1)]
            else:
                blocks.append("کالای تازه‌ای از شروع اسنپ‌شات روزانه "
                              "دیده نشده است.")
            blocks += ["", "🗑 <b>حذف‌شده‌های اخیر</b>"]
            if removed:
                blocks += [_item(i, r, [
                    f"حذف: {fmt_jalali(r['deleted_at'])} — فروش "
                    f"ثبت‌شده: {fa_num(r['sales_count'] or 0)}",
                ]) for i, r in enumerate(removed, 1)]
            else:
                blocks.append("حذف‌شده‌ای ثبت نشده است.")
        elif page_key == "category":
            blocks = ["<b>دسته‌ها</b>"]
            for r in ba.category_stats(db):
                blocks.append(
                    f"• {escape(r['cat'])}: {fa_num(r['n'])} کالا — "
                    f"فروش {fa_num(r['sales'] or 0)} — بدون فروش "
                    f"{fa_num(r['zero'] or 0)}")
            blocks += ["", "<b>بازه‌های قیمت (تومان)</b>"]
            for r in ba.price_band_stats(db):
                blocks.append(
                    f"• {r['band']}: {fa_num(r['n'])} کالا — فروش "
                    f"{fa_num(r['sales'] or 0)} — بدون فروش "
                    f"{fa_num(r['zero'] or 0)}")
        elif page_key == "health":
            scored = ba.worst_health(db, PAGE_SIZE * (page + 1), today)
            total = ba.overview(db, today)["live"]
            pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
            scored = scored[page * PAGE_SIZE:]
            blocks = ["امتیاز ۰ تا ۱۰۰ فقط از داده باسلام: فروش، "
                      "رکود قیمت، موجودی، تخفیف کهنه، نظر و امتیاز "
                      "خریداران. بدترین‌ها اول؛ لیست اقدام توست.", ""]
            blocks += [_item(page * PAGE_SIZE + i, r, [
                f"امتیاز سلامت: {fa_num(score)} — فروش "
                f"{fa_num(r['sales_count'] or 0)} — قیمت "
                f"{fa_num(d)} روز راکد",
                f"قیمت: {fmt_toman(r['price_toman'])} — موجودی: "
                f"{fa_num(r['stock'] if r['stock'] is not None else 'نامشخص')}",
            ]) for i, (score, d, r) in enumerate(scored, 1)]
        elif page_key == "quality":
            dq = ba.data_quality(db, today)
            blocks = [
                f"• کالای زنده: {fa_num(dq['live'])} — روزهای "
                f"اسنپ‌شات: {fa_num(dq['snapshot_days'])}",
                f"• موجودی «۱»: {fa_num(dq['stock_one'])} کالا — "
                f"هشدار اتمام موجودی "
                f"{'فعال' if dq['stock_alert_enabled'] else 'غیرفعال تا راستی‌آزمایی'}",
                f"• تخفیف کهنه: {fa_num(dq['stale_discount'])} کالا — "
                f"هشدار پایان تخفیف "
                f"{'فعال' if dq['discount_alert_enabled'] else 'غیرفعال تا اصلاح داده'}",
                f"• قیمت نامعتبر/خالی: {fa_num(dq['missing_price'])} کالا",
                f"• پوشش تاریخچه قیمت: "
                f"{fa_num(dq['price_history_pids'])} کالا از "
                f"{ba.BASELINE_FA}؛ بقیه از مبنای همان روز سنجیده "
                f"می‌شوند.",
                "",
                "این موارد گسترده هرگز هشدار تکی نمی‌گیرند؛ فقط "
                "شمارش تجمیعی در گزارش روزانه و هفتگی می‌آیند.",
            ]
            if dq["stock_note"]:
                blocks.append(f"• یادداشت موجودی: "
                              f"{escape(dq['stock_note'])}")
            if dq["discount_note"]:
                blocks.append(f"• یادداشت تخفیف: "
                              f"{escape(dq['discount_note'])}")
        elif page_key == "alerts":
            status = arg if arg in dict(ALERT_FILTERS) else "new"
            arg = status
            extra_rows = [[
                InlineKeyboardButton(
                    ("✅ " if status == k else "") + label,
                    callback_data=f"basalamanalytics:alerts:{k}:0")
                for k, label in ALERT_FILTERS]]
            if not _has_alerts(db):
                blocks = ["هنوز هشداری ثبت نشده است."]
            else:
                rows, total = ba.pending_alerts(db, status, page,
                                                PAGE_SIZE)
                pages = max(1, (total + PAGE_SIZE - 1) // PAGE_SIZE)
                blocks = [f"• {dict(ALERT_FILTERS)[status]}: "
                          f"{fa_num(total)} هشدار — مهم‌ترین اول. "
                          f"هشدار فوری حداکثر یک پیام تجمیعی در روز "
                          f"با حداکثر ۵ مورد است.", ""]
                if rows:
                    blocks += [ba._alert_block(page * PAGE_SIZE + i, a)
                               for i, a in enumerate(rows, 1)]
                    if status == "new":
                        for a in rows:
                            extra_rows.append([InlineKeyboardButton(
                                f"✅ دیده شد: "
                                f"{(a['title'] or 'کالا')[:30]}",
                                callback_data=
                                f"basalamanalytics:ack:{a['id']}:0")])
                else:
                    blocks.append("در این فیلتر هشداری نیست.")

        lines = head + blocks
        if total is not None and pages > 1:
            lines += ["", page_text(page + 1, pages, total)]
        return "\n".join(lines).rstrip(), _kb(page_key, arg, page,
                                              pages, extra_rows)
    finally:
        if own:
            db.close()


async def _deny(update, context) -> bool:
    if can_see_basalam_analytics(update, context):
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


async def basalam_analytics_command(update: Update,
                                    context: ContextTypes.DEFAULT_TYPE
                                    ) -> None:
    if await _deny(update, context):
        return
    text, kb = render_menu()
    await update.message.reply_text(text, reply_markup=kb,
                                    parse_mode="HTML",
                                    disable_web_page_preview=True)


async def basalam_analytics_callback(update: Update,
                                     context: ContextTypes.DEFAULT_TYPE
                                     ) -> None:
    query = update.callback_query
    answer_query(query)
    if await _deny(update, context):
        return
    parts = (query.data or "").split(":")
    page_key = parts[1] if len(parts) > 1 else "menu"
    arg = parts[2] if len(parts) > 2 else "-"
    try:
        page = int(parts[3]) if len(parts) > 3 else 0
    except ValueError:
        page = 0
    if page_key == "ack":
        # The one write in this section: «دیده شد» snoozes 30 days.
        try:
            alert_id = int(arg)
        except ValueError:
            alert_id = 0
        db = ba.connect()
        try:
            ba.ensure_schema(db)
            by = f"{platform_of(context)}:{chat_id_of(update)}"
            ba.ack_alert(db, alert_id, by)
        finally:
            db.close()
        page_key, arg, page = "alerts", "new", 0
    text, kb = render_page(page_key, arg, max(0, page))
    try:
        await query.edit_message_text(text, reply_markup=kb,
                                      parse_mode="HTML",
                                      disable_web_page_preview=True)
    except Exception:
        await query.message.reply_text(text, reply_markup=kb,
                                       parse_mode="HTML",
                                       disable_web_page_preview=True)
