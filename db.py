"""SQLite storage (aiosqlite). No network, no secrets stored here.

Tables: users, goals, price_changes, returns_cache, settlements,
feature_requests, sales_history, buyer_questions, notifications_log, orders.
"""
from __future__ import annotations

import aiosqlite

from dbconn import connect, connect_sync  # central helper: busy_timeout+foreign_keys (v1.25.2)

from utils import fmt_jalali_dt

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    user_id INTEGER PRIMARY KEY, platform TEXT NOT NULL DEFAULT 'telegram',
    username TEXT, first_name TEXT, is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS goals (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
    month TEXT NOT NULL, target_amount INTEGER NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    UNIQUE(user_id, month)
);
CREATE TABLE IF NOT EXISTS price_changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
    product_id TEXT NOT NULL, product_title TEXT NOT NULL,
    old_price INTEGER NOT NULL, new_price INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'queued',
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    applied_at TEXT
);
CREATE TABLE IF NOT EXISTS returns_cache (
    return_id TEXT PRIMARY KEY, order_id TEXT, product_title TEXT,
    reason TEXT, amount INTEGER, status TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS settlements (
    settlement_id TEXT PRIMARY KEY, due_date TEXT, amount INTEGER,
    expected_amount INTEGER, status TEXT
);
CREATE TABLE IF NOT EXISTS feature_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, user_id INTEGER NOT NULL,
    text TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS sales_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL,
    product_id TEXT, product_title TEXT, quantity INTEGER NOT NULL DEFAULT 0,
    amount INTEGER NOT NULL DEFAULT 0, UNIQUE(day, product_id)
);
CREATE TABLE IF NOT EXISTS buyer_questions (
    question_id TEXT PRIMARY KEY, product_title TEXT, question TEXT,
    status TEXT NOT NULL DEFAULT 'unanswered', dkp TEXT, created_at TEXT
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, order_item_id TEXT, product_variant_id TEXT,
    product_title TEXT, quantity INTEGER NOT NULL DEFAULT 1,
    unit_price INTEGER NOT NULL DEFAULT 0, amount INTEGER,
    ship_deadline TEXT, created_at TEXT, status TEXT,
    shipping_type TEXT, source TEXT NOT NULL DEFAULT 'digikala',
    customer_name TEXT, notes TEXT,
    item_count INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- v1.4.2 (order items): Digikala /orders and /orders/history return
-- ITEMS, not orders — one order_id can carry many items (live
-- 2026-12-18: 10 open items across 4 orders; the panel counts items,
-- the bot deduped by order_id and showed 4). orders keeps one
-- aggregate row per order (amount/quantity summed, item_count set);
-- the individual items live here for the detail screen.
CREATE TABLE IF NOT EXISTS order_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
    order_item_id TEXT, product_variant_id TEXT, product_title TEXT,
    quantity INTEGER NOT NULL DEFAULT 1,
    unit_price INTEGER NOT NULL DEFAULT 0, amount INTEGER NOT NULL DEFAULT 0,
    status TEXT, image_url TEXT,
    -- v1.9.4: قیمت خرید per item, Rial = 70% of Basalam undiscounted
    -- price (user: «این رو در دیتابیس اگه نیست، ستون جدید اضافه کن
    -- که بمونه»). Canonical variant-level value also on
    -- products_cache.purchase_price_rial; this is the order snapshot
    -- the PDF reads. NULL = unmapped/unknown, never guessed.
    purchase_price_rial INTEGER
);
CREATE INDEX IF NOT EXISTS idx_order_items_order ON order_items(order_id);
-- v1.11.0 (per-item procurement marking): after an order registers,
-- its items are procured from the supplier; after a procurement
-- round new orders arrive and procured items must stay distinct
-- from newly registered ones. Marks live in their OWN table keyed
-- by (order_id, item_key) so the refresh replace-all of order_items
-- can never wipe them. item_key: 'i:<order_item_id>' when Digikala
-- gave one, else 'v:<variant_id>', else 't:<title>'. procured_at
-- NULL = unmarked (row kept for history); no row = never marked =
-- «تأمین‌نشده» (new items default unprocured).
CREATE TABLE IF NOT EXISTS order_item_procurement (
    order_id TEXT NOT NULL, item_key TEXT NOT NULL,
    order_item_id TEXT, product_variant_id TEXT, product_title TEXT,
    procured_at TEXT, procured_by_platform TEXT,
    procured_by_chat_id INTEGER, procured_by_name TEXT,
    updated_at TEXT,
    PRIMARY KEY(order_id, item_key)
);
CREATE TABLE IF NOT EXISTS order_status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
    old_status TEXT, new_status TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'digikala',
    changed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_order_status_history_order ON order_status_history(order_id);
-- v1.1.3 (performance): the orders list used to fetch 1000 rows and
-- filter/sort in Python (SCAN + TEMP B-TREE on every page click; 15 ms
-- at 10k rows and growing linearly). This index serves the SQL-side
-- pagination (source + created_at) with no temp sort.
CREATE INDEX IF NOT EXISTS idx_orders_source_created ON orders(source, created_at DESC, order_id DESC);
-- v1.2.0 (orders filter): status filtering is one WHERE clause on
-- this index instead of a full scan; ship_deadline is included so
-- the «برای ارسال» view can sort by deadline without a temp sort.
CREATE INDEX IF NOT EXISTS idx_orders_status ON orders(source, status, ship_deadline);
CREATE TABLE IF NOT EXISTS notifications_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT, user_id INTEGER,
    kind TEXT, text TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- v1.2.3 (login-code forwarding): pending-request metadata ONLY.
