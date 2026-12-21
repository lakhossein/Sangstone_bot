"""Daily product-status digest + open-orders PDF (v1.7.0, digest v1.9.7, warm-up v1.8.2,
item photos + Parastoo font v1.8.3, purchase price v1.9.4, one order
per page start + large order heading v1.9.5, per-order PDF v1.9.6).

User 2026-12-19: «۱ در ساعت ۹ صبح هر روز تغییرات استاتوس محصول رو
گزارش کنه. مثلا ۵ تا به تایید شده ها اضافه شد. ۱۰ تا محصول جدید
ثبت شد و .... ۲ بشه از ربات یه گزارش از تمام سفارش‌های باز (تمام
اقلام به تفکیک سفارش) رو گرفت. مثلا در قالب فایل pdf.»

Feature 1 data comes from product_status_events (recorded by every
15-minute catalog sync in db.apply_catalog_sync) plus a daily
per-status counts snapshot (product_status_snapshots) taken at
report time; the baseline snapshot is seeded on first startup so
the first 09:00 report after deploy already has real deltas.

Feature 2 renders every OPEN order (handlers.orders.OPEN_STATUSES —
awaiting shipment / drop-off / pending / processing; processed,
canceled and returned are closed) with every item, as a Persian
RTL PDF with each item's main photo (v1.8.3, user: «در فایل pdf عکس
اصلی هر قلم هم گذاشته بشه»). Digikala amounts are Rial. The Persian
font is Parastoo (user's first choice; Vazirmatn second) from the
bot's fonts/ dir — font files are NEVER committed to GitHub, see
README for the re-download source — with a system Noto fallback so a
missing font file can never block a start. Text is reshaped +
bidi-ordered for reportlab, which has no complex-text layout.
"""
from __future__ import annotations

import io
import logging
import os
from collections import Counter
from datetime import datetime, timedelta

from utils import TEHRAN_TZ, fa_num, fmt_jalali, fmt_jalali_dt, fmt_rial

logger = logging.getLogger(__name__)

# Same labels/order as handlers.products.STATUS_FA/STATUS_ORDER
# (preflight asserts they stay equal — duplicated here so this
# module never imports a handler).
STATUS_ORDER = [
    "approved", "in_review", "needs_edit", "needs_reedit",
    "incomplete_draft", "duplicate", "deleted",
]
STATUS_FA = {
    "approved": "تایید شده",
    "in_review": "در حال بررسی",
    "needs_edit": "نیاز به ویرایش",
    "needs_reedit": "نیاز به ویرایش مجدد",
    "incomplete_draft": "تکمیل‌نشده",
    "duplicate": "کالای تکراری",
    "deleted": "حذف شده",
    "not_in_panel": "خارج از پنل",
}

ORDER_STATUS_FA = {
    "awaiting_shipment": "در انتظار ارسال",
    "awaited_drop_off": "در انتظار تحویل",
    "delayed_drop_off": "تاخیر در تحویل",
    "pending": "در انتظار",
    "processing": "در حال پردازش",
}

# v1.9.5 (user 2026-12-19: «هر سفارش باید شروعش در یک صفحه جدید
# باشه. عنوان "سفارش (شماره سفارش) ..." رو به صورت فونت بزرگ بنویس
# که مشخص باشه»): every order starts on a fresh page under a large
# bold heading; body/cell text stays 9-10pt.
ORDER_HEADING_FONT_SIZE = 18

# v1.13.1 (user: «عنوان سفارش‌های تامین نشده رو قرمز کن. تامین شده
# رو سبز که تفکیکش مشخص باشه»): procurement section/title colours
# in every orders PDF — unprocured red, procured green. Per-order
# headings inside a section use the lighter tint of the same hue.
UNPROCURED_COLOR = "#c0392b"        # red
UNPROCURED_ORDER_COLOR = "#e74c3c"  # lighter red
PROCURED_COLOR = "#1e8449"          # green
PROCURED_ORDER_COLOR = "#27ae60"    # lighter green


def purchase_price_rial(basalam_primary_price_toman) -> int | None:
    """قیمت خرید (v1.9.4, user 2026-12-19: «قیمت خرید که می‌شه در
    واقع ۷۰ درصد قیمت باسلام»): 70% of the Basalam UNDISCOUNTED
    price (primary_price; = original base −30%, the standing
    purchase rule). Input is the cached primary_price_toman
    (Basalam API primary_price Rial / 10); output Rial exact:
    toman × 10 × 0.7 = toman × 7, rounded to the nearest 100 Rial
    like every other bot price. None when unknown/unmapped —
    never derived from the Digikala sale price."""
    try:
        toman = int(basalam_primary_price_toman or 0)
    except (TypeError, ValueError):
        return None
    if toman <= 0:
        return None
    return int(round(toman * 7 / 100.0)) * 100


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


_BLOCK_FA = {
    "blocked_no_variant": "موجودی باسلام کم",
    "blocked_title_mismatch": "تناقض عنوان دیجی‌کالا/باسلام",
    "blocked_ring_size": "سایز انگشتر نامعلوم",
    "blocked_bead_protocol": "مهره (تنوع ثبت نمی‌شود)",
    "blocked_reference_price_pending": "قیمت مرجع در حال بررسی",
    "blocked_reference_price_rejected": "درخواست قیمت مرجع رد شد",
    "blocked_existing_inactive": "تنوع غیرفعال موجود",
    "no_stock": "موجودی ندارد",
}


def _event_label(e: dict) -> str:
    # v1.13.0: title on its own line (full, wraps), DKP isolated on
    # the next line — never crammed «عنوان — DKP-…» on one line.
    from handlers.format import rich as _rich
    title = " ".join(str(e.get("title") or "").split())
    dkp = str(e.get("dkp") or "").strip()
    label = _rich(title) if title else "بدون عنوان"
    if dkp:
        label += f"\n• شناسه: {_rich('DKP-' + dkp)}"
    return label


