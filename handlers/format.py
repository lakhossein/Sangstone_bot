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

import asyncio
import re
from html import escape

from telegram import InlineKeyboardButton

from utils import fmt_jalali, fmt_jalali_dt, fmt_jalali_month, fmt_jalali_short

__all__ = [
    "title", "home_row", "back_row", "footer_rows", "fmt_table",
    "fmt_jalali", "fmt_jalali_dt", "fmt_jalali_month", "fmt_jalali_short",
    "kv", "kv_html", "card", "empty_state", "page_text", "breadcrumb",
    "remember_view", "last_view", "PAGE_SIZE", "answer_query",
    "edit_text_or_caption", "delete_message_quietly", "is_photo_message",
    "DIVIDER", "section", "join_blocks", "truncate_words", "short_label",
    "rich", "isolate_latin", "MAX_MESSAGE_CHARS", "trim_caption",
]


def is_photo_message(message) -> bool:
    """True when a message carries a photo (v1.2.2).

    A photo message cannot be edited into a text message or vice
    versa — only delete + resend converts between the two types."""
    return bool(getattr(message, "photo", None))


async def delete_message_quietly(message) -> None:
    """Delete a message, ignoring every failure (already gone, too
    old for Bale's 48h delete window, etc.). Never raises."""
    if message is None:
        return
    try:
        await message.delete()
    except Exception:
        pass


async def edit_text_or_caption(query, text: str, markup) -> None:
    """Edit a message that may be text or a photo (v1.2.2).

    Generalised from analytics._edit_text_or_caption (v1.1.2 P0-2):
    a photo message gets its caption edited, a text message its
    text. Falls back to a plain text edit if the caption edit fails
    (e.g. an old message whose caption cannot be edited)."""
    msg = query.message
    if is_photo_message(msg):
        try:
            await query.edit_message_caption(caption=text, reply_markup=markup, parse_mode="HTML")
            return
        except Exception:
            pass
    await query.edit_message_text(text, reply_markup=markup, parse_mode="HTML")


def answer_query(query, text: str | None = None) -> None:
    """Acknowledge a button tap WITHOUT awaiting it (v1.1.3).

    query.answer() is a full Telegram/Bale API round-trip (~200–260 ms
    median through the egress proxy). Every callback handler used to
    `await` it before doing anything, so a tap paid TWO round-trips
    in series (answer, then the edit) — ~410–530 ms median, over the
    500 ms KPI on any spike. Scheduling the answer as a task lets the
    edit go out in parallel; the answer still gets sent (it only
    clears the spinner / shows the toast), and the visible update
    arrives after ~1 round-trip instead of ~2. The task is
    fire-and-forget by design — if it fails, the edit still lands
    and the user sees the result; the spinner just lingers."""
    try:
        task = asyncio.create_task(
            query.answer(text) if text is not None else query.answer())
        # Keep a reference so the task isn't garbage-collected before
        # it runs (harmless if the loop is busy — it runs next tick).
        answer_query._tasks.add(task)
        task.add_done_callback(answer_query._tasks.discard)
    except RuntimeError:
        # No running loop (unit tests calling handlers synchronously):
        # fall back to nothing — the edit that follows is the reply.
        pass


answer_query._tasks: set = set()

# --- Readability overhaul (v1.13.0) -----------------------------------
# User 2026-12-20: «داده‌ها تو هم تو هم رفته و اصلا خوانایی نداره.
# می‌خوام کلا روی خوانایی در متون زیاد کار کنی». Shared rules for
# every long screen: one item per block with a blank-line separator,
# label:value each on its own line, titles wrap (never hard-cut
# mid-word in body text), section headings with a divider, page
# counts with the total, and Latin/number runs bidi-isolated so an
# RTL line cannot scramble a model code or an id.
DIVIDER = "─" * 18
MAX_MESSAGE_CHARS = 3500  # safely under Telegram/Bale limits
_LRI = "\u2066"  # LEFT-TO-RIGHT ISOLATE
_PDI = "\u2069"  # POP DIRECTIONAL ISOLATE
_LATIN_RUN = re.compile(r"[A-Za-z][A-Za-z0-9_\-]*")
_DIGIT_RUN = re.compile(r"\d[\d\-]*\d|\d")