-- There is deliberately NO code column here, and none may ever be
-- added: the code itself lives only in a handler-local variable
-- while it is being forwarded and is never stored, logged or
-- snapshotted. expires_at is a Unix epoch (seconds, UTC) so the
-- atomic claim can compare it in SQL against strftime('%s','now').
CREATE TABLE IF NOT EXISTS login_code_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT, requester_platform TEXT NOT NULL,
    requester_chat_id INTEGER NOT NULL, requester_user_id INTEGER NOT NULL,
    requester_name TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now')),
    created_epoch INTEGER NOT NULL, expires_at INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending', delivered_at TEXT
);
-- DB-first cache (2026-12-07): every live dataset the bot reads is stored
-- here by the background refresh job, so handlers reply from the DB
-- instantly instead of calling Digikala on each click.
CREATE TABLE IF NOT EXISTS cache_meta (
    dataset TEXT PRIMARY KEY, last_updated_at TEXT, row_count INTEGER NOT NULL DEFAULT 0,
    source TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS products_cache (
    product_id TEXT PRIMARY KEY, dkp TEXT, title TEXT, price INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0, buybox_price INTEGER, sales_per_day REAL NOT NULL DEFAULT 0,
    cost INTEGER NOT NULL DEFAULT 0, commission_rate REAL NOT NULL DEFAULT 0.25,
    -- v1.9.4: canonical per-variant purchase price, Rial = 70% of
    -- Basalam undiscounted (primary_price) price, rounded to 100.
    purchase_price_rial INTEGER,
    active INTEGER NOT NULL DEFAULT 1,
    updated_at TEXT
);
-- v1.5.0 (low-stock alert): one row per variant that has crossed
-- below 3 units. resolved_at NULL = alert open (already messaged,
-- never repeated while still low); set when stock returns to >=3
-- (or the variant is deactivated), which re-arms the alert.
CREATE TABLE IF NOT EXISTS low_stock_alerts (
    variant_id TEXT PRIMARY KEY, dkp TEXT, title TEXT,
    stock INTEGER NOT NULL DEFAULT 0, alerted_at TEXT, resolved_at TEXT
);
-- v1.3.0 (Basalam info in order detail): Digikala DKP -> Basalam pid
-- mapping, seeded from basalam_map.json (generated from the shared
-- product-import database; dkp/pid/title only, no secrets), plus the
-- live Basalam listing cache (prices in Toman, as Basalam displays).
CREATE TABLE IF NOT EXISTS basalam_map (
    dkp TEXT PRIMARY KEY, basalam_pid INTEGER NOT NULL, title TEXT
);
CREATE INDEX IF NOT EXISTS idx_basalam_map_title ON basalam_map(title);
CREATE TABLE IF NOT EXISTS basalam_cache (
    basalam_pid INTEGER PRIMARY KEY, title TEXT,
    price_toman INTEGER NOT NULL DEFAULT 0,
    primary_price_toman INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0,
    is_available INTEGER NOT NULL DEFAULT 0,
    photo_url TEXT, fetched_at TEXT
);
-- v1.4.0 (Products section): full Digikala catalog snapshot seeded
-- from digikala_catalog.json (generated from the shared database),
-- browsable by exact panel status. product_key is 'd<dkp>' for
-- completed products and 'r<draft_id>' for incomplete drafts, so
-- every one of the 2,394 registered rows has a stable identity.
CREATE TABLE IF NOT EXISTS digikala_catalog (
    product_key TEXT PRIMARY KEY, dkp TEXT, draft_id INTEGER,
    title TEXT, panel_status TEXT, basalam_pid INTEGER,
    not_in_panel INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_digikala_catalog_status
    ON digikala_catalog(panel_status, basalam_pid);
CREATE UNIQUE INDEX IF NOT EXISTS idx_digikala_catalog_dkp
    ON digikala_catalog(dkp) WHERE dkp IS NOT NULL;
CREATE UNIQUE INDEX IF NOT EXISTS idx_digikala_catalog_draft
    ON digikala_catalog(draft_id) WHERE draft_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_digikala_catalog_pid
    ON digikala_catalog(basalam_pid);
-- v1.4.0: matches the owner makes in the bot by sending a Basalam
-- link. History rows (latest wins); re-applied over both seeds on
-- every startup so a reseed can never wipe a manual match. The
-- main agent exports these into the repo matching overlay.
CREATE TABLE IF NOT EXISTS manual_matches (
    id INTEGER PRIMARY KEY AUTOINCREMENT, product_key TEXT NOT NULL,
    dkp TEXT, draft_id INTEGER, basalam_pid INTEGER NOT NULL,
    matched_at TEXT, matched_by_platform TEXT,
    matched_by_chat_id INTEGER, source TEXT NOT NULL DEFAULT 'bot_link',
    moved_from_product_key TEXT, moved_from_dkp TEXT
);
CREATE INDEX IF NOT EXISTS idx_manual_matches_product
    ON manual_matches(product_key);
CREATE INDEX IF NOT EXISTS idx_manual_matches_pid
    ON manual_matches(basalam_pid);
-- v1.14.2 (seller rule 2026-12-20 11:57): a Basalam link that is
-- already matched to another Digikala product is NEVER transferred.
-- It is recorded here as a duplicate case for the seller's one-time
-- decision; the existing mapping stays untouched. Durable table +
-- data/duplicate_cases.jsonl export, hook-synced to the repo.
CREATE TABLE IF NOT EXISTS duplicate_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    claimant_product_key TEXT NOT NULL, claimant_dkp TEXT,
    claimant_draft_id INTEGER, claimant_title TEXT,
    claimant_status TEXT,
    holder_product_key TEXT, holder_dkp TEXT, holder_title TEXT,
    holder_status TEXT,
    basalam_pid INTEGER NOT NULL,
    recorded_at TEXT, recorded_by_platform TEXT,
    recorded_by_chat_id INTEGER, source TEXT NOT NULL DEFAULT 'bot_link',
    status TEXT NOT NULL DEFAULT 'pending_decision',
    UNIQUE(claimant_product_key, basalam_pid)
);
CREATE INDEX IF NOT EXISTS idx_duplicate_cases_claimant
    ON duplicate_cases(claimant_product_key);
CREATE INDEX IF NOT EXISTS idx_duplicate_cases_pid
    ON duplicate_cases(basalam_pid);
-- v1.5.1 (restart-safe link matching): the in-memory
-- ConversationHandler state died with the process when a VM
-- replacement restarted the bot mid-flow (2026-12-18 ~21:38), and
-- the owner's link registration silently never saved. The flow
-- state now lives here, keyed by platform+chat, so sending the
-- link or tapping confirm after a restart resumes the same flow.
-- stage: awaiting_link / awaiting_confirm. Timestamps are UTC
-- ISO-8601 text; expires_at is 5 minutes after the last transition.
CREATE TABLE IF NOT EXISTS pending_link_flows (
    chat_key TEXT PRIMARY KEY, platform TEXT, chat_id INTEGER,
    dkp TEXT, draft_id INTEGER, basalam_pid INTEGER,
    stage TEXT, created_at TEXT, expires_at TEXT
);
-- v1.6.0 (Digikala photo in product detail): main-image URL per DKP
-- from the seller Open API GET /products/seller (`image_src`,
-- dkstatics-public). Separate from digikala_catalog so a catalog
-- reseed (DELETE + reinsert) never wipes known image URLs. The
-- public product page/API are unreachable from this VM (verified
-- 2026-12-18: api.digikala.com 404/403, page is a JS shell), and
-- /products/seller covers every catalog status except 18 old
-- approved catalog-join rows — those honestly show no photo.
CREATE TABLE IF NOT EXISTS digikala_image_urls (
    dkp TEXT PRIMARY KEY, image_url TEXT, fetched_at TEXT
);
-- v1.14.0/v1.14.1 (match suggestions inside each product; NO
-- separate «مبهم‌ها» section): Basalam catalog snapshot seeded
-- from basalam_catalog.json — javaheri_masih ONLY (seller
-- 2026-12-20: «در باسلام فقط باید در جواهری مسیح بگردی») — and
-- precomputed top candidates per unmatched Digikala product
-- (recomputed every 15-minute refresh; taps only read).
-- Suggestions only — a match is registered solely through the
-- existing manual-match confirmation flow.
CREATE TABLE IF NOT EXISTS basalam_catalog (
    pid INTEGER PRIMARY KEY, title TEXT,
    price_toman INTEGER NOT NULL DEFAULT 0,
    original_price_toman INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0, photo_url TEXT,
    vendor TEXT NOT NULL DEFAULT 'javaheri_masih'
);
CREATE TABLE IF NOT EXISTS match_candidates (
    product_key TEXT NOT NULL, basalam_pid INTEGER NOT NULL,
    score REAL NOT NULL DEFAULT 0, rank INTEGER NOT NULL DEFAULT 1,
    probability REAL NOT NULL DEFAULT 0, reason_text TEXT,
    computed_at TEXT, PRIMARY KEY (product_key, basalam_pid)
);
CREATE INDEX IF NOT EXISTS idx_match_candidates_product
    ON match_candidates(product_key, rank);
CREATE TABLE IF NOT EXISTS packages_cache (
    package_id TEXT PRIMARY KEY, package_number TEXT, status TEXT, status_title TEXT,
    delivery_type TEXT, warehouse TEXT, created_at TEXT, is_shippable_by_dk INTEGER,
    updated_at TEXT
);
-- v1.19.0 shipment model (محموله): canonical materialization.
CREATE TABLE IF NOT EXISTS shipments(
    shipment_id TEXT PRIMARY KEY, shipment_type TEXT NOT NULL,
    external_number TEXT, status_key TEXT, status_title TEXT,
    warehouse_title TEXT, delivery_type TEXT, order_id TEXT,
    created_at TEXT, delivered_at TEXT, received_at TEXT,
    shipped_at TEXT, tracking_code TEXT, serials_json TEXT,
    source TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_shipments_type_status
    ON shipments(shipment_type, status_key);
CREATE INDEX IF NOT EXISTS idx_shipments_order ON shipments(order_id);
CREATE TABLE IF NOT EXISTS shipment_items(
    id INTEGER PRIMARY KEY, shipment_id TEXT NOT NULL,
    order_id TEXT, order_item_id TEXT, variant_id TEXT, dkp TEXT,
    product_title TEXT, quantity INTEGER NOT NULL DEFAULT 0,
    allocated_quantity INTEGER NOT NULL DEFAULT 0,
    allocation_method TEXT NOT NULL,
    confidence TEXT NOT NULL DEFAULT 'derived',
    ambiguous INTEGER NOT NULL DEFAULT 0,
    serials_json TEXT, source TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_shipment_items_shipment
    ON shipment_items(shipment_id);
CREATE INDEX IF NOT EXISTS idx_shipment_items_order
    ON shipment_items(order_id);
CREATE TABLE IF NOT EXISTS shipments_cache (
    shipment_id TEXT PRIMARY KEY, kind TEXT, status TEXT, raw TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS promotions_cache (
    promotion_id TEXT PRIMARY KEY, title TEXT, status TEXT, raw TEXT, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS search_ads_cache (
    campaign TEXT PRIMARY KEY, impressions INTEGER NOT NULL DEFAULT 0,
    clicks INTEGER NOT NULL DEFAULT 0, spend INTEGER NOT NULL DEFAULT 0, updated_at TEXT
);
CREATE TABLE IF NOT EXISTS seller_performance (
    perf_id INTEGER PRIMARY KEY CHECK(perf_id = 1), level TEXT, score INTEGER,
    next_level TEXT, points_to_next INTEGER, raw TEXT, updated_at TEXT
);
-- v1.7.0 (daily status report): every catalog-sync status change /
-- first-seen product, timestamped (Tehran ISO), for the 09:00
-- report. old_status NULL = newly registered (first seen in sync).
CREATE TABLE IF NOT EXISTS product_status_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT, dkp TEXT NOT NULL,
    old_status TEXT, new_status TEXT NOT NULL, changed_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_product_status_events_time
    ON product_status_events(changed_at);
-- v1.7.0: per-status counts snapshot taken at each daily report
-- (and seeded once at first startup as the baseline).
CREATE TABLE IF NOT EXISTS product_status_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT, taken_at TEXT NOT NULL,
    counts_json TEXT NOT NULL
);
-- v1.8.0 (stock-confirmation queue): approved Digikala products with
-- no variant yet, waiting for the stock user to confirm stock/price
-- one by one before the variant is created. status: pending /
-- confirmed / no_stock / done (variant created by Muse pipeline) /
-- blocked. decision_seq is a monotonic decision order for the
-- sangstone-stock-decision-sync hook. queue_order drives the
-- one-by-one order («⏭ بعدی» moves a row to the end).
CREATE TABLE IF NOT EXISTS stock_confirmations (
    id INTEGER PRIMARY KEY AUTOINCREMENT, dkp TEXT NOT NULL UNIQUE,
    title TEXT, basalam_pid INTEGER, basalam_title TEXT,
    proposed_price_rial INTEGER NOT NULL DEFAULT 0,
    basalam_primary_toman INTEGER,
    status TEXT NOT NULL DEFAULT 'pending',
    confirmed_stock INTEGER, confirmed_price_rial INTEGER,
    decided_by_platform TEXT, decided_by_chat_id INTEGER,
    decided_at TEXT, decision_seq INTEGER,
    source TEXT, block_reason TEXT, variant_id TEXT, result_at TEXT,
    queue_order REAL NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_stock_confirmations_status
    ON stock_confirmations(status, queue_order, id);
CREATE INDEX IF NOT EXISTS idx_stock_confirmations_decision
    ON stock_confirmations(decision_seq);
-- v1.8.0: the stock user's in-progress card (selected stock/price,
-- price-edit mode), persisted so a restart mid-flow resumes the
-- same product with the same numbers (like pending_link_flows).
CREATE TABLE IF NOT EXISTS stock_flow_state (
    chat_key TEXT PRIMARY KEY, platform TEXT, chat_id INTEGER,
    dkp TEXT, selected_stock INTEGER NOT NULL DEFAULT 10,
    selected_price_rial INTEGER, mode TEXT NOT NULL DEFAULT 'card',
    updated_at TEXT
);
"""


# Columns added to orders after the first release; init_db migrates
# existing databases so old rows keep working.
ORDERS_EXTRA_COLUMNS = [
    ("order_item_id", "TEXT"), ("product_variant_id", "TEXT"),
    ("quantity", "INTEGER NOT NULL DEFAULT 1"), ("unit_price", "INTEGER NOT NULL DEFAULT 0"),
    ("created_at", "TEXT"), ("shipping_type", "TEXT"),
    ("source", "TEXT NOT NULL DEFAULT 'digikala'"), ("customer_name", "TEXT"),
    ("notes", "TEXT"), ("updated_at", "TEXT NOT NULL DEFAULT (datetime('now'))"),
    # v1.2.2 (order images): raw Digikala image URL from the order
    # payload (`product_image_url` on /orders, `image_src` on
    # /orders/history). Empty when the API did not provide one.
    ("image_url", "TEXT"),
    # v1.4.2 (order items): how many Digikala items this order row
    # aggregates; filter chips count items like the panel does.
    ("item_count", "INTEGER NOT NULL DEFAULT 1"),
]


async def init_db(path: str) -> None:
    async with connect(path) as db:
        # v1.1.3 (performance): WAL lets refresh writes proceed without
        # blocking handler reads (measured reader p95 5.29 -> 4.33 ms
        # during writes); busy_timeout avoids SQLITE_BUSY on contention.
        # WAL is stored in the DB header, so setting it once persists.
        await db.execute("PRAGMA journal_mode=WAL")
        await db.execute("PRAGMA synchronous=NORMAL")
        await db.executescript(SCHEMA)
        async with db.execute("PRAGMA table_info(orders)") as cur:
            have = {row[1] for row in await cur.fetchall()}
        for name, ddl in ORDERS_EXTRA_COLUMNS:
            if name not in have:
                await db.execute(f"ALTER TABLE orders ADD COLUMN {name} {ddl}")
        # v1.2.2 (order images): variant fallback image from /variants
        # (`image_src`) lives on products_cache; migrate old DBs that
        # were created before this column existed.
        async with db.execute("PRAGMA table_info(products_cache)") as cur:
            _have_pc = {row[1] for row in await cur.fetchall()}
        if "image_url" not in _have_pc:
            await db.execute("ALTER TABLE products_cache ADD COLUMN image_url TEXT")
        # v1.3.0: numeric Digikala product id (DKP without the prefix)
        # from /variants `product_id`; the bridge to basalam_map.
        if "dkp" not in _have_pc:
            await db.execute("ALTER TABLE products_cache ADD COLUMN dkp TEXT")
        # v1.5.0: /variants `active` flag for the low-stock alert
        # (inactive variants never alert).
        if "active" not in _have_pc:
            await db.execute(
                "ALTER TABLE products_cache ADD COLUMN active"
                " INTEGER NOT NULL DEFAULT 1")
        # v1.6.3: catalog rows verified absent from the seller panel
        # (ghost records + sync-detected removals) are hidden from
        # the Products UI entirely — user 2026-12-18 23:24: «اگه تو
        # پنل نیست اصلا نباید نمایش داده بشه».
        async with db.execute("PRAGMA table_info(digikala_catalog)") as cur:
            _have_cat = {row[1] for row in await cur.fetchall()}
        if _have_cat and "not_in_panel" not in _have_cat:
            await db.execute(
                "ALTER TABLE digikala_catalog ADD COLUMN not_in_panel"
                " INTEGER NOT NULL DEFAULT 0")
        # UNIQUE dedup key for notifications_log (v1.1.3): closes the
        # SELECT-then-INSERT race that could double-send a reminder.
        # Guarded: if an old DB somehow holds duplicates, log and carry
        # on instead of failing startup (the SELECT check still dedups).
        try:
            await db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS idx_notifications_dedup"
                " ON notifications_log(kind, text)")
        except Exception as exc:
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "dedup unique index not created (old duplicates?): %s", exc)
        # v1.9.1: auto-decision columns on stock_confirmations.
        async with db.execute("PRAGMA table_info(stock_confirmations)") as cur:
            _have_sc = {row[1] for row in await cur.fetchall()}
        # v1.9.7: result_at = when variant creation/blocking was
        # recorded, for the daily digest window.
        for _col in ("source", "block_reason", "variant_id", "result_at"):
            if _have_sc and _col not in _have_sc:
                await db.execute(
                    f"ALTER TABLE stock_confirmations ADD COLUMN {_col} TEXT")
        # v1.9.4: purchase_price_rial (Rial, 70% Basalam undiscounted)
        # on order_items (PDF snapshot) + products_cache (canonical
        # per-variant). Idempotent add-if-missing.
        for _tbl in ("order_items", "products_cache"):
            async with db.execute(f"PRAGMA table_info({_tbl})") as cur:
                _have_tbl = {row[1] for row in await cur.fetchall()}
            if _have_tbl and "purchase_price_rial" not in _have_tbl:
                await db.execute(
                    f"ALTER TABLE {_tbl} ADD COLUMN purchase_price_rial INTEGER")
            # v1.21.0: label سایز/رنگ per variant/item.
            if _have_tbl and "variant_attribute" not in _have_tbl:
                await db.execute(
                    f"ALTER TABLE {_tbl} ADD COLUMN variant_attribute TEXT")
        # v1.13.0: buyer-question DKP + date for the readable detail
        # screen (link + Shamsi date); NULL when the API omits them.
        async with db.execute("PRAGMA table_info(buyer_questions)") as cur:
            _have_bq = {row[1] for row in await cur.fetchall()}
        for _col in ("dkp", "created_at"):
            if _have_bq and _col not in _have_bq:
                await db.execute(
                    f"ALTER TABLE buyer_questions ADD COLUMN {_col} TEXT")
        # v1.14.1: javaheri_masih vendor tag + recorded probability.
        async with db.execute("PRAGMA table_info(basalam_catalog)") as cur:
            _have_bc = {row[1] for row in await cur.fetchall()}
        if _have_bc and "vendor" not in _have_bc:
            await db.execute(
                "ALTER TABLE basalam_catalog ADD COLUMN vendor TEXT"
                " NOT NULL DEFAULT 'javaheri_masih'")
        async with db.execute("PRAGMA table_info(match_candidates)") as cur:
            _have_mc = {row[1] for row in await cur.fetchall()}
        if _have_mc and "probability" not in _have_mc:
            await db.execute(
                "ALTER TABLE match_candidates ADD COLUMN probability"
                " REAL NOT NULL DEFAULT 0")
        if _have_mc and "reason_text" not in _have_mc:
            await db.execute(
                "ALTER TABLE match_candidates ADD COLUMN reason_text TEXT")
        await db.commit()
    # v1.3.0: seed/refresh the DKP -> Basalam mapping from the shipped
    # seed file. Idempotent; reseeds only when the file hash changes.
    await seed_basalam_map(path)
    # v1.4.0: seed the full catalog, then re-apply manual matches
    # over BOTH seeds (a basalam_map reseed would otherwise wipe a
    # match made in the bot before it reached the repo overlay).
    await seed_digikala_catalog(path)
    await apply_manual_matches(path)
    await reconcile_catalog_map(path)
    # v1.14.0: Basalam catalog snapshot for match suggestions
    # (hash-idempotent; candidates recompute in the refresh round).
    # Seed FIRST, canonical after (review P1: seed after canonical
    # overwrote fresh canonical Basalam prices on restart).
    from match_suggest import seed_basalam_catalog
    await seed_basalam_catalog(path)
    # v1.15.2: canonical materialization at startup too — the bot
    # must show canonical matches from the first screen, not only
    # after a successful panel catalog sync round.
    try:
        from canonical_sync import sync_canonical_to_bot
        sync_canonical_to_bot(path)
        await apply_manual_matches(path)
    except Exception as _sync_exc:
        # v1.25.2 audit: never swallow a startup sync failure — the
        # bot would serve a stale materialization with no trace.
        import logging as _logging
        _logging.getLogger(__name__).exception(
            "startup canonical sync failed: %s", _sync_exc)
        try:
            from eventlog import log_event as _le_sync
            _le_sync("sync", "canonical", level="error",
                     outcome="error",
                     detail={"phase": "startup",
                             "error": type(_sync_exc).__name__},
                     bot_db=path)
        except Exception:
            pass  # journal line above is the fallback record
    # v1.6.3: verified not-in-panel rows are hidden from the UI
    # from the first screen, before the first catalog sync runs.
    await flag_ghost_products_hidden(path)
    # v1.7.0: seed the daily-report baseline snapshot once, so the
    # first 09:00 report after deploy has real deltas.
    await seed_status_snapshot_baseline(path)


async def upsert_order(path: str, order: dict) -> tuple[bool, str | None]:
    """Insert or update one order. Returns (is_new, previous_status)."""
    oid = str(order["order_id"])
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT status FROM orders WHERE order_id=?", (oid,)) as cur:
            row = await cur.fetchone()
        prev = row["status"] if row else None
        await db.execute(
            "INSERT INTO orders(order_id, order_item_id, product_variant_id, product_title,"
            " quantity, unit_price, amount, ship_deadline, created_at, status, shipping_type,"
            " source, customer_name, notes, image_url, item_count, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))"
            " ON CONFLICT(order_id) DO UPDATE SET"
            " order_item_id=COALESCE(excluded.order_item_id, orders.order_item_id),"
            " product_variant_id=COALESCE(excluded.product_variant_id, orders.product_variant_id),"
            " product_title=COALESCE(excluded.product_title, orders.product_title),"
            " quantity=excluded.quantity, unit_price=excluded.unit_price,"
            " amount=excluded.amount, ship_deadline=COALESCE(excluded.ship_deadline, orders.ship_deadline),"
            " created_at=COALESCE(excluded.created_at, orders.created_at),"
            " status=excluded.status, shipping_type=COALESCE(excluded.shipping_type, orders.shipping_type),"
            " image_url=COALESCE(NULLIF(excluded.image_url, ''), orders.image_url),"
            " item_count=excluded.item_count,"
            " source=excluded.source, updated_at=datetime('now')",
            (oid, order.get("order_item_id"), order.get("product_variant_id"),
             order.get("product_title"), int(order.get("quantity") or 1),
             int(order.get("unit_price") or order.get("selling_price") or 0),
             int(order.get("amount") or order.get("total_price") or 0),
             order.get("ship_deadline") or order.get("commitment_date"),
             order.get("order_created_at") or order.get("created_at"),
             order.get("status"), order.get("shipping_type"),
             order.get("source", "digikala"), order.get("customer_name"), order.get("notes"),
             order.get("image_url") or "",
             max(1, int(order.get("item_count") or 1))),
        )
        await db.commit()
        return (row is None, prev)


# v1.16.0 audit: purchase price reads the canonical Basalam
# catalog original price first (basalam_catalog, materialized
# from canonical.db); the live-fetch basalam_cache is only a
# fallback — its stale rows priced 3 variants wrong vs canonical.
_PURCHASE_SQL = (
    "CAST(round(COALESCE(NULLIF(bcat.original_price_toman,0),"
    " bc.primary_price_toman) * 7 / 100.0) * 100 AS INTEGER)")


async def update_purchase_prices(path: str) -> dict:
    """v1.9.4: (re)compute purchase_price_rial everywhere from the
    Basalam cache: 70% of undiscounted primary_price. Cached
    primary_price_toman is Rial/10, so Rial purchase =
    toman * 10 * 0.7 = toman * 7, rounded to nearest 100 Rial
    (reports.purchase_price_rial is the same formula in Python).
    Variant -> dkp (products_cache) -> basalam_map -> basalam_cache.
    Unmapped/unknown stays NULL. Called every refresh round after
    the Basalam prefetch and before PDF generation."""
    async with connect(path) as db:
        cur = await db.execute(
            "UPDATE products_cache SET purchase_price_rial = ("
            f" SELECT {_PURCHASE_SQL} FROM basalam_map bm"
            " LEFT JOIN basalam_catalog bcat"
            "   ON bcat.pid = bm.basalam_pid"
            " LEFT JOIN basalam_cache bc"
            "   ON bc.basalam_pid = bm.basalam_pid"
            " WHERE bm.dkp = products_cache.dkp"
            " AND COALESCE(NULLIF(bcat.original_price_toman,0),"
            "  bc.primary_price_toman) > 0)"
            " WHERE dkp IS NOT NULL AND dkp <> ''")
        variants = cur.rowcount
        cur = await db.execute(
            "UPDATE order_items SET purchase_price_rial = ("
            " SELECT pc.purchase_price_rial FROM products_cache pc"
            " WHERE pc.product_id = order_items.product_variant_id)"
            " WHERE product_variant_id IS NOT NULL"
            " AND product_variant_id <> ''")
        items = cur.rowcount
        await db.commit()
    return {"variants": variants, "items": items}


async def replace_order_items(path: str, order_id: str, items: list[dict]) -> None:
    """v1.4.2: store the individual Digikala items of one order
    (replace-all per refresh round — items can be canceled/removed
    between rounds, and history items carry no stable item id)."""
    async with connect(path) as db:
        await db.execute("DELETE FROM order_items WHERE order_id=?", (str(order_id),))
        await db.executemany(
            "INSERT INTO order_items(order_id, order_item_id, product_variant_id,"
            " product_title, quantity, unit_price, amount, status, image_url,"
            " variant_attribute)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            [(str(order_id), it.get("order_item_id") or "",
              it.get("product_variant_id") or "", it.get("product_title") or "",
              int(it.get("quantity") or 1),
              int(it.get("unit_price") or it.get("selling_price") or 0),
              int(it.get("amount") or it.get("total_price") or 0),
              it.get("status") or it.get("order_status") or "",
              it.get("image_url") or "",
              it.get("variant_attribute") or "") for it in items],
        )
        # v1.9.4: refill purchase_price_rial snapshot from the
        # canonical per-variant value (replace-all must not lose it).
        await db.execute(
            "UPDATE order_items SET purchase_price_rial = ("
            " SELECT pc.purchase_price_rial FROM products_cache pc"
            " WHERE pc.product_id = order_items.product_variant_id)"
            " WHERE order_id=?", (str(order_id),))
        await db.execute(
            "UPDATE order_items SET variant_attribute = ("
            " SELECT pc.variant_attribute FROM products_cache pc"
            " WHERE pc.product_id = order_items.product_variant_id)"
            " WHERE order_id=? AND (variant_attribute IS NULL"
            " OR variant_attribute='')", (str(order_id),))
        await db.commit()


async def list_order_items(path: str, order_id: str) -> list[dict]:
    """Order items with each item's Digikala DKP (v1.5.1) joined
    from products_cache by variant id — the detail view links every
    item to its Digikala product page. Unknown variant → dkp None,
    and the caller omits the link (never guessed)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_procurement_table(db)
        async with db.execute(
                "SELECT oi.*, pc.dkp AS dkp,"
                " COALESCE(NULLIF(oi.variant_attribute,''),"
                " pc.variant_attribute) AS variant_attribute,"
                " p.procured_at AS procured_at,"
                " p.procured_by_name AS procured_by_name,"
                " p.procured_by_platform AS procured_by_platform,"
                " p.procured_by_chat_id AS procured_by_chat_id"
                " FROM order_items oi"
                " LEFT JOIN products_cache pc"
                "   ON pc.product_id = oi.product_variant_id"
                " LEFT JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                " WHERE oi.order_id=? ORDER BY oi.id",
                (str(order_id),)) as cur:
            return [dict(r) for r in await cur.fetchall()]


# -- v1.11.0 per-item procurement marking ---------------------------
# SQL expression for an order_items row's stable procurement key
# (alias oi). Must match procurement_item_key() exactly.
_ITEM_KEY_SQL = (
    "(CASE WHEN oi.order_item_id IS NOT NULL AND oi.order_item_id <> ''"
    " THEN 'i:' || oi.order_item_id"
    " WHEN oi.product_variant_id IS NOT NULL"
    "  AND oi.product_variant_id <> ''"
    " THEN 'v:' || oi.product_variant_id"
    " ELSE 't:' || COALESCE(oi.product_title, '') END)")


def procurement_item_key(item: dict) -> str:
    """Stable identity of one order item across refresh rounds."""
    if item.get("order_item_id"):
        return f"i:{item['order_item_id']}"
    if item.get("product_variant_id"):
        return f"v:{item['product_variant_id']}"
    return f"t:{item.get('product_title') or ''}"


async def _ensure_procurement_table(db) -> None:
    await db.execute(
        "CREATE TABLE IF NOT EXISTS order_item_procurement ("
        " order_id TEXT NOT NULL, item_key TEXT NOT NULL,"
        " order_item_id TEXT, product_variant_id TEXT,"
        " product_title TEXT, procured_at TEXT,"
        " procured_by_platform TEXT, procured_by_chat_id INTEGER,"
        " procured_by_name TEXT, updated_at TEXT,"
        " PRIMARY KEY(order_id, item_key))")


async def set_item_procurement(path: str, order_id: str, item: dict,
                               procured: bool, platform: str | None,
                               chat_id: int | None,
                               name: str | None) -> bool:
    """Mark/unmark ONE item procured (v1.11.0). Tehran timestamp +
    who marked it; unmark clears procured_at (row kept)."""
    now = tehran_now_str()
    async with connect(path) as db:
        await _ensure_procurement_table(db)
        await db.execute(
            "INSERT INTO order_item_procurement(order_id, item_key,"
            " order_item_id, product_variant_id, product_title,"
            " procured_at, procured_by_platform, procured_by_chat_id,"
            " procured_by_name, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(order_id, item_key) DO UPDATE SET"
            " order_item_id=excluded.order_item_id,"
            " product_variant_id=excluded.product_variant_id,"
            " product_title=excluded.product_title,"
            " procured_at=excluded.procured_at,"
            " procured_by_platform=excluded.procured_by_platform,"
            " procured_by_chat_id=excluded.procured_by_chat_id,"
            " procured_by_name=excluded.procured_by_name,"
            " updated_at=excluded.updated_at",
            (str(order_id), procurement_item_key(item),
             item.get("order_item_id") or "",
             item.get("product_variant_id") or "",
             item.get("product_title") or "",
             now if procured else None,
             platform, chat_id, name, now))
        await db.commit()
    return procured


async def set_order_procurement(path: str, order_id: str,
                                procured: bool, platform: str | None,
                                chat_id: int | None,
                                name: str | None) -> int:
    """Mark/unmark EVERY current item of an order in one tap
    («✅ کل سفارش تأمین شد»). Returns items affected. Falls back
    to the aggregate order row when no order_items exist yet."""
    items = await list_order_items(path, order_id)
    if not items:
        order = await get_order(path, order_id)
        if not order:
            return 0
        items = [{"order_item_id": order.get("order_item_id"),
                  "product_variant_id": order.get("product_variant_id"),
                  "product_title": order.get("product_title")}]
    for item in items:
        await set_item_procurement(path, order_id, item, procured,
                                   platform, chat_id, name)
    return len(items)


async def auto_mark_delivered_procurement(path: str) -> dict:
    """v1.20.1 (seller 2026-12-22): an order that is processed
    (پردازش‌شده) or warehouse-delivered (تحویل انبار شده) was by
    definition supplied — mark every such item تأمین‌شده. Backfills
    orders from before the shipment feature and auto-marks future
    transitions on every refresh. An existing manual supplied mark
    for the same order+variant under an older item key keeps its
    actor/date (copied to the current key, never overwritten);
    genuinely new marks are attributed to the system. Cancelled /
    returned orders are never touched. Idempotent."""
    now = tehran_now_str()
    converted = preserved = system = 0
    orders: set[str] = set()
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_procurement_table(db)
        async with db.execute(
                "SELECT oi.order_id, oi.order_item_id,"
                " oi.product_variant_id, oi.product_title,"
                f" {_ITEM_KEY_SQL} AS item_key"
                " FROM order_items oi JOIN orders o"
                "   ON o.order_id = oi.order_id"
                " LEFT JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                " WHERE o.source='digikala'"
                " AND o.status IN ('processed','warehouse_received')"
                " AND p.procured_at IS NULL"
                " ORDER BY oi.order_id, oi.id") as cur:
            todo = [dict(r) for r in await cur.fetchall()]
        for it in todo:
            manual = None
            if it.get("product_variant_id"):
                async with db.execute(
                        "SELECT procured_at, procured_by_platform,"
                        " procured_by_chat_id, procured_by_name"
                        " FROM order_item_procurement"
                        " WHERE order_id=? AND product_variant_id=?"
                        " AND procured_at IS NOT NULL"
                        " ORDER BY procured_at LIMIT 1",
                        (it["order_id"],
                         it["product_variant_id"])) as cur:
                    row = await cur.fetchone()
                    manual = dict(row) if row else None
            if manual:
                procured_at = manual["procured_at"]
                platform = manual["procured_by_platform"]
                chat_id = manual["procured_by_chat_id"]
                name = manual["procured_by_name"]
                preserved += 1
            else:
                procured_at = now
                platform = "system"
                chat_id = None
                name = "خودکار (تحویل‌شده)"
                system += 1
            await db.execute(
                "INSERT INTO order_item_procurement(order_id, item_key,"
                " order_item_id, product_variant_id, product_title,"
                " procured_at, procured_by_platform,"
                " procured_by_chat_id, procured_by_name, updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(order_id, item_key) DO UPDATE SET"
                " order_item_id=excluded.order_item_id,"
                " product_variant_id=excluded.product_variant_id,"
                " product_title=excluded.product_title,"
                " procured_at=excluded.procured_at,"
                " procured_by_platform=excluded.procured_by_platform,"
                " procured_by_chat_id=excluded.procured_by_chat_id,"
                " procured_by_name=excluded.procured_by_name,"
                " updated_at=excluded.updated_at"
                " WHERE order_item_procurement.procured_at IS NULL",
                (it["order_id"], it["item_key"],
                 it.get("order_item_id") or "",
                 it.get("product_variant_id") or "",
                 it.get("product_title") or "",
                 procured_at, platform, chat_id, name, now))
            converted += 1
            orders.add(str(it["order_id"]))
        await db.commit()
    if converted:
        try:
            from eventlog import log_event
            log_event("order", "supply_marked", actor="system",
                      outcome="auto_delivered",
                      detail={"count": converted,
                              "source": "processed/warehouse_received"},
                      bot_db=path)
        except Exception as _le_exc:
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "supply_marked event log failed: %s", _le_exc)
    return {"converted": converted, "preserved_manual": preserved,
            "system": system, "orders": len(orders)}


async def procurement_digest(path: str, since_tehran: str,
                             open_statuses: tuple[str, ...]) -> dict:
    """Daily-digest procurement numbers: items marked procured in
    the window + currently-unprocured items/orders among open
    orders (the pending procurement round)."""
    async with connect(path) as db:
        await _ensure_procurement_table(db)
        async with db.execute(
                "SELECT COUNT(*) FROM order_item_procurement"
                " WHERE procured_at IS NOT NULL AND procured_at >= ?",
                (since_tehran,)) as cur:
            marked = int((await cur.fetchone())[0] or 0)
        ph = ",".join("?" * len(open_statuses))
        async with db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT oi.order_id)"
                " FROM order_items oi JOIN orders o"
                "   ON o.order_id = oi.order_id"
                " LEFT JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                f" WHERE o.source='digikala' AND o.status IN ({ph})"
                " AND p.procured_at IS NULL",
                tuple(open_statuses)) as cur:
            row = await cur.fetchone()
    return {"marked_24h": marked,
            "unprocured_items": int(row[0] or 0),
            "unprocured_orders": int(row[1] or 0)}


async def list_order_item_images(path: str) -> list[dict]:
    """v1.4.3: (variant, image_url) for EVERY item of every order —
    the background image pass downloads one photo per distinct item
    variant, not only the aggregate order row's first variant."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT DISTINCT product_variant_id, image_url FROM order_items"
                " WHERE product_variant_id IS NOT NULL AND product_variant_id != ''") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_order(path: str, order_id: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE order_id=?", (str(order_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_orders(path: str, limit: int = 50, offset: int = 0, source: str | None = None,
                    statuses: tuple[str, ...] | None = None,
                    unprocured_only: bool = False,
                    procured_only: bool = False) -> list[dict]:
    """List orders, SQL-side pagination, NEWEST first (v1.11.0 user
    order: «سفارش‌ها رو به صورت جدیدترین به قدیم‌ترین باشه. الان
    برعکسه» — the old «برای ارسال» deadline-ascending sort put the
    oldest first). Every row also carries procurement progress
    (proc_total / proc_done item counts, v1.11.0); an order with no
    order_items rows yet falls back to item_count, all unprocured.
    unprocured_only keeps orders with at least one unprocured item
    (the «⏳ تأمین‌نشده‌ها» filter); procured_only keeps orders
    with at least one procured item («✅ تأمین‌شده‌ها», v1.13.1)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_procurement_table(db)
        where = []
        args: list = []
        if source:
            where.append("orders.source=?")
            args.append(source)
        if statuses:
            where.append(f"orders.status IN ({','.join('?' * len(statuses))})")
            args.extend(statuses)
        if unprocured_only:
            where.append(
                "(NOT EXISTS (SELECT 1 FROM order_items oi"
                " WHERE oi.order_id = orders.order_id)"
                " OR EXISTS (SELECT 1 FROM order_items oi"
                "  LEFT JOIN order_item_procurement p"
                "    ON p.order_id = oi.order_id"
                f"   AND p.item_key = {_ITEM_KEY_SQL}"
                "  WHERE oi.order_id = orders.order_id"
                "  AND p.procured_at IS NULL))")
        if procured_only:
            where.append(
                "EXISTS (SELECT 1 FROM order_items oi"
                " JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                " WHERE oi.order_id = orders.order_id"
                " AND p.procured_at IS NOT NULL)")
        where_sql = ("WHERE " + " AND ".join(where)) if where else ""
        sql = (
            "SELECT orders.*, "
            "(SELECT COUNT(*) FROM order_items oi"
            " WHERE oi.order_id = orders.order_id) AS proc_total, "
            "(SELECT COUNT(*) FROM order_items oi"
            " JOIN order_item_procurement p"
            "   ON p.order_id = oi.order_id"
            f"  AND p.item_key = {_ITEM_KEY_SQL}"
            " WHERE oi.order_id = orders.order_id"
            " AND p.procured_at IS NOT NULL) AS proc_done "
            f"FROM orders {where_sql} "
            "ORDER BY orders.created_at DESC, orders.order_id DESC "
            "LIMIT ? OFFSET ?")
        args.extend([limit, offset])
        async with db.execute(sql, tuple(args)) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    for r in rows:
        if not r.get("proc_total"):
            r["proc_total"] = int(r.get("item_count") or 1)
            r["proc_done"] = 0
    return rows


async def unprocured_items_by_order(
        path: str, order_ids: list[str]) -> dict[str, list[dict]]:
    """v1.16.0: unprocured items of the given orders, grouped by
    order_id, for the «⏳ تأمین‌نشده‌ها» list (seller 2026-12-20:
    «می‌خوام در (خانه › سفارش‌ها › تأمین‌نشده‌ها)، نام محصول و
    قیمت خرید هم اضافه بشه»). Each item carries its full title,
    quantity and purchase_price_rial snapshot (Rial, 70% Basalam
    undiscounted; NULL when unmatched — never guessed). Orders
    without order_items rows fall back to the order row's own
    title/quantity with purchase price from products_cache by
    variant, mirroring list_orders' all-unprocured fallback."""
    ids = [str(o) for o in order_ids if str(o)]
    if not ids:
        return {}
    ph = ",".join("?" * len(ids))
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await _ensure_procurement_table(db)
        async with db.execute(
                "SELECT oi.order_id, oi.product_title, oi.quantity,"
                " oi.purchase_price_rial"
                " FROM order_items oi"
                " LEFT JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                f" WHERE oi.order_id IN ({ph})"
                " AND p.procured_at IS NULL"
                " ORDER BY oi.order_id, oi.id", ids) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
        missing = [o for o in ids
                   if o not in {r["order_id"] for r in rows}]
        if missing:
            mph = ",".join("?" * len(missing))
            async with db.execute(
                    "SELECT o.order_id, o.product_title, o.quantity,"
                    " pc.purchase_price_rial AS purchase_price_rial"
                    " FROM orders o"
                    " LEFT JOIN products_cache pc"
                    "   ON pc.product_id = o.product_variant_id"
                    f" WHERE o.order_id IN ({mph})"
                    " AND NOT EXISTS (SELECT 1 FROM order_items oi"
                    "  WHERE oi.order_id = o.order_id)", missing) as cur:
                rows += [dict(r) for r in await cur.fetchall()]
    out: dict[str, list[dict]] = {}
    for r in rows:
        out.setdefault(str(r["order_id"]), []).append(r)
    return out


async def count_orders(path: str, source: str | None = None) -> int:
    async with connect(path) as db:
        if source:
            async with db.execute("SELECT COUNT(*) FROM orders WHERE source=?", (source,)) as cur:
                row = await cur.fetchone()
        else:
            async with db.execute("SELECT COUNT(*) FROM orders") as cur:
                row = await cur.fetchone()
        return int(row[0] or 0)


async def orders_summary(path: str, source: str = "digikala") -> dict:
    """v1.1.3: one SQL aggregate for the orders page header (total +
    open count) — the old code counted from a 1000-row Python list.
    v1.2.0: the same single aggregate also returns the per-filter
    group counts, so the filter chips never need one query per chip
    (500 ms KPI).
    v1.4.2: Digikala counts ITEMS (10 open items in 4 orders, live
    2026-12-18), so `groups`/`open`/`total_items` count items via
    orders.item_count, while `total`/`group_orders`/`open_orders`
    count orders (pagination and the «از N سفارش» line)."""
    _ship = "status IN ('awaiting_shipment','awaited_drop_off','delayed_drop_off')"
    _proc = ("status IN ('pending','processing','processed','edited',"
             "'warehouse_received')")
    _cancel = "status IN ('canceled','rejected')"
    _return = "status = 'returned'"
    _open = "status NOT IN ('canceled','returned')"
    async with connect(path) as db:
        await _ensure_procurement_table(db)
        async with db.execute(
            "SELECT COUNT(*), COALESCE(SUM(item_count), 0),"
            f" COALESCE(SUM(CASE WHEN {_open} THEN item_count ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_open} THEN 1 ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_ship} THEN item_count ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_ship} THEN 1 ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_proc} THEN item_count ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_proc} THEN 1 ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_cancel} THEN item_count ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_cancel} THEN 1 ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_return} THEN item_count ELSE 0 END), 0),"
            f" COALESCE(SUM(CASE WHEN {_return} THEN 1 ELSE 0 END), 0)"
            " FROM orders WHERE source=?",
            (source,),
        ) as cur:
            row = await cur.fetchone()
            total = int(row[0] or 0)
            total_items = int(row[1] or 0)
            # v1.11.0 «⏳ تأمین‌نشده‌ها»: ship-status orders with at
            # least one unprocured item (items + orders, panel-style).
            async with db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT oi.order_id)"
                " FROM order_items oi JOIN orders o"
                "   ON o.order_id = oi.order_id"
                " LEFT JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                " WHERE o.source=? AND o.status IN"
                "  ('awaiting_shipment','awaited_drop_off',"
                "   'delayed_drop_off')"
                " AND p.procured_at IS NULL", (source,)) as cur2:
                _u = await cur2.fetchone()
            _unproc_items, _unproc_orders = int(_u[0] or 0), int(_u[1] or 0)
            # Ship orders with no item rows yet count fully unprocured.
            async with db.execute(
                "SELECT COALESCE(SUM(item_count),0), COUNT(*) FROM orders"
                " WHERE source=? AND status IN"
                "  ('awaiting_shipment','awaited_drop_off',"
                "   'delayed_drop_off')"
                " AND NOT EXISTS (SELECT 1 FROM order_items oi"
                "  WHERE oi.order_id = orders.order_id)",
                (source,)) as cur3:
                _u2 = await cur3.fetchone()
            _unproc_items += int(_u2[0] or 0)
            _unproc_orders += int(_u2[1] or 0)
            # v1.13.1 «✅ تأمین‌شده‌ها»: procured items in ship-status
            # orders + how many such orders hold at least one.
            async with db.execute(
                "SELECT COUNT(*), COUNT(DISTINCT oi.order_id)"
                " FROM order_items oi JOIN orders o"
                "   ON o.order_id = oi.order_id"
                " JOIN order_item_procurement p"
                "   ON p.order_id = oi.order_id"
                f"  AND p.item_key = {_ITEM_KEY_SQL}"
                " WHERE o.source=? AND o.status IN"
                "  ('awaiting_shipment','awaited_drop_off',"
                "   'delayed_drop_off')"
                " AND p.procured_at IS NOT NULL", (source,)) as cur4:
                _pd = await cur4.fetchone()
            _procdone_items = int(_pd[0] or 0)
            _procdone_orders = int(_pd[1] or 0)
            return {
                "total": total,
                "total_items": total_items,
                "open": int(row[2] or 0),
                "open_orders": int(row[3] or 0),
                "groups": {
                    "all": total_items,
                    "ship": int(row[4] or 0),
                    "proc": int(row[6] or 0),
                    "cancel": int(row[8] or 0),
                    "return": int(row[10] or 0),
                    "unproc": _unproc_items,
                    "procdone": _procdone_items,
                },
                "group_orders": {
                    "all": total,
                    "ship": int(row[5] or 0),
                    "proc": int(row[7] or 0),
                    "cancel": int(row[9] or 0),
                    "return": int(row[11] or 0),
                    "unproc": _unproc_orders,
                    "procdone": _procdone_orders,
                },
            }


