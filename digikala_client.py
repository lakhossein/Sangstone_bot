"""Digikala seller Open API adapter.

Live mapping (verified 2026-12-07 against seller.digikala.com, read-only):
- Base is https://seller.digikala.com, live prefix /open-api/v1/ (the old
  /api/v3/ prefix returns 400 "address changed"). All calls need
  Authorization: Bearer <access_token> AND
  User-Agent: DigikalaTrustedBot/SelfToken/1948836. The seller code
  1948836 is the seller_id inside the access-token JWT payload and the
  seller_code returned by GET /open-api/v1/profile/store (store
  «سنگستوون»). Without that User-Agent the API answers 401
  "Invalid User-Agent!".
- Token: POST /open-api/v1/auth/token exchanged an authorization code
  for access (expires 2026-12-07 18:04 Asia/Tehran) + refresh tokens,
  saved 0600 at secrets/digikala_tokens.json. Refresh:
  POST /open-api/v1/auth/refresh-token {access_token, refresh_token}.
- Verified live reads (status 200, counts recorded 2026-12-07):
  GET /auth/scopes (22 scopes), /profile/store, /variants (26 rows),
  /orders (2), /questions (6), /profile/performance, /inventories (26),
  /packages (4), /products/seller (1313 rows), /orders/statistics,
  /invoices (1), /insight/sales-reports?range=last_30_days (2 product
  rows), /insight/trend-sales-reports, /insight/overview?range=last_7_days,
  /orders/history (14), /lightening-deal/promotions (6).
- Verified ABSENT (404 "No route found" on seller-api.digikala.com):
  /returns, /search_ads, /search-ads. There is no dedicated returns or
  search-ads endpoint in the published spec, and no voucher-creation
  endpoint either. get_returns() / get_search_ads() therefore return []
  in live mode and log a warning instead of inventing data.
- Writes are NOT verified: the spec documents
  POST /open-api/v1/batch/variant/update {deadline, items: [{variant_id,
  payload: {selling_price, ...}}]} for price changes, but no write has
  ever been executed against it. change_price() and
  create_discount_code() therefore keep raising DigikalaNotConfigured
  in live mode. Do NOT guess a write endpoint.

Mock mode (DIGIKALA_MOCK_MODE=true, the default) returns the
deterministic sample data below so the whole bot can be tested offline.
"""
from __future__ import annotations

import base64
import json
import logging
import os
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

logger = logging.getLogger(__name__)

# httpx parses NO_PROXY entries as URL patterns and crashes on bracketed
# IPv6 entries such as "[::1]" that this VM sets. Normalise them here too
# (config.py does the same) so this module is safe to import standalone.
for _proxy_var in ("NO_PROXY", "no_proxy"):
    if "[" in os.environ.get(_proxy_var, ""):
        os.environ[_proxy_var] = "localhost,127.0.0.1"

SELLER_CODE = "1948836"
USER_AGENT = f"DigikalaTrustedBot/SelfToken/{SELLER_CODE}"
LIVE_BASE = "https://seller.digikala.com/open-api/v1"


class DigikalaNotConfigured(RuntimeError):
    """Live Digikala access was requested without key/session or mapping."""


@dataclass
class Product:
    product_id: str
    title: str
    price: int
    stock: int = 10
    buybox_price: int | None = None
    sales_per_day: float = 0.0
    cost: int = 0
    commission_rate: float = 0.25
    # v1.2.2 (order images): raw `image_src` from GET /variants
    # (dkstatics-public URL, 115px thumb params). Stored in
    # products_cache as the fallback image for orders whose own
    # payload carries no image.
    image_url: str = ""
    # v1.3.0 (Basalam info): numeric Digikala product id from
    # /variants `product_id` (the DKP number, no prefix). Bridges a
    # variant to basalam_map for the Basalam listing lookup.
    dkp: str = ""
    # v1.5.0 (low-stock alert): /variants `active` flag. Inactive
    # variants never raise a low-stock alert.
    active: bool = True
    # v1.21.0 label سایز/رنگ from /variants raw fields when present.
    variant_attribute: str = ""


# Deterministic sample catalogue (mock only) — Sangestoon-style items.
MOCK_PRODUCTS = [
    Product("DKP-23242884", "دستبند سنگ عقیق مدل A1", 450_000, 10, 460_000, 0.8, 250_000, dkp="23242884"),
    Product("DKP-23242890", "گردنبند یشم مدل B2", 890_000, 5, 890_000, 1.2, 480_000, dkp="23242890"),
    Product("DKP-23242894", "انگشتر زمرد مدل C3", 1_250_000, 3, 1_300_000, 0.4, 700_000, dkp="23242894"),
    Product("DKP-23242900", "تسبیح عقیق مدل D4", 620_000, 8, 600_000, 0.6, 340_000, dkp="23242900"),
]

MOCK_QUESTIONS = [
    {"question_id": "Q1", "product_title": "دستبند سنگ عقیق مدل A1", "question": "این دستبند اصل است؟", "status": "unanswered"},
    {"question_id": "Q2", "product_title": "گردنبند یشم مدل B2", "question": "سایز گردنبند چقدر است؟", "status": "unanswered"},
]

