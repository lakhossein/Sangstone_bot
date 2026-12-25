"""Stock-confirmation queue seeding (v1.8.0).

Ekhtesasi 2026-12-19: a new restricted user confirms stock (and may
correct the price) after a product is approved on Digikala and
BEFORE its variant is created, one product at a time. This module
fills the queue: every 15-minute refresh round (after the catalog
sync) it enqueues approved + in-panel + Basalam-mapped products that
have no variant yet and are not single gems / decorative stones
(confirmed variant rules: single gems get no variant). Proposed
sale price = target price (seller 2026-12-21, replacing x1.7):
purchase = 70% of Basalam undiscounted; target =
max(2.43 x purchase, (purchase + 22,000 Toman)/0.448), Rial,
rounded UP to nearest 100. A product whose Basalam price
cannot be read yet is NOT queued — it is retried next round, never
queued with a guessed price.

When new products enter the queue and a stock user exists
(admins.STOCK_USERS), they get ONE batched notice per round, not a
message per product. With the allowlist empty the queue simply
accumulates until the user is activated.

v1.9.1: Ekhtesasi disabled the Milad confirmation step for now
(admins.STOCK_CONFIRMATION_ENABLED=False) — «مثل قبل مستقیم تایید
شد، تنوع ثبت کنه». With the flag off this module records an AUTO
decision instead of a pending queue row: default stock 10 (beads
20), price = target price (above), status pending_creation with
a decision_seq so the sangstone-stock-decision-sync hook hands it
to the variant-creation pipeline. Basalam stock <=5 records
blocked_no_variant (PROTOCOL 2026-12-19: live stock must be >5;
beads get no variant at all and are excluded like gems) and a clear title contradiction records
blocked_title_mismatch — both recorded only, never handed off.
Already-decided DKPs are never re-queued (candidates exclude every
row already in stock_confirmations, any status).

v1.9.7: no immediate manager message on auto-enqueue; the daily
09:00 digest reports queue/created/blocked once a day.

v1.9.2 dedupe hardening: on 2026-12-19 a 429 on /variants page 7
returned a partial variant list, products_cache was pruned
341->303, and this queue enqueued 35 approved products that
already HAD variants (seq 32-66, incl. AV01 and reference-price
cases; all resolved live, none duplicated). Two guards now: the
/variants fetch is strict (any page failure keeps the previous
complete cache — digikala_client), and enqueueing is skipped
entirely when the variants cache is missing, stale (>30 min), or
its row count disagrees with cache_meta — uncertain variant
state means no enqueue, retry next round.
"""
from __future__ import annotations

import asyncio
import logging
import re
from dbconn import connect

logger = logging.getLogger(__name__)

EXPECTED_VENDOR = "javaheri_masih"
# Bounded live Basalam fetches per refresh round (sequential, paced);
# the seed backlog drains over a few rounds instead of stalling one.
FETCH_LIMIT_PER_ROUND = 15

_GEM_RE = re.compile(r"^سنگ\s+\S+\s+زینتی")


def is_single_gem_title(title: str | None) -> bool:
    """Single gem / decorative stone (نگین / سنگ زینتی …) — excluded
    from variant creation by the confirmed rules, so never queued.
    Jewelry that merely contains the words (دستبند زینتی، آویز سنگ
    زینتی طرح قلبی، مهره سنگ زینتی) is NOT a single gem."""
    text = " ".join(str(title or "").split())
    return (text.startswith("نگین")
            or text.startswith("سنگ زینتی")
            or bool(_GEM_RE.match(text)))


def proposed_price_rial(basalam_primary_toman: int) -> int:
    """New-variant sale price = TARGET price, Rial (seller
    2026-12-21 «تنوع تازه مستقیم با قیمت هدف ساخته شود»,
    replacing Basalam undiscounted x1.7). Purchase = 70% of the
    exact javaheri_masih undiscounted price: Toman x10 Rial x0.7
    = Toman x7 Rial exact. Target = max(2.43 x purchase,
    (purchase + 22,000 Toman)/0.448), ceil to nearest 100 Rial
    (pricing.target_sale_rial, same formula as pricing_ramp)."""
    from pricing import target_sale_rial
    purchase_rial = int(basalam_primary_toman) * 7
    return target_sale_rial(purchase_rial)


