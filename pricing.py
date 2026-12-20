"""Pricing helpers: profit after commission + price audit (v1.15.1).

Commission is NOT a universal constant and the cached
commission_rate is the 0.25 default for every variant (not real
per-product data), so the price audit shows margin versus the
purchase price only and labels it as such — it never invents a
commission figure.

Price audit (seller rule 2026-12-20, replacing the old floor =
current Basalam x1.4): the target sale price is expressed on the
PURCHASE price only (purchase = 70% of the exact Basalam
undiscounted price, javaheri_masih only):

    target = max(2.43 x purchase,
                 (purchase + 22,000 Toman) / 0.448)
             rounded UP to the nearest 100 Rial

Below-target active variants reach the target by a weekly 5% ramp
(never a jump, never a decrease). Groups shown:
- below_target «زیر قیمت هدف»: current price more than 0.5% below
  target (the 0.5% tolerance matches pricing_ramp «reached» —
  legacy prices sit ~0.06% under 2.43x purchase), with gap% and
  weeks remaining at the weekly step;
- low_margin «حاشیه کم نسبت به خرید»: current < purchase x1.2;
- too_high «خیلی بالاتر از قیمت هدف»: current > target x1.25.

When the canonical pricing_ramp table is available its
target/purchase/step/status are read (bot never writes it, and
never writes any price); otherwise the same target is computed
from the cached Basalam prices. Guarded products (AV01
DKP-23188873, onakit DKP-14052042, and any pricing_ramp row with
status «excluded») are counted as excluded and never grouped.
All amounts Rial exact (Basalam cache stores Toman; x10 = Rial).
"""
from __future__ import annotations

import math

TARGET_K = 2.43
TARGET_FIXED_RIAL = 220_000  # 22,000 Toman
TARGET_DIVISOR = 0.448
WEEKLY_STEP_PCT = 5.0
REACHED_TOLERANCE = 0.995  # within 0.5% of target = reached
LOW_MARGIN_FACTOR = 1.2
HIGH_FACTOR = 1.25  # >25% above target

# Guarded regardless of ramp state: AV01 (duplicate-deletion ticket)
# and onakit (reference-price request pending). Seller 2026-12-20.
EXCLUDED_DKPS = frozenset({"23188873", "14052042"})

AUDIT_GROUPS = ("below_target", "low_margin", "too_high")
AUDIT_GROUP_FA = {
    "below_target": "زیر قیمت هدف",
    "low_margin": "حاشیه کم نسبت به خرید",
    "too_high": "خیلی بالاتر از قیمت هدف",
}
# Old «زیر کف قیمت» buttons in chat history open the new group.
AUDIT_GROUP_ALIASES = {"below_floor": "below_target"}


def profit_after_commission(price: int, cost: int, commission_rate: float) -> int:
    """Net profit on one unit after Digikala commission (and cost)."""
    return int(round(price * (1 - commission_rate) - cost))


def profit_margin(price: int, cost: int, commission_rate: float) -> float:
    if price <= 0:
        return 0.0
    return profit_after_commission(price, cost, commission_rate) / price


def round_to_hundred(price: float) -> int:
    return int(round(price / 100.0)) * 100


def ceil_to_hundred(price: float) -> int:
    return int(math.ceil(price / 100.0) * 100)


def round_to_thousand(price: int) -> int:
    return int(round(price / 1000) * 1000)


def target_sale_rial(purchase_rial: int) -> int:
    """Seller target rule, purchase-price based only, ceil 100 Rial."""
    return ceil_to_hundred(max(
        TARGET_K * purchase_rial,
        (purchase_rial + TARGET_FIXED_RIAL) / TARGET_DIVISOR))


def weeks_remaining(current_rial: int, target_rial: int,
                    step_pct: float = WEEKLY_STEP_PCT) -> int:
    """Whole weekly steps of step_pct to reach target (0 if reached)."""
    if current_rial <= 0 or target_rial <= 0:
        return 0
    if current_rial >= target_rial * REACHED_TOLERANCE:
        return 0
    step = step_pct if step_pct and step_pct > 0 else WEEKLY_STEP_PCT
    return max(1, math.ceil(
        math.log(target_rial / current_rial) / math.log(1 + step / 100.0)))


def _as_int(value) -> int | None:
    try:
        return int(value) if value else None
    except (TypeError, ValueError):
        return None


