"""DB-first cache refresh — two layers (v1.20.0, seller 2026-12-22).

«بررسی سبک پنل» (light panel check) between the two full snapshots
(04:00/21:00): orders + shipments + order statuses + buyer questions
every 5 minutes; product statuses (catalog scan) + variants +
settlements/promotions/performance every 30 minutes (heavy layer).
Manual «تازه‌کردن» still runs a full round. Canonical-first writes;
the light layer never touches catalog visibility and does no repo
export, backup or photo archiving (full snapshots own those).
Handlers never call Digikala on a click — they read db.py accessors.
Status-change notifications are REPORT-ONLY (no Digikala writes).
"""
from __future__ import annotations

import asyncio
import json
import logging
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone

from charts import render_and_cache_charts
from admins import notify_admins, notify_order_alert
from config import settings
from db import (
    add_status_history,
    count_orders,
    evaluate_low_stock_alerts,
    get_cache_meta,
    list_returns_cache,
    replace_order_items,
    set_cache_meta,
    tehran_now_str,
    upsert_order,
    upsert_packages_cache,
    upsert_products_cache,
    upsert_promotions_cache,
    upsert_questions_cache,
    upsert_returns_cache,
    upsert_sales_days,
    upsert_search_ads_cache,
    upsert_seller_performance,
    upsert_settlements_cache,
    upsert_shipments_cache,
)
from digikala_client import DigikalaClient
from notifier import DualNotifier
from utils import fa_num, fmt_jalali, fmt_rial, tehran_now_jalali

logger = logging.getLogger(__name__)

ORDER_STATUS_FA = {
    "awaiting_shipment": "در انتظار ارسال",
    "processed": "پردازش‌شده",
    "canceled": "لغوشده",
    "returned": "مرجوع‌شده",
    "registered_locally": "ثبت محلی (دستی)",
    "pending": "در انتظار",
    "processing": "در حال پردازش",
    "edited": "ویرایش‌شده",
    "rejected": "ردشده",
    "warehouse_received": "تحویل انبار شده",
    "awaited_drop_off": "در انتظار تحویل",
    "delayed_drop_off": "تاخیر در تحویل",
}


def _status_fa(status: str | None) -> str:
    return ORDER_STATUS_FA.get(status or "", status or "—")


async def _notify_admins(notifier: DualNotifier, text: str) -> None:
    # v1.4.1: order alerts go to the hardcoded admin chats
    # (owner Telegram/Bale + Heydar Bale), never the users table.
    await notify_admins(notifier, text)


def _low_stock_lines(items: list[dict]) -> list[str]:
    from html import escape
    lines = []
    for item in items:
        title = " ".join(str(item.get("title") or "—").split())
        if len(title) > 90:
            title = title[:89].rstrip() + "…"
        dkp = f" — DKP-{item['dkp']}" if item.get("dkp") else ""
        line = (f"• {escape(title)}{dkp}\n"
                f"  موجودی دیجی‌کالا: <b>{fa_num(item.get('stock') or 0)}</b>"
                f" • قیمت: {fmt_rial(item.get('price') or 0)}")
        if item.get("basalam_stock") is not None:
            line += f" • موجودی باسلام: {fa_num(item['basalam_stock'])}"
        lines.append(line)
    return lines


def format_low_stock_alert(items: list[dict]) -> str:
    """One batched message per refresh round for newly-low variants."""
    return "\n".join(
        [f"<b>⚠️ هشدار موجودی کم</b> — {fa_num(len(items))} تنوع زیر ۳ تا شد",
         ""] + _low_stock_lines(items))


def format_low_stock_resolved(items: list[dict]) -> str:
    return "\n".join(
        [f"<b>✅ موجودی برگشت</b> — {fa_num(len(items))} تنوع از هشدار خارج شد",
         ""] + _low_stock_lines(items))

_refresh_lock = asyncio.Lock()
_refresh_running = False
_last_refresh_started: datetime | None = None
REFRESH_MIN_INTERVAL_SECONDS = 120


def _need(result):
    """Unwrap one gather(return_exceptions=True) result: re-raise the
    stored exception so the caller's per-dataset try/except keeps the
    cached data, exactly as a failed await would have."""
    if isinstance(result, Exception):
        raise result
    return result


def derive_warehouse_received(open_by: dict, hist_by: dict,
                              received_packages: list[dict]) -> set:
    """v1.18.3/v1.19.0: order_ids delivered to the warehouse.
    Allocation logic lives in shipments.allocate_warehouse_units
    (explicit FIFO rows); delivered = full coverage only."""
    from shipments import allocate_warehouse_units
    delivered, _alloc, _unc = allocate_warehouse_units(
        open_by, hist_by, received_packages)
    return delivered