MOCK_ORDERS = [
    {"order_id": "393606467", "order_item_id": "1207037246", "product_variant_id": "5443121",
     "product_title": "انگشتر زمرد مدل C3", "quantity": 1, "selling_price": 5_012_400,
     "amount": 5_012_400, "total_price": 5_012_400, "order_created_at": "2026-12-05T07:11:24.000000+03:30",
     "commitment_date": "2026-12-09T00:00:00.000000+03:30", "ship_deadline": "2026-12-09T00:00:00.000000+03:30",
     "warehouse_status_at": "2026-12-05T07:15:00.000000+03:30", "cancelable": True,
     "supplier_code": "ZB36", "shipping_type": "digikala", "status": "awaiting_shipment", "source": "digikala",
     "image_url": "https://dkstatics-public.digikala.com/digikala-products/c9a63ceb797ac5dbe2f51404ebbc2f79e7b61312_1781870293.jpg?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60"},
    # v1.4.2: second ITEM of the same order — Digikala returns items,
    # not orders (live: 10 open items in 4 orders). Mock open set is
    # 3 items across 2 orders so grouping/item counts are exercised.
    {"order_id": "393606467", "order_item_id": "1207037247", "product_variant_id": "5443122",
     "product_title": "مهره فلوریت مدل SN1467", "quantity": 2, "selling_price": 124_900,
     "amount": 249_800, "total_price": 249_800, "order_created_at": "2026-12-05T07:11:24.000000+03:30",
     "commitment_date": "2026-12-09T00:00:00.000000+03:30", "ship_deadline": "2026-12-09T00:00:00.000000+03:30",
     "warehouse_status_at": "2026-12-05T07:15:00.000000+03:30", "cancelable": True,
     "supplier_code": "ZB36", "shipping_type": "digikala", "status": "awaiting_shipment", "source": "digikala"},
    {"order_id": "389581685", "order_item_id": "1196911220", "product_variant_id": "5443102",
     "product_title": "دستبند سنگ عقیق مدل A1", "quantity": 1, "selling_price": 5_527_000,
     "amount": 5_527_000, "total_price": 5_527_000, "order_created_at": "2026-11-24T11:31:33.000000+03:30",
     "commitment_date": "2026-12-10T00:00:00.000000+03:30", "ship_deadline": "2026-12-10T00:00:00.000000+03:30",
     "warehouse_status_at": "2026-11-24T11:35:00.000000+03:30", "cancelable": True,
     "supplier_code": "A1", "shipping_type": "digikala", "status": "awaiting_shipment", "source": "digikala"},
]

MOCK_HISTORY = [
    {"order_id": "386538417", "order_item_id": "1190000001", "shipment_id": "391691175",
     "product_title": "گردنبند یشم مدل B2", "quantity": 1, "unit_price": 890_000, "total_price": 890_000,
     "order_created_at": "2026-11-20T10:00:00.000000+03:30", "order_status": "processed",
     "order_status_title": "پردازش‌شده", "shipping_type": "digikala", "payment_type": "cash",
     "category": "گردنبند زنانه", "cancellation_info": None, "source": "digikala",
     "image_url": "https://dkstatics-public.digikala.com/digikala-products/e372acb3cfe21729581b123b5d06a1aaf5721c2c_1641025452.jpg?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60"},
    {"order_id": "382589586", "order_item_id": "1180000002", "shipment_id": "391691100",
     "product_title": "تسبیح عقیق مدل D4", "quantity": 1, "unit_price": 620_000, "total_price": 620_000,
     "order_created_at": "2026-11-15T09:00:00.000000+03:30", "order_status": "canceled",
     "order_status_title": "لغوشده", "shipping_type": "digikala", "payment_type": "cash",
     "category": "تسبیح", "cancellation_info": {"canceled_by": "customer", "reason": "انصراف مشتری"},
     "source": "digikala"},
]

MOCK_PACKAGES = [
    {"package_id": "35962998", "package_number": "PKG-35962998", "status": "received",
     "status_title": "دریافت شده", "delivery_type": "digikala", "warehouse": "انبار دانش",
     "created_at": "2026-12-01T08:00:00.000000+03:30", "is_shippable_by_dk": True},
]

MOCK_RETURNS = [
    {"return_id": "R-1001", "order_id": "ORD-501", "product_title": "انگشتر زمرد مدل C3",
     "reason": "عدم تطابق با تصویر", "amount": 1_250_000, "status": "در انتظار بررسی"},
]

MOCK_SETTLEMENTS = [
    {"settlement_id": "S-2026-12-08", "due_date": "2026-12-08", "amount": 4_200_000,
     "expected_amount": 4_200_000, "status": "scheduled"},
]

MOCK_ADS = [
    {"campaign": "کمپین جستجو — عقیق", "impressions": 1240, "clicks": 86, "spend": 320_000},
]


def _parse_token_expiry(value) -> datetime | None:
    """Parse Digikala's {'date': 'YYYY-MM-DD HH:MM:SS.ffffff', 'timezone': 'Asia/Tehran'}."""
    if isinstance(value, dict):
        value = value.get("date")
    if not value:
        return None
    try:
        dt = datetime.fromisoformat(str(value))
    except ValueError:
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone(timedelta(hours=3, minutes=30)))
    return dt


def extract_variant_attribute(item: dict) -> str:
    """سایز/رنگ from a raw variant/order payload (v1.21.0): explicit
    size/color/attribute fields first, else the middle «| … |»
    segment of product_variant_title. '' when genuinely absent."""
    if not isinstance(item, dict):
        return ""
    for key, val in item.items():
        lk = str(key).lower()
        if any(t in lk for t in ("size", "color", "colour")):
            if isinstance(val, dict):
                val = val.get("title") or val.get("value") or val.get("name")
            if val not in (None, "", 0):
                return str(val).strip()
    title = str(item.get("product_variant_title")
                or item.get("product_title") or "")
    parts = [x.strip() for x in title.split("|")]
    for part in parts[1:]:
        if part and "گارانتی" not in part:
            return part
    return ""


