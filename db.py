"""SQLite storage (aiosqlite). No network, no secrets stored here.

Tables: users, goals, price_changes, returns_cache, settlements,
feature_requests, sales_history, buyer_questions, notifications_log, orders.
"""
from __future__ import annotations

import aiosqlite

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
    status TEXT NOT NULL DEFAULT 'unanswered'
);
CREATE TABLE IF NOT EXISTS orders (
    order_id TEXT PRIMARY KEY, order_item_id TEXT, product_variant_id TEXT,
    product_title TEXT, quantity INTEGER NOT NULL DEFAULT 1,
    unit_price INTEGER NOT NULL DEFAULT 0, amount INTEGER,
    ship_deadline TEXT, created_at TEXT, status TEXT,
    shipping_type TEXT, source TEXT NOT NULL DEFAULT 'digikala',
    customer_name TEXT, notes TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS order_status_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
    old_status TEXT, new_status TEXT NOT NULL, source TEXT NOT NULL DEFAULT 'digikala',
    changed_at TEXT NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS idx_order_status_history_order ON order_status_history(order_id);
CREATE TABLE IF NOT EXISTS notifications_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT, platform TEXT, user_id INTEGER,
    kind TEXT, text TEXT, created_at TEXT NOT NULL DEFAULT (datetime('now'))
);
-- DB-first cache (2026-12-07): every live dataset the bot reads is stored
-- here by the background refresh job, so handlers reply from the DB
-- instantly instead of calling Digikala on each click.
CREATE TABLE IF NOT EXISTS cache_meta (
    dataset TEXT PRIMARY KEY, last_updated_at TEXT, row_count INTEGER NOT NULL DEFAULT 0,
    source TEXT, note TEXT
);
CREATE TABLE IF NOT EXISTS products_cache (
    product_id TEXT PRIMARY KEY, title TEXT, price INTEGER NOT NULL DEFAULT 0,
    stock INTEGER NOT NULL DEFAULT 0, buybox_price INTEGER, sales_per_day REAL NOT NULL DEFAULT 0,
    cost INTEGER NOT NULL DEFAULT 0, commission_rate REAL NOT NULL DEFAULT 0.25,
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS packages_cache (
    package_id TEXT PRIMARY KEY, package_number TEXT, status TEXT, status_title TEXT,
    delivery_type TEXT, warehouse TEXT, created_at TEXT, is_shippable_by_dk INTEGER,
    updated_at TEXT
);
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
"""


# Columns added to orders after the first release; init_db migrates
# existing databases so old rows keep working.
ORDERS_EXTRA_COLUMNS = [
    ("order_item_id", "TEXT"), ("product_variant_id", "TEXT"),
    ("quantity", "INTEGER NOT NULL DEFAULT 1"), ("unit_price", "INTEGER NOT NULL DEFAULT 0"),
    ("created_at", "TEXT"), ("shipping_type", "TEXT"),
    ("source", "TEXT NOT NULL DEFAULT 'digikala'"), ("customer_name", "TEXT"),
    ("notes", "TEXT"), ("updated_at", "TEXT NOT NULL DEFAULT (datetime('now'))"),
]


async def init_db(path: str) -> None:
    async with aiosqlite.connect(path) as db:
        await db.executescript(SCHEMA)
        async with db.execute("PRAGMA table_info(orders)") as cur:
            have = {row[1] for row in await cur.fetchall()}
        for name, ddl in ORDERS_EXTRA_COLUMNS:
            if name not in have:
                await db.execute(f"ALTER TABLE orders ADD COLUMN {name} {ddl}")
        await db.commit()


async def upsert_order(path: str, order: dict) -> tuple[bool, str | None]:
    """Insert or update one order. Returns (is_new, previous_status)."""
    oid = str(order["order_id"])
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT status FROM orders WHERE order_id=?", (oid,)) as cur:
            row = await cur.fetchone()
        prev = row["status"] if row else None
        await db.execute(
            "INSERT INTO orders(order_id, order_item_id, product_variant_id, product_title,"
            " quantity, unit_price, amount, ship_deadline, created_at, status, shipping_type,"
            " source, customer_name, notes, updated_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,datetime('now'))"
            " ON CONFLICT(order_id) DO UPDATE SET"
            " order_item_id=COALESCE(excluded.order_item_id, orders.order_item_id),"
            " product_variant_id=COALESCE(excluded.product_variant_id, orders.product_variant_id),"
            " product_title=COALESCE(excluded.product_title, orders.product_title),"
            " quantity=excluded.quantity, unit_price=excluded.unit_price,"
            " amount=excluded.amount, ship_deadline=COALESCE(excluded.ship_deadline, orders.ship_deadline),"
            " created_at=COALESCE(excluded.created_at, orders.created_at),"
            " status=excluded.status, shipping_type=COALESCE(excluded.shipping_type, orders.shipping_type),"
            " source=excluded.source, updated_at=datetime('now')",
            (oid, order.get("order_item_id"), order.get("product_variant_id"),
             order.get("product_title"), int(order.get("quantity") or 1),
             int(order.get("unit_price") or order.get("selling_price") or 0),
             int(order.get("amount") or order.get("total_price") or 0),
             order.get("ship_deadline") or order.get("commitment_date"),
             order.get("order_created_at") or order.get("created_at"),
             order.get("status"), order.get("shipping_type"),
             order.get("source", "digikala"), order.get("customer_name"), order.get("notes")),
        )
        await db.commit()
        return (row is None, prev)


async def get_order(path: str, order_id: str) -> dict | None:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM orders WHERE order_id=?", (str(order_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_orders(path: str, limit: int = 50, offset: int = 0, source: str | None = None) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        if source:
            sql = "SELECT * FROM orders WHERE source=? ORDER BY created_at DESC, order_id DESC LIMIT ? OFFSET ?"
            args: tuple = (source, limit, offset)
        else:
            sql = "SELECT * FROM orders ORDER BY created_at DESC, order_id DESC LIMIT ? OFFSET ?"
            args = (limit, offset)
        async with db.execute(sql, args) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def count_orders(path: str) -> int:
    async with aiosqlite.connect(path) as db:
        async with db.execute("SELECT COUNT(*) FROM orders") as cur:
            row = await cur.fetchone()
            return int(row[0] or 0)


async def add_status_history(path: str, order_id: str, old_status: str | None, new_status: str, source: str = "digikala") -> None:
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO order_status_history(order_id, old_status, new_status, source) VALUES(?,?,?,?)",
            (str(order_id), old_status, new_status, source),
        )
        await db.commit()


async def list_status_history(path: str, order_id: str, limit: int = 20) -> list[dict]:
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO users(user_id, platform, username, first_name) VALUES(?,?,?,?)"
            " ON CONFLICT(user_id) DO UPDATE SET platform=excluded.platform,"
            " username=excluded.username, first_name=excluded.first_name",
            (user_id, platform, username, first_name),
        )
        await db.commit()


async def list_users(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM users") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def set_goal(path: str, user_id: int, month: str, target: int) -> None:
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO goals(user_id, month, target_amount) VALUES(?,?,?)"
            " ON CONFLICT(user_id, month) DO UPDATE SET target_amount=excluded.target_amount",
            (user_id, month, target),
        )
        await db.commit()


async def get_goal(path: str, user_id: int, month: str) -> dict | None:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM goals WHERE user_id=? AND month=?", (user_id, month)
        ) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def queue_price_change(path: str, user_id: int, product_id: str, title: str, old: int, new: int) -> int:
    async with aiosqlite.connect(path) as db:
        cur = await db.execute(
            "INSERT INTO price_changes(user_id, product_id, product_title, old_price, new_price)"
            " VALUES(?,?,?,?,?)",
            (user_id, product_id, title, old, new),
        )
        await db.commit()
        return cur.lastrowid


async def set_price_change_status(path: str, change_id: int, status: str) -> None:
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "UPDATE price_changes SET status=?, applied_at=datetime('now') WHERE id=?",
            (status, change_id),
        )
        await db.commit()


async def list_price_changes(path: str, limit: int = 20) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT * FROM price_changes ORDER BY id DESC LIMIT ?", (limit,)
        ) as cur:
            return [dict(r) for r in await cur.fetchall()]


async def add_feature_request(path: str, user_id: int, text: str) -> int:
    async with aiosqlite.connect(path) as db:
        cur = await db.execute(
            "INSERT INTO feature_requests(user_id, text) VALUES(?,?)", (user_id, text)
        )
        await db.commit()
        return cur.lastrowid


async def monthly_sales_total(path: str, month_prefix: str) -> int:
    """Sum of sales_history.amount for days starting with YYYY-MM."""
    async with aiosqlite.connect(path) as db:
        async with db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM sales_history WHERE day LIKE ?",
            (month_prefix + "%",),
        ) as cur:
            row = await cur.fetchone()
            return int(row[0] or 0)


async def daily_sales(path: str, days: int = 30) -> list[dict]:
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO cache_meta(dataset, last_updated_at, row_count, source, note)"
            " VALUES(?,?,?,?,?) ON CONFLICT(dataset) DO UPDATE SET"
            " last_updated_at=excluded.last_updated_at, row_count=excluded.row_count,"
            " source=excluded.source, note=excluded.note",
            (dataset, tehran_now_str(), int(row_count), source, note),
        )
        await db.commit()


async def get_cache_meta(path: str, dataset: str) -> dict | None:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cache_meta WHERE dataset=?", (dataset,)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def list_cache_meta(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM cache_meta ORDER BY dataset") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def freshness_line(path: str, dataset: str) -> str:
    """Short freshness line for replies, Shamsi, e.g.
    «آخرین به‌روزرسانی: ۱۶ آذر ۱۴۰۵، ساعت ۱۷:۰۹»."""
    meta = await get_cache_meta(path, dataset)
    if not meta or not meta.get("last_updated_at"):
        return "آخرین به‌روزرسانی: هنوز به‌روز نشده — در حال به‌روزرسانی…"
    return f"آخرین به‌روزرسانی: {fmt_jalali_dt(meta['last_updated_at'])}"


async def upsert_products_cache(path: str, products: list[dict]) -> int:
    async with aiosqlite.connect(path) as db:
        for p in products:
            await db.execute(
                "INSERT INTO products_cache(product_id, title, price, stock, buybox_price,"
                " sales_per_day, cost, commission_rate, updated_at) VALUES(?,?,?,?,?,?,?,?,?)"
                " ON CONFLICT(product_id) DO UPDATE SET title=excluded.title, price=excluded.price,"
                " stock=excluded.stock, buybox_price=excluded.buybox_price,"
                " sales_per_day=excluded.sales_per_day, cost=excluded.cost,"
                " commission_rate=excluded.commission_rate, updated_at=excluded.updated_at",
                (str(p.get("product_id") or p.get("id") or ""),
                 p.get("title") or "", int(p.get("price") or 0), int(p.get("stock") or 0),
                 int(p["buybox_price"]) if p.get("buybox_price") else None,
                 float(p.get("sales_per_day") or 0), int(p.get("cost") or 0),
                 float(p.get("commission_rate") or 0.25), tehran_now_str()),
            )
        await db.commit()
        return len(products)


async def list_products_cache(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM products_cache ORDER BY title") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_product_cache(path: str, product_id: str) -> dict | None:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM products_cache WHERE product_id=?", (str(product_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def upsert_questions_cache(path: str, questions: list[dict]) -> int:
    async with aiosqlite.connect(path) as db:
        for q in questions:
            await db.execute(
                "INSERT INTO buyer_questions(question_id, product_title, question, status)"
                " VALUES(?,?,?,?) ON CONFLICT(question_id) DO UPDATE SET"
                " product_title=excluded.product_title, question=excluded.question, status=excluded.status",
                (str(q.get("question_id") or q.get("id") or ""), q.get("product_title") or "",
                 q.get("question") or "", q.get("status") or "unanswered"),
            )
        await db.commit()
        return len(questions)


async def list_questions_cache(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM buyer_questions ORDER BY question_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def get_question_cache(path: str, question_id: str) -> dict | None:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM buyer_questions WHERE question_id=?", (str(question_id),)) as cur:
            row = await cur.fetchone()
            return dict(row) if row else None


async def upsert_returns_cache(path: str, returns: list[dict]) -> int:
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM returns_cache ORDER BY return_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_settlements_cache(path: str, settlements: list[dict]) -> int:
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM settlements ORDER BY due_date") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_sales_day(path: str, day: str, amount: int, quantity: int, product_id: str = "") -> None:
    async with aiosqlite.connect(path) as db:
        await db.execute(
            "INSERT INTO sales_history(day, product_id, quantity, amount) VALUES(?,?,?,?)"
            " ON CONFLICT(day, product_id) DO UPDATE SET quantity=excluded.quantity, amount=excluded.amount",
            (day, product_id, int(quantity), int(amount)),
        )
        await db.commit()


async def list_sales_history_db(path: str, days: int = 30) -> list[dict]:
    """Daily aggregates, oldest first (for charts/forecast)."""
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute(
            "SELECT day, SUM(quantity) AS quantity, SUM(amount) AS amount FROM sales_history"
            " GROUP BY day ORDER BY day ASC",
        ) as cur:
            rows = [dict(r) for r in await cur.fetchall()]
    return rows[-days:] if days else rows


async def upsert_seller_performance(path: str, perf: dict) -> None:
    import json as _json
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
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
        await db.commit()
        return len(packages)


async def list_packages_cache(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM packages_cache ORDER BY package_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_shipments_cache(path: str, shipments: list[dict], kind: str) -> int:
    import json as _json
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM shipments_cache ORDER BY shipment_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_promotions_cache(path: str, promotions: list[dict]) -> int:
    import json as _json
    async with aiosqlite.connect(path) as db:
        for p in promotions:
            pid = str(p.get("promotion_id") or p.get("id") or p.get("title") or "")
            if not pid:
                continue
            await db.execute(
                "INSERT INTO promotions_cache(promotion_id, title, status, raw, updated_at)"
                " VALUES(?,?,?,?,?) ON CONFLICT(promotion_id) DO UPDATE SET"
                " title=excluded.title, status=excluded.status, raw=excluded.raw, updated_at=excluded.updated_at",
                (pid, p.get("title") or p.get("name") or pid, p.get("status") or "",
                 _json.dumps(p, ensure_ascii=False, default=str), tehran_now_str()),
            )
        await db.commit()
        return len(promotions)


async def list_promotions_cache(path: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM promotions_cache ORDER BY promotion_id") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def upsert_search_ads_cache(path: str, ads: list[dict]) -> int:
    async with aiosqlite.connect(path) as db:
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
    async with aiosqlite.connect(path) as db:
        db.row_factory = aiosqlite.Row
        async with db.execute("SELECT * FROM search_ads_cache ORDER BY campaign") as cur:
            return [dict(r) for r in await cur.fetchall()]


async def search_orders_db(path: str, term: str) -> list[dict]:
    async with aiosqlite.connect(path) as db:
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
    the same key return False so the same reminder is never re-sent."""
    async with aiosqlite.connect(path) as db:
        async with db.execute(
            "SELECT 1 FROM notifications_log WHERE kind = ? AND text = ? LIMIT 1",
            (kind, key),
        ) as cur:
            if await cur.fetchone():
                return False
        await db.execute(
            "INSERT INTO notifications_log (kind, text) VALUES (?, ?)", (kind, key)
        )
        await db.commit()
        return True
