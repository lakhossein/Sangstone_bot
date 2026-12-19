"""Daily product-status report + open-orders PDF (v1.7.0, warm-up v1.8.2).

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
RTL PDF. Digikala amounts are Rial. The Persian font is the system
Noto Sans Arabic (never committed to GitHub); text is reshaped +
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


def _status_fa(status: str | None) -> str:
    return STATUS_FA.get(status or "", status or "—")


def daily_report_text(*, counts: dict, baseline: dict | None,
                      events: list[dict], now: datetime) -> str:
    """Persian daily status-change report (pure; fixture-testable).

    counts/baseline: {panel_status: n}. events: last-24h rows with
    old_status (None = first seen / newly registered) and
    new_status. baseline None = first run: current counts only, no
    fabricated deltas."""
    lines = [f"<b>📊 گزارش روزانه وضعیت محصولات</b> — {fmt_jalali(now)}"]
    new_count = sum(1 for e in events if not e.get("old_status"))
    transitions = Counter(
        (e.get("old_status"), e.get("new_status"))
        for e in events if e.get("old_status")
        and e.get("old_status") != e.get("new_status"))
    if baseline is None:
        lines.append("این اولین گزارش است؛ مبنای مقایسه از امروز "
                     "ثبت شد و از فردا تغییرات روزانه گزارش می‌شود.")
        if new_count:
            lines.append(f"• {fa_num(new_count)} محصول جدید ثبت شد")
    else:
        deltas = []
        for status in STATUS_ORDER:
            diff = int(counts.get(status, 0)) - int(baseline.get(status, 0))
            if diff > 0:
                deltas.append(f"• {_status_fa(status)}: {fa_num(diff)} تا بیشتر شد")
            elif diff < 0:
                deltas.append(f"• {_status_fa(status)}: {fa_num(-diff)} تا کمتر شد")
        if not new_count and not deltas and not transitions:
            lines.append("در ۲۴ ساعت گذشته تغییری در وضعیت محصولات نبود.")
        else:
            lines.append("تغییرات ۲۴ ساعت گذشته:")
            if new_count:
                lines.append(f"• {fa_num(new_count)} محصول جدید ثبت شد")
            lines.extend(deltas)
            for (old, new), n in transitions.most_common(8):
                lines.append(f"• از «{_status_fa(old)}» به «{_status_fa(new)}»: "
                             f"{fa_num(n)} کالا")
    lines.append("")
    lines.append("<b>وضعیت فعلی محصولات:</b>")
    total = 0
    for status in STATUS_ORDER:
        n = int(counts.get(status, 0))
        total += n
        if n:
            lines.append(f"• {_status_fa(status)}: {fa_num(n)}")
    lines.append(f"• مجموع: {fa_num(total)} کالا")
    return "\n".join(lines)


async def build_daily_report(db_path: str, now: datetime | None = None):
    """(text, counts, has_baseline) for the 09:00 report. Baseline =
    latest snapshot taken before today 00:00 Tehran (yesterday's
    report snapshot, or the deploy-day seed)."""
    from db import (catalog_counts_dict, latest_status_snapshot,
                    status_events_since)
    now = now or datetime.now(TEHRAN_TZ)
    counts = await catalog_counts_dict(db_path)
    day_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    baseline_row = await latest_status_snapshot(
        db_path, before=day_start.isoformat())
    baseline = baseline_row["counts"] if baseline_row else None
    since = (now - timedelta(hours=24)).isoformat()
    events = await status_events_since(db_path, since)
    text = daily_report_text(counts=counts, baseline=baseline,
                             events=events, now=now)
    return text, counts, baseline is not None


# -- open-orders PDF -------------------------------------------------

_FONT_CANDIDATES = [
    ("/usr/share/fonts/truetype/noto/NotoSansArabic-Regular.ttf",
     "/usr/share/fonts/truetype/noto/NotoSansArabic-Bold.ttf"),
    ("/usr/share/fonts/truetype/noto/NotoNaskhArabic-Regular.ttf",
     "/usr/share/fonts/truetype/noto/NotoNaskhArabic-Bold.ttf"),
    ("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
     "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
]


def _register_fonts() -> tuple[str, str]:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for regular, bold in _FONT_CANDIDATES:
        if os.path.exists(regular) and os.path.exists(bold):
            if "FaRegular" not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont("FaRegular", regular))
                pdfmetrics.registerFont(TTFont("FaBold", bold))
                # Noto Arabic has no Latin letters (AV01/DKP vanished
                # in the first render) — Latin runs get DejaVu.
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
        build_open_orders_pdf([{
            "order_id": "warmup", "status": "pending",
            "created_at": None, "ship_deadline": None, "amount": 0,
            "items": [{"product_title": "گرم‌کردن AV01", "dkp": None,
                       "product_variant_id": None, "quantity": 1,
                       "unit_price": 0, "amount": 0}]}])
        _PDF_WARMED = True
    return (_time.perf_counter() - t0) * 1000


def build_open_orders_pdf(orders: list[dict],
                          now: datetime | None = None) -> tuple[bytes, dict]:
    """PDF bytes + stats for ALL open orders with EVERY item.

    orders: [{order_id, status, created_at, ship_deadline, amount,
    items: [{product_title, dkp, product_variant_id, quantity,
    unit_price, amount}]}]. Amounts are Digikala Rial."""
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_RIGHT
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import (Paragraph, SimpleDocTemplate,
                                    Spacer, Table, TableStyle)
    from xml.sax.saxutils import escape as xml_escape

    now = now or datetime.now(TEHRAN_TZ)
    regular, bold = _register_fonts()
    item_count = sum(len(o.get("items") or []) for o in orders)
    grand_total = sum(int(o.get("amount") or 0) for o in orders)
    stats = {"orders": len(orders), "items": item_count,
             "grand_total": grand_total}

    def para(text, style, bold=False):
        return Paragraph(_fa_markup(text, bold=bold), style)

    title_style = ParagraphStyle(
        "t", fontName=bold, fontSize=16, leading=24, alignment=TA_RIGHT)
    head_style = ParagraphStyle(
        "h", fontName=bold, fontSize=11, leading=17, alignment=TA_RIGHT,
        textColor=colors.HexColor("#1a5276"))
    body_style = ParagraphStyle(
        "b", fontName=regular, fontSize=10, leading=16, alignment=TA_RIGHT)
    cell_style = ParagraphStyle(
        "c", fontName=regular, fontSize=9, leading=14, alignment=TA_RIGHT)
    cell_bold = ParagraphStyle(
        "cb", fontName=bold, fontSize=9, leading=14, alignment=TA_RIGHT)

    story = [
        para("گزارش سفارش‌های باز سنگستوون", title_style, bold=True),
        para(f"تاریخ گزارش: {fmt_jalali_dt(now)}", body_style),
        para(f"سفارش‌های باز: {fa_num(len(orders))} سفارش — "
             f"{fa_num(item_count)} قلم", body_style),
        para(f"مبلغ کل سفارش‌های باز: {fmt_rial(grand_total)}", body_style),
        Spacer(1, 6 * mm),
    ]
    # RTL table: first column in the list renders leftmost, so the
    # title column goes LAST to sit at the right edge.
    header = [para("جمع قلم", cell_bold, bold=True),
              para("قیمت واحد", cell_bold, bold=True),
              para("تعداد", cell_bold, bold=True),
              para("شناسه کالا", cell_bold, bold=True),
              para("عنوان کالا", cell_bold, bold=True)]
    for order in orders:
        status_fa = ORDER_STATUS_FA.get(order.get("status") or "",
                                        order.get("status") or "—")
        head = (f"سفارش {order.get('order_id')} — {status_fa} — "
                f"ثبت: {fmt_jalali(order.get('created_at')) if order.get('created_at') else '—'}")
        if order.get("ship_deadline"):
            head += f" — مهلت ارسال: {fmt_jalali(order['ship_deadline'])}"
        story.append(para(head, head_style, bold=True))
        rows = [header]
        for item in order.get("items") or []:
            qty = int(item.get("quantity") or 1)
            unit = int(item.get("unit_price") or 0)
            line_total = int(item.get("amount") or 0) or unit * qty
            dkp = str(item.get("dkp") or "").removeprefix("DKP-").strip()
            ident = f"DKP-{dkp}" if dkp.isdigit() else (
                f"تنوع {item.get('product_variant_id')}"
                if item.get("product_variant_id") else "—")
            title_text = str(item.get("product_title") or "—")
            if dkp.isdigit():
                # Clickable Digikala link on the title itself.
                title_para = Paragraph(
                    f'<a href="https://www.digikala.com/product/dkp-{dkp}/" '
                    f'color="#1a5276">{_fa_markup(title_text)}</a>',
                    cell_style)
            else:
                title_para = para(title_text, cell_style)
            rows.append([
                para(fmt_rial(line_total), cell_style),
                para(fmt_rial(unit), cell_style),
                para(fa_num(qty), cell_style),
                para(ident, cell_style),
                title_para,
            ])
        table = Table(rows, colWidths=[30 * mm, 30 * mm, 14 * mm,
                                       30 * mm, 76 * mm],
                      repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#d6eaf8")),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#aeb6bf")),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]))
        story.append(table)
        story.append(para(
            f"جمع سفارش: {fmt_rial(order.get('amount') or 0)}", body_style))
        story.append(Spacer(1, 5 * mm))
    story.append(para(
        f"جمع کل: {fmt_rial(grand_total)} — {fa_num(len(orders))} سفارش، "
        f"{fa_num(item_count)} قلم", head_style, bold=True))

    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4, rightMargin=15 * mm, leftMargin=15 * mm,
        topMargin=15 * mm, bottomMargin=15 * mm,
        title="Sangestoon open orders", author="Sangstone bot")
    doc.build(story)
    return buf.getvalue(), stats
