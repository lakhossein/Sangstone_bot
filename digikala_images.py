"""Digikala product main images for the Products detail (v1.6.0).

User instruction 2026-12-18 22:04: «برای تطبیق نشده‌ها عکسش کالای
ثبت شده در دیجی‌کالا هم بذار تا بشه تطبیق داد» — unmatched products
must show their Digikala photo so admins can match visually.

Image source (verified live 2026-12-18 from this VM):
- Public routes do NOT work here: api.digikala.com/v1/product/<dkp>/
  -> 404, /v2 -> 403, www.digikala.com/product/dkp-<id>/ is a JS
  shell with no og:image.
- Seller Open API GET /products/seller carries `image_src`
  (dkstatics-public thumb) for 2,126 rows — every catalog status is
  covered except 18 old approved catalog-join rows (21 of the 39
  approved-unmatched have an image; needs_edit/in_review/duplicate/
  deleted are 100%). Those 18 honestly show «عکس کالا در دسترس
  نیست»; no URL is ever guessed.
- The thumb URL upsizes to 800x800/q85 exactly like order images
  (verified: DKP-22056166 -> 200 image/jpeg, 47,941 bytes).

v1.6.1 root cause for the 18 imageless approved products
(DKP-22055559..22056093, old leather bracelets): they are approved
in the panel snapshot but have NO variant, so /products/seller
(which lists variant-bearing products) omits them — and their
public DKP now belongs to unrelated products (phone covers, socks,
posters; 3 inactive), verified live 2026-12-18 via
api.digikala.com/product/v1/products/<dkp>/ (the working public
route; needs Referer https://www.digikala.com/). Fetching by DKP
would show a WRONG product photo, so the public fallback below
accepts an image only when the public title matches the catalog
title. All 18 fail that check and keep the honest note; their real
photo exists only in the seller panel UI.

v1.6.2: panel verification 2026-12-18 22:22-22:31 Tehran proved
those 18 do not exist in the seller panel at all (code search 0,
edit page not_owner, variant search 0; control DKP found fine) —
stale catalog rows whose public DKP now belongs to other sellers.
They are listed in ghost_products.json; no photo fetch is ever
attempted for them and the detail shows no Digikala link (it would
point to the wrong product), only «این کالا در پنل فروشنده پیدا
نشد؛ احتمالاً رکورد قدیمی است».

Design mirrors order_images/basalam_live: URL sync + downloads run
in the background refresh (bounded, paced); the detail tap serves
cached bytes instantly, and on a cache miss with a known URL the
handler acks instantly and fetches async — never blocking >500 ms.
"""
from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone
from pathlib import Path

from order_images import display_image_url

logger = logging.getLogger(__name__)

IMAGES_DIRNAME = "digikala_images"
MAX_FILE_BYTES = 1_000_000
MIN_FILE_BYTES = 1_000
# Unmatched queue is 443 today; the cap leaves room for matched
# detail views too, pruning oldest files beyond it (LRU by mtime).
MAX_FILES = 800
MAX_TOTAL_BYTES = 80_000_000
DOWNLOAD_TIMEOUT = 10.0
PREFETCH_PER_ROUND = 10
URL_SYNC_MIN_INTERVAL = timedelta(hours=6)
JPEG_MAGIC = b"\xff\xd8\xff"

# -- v1.6.2: ghost products (verified not in the seller panel) ------
# ghost_products.json beside this module: DKPs proven absent from
# the Sangestoon panel on 2026-12-18 (see the file's source note).
# Their public DKP belongs to another seller now, so a photo fetch
# or a Digikala link would show the WRONG product — both are
# suppressed for this set everywhere.

def _load_ghost_dkps() -> frozenset[str]:
    import json

    try:
        seed = Path(__file__).resolve().parent / "ghost_products.json"
        data = json.loads(seed.read_text(encoding="utf-8"))
        return frozenset(
            str(d).removeprefix("DKP-").strip()
            for d in data.get("dkps") or []
            if str(d).removeprefix("DKP-").strip().isdigit())
    except Exception:
        logger.warning("ghost_products.json unreadable", exc_info=True)
        return frozenset()


