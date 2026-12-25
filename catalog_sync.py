"""Catalog freshness sync with the Digikala seller panel (v1.6.3).

User 2026-12-18 23:24: «مگه اطلاعات رو به‌روز نمی‌خونی؟ خب اگه تو
پنل نیست اصلا نباید نمایش داده بشه.» The Products catalog was a
2026-12-18 panel snapshot; it now re-syncs from the seller Open API
GET /products/seller in EVERY 15-minute data_refresh round
(user 2026-12-18 23:28): fresh titles/statuses, new
products added, and completed rows absent from a COMPLETE scan
flagged not_in_panel (hidden from the UI entirely). Drafts are
exempt — they are not in this endpoint.

Status mapping (moderation_status -> panel_status), verified
against the 2026-12-18 snapshot cross-tab the same evening:
approved->approved (183/183 present), removed->deleted (83/83),
duplicate->duplicate (24/24), in_review_after_approved->
needs_reedit (48/48). waiting_for_confirm is the submitted/
awaiting-moderation state (= panel در حال بررسی; the publish flow
itself reports waiting_for_confirm once in review), and API
in_review rows were overwhelmingly panel needs_edit (1,440 of
1,523; the rest are same-day status movement by other accounts).
Unknown moderation values keep the row's existing status — never
invented.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from dbconn import connect

logger = logging.getLogger(__name__)


async def _record_status_events(db_path: str, events: list) -> None:
    """Bot daily-digest status events from a canonical panel push."""
    if not events:
        return
    import aiosqlite
    from datetime import datetime
    from zoneinfo import ZoneInfo
    now = datetime.now(ZoneInfo("Asia/Tehran")).isoformat(timespec="seconds")
    async with connect(db_path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS product_status_events ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, dkp TEXT NOT NULL,"
            " old_status TEXT, new_status TEXT NOT NULL,"
            " changed_at TEXT NOT NULL)")
        await db.executemany(
            "INSERT INTO product_status_events"
            "(dkp,old_status,new_status,changed_at) VALUES(?,?,?,?)",
            [(d, o, n, now) for d, o, n in events])
        await db.commit()

SYNC_MIN_INTERVAL = timedelta(hours=6)

MODERATION_TO_PANEL = {
    "approved": "approved",
    "waiting_for_confirm": "in_review",
    "in_review": "needs_edit",
    "in_review_after_approved": "needs_reedit",
    "edit_after_approved": "needs_reedit",
    "duplicate": "duplicate",
    "removed": "deleted",
}


def map_panel_status(moderation_status: str | None,
                     existing: str | None = None) -> str:
    return MODERATION_TO_PANEL.get(
        str(moderation_status or "").strip(), existing or "in_review")


async def sync_catalog_if_stale(client, db_path: str,
                                force: bool = False) -> dict:
    """Run the catalog sync (forced every refresh round; the 6h
    staleness guard remains for non-forced callers). Returns counts,
    or {"skipped": True} when fresh. Partial scans (429/page
    failure) update what they saw but never hide absent rows."""
    from db import (apply_catalog_sync, apply_manual_matches,
                    catalog_status_map, get_cache_meta,
                    reconcile_catalog_map, set_cache_meta,
                    upsert_digikala_image_urls)
    from digikala_images import _parse_meta_time

    if not force:
        meta = await get_cache_meta(db_path, "catalog_sync")
        if meta:
            last = _parse_meta_time(meta.get("last_updated_at"))
            if last is not None:
                if last.tzinfo is None:
                    last = last.replace(tzinfo=timezone.utc)
                if datetime.now(timezone.utc) - last < SYNC_MIN_INTERVAL:
                    return {"skipped": True}
    # v1.15.2: canonical materialization FIRST and independent of
    # the panel scan — a 429/failed scan must not leave the bot
    # showing stale matches (seller 2026-12-20 aventurine case).
    try:
        from canonical_sync import sync_canonical_to_bot
        await asyncio.to_thread(sync_canonical_to_bot, db_path)
        await apply_manual_matches(db_path)
    except Exception:
        logger.exception("canonical sync failed; keeping last materialization")
    rows, complete = await client.get_seller_products()
    existing = await catalog_status_map(db_path)
    mapped = [{
        "dkp": r["dkp"],
        "title": r.get("title") or "",
        "panel_status": map_panel_status(
            r.get("moderation_status"), existing.get(str(r["dkp"]))),
        "moderation_status": r.get("moderation_status"),
        "image_url": r.get("image_url") or "",
    } for r in rows]
    if client.mock_mode:
        # Mock scans must never pollute canonical.
        result = await apply_catalog_sync(db_path, mapped, complete)
    else:
        # v1.16.4: write THROUGH canonical, then materialize the bot
        # from canonical. The bot catalog is never written directly
        # from the panel again (seller 2026-12-21: bot ran 146
        # products ahead of canonical). On failure keep the last
        # complete materialization and fail loudly.
        from canonical_sync import (push_panel_catalog, sync_health,
                                    sync_canonical_to_bot)
        result = await asyncio.to_thread(push_panel_catalog,
                                         mapped, complete)
        await _record_status_events(db_path, result.pop("events", []))
        try:
            await asyncio.to_thread(sync_canonical_to_bot, db_path)
            await apply_manual_matches(db_path)
            await reconcile_catalog_map(db_path)
            await asyncio.to_thread(sync_canonical_to_bot, db_path)
            await apply_manual_matches(db_path)
            health = await asyncio.to_thread(sync_health, db_path)
        except Exception as exc:
            # Attach/materialize failure is loud, never a stale
            # silent bot (review P1).
            logger.exception("canonical materialize/health failed")
            health = {"ok": False,
                      "problems": [f"materialize failed: {exc}"]}
        result["sync_ok"] = health["ok"]
        if not health["ok"]:
            logger.error("SYNC DIVERGENCE after catalog sync: %s",
                         health["problems"])
            result["sync_problems"] = health["problems"]
    # Same scan refreshes image URLs for free.
    await upsert_digikala_image_urls(db_path, rows)
    if not client.mock_mode:
        from digikala_images import fill_missing_image_urls
        await fill_missing_image_urls(db_path)
    await set_cache_meta(
        db_path, "catalog_sync", result["seen"],
        "live" if not client.mock_mode else "mock",
        note=(f"complete={complete} added={result['added']} "
              f"updated={result['updated']} hidden={result['hidden']}"))
    logger.info("catalog sync: %s", result)
    return result
