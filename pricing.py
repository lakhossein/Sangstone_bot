"""Pricing helpers: profit after commission + smart price suggestion.

Commission is NOT a universal constant: it is configurable (see config)
and can be overridden per product. The 25% figure seen for one Sangestoon
item is only the default.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class PriceSuggestion:
    suggested_price: int
    reason: str
    buybox_price: int | None = None
    sales_speed_per_day: float = 0.0


def profit_after_commission(price: int, cost: int, commission_rate: float) -> int:
    """Net profit on one unit after Digikala commission (and cost)."""
    return int(round(price * (1 - commission_rate) - cost))


def profit_margin(price: int, cost: int, commission_rate: float) -> float:
    if price <= 0:
        return 0.0
    return profit_after_commission(price, cost, commission_rate) / price


def smart_price_suggestion(
    current_price: int,
    buybox_price: int | None,
    sales_speed_per_day: float,
    cost: int = 0,
    commission_rate: float = 0.25,
) -> PriceSuggestion:
    """One-line-reason suggestion from buy-box + sales speed.

    Rules (transparent, no hidden model):
    - no buy-box data -> keep the current price;
    - selling fast (>=1/day) and at/above buy-box -> keep, room to test higher;
    - below buy-box and selling slowly -> match buy-box to win the box;
    - above buy-box and selling slowly -> move toward buy-box.
    """
    if buybox_price is None or buybox_price <= 0:
        return PriceSuggestion(current_price, "قیمت بای‌باکس در دسترس نیست؛ قیمت فعلی حفظ شد.")
    if sales_speed_per_day >= 1.0 and current_price <= buybox_price:
        return PriceSuggestion(
            current_price, "فروش سریع است و قیمت شما در بای‌باکس است؛ تغییری پیشنهاد نمی‌شود.", buybox_price, sales_speed_per_day
        )
    if current_price < buybox_price and sales_speed_per_day < 0.5:
        return PriceSuggestion(
            buybox_price, "فروش کند است و قیمت شما زیر بای‌باکس است؛ هم‌تراز با بای‌باکس شوید.", buybox_price, sales_speed_per_day
        )
    if current_price > buybox_price and sales_speed_per_day < 0.5:
        suggested = int(round((current_price + buybox_price) / 2 / 1000) * 1000)
        return PriceSuggestion(
            suggested, "فروش کند است و قیمت شما بالای بای‌باکس است؛ به سمت بای‌باکس پایین بیایید.", buybox_price, sales_speed_per_day
        )
    return PriceSuggestion(
        current_price, "قیمت شما نزدیک بای‌باکس و فروش در جریان است؛ تغییری پیشنهاد نمی‌شود.", buybox_price, sales_speed_per_day
    )


def round_to_thousand(price: int) -> int:
    return int(round(price / 1000) * 1000)
