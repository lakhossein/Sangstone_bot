"""Order product images (v1.2.2).

Image source (verified live 2026-12-08 by raw-payload probe):
- open orders GET /orders carry `product_image_url`;
- history GET /orders/history and variants GET /variants carry `image_src`;
- all are dkstatics-public.digikala.com URLs with 115x115 thumb params
  (`x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60`).
  The host IS reachable from this VM (dkstatics.com itself is not —
  different host). The 115px thumb is too small for a detail photo,
  so the download requests the same file at 800x800/q85 (verified:
  200, 800x800 JPEG, ~42 KB).

Design (mirrors charts.py): downloads happen ONLY in the background
refresh round (cache.refresh_all), never on a tap. Handlers serve
local cached bytes (~1-2 ms); a cache miss falls back to the exact
text detail — never a live download in the handler path, never a
broken image, never a guessed URL.

v1.4.3 (all item photos): a multi-item order shows the photo of
EVERY item (album), so the download pass covers every item variant
in order_items, not only each aggregate order row's first variant —
the user reported «عکس فقط یک قلم کالا رو نمایش می‌ده».
"""
from __future__ import annotations

import asyncio
import hashlib
import logging
import re
from pathlib import Path

logger = logging.getLogger(__name__)

IMAGES_DIRNAME = "order_images"
MAX_FILE_BYTES = 1_000_000
MIN_FILE_BYTES = 1_000
MAX_FILES = 120
MAX_TOTAL_BYTES = 40_000_000
DOWNLOAD_TIMEOUT = 10.0
DOWNLOAD_CONCURRENCY = 3
JPEG_MAGIC = b"\xff\xd8\xff"

# dkstatics thumb params → display-size params. Only the resize
# numbers change; the file itself is the same product photo.
_THUMB_RE = re.compile(r"h_\d+,w_\d+/quality,q_\d+")


def display_image_url(url: str | None) -> str:
    """Upsize a dkstatics thumb URL to 800x800/q85 for display.

    URLs without the thumb pattern are returned unchanged (never
    reconstructed from an id — the URL must come from the API)."""
    if not url:
        return ""
    return _THUMB_RE.sub("h_800,w_800/quality,q_85", url, count=1)


def images_dir(data_dir: str | Path) -> Path:
    return Path(data_dir) / IMAGES_DIRNAME


def image_path_for(data_dir: str | Path, variant_id: str | int) -> Path:
    """Local cache file for a variant. Variant id gives dedup across
    orders (the same product in several orders downloads once)."""
    return images_dir(data_dir) / f"{variant_id}.jpg"


def _is_valid_jpeg(data: bytes) -> bool:
    return len(data) >= MIN_FILE_BYTES and data[:3] == JPEG_MAGIC


def cached_image_path(data_dir: str | Path, variant_id: str | int) -> Path | None:
    """Cached image file for a variant, or None (miss / invalid).

    Sync + cheap (one stat + one small read) so handlers can call it
    on the tap path without breaking the 500 ms KPI. An invalid file
    is removed so the next refresh re-downloads it."""
    if not variant_id:
        return None
    path = image_path_for(data_dir, variant_id)
    try:
        if not path.is_file():
            return None
        if path.stat().st_size < MIN_FILE_BYTES:
            path.unlink(missing_ok=True)
            return None
        with path.open("rb") as fh:
            if fh.read(3) != JPEG_MAGIC:
                path.unlink(missing_ok=True)
                return None
        return path
    except Exception:
        return None


def order_image_url(order: dict) -> str:
    """Image URL stored on an order row (may be empty)."""
    return str(order.get("image_url") or "")


async def resolve_order_image_path(db_path: str, data_dir: str | Path,
                                   order: dict) -> Path | None:
    """Cached image file for an order, or None.

    The order's own image_url is the primary source; when the order
    row has none, the variant fallback from products_cache is used
    (its URL is downloaded by the refresh pass too). Returns None on
    any failure — callers fall back to the text detail."""
    try:
        variant_id = str(order.get("product_variant_id") or "")
        if not variant_id:
            return None
        path = cached_image_path(data_dir, variant_id)
        if path is not None:
            return path
        return None
    except Exception:
        return None


