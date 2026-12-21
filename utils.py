"""Small Persian formatting helpers shared by handlers.

Shamsi (Jalali) dates — v1.1.0 (user decision 2026-12-07 17:09):
EVERY date the user sees in Telegram/Bale is Shamsi, with Persian
month names and Persian digits (e.g. ۱۶ آذر ۱۴۰۵), times in Tehran
24h. Internal storage and the Digikala API stay ISO Gregorian.
Uses jdatetime when available, with a tested pure-Python
Gregorian→Jalali fallback (same algorithm as jalaali-js) so the bot
never breaks if the package is missing.
"""
from __future__ import annotations

from datetime import date as _date, datetime as _datetime, timezone as _timezone
from zoneinfo import ZoneInfo

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")
TEHRAN_TZ = ZoneInfo("Asia/Tehran")

FA_MONTHS = [
    "فروردین", "اردیبهشت", "خرداد", "تیر", "مرداد", "شهریور",
    "مهر", "آبان", "آذر", "دی", "بهمن", "اسفند",
]

# Weekday names, Monday=0 (datetime.weekday()). Saturday is 5 → «شنبه».
FA_WEEKDAYS = [
    "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه", "شنبه", "یکشنبه",
]

try:  # jdatetime is the primary converter (requirements.txt).
    import jdatetime as _jdatetime
except Exception:  # pragma: no cover - fallback path
    _jdatetime = None


def fa_digits(text: str) -> str:
    """Convert Latin digits in a string to Persian digits."""
    return str(text).translate(FA_DIGITS)


def _gregorian_to_jalali_pure(y: int, m: int, d: int) -> tuple[int, int, int]:
    """Pure-Python Gregorian→Jalali (jalaali-js algorithm)."""
    g_d_m = [0, 31, 59, 90, 120, 151, 181, 212, 243, 273, 304, 334]
    gy = y - 1600
    gm = m - 1
    gd = d - 1
    g_day_no = 365 * gy + (gy + 3) // 4 - (gy + 99) // 100 + (gy + 399) // 400
    g_day_no += g_d_m[gm]  # g_d_m is cumulative, not per-month
    if gm > 1 and ((gy % 4 == 0 and gy % 100 != 0) or (gy % 400 == 0)):
        g_day_no += 1
    g_day_no += gd
    j_day_no = g_day_no - 79
    j_np = j_day_no // 12053
    j_day_no %= 12053
    jy = 979 + 33 * j_np + 4 * (j_day_no // 1461)
    j_day_no %= 1461
    if j_day_no >= 366:
        jy += (j_day_no - 1) // 365
        j_day_no = (j_day_no - 1) % 365
    j_months = [31, 31, 31, 31, 31, 31, 30, 30, 30, 30, 30, 29]
    jm = 0
    while jm < 11 and j_day_no >= j_months[jm]:
        j_day_no -= j_months[jm]
        jm += 1
    return jy, jm + 1, j_day_no + 1


def gregorian_to_jalali(y: int, m: int, d: int) -> tuple[int, int, int]:
    """(year, month, day) Gregorian → (year, month, day) Jalali."""
    if _jdatetime is not None:
        jd = _jdatetime.date.fromgregorian(day=d, month=m, year=y)
        return jd.year, jd.month, jd.day
    return _gregorian_to_jalali_pure(y, m, d)


def parse_gregorian(value) -> _datetime | None:
    """Parse a date/datetime/ISO string into a datetime (Tehran tz
    if naive). Returns None when the value cannot be parsed."""
    if value is None:
        return None
    if isinstance(value, _datetime):
        dt = value
    elif isinstance(value, _date):
        dt = _datetime(value.year, value.month, value.day)
    else:
        text = str(value).strip()
        if not text:
            return None
        try:
            dt = _datetime.fromisoformat(text.replace("Z", "+00:00"))
        except ValueError:
            for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
                try:
                    dt = _datetime.strptime(text, fmt)
                    break
                except ValueError:
                    continue
            else:
                return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TEHRAN_TZ)
    return dt.astimezone(TEHRAN_TZ)


def to_jalali(value) -> tuple[int, int, int] | None:
    """Gregorian date/datetime/ISO string → (jy, jm, jd) or None."""
    dt = parse_gregorian(value)
    if dt is None:
        return None
    return gregorian_to_jalali(dt.year, dt.month, dt.day)


def fmt_jalali(value, with_time: bool = False) -> str:
    """«۱۶ آذر ۱۴۰۵» (or «۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹» with_time=True).
    Unparseable input is returned unchanged (never crashes a reply)."""
    dt = parse_gregorian(value)
    if dt is None:
        return str(value) if value is not None else "—"
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    out = f"{fa_digits(jd)} {FA_MONTHS[jm - 1]} {fa_digits(jy)}"
    if with_time:
        out += f"، ساعت {fa_digits(dt.strftime('%H:%M'))}"
    return out