GHOST_DKPS = _load_ghost_dkps()


def is_ghost_dkp(dkp: str | int | None) -> bool:
    return str(dkp or "").removeprefix("DKP-").strip() in GHOST_DKPS


def images_dir(data_dir: str | Path) -> Path:
    return Path(data_dir) / IMAGES_DIRNAME


def image_path_for(data_dir: str | Path, dkp: str | int) -> Path:
    return images_dir(data_dir) / f"{dkp}.jpg"


def _is_valid_jpeg(data: bytes) -> bool:
    return len(data) >= MIN_FILE_BYTES and data[:3] == JPEG_MAGIC


def cached_digikala_image_path(data_dir: str | Path,
                               dkp: str | int | None) -> Path | None:
    """Cached photo file for a DKP, or None. Sync + cheap (one stat
    + one small read) for the tap path; invalid files are removed
    so the next fetch re-downloads."""
    if not dkp:
        return None
    path = image_path_for(data_dir, str(dkp).removeprefix("DKP-"))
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


async def download_digikala_image(data_dir: str | Path, dkp: str | int,
                                  image_url: str,
                                  timeout: float = DOWNLOAD_TIMEOUT) -> Path | None:
    """Download one display-size (800px) product photo into the
    cache. Returns the file path, or None on any failure."""
    import httpx

    dkp = str(dkp).removeprefix("DKP-").strip()
    if not dkp or not image_url:
        return None
    cached = cached_digikala_image_path(data_dir, dkp)
    if cached is not None:
        return cached
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(display_image_url(image_url))
            resp.raise_for_status()
            data = resp.content
        if len(data) > MAX_FILE_BYTES or not _is_valid_jpeg(data):
            raise ValueError(f"invalid image ({len(data)} bytes)")
        dest = image_path_for(data_dir, dkp)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_suffix(".jpg.tmp")
        tmp.write_bytes(data)
        tmp.replace(dest)
        return dest
    except Exception as exc:
        logger.warning("digikala images: download failed for DKP-%s: %s",
                       dkp, exc)
        return None


async def fetch_digikala_image(db_path: str, data_dir: str | Path,
                               dkp: str | int | None) -> Path | None:
    """Cache-first photo for a DKP: cached file, else download from
    the stored image_src URL, else None (unknown DKP / no URL /
    download failure — the caller shows the unavailable note)."""
    if not dkp or is_ghost_dkp(dkp):
        # Ghost: no photo exists; never fetch the reused DKP's.
        return None
    cached = cached_digikala_image_path(data_dir, dkp)
    if cached is not None:
        return cached
    from db import get_digikala_image_url

    try:
        url = await get_digikala_image_url(db_path, dkp)
    except Exception:
        url = None
    if not url:
        # v1.6.1: public-API fallback, title-verified (never a
        # reused DKP's photo). Stored for next time on success.
        from db import get_catalog_by_dkp, upsert_digikala_image_urls

        try:
            product = await get_catalog_by_dkp(db_path, dkp)
        except Exception:
            product = None
        url = await fetch_public_image_url(
            dkp, (product or {}).get("title"))
        if not url:
            return None
        try:
            await upsert_digikala_image_urls(
                db_path, [{"dkp": str(dkp), "image_url": url}])
        except Exception:
            pass
    return await download_digikala_image(data_dir, dkp, url)


def _parse_meta_time(value: str | None) -> datetime | None:
    # cache_meta timestamps are Tehran wall time "YYYY-MM-DD HH:MM"
    # (db.tehran_now_str) — parse them as such, never as UTC, or the
    # 6-hour sync guard would misfire by the Tehran offset.
    tehran = timezone(timedelta(hours=3, minutes=30))
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return datetime.strptime(str(value), fmt).replace(tzinfo=tehran)
        except Exception:
            continue
    try:
        parsed = datetime.fromisoformat(str(value))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=tehran)
    except Exception:
        return None