async def add_status_history(path: str, order_id: str, old_status: str | None, new_status: str, source: str = "digikala") -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO order_status_history(order_id, old_status, new_status, source) VALUES(?,?,?,?)",
            (str(order_id), old_status, new_status, source),
        )
        await db.commit()


async def list_status_history(path: str, order_id: str, limit: int = 20) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM order_status_history WHERE order_id=? ORDER BY id DESC LIMIT ?",
            (str(order_id), limit),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def insert_manual_order(path: str, user_id: int, order: dict) -> str:
    """Register a LOCAL manual order (never sent to Digikala). Returns its id."""
    import datetime as _dt
    today = _dt.date.today().strftime("%Y%m%d")
    async with connect(path) as db:
        async with db.execute(
            "SELECT COUNT(*) FROM orders WHERE order_id LIKE ?", (f"LOCAL-{today}-%",)
        ) as cur:
            seq = int((await cur.fetchone())[0] or 0) + 1
        oid = f"LOCAL-{today}-{seq:03d}"
        order = {**order, "order_id": oid, "status": "registered_locally", "source": "manual"}
        await db.execute(
            "INSERT INTO orders(order_id, product_title, quantity, unit_price, amount,"
            " ship_deadline, created_at, status, source, customer_name, notes)"
            " VALUES(?,?,?,?,?,?,datetime('now'),?,'manual',?,?)",
            (oid, order.get("product_title"), int(order.get("quantity") or 1),
             int(order.get("unit_price") or 0), int(order.get("amount") or 0),
             order.get("ship_deadline"), "registered_locally",
             order.get("customer_name"), order.get("notes")),
        )
        await db.execute(
            "INSERT INTO order_status_history(order_id, old_status, new_status, source)"
            " VALUES(?,?,?,?)", (oid, None, "registered_locally", "manual"),
        )
        await db.commit()
        return oid


async def upsert_user(path: str, user_id: int, platform: str, username: str | None, first_name: str | None) -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO users(user_id, platform, username, first_name) VALUES(?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET platform=excluded.platform,"
            " username=excluded.username, first_name=excluded.first_name",
            (user_id, platform, username, first_name),
        )
        await db.commit()


async def list_users(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def set_goal(path: str, user_id: int, month: str, target: int) -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO goals(user_id, month, target_amount) VALUES(?,?,?)"
            " ON CONFLICT(user_id, month) DO UPDATE SET target_amount=excluded.target_amount",
            (user_id, month, target),
        )
        await db.commit()