def _list_section(lines: list, heading: str, rows: list,
                  label_fn, limit: int = 10) -> None:
    # v1.13.0: headed section + divider, numbered blocks separated
    # by blank lines; default cap 10/section keeps the whole digest
    # under the message limit (guard below trims further if needed).
    from handlers.format import DIVIDER, join_blocks
    if not rows:
        return
    lines.append("")
    lines.append(f"<b>{heading}: {fa_num(len(rows))} کالا</b>")
    lines.append(DIVIDER)
    blocks = [f"<b>{fa_num(i)}.</b> {label_fn(row)}"
              for i, row in enumerate(rows[:limit], start=1)]
    lines.extend(join_blocks(blocks))
    if len(rows) > limit:
        lines.append("")
        lines.append(f"و {fa_num(len(rows) - limit)} کالای دیگر")


def weekly_sales_lines(weekly: dict | None) -> list[str]:
    """Saturday weekly-sales section (v1.10.0: the standalone
    Saturday 09:00 weekly report merged into the daily digest —
    one message, not two at the same hour)."""
    if not weekly:
        return []
    from utils import fmt_jalali_short
    from handlers.format import DIVIDER
    lines = ["", "<b>📅 فروش هفتگی</b>", DIVIDER,
             f"• بازه: {fmt_jalali_short(weekly['start'])} تا "
             f"{fmt_jalali_short(weekly['end'])}",
             f"• فروش ۷ روز گذشته: <b>{fmt_rial(weekly['amount'])}</b>",
             f"• تعداد اقلام: {fa_num(weekly['quantity'])} قلم"]
    if weekly.get("prev_amount"):
        diff = weekly["amount"] - weekly["prev_amount"]
        arrow = "▲" if diff >= 0 else "▼"
        lines.append(f"• هفته قبل: {fmt_rial(weekly['prev_amount'])}"
                     f" ({arrow} {fmt_rial(abs(diff))})")
    top = [r for r in (weekly.get("top") or [])
           if " ".join(str(r.get("product_title") or "").split())]
    if top:
        from handlers.format import join_blocks, rich as _rich
        lines += ["", "<b>پرفروش‌ترین‌های هفته:</b>"]
        blocks = []
        for i, row in enumerate(top, start=1):
            title = " ".join(str(row.get("product_title") or "").split())
            blocks.append(
                f"<b>{fa_num(i)}. {_rich(title)}</b>\n"
                f"• تعداد: {fa_num(row['quantity'])} قلم\n"
                f"• مبلغ: {fmt_rial(row['amount'])}")
        lines.extend(join_blocks(blocks))
    return lines


def daily_report_text(*, counts: dict, baseline: dict | None,
                      events: list[dict], now: datetime,
                      variant_created: list[dict] | None = None,
                      variant_blocked: list[dict] | None = None,
                      pending_queue: int = 0,
                      weekly: dict | None = None,
                      procurement: dict | None = None) -> str:
    """Persian daily digest (pure; fixture-testable), v1.9.7.

    ONE report a day (user 2026-12-19: «نمی‌خواد تند به تند پیام
    بدی. یه بار در روز تمام تغییر وضعیت‌ها رو بگو»): newly
    registered, approved, went to in-review, needs-edit/-reedit,
    deleted/duplicate/out-of-panel, per-status deltas + current
    counts, variants created, variants blocked (grouped by
    reason), pending variant queue. counts/baseline:
    {panel_status: n}; events: last-24h rows (old_status None =
    first seen) with title/dkp; baseline None = first run."""
    from html import escape as _esc
    variant_created = variant_created or []
    variant_blocked = variant_blocked or []
    lines = [f"<b>📊 گزارش روزانه وضعیت محصولات</b> — {fmt_jalali(now)}"]
    new_rows = [e for e in events if not e.get("old_status")]
    moved = [e for e in events if e.get("old_status")
             and e.get("old_status") != e.get("new_status")]
    approved_rows = [e for e in moved if e.get("new_status") == "approved"]
    review_rows = [e for e in moved if e.get("new_status") == "in_review"]
    edit_rows = [e for e in moved if e.get("new_status")
                 in ("needs_edit", "needs_reedit")]
    gone_rows = [e for e in moved if e.get("new_status")
                 in ("deleted", "duplicate", "not_in_panel")]
    covered = {id(e) for e in
               approved_rows + review_rows + edit_rows + gone_rows}
    other = Counter((e.get("old_status"), e.get("new_status"))
                    for e in moved if id(e) not in covered)
    deltas = []
    if baseline is not None:
        for status in STATUS_ORDER:
            diff = int(counts.get(status, 0)) - int(baseline.get(status, 0))
            if diff > 0:
                deltas.append(
                    f"• {_status_fa(status)}: {fa_num(diff)} تا بیشتر شد")
            elif diff < 0:
                deltas.append(
                    f"• {_status_fa(status)}: {fa_num(-diff)} تا کمتر شد")
    has_activity = bool(new_rows or moved or deltas or variant_created
                        or variant_blocked or pending_queue
                        or (procurement or {}).get("marked_24h"))
    if baseline is None:
        lines.append("این اولین گزارش است؛ مبنای مقایسه از امروز "
                     "ثبت شد و از فردا تغییرات روزانه گزارش می‌شود.")
    elif not has_activity:
        lines.append("در ۲۴ ساعت گذشته تغییری در وضعیت محصولات نبود.")
    if has_activity and baseline is not None:
        from handlers.format import DIVIDER as _DIV
        lines += ["", "<b>تغییرات ۲۴ ساعت گذشته</b>", _DIV]
    _list_section(
        lines, "🆕 محصول جدید ثبت شد", new_rows,
        lambda e: _event_label(e)
        + f" ({_status_fa(e.get('new_status'))})")
    _list_section(lines, "✅ تایید شد", approved_rows, _event_label)
    _list_section(lines, "🔍 رفت توی بررسی", review_rows, _event_label)
    _list_section(lines, "✏️ نیاز به ویرایش شد", edit_rows,
                  lambda e: _event_label(e)
                  + f" ({_status_fa(e.get('new_status'))})")
    _list_section(lines, "🗑 حذف/تکراری/خارج از پنل شد", gone_rows,
                  lambda e: _event_label(e)
                  + f" ({_status_fa(e.get('new_status'))})")
    if other:
        lines += ["", "<b>جابه‌جایی‌های دیگر:</b>"]
        for (old, new), n in other.most_common(8):
            lines.append(f"• از «{_status_fa(old)}» به «{_status_fa(new)}»: "
                         f"{fa_num(n)} کالا")
    if deltas:
        from handlers.format import DIVIDER as _DIV2
        lines += ["", "<b>تغییر شمارش وضعیت‌ها</b>", _DIV2]
        lines.extend(deltas)
    if variant_created or variant_blocked or pending_queue:
        from handlers.format import DIVIDER as _DIV3
        lines += ["", "<b>📦 تنوع‌ها</b>", _DIV3]
        _list_section(
            lines, "تنوع ثبت شد", variant_created,
            lambda r: _event_label(r) + "\n• قیمت: "
            + fmt_rial(r.get("confirmed_price_rial")
                       or r.get("proposed_price_rial") or 0))
        if variant_blocked:
            lines += ["",
                      f"<b>تنوع ثبت نشد (مسدود): "
                      f"{fa_num(len(variant_blocked))} کالا</b>"]
            groups: dict[str, list] = {}
            for r in variant_blocked:
                label = _BLOCK_FA.get(str(r.get("status") or ""),
                                      str(r.get("status") or "مسدود"))
                groups.setdefault(label, []).append(r)
            shown = 0
            for label, rows in groups.items():
                lines += ["", f"<b>{_esc(label)}: "
                          f"{fa_num(len(rows))} کالا</b>"]
                for r in rows:
                    if shown >= 10:
                        break
                    lines.append(f"{fa_num(shown + 1)}. {_event_label(r)}")
                    lines.append("")
                    shown += 1
            if len(variant_blocked) > shown:
                lines.append(
                    f"و {fa_num(len(variant_blocked) - shown)} "
                    "کالای دیگر")
        if pending_queue:
            lines.append(
                f"• در صف ثبت تنوع: {fa_num(pending_queue)} کالا")
    if procurement:
        from handlers.format import DIVIDER as _DIV4
        lines += ["", "<b>🧺 تأمین اقلام سفارش‌ها</b>", _DIV4]
        lines.append(
            f"• در ۲۴ ساعت گذشته تأمین شد: "
            f"{fa_num(procurement.get('marked_24h', 0))} قلم")
        lines.append(
            f"• تأمین‌نشدهٔ سفارش‌های باز: "
            f"{fa_num(procurement.get('unprocured_items', 0))} قلم در "
            f"{fa_num(procurement.get('unprocured_orders', 0))} سفارش")
    from handlers.format import DIVIDER as _DIV5
    lines += ["", "<b>وضعیت فعلی محصولات</b>", _DIV5]
    total = 0
    for status in STATUS_ORDER:
        n = int(counts.get(status, 0))
        total += n
        if n:
            lines.append(f"• {_status_fa(status)}: {fa_num(n)}")
    lines.append(f"• مجموع: {fa_num(total)} کالا")
    lines.extend(weekly_sales_lines(weekly))
    text = "\n".join(lines)
    # v1.13.0 message-length guard: never one giant message over
    # the Telegram/Bale limit — drop trailing item blocks (keeping
    # headings/counts above them) and say so.
    from handlers.format import MAX_MESSAGE_CHARS
    if len(text) > MAX_MESSAGE_CHARS:
        kept = []
        size = 0
        for line in lines:
            if size + len(line) + 1 > MAX_MESSAGE_CHARS - 80:
                break
            kept.append(line)
            size += len(line) + 1
        kept += ["", "… ادامه فهرست به‌خاطر طولانی‌شدن پیام حذف شد؛ "
                 "شمارش‌های هر بخش در عنوان آن آمده است."]
        text = "\n".join(kept)
    return text


