"""Stock-confirmation queue seeding (v1.8.0).

Ekhtesasi 2026-12-19: a new restricted user confirms stock (and may
correct the price) after a product is approved on Digikala and
BEFORE its variant is created, one product at a time. This module
fills the queue: every 15-minute refresh round (after the catalog
sync) it enqueues approved + in-panel + Basalam-mapped products that
have no variant yet and are not single gems / decorative stones
(confirmed variant rules: single gems get no variant). Proposed
sale price = Basalam undiscounted price x1.7, Rial, rounded to the
nearest 100 (confirmed 2026-12-18). A product whose Basalam price
cannot be read yet is NOT queued — it is retried next round, never
queued with a guessed price.

When new products enter the queue and a stock user exists
(admins.STOCK_USERS), they get ONE batched notice per round, not a
message per product. With the allowlist empty the queue simply
accumulates until the user is activated.
"""
from __future__ import annotations

import asyncio
import logging
import re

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
    """Basalam undiscounted (Toman) x1.7 -> Rial, nearest 100."""
    rial = int(basalam_primary_toman) * 10 * 17 / 10
    return int(round(rial / 100.0)) * 100


async def enqueue_stock_confirmations(db_path: str, notifier=None,
                                      fetch_limit: int = FETCH_LIMIT_PER_ROUND,
                                      fetcher=None) -> dict:
    """Enqueue newly eligible products. Returns accounting:
    {candidates, gems_excluded, enqueued, no_price, vendor_rejected,
    deferred} — deferred = eligible but beyond this round's fetch
    bound (they queue next round)."""
    from basalam_live import fetch_product
    from db import (enqueue_stock_confirmation, get_basalam_cache,
                    list_stock_queue_candidates, upsert_basalam_cache)

    if fetcher is None:
        # Never seed the queue from mock Basalam data: fetch_product
        # returns a sample listing in mock mode, which would queue
        # products with a fabricated price. (The refresh round
        # already skips mock mode; this guards manual seeding too.)
        from config import settings
        if settings.mock_mode:
            logger.warning("stock queue: mock mode, not enqueueing")
            return {"candidates": 0, "gems_excluded": 0, "enqueued": 0,
                    "no_price": 0, "vendor_rejected": 0, "deferred": 0}
    fetch = fetcher or fetch_product
    result = {"candidates": 0, "gems_excluded": 0, "enqueued": 0,
              "no_price": 0, "vendor_rejected": 0, "deferred": 0}
    candidates = await list_stock_queue_candidates(db_path)
    result["candidates"] = len(candidates)
    eligible = []
    for row in candidates:
        if is_single_gem_title(row.get("title")):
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
        inserted = await enqueue_stock_confirmation(
            db_path, str(row["dkp"]), row.get("title") or "", pid,
            (info or {}).get("title"), proposed_price_rial(primary),
            primary)
        if inserted:
            result["enqueued"] += 1
    if result["enqueued"]:
        logger.info("stock queue: %s", result)
        if notifier is not None:
            from admins import STOCK_USERS, notify_stock_users
            from utils import fa_num
            if STOCK_USERS:
                await notify_stock_users(
                    notifier,
                    "📦 <b>محصول جدید برای اعلام موجودی</b>\n"
                    f"{fa_num(result['enqueued'])} محصول تازه در صف "
                    "اعلام موجودی است. دکمه «📦 اعلام موجودی» را بزن "
                    "تا دانه‌دانه بررسی‌شان کنی.")
    return result
