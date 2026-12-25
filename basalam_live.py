"""Live Basalam product info for order detail (v1.3.0).

Read-only public product endpoint, verified live 2026-12-18:
GET https://core.basalam.com/api_v2/product/{pid} returns title,
price / primary_price in RIAL (Basalam displays Toman = Rial / 10),
inventory, is_available and photos. No auth is used and nothing is
ever written to Basalam.

Handlers normally serve the SQLite cache + locally cached photo that
the background refresh prefetches for open orders. A stale/missing
cache entry may fetch here after the callback has been answered; any
failure returns None / the stale cached row instead of raising into a
handler.
"""
from __future__ import annotations

import asyncio
import logging
import os
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

API_BASE = "https://core.basalam.com/api_v2/product"
IMAGES_DIRNAME = "basalam_images"
CACHE_MAX_AGE = timedelta(hours=6)
FETCH_TIMEOUT = 15.0
MAX_PHOTO_BYTES = 2_000_000
MIN_PHOTO_BYTES = 1_000
USER_AGENT = (
    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/126.0 Safari/537.36"
)
TEHRAN = timezone(timedelta(hours=3, minutes=30))


def _rial_to_toman(value) -> int:
    try:
        return int(round(float(value or 0) / 10))
    except (TypeError, ValueError):
        return 0


def _photo_url(payload: dict) -> str:
    photos = payload.get("photos") or []
    if isinstance(photos, dict):
        photos = [photos]
    for photo in photos:
        if isinstance(photo, str) and photo:
            return photo
        if isinstance(photo, dict):
            for key in ("large", "medium", "original", "url", "src"):
                value = photo.get(key)
                if isinstance(value, str) and value:
                    return value
                if isinstance(value, dict):
                    nested = value.get("url") or value.get("src")
                    if nested:
                        return str(nested)
    for key in ("photo", "image", "image_url", "primary_photo"):
        value = payload.get(key)
        if isinstance(value, str) and value:
            return value
        if isinstance(value, dict):
            nested = value.get("large") or value.get("medium") or value.get("url")
            if nested:
                return str(nested)
    return ""


def parse_product_payload(payload, pid: int) -> dict | None:
    """Normalize one Basalam product payload. Prices arrive in Rial
    and are stored/displayed in Toman, exactly as Basalam shows them."""
    if not isinstance(payload, dict):
        return None
    data = payload
    for key in ("data", "product", "result"):
        nested = data.get(key)
        if isinstance(nested, dict) and (nested.get("title") or nested.get("price")):
            data = nested
            break
    title = str(data.get("title") or data.get("name") or "").strip()
    if not title:
        return None
    try:
        stock = int(float(data.get("inventory") or data.get("stock") or 0))
    except (TypeError, ValueError):
        stock = 0
    available = data.get("is_available")
    if available is None:
        available = data.get("available", stock > 0)
    # v1.4.0 (manual matching): vendor identity, so a sent link can
    # be checked to belong to javaheri_masih before it is matched.
    # Live payload: vendor.identifier + vendor.title (nested
    # vendor.vendor.identifier on some shapes).
    vendor = data.get("vendor") if isinstance(data.get("vendor"), dict) else {}
    nested = vendor.get("vendor") if isinstance(vendor.get("vendor"), dict) else {}
    vendor_id = str(vendor.get("identifier") or nested.get("identifier") or "")
    vendor_name = str(vendor.get("title") or nested.get("title") or "")
    return {
        "basalam_pid": int(pid),
        "title": title,
        "vendor_id": vendor_id,
        "vendor_name": vendor_name,
        "price_toman": _rial_to_toman(data.get("price")),
        "primary_price_toman": _rial_to_toman(
            data.get("primary_price") or data.get("original_price") or data.get("price")),
        "stock": stock,
        "is_available": 1 if available else 0,
        "photo_url": _photo_url(data),
    }


async def fetch_product(pid: int, timeout: float = FETCH_TIMEOUT) -> dict | None:
    """Fetch one Basalam product. Returns None on ANY failure."""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return None
    try:
        from config import settings
        if settings.mock_mode:
            return {
                "basalam_pid": pid,
                "title": "کالای نمونه باسلام",
                "vendor_id": "javaheri_masih",
                "vendor_name": "جواهری مسیح",
                "price_toman": 450_000,
                "primary_price_toman": 500_000,
                "stock": 7,
                "is_available": 1,
                "photo_url": "",
            }
    except Exception as _cfg_exc:
        # v1.25.2 audit: a config read failure must not silently
        # fall through to a live fetch.
        logger.warning("mock-mode config check failed: %s", _cfg_exc)
    try:
        import httpx
        proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or None
        async with httpx.AsyncClient(
                proxy=proxy, timeout=timeout, follow_redirects=True,
                headers={"User-Agent": USER_AGENT, "Accept": "application/json"}) as client:
            resp = await client.get(f"{API_BASE}/{pid}")
            resp.raise_for_status()
            return parse_product_payload(resp.json(), pid)
    except Exception as exc:
        logger.warning("Basalam fetch failed for pid %s: %s", pid, exc)
        return None


def basalam_image_path(data_dir: str | Path, pid: int) -> Path:
    return Path(data_dir) / IMAGES_DIRNAME / f"{int(pid)}.jpg"


def _valid_photo(data: bytes) -> bool:
    if len(data) < MIN_PHOTO_BYTES or len(data) > MAX_PHOTO_BYTES:
        return False
    return (
        data[:3] == b"\xff\xd8\xff"  # JPEG
        or data[:8] == b"\x89PNG\r\n\x1a\n"  # PNG
        or (data[:4] == b"RIFF" and data[8:12] == b"WEBP")  # WebP
    )