async def sync_image_urls_if_stale(client, db_path: str) -> int:
    """Full /products/seller image-URL scan, at most every 6 hours
    (43 paced pages live — never every 15-minute round). Returns
    URLs stored, or -1 when skipped as fresh. A partial scan still
    upserts what it collected."""
    from db import (count_digikala_image_urls, get_cache_meta,
                    set_cache_meta, upsert_digikala_image_urls)

    meta = await get_cache_meta(db_path, "digikala_image_urls")
    known = await count_digikala_image_urls(db_path)
    if meta and known:
        last = _parse_meta_time(meta.get("last_updated_at"))
        if last is not None:
            if last.tzinfo is None:
                last = last.replace(tzinfo=timezone.utc)
            if datetime.now(timezone.utc) - last < URL_SYNC_MIN_INTERVAL:
                return -1
    rows = await client.get_seller_product_images()
    stored = await upsert_digikala_image_urls(db_path, rows)
    if not client.mock_mode:
        stored += await fill_missing_image_urls(db_path)
    total = await count_digikala_image_urls(db_path)
    await set_cache_meta(db_path, "digikala_image_urls", total,
                         "live" if not client.mock_mode else "mock",
                         note=f"seller list scan stored {stored}")
    logger.info("digikala images: URL sync stored %d (total %d)",
                stored, total)
    return stored


async def prefetch_unmatched_images(db_path: str, data_dir: str | Path,
                                    limit: int = PREFETCH_PER_ROUND) -> dict:
    """Background prefetch: unmatched approved first, then
    in-review, then needs-edit — at most `limit` downloads per
    refresh round, sequential with a small pace, stopping early on
    repeated failure (CDN block / 429). Prunes beyond the file cap.
    Returns {downloaded, kept, failed, candidates}."""
    from db import list_image_prefetch_targets

    result = {"downloaded": 0, "kept": 0, "failed": 0, "candidates": 0}
    try:
        targets = await list_image_prefetch_targets(db_path)
    except Exception as exc:
        logger.warning("digikala images: prefetch targets failed: %s", exc)
        return result
    missing = []
    for row in targets:
        if cached_digikala_image_path(data_dir, row["dkp"]) is not None:
            result["kept"] += 1
        else:
            missing.append(row)
    result["candidates"] = len(missing)
    consecutive_failures = 0
    for row in missing[:max(0, int(limit))]:
        path = await download_digikala_image(
            data_dir, row["dkp"], row["image_url"])
        if path is not None:
            result["downloaded"] += 1
            consecutive_failures = 0
        else:
            result["failed"] += 1
            consecutive_failures += 1
            if consecutive_failures >= 3:
                logger.warning(
                    "digikala images: 3 consecutive download failures, "
                    "stopping prefetch this round")
                break
        await asyncio.sleep(0.3)
    _prune(data_dir)
    return result


def _prune(data_dir: str | Path) -> None:
    try:
        d = images_dir(data_dir)
        if not d.is_dir():
            return
        files = sorted((p for p in d.glob("*.jpg") if p.is_file()),
                       key=lambda p: p.stat().st_mtime)
        total = sum(p.stat().st_size for p in files)
        while (len(files) > MAX_FILES or total > MAX_TOTAL_BYTES) and files:
            victim = files.pop(0)
            total -= victim.stat().st_size
            victim.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("digikala images: prune failed: %s", exc)


# -- v1.6.1: public-API fallback with title verification -----------
# GET https://api.digikala.com/product/v1/products/<dkp>/ works from
# this VM with a browser UA + Referer (verified 2026-12-18). It is
# used ONLY for catalog products missing from /products/seller, and
# the image is accepted ONLY if the public title matches the
# catalog title — a reused DKP must never show another product.