# Stone keywords for the conservative title-contradiction guard.
# A mismatch is recorded only when BOTH titles name stones and the
# sets are disjoint (generic Digikala title vs specific Basalam
# title is NOT a mismatch), or both name incompatible product
# types. Compatible type groups share a key.
_STONES = ("اونیکس", "سان استون", "لاجورد", "حدید", "هماتیت",
           "چشم ببر", "آونتورین", "آمیتیست", "امیتیست", "گارنت",
           "فیروزه", "عقیق", "جاسپر", "آمازونیت", "کریزوکلا",
           "سپتارین", "الیون", "در نجف", "دُرنجف", "رز کوارتز",
           "کوارتز", "تورمالین", "سیترین", "اوناکیت", "زبرجد",
           "مرجان", "یاقوت", "زمرد", "دلربا", "آکوامارین",
           "هفت سنگ", "7سنگ", "هفتسنگ")
_TYPE_GROUPS = {
    "دستبند": "bracelet", "انگشتر": "ring", "حلقه": "ring",
    "رینگ": "ring", "آویز": "pendant", "گردنبند": "pendant",
    "تسبیح": "tasbih", "کرکوش": "tasbih", "شیخک": "tasbih",
    "مهره": "bead", "گوشواره": "earring", "میخ": "pin",
    "گیره": "pin",
}


def _stones_in(title: str | None) -> set:
    text = " ".join(str(title or "").split())
    return {s for s in _STONES if s in text}


def _types_in(title: str | None) -> set:
    text = " ".join(str(title or "").split())
    return {g for word, g in _TYPE_GROUPS.items() if word in text}


def title_mismatch(digikala_title: str | None,
                   basalam_title: str | None) -> bool:
    """Clear contradiction between the Digikala title and its
    linked Basalam title (stone or product type). Conservative:
    generic-vs-specific never blocks."""
    ds, bs = _stones_in(digikala_title), _stones_in(basalam_title)
    if ds and bs and not (ds & bs):
        # هفت سنگ contains every stone — never a contradiction.
        if not ({"هفت سنگ", "7سنگ", "هفتسنگ"} & (ds | bs)):
            return True
    dt, bt = _types_in(digikala_title), _types_in(basalam_title)
    # Bead listings are titled by use (مهره دستبند…) — bead vs
    # bracelet wording is not a contradiction.
    if dt and bt and not (dt & bt) and "bead" not in (dt | bt):
        return True
    return False


def default_stock_for_title(title: str | None) -> int:
    """Confirmed rules: stock 10, beads (مهره) 20. A bead bracelet
    (دستبند مهره‌ای) is a bracelet, not a bead — stock 10."""
    return 20 if str(title or "").strip().startswith("مهره") else 10