def audit_item(row: dict, ramp: dict | None = None) -> dict | None:
    """Enrich one active-variant row with audit figures, or None
    when the Basalam side is unknown (unmapped / not cached yet /
    no price) — never guessed. Row keys: title, dkp, price (Rial),
    purchase_price_rial, basalam_pid, basalam_price_toman (current),
    basalam_primary_toman (undiscounted). ``ramp`` is the optional
    canonical pricing_ramp row for this variant; it is used only
    when its basalam_pid matches the row's counterpart."""
    current = _as_int(row.get("price"))
    basalam_current_toman = _as_int(row.get("basalam_price_toman"))
    basalam_primary_toman = _as_int(row.get("basalam_primary_toman"))
    if not current or not basalam_current_toman or not basalam_primary_toman:
        return None
    if ramp and _as_int(ramp.get("basalam_pid")) != _as_int(row.get("basalam_pid")):
        ramp = None  # stale/mismatched ramp row — compute instead
    purchase = _as_int(row.get("purchase_price_rial"))
    if not purchase and ramp:
        purchase = _as_int(ramp.get("purchase_price_rial"))
    if not purchase:
        # 70% of undiscounted: toman x10 Rial x0.7 = toman x7.
        purchase = round_to_hundred(basalam_primary_toman * 7)
    target = _as_int(ramp.get("target_sale_rial")) if ramp else None
    if not target:
        target = target_sale_rial(purchase)
    step_pct = WEEKLY_STEP_PCT
    if ramp:
        try:
            step_pct = float(ramp.get("step_pct") or WEEKLY_STEP_PCT)
        except (TypeError, ValueError):
            step_pct = WEEKLY_STEP_PCT
    ramp_status = str(ramp.get("status") or "") if ramp else ""
    item = dict(row)
    item.update({
        "current_rial": current,
        "purchase_rial": purchase,
        "target_rial": target,
        # Back-compat alias for any old rendering path.
        "floor_rial": target,
        "basalam_current_rial": basalam_current_toman * 10,
        "basalam_undiscounted_rial": basalam_primary_toman * 10,
        "margin_vs_purchase_pct": (
            (current - purchase) / purchase * 100.0 if purchase else 0.0),
        # Canonical gap definition: how far the target is above
        # the current price (negative when above target).
        "gap_pct": (target / current - 1) * 100.0,
        "above_target_pct": (current / target - 1) * 100.0,
        "weeks_remaining": weeks_remaining(current, target, step_pct),
        "step_pct": step_pct,
        "ramp_status": ramp_status,
        "ramp_used": bool(ramp),
        "groups": [],
    })
    if current < target * REACHED_TOLERANCE or (
            ramp_status in ("ramping", "blocked") and current < target):
        item["groups"].append("below_target")
    if purchase and current < purchase * LOW_MARGIN_FACTOR:
        item["groups"].append("low_margin")
    if current > target * HIGH_FACTOR:
        item["groups"].append("too_high")
    return item


def audit_prices(rows: list[dict],
                 ramp_by_variant: dict | None = None) -> dict:
    """Group problem items from active-variant rows.

    Returns {groups: {group: [item...]}, checked, unmapped,
    mapped_uncached, excluded, ramp_used, active_total,
    problem_total}. A row counts as unmapped when it has no
    basalam_pid, mapped_uncached when the pid is known but no
    cached Basalam price yet, excluded when guarded (AV01 /
    onakit / pricing_ramp status «excluded») — excluded rows are
    never grouped, whatever their price."""
    ramp_by_variant = ramp_by_variant or {}
    groups: dict[str, list[dict]] = {g: [] for g in AUDIT_GROUPS}
    checked = unmapped = mapped_uncached = excluded = ramp_used = 0
    for row in rows:
        ramp = ramp_by_variant.get(str(row.get("product_id") or ""))
        dkp = str(row.get("dkp") or "").strip().removeprefix("DKP-")
        if dkp in EXCLUDED_DKPS or (
                ramp and str(ramp.get("status") or "") == "excluded"):
            excluded += 1
            continue
        if not row.get("basalam_pid"):
            unmapped += 1
            continue
        item = audit_item(row, ramp)
        if item is None:
            mapped_uncached += 1
            continue
        checked += 1
        if item["ramp_used"]:
            ramp_used += 1
        for group in item["groups"]:
            groups[group].append(item)
    groups["below_target"].sort(key=lambda i: i["gap_pct"], reverse=True)
    groups["low_margin"].sort(key=lambda i: i["margin_vs_purchase_pct"])
    groups["too_high"].sort(key=lambda i: i["above_target_pct"], reverse=True)
    problem_ids = {id(i) for items in groups.values() for i in items}
    return {
        "groups": groups,
        "checked": checked,
        "unmapped": unmapped,
        "mapped_uncached": mapped_uncached,
        "excluded": excluded,
        "ramp_used": ramp_used,
        "active_total": len(rows),
        "problem_total": len(problem_ids),
    }
