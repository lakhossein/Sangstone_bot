"""Pricing helpers: profit after commission + price audit (v1.10.0).

Commission is NOT a universal constant and the cached
commission_rate is the 0.25 default for every variant (not real
per-product data), so the price audit shows margin versus the
purchase price only and labels it as such — it never invents a
commission figure.

Price audit (user 2026-12-20, replacing the old buy-box «پیشنهاد
قیمت» which almost always answered «قیمت فعلی حفظ شد»): active
variants with a Basalam counterpart are checked against the
store's own rules and ONLY problem items are shown, grouped:
- below_floor «زیر کف قیمت»: current Digikala price < floor, where
  floor = current (possibly discounted) Basalam price x1.4 — the
  weekly sync rule (never decreased);
- low_margin «حاشیه کم»: current price < purchase x1.2, purchase =
  70% of Basalam undiscounted price (purchase_price_rial);
- too_high «خیلی بالاتر از باسلام»: current price > Basalam
  undiscounted x2.2.
All amounts Rial exact (Basalam cache stores Toman; x10 = Rial).
Suggestion only — nothing here writes a price.
"""
from __future__ import annotations

FLOOR_FACTOR = 1.4
LOW_MARGIN_FACTOR = 1.2
HIGH_FACTOR = 2.2

AUDIT_GROUPS = ("below_floor", "low_margin", "too_high")
AUDIT_GROUP_FA = {
    "below_floor": "زیر کف قیمت",
    "low_margin": "حاشیه کم",
    "too_high": "خیلی بالاتر از باسلام",
}


def profit_after_commission(price: int, cost: int, commission_rate: float) -> int:
    """Net profit on one unit after Digikala commission (and cost)."""
    return int(round(price * (1 - commission_rate) - cost))


def profit_margin(price: int, cost: int, commission_rate: float) -> float:
    if price <= 0:
        return 0.0
    return profit_after_commission(price, cost, commission_rate) / price


def round_to_hundred(price: float) -> int:
    return int(round(price / 100.0)) * 100


def round_to_thousand(price: int) -> int:
    return int(round(price / 1000) * 1000)


def audit_item(row: dict) -> dict | None:
    """Enrich one active-variant row with audit figures, or None
    when the Basalam side is unknown (unmapped / not cached yet /
    no price) — never guessed. Row keys: title, dkp, price (Rial),
    purchase_price_rial, basalam_pid, basalam_price_toman (current),
    basalam_primary_toman (undiscounted)."""
    try:
        current = int(row.get("price") or 0)
        basalam_current_toman = int(row.get("basalam_price_toman") or 0)
        basalam_primary_toman = int(row.get("basalam_primary_toman") or 0)
    except (TypeError, ValueError):
        return None
    if current <= 0 or basalam_current_toman <= 0 or basalam_primary_toman <= 0:
        return None
    purchase = row.get("purchase_price_rial")
    try:
        purchase = int(purchase) if purchase else None
    except (TypeError, ValueError):
        purchase = None
    if not purchase:
        # 70% of undiscounted: toman x10 Rial x0.7 = toman x7.
        purchase = round_to_hundred(basalam_primary_toman * 7)
    floor = round_to_hundred(basalam_current_toman * 10 * FLOOR_FACTOR)
    item = dict(row)
    item.update({
        "current_rial": current,
        "purchase_rial": purchase,
        "floor_rial": floor,
        "basalam_current_rial": basalam_current_toman * 10,
        "basalam_undiscounted_rial": basalam_primary_toman * 10,
        "margin_vs_purchase_pct": (
            (current - purchase) / purchase * 100.0 if purchase else 0.0),
        "groups": [],
    })
    if current < floor:
        item["groups"].append("below_floor")
    if purchase and current < purchase * LOW_MARGIN_FACTOR:
        item["groups"].append("low_margin")
    if current > basalam_primary_toman * 10 * HIGH_FACTOR:
        item["groups"].append("too_high")
    return item


def audit_prices(rows: list[dict]) -> dict:
    """Group problem items from active-variant rows.

    Returns {groups: {group: [item...]}, checked, unmapped,
    mapped_uncached, active_total, problem_total}. A row counts as
    unmapped when it has no basalam_pid, mapped_uncached when the
    pid is known but no cached Basalam price yet (the refresh
    prefetch fills these in bounded rounds)."""
    groups: dict[str, list[dict]] = {g: [] for g in AUDIT_GROUPS}
    checked = unmapped = mapped_uncached = 0
    for row in rows:
        if not row.get("basalam_pid"):
            unmapped += 1
            continue
        item = audit_item(row)
        if item is None:
            mapped_uncached += 1
            continue
        checked += 1
        for group in item["groups"]:
            groups[group].append(item)
    groups["below_floor"].sort(
        key=lambda i: i["floor_rial"] - i["current_rial"], reverse=True)
    groups["low_margin"].sort(key=lambda i: i["margin_vs_purchase_pct"])
    groups["too_high"].sort(
        key=lambda i: i["current_rial"] / max(1, i["basalam_undiscounted_rial"]),
        reverse=True)
    problem_ids = {id(i) for items in groups.values() for i in items}
    return {
        "groups": groups,
        "checked": checked,
        "unmapped": unmapped,
        "mapped_uncached": mapped_uncached,
        "active_total": len(rows),
        "problem_total": len(problem_ids),
    }
