"""Small Persian formatting helpers shared by handlers."""
from __future__ import annotations

FA_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def fa_num(value) -> str:
    """Render an int/float with Persian digits and thousands separators."""
    if isinstance(value, float):
        text = f"{value:,.0f}" if value == int(value) else f"{value:,.2f}"
    else:
        text = f"{value:,}"
    return text.translate(FA_DIGITS)


def fmt_toman(amount) -> str:
    return f"{fa_num(amount)} تومان"


def parse_price(text: str) -> int | None:
    """Parse a user-typed price (Persian/Arabic digits, commas, spaces)."""
    if not text:
        return None
    cleaned = (
        text.strip()
        .replace(",", "")
        .replace("٬", "")
        .replace(" ", "")
        .replace("تومان", "")
        .translate(str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789"))
        .translate(str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789"))
    )
    if not cleaned.isdigit():
        return None
    value = int(cleaned)
    return value if 0 < value < 10_000_000_000 else None


def fmt_percent(value: float) -> str:
    return f"{fa_num(round(value * 100, 1))}٪"