PUBLIC_API = "https://api.digikala.com/product/v1/products/{dkp}/"
PUBLIC_HEADERS = {
    "User-Agent": ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                   "AppleWebKit/537.36 (KHTML, like Gecko) "
                   "Chrome/154.0.0.0"),
    "Accept": "application/json",
    "Referer": "https://www.digikala.com/",
}
_TITLE_STOP = {"مدل", "سنگ", "زنانه", "مردانه", "طرح", "کد"}


def _title_tokens(title: str | None) -> set[str]:
    import re
    text = (title or "").replace("‌", " ").replace("ي", "ی").replace("ك", "ک")
    return {t for t in re.split(r"[^\w]+", text) if len(t) > 1}


def titles_match(catalog_title: str | None,
                 public_title: str | None) -> bool:
    """True only when the public product is plausibly the same
    product: most catalog title tokens (minus generic words) must
    appear in the public title."""
    cat = _title_tokens(catalog_title) - _TITLE_STOP
    pub = _title_tokens(public_title)
    if not cat or not pub:
        return False
    return len(cat & pub) >= max(2, (len(cat) + 1) // 2)


async def fetch_public_image_url(dkp: str | int,
                                 catalog_title: str | None,
                                 timeout: float = DOWNLOAD_TIMEOUT) -> str | None:
    """Verified public main-image URL for a DKP, or None when the
    public product is inactive / title-mismatched / unreachable."""
    import os

    import httpx

    dkp = str(dkp).removeprefix("DKP-").strip()
    if not dkp.isdigit():
        return None
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY")
    try:
        async with httpx.AsyncClient(
                headers=PUBLIC_HEADERS, timeout=timeout,
                follow_redirects=True, proxy=proxy) as client:
            resp = await client.get(PUBLIC_API.format(dkp=dkp))
            resp.raise_for_status()
            product = ((resp.json().get("data") or {})
                       .get("product") or {})
    except Exception as exc:
        logger.warning("digikala images: public fetch failed DKP-%s: %s",
                       dkp, exc)
        return None
    if not product or product.get("is_inactive"):
        return None
    if not titles_match(catalog_title, product.get("title_fa")):
        logger.warning(
            "digikala images: DKP-%s public title mismatch (%r vs %r); "
            "refusing image", dkp, product.get("title_fa"), catalog_title)
        return None
    images = product.get("images") or {}
    main = images.get("main") or {}
    for url in main.get("url") or []:
        if isinstance(url, str) and url.startswith("https://"):
            return url
    for item in images.get("list") or []:
        for url in (item or {}).get("url") or []:
            if isinstance(url, str) and url.startswith("https://"):
                return url
    return None


async def fill_missing_image_urls(db_path: str, limit: int = 25) -> int:
    """Bounded public-fallback fill for catalog products with no
    stored image URL. Returns URLs stored. Paced; stops after 3
    consecutive failures (block/429)."""
    from db import (list_catalog_missing_image_urls,
                    upsert_digikala_image_urls)

    try:
        missing = await list_catalog_missing_image_urls(db_path, limit)
    except Exception as exc:
        logger.warning("digikala images: missing-url list failed: %s", exc)
        return 0
    rows, failures = [], 0
    for row in missing:
        if is_ghost_dkp(row["dkp"]):
            continue  # verified not in panel; never fetch (v1.6.2)
        url = await fetch_public_image_url(row["dkp"], row.get("title"))
        if url:
            rows.append({"dkp": row["dkp"], "image_url": url})
            failures = 0
        else:
            failures += 1
            if failures >= 3 and not rows:
                break
        await asyncio.sleep(0.5)
    if rows:
        await upsert_digikala_image_urls(db_path, rows)
    if missing:
        logger.info("digikala images: public fallback stored %d of %d "
                    "missing", len(rows), len(missing))
    return len(rows)