def resolve_item_image_paths(data_dir: str | Path,
                             items: list[dict]) -> list[Path | None]:
    """v1.4.3: cached photo per order ITEM, aligned with `items`
    (None where that item's photo is not cached yet). Sync + cheap
    (one stat per item) so the tap path stays under the 500 ms KPI;
    missing photos are downloaded by the background refresh pass,
    never inline."""
    paths: list[Path | None] = []
    for it in items or []:
        try:
            paths.append(cached_image_path(
                data_dir, str(it.get("product_variant_id") or "")))
        except Exception:
            paths.append(None)
    return paths


async def download_order_images(db_path: str, data_dir: str | Path,
                                timeout: float = DOWNLOAD_TIMEOUT) -> dict[str, int]:
    """Download (in the background refresh round) one display-size
    image per distinct variant across ALL order items (v1.4.3 — the
    aggregate order row alone only carried the first item's variant).

    Sources, in order: the item/order row's image_url, else the
    variant fallback URL from products_cache. Per-file try/except
    (one bad download never aborts the round), bounded concurrency,
    .tmp + atomic replace, prune variants that left the orders, cap
    120 files / 40 MB. Returns {downloaded, kept, failed, pruned}."""
    import httpx

    from db import get_variant_image_url, list_order_item_images, list_orders

    result = {"downloaded": 0, "kept": 0, "failed": 0, "pruned": 0}
    try:
        rows = await list_orders(db_path, limit=1000, offset=0)
    except Exception as exc:
        logger.warning("order images: could not list orders: %s", exc)
        return result
    # variant_id -> image URL (item rows first, order rows second,
    # products_cache fallback last). Every distinct item variant is
    # included even when its row carries no URL yet.
    urls: dict[str, str] = {}
    try:
        item_rows = await list_order_item_images(db_path)
    except Exception:
        item_rows = []
    for row in list(item_rows) + list(rows):
        vid = str(row.get("product_variant_id") or "")
        url = str(row.get("image_url") or "")
        if not vid:
            continue
        if vid not in urls or (url and not urls[vid]):
            urls[vid] = url
    for vid in list(urls):
        if not urls[vid]:
            try:
                fallback = await get_variant_image_url(db_path, vid)
            except Exception:
                fallback = None
            if fallback:
                urls[vid] = fallback
    missing = [vid for vid, url in urls.items()
               if url and cached_image_path(data_dir, vid) is None]
    result["kept"] = sum(1 for vid in urls
                         if cached_image_path(data_dir, vid) is not None)
    if missing:
        sem = asyncio.Semaphore(DOWNLOAD_CONCURRENCY)

        async def _one(client: "httpx.AsyncClient", vid: str, url: str) -> None:
            async with sem:
                try:
                    resp = await client.get(display_image_url(url))
                    resp.raise_for_status()
                    data = resp.content
                    if len(data) > MAX_FILE_BYTES or not _is_valid_jpeg(data):
                        raise ValueError(f"invalid image ({len(data)} bytes)")
                    dest = image_path_for(data_dir, vid)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    tmp = dest.with_suffix(".jpg.tmp")
                    tmp.write_bytes(data)
                    tmp.replace(dest)
                    result["downloaded"] += 1
                except Exception as exc:
                    logger.warning("order images: download failed for variant %s: %s", vid, exc)
                    result["failed"] += 1

        # One shared client for the whole pass (keep-alive to the CDN).
        async with httpx.AsyncClient(timeout=timeout) as _client:
            await asyncio.gather(*(_one(_client, vid, urls[vid])
                                   for vid in missing if vid in urls))
    # Prune files whose variant left the orders; enforce the caps.
    try:
        d = images_dir(data_dir)
        if d.is_dir():
            keep = set(urls)
            for path in sorted(d.glob("*.jpg")):
                if path.stem not in keep:
                    path.unlink(missing_ok=True)
                    result["pruned"] += 1
            files = sorted((p for p in d.glob("*.jpg") if p.is_file()),
                           key=lambda p: p.stat().st_mtime)
            total = sum(p.stat().st_size for p in files)
            while (len(files) > MAX_FILES or total > MAX_TOTAL_BYTES) and files:
                victim = files.pop(0)
                total -= victim.stat().st_size
                victim.unlink(missing_ok=True)
                result["pruned"] += 1
    except Exception as exc:
        logger.warning("order images: prune failed: %s", exc)
    return result