@dataclass
class DigikalaClient:
    mock_mode: bool = True
    api_key: str = ""
    panel_session: str = ""
    base_url: str = "https://seller.digikala.com"
    tokens_file: str = ""
    _applied_prices: dict = field(default_factory=dict)
    _tokens: dict | None = field(default=None, repr=False)
    _tokens_loaded: bool = field(default=False, repr=False)
    # v1.1.3 (performance): ONE shared httpx client with keep-alive.
    # _get used to build a fresh AsyncClient per call — a new TCP+TLS
    # handshake every time (measured +~500 ms per call, ~7.5 s per
    # 15-call refresh round). Lazily created inside async methods so
    # it always belongs to the running event loop.
    _client: object = field(default=None, repr=False)

    # -- token handling ------------------------------------------------
    def _tokens_path(self) -> Path:
        if self.tokens_file:
            return Path(self.tokens_file)
        return Path(__file__).resolve().parent / "secrets" / "digikala_tokens.json"

    def _load_tokens(self) -> dict:
        if self._tokens_loaded and self._tokens is not None:
            return self._tokens
        path = self._tokens_path()
        if not path.exists():
            raise DigikalaNotConfigured(f"Digikala tokens file not found: {path}")
        data = json.loads(path.read_text())
        self._tokens = data.get("data") or data
        self._tokens_loaded = True
        return self._tokens

    def _save_tokens(self, data: dict) -> None:
        path = self._tokens_path()
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps({"status": "ok", "data": data}, ensure_ascii=False))
        os.chmod(tmp, 0o600)
        os.replace(tmp, path)
        os.chmod(path, 0o600)
        self._tokens = data

    def _seller_code(self) -> str:
        """seller_id from the access-token JWT payload (no verification)."""
        try:
            tok = self._load_tokens().get("access_token", "")
            payload = tok.split(".")[1]
            payload += "=" * (-len(payload) % 4)
            return str(json.loads(base64.urlsafe_b64decode(payload)).get("seller_id", SELLER_CODE))
        except Exception:
            return SELLER_CODE

    def _get_client(self):
        """Lazily create the one shared httpx client (keep-alive)."""
        import httpx
        if self._client is None:
            self._client = httpx.AsyncClient(
                timeout=45,
                limits=httpx.Limits(max_connections=10, max_keepalive_connections=5),
            )
        return self._client

    async def close(self) -> None:
        """Close the shared client (called on bot shutdown)."""
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None

    async def _refresh(self) -> None:
        tokens = self._load_tokens()
        client = self._get_client()
        resp = await client.post(
            f"{LIVE_BASE}/auth/refresh-token",
            json={"access_token": tokens.get("access_token"), "refresh_token": tokens.get("refresh_token")},
            headers={"Accept": "application/json", "Content-Type": "application/json",
                     "User-Agent": f"DigikalaTrustedBot/SelfToken/{self._seller_code()}"},
            timeout=20,
        )
        resp.raise_for_status()
        data = resp.json()
        new_tokens = data.get("data") or data
        if "access_token" not in new_tokens:
            raise DigikalaNotConfigured("Token refresh returned no access_token.")
        # v1.2.1: never lose the refresh token on rotation. _save_tokens
        # overwrites the whole file with whatever the server returned;
        # if a refresh response ever omits refresh_token, the old file
        # would silently lose it, every later refresh would fail, and
        # preflight check 3 would block startup forever (manual RSA
        # re-auth would be the only way back). Preserve the old value
        # when the response omits it, and assert both tokens survive.
        if "refresh_token" not in new_tokens:
            old_refresh = tokens.get("refresh_token")
            if old_refresh:
                new_tokens["refresh_token"] = old_refresh
                logger.warning("Token refresh response had no refresh_token; kept the previous one.")
        self._save_tokens(new_tokens)
        saved = self._load_tokens()
        if "access_token" not in saved or "refresh_token" not in saved:
            raise DigikalaNotConfigured("Token refresh saved an incomplete token file.")
        logger.info("Digikala access token refreshed; new expiry %s", new_tokens.get("access_token_expires_at"))

    async def _ensure_token(self) -> str:
        tokens = self._load_tokens()
        exp = _parse_token_expiry(tokens.get("access_token_expires_at"))
        now = datetime.now(timezone.utc)
        if exp is not None and exp - now < timedelta(minutes=10):
            logger.info("Digikala access token expires soon (%s); refreshing.", exp)
            await self._refresh()
            tokens = self._load_tokens()
        return tokens["access_token"]

    # -- live HTTP -----------------------------------------------------
    async def _get(self, path: str, params: dict | None = None) -> dict:
        """GET with a 45s timeout and one retry on timeout. The Digikala
        API was observed slow on 2026-12-07 (orders >20s, variants 16s)
        while curl to the same host answered in ~1.5s — a transient
        slowness, not a block; a single retry keeps a refresh round
        from failing on one slow call. Transient 502/503/504 responses
        (observed 2026-12-07 17:28 on /variants) are retried once too."""
        import asyncio as _asyncio
        import httpx
        token = await self._ensure_token()
        headers = {"Authorization": f"Bearer {token}", "Accept": "application/json",
                   "Content-Type": "application/json",
                   "User-Agent": f"DigikalaTrustedBot/SelfToken/{self._seller_code()}"}
        client = self._get_client()
        last_exc: Exception | None = None
        import time as _time
        _t0 = _time.perf_counter()
        for attempt in (1, 2):
            try:
                resp = await client.get(f"{LIVE_BASE}{path}", params=params, headers=headers)
                if resp.status_code == 401:
                    logger.warning("Digikala 401; refreshing token and retrying once.")
                    await self._refresh()
                    token = self._load_tokens()["access_token"]
                    headers["Authorization"] = f"Bearer {token}"
                    resp = await client.get(f"{LIVE_BASE}{path}", params=params, headers=headers)
                resp.raise_for_status()
                try:
                    from eventlog import log_event as _le
                    from config import settings as _s
                    _le("refresh", "source", level="debug",
                        entity=path.split("?")[0],
                        duration_ms=int((_time.perf_counter() - _t0) * 1000),
                        outcome="ok",
                        detail={"http_status": resp.status_code,
                                "endpoint": path.split("?")[0]},
                        bot_db=_s.database_path)
                except Exception:
                    pass
                return resp.json()
            except httpx.HTTPStatusError as exc:
                code = exc.response.status_code if exc.response is not None else 0
                try:
                    from eventlog import log_event as _le
                    from config import settings as _s
                    _le("refresh", "source_error",
                        level="warning" if code in (429, 425) else "error",
                        entity=path.split("?")[0],
                        duration_ms=int((_time.perf_counter() - _t0) * 1000),
                        outcome=f"http_{code}",
                        detail={"http_status": code,
                                "endpoint": path.split("?")[0],
                                "attempt": attempt},
                        bot_db=_s.database_path)
                except Exception:
                    pass
                if code in (502, 503, 504) and attempt == 1:
                    last_exc = exc
                    logger.warning("Digikala GET %s -> %s (attempt %s/2); retrying.", path, code, attempt)
                    await _asyncio.sleep(2)
                    continue
                raise
            except httpx.TimeoutException as exc:
                last_exc = exc
                logger.warning("Digikala GET %s timed out (attempt %s/2); retrying.", path, attempt)
                await _asyncio.sleep(2)
        raise last_exc  # type: ignore[misc]

    async def _get_items(self, path: str, params: dict | None = None,
                         strict: bool = False) -> list[dict]:
        """GET a list endpoint, following pager pages (max 10).

        v1.1.3: pages after the first are fetched IN PARALLEL instead
        of one by one — a 10-page list used to cost 10 sequential
        (slow) Digikala round-trips.

        v1.9.2: strict=True raises on ANY page failure (or a pager
        beyond the 10-page cap) instead of returning a partial
        list. A partial /variants list used to be upserted with
        prune, truncating products_cache (2026-12-19 16:39: page 7
        429 -> cache 341->303), and the stock auto-queue then
        enqueued 35 products that already had variants. Callers
        that prune/replace a cache from the result MUST use strict
        so a failed page keeps the previous complete cache."""
        import asyncio as _asyncio
        first = await self._get(path, {**(params or {}), "page": 1})
        data = first.get("data") or {}
        items = list(data.get("items") or [])
        pager = data.get("pager") or {}
        pager_pages = int(pager.get("total_pages") or 1)
        if strict and pager_pages > 10:
            raise RuntimeError(
                f"Digikala {path}: {pager_pages} pages exceeds the "
                "10-page fetch cap; refusing a partial list")
        total_pages = min(pager_pages, 10)
        if total_pages <= 1 or not items:
            return items
        if strict:
            # v1.9.3: strict pages are fetched SEQUENTIALLY with
            # pacing + 429 backoff. Parallel page bursts reliably
            # 429 on /variants (2026-12-19 evening: every parallel
            # attempt failed a page), which under strict mode would
            # keep the variants cache stale forever; sequential
            # paced pages succeed.
            for p in range(2, total_pages + 1):
                await _asyncio.sleep(0.8)
                for attempt in range(3):
                    try:
                        body = await self._get(
                            path, {**(params or {}), "page": p})
                        break
                    except Exception as exc:
                        code = getattr(
                            getattr(exc, "response", None),
                            "status_code", 0)
                        if code == 429 and attempt < 2:
                            logger.warning(
                                "Digikala %s page %d 429; backing "
                                "off 25s (attempt %d/3)",
                                path, p, attempt + 1)
                            await _asyncio.sleep(25)
                            continue
                        raise
                items.extend(
                    (body.get("data") or {}).get("items") or [])
            return items
        bodies = await _asyncio.gather(
            *(self._get(path, {**(params or {}), "page": p}) for p in range(2, total_pages + 1)),
            return_exceptions=True,
        )
        for body in bodies:
            if isinstance(body, Exception):
                if strict:
                    raise body
                logger.warning("Digikala %s page fetch failed (kept page 1): %s", path, body)
                continue
            items.extend((body.get("data") or {}).get("items") or [])
        return items

    def _live(self) -> None:
        if self.mock_mode:
            return
        self._load_tokens()

    # -- reads ---------------------------------------------------------
    async def get_products(self) -> list[Product]:
        if self.mock_mode:
            out = []
            for p in MOCK_PRODUCTS:
                q = Product(**{**p.__dict__})
                if p.product_id in self._applied_prices:
                    q.price = self._applied_prices[p.product_id]
                out.append(q)
            return out
        self._live()
        products = []
        # strict: products_cache is pruned to this list and the
        # stock queue reads it as "has variant" truth (v1.9.2).
        for item in await self._get_items("/variants", strict=True):
            price = item.get("price_sale") or item.get("cash_selling_price") or 0
            products.append(Product(
                product_id=str(item.get("product_variant_id")),
                title=item.get("product_title") or item.get("title") or "",
                price=int(price),
                stock=int(item.get("marketplace_seller_stock") or 0),
                buybox_price=int(item["buy_box_price"]) if item.get("buy_box_price") else None,
                sales_per_day=0.0,
                cost=0,
                # v1.2.2: variant image (fallback source for order photos).
                image_url=str(item.get("image_src") or ""),
                dkp=str(item.get("product_id") or ""),
                active=item.get("active") not in (False, 0, "0", "false", "False"),
                variant_attribute=extract_variant_attribute(item),
            ))
        return products

    async def get_buyer_questions(self) -> list[dict]:
        if self.mock_mode:
            return [dict(q) for q in MOCK_QUESTIONS]
        self._live()
        out = []
        for item in await self._get_items("/questions"):
            if item.get("answer_count"):
                continue
            product = item.get("product") or {}
            _dkp = (product.get("id") or product.get("product_id")
                    or item.get("product_id") or "")
            out.append({
                "question_id": str(item.get("id")),
                "product_title": product.get("title") or "",
                "question": item.get("body") or "",
                "status": "unanswered",
                # v1.13.0: DKP + date when the API carries them, for
                # the readable question detail (link + Shamsi date).
                "dkp": str(_dkp) if str(_dkp).isdigit() else "",
                "created_at": (item.get("created_at")
                               or item.get("date") or ""),
            })
        return out

    # -- order reads ---------------------------------------------------
    # Status changes are REPORT-ONLY by the seller's instruction
    # (2026-12-07): the seller does not change order status himself and
    # the bot must not either. The bot polls, detects changes, stores
    # them in order_status_history and notifies the admin. No order
    # status-change write endpoint is implemented in this module.
    # Likewise there is NO seller order-creation endpoint in the spec
    # (POST /orders does not exist; /orders only has GET list and
    # DELETE cancel-item). /neworder in the bot is therefore a LOCAL
    # manual registration in the bot DB, never sent to Digikala.
    @staticmethod
    def _norm_open_order(item: dict) -> dict:
        return {
            "order_id": str(item.get("order_id")),
            "order_item_id": str(item.get("order_item_id") or ""),
            "product_variant_id": str(item.get("product_variant_id") or ""),
            "product_title": item.get("product_variant_title") or "",
            "variant_attribute": extract_variant_attribute(item),
            "quantity": int(item.get("quantity") or 1),
            "selling_price": int(item.get("selling_price") or 0),
            "amount": int(item.get("total_price") or 0),
            "total_price": int(item.get("total_price") or 0),
            "order_created_at": item.get("order_created_at") or "",
            "commitment_date": item.get("commitment_date") or "",
            # v1.2.2 (order images): raw /orders items carry
            # `product_image_url` (dkstatics-public, 115px thumb
            # params — order_images.display_image_url upsizes it).
            "image_url": str(item.get("product_image_url") or ""),
            "ship_deadline": item.get("commitment_date") or "",
            "warehouse_status_at": item.get("warehouse_status_at") or "",
            "cancelable": bool(item.get("cancelable")),
            "supplier_code": item.get("supplier_code") or "",
            "shipping_type": "digikala",
            # /orders lists ACTIVE order items only and carries no status
            # field; an open item is awaiting shipment by definition.
            "status": "awaiting_shipment",
            "source": "digikala",
        }

    @staticmethod
    def _norm_history_item(item: dict) -> dict:
        status = item.get("order_status") or {}
        cancel = item.get("cancellation_info") or {}
        return {
            "order_id": str(item.get("order_id")),
            "order_item_id": "",
            "shipment_id": str(item.get("shipment_id") or ""),
            "product_variant_id": str(item.get("product_variant_id") or ""),
            "product_title": item.get("product_variant_title") or "",
            "variant_attribute": extract_variant_attribute(item),
            "quantity": int(item.get("quantity") or 1),
            "unit_price": int(item.get("unit_price") or 0),
            "total_price": int(item.get("total_price") or 0),
            "amount": int(item.get("total_price") or 0),
            "order_created_at": item.get("order_created_at") or "",
            # v1.2.2 (order images): raw /orders/history items carry
            # `image_src` (same dkstatics-public host as /variants).
            "image_url": str(item.get("image_src") or ""),
            "order_status": status.get("key") or "",
            "order_status_title": status.get("title") or "",
            "status": status.get("key") or "",
            "shipping_type": (item.get("shipping_type") or {}).get("key") or "",
            "payment_type": (item.get("payment_type") or {}).get("key") or "",
            "category": item.get("category") or "",
            "cancellation_info": cancel or None,
            # v1.19.0 customer parcel serials (sanitized fields only)
            "serials": [
                {"serial": str(x.get("serial") or ""),
                 "order_shipped_at": x.get("order_shipped_at") or "",
                 "warehouse_title": x.get("warehouse_title") or "",
                 "serial_status": (x.get("serial_status") or {}).get("key")
                 if isinstance(x.get("serial_status"), dict)
                 else str(x.get("serial_status") or "")}
                for x in (item.get("serials") or [])
                if isinstance(x, dict)],
            "source": "digikala",
        }

    async def get_orders(self) -> list[dict]:
        if self.mock_mode:
            return [dict(o) for o in MOCK_ORDERS]
        self._live()
        return [self._norm_open_order(i) for i in await self._get_items("/orders")]

    async def search_orders(self, term: str) -> list[dict]:
        """GET /orders?search[search_term]=... (product title, variant id, order id)."""
        if self.mock_mode:
            t = str(term)
            return [dict(o) for o in MOCK_ORDERS if t in o["order_id"] or t in o["product_title"]]
        self._live()
        return [self._norm_open_order(i)
                for i in await self._get_items("/orders", {"search[search_term]": str(term)})]

    async def get_order_history(self, order_type: str | None = None) -> list[dict]:
        """GET /orders/history — processed / returned / canceled items.
        Verified live 2026-12-07: 14 rows, statuses canceled 9, processed 4,
        returned 1, all shipping_type digikala."""
        if self.mock_mode:
            return [dict(h) for h in MOCK_HISTORY]
        self._live()
        params = {"order_type": order_type} if order_type else None
        return [self._norm_history_item(i) for i in await self._get_items("/orders/history", params)]

    async def get_order_statistics(self) -> dict:
        """GET /orders/statistics — counts by shipping type.
        Verified live 2026-12-07: all_shipped_by_dk=1, shipped_by_seller_count=0."""
        if self.mock_mode:
            return {"all_shipped_by_dk": 1, "shipped_by_seller_count": 0,
                    "seller_nearby_stores_order_count": 0,
                    "seller_nearby_stores_pending_order_count": 0}
        self._live()
        body = await self._get("/orders/statistics")
        return body.get("data") or {}

    async def get_sbs_orders(self) -> list[dict]:
        """GET /ship-by-seller-orders — ship-by-seller shipments.
        Verified live 2026-12-07: 0 rows (Sangestoon's orders are all
        shipped by Digikala). Fields when present include shipmentId,
        orderId, status {text, text_fa}, nextStatus, variants, trackingCode,
        customer_name/address/postal/phone (fetched live only, never stored)."""
        if self.mock_mode:
            return []
        self._live()
        out = []
        for item in await self._get_items("/ship-by-seller-orders"):
            status = item.get("status") or {}
            out.append({
                "shipment_id": str(item.get("shipmentId") or ""),
                "order_id": str(item.get("orderId") or ""),
                "status": status.get("text") or "",
                "status_title": status.get("text_fa") or "",
                "next_status": item.get("nextStatus") or "",
                "order_date": item.get("orderDate") or "",
                "promise_date": item.get("promiseDate") or "",
                "shipping_provider": item.get("shippingProvider") or "",
                "tracking_code": item.get("trackingCode") or "",
                "item_count": int(item.get("itemCount") or 0),
                "shipping_cost": int(item.get("shippingCost") or 0),
                "variants": item.get("variants") or [],
                "is_cancelled": bool(item.get("isCancelled")),
                "source": "sbs",
            })
        return out

    async def get_sbs_order_detail(self, shipment_id: str) -> dict:
        """GET /ship-by-seller-orders/{shipment_id} — full SBS detail.
        No live SBS shipment exists to test against (0 rows, 2026-12-07)."""
        if self.mock_mode:
            return {}
        self._live()
        body = await self._get(f"/ship-by-seller-orders/{shipment_id}")
        return body.get("data") or {}

    async def get_packages(self) -> list[dict]:
        """GET /packages. Verified live 2026-12-07: 4 rows, all status received."""
        if self.mock_mode:
            return [dict(p) for p in MOCK_PACKAGES]
        self._live()
        out = []
        for item in await self._get_items("/packages"):
            status = item.get("status") or {}
            out.append({
                "package_id": str(item.get("package_id") or ""),
                "package_number": item.get("package_number") or "",
                "status": status.get("key") or "",
                "status_title": status.get("title") or "",
                "delivery_type": (item.get("delivery_type") or {}).get("title")
                    if isinstance(item.get("delivery_type"), dict)
                    else str(item.get("delivery_type") or ""),
                "warehouse": (item.get("warehouse") or {}).get("title") if isinstance(item.get("warehouse"), dict) else (item.get("warehouse") or ""),
                "created_at": item.get("created_at") or "",
                "received_at": item.get("received_at") or "",
                "is_shippable_by_dk": bool(item.get("is_shippable_by_dk")),
            })
        return out

    async def get_package_detail(self, package_id: str) -> dict:
        """GET /packages/{package_id}. Verified live 2026-12-07: 200, 1 row."""
        if self.mock_mode:
            return dict(MOCK_PACKAGES[0]) if MOCK_PACKAGES else {}
        self._live()
        body = await self._get(f"/packages/{package_id}")
        data = body.get("data") or {}
        items = data.get("items")
        if isinstance(items, list) and items:
            return items[0]
        return data if isinstance(data, dict) else {}

    async def get_package_products(self, package_id: str) -> list[dict]:
        """GET /packages/{id} -> normalized package_products rows.

        v1.18.3: a delivered order stays in /orders (awaiting
        shipment) until warehouse processing moves it to
        /orders/history; the ONLY panel signal that the seller
        delivered it is a package with status received whose
        package_products cover the order items (dkpc = variant id,
        delivered_count = units received)."""
        if self.mock_mode:
            return []
        self._live()
        body = await self._get(f"/packages/{package_id}")
        data = body.get("data") or {}
        items = data.get("items") or {}
        rows = items.get("package_products") if isinstance(items, dict) else []
        out = []
        for r in rows or []:
            st = r.get("status") or {}
            out.append({
                "variant_id": str(r.get("dkpc") or ""),
                "dkp": str(r.get("dkp") or ""),
                "delivered_count": int(r.get("delivered_count") or 0),
                "status": next(iter(st), "") if isinstance(st, dict) else str(st),
            })
        return out

    async def get_shipments_dk(self) -> list[dict]:
        """GET /shipments/dk — Digikala-pickup shipments.
        Verified live 2026-12-07: 0 rows."""
        if self.mock_mode:
            return []
        self._live()
        return await self._get_items("/shipments/dk")

    async def get_promotions(self) -> list[dict]:
        """GET /lightening-deal/promotions. Verified live 2026-12-07: 6 rows."""
        if self.mock_mode:
            return [{"promotion_id": "PROMO-1", "title": "پروموشن بلک فرایدی", "status": "active"}]
        self._live()
        # Live shape (verified 2026-12-07): a list of calendar days, each
        # with a "timeslots" dict keyed by promotion id. Expand one row
        # per timeslot.
        out = []
        for item in await self._get_items("/lightening-deal/promotions"):
            day = item.get("startDate") or ""
            slots = item.get("timeslots") or {}
            if isinstance(slots, dict):
                for _key, slot in slots.items():
                    if not isinstance(slot, dict):
                        continue
                    out.append({
                        "promotion_id": str(slot.get("promotionId") or _key or ""),
                        "title": f"پروموشن {day} {slot.get('startAtTime') or ''} تا {slot.get('endAtTime') or ''}",
                        "status": "active",
                        "start_at": slot.get("startAt") or "",
                        "end_at": slot.get("endAt") or "",
                        "raw": {"day": item, "slot": slot},
                    })
        return out

    async def get_products_seller_total(self) -> int:
        """Total products in /products/seller (count only, one page).
        Verified live 2026-12-07: 1313 rows total."""
        if self.mock_mode:
            return 1313
        self._live()
        body = await self._get("/products/seller", {"page": 1})
        data = body.get("data") or {}
        pager = data.get("pager") or {}
        for key in ("total", "total_items", "total_count", "count"):
            if pager.get(key):
                return int(pager[key])
            if data.get(key):
                return int(data[key])
        items = data.get("items") or []
        total_pages = pager.get("total_pages") or 1
        return int(len(items) * total_pages)

    async def get_seller_product_images(self, pace_seconds: float = 0.35,
                                        max_pages: int = 80) -> list[dict]:
        """DKP -> main-image URL for every seller product (v1.6.0).

        Source: GET /products/seller `image_src` (dkstatics-public
        thumb). Verified live 2026-12-18: 2,126 rows, every row has
        image_src; coverage vs the catalog seed — needs_edit
        1642/1642, in_review 120/120, duplicate 24/24, deleted
        83/83, approved 183/201 (the 18 missing are old approved
        catalog-join rows). The public routes do NOT work from this
        VM (api.digikala.com/v1/product/<dkp>/ -> 404, /v2 -> 403,
        www page is a JS shell with no og:image), so this seller
        list is the only verified image source. Pages are fetched
        sequentially with pacing (43 pages at 50/page live); a 429
        or any page failure stops the scan and returns what was
        collected — partial data is still useful and the next sync
        (hours later) completes it."""
        if self.mock_mode:
            return [
                {"dkp": "22056166",
                 "image_url": "https://dkstatics-public.digikala.com/"
                              "digikala-products/mock22056166.jpg"
                              "?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60"},
                {"dkp": "23556837",
                 "image_url": "https://dkstatics-public.digikala.com/"
                              "digikala-products/mock23556837.jpg"
                              "?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60"},
            ]
        self._live()
        import asyncio as _asyncio
        rows: dict[str, dict] = {}
        page = 1
        while page <= max_pages:
            try:
                body = await self._get("/products/seller", {"page": page})
            except Exception as exc:
                logger.warning(
                    "seller product images: page %d failed (%s); "
                    "returning %d rows collected", page, exc, len(rows))
                break
            data = body.get("data") or {}
            items = data.get("items") or []
            if not items:
                break
            for item in items:
                dkp = str(item.get("product_id") or "").strip()
                url = str(item.get("image_src") or "").strip()
                if dkp and url:
                    rows[dkp] = {"dkp": dkp, "image_url": url}
            total_pages = int((data.get("pager") or {}).get("total_pages") or 0)
            if total_pages and page >= total_pages:
                break
            page += 1
            if pace_seconds:
                await _asyncio.sleep(pace_seconds)
        return list(rows.values())

    async def get_seller_products(self, pace_seconds: float = 0.35,
                                  max_pages: int = 80) -> tuple[list[dict], bool]:
        """Every seller product for catalog sync (v1.6.3):
        [{dkp, title, moderation_status, image_url}] plus a
        `complete` flag — False when a page failed (429 etc.), in
        which case absence must NOT be inferred. Verified live
        2026-12-18: 2,173 rows / 44 pages; moderation_status values
        approved / waiting_for_confirm / in_review /
        in_review_after_approved / duplicate / removed."""
        if self.mock_mode:
            return ([
                {"dkp": "22056166", "title": "دستبند نمونه تاییدشده",
                 "moderation_status": "approved",
                 "image_url": "https://dkstatics-public.digikala.com/"
                              "digikala-products/mock22056166.jpg"},
                {"dkp": "23556837", "title": "کالای نمونه در حال بررسی",
                 "moderation_status": "waiting_for_confirm",
                 "image_url": "https://dkstatics-public.digikala.com/"
                              "digikala-products/mock23556837.jpg"},
            ], True)
        self._live()
        import asyncio as _asyncio
        rows: dict[str, dict] = {}
        page = 1
        complete = False
        while page <= max_pages:
            try:
                body = await self._get("/products/seller", {"page": page})
            except Exception as exc:
                logger.warning(
                    "seller products sync: page %d failed (%s); "
                    "returning %d rows, incomplete", page, exc, len(rows))
                break
            data = body.get("data") or {}
            items = data.get("items") or []
            _pager = data.get("pager") or {}
            _tp = int(_pager.get("total_pages") or 0)
            _tr = int(_pager.get("total_rows") or 0)
            if not items:
                # Empty page is complete ONLY past the reported last
                # page (review 2026-12-21: empty page 11 of 57 was
                # treated complete and hid 2,314 rows).
                complete = bool(_tp and page > _tp
                                and (not _tr or len(rows) >= _tr))
                if not complete:
                    logger.warning(
                        "seller products sync: empty page %d of %s "
                        "(%d/%s rows); incomplete", page, _tp or "?",
                        len(rows), _tr or "?")
                break
            for item in items:
                dkp = str(item.get("product_id") or "").strip()
                if not dkp:
                    continue
                rows[dkp] = {
                    "dkp": dkp,
                    "title": str(item.get("title_fa")
                                 or item.get("title") or ""),
                    "moderation_status": str(
                        (item.get("moderation_status") or {}).get("status")
                        or item.get("status_data") or ""),
                    "image_url": str(item.get("image_src") or "").strip(),
                }
            total_pages = _tp
            if total_pages and page >= total_pages:
                complete = (not _tr or len(rows) >= _tr)
                break
            page += 1
            if pace_seconds:
                await _asyncio.sleep(pace_seconds)
        return list(rows.values()), complete

    async def get_returns(self) -> list[dict]:
        if self.mock_mode:
            return [dict(r) for r in MOCK_RETURNS]
        self._live()
        # No dedicated returns endpoint exists in the Digikala Open API
        # (GET /open-api/v1/returns -> 404, verified 2026-12-07). Return
        # [] rather than inventing returns; returns are visible in the
        # panel, not in the API.
        logger.warning("Digikala Open API has no returns endpoint; get_returns returns [].")
        return []

    async def get_seller_level(self) -> dict:
        if self.mock_mode:
            return {"level": "نقره‌ای", "score": 78, "next_level": "طلایی",
                    "points_to_next": 22, "penalties": []}
        self._live()
        # No seller-level endpoint exists in the Open API. /profile/performance
        # gives satisfaction / on-time / not-returned rates instead.
        body = await self._get("/profile/performance")
        data = body.get("data") or {}
        summary = data.get("summary") or {}
        sat = (data.get("customer_statisfaction") or {}).get("rate") or 0
        on_time = summary.get("delivered_on_time_percentage") or 0
        return {
            "level": f"رضایت مشتری {sat}٪ • تحویل به‌موقع {on_time}٪",
            "score": int(sat),
            "next_level": "—",
            "points_to_next": 0,
            "penalties": [],
        }

    async def get_settlements(self) -> list[dict]:
        if self.mock_mode:
            return [dict(s) for s in MOCK_SETTLEMENTS]
        self._live()
        out = []
        for item in await self._get_items("/invoices"):
            payout = item.get("payout_order_status") or {}
            due = (item.get("cash_sale_date") or item.get("end_date") or "")[:10]
            out.append({
                "settlement_id": str(item.get("id")),
                "due_date": due,
                "amount": int(item.get("invoice_total_amount") or 0),
                "expected_amount": int(item.get("invoice_total_amount") or 0),
                "status": payout.get("title") or item.get("settlement_status") or "—",
            })
        return out

    async def get_sales_history(self, days: int = 30) -> list[dict]:
        if self.mock_mode:
            # Deterministic 30-day sample, oldest first.
            base = [420_000, 510_000, 380_000, 640_000, 590_000, 720_000, 480_000]
            out = []
            for i in range(days):
                out.append({"day": f"2026-11-{i+1:02d}" if i < 30 else f"2026-12-{i-29:02d}",
                            "amount": base[i % len(base)], "quantity": 2 + (i % 3)})
            return out
        self._live()
        # The insight sales-reports endpoint is a per-product aggregate,
        # not a daily series. Build the daily series from order history
        # plus current open orders (history lags open orders), deduped.
        history = await self._get_items("/orders/history")
        seen = {str(item.get("order_id")) for item in history}
        for item in await self._get_items("/orders"):
            if str(item.get("order_id")) not in seen:
                history.append({
                    "order_created_at": item.get("order_created_at"),
                    "total_price": item.get("total_price"),
                    "quantity": item.get("quantity"),
                })
        per_day: dict[str, dict] = {}
        for item in history:
            created = str(item.get("order_created_at") or "")[:10]
            if not created:
                continue
            row = per_day.setdefault(created, {"day": created, "amount": 0, "quantity": 0})
            row["amount"] += int(item.get("total_price") or 0)
            row["quantity"] += int(item.get("quantity") or 0)
        today = datetime.now(timezone(timedelta(hours=3, minutes=30))).date()
        out = []
        for i in range(days - 1, -1, -1):
            day = (today - timedelta(days=i)).isoformat()
            out.append(per_day.get(day, {"day": day, "amount": 0, "quantity": 0}))
        return out

    async def get_search_ads(self) -> list[dict]:
        if self.mock_mode:
            return [dict(a) for a in MOCK_ADS]
        self._live()
        # GET /open-api/v1/search_ads and /search-ads both return 404
        # "No route found" (verified 2026-12-07). The search_ads scope
        # exists on the token, but the spec publishes no endpoint for it.
        logger.warning("Digikala Open API has no search-ads endpoint; get_search_ads returns [].")
        return []

    # -- writes (panel actions; mock applies locally, live UNVERIFIED) --
    async def change_price(self, product_id: str, new_price: int) -> dict:
        if new_price <= 0:
            raise ValueError("new_price must be positive")
        if self.mock_mode:
            self._applied_prices[product_id] = new_price
            logger.info("MOCK price change %s -> %s", product_id, new_price)
            return {"product_id": product_id, "new_price": new_price, "status": "applied", "mode": "mock"}
        raise DigikalaNotConfigured(
            "change_price is NOT verified live. The spec documents "
            "POST /open-api/v1/batch/variant/update "
            "{deadline, items: [{variant_id, payload: {selling_price}}]}, "
            "but no write has ever been executed against it. Verify with a "
            "test variant before enabling."
        )

    async def create_discount_code(self, code: str, percent: int, **kwargs) -> dict:
        if not (1 <= percent <= 90):
            raise ValueError("percent must be 1..90")
        if self.mock_mode:
            return {"code": code, "percent": percent, "status": "created", "mode": "mock", **kwargs}
        raise DigikalaNotConfigured(
            "create_discount_code is NOT verified live: the published Open "
            "API spec has no voucher/discount-code creation endpoint."
        )