def _daily_sales_from(history: list[dict], open_orders: list[dict], days: int = 30) -> list[dict]:
    """Daily aggregates built from already-fetched history + open orders
    (no extra Digikala calls)."""
    per_day: dict[str, dict] = {}
    for item in history:
        created = str(item.get("order_created_at") or "")[:10]
        if not created:
            continue
        row = per_day.setdefault(created, {"day": created, "amount": 0, "quantity": 0})
        row["amount"] += int(item.get("total_price") or 0)
        row["quantity"] += int(item.get("quantity") or 0)
    seen = {str(i.get("order_id")) for i in history}
    for item in open_orders:
        if str(item.get("order_id")) in seen:
            continue
        created = str(item.get("order_created_at") or "")[:10]
        if not created:
            continue
        row = per_day.setdefault(created, {"day": created, "amount": 0, "quantity": 0})
        row["amount"] += int(item.get("total_price") or item.get("amount") or 0)
        row["quantity"] += int(item.get("quantity") or 0)
    tehran = timezone(timedelta(hours=3, minutes=30))
    today = datetime.now(tehran).date()
    out = []
    for i in range(days - 1, -1, -1):
        day = (today - timedelta(days=i)).isoformat()
        out.append(per_day.get(day, {"day": day, "amount": 0, "quantity": 0}))
    return out