def fmt_jalali_dt(value) -> str:
    """Date + time, e.g. «۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹»."""
    return fmt_jalali(value, with_time=True)


def fmt_jalali_short(value) -> str:
    """Short date, e.g. «۱۶ آذر» (text labels, ranges)."""
    dt = parse_gregorian(value)
    if dt is None:
        return str(value) if value is not None else "—"
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{fa_digits(jd)} {FA_MONTHS[jm - 1]}"


def fmt_jalali_weekday(value) -> str:
    """Weekday name in Persian, e.g. «شنبه» (2026-12-05 is a Saturday)."""
    dt = parse_gregorian(value)
    if dt is None:
        return ""
    return FA_WEEKDAYS[dt.weekday()]


def fmt_jalali_dt_weekday(value) -> str:
    """Date + time with weekday, e.g. «شنبه ۱۴ آذر ۱۴۰۵، ساعت ۰۷:۱۱»."""
    dt = parse_gregorian(value)
    if dt is None:
        return str(value) if value is not None else "—"
    return f"{FA_WEEKDAYS[dt.weekday()]} {fmt_jalali(value, with_time=True)}"


def fmt_jalali_weekday_date(value) -> str:
    """Date with weekday, e.g. «چهارشنبه ۱۸ آذر ۱۴۰۵». The stored ship
    deadline is always midnight, so no time is shown (an hour of
    ۰۰:۰۰ would be misleading)."""
    dt = parse_gregorian(value)
    if dt is None:
        return str(value) if value is not None else "—"
    return f"{FA_WEEKDAYS[dt.weekday()]} {fmt_jalali(value)}"