async def build_daily_report(db_path: str, now: datetime | None = None):
    """(text, counts, has_baseline) for the 09:00 digest. Baseline =
    latest snapshot taken before today 00:00 Tehran (yesterday's
    report snapshot, or the deploy-day seed). Variant activity
    window = last 24h (Tehran 'YYYY-MM-DD HH:MM')."""
    from db import (catalog_counts_dict, latest_status_snapshot,
                    procurement_digest, status_events_since,
                    variant_digest_since, weekly_sales_summary)
    now = now or datetime.now(TEHRAN_TZ)
    counts = await catalog_counts_dict(db_path)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    baseline_row = await latest_status_snapshot(
        db_path, before=day_start.isoformat())
    baseline = baseline_row["counts"] if baseline_row else None
    since_dt = now - timedelta(hours=24)
    events = await status_events_since(db_path, since_dt.isoformat())
    digest = await variant_digest_since(
        db_path, since_dt.strftime("%Y-%m-%d %H:%M"))
    # v1.10.0: Saturday digest carries the weekly sales section
    # (the old standalone Saturday weekly_report job is gone).
    weekly = None
    if now.weekday() == 5:  # Saturday
        weekly = await weekly_sales_summary(
            db_path, now.date().isoformat())
    text = daily_report_text(
        counts=counts, baseline=baseline, events=events, now=now,
        variant_created=digest["created"],
        variant_blocked=digest["blocked"],
        pending_queue=digest["pending_queue"], weekly=weekly,
        procurement=await procurement_digest(
            db_path, since_dt.strftime("%Y-%m-%d %H:%M"),
            ("awaiting_shipment", "awaited_drop_off",
             "delayed_drop_off", "pending", "processing")))
    # v1.17.0 monitoring warnings ride the daily digest only.
    try:
        from monitoring import load_snapshot, warning_lines
        _wl = warning_lines(load_snapshot(db_path)[1])
        if _wl:
            text += "\n\n<b>🩺 هشدارهای مانیتورینگ</b>\n" + "\n".join(_wl[:15])
    except Exception:
        pass
    return text, counts, baseline is not None


# -- open-orders PDF -------------------------------------------------

_FONTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                          "fonts")