_URL_RUN = re.compile(r"https?://[^\s<]+")


def isolate_latin(escaped_text: str) -> str:
    """Wrap Latin runs (model codes AV01, DKP-123) in bidi isolates.
    Input must already be HTML-escaped; isolates are plain unicode
    and survive Bale Markdown conversion untouched. URLs are left
    whole (isolating their parts would break the link)."""
    text = str(escaped_text)
    out, pos = [], 0
    for m in _URL_RUN.finditer(text):
        out.append(_LATIN_RUN.sub(
            lambda x: f"{_LRI}{x.group()}{_PDI}", text[pos:m.start()]))
        out.append(f"{_LRI}{m.group()}{_PDI}")
        pos = m.end()
    out.append(_LATIN_RUN.sub(
        lambda x: f"{_LRI}{x.group()}{_PDI}", text[pos:]))
    return "".join(out)


def rich(text) -> str:
    """Escape + bidi-isolate: the safe way to put a title/id in a
    body line."""
    return isolate_latin(escape(str(text if text is not None else "")))


def truncate_words(text, limit: int) -> str:
    """Truncate at a WORD boundary with «…» — never mid-word
    (v1.13.0; the old [:22] cuts sliced Persian words in half)."""
    clean = " ".join(str(text or "").split())
    if len(clean) <= limit:
        return clean
    cut = clean[:limit].rsplit(" ", 1)[0].rstrip(" ،؛:.-")
    return (cut or clean[:limit].rstrip()) + "…"


def short_label(text, limit: int = 40) -> str:
    """Button label: word-boundary truncation (buttons may shorten,
    body text may not)."""
    return truncate_words(text, limit)


def section(heading: str) -> str:
    """Section heading block: bold heading + divider line."""
    return f"<b>{escape(heading)}</b>\n{DIVIDER}"


def trim_caption(text: str, limit: int = 900) -> str:
    """Caption guard: cut at a LINE boundary (never mid-word/tag)
    with «…» when over the photo-caption limit."""
    text = str(text or "")
    if len(text) <= limit:
        return text
    cut = text[:limit - 1].rsplit("\n", 1)[0].rstrip()
    return (cut or text[:limit - 1].rstrip()) + "\n…"


def join_blocks(blocks: list[str]) -> list[str]:
    """Flatten item blocks with a blank line between items."""
    out: list[str] = []
    for block in blocks:
        if not block:
            continue
        if out:
            out.append("")
        out.extend(str(block).split("\n"))
    return out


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
    return f"• {escape(str(label))}: {rich(value)}"


def kv_html(label: str, html_value: str) -> str:
    """kv() for a TRUSTED HTML value (e.g. an <a href> link built by
    the handler itself from a validated numeric id). Label is still
    escaped; the value is NOT — passing a link through kv() escapes
    the tag (&lt;a href=&quot;…), Telegram shows it literally and
    Bale strips it to plain text, so the link is not tappable
    (v1.6.4, user screenshot 2026-12-18 23:38). Never pass
    user/API-supplied text here unescaped."""
    return f"• {escape(str(label))}: {html_value}"


def breadcrumb(*parts: str) -> str:
    """«خانه › سفارش‌ها» — plain text breadcrumb, first line of a card."""
    return " › ".join("خانه" if p == "home" else p for p in parts)


def page_text(page: int, total: int, total_items: int | None = None) -> str:
    """Page indicator as PLAIN TEXT — never a noop button (audit M1).
    v1.13.0: carries the grand total too («صفحه ۲ از ۱۰ — مجموع ۴۷»)
    so a long list never hides how much there is."""
    from utils import fa_num
    text = f"صفحه {fa_num(page)} از {fa_num(total)}"
    if total_items is not None:
        text += f" — مجموع {fa_num(total_items)}"
    return text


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
        parts.append("")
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