def fmt_time_remaining(deadline, now=None) -> str | None:
    """Time left until a deadline, in Persian, e.g. «۱ روز و ۳ ساعت
    مانده» / «۵ ساعت مانده» / «۴۵ دقیقه مانده» / «۲ روز از مهلت
    گذشته» (overdue). Returns None when the deadline is unparseable.
    Computed at display time from the cached value — sub-millisecond,
    no DB query, no live call (500 ms KPI safe)."""
    dt = parse_gregorian(deadline)
    if dt is None:
        return None
    ref = now if now is not None else _datetime.now(TEHRAN_TZ)
    if ref.tzinfo is None:
        ref = ref.replace(tzinfo=TEHRAN_TZ)
    total = (dt - ref).total_seconds()
    overdue = total < 0
    total = abs(total)
    days = int(total // 86400)
    hours = int((total % 86400) // 3600)
    minutes = int((total % 3600) // 60)
    if days >= 1:
        text = f"{fa_digits(days)} روز"
        if hours:
            text += f" و {fa_digits(hours)} ساعت"
    elif hours >= 1:
        text = f"{fa_digits(hours)} ساعت"
        if not overdue and dt.date() == ref.date():
            text = "امروز — " + text
    elif minutes >= 1:
        text = f"{fa_digits(minutes)} دقیقه"
    else:
        text = "کمتر از یک دقیقه"
    return text + (" از مهلت گذشته" if overdue else " مانده")


EN_MONTHS = [
    "Jan", "Feb", "Mar", "Apr", "May", "Jun",
    "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
]

# Jalali month names transliterated into Latin script — for chart
# labels only (v1.1.5). Same months as FA_MONTHS, Latin letters.
EN_JALALI_MONTHS = [
    "Farvardin", "Ordibehesht", "Khordad", "Tir", "Mordad", "Shahrivar",
    "Mehr", "Aban", "Azar", "Dey", "Bahman", "Esfand",
]


def fmt_chart_date(value) -> str:
    """CHART-ONLY date label, v1.1.5 (user correction 2026-12-07 20:25):
    Jalali day + English transliterated month name, e.g. «16 Azar»,
    «1 Farvardin», «18 Ordibehesht». NOT Gregorian — v1.1.4 used
    Gregorian «Dec 7» and the user corrected it: chart dates stay
    Jalali, only the SCRIPT is Latin (Persian renders garbled inside
    matplotlib images). Bot TEXT (messages, captions, buttons) stays
    Shamsi/Persian via fmt_jalali_short; only the inside of chart
    images uses this. Unparseable input is returned unchanged."""
    dt = parse_gregorian(value)
    if dt is None:
        return str(value) if value is not None else "-"
    jy, jm, jd = gregorian_to_jalali(dt.year, dt.month, dt.day)
    return f"{jd} {EN_JALALI_MONTHS[jm - 1]}"


def fmt_jalali_month(month_key: str) -> str:
    """Internal «YYYY-MM» month key → «آذر ۱۴۰۵»."""
    try:
        y, m = str(month_key).split("-")[:2]
        jy, jm, _ = gregorian_to_jalali(int(y), int(m), 1)
        return f"{FA_MONTHS[jm - 1]} {fa_digits(jy)}"
    except Exception:
        return str(month_key)


def month_key_today() -> str:
    """Internal Gregorian «YYYY-MM» key for the current Tehran month
    (storage only — never shown to the user)."""
    now = _datetime.now(TEHRAN_TZ)
    return f"{now.year:04d}-{now.month:02d}"


def tehran_now_jalali() -> str:
    """Current Tehran date + time in Shamsi, e.g. «۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹»."""
    return fmt_jalali_dt(_datetime.now(TEHRAN_TZ))


# --- Bale rendering ---------------------------------------------------
# Official Bale docs (docs.bale.ai, sendMessage → قالب‌بندی متن):
# "متن تمامی پیام‌های ارسالی در بله به شکل Markdown قالب‌بندی می‌شوند."
# Bale has NO parse_mode parameter — it always renders Markdown:
# bold is *text* (with a space before the first * and after the second),
# italic is _text_, links are [text](url). HTML tags are shown LITERALLY
# (the bug reported 2026-12-07: «<b>📦 سفارش‌ها:</b>» on Bale), so every
# HTML message must be converted before it is sent to Bale. There is no
# documented pre-formatted/code-fence block in Bale, so <pre> tables are
# sent as plain aligned text (no fence, no tags) — readable, no leak.
import html as _html
import re as _re


def to_bale_markdown(html_text: str) -> str:
    """Convert the bot's HTML subset (<b>, <i>, <a>, <pre>, entities)
    to Bale Markdown. Guarantees no HTML tag survives. Order matters:
    real tags are converted/stripped FIRST, entities are unescaped
    LAST — so a literal "<" that was entity-encoded in the source
    (e.g. inside a table cell) survives as literal text instead of
    being stripped as a tag. <pre> tables become plain aligned text
    (no documented code-fence block exists in Bale)."""
    text = str(html_text or "")
    text = _re.sub(r"<b>(.*?)</b>", r"*\1*", text, flags=_re.DOTALL | _re.IGNORECASE)
    text = _re.sub(r"<strong>(.*?)</strong>", r"*\1*", text, flags=_re.DOTALL | _re.IGNORECASE)
    text = _re.sub(r"<i>(.*?)</i>", r"_\1_", text, flags=_re.DOTALL | _re.IGNORECASE)
    text = _re.sub(r"<em>(.*?)</em>", r"_\1_", text, flags=_re.DOTALL | _re.IGNORECASE)
    text = _re.sub(r'<a\s+href="([^"]*)">(.*?)</a>', r"[\2](\1)", text, flags=_re.DOTALL | _re.IGNORECASE)
    text = _re.sub(r"<[^>]+>", "", text)  # any leftover tag is stripped
    text = _html.unescape(text)
    return text


def assert_no_html_leak(text: str) -> None:
    """Raise if any HTML tag survives (pre-start validation helper)."""
    if _re.search(r"</?[a-zA-Z][^>]*>", text):
        raise AssertionError(f"HTML tag leaked into Bale text: {text[:120]!r}")


def fa_num(value) -> str:
    """Render an int/float with Persian digits and thousands separators.
    Floats use ONE decimal, no trailing zero (v1.1.1 audit M14/L4:
    «۳۳٫۳۰٪» and «۰٫۲۰ در روز» were wrong — now «۳۳٫۳٪» / «۰٫۲ در روز»)."""
    if isinstance(value, float):
        if value == int(value):
            text = f"{value:,.0f}"
        else:
            text = f"{value:,.1f}"
    else:
        text = f"{value:,}"
    return text.translate(FA_DIGITS)


def fmt_rial(amount) -> str:
    """Format a Digikala/Basalam amount. Amounts are Rial — the label
    used to say تومان (v1.2.3 and earlier), which overstated every
    amount 10x. No numeric conversion: the stored value already is Rial."""
    return f"{fa_num(amount)} ریال"


def fmt_toman(amount) -> str:
    """Format a BASALAM amount in Toman (v1.3.0). Basalam displays
    Toman, so its listing price is shown in Toman with Persian
    digits. Digikala amounts stay Rial via fmt_rial — never mix."""
    return f"{fa_num(amount)} تومان"


def parse_price(text: str) -> int | None:
    """Parse a user-typed price to Rial (Persian/Arabic digits).

    Explicit «تومان» converts x10 to Rial (review 2026-12-21: goal
    «۱۰۰٬۰۰۰ تومان» was stored as 100,000 Rial, 10x under); explicit
    or absent unit is Rial at face value."""
    if not text:
        return None
    is_toman = "تومان" in text
    cleaned = (
        text.strip()
        .replace(",", "")
        .replace("٬", "")
        .replace(" ", "")
        .replace("ریال", "")
        .replace("تومان", "")
        .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        .translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    )
    if not cleaned.isdigit():
        return None
    value = int(cleaned) * (10 if is_toman else 1)
    return value if 0 < value < 10_000_000_000 else None


def fmt_percent(value: float) -> str:
    return f"{fa_num(round(value * 100, 1))}٪"
