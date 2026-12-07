"""Shared reply formatting (v1.1.0 UI).

One place for the bot's look, used by ALL handlers:
- bold titles: <b>…</b> with HTML parse mode (Telegram and Bale both
  accept HTML parse mode — Bale's Bot API mirrors Telegram's);
- key numbers first, short sections;
- monospace aligned tables in <pre>…</pre> (same on Telegram and
  Bale — Bale renders <pre> the same way; tables are kept narrow so
  they fit a phone screen);
- freshness line «آخرین به‌روزرسانی: ۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹» (Shamsi);
- consistent «🔄 به‌روزرسانی» / «🏠 منوی اصلی» on every submenu.

All dates shown to the user are Shamsi (Jalali) with Persian month
names and Persian digits — see utils.fmt_jalali* (re-exported here).
Internal storage and the Digikala API stay ISO Gregorian.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton

from utils import fmt_jalali, fmt_jalali_dt, fmt_jalali_month, fmt_jalali_short

__all__ = [
    "title", "home_row", "back_row", "fmt_table",
    "fmt_jalali", "fmt_jalali_dt", "fmt_jalali_month", "fmt_jalali_short",
]


def title(emoji: str, text: str) -> str:
    return f"<b>{emoji} {escape(text)}</b>"


def home_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton("🔄 به‌روزرسانی", callback_data="refresh:now"),
            InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]


def back_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton("🔙 بازگشت", callback_data="more:home")]


def fmt_table(headers: list[str], rows: list[list[str]], max_width: int = 34) -> str:
    """Monospace aligned table inside <pre>. Columns are padded to the
    widest cell (capped); long cells are truncated with … so the table
    never overflows a phone screen."""
    if not rows:
        return ""
    cols = len(headers)
    widths = [len(h) for h in headers]
    clean: list[list[str]] = []
    for r in rows:
        cells = []
        for i in range(cols):
            cell = str(r[i]) if i < len(r) else ""
            cell = " ".join(cell.split())
            widths[i] = max(widths[i], min(len(cell), max_width))
            cells.append(cell)
        clean.append(cells)
    widths = [min(w, max_width) for w in widths]

    def _line(cells: list[str]) -> str:
        parts = []
        for i, c in enumerate(cells):
            c = c[: widths[i] - 1] + "…" if len(c) > widths[i] else c
            parts.append(c.ljust(widths[i]))
        return "  ".join(parts).rstrip()

    lines = [_line(headers), "─" * min(sum(widths) + 2 * (cols - 1), 38)]
    lines += [_line(r) for r in clean]
    return "<pre>" + escape("\n".join(lines)) + "</pre>"