def cached_basalam_image_path(data_dir: str | Path, pid: int) -> Path | None:
    try:
        path = basalam_image_path(data_dir, pid)
        if not path.is_file():
            return None
        data = path.read_bytes()
        if not _valid_photo(data):
            path.unlink(missing_ok=True)
            return None
        return path
    except Exception:
        return None


async def download_basalam_photo(data_dir: str | Path, pid: int, url: str,
                                 timeout: float = FETCH_TIMEOUT) -> Path | None:
    """Download/cache the Basalam photo atomically. None on failure."""
    if not url:
        return cached_basalam_image_path(data_dir, pid)
    try:
        import httpx
        proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or None
        async with httpx.AsyncClient(
                proxy=proxy, timeout=timeout, follow_redirects=True,
                headers={"User-Agent": USER_AGENT}) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            data = resp.content
        if not _valid_photo(data):
            logger.warning("Basalam photo invalid for pid %s (%s bytes)", pid, len(data))
            return cached_basalam_image_path(data_dir, pid)
        dest = basalam_image_path(data_dir, pid)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".jpg.tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return dest
    except Exception as exc:
        logger.warning("Basalam photo download failed for pid %s: %s", pid, exc)
        return cached_basalam_image_path(data_dir, pid)


def cache_is_fresh(info: dict | None, max_age: timedelta = CACHE_MAX_AGE) -> bool:
    if not info or not info.get("fetched_at"):
        return False
    try:
        fetched = datetime.strptime(str(info["fetched_at"])[:16], "%Y-%m-%d %H:%M")
        fetched = fetched.replace(tzinfo=TEHRAN)
        return datetime.now(TEHRAN) - fetched <= max_age
    except Exception:
        return False


async def get_or_fetch_basalam_info(db_path: str, data_dir: str | Path, pid: int,
                                    max_age: timedelta = CACHE_MAX_AGE) -> dict | None:
    """Fresh cache first; otherwise fetch + cache. A failed live fetch
    falls back to the stale cached row rather than showing nothing."""
    from db import get_basalam_cache, upsert_basalam_cache

    pid = int(pid)
    cached = await get_basalam_cache(db_path, pid)
    photo_path = cached_basalam_image_path(data_dir, pid)
    if cached and cache_is_fresh(cached, max_age) and photo_path is not None:
        return {**cached, "photo_path": photo_path, "_fetched_live": False}

    fresh = await fetch_product(pid)
    if fresh is None:
        if cached:
            return {**cached, "photo_path": photo_path, "_fetched_live": False}
        return None
    await upsert_basalam_cache(db_path, fresh)
    stored = await get_basalam_cache(db_path, pid) or fresh
    if fresh.get("photo_url") and (
            photo_path is None or (cached or {}).get("photo_url") != fresh.get("photo_url")):
        photo_path = await download_basalam_photo(data_dir, pid, fresh["photo_url"])
    return {**stored, "photo_path": photo_path, "_fetched_live": True}


async def prefetch_basalam_for_open_orders(db_path: str, data_dir: str | Path,
                                           open_statuses: tuple[str, ...],
                                           limit: int = 20) -> dict[str, int]:
    """Background-refresh prefetch for distinct open-order variants.

    Sequential and bounded; only stale/missing entries touch the
    network, with a small delay between live fetches. Failures are
    ignored by design — a tap can still fetch on demand."""
    from db import list_open_order_basalam_targets

    result = {"open_variants": 0, "resolved": 0, "fetched": 0, "ready": 0}
    try:
        targets = await list_open_order_basalam_targets(db_path, open_statuses)
    except Exception as exc:
        logger.warning("Basalam prefetch target query failed: %s", exc)
        return result
    result["open_variants"] = len(targets)
    resolved = [t for t in targets if t.get("basalam_pid")]
    result["resolved"] = len(resolved)
    for target in resolved[:limit]:
        try:
            info = await get_or_fetch_basalam_info(
                db_path, data_dir, int(target["basalam_pid"]))
            if info:
                result["ready"] += 1
                if info.get("_fetched_live"):
                    result["fetched"] += 1
                    await asyncio.sleep(0.2)
        except Exception as exc:
            logger.warning("Basalam prefetch failed for pid %s: %s",
                           target.get("basalam_pid"), exc)
    return result


async def prefetch_basalam_for_price_audit(db_path: str,
                                           limit: int = 30) -> dict[str, int]:
    """Background-refresh prefetch for the price audit (v1.10.0):
    active mapped variants' Basalam prices, stalest first, bounded
    per round, prices only (no photo download). Only stale/missing
    entries touch the network; failures are ignored — the audit
    counts mapped-but-uncached rows instead of guessing."""
    from db import (get_basalam_cache, list_active_mapped_basalam_targets,
                    upsert_basalam_cache)

    result = {"targets": 0, "fetched": 0, "fresh": 0}
    try:
        targets = await list_active_mapped_basalam_targets(db_path, limit)
    except Exception as exc:
        logger.warning("price-audit prefetch target query failed: %s", exc)
        return result
    result["targets"] = len(targets)
    for target in targets:
        pid = int(target["basalam_pid"])
        try:
            cached = await get_basalam_cache(db_path, pid)
            if cached and cache_is_fresh(cached):
                result["fresh"] += 1
                continue
            info = await fetch_product(pid)
            if info:
                await upsert_basalam_cache(db_path, info)
                result["fetched"] += 1
                await asyncio.sleep(0.2)
        except Exception as exc:
            logger.warning("price-audit prefetch failed for pid %s: %s",
                           pid, exc)
    return result
