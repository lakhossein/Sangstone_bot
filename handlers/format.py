"""Shared reply formatting — Design B (Card-Style Short Sections), v1.1.1.

WINNER of the UI design test (see UI_DESIGN_VARIANTS.md): Design B,
with Design D's label:value lines (no <pre> tables anywhere) and
Design C's hard caps (max 5 items per page/list).

Every handler renders through the helpers here — no per-handler
copy-paste formatting, so the look cannot drift:
- card(): bold title (1 line) → key line → • label: value lines →
  italic freshness line last. Bold only the title (and at most one
  key figure, via <b> inside the key line).
- kv(): one «• برچسب: مقدار» line, value HTML-escaped.
- page_text(): «صفحه ۲ از ۱۰» as PLAIN TEXT (never a noop button).
- empty_state(): uniform bold title + one-line explanation + home row.
- remember_view()/last_view(): track the section the user is looking
  at so «🔄 به‌روزرسانی» can re-render it (audit H1).
- fmt_table(): DEPRECATED — kept only so old imports don't break.
  No handler uses it in v1.1.1; tables are <pre> (LTR, fragile on
  phones, broken on Bale) and were removed from every screen.

All dates shown to the user are Shamsi (Jalali) with Persian month
names and Persian digits — see utils.fmt_jalali* (re-exported here).
Internal storage and the Digikala API stay ISO Gregorian.
"""
from __future__ import annotations

from html import escape

from telegram import InlineKeyboardButton

from utils import fmt_jalali, fmt_jalali_dt, fmt_jalali_month, fmt_jalali_short

__all__ = [
    "title", "home_row", "back_row", "footer_rows", "fmt_table",
    "fmt_jalali", "fmt_jalali_dt", "fmt_jalali_month", "fmt_jalali_short",
    "kv", "card", "empty_state", "page_text", "breadcrumb",
    "remember_view", "last_view", "PAGE_SIZE",
]

PAGE_SIZE = 5  # Design C cap: max 5 items per page/list, everywhere.


def title(emoji: str, text: str) -> str:
    return f"<b>{emoji} {escape(text)}</b>"


# --- Button design B (v1.1.2 winner, see UI_BUTTON_DESIGNS.md) ---
# One primary per screen (position, not colour — neither platform lets
# a bot colour buttons); footer is always [▶ بازگشت][🔄 تازه‌کردن]
# + [🏠 منوی اصلی] full-width. «بازگشت» = one level up, «منوی اصلی»
# = home — never two words for one destination. Labels follow the
# glossary: «تازه‌کردن» (was «به‌روزرسانی»), masdar + object,
# ≤ 2 words, ≤ 24 chars, one leading emoji max, one emoji = one
# meaning. Pagination arrows are RTL: «قبلی ▶» / «◀ بعدی».

def home_row() -> list[InlineKeyboardButton]:
    return [InlineKeyboardButton("🔄 تازه‌کردن", callback_data="refresh:now"),
            InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")]


def back_row(back_cb: str, label: str = "▶ بازگشت") -> list[InlineKeyboardButton]:
    """Back one level up (v1.1.2: was dead code returning more:home)."""
    return [InlineKeyboardButton(label, callback_data=back_cb)]


def footer_rows(back_cb: str | None = None) -> list[list[InlineKeyboardButton]]:
    """Standard Design-B footer for detail screens. back_cb is the
    callback that goes one level up (e.g. 'orders:page:0', 'q:list',
    'analytics:list'); top-level screens (no parent) use home_row()."""
    refresh_btn = InlineKeyboardButton("🔄 تازه‌کردن", callback_data="refresh:now")
    home_btn = InlineKeyboardButton("🏠 منوی اصلی", callback_data="more:home")
    if back_cb:
        return [[InlineKeyboardButton("▶ بازگشت", callback_data=back_cb), refresh_btn],
                [home_btn]]
    return [[refresh_btn, home_btn]]


def kv(label: str, value: str) -> str:
    """One «• برچسب: مقدار» line (Design D). Value is HTML-escaped."""
    return f"• {escape(str(label))}: {escape(str(value))}"


def breadcrumb(*parts: str) -> str:
    """«خانه › سفارش‌ها» — plain text breadcrumb, first line of a card."""
    return " › ".join("خانه" if p == "home" else p for p in parts)


def page_text(page: int, total: int) -> str:
    """Page indicator as PLAIN TEXT — never a noop button (audit M1)."""
    from utils import fa_num
    return f"صفحه {fa_num(page)} از {fa_num(total)}"


def card(emoji: str, title_text: str, key: str | None = None,
         lines: list[str] | None = None, fresh: str | None = None,
         crumb: str | None = None) -> str:
    """Design B card: bold title → key line → label:value lines →
    italic freshness line last. `lines` are already-formatted (use
    kv() for label:value lines); `fresh` is the freshness line."""
    parts = []
    if crumb:
        parts.append(f"<i>{escape(crumb)}</i>")
    parts.append(title(emoji, title_text))
    if key:
        parts.append(key)
    if lines:
        parts.extend(lines)
    if fresh:
        parts.append("")
        parts.append(f"<i>{escape(fresh)}</i>")
    return "\n".join(parts)


def empty_state(emoji: str, title_text: str, explanation: str, fresh: str | None = None) -> str:
    """Uniform empty state (audit M9): bold title + one line + freshness."""
    return card(emoji, title_text, lines=[escape(explanation)], fresh=fresh)


def remember_view(context, kind: str, page: int = 1, arg: str = "") -> None:
    """Remember which section the user is viewing, so refresh can
    re-render it (audit H1). Stored in user_data; best effort only."""
    try:
        context.user_data["last_view"] = {"kind": kind, "page": page, "arg": arg}
    except Exception:
        pass


def last_view(context) -> dict | None:
    try:
        return context.user_data.get("last_view")
    except Exception:
        return None


def fmt_table(headers: list[str], rows: list[list[str]], max_width: int = 34) -> str:
    """DEPRECATED in v1.1.1 — kept for backward compatibility only.
    No handler renders a table anymore (Design B + D): <pre> tables are
    LTR, fragile on phones and broken on Bale. Use card()/kv() instead."""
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