async def refresh_all(client: DigikalaClient, notifier: DualNotifier | None = None,
                      db_path: str | None = None, notify: bool = True,
                      layer: str = "full") -> dict[str, int]:
    """One refresh round. layer="light" (بررسی سبک پنل, 5 min):
    orders/history/packages/shipments + buyer questions only — no
    catalog endpoints, no catalog-visibility changes. layer="heavy"
    (30 min): catalog status scan (canonical first) + variants +
    settlements/promotions/performance + sync_health. layer="full"
    (manual «تازه‌کردن» + startup): both. Returns {dataset: count}
    incl. change counters (new_orders, order_status_flips,
    questions_new, product_status_changes). Concurrent calls skip."""
    if layer not in ("light", "heavy", "full"):
        raise ValueError(f"unknown refresh layer: {layer}")
    _light = layer in ("light", "full")
    _heavy = layer in ("heavy", "full")
    global _refresh_running, _last_refresh_started
    if _refresh_lock.locked():
        logger.info("refresh_all: already running, skipping.")
        return {}
    async with _refresh_lock:
        _refresh_running = True
        _last_refresh_started = datetime.now(timezone.utc)
        _round_t0 = time.perf_counter()
        db_path = db_path or settings.database_path
        counts: dict[str, int] = {}
        try:
            if _heavy and not client.mock_mode:
                # Seed re-checks (hash-idempotent) before the
                # catalog sync, every round.
                try:
                    from db import (apply_manual_matches,
                                    flag_ghost_products_hidden,
                                    reconcile_catalog_map,
                                    seed_basalam_map,
                                    seed_digikala_catalog)
                    await seed_basalam_map(db_path)
                    await seed_digikala_catalog(db_path)
                    await apply_manual_matches(db_path)
                    await reconcile_catalog_map(db_path)
                    await flag_ghost_products_hidden(db_path)
                except Exception as exc:
                    logger.warning(
                        "refresh_all: seed re-check failed: %s", exc)
            # --- orders + history (with new-order / status-change alerts) ---
            # Per-dataset isolation: if the orders endpoints time out
            # (Digikala API is slow — /orders/history timed out twice at
            # 45s on 2026-12-07), keep the cached orders and refresh the
            # other datasets instead of aborting the whole round.
            open_orders: list = []
            history: list = []
            received_packages: list = []
            all_packages: list = []
            shipment_allocations: list = []
            orders_ok = _light
            counts["new_orders"] = 0
            counts["order_status_flips"] = 0
            try:
                if not _light:
                    raise RuntimeError("heavy layer: orders are light-layer")
                seeding = (await count_orders(db_path)) == 0
                # v1.1.3: the two order fetches are independent — run
                # them in parallel instead of sequentially.
                open_orders, history, _pkgs = await asyncio.gather(
                    client.get_orders(), client.get_order_history(),
                    client.get_packages(), return_exceptions=True)
                if isinstance(open_orders, Exception):
                    raise open_orders
                if isinstance(history, Exception):
                    raise history
                # v1.18.3: received packages = delivery signal.
                # Package failure never blocks orders; orders then
                # stay awaiting_shipment and the next round retries.
                received_packages = []
                if isinstance(_pkgs, Exception):
                    logger.warning(
                        "refresh_all: packages fetch failed, order "
                        "delivery status not derived this round: %s",
                        _pkgs)
                else:
                    all_packages = list(_pkgs)
                    _cutoff = (datetime.now(timezone.utc)
                               - timedelta(days=45)).isoformat()
                    for _p in _pkgs:
                        # v1.19.0: products for every live package
                        # (new/received) + recent received for the
                        # delivery derivation; deleted packages need
                        # no detail call.
                        if _p.get("status") == "deleted":
                            continue
                        if (_p.get("status") == "received"
                                and str(_p.get("received_at") or "")
                                < _cutoff):
                            continue
                        try:
                            _prods = await client.get_package_products(
                                _p["package_id"])
                        except Exception as exc:
                            logger.warning(
                                "refresh_all: package %s detail failed: %s",
                                _p.get("package_id"), exc)
                            continue
                        _p["products"] = _prods
                        if _p.get("status") == "received":
                            received_packages.append(_p)
            except Exception as exc:
                if _light:
                    logger.warning("refresh_all: orders fetch failed, keeping cached orders: %s", exc)
                orders_ok = False
                open_orders, history = [], []
            if orders_ok:
                # v1.4.2: /orders and /orders/history return ITEMS —
                # one order_id can carry many (live 2026-12-18: 10
                # open items in 4 orders; the old dedupe by order_id
                # kept one item and the bot showed 4 where the panel
                # showed 10). Group items per order: the orders row
                # aggregates amount/quantity/item_count, order_items
                # keeps every item for the detail screen. An order
                # with any open item is awaiting shipment and
                # aggregates its open items; otherwise it aggregates
                # its history items under their (majority) status.
                from collections import Counter as _Counter
                _open_by: dict[str, list] = {}
                for o in open_orders:
                    _open_by.setdefault(o["order_id"], []).append(o)
                _hist_by: dict[str, list] = {}
                for h in history:
                    _hist_by.setdefault(h["order_id"], []).append(
                        {**h, "status": h.get("order_status") or h.get("status")})
                from shipments import allocate_warehouse_units
                _delivered, shipment_allocations, _uncovered = \
                    allocate_warehouse_units(
                        _open_by, _hist_by, received_packages)
                if _delivered:
                    logger.info(
                        "refresh_all: warehouse_received orders: %s",
                        sorted(_delivered))
                seen: dict[str, dict] = {}
                for order_id in list(_open_by) + [k for k in _hist_by if k not in _open_by]:
                    items = _open_by.get(order_id) or _hist_by[order_id]
                    first = items[0]
                    status = first.get("status")
                    if order_id in _delivered:
                        status = "warehouse_received"
                        items = [{**i, "status": status} for i in items]
                    if order_id not in _open_by:
                        status = _Counter(i.get("status") for i in items).most_common(1)[0][0]
                    seen[order_id] = {
                        **first,
                        "status": status,
                        "item_count": len(items),
                        "quantity": sum(int(i.get("quantity") or 1) for i in items),
                        "amount": sum(int(i.get("amount") or i.get("total_price") or 0)
                                      for i in items),
                        "total_price": sum(int(i.get("amount") or i.get("total_price") or 0)
                                           for i in items),
                        "_items": items,
                    }
                for order_id, order in seen.items():
                    is_new, prev_status = await upsert_order(db_path, order)
                    await replace_order_items(db_path, order_id, order["_items"])
                    new_status = order.get("status")
                    if is_new:
                        counts["new_orders"] += 1
                        await add_status_history(db_path, order_id, None, new_status or "", "digikala")
                        if notify and notifier and not seeding:
                            _extra = (f" و {order['item_count'] - 1} قلم دیگر"
                                      if order.get("item_count", 1) > 1 else "")
                            # v1.18.2: new-order alert also to Milad.
                            await notify_order_alert(notifier, (
                                f"🛒 سفارش جدید\nشناسه: {order_id}\nکالا: {order.get('product_title') or '—'}{_extra}\n"
                                f"تعداد: {order.get('quantity') or 1} • مبلغ: {fmt_rial(order.get('amount') or order.get('total_price') or 0)}\n"
                                f"مهلت ارسال: {fmt_jalali(order.get('ship_deadline') or order.get('commitment_date'))}\n"
                                f"وضعیت: {_status_fa(new_status)}"),
                                kind="new_order", order_id=order_id,
                                bot_db=db_path)
                    elif prev_status is not None and prev_status != new_status:
                        counts["order_status_flips"] += 1
                        await add_status_history(db_path, order_id, prev_status, new_status or "", "digikala")
                        if notify and notifier:
                            if new_status == "canceled":
                                # v1.18.2: cancellation alert also to
                                # Milad, with item/deadline detail.
                                _extra = (f" و {order['item_count'] - 1} قلم دیگر"
                                          if order.get("item_count", 1) > 1 else "")
                                await notify_order_alert(notifier, (
                                    f"❌ لغو سفارش\nشناسه: {order_id}\nکالا: {order.get('product_title') or '—'}{_extra}\n"
                                    f"تعداد: {order.get('quantity') or 1} • مبلغ: {fmt_rial(order.get('amount') or order.get('total_price') or 0)}\n"
                                    f"مهلت ارسال: {fmt_jalali(order.get('ship_deadline') or order.get('commitment_date'))}\n"
                                    f"از: {_status_fa(prev_status)}\nبه: {_status_fa(new_status)}\n"
                                    f"زمان: {tehran_now_jalali()}"),
                                    kind="order_canceled",
                                    order_id=order_id, bot_db=db_path)
                            else:
                                await _notify_admins(notifier, (
                                    f"🔄 تغییر وضعیت سفارش {order_id}\n"
                                    f"از: {_status_fa(prev_status)}\nبه: {_status_fa(new_status)}\n"
                                    f"زمان: {tehran_now_jalali()}"))
                counts["orders"] = len(seen)
                counts["orders_open"] = len(open_orders)
                counts["orders_history"] = len(history)
                await set_cache_meta(db_path, "orders", len(seen), "live" if not client.mock_mode else "mock")
                await set_cache_meta(db_path, "orders_open", len(open_orders), "live" if not client.mock_mode else "mock")
                await set_cache_meta(db_path, "orders_history", len(history), "live" if not client.mock_mode else "mock")
                if seeding:
                    logger.info("refresh_all: seeded %d existing orders silently (first run).", len(seen))
                # v1.19.0: shipment model — canonical first, then
                # deterministic bot materialization, every refresh.
                if not client.mock_mode and all_packages:
                    try:
                        # v1.25.4: sync shipment DB work runs in a
                        # thread — a 30s busy_timeout wait on the
                        # event loop would freeze both platforms.
                        def _shipments_sync():
                            from canonical_sync import canonical_path
                            from dbconn import connect_sync as _cs
                            from shipments import (
                                materialize_shipments_to_bot,
                                sync_shipments_canonical)
                            _canon = _cs(str(canonical_path()),
                                         busy_timeout_ms=30000)
                            try:
                                _r = sync_shipments_canonical(
                                    _canon, all_packages, history,
                                    shipment_allocations, bot_db=db_path)
                                _bot = _cs(db_path, busy_timeout_ms=30000)
                                try:
                                    _r.update(materialize_shipments_to_bot(
                                        _bot, _canon))
                                finally:
                                    _bot.close()
                                return _r
                            finally:
                                _canon.close()
                        _sh = await asyncio.to_thread(_shipments_sync)
                        counts["shipments"] = _sh["shipments"]
                        counts["shipment_items"] = _sh["shipment_items"]
                        await set_cache_meta(
                            db_path, "shipments", _sh["shipments"],
                            "live")
                        logger.info("refresh_all: shipments: %s", _sh)
                    except Exception as exc:
                        logger.warning(
                            "refresh_all: shipments sync failed: %s", exc)

            # v1.20.1: processed / warehouse-delivered orders were
            # by definition supplied — auto-mark their items
            # تأمین‌شده (backfill + future transitions; manual
            # marks keep actor/date). Canonical push happens in
            # the heavy-layer bidirectional sync.
            if orders_ok:
                try:
                    from db import auto_mark_delivered_procurement
                    _am = await auto_mark_delivered_procurement(db_path)
                    counts["auto_supplied"] = _am["converted"]
                    if _am["converted"]:
                        logger.info(
                            "refresh_all: auto-supplied delivered "
                            "items: %s", _am)
                except Exception as exc:
                    logger.warning(
                        "refresh_all: auto-supply marking failed: %s",
                        exc)

            # --- sales history (computed from fetched data, no extra calls) ---
            # Skipped when the orders fetch failed: stale data is better
            # than overwriting 30 days with zeros.
            if orders_ok:
                daily = _daily_sales_from(history, open_orders)
                if client.mock_mode:
                    # Mock sales history is a deterministic sample, not derived.
                    daily = await client.get_sales_history(30)
                # v1.1.3: one connection + one commit for all 30 rows
                # (measured 33.6 ms per-row -> 2.4 ms batched).
                await upsert_sales_days(db_path, daily)
                counts["sales_history"] = len(daily)
                await set_cache_meta(db_path, "sales_history", len(daily), "live" if not client.mock_mode else "mock")
                # v1.1.3: pre-render BOTH charts NOW (the data just
                # changed) so analytics pages serve a cached PNG
                # instead of blocking the event loop with 170–390 ms
                # of matplotlib. Handlers fall back to to_thread if
                # this fails.
                try:
                    _meta = await get_cache_meta(db_path, "sales_history")
                    _stamp = _meta["last_updated_at"] if _meta else tehran_now_str()
                    _charts = await render_and_cache_charts(db_path, _stamp)
                    logger.info("refresh_all: charts pre-rendered: %s", _charts)
                except Exception as exc:
                    logger.warning("refresh_all: chart pre-render failed: %s", exc)

            # --- all independent fetches, IN PARALLEL (v1.1.3) ---
            # The old code fetched each dataset sequentially with a
            # 1.5 s stagger between calls — the stagger alone added
            # ~20 s to every round, and Digikala's own slowness
            # (0.4–1.3 s per call) stacked on top. One gather runs
            # them concurrently; per-dataset isolation is preserved
            # because return_exceptions=True stores each failure and
            # _need() re-raises it inside that dataset's own block
            # below, which keeps the cached data. Rate limit: ~15
            # calls/round, ~60/hour vs 221/hour allowed.
            _fetch_tasks = {}
            if _heavy:
                _fetch_tasks.update({
                    "products": client.get_products(),
                    "products_seller_total": client.get_products_seller_total(),
                    "settlements": client.get_settlements(),
                    "performance": client.get_seller_level(),
                    "promotions": client.get_promotions(),
                    "returns": client.get_returns(),
                    "search_ads": client.get_search_ads()})
            if _light:
                _fetch_tasks.update({
                    "questions": client.get_buyer_questions(),
                    "packages": client.get_packages(),
                    "shipments_dk": client.get_shipments_dk(),
                    "sbs_orders": client.get_sbs_orders()})
            _fetched = dict(zip(_fetch_tasks, await asyncio.gather(
                *_fetch_tasks.values(), return_exceptions=True)))

            if _heavy:
                # --- products / variants (sales/day from 30d history per variant) ---
                try:
                    products = _need(_fetched["products"])
                    per_variant = Counter()
                    for h in history:
                        vid = str(h.get("product_variant_id") or "")
                        if vid:
                            per_variant[vid] += int(h.get("quantity") or 1)
                    prod_rows = []
                    for p in products:
                        d = {"product_id": p.product_id, "title": p.title, "price": p.price,
                             "stock": p.stock, "buybox_price": p.buybox_price,
                             "sales_per_day": round(per_variant.get(str(p.product_id), 0) / 30, 2)
                             if per_variant.get(str(p.product_id)) else float(p.sales_per_day or 0),
                             "cost": p.cost, "commission_rate": p.commission_rate,
                             "image_url": p.image_url, "dkp": getattr(p, "dkp", ""),
                             "active": getattr(p, "active", True),
                         "variant_attribute": getattr(p, "variant_attribute", "")}
                        prod_rows.append(d)
                    await upsert_products_cache(db_path, prod_rows)
                    counts["products"] = len(prod_rows)
                    await set_cache_meta(db_path, "products", len(prod_rows), "live" if not client.mock_mode else "mock")
                    # v1.5.0 low-stock alert: crossing below 3 records an
                    # alert + one batched admin message; staying low never
                    # repeats; back at >=3 resolves (re-arms) + a short
                    # «موجودی برگشت» message. Inactive variants never alert.
                    _low = await evaluate_low_stock_alerts(db_path, prod_rows)
                    counts["low_stock_open"] = _low["open_count"]
                    counts["low_stock_new"] = len(_low["new"])
                    counts["low_stock_resolved"] = len(_low["resolved"])
                    await set_cache_meta(db_path, "low_stock", _low["open_count"],
                                         "live" if not client.mock_mode else "mock",
                                         note="active variants with stock < 3, alert open")
                    if notify and notifier and _low["new"]:
                        await _notify_admins(notifier, format_low_stock_alert(_low["new"]))
                    if notify and notifier and _low["resolved"]:
                        await _notify_admins(notifier, format_low_stock_resolved(_low["resolved"]))

                except Exception as exc:
                    logger.warning("refresh_all: products fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- order product images (v1.2.2) ---
                # Background only, after orders AND variants are stored:
                # one display-size download per distinct variant in the
                # orders set. A failure here never aborts the round and
                # never blocks a tap — handlers fall back to text detail.
                # Skipped in mock mode (smoke tests are offline; mock
                # image URLs are never fetched).
                if not client.mock_mode:
                    try:
                        from order_images import download_order_images
                        _img = await download_order_images(
                            db_path, settings.data_dir())
                        counts["order_images"] = _img["downloaded"] + _img["kept"]
                        await set_cache_meta(db_path, "order_images", counts["order_images"],
                                             "live")
                        logger.info("refresh_all: order images: %s", _img)
                    except Exception as exc:
                        logger.warning("refresh_all: order image download failed: %s", exc)
            if _heavy:
                # --- Basalam listing prefetch (v1.3.0) ---
                # After orders AND variants are stored: resolve each
                # distinct open-order variant to its Basalam pid and
                # prefetch listing + photo, so the «اطلاعات در باسلام»
                # tap answers instantly from cache. Sequential, bounded,
                # stale/missing only; failures never abort the round.
                # Skipped in mock mode (offline smoke).
                if not client.mock_mode:
                    try:
                        from basalam_live import prefetch_basalam_for_open_orders
                        from handlers.orders import OPEN_STATUSES as _OPEN_STATUSES
                        _bas = await prefetch_basalam_for_open_orders(
                            db_path, settings.data_dir(), _OPEN_STATUSES)
                        counts["basalam"] = _bas["resolved"]
                        counts["basalam_open_variants"] = _bas["open_variants"]
                        await set_cache_meta(
                            db_path, "basalam", _bas["resolved"], "live",
                            note=(f"open variants {_bas['open_variants']}, "
                                  f"resolved {_bas['resolved']}, fetched {_bas['fetched']}"))
                        logger.info("refresh_all: basalam prefetch: %s", _bas)
                    except Exception as exc:
                        logger.warning("refresh_all: basalam prefetch failed: %s", exc)
            if _heavy:
                # v1.10.0: price-audit Basalam prefetch — active mapped
                # variants, stalest first, bounded 30/round, so «بررسی
                # قیمت» coverage fills in over a few rounds.
                if not client.mock_mode:
                    try:
                        from basalam_live import prefetch_basalam_for_price_audit
                        _pa = await prefetch_basalam_for_price_audit(db_path)
                        counts["price_audit_basalam"] = _pa["fetched"]
                        logger.info("refresh_all: price-audit prefetch: %s", _pa)
                    except Exception as exc:
                        logger.warning("refresh_all: price-audit prefetch failed: %s", exc)
            # v1.9.4: purchase_price_rial (70% Basalam undiscounted)
            # recomputed from the fresh Basalam cache every round, so
            # a Basalam price/mapping change flows into the PDF.
            try:
                from db import update_purchase_prices
                _pp = await update_purchase_prices(db_path)
                counts["purchase_prices"] = _pp["items"]
                logger.info("refresh_all: purchase prices: %s", _pp)
            except Exception as exc:
                logger.warning("refresh_all: purchase prices failed: %s", exc)
            if _heavy:
                # --- catalog freshness sync with the panel (v1.6.3) ---
                # EVERY round: titles/statuses/presence from
                # /products/seller (paced pages); rows absent from a
                # COMPLETE scan are hidden from Products; a partial
                # scan (429) hides nothing and completes next round.
                if not client.mock_mode:
                    try:
                        from catalog_sync import sync_catalog_if_stale
                        _cat = await sync_catalog_if_stale(
                            client, db_path, force=True)
                        if not _cat.get("skipped"):
                            counts["catalog_sync"] = _cat.get("seen", 0)
                            counts["product_status_changes"] = _cat.get("updated", 0)
                            counts["catalog_added"] = _cat.get("added", 0)
                            counts["catalog_hidden"] = _cat.get("hidden", 0)
                            logger.info("refresh_all: catalog sync: %s", _cat)
                        # v1.16.4 sync-health: divergence is a loud
                        # failure to managers (once per distinct
                        # problem set), never buried in logs.
                        _problems = _cat.get("sync_problems") or []
                        _sig = "; ".join(_problems)
                        _prev = await get_cache_meta(db_path, "sync_health")
                        if _sig and (_prev or {}).get("note") != _sig:
                            await set_cache_meta(db_path, "sync_health", 0,
                                                 "diverged", note=_sig)
                            if notify and notifier:
                                await _notify_admins(notifier,
                                    "⚠️ اختلاف همگام‌سازی دیتابیس و ربات:\n"
                                    + "\n".join(_problems))
                        elif not _sig and (_prev or {}).get("note"):
                            await set_cache_meta(db_path, "sync_health", 1,
                                                 "ok", note="")
                    except Exception as exc:
                        logger.warning(
                            "refresh_all: catalog sync failed: %s", exc)
            if _heavy:
                # v1.15.2: purchase prices again AFTER the catalog/
                # canonical sync, so a match recorded since the last
                # round fills order purchase prices in the same round
                # (the pre-sync computation above used the old map).
                try:
                    from db import update_purchase_prices
                    await update_purchase_prices(db_path)
                except Exception as exc:
                    logger.warning(
                        "refresh_all: post-sync purchase prices failed: %s", exc)
            if _heavy:
                # --- guided ambiguous matching (v1.14.0) ---
                # After the catalog sync: seed the Basalam snapshot if
                # it changed and recompute match candidates for every
                # unmatched product, so «💡 پیشنهادهای تطبیق» taps only
                # read the DB. Failures never abort the round.
                try:
                    from match_suggest import (refresh_match_candidates,
                                               seed_basalam_catalog)
                    await seed_basalam_catalog(db_path)
                    # Canonical-fresh Basalam data wins over the seed.
                    if not client.mock_mode:
                        from canonical_sync import sync_canonical_to_bot
                        await asyncio.to_thread(sync_canonical_to_bot,
                                                db_path)
                    _mc = await refresh_match_candidates(db_path)
                    counts["match_candidates"] = _mc["candidates"]
                    logger.info("refresh_all: match candidates: %s", _mc)
                except Exception as exc:
                    logger.warning(
                        "refresh_all: match candidates failed: %s", exc)
            if _heavy:
                # --- stock-confirmation queue (v1.8.0) ---
                # After the catalog sync: approved + mapped + variant-less
                # products (single gems excluded) enter the stock user's
                # one-by-one queue with proposed target price.
                # Bounded Basalam fetches; failures never abort the round.
                if not client.mock_mode:
                    try:
                        from stock_queue import enqueue_stock_confirmations
                        _sq = await enqueue_stock_confirmations(
                            db_path, notifier if notify else None)
                        counts["stock_queue_new"] = _sq["enqueued"]
                        if _sq["enqueued"] or _sq["deferred"]:
                            logger.info("refresh_all: stock queue: %s", _sq)
                    except Exception as exc:
                        logger.warning(
                            "refresh_all: stock queue failed: %s", exc)
            if _heavy:
                # --- Digikala product photos (v1.6.0) ---
                # Image-URL sync from /products/seller at most every 6h
                # (43 paced pages), then a bounded prefetch of unmatched
                # product photos (approved first, <=10 downloads/round)
                # so the Products detail opens with the photo cached.
                # Failures never abort the round. Skipped in mock mode.
                if not client.mock_mode:
                    try:
                        from digikala_images import prefetch_unmatched_images
                        _synced = counts.get("catalog_sync", 0)
                        _dimg = await prefetch_unmatched_images(
                            db_path, settings.data_dir())
                        counts["digikala_images"] = (
                            _dimg["downloaded"] + _dimg["kept"])
                        await set_cache_meta(
                            db_path, "digikala_images", counts["digikala_images"],
                            "live",
                            note=(f"url sync {_synced}, downloaded "
                                  f"{_dimg['downloaded']}, kept {_dimg['kept']}, "
                                  f"candidates {_dimg['candidates']}"))
                        logger.info("refresh_all: digikala images: synced=%s %s",
                                    _synced, _dimg)
                    except Exception as exc:
                        logger.warning(
                            "refresh_all: digikala image prefetch failed: %s", exc)
            if _heavy:
                # --- products/seller total (count only, one page) ---
                try:
                    total = _need(_fetched["products_seller_total"])
                    counts["products_seller"] = total
                    await set_cache_meta(db_path, "products_seller", total, "live" if not client.mock_mode else "mock",
                                         note="total count only, one page")
                except Exception as exc:
                    logger.warning("products/seller total failed: %s", exc)
                    counts["products_seller"] = 0

            if _light:
                # --- buyer questions ---
                try:
                    questions = _need(_fetched["questions"])
                    from db import list_questions_cache as _lqc
                    _prev_q = {str(r["question_id"]) for r in await _lqc(db_path)}
                    counts["questions_new"] = sum(
                        1 for q in questions
                        if str(q.get("question_id") or q.get("id") or "")
                        not in _prev_q)
                    await upsert_questions_cache(db_path, questions)
                    counts["questions"] = len(questions)
                    await set_cache_meta(db_path, "questions", len(questions), "live" if not client.mock_mode else "mock")

                except Exception as exc:
                    logger.warning("refresh_all: questions fetch failed, keeping cached data: %s", exc)
            if _light:
                # --- packages ---
                try:
                    packages = _need(_fetched["packages"])
                    await upsert_packages_cache(db_path, packages)
                    counts["packages"] = len(packages)
                    await set_cache_meta(db_path, "packages", len(packages), "live" if not client.mock_mode else "mock")

                except Exception as exc:
                    logger.warning("refresh_all: packages fetch failed, keeping cached data: %s", exc)
            if _light:
                # --- shipments (DK pickup + ship-by-seller) ---
                try:
                    shipments = _need(_fetched["shipments_dk"])
                    sbs = _need(_fetched["sbs_orders"])
                    await upsert_shipments_cache(db_path, shipments, "dk")
                    for s in sbs:
                        await upsert_shipments_cache(db_path, [{**s, "shipment_id": s.get("shipment_id") or s.get("order_id")}], "sbs")
                    counts["shipments_dk_sbs"] = len(shipments) + len(sbs)
                    await set_cache_meta(db_path, "shipments", len(shipments) + len(sbs), "live" if not client.mock_mode else "mock")

                except Exception as exc:
                    logger.warning("refresh_all: shipments fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- settlements / invoices ---
                try:
                    settlements = _need(_fetched["settlements"])
                    await upsert_settlements_cache(db_path, settlements)
                    counts["settlements"] = len(settlements)
                    await set_cache_meta(db_path, "settlements", len(settlements), "live" if not client.mock_mode else "mock")

                except Exception as exc:
                    logger.warning("refresh_all: settlements fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- seller performance / level snapshot ---
                try:
                    perf = _need(_fetched["performance"])
                    await upsert_seller_performance(db_path, perf)
                    counts["performance"] = 1
                    await set_cache_meta(db_path, "performance", 1, "live" if not client.mock_mode else "mock")

                except Exception as exc:
                    logger.warning("refresh_all: performance fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- promotions (lightening deals) ---
                try:
                    promos = _need(_fetched["promotions"])
                except Exception as exc:
                    logger.warning("promotions fetch failed: %s", exc)
                    promos = []
                await upsert_promotions_cache(db_path, promos)
                counts["promotions"] = len(promos)
                await set_cache_meta(db_path, "promotions", len(promos), "live" if not client.mock_mode else "mock")

            if _heavy:
                # --- returns: no API route (404) — cache the known-empty state ---
                try:
                    before = {r["return_id"]: r.get("status") for r in await list_returns_cache(db_path)}
                    returns = _need(_fetched["returns"])
                    await upsert_returns_cache(db_path, returns)
                    counts["returns"] = len(returns)
                    note = "Digikala Open API has no returns route (404); empty is the known state, see panel" if not client.mock_mode else ""
                    await set_cache_meta(db_path, "returns", len(returns), "live" if not client.mock_mode else "mock", note=note)
                    if notify and notifier and returns:
                        for r in returns:
                            if before.get(r["return_id"]) is None:
                                await _notify_admins(notifier, f"↩️ مرجوعی جدید: {r['product_title']} — {r['status']}")
                            elif before.get(r["return_id"]) != r.get("status"):
                                await _notify_admins(notifier, f"↩️ تغییر وضعیت مرجوعی {r['return_id']}: {r['status']}")

                except Exception as exc:
                    logger.warning("refresh_all: returns fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- search ads: no API route (404) — cache the known-empty state ---
                try:
                    ads = _need(_fetched["search_ads"])
                    await upsert_search_ads_cache(db_path, ads)
                    counts["search_ads"] = len(ads)
                    note_ads = "Digikala Open API has no search-ads route (404); empty is the known state" if not client.mock_mode else ""
                    await set_cache_meta(db_path, "search_ads", len(ads), "live" if not client.mock_mode else "mock", note=note_ads)

                except Exception as exc:
                    logger.warning("refresh_all: search_ads fetch failed, keeping cached data: %s", exc)
            if _heavy:
                # --- proactive monitoring v1.17.0 (off-loop) ---
                if not client.mock_mode:
                    try:
                        from monitoring import run_monitoring
                        _find, _msgs, _rec = await asyncio.to_thread(
                            run_monitoring, db_path,
                            "/home/hatch/workspace/sangstonebot-git")
                        counts["monitoring"] = len(_find)
                        from eventlog import log_event as _le_mon
                        _le_mon("monitoring", "evaluate",
                                level="error" if _msgs else "info",
                                outcome=f"{len(_find)} findings",
                                detail={"alerts": len(_msgs),
                                        "recovered": len(_rec)},
                                bot_db=db_path)
                        if notify and notifier:
                            for _m in _msgs + _rec:
                                await _notify_admins(notifier, _m)
                        try:
                            from eventlog import log_event as _le_al
                            for _m in _msgs:
                                _le_al("monitoring", "alert", level="warning",
                                       outcome="sent", bot_db=db_path)
                            for _m in _rec:
                                _le_al("monitoring", "recovery",
                                       outcome="sent", bot_db=db_path)
                        except Exception as _le_exc:
                            logger.warning(
                                "monitoring alert event log failed: %s",
                                _le_exc)
                    except Exception as exc:
                        logger.warning("monitoring failed: %s", exc)
            _dur_ms = int((time.perf_counter() - _round_t0) * 1000)
            counts["layer"] = layer
            logger.info("refresh_all[%s] done in %.1fs: %s", layer,
                        time.perf_counter() - _round_t0, counts)
            # v1.20.0 بررسی سبک پنل: named, visible last-run + change
            # counts for the health view; no export/backup/photos here.
            try:
                _changes = {k: counts.get(k, 0) for k in (
                    "new_orders", "order_status_flips", "questions_new",
                    "product_status_changes", "catalog_added",
                    "catalog_hidden", "orders", "questions",
                    "shipments", "catalog_sync")}
                if _light:
                    await set_cache_meta(
                        db_path, "light_panel_check",
                        counts.get("orders", 0),
                        "live" if not client.mock_mode else "mock",
                        note=json.dumps({**_changes,
                                         "duration_ms": _dur_ms},
                                        ensure_ascii=False))
                if _heavy:
                    await set_cache_meta(
                        db_path, "heavy_refresh",
                        counts.get("catalog_sync", 0),
                        "live" if not client.mock_mode else "mock",
                        note=json.dumps({**_changes,
                                         "duration_ms": _dur_ms},
                                        ensure_ascii=False))
            except Exception as _meta_exc:
                # v1.25.2 audit: a failed freshness marker must not
                # pass as a completed refresh in silence.
                logger.exception(
                    "refresh freshness marker failed: %s", _meta_exc)
            try:
                from eventlog import log_event as _le_ref
                _ev = {"light": "light_panel_check",
                       "heavy": "heavy_cycle",
                       "full": "cycle"}[layer]
                _le_ref("refresh", _ev, outcome="ok",
                        entity="بررسی سبک پنل" if layer == "light" else layer,
                        duration_ms=_dur_ms,
                        detail={**{k: v for k, v in counts.items()
                                   if isinstance(v, (int, float))},
                                "layer": layer,
                                "name_fa": "بررسی سبک پنل"},
                        bot_db=db_path)
            except Exception as _le_exc:
                logger.warning("refresh event log failed: %s", _le_exc)
            return counts
        except Exception as exc:
            logger.exception("refresh_all failed: %s", exc)
            raise
        finally:
            _refresh_running = False


async def request_refresh(client: DigikalaClient, notifier: DualNotifier | None,
                          db_path: str | None = None, on_done=None) -> bool:
    """Trigger a background refresh if not already running and not run in
    the last REFRESH_MIN_INTERVAL_SECONDS. Returns True if started.
    on_done(counts) is called (awaited) after a successful refresh."""
    global _last_refresh_started
    import asyncio as _aio
    if _refresh_lock.locked():
        return False
    if _last_refresh_started is not None:
        elapsed = (datetime.now(timezone.utc) - _last_refresh_started).total_seconds()
        if elapsed < REFRESH_MIN_INTERVAL_SECONDS:
            return False

    async def _run():
        try:
            counts = await refresh_all(client, notifier, db_path=db_path)
            if on_done:
                await on_done(counts)
        except Exception as exc:
            logger.warning("background refresh failed: %s", exc)

    _aio.get_running_loop().create_task(_run())
    return True


def refresh_running() -> bool:
    return _refresh_running