async def get_goal(path: str, user_id: int, month: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM goals WHERE user_id=? AND month=?", (user_id, month)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def queue_price_change(path: str, user_id: int, product_id: str, title: str, old: int, new: int) -> int:
    async with connect(path) as db:
        cur = await db.execute(
            "INSERT INTO price_changes(user_id, product_id, product_title, old_price, new_price)"
            " VALUES(?,?,?,?,?)",
            (user_id, product_id, title, old, new),
        )
        await db.commit()
        return cur.lastrowid


async def set_price_change_status(path: str, change_id: int, status: str) -> None:
    async with connect(path) as db:
        await db.execute(
            "UPDATE price_changes SET status=?, applied_at=datetime('now') WHERE id=?",
            (status, change_id),
        )
        await db.commit()


async def list_price_changes(path: str, limit: int = 20) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM price_changes ORDER BY id DESC LIMIT ?", (limit,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def add_feature_request(path: str, user_id: int, text: str) -> int:
    async with connect(path) as db:
        cur = await db.execute(
            "INSERT INTO feature_requests(user_id, text) VALUES(?,?)", (user_id, text)
        )
        await db.commit()
        return cur.lastrowid


async def monthly_sales_total(path: str, month_prefix: str) -> int:
    """Sum of sales_history.amount for days starting with YYYY-MM."""
    async with connect(path) as db:
        async with db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM sales_history WHERE day LIKE ?",
            (month_prefix + "%",),
        ) as cur:
            row = await cur.fetchone()
            return int(row[0] or 0)


async def daily_sales(path: str, days: int = 30) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT day, SUM(quantity) AS qty, SUM(amount) AS amount FROM sales_history"
            " GROUP BY day ORDER BY day DESC LIMIT ?",
            (days,),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


# -- DB-first cache layer (2026-12-07) ----------------------------------
# Handlers read ONLY from these functions; the background refresh job in
# cache.py is the only writer of live Digikala data into the cache tables.
# Times are stored as Asia/Tehran wall time "YYYY-MM-DD HH:MM".
from datetime import datetime as _dt, timedelta as _td, timezone as _tz

TEHRAN = _tz(_td(hours=3, minutes=30))


def tehran_now_str() -> str:
    return _dt.now(TEHRAN).strftime("%Y-%m-%d %H:%M")


def tehran_hhmm(value: str | None) -> str:
    if not value:
        return ""
    return str(value)[11:16] if len(str(value)) >= 16 else str(value)


async def set_cache_meta(path: str, dataset: str, row_count: int, source: str = "live", note: str = "") -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO cache_meta(dataset, last_updated_at, row_count, source, note)"
            " VALUES(?,?,?,?,?) ON CONFLICT(dataset) DO UPDATE SET"
            " last_updated_at=excluded.last_updated_at, row_count=excluded.row_count,"
            " source=excluded.source, note=excluded.note",
            (dataset, tehran_now_str(), int(row_count), source, note),
        )
        await db.commit()


async def get_cache_meta(path: str, dataset: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cache_meta WHERE dataset=?", (dataset,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_cache_meta(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cache_meta ORDER BY dataset") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def freshness_line(path: str, dataset: str) -> str:
    """Short freshness line for replies, Shamsi, e.g.
    «آخرین به‌روزرسانی: ۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹».

    v1.1.3 (staleness guard, audit finding): no TTL was enforced
    anywhere — a failed refresh used to be served silently for hours.
    If the data is older than 60 minutes, say so plainly."""
    meta = await get_cache_meta(path, dataset)
    if not meta or not meta.get("last_updated_at"):
        return "آخرین به‌روزرسانی: هنوز به‌روز نشده — در حال به‌روزرسانی…"
    line = f"آخرین به‌روزرسانی: {fmt_jalali_dt(meta['last_updated_at'])}"
    try:
        from datetime import datetime as _dt2
        updated = _dt2.strptime(str(meta["last_updated_at"])[:16], "%Y-%m-%d %H:%M").replace(tzinfo=TEHRAN)
        now = _dt2.now(TEHRAN)
        if (now - updated).total_seconds() > 3600:
            line += " ⚠️ داده‌ها قدیمی است"
    except Exception:
        pass
    return line


async def _prune_missing(db, table: str, id_col: str, fresh_ids: list[str]) -> None:
    """v1.1.3: delete cache rows absent from the fresh fetch, so removed
    products / answered questions / ended promotions stop lingering
    forever. Only called on a SUCCESSFUL fetch, and skipped when the
    fresh list is empty (an empty fetch is suspicious for products,
    packages and promotions — callers pass allow_empty=True only for
    questions, where empty legitimately means 'none unanswered')."""
    if not fresh_ids:
        return
    placeholders = ",".join("?" for _ in fresh_ids)
    await db.execute(
        f"DELETE FROM {table} WHERE {id_col} NOT IN ({placeholders})", fresh_ids)