# (label, regular, bold) — Parastoo first (user 2026-12-19: «از فونت
# پرستو در فایل pdf استفاده کنی. یا اگه نشد از وزیر متن»), then
# Vazirmatn, then system fonts so a missing fonts/ file (e.g. after
# a botched restore) degrades the look, never the start.
_FONT_CANDIDATES = [
    ("Parastoo", os.path.join(_FONTS_DIR, "Parastoo-Print.ttf"),
     os.path.join(_FONTS_DIR, "Parastoo-Print-Bold.ttf")),
    ("Parastoo", os.path.join(_FONTS_DIR, "Parastoo.ttf"),
     os.path.join(_FONTS_DIR, "Parastoo-Bold.ttf")),
    ("Vazirmatn", os.path.join(_FONTS_DIR, "Vazirmatn-Regular.ttf"),
     os.path.join(_FONTS_DIR, "Vazirmatn-Bold.ttf")),
    ("Noto", "/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
     "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"),
    ("Noto", "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
     "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"),
    ("DejaVu", "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]

_FONT_LABEL = None


def pdf_font_label() -> str | None:
    """Which Persian font the PDF will embed (registers on first
    call): 'Parastoo', 'Vazirmatn', 'Noto' or 'DejaVu'."""
    _register_fonts()
    return _FONT_LABEL


def _register_fonts() -> tuple[str, str]:
    global _FONT_LABEL
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    if "FaRegular" in pdfmetrics.getRegisteredFontNames():
        return "FaRegular", "FaBold"
    for label, regular, bold in _FONT_CANDIDATES:
        if os.path.exists(regular) and os.path.exists(bold):
            pdfmetrics.registerFont(TTFont("FaRegular", regular))
            pdfmetrics.registerFont(TTFont("FaBold", bold))
            _FONT_LABEL = label
            # Parastoo/Vazirmatn carry Latin letters themselves, so
            # model codes (AV01) render in the same face; Noto Arabic
            # has no Latin (AV01/DKP vanished in the first render),
            # so Latin runs then get DejaVu.
            if label in ("Parastoo", "Vazirmatn"):
                pdfmetrics.registerFont(TTFont("FaLatin", regular))
                pdfmetrics.registerFont(TTFont("FaLatinBold", bold))
            else:
                latin = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
                latin_b = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
                if os.path.exists(latin):
                    pdfmetrics.registerFont(TTFont("FaLatin", latin))
                if os.path.exists(latin_b):
                    pdfmetrics.registerFont(TTFont("FaLatinBold", latin_b))
            return "FaRegular", "FaBold"
    raise RuntimeError("no Persian-capable font found on system")


def _fa(text) -> str:
    """Logical Persian -> visual order for reportlab (reshape+bidi)."""
    import arabic_reshaper
    from bidi.algorithm import get_display
    return get_display(arabic_reshaper.reshape(str(text)))


_LATIN_RUN = None


def _fa_markup(text, bold: bool = False) -> str:
    """Paragraph markup: Persian runs reshaped/bidi in the Arabic
    font, Latin runs (model codes, DKP-…) in DejaVu, segments
    reversed into visual RTL order."""
    import re
    from xml.sax.saxutils import escape as xml_escape
    global _LATIN_RUN
    if _LATIN_RUN is None:
        _LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
    parts = []
    pos = 0
    for m in _LATIN_RUN.finditer(str(text)):
        if m.start() > pos:
            parts.append(xml_escape(_fa(str(text)[pos:m.start()])))
        font = "FaLatinBold" if bold else "FaLatin"
        parts.append(f'<font name="{font}">{xml_escape(m.group())}</font>')
        pos = m.end()
    if pos < len(str(text)):
        parts.append(xml_escape(_fa(str(text)[pos:])))
    return "".join(reversed(parts))



# -- item photos (v1.8.3) --------------------------------------------
# Cached Digikala main photo per item: order_images/<variant>.jpg
# (prefetched every refresh), else digikala_images/<dkp>.jpg, else a
# bounded download of the item's own image_url inside the generation
# thread (short timeout, capped count + total budget, saved back to
# the order cache), else a clean «بدون عکس» placeholder. A photo
# problem must never break the PDF.
_PHOTO_MAX_DOWNLOADS = 12
_PHOTO_DOWNLOAD_TIMEOUT = 3.0
_PHOTO_TOTAL_BUDGET_S = 10.0
_JPEG_MAGIC = b"\xff\xd8\xff"


def _valid_jpeg_file(path) -> bool:
    try:
        from pathlib import Path
        path = Path(path)
        if not path.is_file() or path.stat().st_size < 1000:
            return False
        with path.open("rb") as fh:
            return fh.read(3) == _JPEG_MAGIC
    except Exception:
        return False


def _download_item_photo(url: str, dest) -> bool:
    """One bounded download (generation thread only)."""
    try:
        import httpx
        from order_images import display_image_url
        resp = httpx.get(display_image_url(url),
                         timeout=_PHOTO_DOWNLOAD_TIMEOUT,
                         follow_redirects=True)
        resp.raise_for_status()
        data = resp.content
        if len(data) < 1000 or len(data) > 1_000_000 \
                or data[:3] != _JPEG_MAGIC:
            return False
        if dest is not None:
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                tmp = dest.with_suffix(".jpg.tmp")
                tmp.write_bytes(data)
                tmp.replace(dest)
            except Exception:
                pass
        return dest is not None and _valid_jpeg_file(dest)
    except Exception:
        return False


def _item_photo_path(item: dict, data_dir, budget: dict):
    """Local photo file for one item, or None (placeholder)."""
    from pathlib import Path
    explicit = item.get("image_path")
    if explicit and _valid_jpeg_file(explicit):
        return Path(explicit)
    if data_dir is None:
        return None
    data_dir = Path(data_dir)
    variant = str(item.get("product_variant_id") or "").strip()
    dkp = str(item.get("dkp") or "").removeprefix("DKP-").strip()
    candidates = []
    if variant:
        candidates.append(data_dir / "order_images" / f"{variant}.jpg")
    if dkp.isdigit():
        candidates.append(data_dir / "digikala_images" / f"{dkp}.jpg")
    for cand in candidates:
        if _valid_jpeg_file(cand):
            return cand
    url = str(item.get("image_url") or "")
    if url and variant and budget.get("downloads", 0) < _PHOTO_MAX_DOWNLOADS:
        import time as _time
        if _time.monotonic() < budget.get("deadline", 0):
            budget["downloads"] = budget.get("downloads", 0) + 1
            dest = data_dir / "order_images" / f"{variant}.jpg"
            if _download_item_photo(url, dest):
                return dest
    return None


def _photo_flowable(item: dict, data_dir, budget: dict, placeholder):
    """~30mm thumbnail flowable (aspect kept), or the placeholder.
    Returns (flowable, has_photo)."""
    from reportlab.lib.units import mm
    from reportlab.platypus import Image as RLImage
    raw = item.get("image_bytes")
    path = None if raw else _item_photo_path(item, data_dir, budget)
    if not raw and path is None:
        return placeholder, False
    try:
        # Downscale to a thumbnail first: embedding the cached
        # 800x800 originals made a 42-item PDF 2.3 MB.
        from PIL import Image as PILImage
        src = PILImage.open(io.BytesIO(raw) if raw else str(path))
        src = src.convert("RGB")
        iw, ih = src.size
        src.thumbnail((260, 260))
        thumb = io.BytesIO()
        src.save(thumb, format="JPEG", quality=82)
        thumb.seek(0)
        box = 26 * mm
        scale = min(box / iw, box / ih)
        img = RLImage(thumb, width=iw * scale, height=ih * scale)
        img.hAlign = "CENTER"
        return img, True
    except Exception:
        return placeholder, False


_PDF_WARMED = False


def warm_up_pdf() -> float:
    """Pay the one-time PDF cost (reportlab/reshaper/bidi imports +
    parsing 4 TTF fonts) once at bot startup, so the first user click
    on «گزارش PDF سفارش‌های باز» is as fast as every later one.
    Measured 2026-12-19: cold build ~660 ms, warm ~18 ms — the cold
    cost inside the preflight 500 ms gate failed a start at 506 ms
    after a VM replacement. Returns elapsed ms; idempotent."""
    global _PDF_WARMED
    import time as _time
    t0 = _time.perf_counter()
    if not _PDF_WARMED:
        import base64 as _b64
        _tiny_jpeg = _b64.b64decode(
            "/9j/4AAQSkZJRgABAQEASABIAAD/2wBDAP//////////////////////"
            "////////////////////////////////////////////////2wBDAf//"
            "////////////////////////////////////////////////////////"
            "////////////wAARCAABAAEDASIAAhEBAxEB/8QAFAABAAAAAAAAAAAA"
            "AAAAAAAAACf/EABQQAQAAAAAAAAAAAAAAAAAAAAD/xAAUAQEAAAAA"
            "AAAAAAAAAAAAAAAA/8QAFBEBAAAAAAAAAAAAAAAAAAAAAP/aAAwDAQAC"
            "EQMRAD8AvwH/2Q==")
        build_open_orders_pdf([{
            "order_id": "warmup", "status": "pending",
            "created_at": None, "ship_deadline": None, "amount": 0,
            "items": [{"product_title": "گرم‌کردن AV01", "dkp": None,
                       "product_variant_id": None, "quantity": 1,
                       "unit_price": 0, "amount": 0,
                       "image_bytes": _tiny_jpeg}]}])
        _PDF_WARMED = True
    return (_time.perf_counter() - t0) * 1000


def _item_sale_total(item: dict) -> int:
    qty = int(item.get("quantity") or 1)
    return int(item.get("amount") or 0) or int(
        item.get("unit_price") or 0) * qty


def _item_purchase_unit(item: dict) -> int | None:
    value = (item.get("purchase_unit_price")
              or item.get("purchase_price_rial"))
    return int(value) if value else None


def _split_orders(orders: list[dict], procured: bool) -> list[dict]:
    """Copies of orders keeping ONLY items in one procurement
    state (v1.12.0). amount becomes the shown items' sale total;
    original counts ride along for the order meta line. Input
    order (newest first) is preserved."""
    out = []
    for order in orders:
        items = order.get("items") or []
        shown = [i for i in items
                 if bool(i.get("procured_at")) is procured]
        if not shown:
            continue
        copy = dict(order)
        copy["items"] = shown
        copy["amount"] = sum(_item_sale_total(i) for i in shown)
        copy["_orig_items"] = len(items)
        copy["_orig_procured"] = sum(
            1 for i in items if i.get("procured_at"))
        out.append(copy)
    return out


def split_orders_by_procurement(orders: list[dict]):
    """(unprocured_orders, procured_orders) — a mixed order appears
    in BOTH, each time with only that state's items (v1.12.0,
    user: «سفارش‌های تأمین نشده (و اقلام تأمین‌نشده اون سفارش) /
    سفارش‌های تأمین شده (و اقلام تأمین شده)»)."""
    return _split_orders(orders, False), _split_orders(orders, True)


def _subset_totals(orders: list[dict]) -> dict:
    sale = purchase = missing = items = 0
    for order in orders:
        for item in order.get("items") or []:
            items += 1
            sale += _item_sale_total(item)
            unit = _item_purchase_unit(item)
            if unit:
                purchase += unit * int(item.get("quantity") or 1)
            else:
                missing += 1
    return {"orders": len(orders), "items": items, "sale": sale,
            "purchase": purchase, "purchase_missing": missing}


def build_order_pdf(order: dict, now: datetime | None = None,
                    data_dir=None) -> tuple[bytes, dict]:
    """PDF bytes + stats for ONE order with EVERY item (v1.9.6,
    user 2026-12-19: «برای تک تک سفارش ها علاوه بر اینکه گزارش های
    باز رو پی دی اف میده، بتونم براش فایل پی دی اف بگیرم. که
    داخلش تمام اقلام سفارش وجود داشته باشد»). Same layout as one
    order's page-set in the all-open-orders PDF, minus the
    summary/index page: the large «سفارش <شماره>» heading opens
    page 1 and the purchase/sale totals close the document.
    Unchanged by v1.12.0 (all items + status column)."""
    return build_open_orders_pdf([order], now, data_dir,
                                 single_order=True)


def build_procurement_pdf(orders: list[dict], procured: bool,
                          now: datetime | None = None,
                          data_dir=None) -> tuple[bytes, dict]:
    """PDF of ONLY the procured (procured=True) or ONLY the
    unprocured items of the open orders (v1.12.0, user: «از
    سفارش‌های تأمین‌نشده و تأمین‌شده هم بتونیم فایل pdf بگیریم.
    مثل سفارش‌های باز. با همون قالب و فونت و جزئیات»). Same
    format/font/details as the open-orders PDF; an order appears
    only if it has items in that state, showing only those."""
    return build_open_orders_pdf(orders, now, data_dir,
                                 procurement=procured)


def build_open_orders_pdf(orders: list[dict],
                          now: datetime | None = None,
                          data_dir=None,
                          single_order: bool = False,
                          procurement: bool | None = None,
                          ) -> tuple[bytes, dict]:
    """PDF bytes + stats for ALL open orders (v1.7.0) with every
    item's main photo (v1.8.3), purchase price (v1.9.4), each
    order starting on a new page under a large heading (v1.9.5).

    v1.12.0 procurement split (user 2026-12-20): the open report
    is «فهرست تأمین‌شده و نشده» — summary/index page with both
    groups' counts+totals, then section «سفارش‌های تأمین‌نشده»
    (only unprocured items), then «سفارش‌های تأمین‌شده» (only
    procured items); a mixed order appears in both sections with
    the respective items and shown-item subtotals. With
    procurement=True/False only that state's items are rendered
    (separate «PDF تأمین‌شده‌ها» / «PDF تأمین‌نشده‌ها»).
    single_order=True (v1.9.6) renders just orders[0], all items,
    no summary page.

    orders: [{order_id, status, created_at, ship_deadline, amount,
    items: [{product_title, dkp, product_variant_id, quantity,
    unit_price, amount, procured_at?, image_url?}]}] newest first.
    Amounts are Digikala Rial. data_dir locates the photo caches
    (order_images/, digikala_images/); None = placeholder."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (PageBreak, Paragraph,
                                    SimpleDocTemplate, Spacer, Table,
                                    TableStyle)

    now = now or datetime.now(TEHRAN_TZ)
    regular, bold = _register_fonts()
    unproc_orders, proc_orders = split_orders_by_procurement(orders)
    unproc_tot = _subset_totals(unproc_orders)
    proc_tot = _subset_totals(proc_orders)
    item_count = sum(len(o.get("items") or []) for o in orders)
    grand_total = sum(int(o.get("amount") or 0) for o in orders)
    grand_purchase = proc_tot["purchase"] + unproc_tot["purchase"]
    purchase_missing = (proc_tot["purchase_missing"]
                        + unproc_tot["purchase_missing"])
    if procurement is None:
        shown_orders, shown_items = len(orders), item_count
        shown_sale, shown_purchase = grand_total, grand_purchase
        shown_missing = purchase_missing
    else:
        _t = proc_tot if procurement else unproc_tot
        shown_orders, shown_items = _t["orders"], _t["items"]
        shown_sale, shown_purchase = _t["sale"], _t["purchase"]
        shown_missing = _t["purchase_missing"]
    stats = {"orders": shown_orders, "items": shown_items,
             "grand_total": shown_sale, "photos": 0,
             "grand_purchase_total": shown_purchase,
             "purchase_missing": shown_missing,
             "procured_items": proc_tot["items"],
             "unprocured_items": unproc_tot["items"],
             "procured_orders": proc_tot["orders"],
             "unprocured_orders": unproc_tot["orders"],
             "procured_purchase_total": proc_tot["purchase"],
             "procured_sale_total": proc_tot["sale"],
             "unprocured_purchase_total": unproc_tot["purchase"],
             "unprocured_sale_total": unproc_tot["sale"]}
    import time as _time
    _photo_budget = {"downloads": 0,
                     "deadline": _time.monotonic()
                     + _PHOTO_TOTAL_BUDGET_S}

    def para(text, style, bold=False):
        return Paragraph(_fa_markup(text, bold=bold), style)

    title_style = ParagraphStyle(
        "t", fontName=bold, fontSize=16, leading=24, alignment=TA_RIGHT)
    section_style = ParagraphStyle(
        "sec", fontName=bold, fontSize=20, leading=30,
        alignment=TA_RIGHT, textColor=colors.HexColor("#1a5276"))
    head_style = ParagraphStyle(
        "h", fontName=bold, fontSize=11, leading=17, alignment=TA_RIGHT,
        textColor=colors.HexColor("#1a5276"))
    order_title_style = ParagraphStyle(
        "ot", fontName=bold, fontSize=ORDER_HEADING_FONT_SIZE,
        leading=ORDER_HEADING_FONT_SIZE + 10, alignment=TA_RIGHT,
        textColor=colors.HexColor("#1a5276"))
    order_meta_style = ParagraphStyle(
        "om", fontName=regular, fontSize=10.5, leading=17,
        alignment=TA_RIGHT, textColor=colors.HexColor("#2e4053"))
    body_style = ParagraphStyle(
        "b", fontName=regular, fontSize=10, leading=16, alignment=TA_RIGHT)
    cell_style = ParagraphStyle(
        "c", fontName=regular, fontSize=9, leading=14, alignment=TA_RIGHT)
    cell_bold = ParagraphStyle(
        "cb", fontName=bold, fontSize=9, leading=14, alignment=TA_RIGHT)
    # v1.13.1: red «تأمین‌نشده» / green «تأمین‌شده» title styles.
    _proc_colors = {"تأمین‌نشده": UNPROCURED_COLOR,
                    "تأمین‌شده": PROCURED_COLOR}
    _proc_order_colors = {"تأمین‌نشده": UNPROCURED_ORDER_COLOR,
                          "تأمین‌شده": PROCURED_ORDER_COLOR}
    title_styles = {
        lbl: ParagraphStyle(
            f"t-{i}", fontName=bold, fontSize=16, leading=24,
            alignment=TA_RIGHT, textColor=colors.HexColor(c))
        for i, (lbl, c) in enumerate(_proc_colors.items())}
    section_styles = {
        lbl: ParagraphStyle(
            f"sec-{i}", fontName=bold, fontSize=20, leading=30,
            alignment=TA_RIGHT, textColor=colors.HexColor(c))
        for i, (lbl, c) in enumerate(_proc_colors.items())}
    head_styles = {
        lbl: ParagraphStyle(
            f"h-{i}", fontName=bold, fontSize=11, leading=17,
            alignment=TA_RIGHT, textColor=colors.HexColor(c))
        for i, (lbl, c) in enumerate(_proc_colors.items())}
    group_styles = {
        lbl: ParagraphStyle(
            f"g-{i}", fontName=bold, fontSize=10, leading=16,
            alignment=TA_RIGHT, textColor=colors.HexColor(c))
        for i, (lbl, c) in enumerate(_proc_colors.items())}
    order_title_styles = {
        lbl: ParagraphStyle(
            f"ot-{i}", fontName=bold,
            fontSize=ORDER_HEADING_FONT_SIZE,
            leading=ORDER_HEADING_FONT_SIZE + 10,
            alignment=TA_RIGHT, textColor=colors.HexColor(c))
        for i, (lbl, c) in enumerate(_proc_order_colors.items())}

    def _group_line(label, tot):
        return (f"{label}: {fa_num(tot['orders'])} سفارش — "
                f"{fa_num(tot['items'])} قلم — "
                f"جمع فروش: {fmt_rial(tot['sale'])} — "
                f"جمع خرید (۷۰٪ باسلام): {fmt_rial(tot['purchase'])}")

    def _index_lines(group_orders, heading, label=None):
        lines = [para(heading,
                      head_styles.get(label, head_style), bold=True)]
        if not group_orders:
            lines.append(para("موردی نیست.", body_style))
        for idx, o in enumerate(group_orders, 1):
            status = ORDER_STATUS_FA.get(o.get("status") or "",
                                         o.get("status") or "—")
            lines.append(para(
                f"{fa_num(idx)}. سفارش {o.get('order_id')} — {status} — "
                f"{fa_num(len(o.get('items') or []))} قلم — "
                f"جمع فروش: {fmt_rial(o.get('amount') or 0)}",
                body_style))
        return lines

    story = []
    if single_order:
        pass  # order heading opens page 1 (v1.9.6)
    elif procurement is not None:
        label = "تأمین‌شده" if procurement else "تأمین‌نشده"
        tot = proc_tot if procurement else unproc_tot
        group = proc_orders if procurement else unproc_orders
        story = [
            para(f"گزارش سفارش‌های {label}", title_styles[label],
                 bold=True),
            para(f"تاریخ گزارش: {fmt_jalali_dt(now)}", body_style),
            para(_group_line(f"سفارش‌های {label}", tot),
                 group_styles[label], bold=True),
            Spacer(1, 6 * mm),
        ] + _index_lines(group, f"فهرست سفارش‌های {label}", label)
    else:
        story = [
            para("فهرست تأمین‌شده و نشده", title_style, bold=True),
            para("گزارش سفارش‌های باز سنگستوون", head_style, bold=True),
            para(f"تاریخ گزارش: {fmt_jalali_dt(now)}", body_style),
            para(f"سفارش‌های باز: {fa_num(len(orders))} سفارش — "
                 f"{fa_num(item_count)} قلم", body_style),
            para(f"جمع کل فروش: {fmt_rial(grand_total)}", body_style),
            para(f"جمع کل خرید (۷۰٪ باسلام): "
                 f"{fmt_rial(grand_purchase)}", body_style),
            Spacer(1, 4 * mm),
            para(_group_line("سفارش‌های تأمین‌نشده", unproc_tot),
                 group_styles["تأمین‌نشده"], bold=True),
            para(_group_line("سفارش‌های تأمین‌شده", proc_tot),
                 group_styles["تأمین‌شده"], bold=True),
            Spacer(1, 6 * mm),
        ]
        story += _index_lines(unproc_orders,
                              "فهرست سفارش‌های تأمین‌نشده",
                              "تأمین‌نشده")
        story.append(Spacer(1, 4 * mm))
        story += _index_lines(proc_orders, "فهرست سفارش‌های تأمین‌شده",
                              "تأمین‌شده")

    header = [para("تأمین", cell_bold, bold=True),
              para("جمع خرید", cell_bold, bold=True),
              para("قیمت خرید (۷۰٪ باسلام)", cell_bold, bold=True),
              para("جمع فروش", cell_bold, bold=True),
              para("قیمت فروش", cell_bold, bold=True),
              para("تعداد", cell_bold, bold=True),
              para("شناسه کالا", cell_bold, bold=True),
              para("عنوان کالا", cell_bold, bold=True),
              para("عکس", cell_bold, bold=True)]
    _no_photo = para("بدون عکس", ParagraphStyle(
        "np", fontName=regular, fontSize=8, leading=12,
        alignment=TA_RIGHT, textColor=colors.HexColor("#808b96")))

    def append_order(order, section_label=None):
        # Every order starts on a NEW page under the large heading
        # (v1.9.5); single-order PDF has no summary page to break
        # from, so its only order opens page 1.
        if not single_order:
            story.append(PageBreak())
        status_fa = ORDER_STATUS_FA.get(order.get("status") or "",
                                        order.get("status") or "—")
        story.append(para(
            f"سفارش {order.get('order_id')}",
            order_title_styles.get(section_label, order_title_style),
            bold=True))
        meta = (f"وضعیت: {status_fa} — "
                f"ثبت: {fmt_jalali(order.get('created_at')) if order.get('created_at') else '—'}")
        if order.get("ship_deadline"):
            meta += f" — مهلت ارسال: {fmt_jalali(order['ship_deadline'])}"
        shown = order.get("items") or []
        if section_label:
            meta += (f" — {fa_num(len(shown))} قلم {section_label} "
                     f"از مجموع {fa_num(order.get('_orig_items', len(shown)))} قلم")
        else:
            done = sum(1 for i in shown if i.get("procured_at"))
            meta += (f" — {fa_num(len(shown))} قلم — تأمین: "
                     f"{fa_num(done)} از {fa_num(len(shown))} قلم")
        if single_order:
            meta += f" — تاریخ گزارش: {fmt_jalali_dt(now)}"
        story.append(para(meta, order_meta_style))
        story.append(Spacer(1, 3 * mm))
        rows = [header]
        order_purchase = 0
        order_missing = 0
        for item in shown:
            qty = int(item.get("quantity") or 1)
            unit = int(item.get("unit_price") or 0)
            line_total = _item_sale_total(item)
            dkp = str(item.get("dkp") or "").removeprefix("DKP-").strip()
            ident = f"DKP-{dkp}" if dkp.isdigit() else (
                f"تنوع {item.get('product_variant_id')}"
                if item.get("product_variant_id") else "—")
            title_text = str(item.get("product_title") or "—")
            if dkp.isdigit():
                title_para = Paragraph(
                    f'<a href="https://www.digikala.com/product/dkp-{dkp}/" '
                    f'color="#1a5276">{_fa_markup(title_text)}</a>',
                    cell_style)
            else:
                title_para = para(title_text, cell_style)
            photo, has_photo = _photo_flowable(
                item, data_dir, _photo_budget, _no_photo)
            if has_photo:
                stats["photos"] += 1
            purchase_unit = _item_purchase_unit(item)
            if purchase_unit:
                purchase_total = purchase_unit * qty
                order_purchase += purchase_total
                purchase_unit_text = fmt_rial(purchase_unit)
                purchase_total_text = fmt_rial(purchase_total)
            else:
                order_missing += 1
                purchase_unit_text = "—"
                purchase_total_text = "—"
            rows.append([
                para("تأمین‌شده" if item.get("procured_at")
                     else "تأمین‌نشده", cell_style),
                para(purchase_total_text, cell_style),
                para(purchase_unit_text, cell_style),
                para(fmt_rial(line_total), cell_style),
                para(fmt_rial(unit), cell_style),
                para(fa_num(qty), cell_style),
                para(ident, cell_style),
                title_para,
                photo,
            ])
        table = Table(rows, colWidths=[17 * mm, 19 * mm, 19 * mm,
                                       19 * mm, 19 * mm, 9 * mm,
                                       21 * mm, 29 * mm, 28 * mm],
                      repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d6eaf8")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#aeb6bf")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
        scope = f"اقلام {section_label} سفارش" if section_label else "سفارش"
        sub = (f"جمع فروش {scope}: {fmt_rial(order.get('amount') or 0)}"
               f" — جمع خرید {scope}: {fmt_rial(order_purchase)}")
        if order_missing:
            sub += (f" ({fa_num(order_missing)} قلم بدون قیمت خرید، "
                    f"در جمع خرید نیست)")
        story.append(para(sub, body_style))

    def append_section(label, group, tot, divider=True):
        if divider:
            story.append(PageBreak())
            story.append(para(f"سفارش‌های {label}",
                              section_styles[label], bold=True))
            story.append(para(_group_line(f"سفارش‌های {label}", tot),
                              group_styles[label], bold=True))
            if not group:
                story.append(Spacer(1, 4 * mm))
                story.append(para(f"قلم {label}‌ای در سفارش‌های باز نیست.",
                                  body_style))
        for order in group:
            append_order(order, section_label=label)
        if group:
            story.append(Spacer(1, 6 * mm))
            story.append(para(
                f"جمع بخش سفارش‌های {label}: "
                f"{fa_num(tot['orders'])} سفارش، "
                f"{fa_num(tot['items'])} قلم — "
                f"جمع فروش: {fmt_rial(tot['sale'])} — "
                f"جمع خرید (۷۰٪ باسلام): {fmt_rial(tot['purchase'])}",
                head_styles[label], bold=True))

    if single_order:
        for order in orders:
            append_order(order)
    elif procurement is not None:
        label = "تأمین‌شده" if procurement else "تأمین‌نشده"
        append_section(label,
                       proc_orders if procurement else unproc_orders,
                       proc_tot if procurement else unproc_tot,
                       divider=False)
    else:
        append_section("تأمین‌نشده", unproc_orders, unproc_tot)
        append_section("تأمین‌شده", proc_orders, proc_tot)

    if orders:
        story.append(Spacer(1, 6 * mm))
    if procurement is not None:
        label = "تأمین‌شده" if procurement else "تأمین‌نشده"
        story.append(para(
            f"جمع کل سفارش‌های {label}: "
            f"{fa_num(shown_orders)} سفارش، {fa_num(shown_items)} قلم — "
            f"جمع فروش: {fmt_rial(shown_sale)} — "
            f"جمع خرید (۷۰٪ باسلام): {fmt_rial(shown_purchase)}",
            head_styles[label], bold=True))
    else:
        story.append(para(
            f"جمع کل فروش: {fmt_rial(grand_total)} — "
            + (f"{fa_num(item_count)} قلم" if single_order else
               f"{fa_num(len(orders))} سفارش، {fa_num(item_count)} قلم"),
            head_style, bold=True))
        story.append(para(
            f"جمع کل خرید (۷۰٪ باسلام): {fmt_rial(grand_purchase)}",
            head_style, bold=True))
        story.append(para(
            f"تأمین‌نشده: {fa_num(unproc_tot['items'])} قلم — "
            f"جمع فروش: {fmt_rial(unproc_tot['sale'])} — "
            f"جمع خرید: {fmt_rial(unproc_tot['purchase'])}",
            head_styles["تأمین‌نشده"], bold=True))
        story.append(para(
            f"تأمین‌شده: {fa_num(proc_tot['items'])} قلم — "
            f"جمع فروش: {fmt_rial(proc_tot['sale'])} — "
            f"جمع خرید: {fmt_rial(proc_tot['purchase'])}",
            head_styles["تأمین‌شده"], bold=True))
    if shown_missing:
        story.append(para(
            f"قیمت خرید {fa_num(shown_missing)} قلم مشخص نیست "
            f"(بدون تطبیق باسلام) و در جمع خرید حساب نشده است.",
            body_style))

    buf = io.BytesIO()
    if single_order and orders:
        doc_title = f"Sangestoon order {orders[0].get('order_id')}"
    elif procurement is True:
        doc_title = "Sangestoon procured orders"
    elif procurement is False:
        doc_title = "Sangestoon unprocured orders"
    else:
        doc_title = "Sangestoon open orders"
    doc = SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
        title=doc_title, author="Sangstone bot")
    doc.build(story)
    pdf = buf.getvalue()
    import re as _re
    stats["pages"] = len(_re.findall(rb"/Type\s*/Page(?![s\w])", pdf))
    return pdf, stats