async def _variants_cache_trusted(db_path: str,
                                  max_age_minutes: int = 30) -> bool:
    """True only when products_cache is a fresh, complete variants
    snapshot: cache_meta 'products' exists, is at most
    max_age_minutes old (Tehran), and its row_count equals the
    actual products_cache count. Anything else = uncertain
    variant state; the queue must not enqueue (v1.9.2)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo

    import aiosqlite

    from db import get_cache_meta
    meta = await get_cache_meta(db_path, "products")
    if not meta or not meta.get("last_updated_at"):
        return False
    try:
        updated = datetime.strptime(
            str(meta["last_updated_at"]), "%Y-%m-%d %H:%M").replace(
                tzinfo=ZoneInfo("Asia/Tehran"))
    except ValueError:
        return False
    age_min = (datetime.now(ZoneInfo("Asia/Tehran"))
               - updated).total_seconds() / 60.0
    if age_min > max_age_minutes:
        return False
    async with connect(db_path) as db:
        async with db.execute(
                "SELECT COUNT(*) FROM products_cache") as cur:
            count = int((await cur.fetchone())[0])
    return count == int(meta.get("row_count") or -1)


async def enqueue_stock_confirmations(db_path: str, notifier=None,
                                      fetch_limit: int = FETCH_LIMIT_PER_ROUND,
                                      fetcher=None) -> dict:
    """Enqueue newly eligible products. Returns accounting:
    {candidates, gems_excluded, enqueued, no_price, vendor_rejected,
    deferred} — deferred = eligible but beyond this round's fetch
    bound (they queue next round)."""
    from basalam_live import fetch_product
    import admins
    from db import (enqueue_stock_confirmation, get_basalam_cache,
                    list_stock_queue_candidates,
                    record_auto_stock_decision, upsert_basalam_cache)

    if fetcher is None:
        # Never seed the queue from mock Basalam data: fetch_product
        # returns a sample listing in mock mode, which would queue
        # products with a fabricated price. (The refresh round
        # already skips mock mode; this guards manual seeding too.)
        from config import settings
        if settings.mock_mode:
            logger.warning("stock queue: mock mode, not enqueueing")
            return {"candidates": 0, "gems_excluded": 0, "enqueued": 0,
                    "no_price": 0, "vendor_rejected": 0, "deferred": 0,
                    "auto_queued": 0, "blocked_no_variant": 0,
                    "blocked_title_mismatch": 0}
    fetch = fetcher or fetch_product
    result = {"candidates": 0, "gems_excluded": 0, "enqueued": 0,
              "no_price": 0, "vendor_rejected": 0, "deferred": 0,
              "auto_queued": 0, "blocked_no_variant": 0,
              "blocked_title_mismatch": 0, "skipped_stale_cache": 0}
    # v1.9.2: never enqueue from an uncertain variants cache. The
    # candidate query trusts products_cache as "has variant" truth;
    # if that cache is missing/stale/truncated, approved products
    # WITH variants look variant-less (2026-12-19 seq 32-66).
    if not await _variants_cache_trusted(db_path):
        logger.warning("stock queue: variants cache missing/stale/"
                       "inconsistent; skipping enqueue this round")
        result["skipped_stale_cache"] = 1
        return result
    candidates = await list_stock_queue_candidates(db_path)
    result["candidates"] = len(candidates)
    eligible = []
    for row in candidates:
        if is_single_gem_title(row.get("title")) or \
                str(row.get("title") or "").strip().startswith("مهره"):
            # Single gems + beads (PROTOCOL 2026-12-19: no bead
            # variant creation) never enter the auto queue.
            result["gems_excluded"] += 1
        else:
            eligible.append(row)
    fetched = 0
    for row in eligible:
        pid = int(row["basalam_pid"])
        info = await get_basalam_cache(db_path, pid)
        primary = int((info or {}).get("primary_price_toman") or 0)
        if not primary:
            if fetched >= fetch_limit:
                result["deferred"] += 1
                continue
            fetched += 1
            fresh = await fetch(pid)
            if fresh:
                vendor = str(fresh.get("vendor_id") or "")
                if vendor and vendor != EXPECTED_VENDOR:
                    result["vendor_rejected"] += 1
                    continue
                await upsert_basalam_cache(db_path, fresh)
                info = fresh
                primary = int(fresh.get("primary_price_toman") or 0)
            if fetched < fetch_limit:
                await asyncio.sleep(0.2)
        if not primary:
            result["no_price"] += 1
            continue
        price = proposed_price_rial(primary)
        if admins.STOCK_CONFIRMATION_ENABLED:
            inserted = await enqueue_stock_confirmation(
                db_path, str(row["dkp"]), row.get("title") or "", pid,
                (info or {}).get("title"), price, primary)
            if inserted:
                result["enqueued"] += 1
            continue
        # Auto path (v1.9.1): direct decision, no Milad step.
        stock = (info or {}).get("stock")
        if stock is None or int(stock) <= 5:
            # Cached low stock may be stale — verify live once
            # (bounded by the same per-round fetch limit) before
            # recording a blocked_no_variant decision.
            if fetched < fetch_limit:
                fetched += 1
                fresh = await fetch(pid)
                if fresh:
                    vendor = str(fresh.get("vendor_id") or "")
                    if vendor and vendor != EXPECTED_VENDOR:
                        result["vendor_rejected"] += 1
                        continue
                    await upsert_basalam_cache(db_path, fresh)
                    info = fresh
                    primary = int(fresh.get("primary_price_toman") or primary)
                    price = proposed_price_rial(primary)
                    stock = fresh.get("stock")
                if fetched < fetch_limit:
                    await asyncio.sleep(0.2)
            elif stock is None:
                result["deferred"] += 1
                continue
        basalam_title = (info or {}).get("title")
        if title_mismatch(row.get("title"), basalam_title):
            status, reason = "blocked_title_mismatch", (
                f"title mismatch: digikala={row.get('title')!r} "
                f"basalam={basalam_title!r}")
        elif stock is not None and int(stock) <= 5:
            status, reason = "blocked_no_variant", (
                f"basalam stock {int(stock)} <= 5")
        else:
            status, reason = "pending_creation", None
        decided = await record_auto_stock_decision(
            db_path, str(row["dkp"]), row.get("title") or "", pid,
            basalam_title, price, primary,
            default_stock_for_title(row.get("title")), status, reason)
        if decided:
            if status == "pending_creation":
                result["auto_queued"] += 1
                result["enqueued"] += 1
            else:
                result[status] += 1
    if result["enqueued"] or result["blocked_no_variant"] or \
            result["blocked_title_mismatch"]:
        logger.info("stock queue: %s", result)
    if result["enqueued"] and notifier is not None:
        from utils import fa_num
        if admins.STOCK_CONFIRMATION_ENABLED:
            from admins import STOCK_USERS, notify_stock_users
            if STOCK_USERS:
                await notify_stock_users(
                    notifier,
                    "📦 <b>محصول جدید برای اعلام موجودی</b>\n"
                    f"{fa_num(result['enqueued'])} محصول تازه در صف "
                    "اعلام موجودی است. دکمه «📦 اعلام موجودی» را بزن "
                    "تا دانه‌دانه بررسی‌شان کنی.")
        # v1.9.7 (user 2026-12-19: «نمی‌خواد تند به تند پیام بدی.
        # یه بار در روز تمام تغییر وضعیت‌ها رو بگو»): auto-enqueue
        # sends NO immediate manager message — the enqueue, the
        # creation result and any block are recorded in
        # stock_confirmations and reported once in the daily
        # 09:00 digest (reports.build_daily_report).
    return result


async def convert_pending_to_auto(db_path: str, fetcher=None) -> dict:
    """v1.9.1 one-time conversion of the existing pending queue to
    auto decisions (same rules as the auto path). DKP-23170291 is
    forced blocked_title_mismatch: its Basalam link («آویز چشم
    ببر») contradicts the Digikala title («آویز قلبی CB91») and is
    still awaiting Ekhtesasi's confirmation. Returns counts."""
    from config import settings
    if fetcher is None and settings.mock_mode:
        # Never convert from mock Basalam data (sample price/stock
        # would overwrite the real proposed prices).
        logger.warning("stock conversion: mock mode, not converting")
        return {"pending": 0, "auto_queued": 0,
                "blocked_no_variant": 0,
                "blocked_title_mismatch": 0, "skipped": 0}
    from basalam_live import fetch_product
    from db import (get_basalam_cache, list_pending_stock_confirmations,
                    record_auto_stock_decision, upsert_basalam_cache)
    fetch = fetcher or fetch_product
    result = {"pending": 0, "auto_queued": 0,
              "blocked_no_variant": 0, "blocked_title_mismatch": 0,
              "skipped": 0}
    rows = await list_pending_stock_confirmations(db_path)
    result["pending"] = len(rows)
    for row in rows:
        pid = int(row["basalam_pid"])
        info = await get_basalam_cache(db_path, pid)
        fresh = await fetch(pid)
        if fresh:
            vendor = str(fresh.get("vendor_id") or "")
            if vendor and vendor != EXPECTED_VENDOR:
                result["skipped"] += 1
                continue
            await upsert_basalam_cache(db_path, fresh)
            info = fresh
        primary = int((info or {}).get("primary_price_toman")
                      or row.get("basalam_primary_toman") or 0)
        if not primary:
            result["skipped"] += 1
            continue
        basalam_title = (info or {}).get("title") or row.get("basalam_title")
        stock = (info or {}).get("stock")
        if str(row.get("title") or "").strip().startswith("مهره"):
            status, reason = "blocked_bead_protocol", (
                "bead: no variant per PROTOCOL 2026-12-19")
        elif str(row["dkp"]) == "23170291" or title_mismatch(
                row.get("title"), basalam_title):
            status, reason = "blocked_title_mismatch", (
                f"title mismatch: digikala={row.get('title')!r} "
                f"basalam={basalam_title!r}")
        elif stock is not None and int(stock) <= 5:
            status, reason = "blocked_no_variant", (
                f"basalam stock {int(stock)} <= 5")
        else:
            status, reason = "pending_creation", None
        decided = await record_auto_stock_decision(
            db_path, str(row["dkp"]), row.get("title") or "", pid,
            basalam_title, proposed_price_rial(primary), primary,
            default_stock_for_title(row.get("title")), status, reason)
        if decided:
            key = ("auto_queued" if status == "pending_creation"
                   else status)
            result[key] = result.get(key, 0) + 1
        else:
            result["skipped"] += 1
        await asyncio.sleep(0.2)
    logger.info("stock queue conversion: %s", result)
    return result