async def get_variant_image_url(path: str, variant_id: str) -> str | None:
    """Fallback product image URL for a variant (from /variants).

    v1.2.2: used when an order row itself carries no image_url.
    Returns None when the variant is unknown or has no image."""
    if not variant_id:
        return None
    async with connect(path) as db:
        async with db.execute(
                "SELECT image_url FROM products_cache WHERE product_id=?",
                (str(variant_id),)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else None


async def upsert_products_cache(path: str, products: list[dict]) -> int:
    async with connect(path) as db:
        for p in products:
            await db.execute(
                "INSERT INTO products_cache(product_id, dkp, title, price, stock, buybox_price,"
                " sales_per_day, cost, commission_rate, image_url, active, updated_at,"
                " variant_attribute)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(product_id) DO UPDATE SET"
                " dkp=COALESCE(NULLIF(excluded.dkp, ''), products_cache.dkp),"
                " title=excluded.title, price=excluded.price,"
                " stock=excluded.stock, buybox_price=excluded.buybox_price,"
                " sales_per_day=excluded.sales_per_day, cost=excluded.cost,"
                " commission_rate=excluded.commission_rate,"
                " image_url=COALESCE(NULLIF(excluded.image_url, ''), products_cache.image_url),"
                " active=excluded.active,"
                " variant_attribute=COALESCE(NULLIF(excluded.variant_attribute,''),"
                " products_cache.variant_attribute),"
                " updated_at=excluded.updated_at",
                (str(p.get("product_id") or p.get("id") or ""),
                 str(p.get("dkp") or ""), p.get("title") or "",
                 int(p.get("price") or 0), int(p.get("stock") or 0),
                 int(p["buybox_price"]) if p.get("buybox_price") else None,
                 float(p.get("sales_per_day") or 0), int(p.get("cost") or 0),
                 float(p.get("commission_rate") or 0.25), p.get("image_url") or "",
                 1 if p.get("active", True) not in (False, 0, "0", "false", "False") else 0,
                 tehran_now_str(), p.get("variant_attribute") or ""),
            )
        await _prune_missing(db, "products_cache", "product_id",
                             [str(p.get("product_id") or p.get("id") or "") for p in products])
        await db.commit()
        return len(products)


async def list_products_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM products_cache ORDER BY title") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def list_price_audit_rows(path: str) -> list[dict]:
    """v1.10.0 price audit input: every ACTIVE variant with its
    Basalam counterpart prices from cache (LEFT JOINs — unmapped
    and mapped-but-uncached rows come back with NULLs and are
    counted, never guessed). Digikala price/purchase are Rial;
    Basalam cache prices are Toman."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT pc.product_id, pc.dkp, pc.title, pc.price,"
                " pc.purchase_price_rial, bm.basalam_pid,"
                " bc.price_toman AS basalam_price_toman,"
                " bc.primary_price_toman AS basalam_primary_toman"
                " FROM products_cache pc"
                " LEFT JOIN basalam_map bm ON bm.dkp = pc.dkp"
                " LEFT JOIN basalam_cache bc"
                "   ON bc.basalam_pid = bm.basalam_pid"
                " WHERE pc.active = 1"
                " ORDER BY pc.title") as cur:
            return [dict(r) for r in await cur.fetchall()]


def load_pricing_ramp(canonical_db: str | None = None) -> dict:
    """v1.15.1: read canonical pricing_ramp (weekly 5% ramp) keyed
    by variant_id as str. Read-only; missing DB/table = {} and the
    price audit computes the same target from cached Basalam
    prices instead. Never writes canonical, never writes a price."""
    import sqlite3
    from pathlib import Path
    if canonical_db:
        src = Path(canonical_db)
    else:
        from canonical_sync import canonical_path
        src = canonical_path()
    if not src.exists():
        return {}
    try:
        from canonical_sync import readonly_uri as _ro_uri
        conn = connect_sync(_ro_uri(src), uri=True, busy_timeout_ms=2000)
        try:
            conn.row_factory = sqlite3.Row
            rows = conn.execute(
                "SELECT variant_id, dkp, basalam_pid,"
                " purchase_price_rial, target_sale_rial, gap_pct,"
                " weeks_remaining, step_pct, status"
                " FROM pricing_ramp"
                " WHERE deleted_at IS NULL AND variant_id IS NOT NULL"
            ).fetchall()
        finally:
            conn.close()
    except Exception:
        return {}
    return {str(r["variant_id"]): dict(r) for r in rows}


async def list_active_mapped_basalam_targets(path: str,
                                             limit: int = 30) -> list[dict]:
    """Distinct Basalam pids of active mapped variants, stalest
    cache first (never-fetched first) — drives the bounded price-
    audit Basalam prefetch in each refresh round (v1.10.0)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT bm.basalam_pid, bc.fetched_at"
                " FROM products_cache pc"
                " JOIN basalam_map bm ON bm.dkp = pc.dkp"
                " LEFT JOIN basalam_cache bc"
                "   ON bc.basalam_pid = bm.basalam_pid"
                " WHERE pc.active = 1"
                " GROUP BY bm.basalam_pid"
                " ORDER BY (bc.fetched_at IS NOT NULL), bc.fetched_at"
                " LIMIT ?", (int(limit),)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def weekly_sales_summary(path: str, end_day: str) -> dict:
    """v1.10.0 Saturday digest section: sales of the 7 days ending
    end_day (YYYY-MM-DD, Tehran) vs the previous 7 days, from
    sales_history daily aggregates. Top sellers only when rows
    carry product titles (current feed is daily totals only)."""
    from datetime import date, timedelta
    end = date.fromisoformat(end_day)
    start = end - timedelta(days=6)
    prev_end = start - timedelta(days=1)
    prev_start = prev_end - timedelta(days=6)
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async def _window(a, b):
            async with db.execute(
                    "SELECT COALESCE(SUM(amount),0) AS amount,"
                    " COALESCE(SUM(quantity),0) AS quantity,"
                    " COUNT(DISTINCT day) AS days FROM sales_history"
                    " WHERE day BETWEEN ? AND ?",
                    (a.isoformat(), b.isoformat())) as cur:
                return dict(await cur.fetchone())
        cur_w = await _window(start, end)
        prev_w = await _window(prev_start, prev_end)
        async with db.execute(
                "SELECT product_title, SUM(quantity) AS quantity,"
                " SUM(amount) AS amount FROM sales_history"
                " WHERE day BETWEEN ? AND ?"
                " AND product_title IS NOT NULL AND product_title <> ''"
                " GROUP BY product_title ORDER BY amount DESC LIMIT 5",
                (start.isoformat(), end.isoformat())) as cur:
            top = [dict(r) for r in await cur.fetchall()]
    return {"start": start.isoformat(), "end": end.isoformat(),
            "amount": int(cur_w["amount"]), "quantity": int(cur_w["quantity"]),
            "days": int(cur_w["days"]),
            "prev_amount": int(prev_w["amount"]),
            "prev_quantity": int(prev_w["quantity"]),
            "prev_days": int(prev_w["days"]), "top": top}


async def get_product_cache(path: str, product_id: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM products_cache WHERE product_id=?", (str(product_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


# -- low-stock alerts (v1.5.0) ---------------------------------------
# Threshold: stock < 3 alerts (2/1/0); exactly 3 does not. Crossing-
# only: an open alert is never re-messaged while the variant stays
# low; stock back at >=3 (or deactivation) resolves it and re-arms.
LOW_STOCK_THRESHOLD = 3


def _variant_is_active(variant: dict) -> bool:
    return variant.get("active", True) not in (False, 0, "0", "false", "False")


async def _basalam_stock_for_dkp(db, dkp: str | None) -> tuple[int | None, int | None]:
    """(basalam_pid, cached Basalam stock) for a DKP, (None, None)
    when unmapped or never fetched."""
    if not dkp:
        return None, None
    async with db.execute(
            "SELECT bm.basalam_pid, bc.stock FROM basalam_map bm"
            " LEFT JOIN basalam_cache bc ON bc.basalam_pid = bm.basalam_pid"
            " WHERE bm.dkp=?", (str(dkp),)) as cur:
        row = await cur.fetchone()
    if not row:
        return None, None
    return int(row[0]), (int(row[1]) if row[1] is not None else None)


async def evaluate_low_stock_alerts(
        path: str, variants: list[dict],
        threshold: int = LOW_STOCK_THRESHOLD) -> dict:
    """Compare one fresh /variants fetch against low_stock_alerts.

    Returns {"new": [...], "resolved": [...], "open_count": int}.
    Each entry carries variant_id/dkp/title/stock/price plus the
    Basalam counterpart pid + cached stock when mapped. Variants
    absent from this fetch are left untouched (a partial fetch must
    not resolve-and-realert); a variant present but inactive
    resolves any open alert and never opens one."""
    new: list[dict] = []
    resolved: list[dict] = []
    now = tehran_now_str()
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM low_stock_alerts") as cur:
            alerts = {r["variant_id"]: dict(r) for r in await cur.fetchall()}
        for v in variants:
            variant_id = str(v.get("product_id") or v.get("id") or "")
            if not variant_id:
                continue
            stock = int(v.get("stock") or 0)
            active = _variant_is_active(v)
            dkp = str(v.get("dkp") or "") or None
            title = v.get("title") or ""
            alert = alerts.get(variant_id)
            is_open = alert is not None and alert.get("resolved_at") is None
            if active and stock < threshold:
                if is_open:
                    # Still low: refresh the recorded stock, no repeat.
                    await db.execute(
                        "UPDATE low_stock_alerts SET stock=?, title=?,"
                        " dkp=COALESCE(?, dkp) WHERE variant_id=?",
                        (stock, title, dkp, variant_id))
                else:
                    await db.execute(
                        "INSERT INTO low_stock_alerts(variant_id, dkp, title,"
                        " stock, alerted_at, resolved_at) VALUES(?,?,?,?,?,NULL)"
                        " ON CONFLICT(variant_id) DO UPDATE SET"
                        " dkp=excluded.dkp, title=excluded.title,"
                        " stock=excluded.stock, alerted_at=excluded.alerted_at,"
                        " resolved_at=NULL",
                        (variant_id, dkp, title, stock, now))
                    pid, basalam_stock = await _basalam_stock_for_dkp(db, dkp)
                    new.append({
                        "variant_id": variant_id, "dkp": dkp, "title": title,
                        "stock": stock, "price": int(v.get("price") or 0),
                        "basalam_pid": pid, "basalam_stock": basalam_stock,
                    })
            elif is_open:
                # Back at >= threshold, or deactivated: resolve + re-arm.
                await db.execute(
                    "UPDATE low_stock_alerts SET stock=?, title=?,"
                    " dkp=COALESCE(?, dkp), resolved_at=?"
                    " WHERE variant_id=?",
                    (stock, title, dkp, now, variant_id))
                pid, basalam_stock = await _basalam_stock_for_dkp(db, dkp)
                resolved.append({
                    "variant_id": variant_id, "dkp": dkp, "title": title,
                    "stock": stock, "price": int(v.get("price") or 0),
                    "active": active,
                    "basalam_pid": pid, "basalam_stock": basalam_stock,
                })
        await db.commit()
        async with db.execute(
                "SELECT COUNT(*) FROM low_stock_alerts"
                " WHERE resolved_at IS NULL") as cur:
            open_count = int((await cur.fetchone())[0])
    return {"new": new, "resolved": resolved, "open_count": open_count}


async def list_low_stock_variants(
        path: str, threshold: int = LOW_STOCK_THRESHOLD) -> list[dict]:
    """Active variants currently below the threshold, worst first,
    joined to the catalog product (for detail navigation) and the
    Basalam counterpart's cached stock."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT pc.product_id AS variant_id, pc.dkp, pc.title,"
                " pc.price, pc.stock, cat.product_key,"
                " cat.panel_status, bm.basalam_pid, bc.stock AS basalam_stock"
                " FROM products_cache pc"
                " LEFT JOIN digikala_catalog cat ON cat.dkp = pc.dkp"
                " LEFT JOIN basalam_map bm ON bm.dkp = pc.dkp"
                " LEFT JOIN basalam_cache bc"
                "   ON bc.basalam_pid = bm.basalam_pid"
                " WHERE COALESCE(pc.active, 1) = 1 AND pc.stock < ?"
                " ORDER BY pc.stock, pc.title", (int(threshold),)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def count_low_stock_variants(
        path: str, threshold: int = LOW_STOCK_THRESHOLD) -> int:
    async with connect(path) as db:
        async with db.execute(
                "SELECT COUNT(*) FROM products_cache"
                " WHERE COALESCE(active, 1) = 1 AND stock < ?",
                (int(threshold),)) as cur:
            return int((await cur.fetchone())[0])


async def upsert_questions_cache(path: str, questions: list[dict]) -> int:
    async with connect(path) as db:
        for q in questions:
            await db.execute(
                "INSERT INTO buyer_questions(question_id, product_title, question, status, dkp, created_at)"
                " VALUES(?,?,?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET"
                " product_title=excluded.product_title, question=excluded.question, status=excluded.status,"
                " dkp=COALESCE(excluded.dkp, buyer_questions.dkp),"
                " created_at=COALESCE(excluded.created_at, buyer_questions.created_at)",
                (str(q.get("question_id") or q.get("id") or ""), q.get("product_title") or "",
                 q.get("question") or "", q.get("status") or "unanswered",
                 str(q["dkp"]) if q.get("dkp") else None,
                 q.get("created_at") or None),
            )
        # v1.1.3: the Digikala fetch returns ONLY unanswered questions,
        # so an answered question disappears from the fetch — prune it
        # instead of leaving it cached as "unanswered" forever. Empty
        # fetch is legitimate here (no unanswered questions left).
        fresh_ids = [str(q.get("question_id") or q.get("id") or "") for q in questions]
        await db.execute(
            f"DELETE FROM buyer_questions WHERE question_id NOT IN ({','.join('?' for _ in fresh_ids)})"
            if fresh_ids else "DELETE FROM buyer_questions", fresh_ids)
        await db.commit()
        return len(questions)


async def list_questions_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM buyer_questions ORDER BY question_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_question_cache(path: str, question_id: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM buyer_questions WHERE question_id=?", (str(question_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def upsert_returns_cache(path: str, returns: list[dict]) -> int:
    async with connect(path) as db:
        for r in returns:
            await db.execute(
                "INSERT INTO returns_cache(return_id, order_id, product_title, reason, amount, status, updated_at)"
                " VALUES(?,?,?,?,?,?,?) ON CONFLICT(return_id) DO UPDATE SET"
                " order_id=excluded.order_id, product_title=excluded.product_title,"
                " reason=excluded.reason, amount=excluded.amount, status=excluded.status, updated_at=excluded.updated_at",
                (str(r.get("return_id") or r.get("id") or ""), str(r.get("order_id") or ""),
                 r.get("product_title") or "", r.get("reason") or "",
                 int(r.get("amount") or 0), r.get("status") or "", tehran_now_str()),
            )
        await db.commit()
        return len(returns)


async def list_returns_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM returns_cache ORDER BY return_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_settlements_cache(path: str, settlements: list[dict]) -> int:
    async with connect(path) as db:
        for s in settlements:
            await db.execute(
                "INSERT INTO settlements(settlement_id, due_date, amount, expected_amount, status)"
                " VALUES(?,?,?,?,?) ON CONFLICT(settlement_id) DO UPDATE SET"
                " due_date=excluded.due_date, amount=excluded.amount,"
                " expected_amount=excluded.expected_amount, status=excluded.status",
                (str(s.get("settlement_id") or s.get("id") or ""), s.get("due_date") or "",
                 int(s.get("amount") or 0), int(s.get("expected_amount") or s.get("amount") or 0),
                 s.get("status") or ""),
            )
        await db.commit()
        return len(settlements)


async def list_settlements_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM settlements ORDER BY due_date") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_sales_day(path: str, day: str, amount: int, quantity: int, product_id: str = "") -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO sales_history(day, product_id, quantity, amount) VALUES(?,?,?,?)"
            " ON CONFLICT(day, product_id) DO UPDATE SET quantity=excluded.quantity, amount=excluded.amount",
            (day, product_id, int(quantity), int(amount)),
        )
        await db.commit()


async def upsert_sales_days(path: str, rows: list[dict]) -> int:
    """v1.1.3: batch the 30 daily sales rows into ONE connection and
    ONE commit (measured 33.6 ms per-row -> 2.4 ms batched)."""
    async with connect(path) as db:
        await db.executemany(
            "INSERT INTO sales_history(day, product_id, quantity, amount) VALUES(?,?,?,?)"
            " ON CONFLICT(day, product_id) DO UPDATE SET quantity=excluded.quantity, amount=excluded.amount",
            [(r["day"], r.get("product_id", ""), int(r.get("quantity") or 0), int(r.get("amount") or 0))
             for r in rows],
        )
        await db.commit()
        return len(rows)


async def list_sales_history_db(path: str, days: int = 30) -> list[dict]:
    """Daily aggregates, oldest first (for charts/forecast)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT day, SUM(quantity) AS quantity, SUM(amount) AS amount FROM sales_history"
            " GROUP BY day ORDER BY day ASC",
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return rows[-days:] if days else rows


async def upsert_seller_performance(path: str, perf: dict) -> None:
    import json as _json
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO seller_performance(perf_id, level, score, next_level, points_to_next, raw, updated_at)"
            " VALUES(1,?,?,?,?,?,?) ON CONFLICT(perf_id) DO UPDATE SET"
            " level=excluded.level, score=excluded.score, next_level=excluded.next_level,"
            " points_to_next=excluded.points_to_next, raw=excluded.raw, updated_at=excluded.updated_at",
            (perf.get("level") or "", int(perf.get("score") or 0), perf.get("next_level") or "",
             int(perf.get("points_to_next") or 0), _json.dumps(perf, ensure_ascii=False), tehran_now_str()),
        )
        await db.commit()


async def get_seller_performance(path: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM seller_performance WHERE perf_id=1") as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


def _cache_str(value) -> str:
    """Coerce a cache field to a plain string — live API rows sometimes
    carry dicts (e.g. delivery_type) where a string is expected."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return str(value.get("title") or value.get("key") or value.get("name") or "")
    return str(value)


async def upsert_packages_cache(path: str, packages: list[dict]) -> int:
    async with connect(path) as db:
        for p in packages:
            await db.execute(
                "INSERT INTO packages_cache(package_id, package_number, status, status_title,"
                " delivery_type, warehouse, created_at, is_shippable_by_dk, updated_at)"
                " VALUES(?,?,?,?,?,?,?,?,?) ON CONFLICT(package_id) DO UPDATE SET"
                " package_number=excluded.package_number, status=excluded.status,"
                " status_title=excluded.status_title, delivery_type=excluded.delivery_type,"
                " warehouse=excluded.warehouse, created_at=excluded.created_at,"
                " is_shippable_by_dk=excluded.is_shippable_by_dk, updated_at=excluded.updated_at",
                (str(p.get("package_id") or p.get("id") or ""), str(p.get("package_number") or ""),
                 _cache_str(p.get("status")), _cache_str(p.get("status_title")),
                 _cache_str(p.get("delivery_type")), _cache_str(p.get("warehouse")),
                 _cache_str(p.get("created_at")),
                 1 if p.get("is_shippable_by_dk") else 0, tehran_now_str()),
            )
        await _prune_missing(db, "packages_cache", "package_id",
                             [str(p.get("package_id") or p.get("id") or "") for p in packages])
        await db.commit()
        return len(packages)


async def list_packages_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM packages_cache ORDER BY package_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_shipments_cache(path: str, shipments: list[dict], kind: str) -> int:
    import json as _json
    async with connect(path) as db:
        for s in shipments:
            sid = str(s.get("shipment_id") or s.get("shipmentId") or s.get("id") or "")
            if not sid:
                continue
            await db.execute(
                "INSERT INTO shipments_cache(shipment_id, kind, status, raw, updated_at)"
                " VALUES(?,?,?,?,?) ON CONFLICT(shipment_id) DO UPDATE SET"
                " kind=excluded.kind, status=excluded.status, raw=excluded.raw, updated_at=excluded.updated_at",
                (sid, kind, str(s.get("status") or ""), _json.dumps(s, ensure_ascii=False, default=str), tehran_now_str()),
            )
        await db.commit()
        return len(shipments)


async def list_shipments_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM shipments_cache ORDER BY shipment_id") as cur:
            return [dict(r) for r in await cur.fetchall()]



async def shipments_for_order(path: str, order_id: str) -> list[dict]:
    """Shipments covering one order (warehouse allocations + parcel)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(
                    "SELECT s.*, COALESCE(SUM(si.allocated_quantity),0)"
                    " AS covered_units, COUNT(si.id) AS item_rows"
                    " FROM shipments s JOIN shipment_items si"
                    " ON si.shipment_id=s.shipment_id"
                    " AND si.order_id=? AND si.deleted_at IS NULL"
                    " WHERE s.deleted_at IS NULL"
                    " GROUP BY s.shipment_id"
                    " ORDER BY s.shipment_type, s.created_at, s.shipment_id",
                    (str(order_id),)) as cur:
                return [dict(r) for r in await cur.fetchall()]
        except Exception:
            return []


async def shipment_status_counts(path: str) -> dict[str, int]:
    """Live count per status_key (v1.22.0 filter buttons)."""
    async with connect(path) as db:
        try:
            async with db.execute(
                    "SELECT status_key, count(*) FROM shipments"
                    " WHERE deleted_at IS NULL"
                    " GROUP BY status_key") as cur:
                return {r[0]: r[1] for r in await cur.fetchall()
                        if r[0]}
        except Exception:
            return {}


async def list_shipments(path: str, limit: int = 50,
                         offset: int = 0,
                         status: str | None = None
                         ) -> tuple[list[dict], int]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        try:
            where = "s.deleted_at IS NULL"
            params: tuple = ()
            if status:
                where += " AND s.status_key=?"
                params = (status,)
            async with db.execute(
                    f"SELECT count(*) FROM shipments s WHERE {where}",
                    params) as cur:
                total = (await cur.fetchone())[0]
            async with db.execute(
                    "SELECT s.*, COALESCE(SUM(si.allocated_quantity),0)"
                    " AS covered_units,"
                    " COUNT(DISTINCT si.order_id) AS order_count"
                    " FROM shipments s LEFT JOIN shipment_items si"
                    " ON si.shipment_id=s.shipment_id"
                    " AND si.deleted_at IS NULL"
                    f" WHERE {where}"
                    " GROUP BY s.shipment_id"
                    " ORDER BY COALESCE(s.received_at,s.shipped_at,"
                    "s.created_at) DESC, s.shipment_id DESC"
                    " LIMIT ? OFFSET ?", params + (limit, offset)) as cur:
                return [dict(r) for r in await cur.fetchall()], total
        except Exception:
            return [], 0


async def upsert_promotions_cache(path: str, promotions: list[dict]) -> int:
    import json as _json
    async with connect(path) as db:
        ids: list[str] = []
        for p in promotions:
            pid = str(p.get("promotion_id") or p.get("id") or p.get("title") or "")
            if not pid:
                continue
            ids.append(pid)
            await db.execute(
                "INSERT INTO promotions_cache(promotion_id, title, status, raw, updated_at)"
                " VALUES(?,?,?,?,?) ON CONFLICT(promotion_id) DO UPDATE SET"
                " title=excluded.title, status=excluded.status, raw=excluded.raw, updated_at=excluded.updated_at",
                (pid, p.get("title") or p.get("name") or pid, p.get("status") or "",
                 _json.dumps(p, ensure_ascii=False, default=str), tehran_now_str()),
            )
        await _prune_missing(db, "promotions_cache", "promotion_id", ids)
        await db.commit()
        return len(promotions)


async def list_promotions_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM promotions_cache ORDER BY promotion_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_search_ads_cache(path: str, ads: list[dict]) -> int:
    async with connect(path) as db:
        for a in ads:
            await db.execute(
                "INSERT INTO search_ads_cache(campaign, impressions, clicks, spend, updated_at)"
                " VALUES(?,?,?,?,?) ON CONFLICT(campaign) DO UPDATE SET"
                " impressions=excluded.impressions, clicks=excluded.clicks,"
                " spend=excluded.spend, updated_at=excluded.updated_at",
                (a.get("campaign") or "", int(a.get("impressions") or 0),
                 int(a.get("clicks") or 0), int(a.get("spend") or 0), tehran_now_str()),
            )
        await db.commit()
        return len(ads)


async def list_search_ads_cache(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM search_ads_cache ORDER BY campaign") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def search_orders_db(path: str, term: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        like = f"%{term}%"
        async with db.execute(
            "SELECT * FROM orders WHERE order_id LIKE ? OR product_title LIKE ?"
            " ORDER BY created_at DESC, order_id DESC LIMIT 20",
            (like, like),
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def notification_sent_once(path: str, kind: str, key: str) -> bool:
    """Dedup for scheduler alerts (v1.1.1 audit H2): return True only
    the FIRST time a (kind, key) alert is recorded; later calls with
    the same key return False so the same reminder is never re-sent.

    v1.1.3: the old SELECT-then-INSERT had a race (two concurrent
    scheduler runs could both pass the SELECT and double-send).
    The insert is now atomic — INSERT ... ON CONFLICT DO NOTHING
    against the UNIQUE(kind, text) index created in init_db — and
    rowcount decides. The SELECT stays as a fast path."""
    async with connect(path) as db:
        async with db.execute(
            "SELECT 1 FROM notifications_log WHERE kind = ? AND text = ? LIMIT 1",
            (kind, key),
        ) as cur:
            if await cur.fetchone():
                return False
        cur = await db.execute(
            "INSERT INTO notifications_log (kind, text) VALUES (?, ?)"
            " ON CONFLICT DO NOTHING", (kind, key)
        )
        await db.commit()
        return cur.rowcount == 1


async def notification_already_recorded(path: str, kind: str,
                                        key: str) -> bool:
    """v1.25.1: read-only marker check (no claim). Send-then-claim
    flows (Basalam reports for Milad) check this first, send, and
    claim with notification_sent_once only after a successful send —
    a failed send leaves the marker unclaimed so the same-day
    catch-up retries instead of the report being silently lost."""
    async with connect(path) as db:
        async with db.execute(
            "SELECT 1 FROM notifications_log WHERE kind = ? AND text = ?"
            " LIMIT 1", (kind, key),
        ) as cur:
            return await cur.fetchone() is not None


async def notification_release(path: str, kind: str, key: str) -> bool:
    """v1.25.1: roll back a (kind, key) marker claim. Returns True
    when a marker row was actually removed."""
    async with connect(path) as db:
        cur = await db.execute(
            "DELETE FROM notifications_log WHERE kind = ? AND text = ?",
            (kind, key))
        await db.commit()
        return cur.rowcount == 1
# -- Basalam mapping/cache (v1.3.0) -----------------------------------
# Primary resolution chain: order variant -> products_cache.dkp ->
# basalam_map.basalam_pid. The only fallback is an exact normalized
# title match, and only when it yields exactly one distinct Basalam
# pid. No fuzzy matching and no guessing: an unmapped product shows
# «معادل این کالا در باسلام پیدا نشد.» in the bot.
import hashlib as _hashlib
import json as _json
from pathlib import Path as _Path


def normalize_order_title(title: str | None) -> str:
    """Order titles carry a variant suffix («… | مشکی | گارانتی …»);
    the Basalam counterpart title is the part before the first « | »."""
    text = str(title or "").split(" | ", 1)[0]
    return " ".join(text.split()).strip()


async def seed_basalam_map(path: str, seed_path: str | None = None) -> int:
    """Seed basalam_map from basalam_map.json beside this module.

    Idempotent: the seed file's SHA-256 is kept in cache_meta and the
    table is rewritten only when the file changes (or the row count
    disagrees). Returns the number of mapping rows. A missing/broken
    seed file never blocks startup — it leaves the existing map and
    returns its size; preflight asserts the seed itself is present."""
    seed = _Path(seed_path) if seed_path else _Path(__file__).resolve().parent / "basalam_map.json"
    try:
        raw = seed.read_bytes()
        digest = _hashlib.sha256(raw).hexdigest()
        rows = _json.loads(raw.decode("utf-8"))
        clean: dict[str, tuple[int, str]] = {}
        for row in rows:
            dkp = str(row.get("dkp") or "").removeprefix("DKP-").strip()
            pid = int(row.get("basalam_pid") or 0)
            if dkp and pid:
                clean[dkp] = (pid, str(row.get("title") or ""))
    except Exception:
        async with connect(path) as db:
            try:
                async with db.execute("SELECT COUNT(*) FROM basalam_map") as cur:
                    return int((await cur.fetchone())[0] or 0)
            except Exception:
                return 0
    async with connect(path) as db:
        async with db.execute(
                "SELECT row_count, note FROM cache_meta WHERE dataset='basalam_map'") as cur:
            meta = await cur.fetchone()
        async with db.execute("SELECT COUNT(*) FROM basalam_map") as cur:
            current = int((await cur.fetchone())[0] or 0)
        if meta and meta[1] == digest and current > 0:
            return current
        # v1.14.1: merge, never wipe — the live map may hold rows
        # newer than the seed; seed rows upsert over them.
        await db.executemany(
            "INSERT INTO basalam_map(dkp, basalam_pid, title) VALUES(?,?,?)"
            " ON CONFLICT(dkp) DO UPDATE SET"
            " basalam_pid=excluded.basalam_pid, title=excluded.title",
            [(dkp, pid, title) for dkp, (pid, title) in clean.items()],
        )
        await db.execute(
            "INSERT INTO cache_meta(dataset, last_updated_at, row_count, source, note)"
            " VALUES('basalam_map',?,?,?,?) ON CONFLICT(dataset) DO UPDATE SET"
            " last_updated_at=excluded.last_updated_at, row_count=excluded.row_count,"
            " source=excluded.source, note=excluded.note",
            (tehran_now_str(), len(clean), "seed", digest),
        )
        await db.commit()
        async with db.execute("SELECT COUNT(*) FROM basalam_map") as cur:
            return int((await cur.fetchone())[0] or 0)


async def count_basalam_map(path: str) -> int:
    async with connect(path) as db:
        async with db.execute("SELECT COUNT(*) FROM basalam_map") as cur:
            return int((await cur.fetchone())[0] or 0)


async def resolve_basalam_pid(path: str, variant_id: str | None = None,
                              order_title: str | None = None) -> int | None:
    """variant -> dkp -> basalam_pid; exact-title fallback only when
    exactly one distinct pid matches. None means genuinely unmapped."""
    async with connect(path) as db:
        if variant_id:
            async with db.execute(
                    "SELECT bm.basalam_pid FROM products_cache pc"
                    " JOIN basalam_map bm ON bm.dkp = pc.dkp"
                    " WHERE pc.product_id=? AND pc.dkp IS NOT NULL AND pc.dkp <> ''",
                    (str(variant_id),)) as cur:
                row = await cur.fetchone()
                if row and row[0]:
                    return int(row[0])
        title = normalize_order_title(order_title)
        if title:
            async with db.execute(
                    "SELECT DISTINCT basalam_pid FROM basalam_map WHERE title=?",
                    (title,)) as cur:
                pids = [int(r[0]) for r in await cur.fetchall() if r[0]]
                if len(pids) == 1:
                    return pids[0]
    return None


async def get_basalam_cache(path: str, basalam_pid: int) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM basalam_cache WHERE basalam_pid=?",
                (int(basalam_pid),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def upsert_basalam_cache(path: str, info: dict) -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO basalam_cache(basalam_pid, title, price_toman,"
            " primary_price_toman, stock, is_available, photo_url, fetched_at)"
            " VALUES(?,?,?,?,?,?,?,?) ON CONFLICT(basalam_pid) DO UPDATE SET"
            " title=excluded.title, price_toman=excluded.price_toman,"
            " primary_price_toman=excluded.primary_price_toman,"
            " stock=excluded.stock, is_available=excluded.is_available,"
            " photo_url=excluded.photo_url, fetched_at=excluded.fetched_at",
            (int(info["basalam_pid"]), info.get("title") or "",
             int(info.get("price_toman") or 0),
             int(info.get("primary_price_toman") or 0),
             int(info.get("stock") or 0),
             1 if info.get("is_available") else 0,
             info.get("photo_url") or "", tehran_now_str()),
        )
        await db.commit()


async def list_open_order_basalam_targets(path: str,
                                          open_statuses: tuple[str, ...]) -> list[dict]:
    """Distinct variants of open Digikala orders + resolved Basalam
    pid (None when unmapped). Drives refresh prefetch and the
    resolution-coverage count."""
    if not open_statuses:
        return []
    placeholders = ",".join("?" for _ in open_statuses)
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT product_variant_id, MIN(product_title) AS product_title,"
                " MIN(ship_deadline) AS ship_deadline FROM orders"
                f" WHERE source='digikala' AND status IN ({placeholders})"
                " AND product_variant_id IS NOT NULL AND product_variant_id <> ''"
                " GROUP BY product_variant_id"
                " ORDER BY (ship_deadline IS NULL), ship_deadline, product_variant_id",
                tuple(open_statuses)) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    for row in rows:
        row["basalam_pid"] = await resolve_basalam_pid(
            path, row.get("product_variant_id"), row.get("product_title"))
    return rows


# -- Digikala catalog + manual matching (v1.4.0) --------------------------
# The Products section browses every registered product by its exact
# Digikala panel status and lets the owner match an unmatched product
# by sending the Basalam link. Catalog rows come from the shipped
# seed; manual matches live in manual_matches and are re-applied over
# the seeds on startup, so they take effect immediately (including
# the order-detail Basalam button via basalam_map) and survive
# reseeds until the main agent syncs them into the repo overlay.

def catalog_product_key(dkp, draft_id) -> str:
    dkp = str(dkp or "").removeprefix("DKP-").strip()
    if dkp:
        return f"d{dkp}"
    return f"r{int(draft_id)}"


async def seed_digikala_catalog(path: str, seed_path: str | None = None) -> int:
    """Seed digikala_catalog from digikala_catalog.json beside this
    module. Same hash/count idempotence as seed_basalam_map; a
    missing/broken seed leaves the existing catalog untouched."""
    seed = _Path(seed_path) if seed_path else _Path(__file__).resolve().parent / "digikala_catalog.json"
    try:
        raw = seed.read_bytes()
        digest = _hashlib.sha256(raw).hexdigest()
        rows = _json.loads(raw.decode("utf-8"))
        clean = []
        seen = set()
        for row in rows:
            dkp = str(row.get("dkp") or "").removeprefix("DKP-").strip() or None
            draft = row.get("draft_id")
            draft = int(draft) if draft not in (None, "") else None
            if not dkp and draft is None:
                continue
            key = catalog_product_key(dkp, draft)
            if key in seen:
                continue
            seen.add(key)
            pid = row.get("basalam_pid")
            clean.append((key, dkp, draft, str(row.get("title") or ""),
                          str(row.get("panel_status") or ""),
                          int(pid) if pid else None))
    except Exception:
        async with connect(path) as db:
            try:
                async with db.execute("SELECT COUNT(*) FROM digikala_catalog") as cur:
                    return int((await cur.fetchone())[0] or 0)
            except Exception:
                return 0
    async with connect(path) as db:
        async with db.execute(
                "SELECT row_count, note FROM cache_meta WHERE dataset='digikala_catalog'") as cur:
            meta = await cur.fetchone()
        async with db.execute("SELECT COUNT(*) FROM digikala_catalog") as cur:
            current = int((await cur.fetchone())[0] or 0)
        if meta and meta[1] == digest and current > 0:
            return current
        # A submitted draft appears in the seed twice: as the old
        # draft-only row (r<draft_id>) and as its DKP product with
        # the same draft_id. The unique draft index rejects the
        # batch; the DKP row wins, the draft-only row is dropped.
        _dkp_drafts = {c[2] for c in clean if c[1] and c[2] is not None}
        clean = [c for c in clean
                 if c[1] or c[2] not in _dkp_drafts]
        # Same collision against rows already in the DB (stale
        # draft row, canonical/seed DKP row claiming its draft_id):
        # soft-retire the stale row, never hard delete.
        _draft_key = {c[2]: c[0] for c in clean if c[2] is not None}
        async with db.execute(
                "SELECT product_key, draft_id FROM digikala_catalog"
                " WHERE draft_id IS NOT NULL") as cur:
            _stale = [r[0] for r in await cur.fetchall()
                      if _draft_key.get(r[1]) not in (None, r[0])]
        for _key in _stale:
            await db.execute(
                "UPDATE digikala_catalog SET draft_id=NULL,"
                " not_in_panel=1 WHERE product_key=?", (_key,))
        # v1.14.1: merge, never wipe — live catalog sync is fresher
        # than the seed for status/title and may hold products the
        # seed lacks; the seed contributes missing rows and the
        # recorded basalam_pid matches (manual matches re-apply
        # after this in init_db).
        await db.executemany(
            "INSERT INTO digikala_catalog(product_key, dkp, draft_id, title,"
            " panel_status, basalam_pid) VALUES(?,?,?,?,?,?)"
            " ON CONFLICT(product_key) DO UPDATE SET"
            " basalam_pid=COALESCE(excluded.basalam_pid,"
            " digikala_catalog.basalam_pid)", clean)
        await db.execute(
            "INSERT INTO cache_meta(dataset, last_updated_at, row_count, source, note)"
            " VALUES('digikala_catalog',?,?,?,?) ON CONFLICT(dataset) DO UPDATE SET"
            " last_updated_at=excluded.last_updated_at, row_count=excluded.row_count,"
            " source=excluded.source, note=excluded.note",
            (tehran_now_str(), len(clean), "seed", digest),
        )
        await db.commit()
    # A reseed must not resurrect hidden ghost rows (v1.6.3).
    await flag_ghost_products_hidden(path)
    return len(clean)


async def flag_ghost_products_hidden(path: str) -> int:
    """Flag the panel-verified ghost DKPs (ghost_products.json)
    not_in_panel=1 so they never display (v1.6.3). The periodic
    catalog sync maintains the flag from live presence after that;
    a ghost that reappears in the API is unhidden by the sync."""
    try:
        seed = _Path(__file__).resolve().parent / "ghost_products.json"
        data = _json.loads(seed.read_text(encoding="utf-8"))
        dkps = [str(d).removeprefix("DKP-").strip()
                for d in (data.get("dkps") or [])]
        dkps = [d for d in dkps if d]
    except Exception:
        return 0
    if not dkps:
        return 0
    async with connect(path) as db:
        cur = await db.execute(
            "UPDATE digikala_catalog SET not_in_panel=1"
            f" WHERE dkp IN ({','.join('?' * len(dkps))})", dkps)
        await db.commit()
        return int(cur.rowcount or 0)


def _canonical_pairs() -> set[tuple[str, int]] | None:
    """Authoritative (bare dkp, pid) pairs from canonical.db, or
    None when canonical is unavailable (seed fallback). v1.15.2:
    canonical is the source of truth — the seed file is only a
    shipped snapshot and must never override it."""
    try:
        import os as _os
        import sqlite3 as _sq
        src = _Path(_os.environ.get(
            "CANONICAL_DB_PATH",
            str(_Path(__file__).resolve().parent / "data/canonical.db")))
        if not src.exists():
            return None
        from canonical_sync import readonly_uri as _ro_uri
        con = connect_sync(_ro_uri(src), uri=True)
        try:
            pairs = {(str(d).removeprefix("DKP-"), int(pid))
                     for d, pid in con.execute(
                         "SELECT dkp, basalam_pid FROM matches"
                         " WHERE deleted_at IS NULL")}
        finally:
            con.close()
        return pairs or None
    except Exception:
        return None


async def apply_manual_matches(path: str) -> int:
    """Re-apply every manual match (oldest first, latest wins) over
    digikala_catalog + basalam_map. Idempotent. v1.15.2: a manual
    row that conflicts with canonical (same pid or same dkp paired
    differently there) is stale — canonical already absorbed or
    superseded it — and is skipped, so re-applying manual matches
    can never revert a canonical transfer."""
    canon = _canonical_pairs()
    canon_by_pid = {pid: dkp for dkp, pid in canon} if canon else {}
    canon_by_dkp = {dkp: pid for dkp, pid in canon} if canon else {}
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM manual_matches ORDER BY id") as cur:
            rows = [dict(r) for r in await cur.fetchall()]
        applied = 0
        for row in rows:
            _pid = int(row["basalam_pid"])
            _dkp = str(row.get("dkp") or "").removeprefix("DKP-")
            if canon and ((canon_by_pid.get(_pid) not in (None, _dkp))
                          or (canon_by_dkp.get(_dkp) not in (None, _pid))):
                continue
            applied += 1
            pid = int(row["basalam_pid"])
            if row.get("moved_from_product_key"):
                await db.execute(
                    "UPDATE digikala_catalog SET basalam_pid=NULL"
                    " WHERE product_key=? AND basalam_pid=?",
                    (row["moved_from_product_key"], pid))
            if row.get("moved_from_dkp"):
                await db.execute(
                    "DELETE FROM basalam_map WHERE dkp=? AND basalam_pid=?",
                    (str(row["moved_from_dkp"]).removeprefix("DKP-"), pid))
            await db.execute(
                "UPDATE digikala_catalog SET basalam_pid=? WHERE product_key=?",
                (pid, row["product_key"]))
            if row.get("dkp"):
                async with db.execute(
                        "SELECT title FROM digikala_catalog WHERE product_key=?",
                        (row["product_key"],)) as cur:
                    trow = await cur.fetchone()
                await db.execute(
                    "INSERT INTO basalam_map(dkp, basalam_pid, title) VALUES(?,?,?)"
                    " ON CONFLICT(dkp) DO UPDATE SET basalam_pid=excluded.basalam_pid,"
                    " title=excluded.title",
                    (str(row["dkp"]).removeprefix("DKP-"), pid,
                     trow[0] if trow else ""))
        await db.commit()
        return applied


async def reconcile_catalog_map(path: str,
                                seed_path: str | None = None) -> dict:
    """Make basalam_map + digikala_catalog.basalam_pid agree with
    canonical.db matches (v1.15.2; seed file only as fallback when
    canonical is missing) plus final bot manual matches whose pid
    and dkp are still free in canonical.

    Before this, seeds only merged/upserted: rows removed from the
    repo mapping (duplicate losers) stayed in basalam_map forever,
    and digikala_catalog.basalam_pid came only from the stale catalog
    seed + manual matches, so the bot showed matched products as
    unmatched and vice versa. Now:
    - basalam_map rows absent from the seed AND not a final manual
      match (latest row for that pid and that DKP) are deleted;
    - every catalog row with a DKP gets basalam_pid from basalam_map
      (NULL when unmapped). Draft rows keep their manual pid.
    A missing/broken seed skips the deletion step (never wipe)."""
    seed = _Path(seed_path) if seed_path else \
        _Path(__file__).resolve().parent / "basalam_map.json"
    seed_pairs = None
    seed_titles = {}
    try:
        rows = _json.loads(seed.read_text(encoding="utf-8"))
        seed_pairs = {(str(r.get("dkp") or "").removeprefix("DKP-").strip(),
                       int(r.get("basalam_pid") or 0))
                      for r in rows if r.get("dkp") and r.get("basalam_pid")}
        seed_titles = {str(r.get("dkp") or "").removeprefix("DKP-").strip():
                       str(r.get("title") or "") for r in rows}
    except Exception:
        seed_pairs = None
    # v1.15.2: canonical overrides the seed snapshot whenever it is
    # present. Before this, reconcile treated the (stale) seed as
    # authoritative and deleted every canonical-only match each
    # round — the bot kept showing transferred matches as unmatched.
    canon_pairs = _canonical_pairs() if seed_path is None else None
    if canon_pairs:
        seed_pairs = canon_pairs
    removed = 0
    async with connect(path) as db:
        if seed_pairs is not None:
            await db.executemany(
                "INSERT INTO basalam_map(dkp, basalam_pid, title)"
                " VALUES(?,?,?) ON CONFLICT(dkp) DO UPDATE SET"
                " basalam_pid=excluded.basalam_pid",
                [(dkp, pid, seed_titles.get(dkp, ""))
                 for dkp, pid in sorted(seed_pairs)])
            async with db.execute(
                    "SELECT id, dkp, basalam_pid FROM manual_matches"
                    " WHERE dkp IS NOT NULL ORDER BY id") as cur:
                manual = await cur.fetchall()
            last_pid, last_dkp = {}, {}
            for mid, dkp, pid in manual:
                dkp = str(dkp).removeprefix("DKP-")
                last_pid[int(pid)] = mid
                last_dkp[dkp] = mid
            _canon_by_pid = {pid: dkp for dkp, pid in (canon_pairs or ())}
            _canon_by_dkp = {dkp: pid for dkp, pid in (canon_pairs or ())}
            final_manual = {
                (str(dkp).removeprefix("DKP-"), int(pid))
                for mid, dkp, pid in manual
                if last_pid[int(pid)] == mid
                and last_dkp[str(dkp).removeprefix("DKP-")] == mid
                and _canon_by_pid.get(int(pid)) in
                    (None, str(dkp).removeprefix("DKP-"))
                and _canon_by_dkp.get(str(dkp).removeprefix("DKP-"))
                    in (None, int(pid))}
            async with db.execute(
                    "SELECT dkp, basalam_pid FROM basalam_map") as cur:
                current = [(str(d), int(p)) for d, p in await cur.fetchall()]
            stale = [pair for pair in current
                     if pair not in seed_pairs and pair not in final_manual]
            for dkp, pid in stale:
                await db.execute(
                    "DELETE FROM basalam_map WHERE dkp=? AND basalam_pid=?",
                    (dkp, pid))
            removed = len(stale)
        cur = await db.execute(
            "UPDATE digikala_catalog SET basalam_pid=("
            " SELECT bm.basalam_pid FROM basalam_map bm"
            " WHERE bm.dkp=digikala_catalog.dkp)"
            " WHERE dkp IS NOT NULL")
        updated = int(cur.rowcount or 0)
        await db.commit()
        async with db.execute("SELECT COUNT(*) FROM basalam_map") as cur:
            total = int((await cur.fetchone())[0] or 0)
    return {"removed_stale": removed, "catalog_rows": updated,
            "basalam_map": total}


async def count_digikala_catalog(path: str) -> int:
    async with connect(path) as db:
        async with db.execute("SELECT COUNT(*) FROM digikala_catalog") as cur:
            return int((await cur.fetchone())[0] or 0)


async def catalog_status_counts(path: str) -> list[dict]:
    """Per-status total / matched / unmatched over the DISPLAYED
    catalog (not_in_panel rows hidden entirely, v1.6.3)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT panel_status, COUNT(*) AS total,"
                " SUM(CASE WHEN basalam_pid IS NULL THEN 1 ELSE 0 END) AS unmatched,"
                " SUM(CASE WHEN basalam_pid IS NULL AND EXISTS ("
                "   SELECT 1 FROM duplicate_cases dc"
                "   WHERE dc.claimant_product_key=digikala_catalog.product_key"
                "   AND dc.status='pending_decision') THEN 1 ELSE 0 END)"
                "   AS duplicate_pending"
                " FROM digikala_catalog"
                " WHERE COALESCE(not_in_panel,0)=0"
                " GROUP BY panel_status") as cur:
            out = []
            for r in await cur.fetchall():
                d = dict(r)
                d["total"] = int(d["total"] or 0)
                d["unmatched"] = int(d["unmatched"] or 0)
                d["matched"] = d["total"] - d["unmatched"]
                d["duplicate_pending"] = int(d.get("duplicate_pending") or 0)
                out.append(d)
            return out


async def list_catalog(path: str, status: str, match_filter: str = "all",
                       limit: int = 5, offset: int = 0) -> list[dict]:
    """Catalog rows in one status; match_filter is all / unmatched /
    matched (v1.4.0 correction: the list shows EVERY registered
    product, unmatched is only a filter)."""
    where = {"unmatched": " AND basalam_pid IS NULL",
             "matched": " AND basalam_pid IS NOT NULL"}.get(match_filter, "")
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM digikala_catalog"
                f" WHERE panel_status=? AND COALESCE(not_in_panel,0)=0{where}"
                " ORDER BY CAST(COALESCE(dkp, draft_id) AS INTEGER), product_key"
                " LIMIT ? OFFSET ?",
                (status, int(limit), int(offset))) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def list_unmatched_catalog(path: str, status: str, limit: int = 5,
                                 offset: int = 0) -> list[dict]:
    return await list_catalog(path, status, "unmatched", limit, offset)


async def catalog_status_map(path: str) -> dict:
    """dkp -> panel_status for every catalog row with a DKP."""
    async with connect(path) as db:
        async with db.execute(
                "SELECT dkp, panel_status FROM digikala_catalog"
                " WHERE dkp IS NOT NULL") as cur:
            return {str(r[0]): r[1] for r in await cur.fetchall()}


async def apply_catalog_sync(path: str, rows: list[dict], complete: bool,
                             min_rows_for_absence: int = 500) -> dict:
    """Apply one /products/seller catalog sync (v1.6.3).

    rows: [{dkp, title, panel_status}] already status-mapped by
    catalog_sync. Existing rows get fresh title/status and
    not_in_panel=0 (basalam_pid NEVER overwritten — manual matches
    survive); new DKPs are inserted unmatched. Only a COMPLETE
    scan with a sane row count may flag absent completed rows
    not_in_panel=1 (hidden); drafts (no DKP) are exempt — they are
    not in this endpoint. Returns counts."""
    clean = {}
    for row in rows or []:
        dkp = str(row.get("dkp") or "").removeprefix("DKP-").strip()
        if dkp.isdigit():
            clean[dkp] = (str(row.get("title") or ""),
                          str(row.get("panel_status") or ""))
    result = {"seen": len(clean), "added": 0, "updated": 0,
              "hidden": 0, "complete": bool(complete)}
    async with connect(path) as db:
        # v1.7.0: status events for the daily report. CREATE IF NOT
        # EXISTS keeps direct apply_catalog_sync callers (tests that
        # skip init_db) working.
        await db.execute(
            "CREATE TABLE IF NOT EXISTS product_status_events ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, dkp TEXT NOT NULL,"
            " old_status TEXT, new_status TEXT NOT NULL,"
            " changed_at TEXT NOT NULL)")
        async with db.execute(
                "SELECT dkp, panel_status, COALESCE(not_in_panel,0)"
                " FROM digikala_catalog WHERE dkp IS NOT NULL") as cur:
            existing_rows = {str(r[0]): (r[1], int(r[2] or 0))
                             for r in await cur.fetchall()}
        existing = set(existing_rows)
        _now = _dt.now(TEHRAN).isoformat(timespec="seconds")
        _events = []
        for dkp, (title, status) in clean.items():
            if dkp in existing:
                _old_status, _was_hidden = existing_rows[dkp]
                if _was_hidden:
                    _events.append((dkp, "not_in_panel", status, _now))
                elif _old_status != status:
                    _events.append((dkp, _old_status, status, _now))
                await db.execute(
                    "UPDATE digikala_catalog SET title=?, panel_status=?,"
                    " not_in_panel=0 WHERE dkp=?",
                    (title, status, dkp))
                result["updated"] += 1
            else:
                await db.execute(
                    "INSERT INTO digikala_catalog(product_key, dkp,"
                    " draft_id, title, panel_status, basalam_pid,"
                    " not_in_panel) VALUES(?,?,NULL,?,?,NULL,0)",
                    (f"d{dkp}", dkp, title, status))
                result["added"] += 1
                _events.append((dkp, None, status, _now))
        if complete and len(clean) >= int(min_rows_for_absence):
            absent = sorted(existing - set(clean))
            if absent:
                for _dkp in absent:
                    if not existing_rows[_dkp][1]:
                        _events.append(
                            (_dkp, existing_rows[_dkp][0],
                             "not_in_panel", _now))
                cur = await db.execute(
                    "UPDATE digikala_catalog SET not_in_panel=1"
                    " WHERE dkp IS NOT NULL"
                    f" AND dkp IN ({','.join('?' * len(absent))})", absent)
                result["hidden"] = int(cur.rowcount or 0)
        if _events:
            await db.executemany(
                "INSERT INTO product_status_events"
                "(dkp, old_status, new_status, changed_at)"
                " VALUES(?,?,?,?)", _events)
        result["events"] = len(_events)
        await db.commit()
    return result


async def catalog_counts_dict(path: str) -> dict:
    """{panel_status: total} over the DISPLAYED catalog (v1.7.0)."""
    return {c["panel_status"]: c["total"]
            for c in await catalog_status_counts(path)}


async def record_status_snapshot(path: str, counts: dict | None = None,
                                 taken_at: str | None = None) -> dict:
    """Store one per-status counts snapshot (v1.7.0 daily report)."""
    import json as _json
    if counts is None:
        counts = await catalog_counts_dict(path)
    taken_at = taken_at or _dt.now(TEHRAN).isoformat(timespec="seconds")
    async with connect(path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS product_status_snapshots ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, taken_at TEXT NOT NULL,"
            " counts_json TEXT NOT NULL)")
        await db.execute(
            "INSERT INTO product_status_snapshots(taken_at, counts_json)"
            " VALUES(?,?)", (taken_at, _json.dumps(counts)))
        await db.commit()
    return {"taken_at": taken_at, "counts": dict(counts)}


async def latest_status_snapshot(path: str,
                                 before: str | None = None) -> dict | None:
    """Newest snapshot (optionally strictly before an ISO time)."""
    import json as _json
    async with connect(path) as db:
        await db.execute(
            "CREATE TABLE IF NOT EXISTS product_status_snapshots ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, taken_at TEXT NOT NULL,"
            " counts_json TEXT NOT NULL)")
        if before:
            cur = await db.execute(
                "SELECT taken_at, counts_json FROM product_status_snapshots"
                " WHERE taken_at < ? ORDER BY taken_at DESC, id DESC"
                " LIMIT 1", (before,))
        else:
            cur = await db.execute(
                "SELECT taken_at, counts_json FROM product_status_snapshots"
                " ORDER BY taken_at DESC, id DESC LIMIT 1")
        row = await cur.fetchone()
    if not row:
        return None
    return {"taken_at": row[0], "counts": _json.loads(row[1] or "{}")}


async def seed_status_snapshot_baseline(path: str) -> bool:
    """Seed the baseline snapshot once (v1.7.0); True if seeded."""
    if await latest_status_snapshot(path) is not None:
        return False
    await record_status_snapshot(path)
    return True


async def status_events_since(path: str, since_iso: str) -> list[dict]:
    """Status-change / first-seen events at/after an ISO time."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute(
            "CREATE TABLE IF NOT EXISTS product_status_events ("
            " id INTEGER PRIMARY KEY AUTOINCREMENT, dkp TEXT NOT NULL,"
            " old_status TEXT, new_status TEXT NOT NULL,"
            " changed_at TEXT NOT NULL)")
        async with db.execute(
                "SELECT e.dkp, e.old_status, e.new_status, e.changed_at,"
                " c.title AS title FROM product_status_events e"
                " LEFT JOIN digikala_catalog c ON c.dkp = e.dkp"
                " WHERE e.changed_at >= ?"
                " ORDER BY e.id", (since_iso,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def list_open_orders_with_items(path: str,
                                      statuses: tuple[str, ...]) -> list[dict]:
    """ALL open orders (given statuses) with EVERY item + DKP (v1.7.0
    PDF report). Orders without order_items rows fall back to the
    aggregate order row as a single item — never dropped."""
    orders = await list_orders(path, limit=100000, source="digikala",
                               statuses=statuses)  # v1.11.0 newest first
    out = []
    for order in orders:
        if not _is_real_order(order):
            continue
        items = await list_order_items(path, order["order_id"])
        if not items:
            _fb = {
                "order_item_id": order.get("order_item_id"),
                "product_title": order.get("product_title"),
                "product_variant_id": order.get("product_variant_id"),
                "quantity": order.get("quantity") or 1,
                "unit_price": order.get("unit_price") or 0,
                "amount": order.get("amount") or 0,
                "dkp": order.get("dkp"),
                "procured_at": None, "procured_by_name": None,
            }
            async with connect(path) as db:
                await _ensure_procurement_table(db)
                async with db.execute(
                        "SELECT procured_at, procured_by_name FROM"
                        " order_item_procurement WHERE order_id=?"
                        " AND item_key=?",
                        (str(order["order_id"]),
                         procurement_item_key(_fb))) as cur:
                    _pr = await cur.fetchone()
            if _pr:
                _fb["procured_at"], _fb["procured_by_name"] = _pr
            items = [_fb]
        out.append({**order, "items": items})
    return out


def _is_real_order(order: dict) -> bool:
    return (order.get("source") != "manual"
            and not str(order.get("order_id") or "").startswith("LOCAL-"))


async def get_catalog_product(path: str, product_key: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM digikala_catalog WHERE product_key=?",
                (str(product_key),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_catalog_by_dkp(path: str, dkp) -> dict | None:
    dkp = str(dkp or "").removeprefix("DKP-").strip()
    if not dkp:
        return None
    return await get_catalog_product(path, f"d{dkp}")


# -- v1.6.0: Digikala main-image URLs (product detail photo) --------

async def upsert_digikala_image_urls(path: str, rows: list[dict]) -> int:
    """Store DKP -> image_src from /products/seller. Returns rows
    written. Empty URLs are skipped (never overwrite a known URL
    with nothing)."""
    clean = []
    for row in rows or []:
        dkp = str(row.get("dkp") or "").removeprefix("DKP-").strip()
        url = str(row.get("image_url") or "").strip()
        if dkp and url:
            clean.append((dkp, url, tehran_now_str()))
    if not clean:
        return 0
    async with connect(path) as db:
        await db.executemany(
            "INSERT INTO digikala_image_urls(dkp, image_url, fetched_at)"
            " VALUES(?,?,?) ON CONFLICT(dkp) DO UPDATE SET"
            " image_url=excluded.image_url, fetched_at=excluded.fetched_at",
            clean)
        await db.commit()
    return len(clean)


async def get_digikala_image_url(path: str, dkp) -> str | None:
    dkp = str(dkp or "").removeprefix("DKP-").strip()
    if not dkp:
        return None
    async with connect(path) as db:
        async with db.execute(
                "SELECT image_url FROM digikala_image_urls WHERE dkp=?",
                (dkp,)) as cur:
            row = await cur.fetchone()
            return row[0] if row and row[0] else None


async def count_digikala_image_urls(path: str) -> int:
    async with connect(path) as db:
        async with db.execute(
                "SELECT COUNT(*) FROM digikala_image_urls") as cur:
            return int((await cur.fetchone())[0] or 0)


async def list_catalog_missing_image_urls(path: str,
                                          limit: int = 25) -> list[dict]:
    """Catalog products (with DKP) that have no stored image URL —
    the public-API fallback queue (v1.6.1). Approved first, then
    in-review, needs-edit; oldest DKP first."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT c.dkp, c.title, c.panel_status"
                " FROM digikala_catalog c"
                " LEFT JOIN digikala_image_urls u ON u.dkp = c.dkp"
                " WHERE c.dkp IS NOT NULL AND u.dkp IS NULL"
                " ORDER BY CASE c.panel_status"
                "   WHEN 'approved' THEN 0 WHEN 'in_review' THEN 1"
                "   WHEN 'needs_edit' THEN 2 WHEN 'needs_reedit' THEN 3"
                "   ELSE 4 END,"
                " CAST(c.dkp AS INTEGER) LIMIT ?",
                (max(1, int(limit)),)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def list_image_prefetch_targets(path: str, limit: int = 0) -> list[dict]:
    """Unmatched products with a known image URL, matching priority:
    approved first, then in-review, then needs-edit / needs-re-edit,
    oldest DKP first inside each status. Returns ALL candidates by
    default (<=443) — the caller filters out already-cached files
    first and only then bounds downloads per round, so cached heads
    never starve the queue."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT c.dkp, c.panel_status, u.image_url"
                " FROM digikala_catalog c"
                " JOIN digikala_image_urls u ON u.dkp = c.dkp"
                " WHERE c.basalam_pid IS NULL AND c.dkp IS NOT NULL"
                " AND COALESCE(c.not_in_panel,0)=0"
                " ORDER BY CASE c.panel_status"
                "   WHEN 'approved' THEN 0 WHEN 'in_review' THEN 1"
                "   WHEN 'needs_edit' THEN 2 WHEN 'needs_reedit' THEN 3"
                "   ELSE 4 END,"
                " CAST(c.dkp AS INTEGER)") as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return rows[:max(0, int(limit))] if limit else rows


async def find_basalam_pid_holders(path: str, basalam_pid: int) -> list[dict]:
    """Every Digikala product currently matched to this Basalam pid
    (catalog rows, plus basalam_map-only holders). Conflict check
    before a manual match: a pid must never silently serve two
    products."""
    pid = int(basalam_pid)
    holders: dict[str, dict] = {}
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM digikala_catalog WHERE basalam_pid=?", (pid,)) as cur:
            for r in await cur.fetchall():
                d = dict(r)
                holders[d["product_key"]] = d
        async with db.execute(
                "SELECT dkp, title FROM basalam_map WHERE basalam_pid=?", (pid,)) as cur:
            for r in await cur.fetchall():
                key = f"d{r['dkp']}"
                if key not in holders:
                    holders[key] = {"product_key": key, "dkp": r["dkp"],
                                    "draft_id": None, "title": r["title"] or "",
                                    "panel_status": "", "basalam_pid": pid}
    return list(holders.values())


async def record_manual_match(path: str, product: dict, basalam_pid: int,
                              platform: str, chat_id: int,
                              moved_from: dict | None = None,
                              export_path: str | None = None) -> dict:
    """Persist one owner-made match and apply it everywhere at once:
    manual_matches history + digikala_catalog + basalam_map (so the
    order-detail Basalam button resolves immediately), plus one JSON
    line appended to data/manual_matches.jsonl for repo sync.
    A move clears the previous holder in the same transaction."""
    pid = int(basalam_pid)
    matched_at = tehran_now_str()
    async with connect(path) as db:
        cur = await db.execute(
            "INSERT INTO manual_matches(product_key, dkp, draft_id, basalam_pid,"
            " matched_at, matched_by_platform, matched_by_chat_id, source,"
            " moved_from_product_key, moved_from_dkp)"
            " VALUES(?,?,?,?,?,?,?,?,?,?)",
            (product["product_key"], product.get("dkp"), product.get("draft_id"),
             pid, matched_at, platform, int(chat_id), "bot_link",
             (moved_from or {}).get("product_key"),
             (moved_from or {}).get("dkp")))
        match_id = cur.lastrowid
        if moved_from:
            await db.execute(
                "UPDATE digikala_catalog SET basalam_pid=NULL"
                " WHERE product_key=? AND basalam_pid=?",
                (moved_from["product_key"], pid))
            if moved_from.get("dkp"):
                await db.execute(
                    "DELETE FROM basalam_map WHERE dkp=? AND basalam_pid=?",
                    (str(moved_from["dkp"]).removeprefix("DKP-"), pid))
        await db.execute(
            "UPDATE digikala_catalog SET basalam_pid=? WHERE product_key=?",
            (pid, product["product_key"]))
        if product.get("dkp"):
            await db.execute(
                "INSERT INTO basalam_map(dkp, basalam_pid, title) VALUES(?,?,?)"
                " ON CONFLICT(dkp) DO UPDATE SET basalam_pid=excluded.basalam_pid,"
                " title=excluded.title",
                (str(product["dkp"]).removeprefix("DKP-"), pid,
                 product.get("title") or ""))
        await db.commit()
    record = {
        "id": match_id, "product_key": product["product_key"],
        "dkp": f"DKP-{product['dkp']}" if product.get("dkp") else None,
        "draft_id": product.get("draft_id"), "basalam_pid": pid,
        "title": product.get("title") or "",
        "panel_status": product.get("panel_status") or "",
        "matched_at": matched_at, "matched_by_platform": platform,
        "matched_by_chat_id": int(chat_id), "source": "bot_link",
        "moved_from_product_key": (moved_from or {}).get("product_key"),
        "moved_from_dkp": (f"DKP-{moved_from['dkp']}"
                           if moved_from and moved_from.get("dkp") else None),
    }
    if export_path:
        try:
            export = _Path(export_path)
            export.parent.mkdir(parents=True, exist_ok=True)
            with export.open("a", encoding="utf-8") as fh:
                fh.write(_json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as _exp_exc:
            # DB row is the source of truth; export is for sync —
            # but a failing mirror must leave a trace (v1.25.2).
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "jsonl export mirror failed: %s", _exp_exc)
    return record


async def record_duplicate_case(path: str, claimant: dict, holder: dict,
                                basalam_pid: int, platform: str,
                                chat_id: int,
                                export_path: str | None = None) -> dict:
    """v1.14.2: record a duplicate-link case WITHOUT touching the
    existing mapping (seller rule 2026-12-20: no transfer loop;
    duplicates are decided once by the seller). Idempotent per
    (claimant, pid); jsonl export appended only for a new case."""
    pid = int(basalam_pid)
    recorded_at = tehran_now_str()
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        cur = await db.execute(
            "INSERT OR IGNORE INTO duplicate_cases("
            "claimant_product_key, claimant_dkp, claimant_draft_id,"
            " claimant_title, claimant_status, holder_product_key,"
            " holder_dkp, holder_title, holder_status, basalam_pid,"
            " recorded_at, recorded_by_platform, recorded_by_chat_id,"
            " source) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (claimant["product_key"], claimant.get("dkp"),
             claimant.get("draft_id"), claimant.get("title") or "",
             claimant.get("panel_status") or "",
             holder.get("product_key"), holder.get("dkp"),
             holder.get("title") or "", holder.get("panel_status") or "",
             pid, recorded_at, platform, int(chat_id), "bot_link"))
        created = cur.rowcount > 0
        await db.commit()
        async with db.execute(
                "SELECT * FROM duplicate_cases"
                " WHERE claimant_product_key=? AND basalam_pid=?",
                (claimant["product_key"], pid)) as c:
            row = dict(await c.fetchone())
    record = {
        "id": row["id"], "claimant_product_key": row["claimant_product_key"],
        "claimant_dkp": (f"DKP-{row['claimant_dkp']}"
                         if row.get("claimant_dkp") else None),
        "claimant_draft_id": row.get("claimant_draft_id"),
        "claimant_title": row.get("claimant_title") or "",
        "claimant_status": row.get("claimant_status") or "",
        "holder_product_key": row.get("holder_product_key"),
        "holder_dkp": (f"DKP-{row['holder_dkp']}"
                       if row.get("holder_dkp") else None),
        "holder_title": row.get("holder_title") or "",
        "holder_status": row.get("holder_status") or "",
        "basalam_pid": pid, "recorded_at": row.get("recorded_at"),
        "recorded_by_platform": row.get("recorded_by_platform"),
        "recorded_by_chat_id": row.get("recorded_by_chat_id"),
        "source": row.get("source") or "bot_link",
        "status": row.get("status") or "pending_decision",
        "created": created,
    }
    if created and export_path:
        try:
            export = _Path(export_path)
            export.parent.mkdir(parents=True, exist_ok=True)
            with export.open("a", encoding="utf-8") as fh:
                fh.write(_json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as _exp_exc:
            # DB row is the source of truth; export is for sync —
            # but a failing mirror must leave a trace (v1.25.2).
            import logging as _logging
            _logging.getLogger(__name__).warning(
                "jsonl export mirror failed: %s", _exp_exc)
    return record


async def get_duplicate_case_for_product(path: str,
                                         product_key: str) -> dict | None:
    """Pending duplicate case for a claimant product, if any."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(
                    "SELECT * FROM duplicate_cases"
                    " WHERE claimant_product_key=?"
                    " AND status='pending_decision'"
                    " ORDER BY id DESC LIMIT 1", (product_key,)) as cur:
                row = await cur.fetchone()
        except Exception:
            return None
        return dict(row) if row else None


# -- Pending link-matching flows (v1.5.1) --------------------------------
# Restart-safe state for the Products Basalam-link conversation.
# One row per (platform, chat); every transition rewrites the row
# and pushes expires_at 5 minutes out. Handlers read state from
# here — never only from PTB user_data — so a bot restart between
# «ثبت لینک» and «✅ ثبت تطبیق» loses nothing.

def pending_link_chat_key(platform: str, chat_id: int) -> str:
    return f"{platform}:{int(chat_id)}"


def _pending_link_now():
    from datetime import datetime as _dt, timezone as _tz
    return _dt.now(_tz.utc)


async def save_pending_link_flow(path: str, platform: str, chat_id: int,
                                 product: dict, stage: str,
                                 basalam_pid: int | None = None,
                                 ttl_seconds: int = 300) -> dict:
    """Upsert the flow row for this chat. created_at is preserved
    while the same product's flow continues; a new product (or a
    fresh flow) resets it. Returns the stored row."""
    from datetime import timedelta as _td
    now = _pending_link_now()
    created = now.isoformat(timespec="seconds")
    expires = (now + _td(seconds=int(ttl_seconds))).isoformat(timespec="seconds")
    chat_key = pending_link_chat_key(platform, chat_id)
    dkp = str(product.get("dkp") or "").removeprefix("DKP-").strip() or None
    draft_id = product.get("draft_id")
    draft_id = int(draft_id) if draft_id not in (None, "") else None
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT dkp, draft_id, created_at FROM pending_link_flows"
                " WHERE chat_key=?", (chat_key,)) as cur:
            prev = await cur.fetchone()
        if prev and prev["dkp"] == dkp and prev["draft_id"] == draft_id \
                and prev["created_at"]:
            created = prev["created_at"]
        await db.execute(
            "INSERT INTO pending_link_flows(chat_key, platform, chat_id, dkp,"
            " draft_id, basalam_pid, stage, created_at, expires_at)"
            " VALUES(?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(chat_key) DO UPDATE SET"
            " platform=excluded.platform, chat_id=excluded.chat_id,"
            " dkp=excluded.dkp, draft_id=excluded.draft_id,"
            " basalam_pid=excluded.basalam_pid, stage=excluded.stage,"
            " created_at=excluded.created_at, expires_at=excluded.expires_at",
            (chat_key, platform, int(chat_id), dkp, draft_id,
             int(basalam_pid) if basalam_pid else None, stage,
             created, expires))
        await db.commit()
        async with db.execute(
                "SELECT * FROM pending_link_flows WHERE chat_key=?",
                (chat_key,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else {}


async def get_pending_link_flow(path: str, platform: str,
                                chat_id: int) -> dict | None:
    """The chat's flow row, expired or not (callers decide how to
    report expiry); None when no flow is pending."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        try:
            async with db.execute(
                    "SELECT * FROM pending_link_flows WHERE chat_key=?",
                    (pending_link_chat_key(platform, chat_id),)) as cur:
                row = await cur.fetchone()
        except Exception:
            return None  # pre-v1.5.1 DB before init_db migrated it
        return dict(row) if row else None


def pending_link_flow_expired(flow: dict | None) -> bool:
    if not flow:
        return True
    from datetime import datetime as _dt, timezone as _tz
    raw = str(flow.get("expires_at") or "").strip()
    try:
        expires = _dt.fromisoformat(raw.replace("Z", "+00:00"))
    except ValueError:
        return True
    if expires.tzinfo is None:
        expires = expires.replace(tzinfo=_tz.utc)
    return expires <= _pending_link_now()


async def delete_pending_link_flow(path: str, platform: str,
                                   chat_id: int) -> None:
    async with connect(path) as db:
        try:
            await db.execute(
                "DELETE FROM pending_link_flows WHERE chat_key=?",
                (pending_link_chat_key(platform, chat_id),))
            await db.commit()
        except Exception:
            pass  # table may not exist yet on a pre-v1.5.1 DB


# -- Login-code forwarding (v1.2.3) --------------------------------------
# A pending request is METADATA ONLY: who tapped the login-code request
# in the bot (platform + chat + user + name), when, and when it expires.
# There is no code column anywhere in this table and none may ever be
# added — the code itself lives only in a handler-local variable while
# it is being forwarded, and is never stored, logged or snapshotted.
# Single active request: registering a new one supersedes any pending
# one, so a code can only ever go to the latest requester.
# Expiry is a Unix epoch so the atomic claim can compare it in SQL.
import time as _time


async def add_login_code_request(path: str, platform: str, chat_id: int,
                                user_id: int, name: str | None,
                                ttl_seconds: int = 600) -> int:
    """Register a pending login-code request; supersedes any pending one.
    Returns the new request id. No code is involved at this stage."""
    now = int(_time.time())
    async with connect(path) as db:
        await db.execute(
            "UPDATE login_code_requests SET status='superseded' WHERE status='pending'")
        cur = await db.execute(
            "INSERT INTO login_code_requests (requester_platform, requester_chat_id,"
            " requester_user_id, requester_name, created_epoch, expires_at)"
            " VALUES(?,?,?,?,?,?)",
            (platform, int(chat_id), int(user_id), name or "", now, now + int(ttl_seconds)),
        )
        await db.commit()
        return cur.lastrowid


async def get_pending_login_code_request(path: str) -> dict | None:
    """The latest still-pending request (expiry is checked by the caller,
    so an expired row is returned too and can be reported as expired)."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM login_code_requests WHERE status='pending'"
            " ORDER BY id DESC LIMIT 1",
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def get_login_code_request(path: str, request_id: int) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM login_code_requests WHERE id=?", (int(request_id),)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def claim_login_code_request(path: str, request_id: int) -> bool:
    """Atomically claim a pending, unexpired request for delivery.
    Exactly one handler invocation can win the claim (same pattern as
    notification_sent_once: the WHERE clause + rowcount decide)."""
    async with connect(path) as db:
        cur = await db.execute(
            "UPDATE login_code_requests SET status='delivering'"
            " WHERE id=? AND status='pending'"
            " AND expires_at > CAST(strftime('%s','now') AS INTEGER)",
            (int(request_id),),
        )
        await db.commit()
        return cur.rowcount == 1


async def resolve_login_code_request(path: str, request_id: int, status: str) -> None:
    """Mark a claimed request delivered / failed / expired."""
    async with connect(path) as db:
        await db.execute(
            "UPDATE login_code_requests SET status=?,"
            " delivered_at=CASE WHEN ?='delivered' THEN datetime('now') ELSE delivered_at END"
            " WHERE id=?",
            (status, status, int(request_id)),
        )
        await db.commit()


async def release_login_code_request(path: str, request_id: int) -> None:
    """Release a claim back to pending (delivery provably did not happen,
    e.g. the destination was unreachable) so the owner can retry with a
    freshly typed code. The code itself is never re-sent from storage."""
    async with connect(path) as db:
        await db.execute(
            "UPDATE login_code_requests SET status='pending'"
            " WHERE id=? AND status='delivering'",
            (int(request_id),),
        )
        await db.commit()


async def log_login_code_delivery(path: str, key: str) -> None:
    """Code-free delivery receipt (worker-3 option B): only the request
    id / fallback key, platform-agnostic, no digits, no chat id. Lets
    the main-chat agent learn THAT a code was forwarded and when —
    never WHAT the code was."""
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO notifications_log (kind, text) VALUES ('logincode_delivery', ?)"
            " ON CONFLICT DO NOTHING",
            (key,),
        )
        await db.commit()


# -- v1.8.0 stock-confirmation queue ----------------------------------
# Approved + no variant + mapped products wait here for the stock
# user's one-by-one decision. Variant creation itself stays with the
# Muse pipeline (hook sangstone-stock-decision-sync), exactly like
# manual matches: the bot records, announces, and hands off.

async def list_stock_queue_candidates(path: str) -> list[dict]:
    """Approved, in-panel, mapped, variant-less catalog rows that are
    not already in the stock queue (any status — a decided product
    is never re-queued). Gem exclusion is applied by the caller
    (stock_queue.is_single_gem_title) so it stays unit-testable."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT c.dkp, c.title, c.basalam_pid FROM digikala_catalog c"
                " WHERE c.panel_status='approved' AND c.not_in_panel=0"
                " AND c.dkp IS NOT NULL AND c.basalam_pid IS NOT NULL"
                " AND c.dkp NOT IN (SELECT dkp FROM products_cache"
                "                   WHERE dkp IS NOT NULL AND dkp != '')"
                " AND c.dkp NOT IN (SELECT dkp FROM stock_confirmations)"
                " ORDER BY c.dkp") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def count_approved_no_variant(path: str) -> dict:
    """Exclusion accounting for the queue seed report: approved
    variant-less rows split into mapped / unmapped."""
    async with connect(path) as db:
        async with db.execute(
                "SELECT COUNT(*),"
                " SUM(CASE WHEN basalam_pid IS NULL THEN 1 ELSE 0 END)"
                " FROM digikala_catalog WHERE panel_status='approved'"
                " AND not_in_panel=0 AND dkp IS NOT NULL"
                " AND dkp NOT IN (SELECT dkp FROM products_cache"
                "                 WHERE dkp IS NOT NULL AND dkp != '')") as cur:
            row = await cur.fetchone()
    total = int(row[0] or 0)
    unmapped = int(row[1] or 0)
    return {"total": total, "unmapped": unmapped, "mapped": total - unmapped}


async def enqueue_stock_confirmation(path: str, dkp: str, title: str,
                                     basalam_pid: int,
                                     basalam_title: str | None,
                                     proposed_price_rial: int,
                                     basalam_primary_toman: int | None) -> bool:
    """Insert one pending queue row. True only when newly inserted
    (unique dkp — concurrent refresh rounds cannot duplicate)."""
    async with connect(path) as db:
        async with db.execute(
                "SELECT COALESCE(MAX(queue_order), 0) + 1"
                " FROM stock_confirmations") as cur:
            order = float((await cur.fetchone())[0])
        cur = await db.execute(
            "INSERT OR IGNORE INTO stock_confirmations"
            " (dkp, title, basalam_pid, basalam_title,"
            "  proposed_price_rial, basalam_primary_toman, queue_order)"
            " VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(dkp), title, int(basalam_pid), basalam_title,
             int(proposed_price_rial),
             int(basalam_primary_toman) if basalam_primary_toman else None,
             order))
        await db.commit()
        return cur.rowcount > 0


async def list_pending_stock_confirmations(path: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE status='pending'"
                " ORDER BY queue_order, id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_stock_confirmation(path: str, dkp: str) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE dkp=?",
                (str(dkp),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def stock_queue_counts(path: str) -> dict:
    async with connect(path) as db:
        async with db.execute(
                "SELECT status, COUNT(*) FROM stock_confirmations"
                " GROUP BY status") as cur:
            return {r[0]: int(r[1]) for r in await cur.fetchall()}


async def skip_stock_confirmation(path: str, dkp: str) -> bool:
    """«⏭ بعدی»: move a pending row to the end of the queue without
    a decision — it reappears after the others."""
    async with connect(path) as db:
        async with db.execute(
                "SELECT COALESCE(MAX(queue_order), 0) + 1"
                " FROM stock_confirmations") as cur:
            order = float((await cur.fetchone())[0])
        cur = await db.execute(
            "UPDATE stock_confirmations SET queue_order=?"
            " WHERE dkp=? AND status='pending'", (order, str(dkp)))
        await db.commit()
        return cur.rowcount > 0


async def decide_stock_confirmation(path: str, dkp: str, status: str,
                                    confirmed_stock: int | None,
                                    confirmed_price_rial: int | None,
                                    platform: str, chat_id: int) -> dict | None:
    """Record the stock user's decision (confirmed / no_stock) with
    a monotonic decision_seq for the sync hook. Only a pending row
    can be decided; returns the decided row or None."""
    assert status in ("confirmed", "no_stock")
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
                "SELECT COALESCE(MAX(decision_seq), 0) + 1"
                " FROM stock_confirmations") as cur:
            seq = int((await cur.fetchone())[0])
        cur = await db.execute(
            "UPDATE stock_confirmations SET status=?, confirmed_stock=?,"
            " confirmed_price_rial=?, decided_by_platform=?,"
            " decided_by_chat_id=?, decided_at=?, decision_seq=?"
            " WHERE dkp=? AND status='pending'",
            (status, confirmed_stock, confirmed_price_rial, platform,
             int(chat_id), tehran_now_str(), seq, str(dkp)))
        if cur.rowcount == 0:
            await db.rollback()
            return None
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE dkp=?",
                (str(dkp),)) as cur2:
            row = await cur2.fetchone()
        await db.commit()
        return dict(row) if row else None


async def record_auto_stock_decision(path: str, dkp: str, title: str,
                                     basalam_pid: int,
                                     basalam_title: str | None,
                                     price_rial: int,
                                     basalam_primary_toman: int | None,
                                     stock: int, status: str,
                                     block_reason: str | None = None) -> dict | None:
    """v1.9.1 auto path (Milad step disabled): record a direct
    decision for an approved variant-less product. status is
    'pending_creation' (handed to the creation pipeline via
    decision_seq) or a blocked_* status (recorded only, no
    decision_seq, never handed off). Inserts a new row or converts
    an existing 'pending' queue row; any already-decided row is
    left untouched (dedupe — returns None)."""
    assert status == "pending_creation" or status.startswith("blocked")
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        await db.execute("BEGIN IMMEDIATE")
        async with db.execute(
                "SELECT status FROM stock_confirmations WHERE dkp=?",
                (str(dkp),)) as cur:
            existing = await cur.fetchone()
        if existing is not None and existing[0] != "pending":
            await db.rollback()
            return None
        seq = None
        if status == "pending_creation":
            async with db.execute(
                    "SELECT COALESCE(MAX(decision_seq), 0) + 1"
                    " FROM stock_confirmations") as cur:
                seq = int((await cur.fetchone())[0])
        if existing is None:
            async with db.execute(
                    "SELECT COALESCE(MAX(queue_order), 0) + 1"
                    " FROM stock_confirmations") as cur:
                order = float((await cur.fetchone())[0])
            await db.execute(
                "INSERT INTO stock_confirmations"
                " (dkp, title, basalam_pid, basalam_title,"
                "  proposed_price_rial, basalam_primary_toman, status,"
                "  confirmed_stock, confirmed_price_rial,"
                "  decided_by_platform, decided_by_chat_id, decided_at,"
                "  decision_seq, source, block_reason, queue_order)"
                " VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'auto', 0, ?, ?,"
                "         'auto', ?, ?)",
                (str(dkp), title, int(basalam_pid), basalam_title,
                 int(price_rial),
                 int(basalam_primary_toman) if basalam_primary_toman else None,
                 status, int(stock), int(price_rial), tehran_now_str(),
                 seq, block_reason, order))
        else:
            await db.execute(
                "UPDATE stock_confirmations SET status=?, title=?,"
                " basalam_pid=?, basalam_title=?, proposed_price_rial=?,"
                " basalam_primary_toman=?, confirmed_stock=?,"
                " confirmed_price_rial=?, decided_by_platform='auto',"
                " decided_by_chat_id=0, decided_at=?, decision_seq=?,"
                " source='auto', block_reason=?"
                " WHERE dkp=? AND status='pending'",
                (status, title, int(basalam_pid), basalam_title,
                 int(price_rial),
                 int(basalam_primary_toman) if basalam_primary_toman else None,
                 int(stock), int(price_rial), tehran_now_str(), seq,
                 block_reason, str(dkp)))
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE dkp=?",
                (str(dkp),)) as cur:
            row = await cur.fetchone()
        await db.commit()
        return dict(row) if row else None


async def mark_stock_decision_result(path: str, dkp: str, status: str,
                                     variant_id: str | None = None,
                                     block_reason: str | None = None) -> dict | None:
    """Creation pipeline outcome: pending_creation/confirmed ->
    'done' (variant created, id recorded) or a blocked_* status."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("PRAGMA table_info(stock_confirmations)") as _cur:
            if "result_at" not in {r[1] for r in await _cur.fetchall()}:
                await db.execute(
                    "ALTER TABLE stock_confirmations"
                    " ADD COLUMN result_at TEXT")
        cur = await db.execute(
            "UPDATE stock_confirmations SET status=?, variant_id=?,"
            " block_reason=?, result_at=? WHERE dkp=?"
            " AND status IN ('pending_creation', 'confirmed')",
            (status, str(variant_id) if variant_id else None,
             block_reason, tehran_now_str(), str(dkp)))
        if cur.rowcount == 0:
            await db.rollback()
            return None
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE dkp=?",
                (str(dkp),)) as cur2:
            row = await cur2.fetchone()
        await db.commit()
        return dict(row) if row else None


async def list_stock_confirmations_by_status(path: str,
                                             status: str) -> list[dict]:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM stock_confirmations WHERE status=?"
                " ORDER BY queue_order, id", (status,)) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def variant_digest_since(path: str, since_tehran: str) -> dict:
    """v1.9.7 daily digest variant activity in the window.
    since_tehran: 'YYYY-MM-DD HH:MM' Tehran (decided_at/result_at
    format). Returns {created, blocked, pending_queue}: created =
    done/done_existing rows whose result (fallback decision) time
    is in window; blocked = blocked_*/no_stock rows likewise;
    pending_queue = current pending_creation+confirmed+pending."""
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("PRAGMA table_info(stock_confirmations)") as cur:
            cols = {r[1] for r in await cur.fetchall()}
        if not cols:
            return {"created": [], "blocked": [], "pending_queue": 0}
        if "result_at" not in cols:
            await db.execute(
                "ALTER TABLE stock_confirmations ADD COLUMN result_at TEXT")
            await db.commit()
        async with db.execute(
                "SELECT * FROM stock_confirmations"
                " WHERE COALESCE(result_at, decided_at, '') >= ?"
                " ORDER BY COALESCE(result_at, decided_at), id",
                (since_tehran,)) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
        async with db.execute(
                "SELECT COUNT(*) FROM stock_confirmations WHERE status"
                " IN ('pending_creation', 'confirmed', 'pending')") as cur:
            pending = int((await cur.fetchone())[0])
    created = [r for r in rows
               if r.get("status") in ("done", "done_existing")]
    blocked = [r for r in rows
               if str(r.get("status") or "").startswith("blocked")
               or r.get("status") == "no_stock"]
    return {"created": created, "blocked": blocked,
            "pending_queue": pending}


def stock_flow_chat_key(platform: str, chat_id: int) -> str:
    return f"{platform}:{int(chat_id)}"


async def save_stock_flow_state(path: str, platform: str, chat_id: int,
                                dkp: str | None, selected_stock: int,
                                selected_price_rial: int | None,
                                mode: str = "card") -> None:
    async with connect(path) as db:
        await db.execute(
            "INSERT INTO stock_flow_state (chat_key, platform, chat_id,"
            " dkp, selected_stock, selected_price_rial, mode, updated_at)"
            " VALUES (?, ?, ?, ?, ?, ?, ?, ?)"
            " ON CONFLICT(chat_key) DO UPDATE SET dkp=excluded.dkp,"
            " selected_stock=excluded.selected_stock,"
            " selected_price_rial=excluded.selected_price_rial,"
            " mode=excluded.mode, updated_at=excluded.updated_at",
            (stock_flow_chat_key(platform, chat_id), platform, int(chat_id),
             str(dkp) if dkp else None, int(selected_stock),
             int(selected_price_rial) if selected_price_rial else None,
             mode, tehran_now_str()))
        await db.commit()


async def get_stock_flow_state(path: str, platform: str,
                               chat_id: int) -> dict | None:
    async with connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
                "SELECT * FROM stock_flow_state WHERE chat_key=?",
                (stock_flow_chat_key(platform, chat_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def delete_stock_flow_state(path: str, platform: str,
                                  chat_id: int) -> None:
    async with connect(path) as db:
        await db.execute(
            "DELETE FROM stock_flow_state WHERE chat_key=?",
            (stock_flow_chat_key(platform, chat_id),))
        await db.commit()
