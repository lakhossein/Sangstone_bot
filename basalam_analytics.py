"""Basalam-only analytics for Milad (v1.25.0, seller 2026-12-22).

Seller scope, hard: Milad sees ONLY javaheri_masih (Basalam)
analytics — section, morning report, weekly report and alerts.
No Digikala data of any kind is read or rendered here: this module
queries basalam_* tables only.

Alert cap is the core requirement (seller: «فقط هشدارها رو باید
مدیریت کنی که قابل بررسی کردن باشه. یهو برای 6000 تا کالا بخوای
هشدار بدی، هم ربات می‌ترکه، هم خروجی براش قابل استفاده نیست»):
alerts are exceptions, never per-product floods.
- Immediate: at most ONE bundled message per day, at most 5 items,
  priority-ordered; overflow is a count + inbox button only.
- Morning report: each section count + top 5, bounded length.
- Weekly Saturday report: at most 20 action items.
- Broad conditions (zero sales, stale price, stock=1, stale
  discount) NEVER alert individually — aggregate counts only.
- Narrow immediate thresholds only (see compute_alerts).
- Dedupe product+type, cooldown 14d (stale-price 30d — stale price
  itself never alerts), «دیده شد» ack snoozes 30d, state alerts
  auto-resolve when the condition clears, re-alert only on material
  worsening (priority >= 1.5x the last sent priority).
- Computed once daily in the background (08:30 Tehran, after the
  03:00 Basalam refresh); clicks read canonical only.

Data honesty: price history exists only since 2026-12-20 (29 Azar);
stale-price labels say «از ۲۹ آذر بدون تغییر» until tracking
accumulates. Stock-cover and discount-ending alerts stay DISABLED
until the stock/discount fields are verified live (meta_kv flags
basalam_analytics_stock_verified / _discount_verified); the
data-quality panel shows why.

Canonical tables (schema v9): basalam_daily_snapshots +
basalam_product_tracking are product data (public export);
basalam_alerts + basalam_alert_bundles are operational (ack state,
excluded from the public export). Enum rule: CHECK constraints +
enum_registry/enum_columns rows for every type/status column.
"""
from __future__ import annotations

import json
import sqlite3
from dbconn import connect_sync
from datetime import date, datetime, timedelta, timezone
from html import escape

from canonical_sync import canonical_path
from utils import fa_num, fmt_jalali, fmt_toman

BASELINE_DATE = "2026-12-20"          # 29 Azar 1405, history start
BASELINE_FA = "۲۹ آذر"
MAX_BUNDLE_ITEMS = 5
MAX_WEEKLY_ITEMS = 20
MORNING_MAX_CHARS = 3800
WEEKLY_MAX_CHARS = 6000
BUNDLE_MAX_CHARS = 3000
COOLDOWN_DAYS = 14
ACK_SNOOZE_DAYS = 30
PRICE_JUMP_PCT = 10.0

ALERT_TYPES = ("price_jump", "stock_cover", "discount_ending",
               "removed_with_sales")
ALERT_TYPE_FA = {
    "price_jump": "جهش قیمت",
    "stock_cover": "موجودی رو به اتمام",
    "discount_ending": "پایان تخفیف",
    "removed_with_sales": "حذف/ناموجود شدن کالای فروش‌دار",
}
# Event alerts stay until ack/expiry; state alerts auto-resolve.
STATE_ALERT_TYPES = ("stock_cover", "discount_ending")

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS basalam_daily_snapshots(
  pid INTEGER NOT NULL,
  snapshot_date TEXT NOT NULL,
  price_toman INTEGER,
  original_price_toman INTEGER,
  stock INTEGER,
  sales_count INTEGER,
  discount_pct REAL,
  discount_ends TEXT,
  status TEXT NOT NULL DEFAULT 'live'
    CHECK(status IN ('live','deleted')),
  captured_at TEXT NOT NULL,
  PRIMARY KEY(pid, snapshot_date));
CREATE INDEX IF NOT EXISTS idx_basalam_snap_date
  ON basalam_daily_snapshots(snapshot_date, pid);
CREATE TABLE IF NOT EXISTS basalam_product_tracking(
  pid INTEGER PRIMARY KEY,
  first_seen_at TEXT NOT NULL,
  first_seen_source TEXT NOT NULL
    CHECK(first_seen_source IN
      ('price_history','baseline_2026_12_20','snapshot')),
  last_seen_at TEXT,
  last_price_toman INTEGER,
  last_price_change_at TEXT,
  price_baseline_at TEXT NOT NULL DEFAULT '2026-12-20',
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE TABLE IF NOT EXISTS basalam_alerts(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL,
  alert_type TEXT NOT NULL
    CHECK(alert_type IN ('price_jump','stock_cover',
                         'discount_ending','removed_with_sales')),
  status TEXT NOT NULL DEFAULT 'new'
    CHECK(status IN ('new','seen','resolved')),
  priority_score REAL NOT NULL DEFAULT 0,
  reason_fa TEXT NOT NULL,
  evidence_json TEXT,
  first_detected_at TEXT NOT NULL,
  last_detected_at TEXT NOT NULL,
  acked_at TEXT, acked_by TEXT, snooze_until TEXT,
  resolved_at TEXT, sent_bundle_date TEXT,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_basalam_alerts_status
  ON basalam_alerts(status, priority_score DESC, id);
CREATE INDEX IF NOT EXISTS idx_basalam_alerts_pid_type
  ON basalam_alerts(pid, alert_type, status);
CREATE TABLE IF NOT EXISTS basalam_alert_bundles(
  bundle_date TEXT PRIMARY KEY,
  sent_at TEXT NOT NULL,
  item_count INTEGER NOT NULL DEFAULT 0,
  overflow_count INTEGER NOT NULL DEFAULT 0);
"""

_ENUM_SEED = [
    ("basalam_alert_type", "price_jump", "جهش قیمت"),
    ("basalam_alert_type", "stock_cover", "موجودی رو به اتمام"),
    ("basalam_alert_type", "discount_ending", "پایان تخفیف"),
    ("basalam_alert_type", "removed_with_sales",
     "حذف/ناموجود شدن کالای فروش‌دار"),
    ("basalam_alert_status", "new", "جدید"),
    ("basalam_alert_status", "seen", "دیده‌شده"),
    ("basalam_alert_status", "resolved", "حل‌شده"),
    ("basalam_tracking_source", "price_history", "تاریخچه قیمت"),
    ("basalam_tracking_source", "baseline_2026_12_20", "مبنای ۲۹ آذر"),
    ("basalam_tracking_source", "snapshot", "اسنپ‌شات روزانه"),
    ("basalam_snapshot_status", "live", "زنده"),
    ("basalam_snapshot_status", "deleted", "حذف‌شده"),
]
_ENUM_COLUMNS = [
    ("basalam_alerts", "alert_type", "basalam_alert_type"),
    ("basalam_alerts", "status", "basalam_alert_status"),
    ("basalam_product_tracking", "first_seen_source",
     "basalam_tracking_source"),
    ("basalam_daily_snapshots", "status", "basalam_snapshot_status"),
]


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def connect(path=None, readonly=False):
    p = str(path or canonical_path())
    if readonly:
        db = connect_sync(f"file:{p}?mode=ro", uri=True)
    else:
        db = connect_sync(p, busy_timeout_ms=30000)
        db.execute("PRAGMA journal_mode=WAL")
    db.row_factory = sqlite3.Row
    return db


def ensure_schema(db) -> None:
    if db.row_factory is None:
        db.row_factory = sqlite3.Row
    db.executescript(SCHEMA_SQL)
    # Enum registry rows (idempotent; table may not exist in a bare
    # test DB — then CHECK constraints alone carry the rule).
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='enum_registry'").fetchone():
        cols = [r[1] for r in db.execute(
            "PRAGMA table_info(enum_registry)")]
        for domain, value, label in _ENUM_SEED:
            if "label_fa" in cols:
                db.execute(
                    "INSERT OR IGNORE INTO enum_registry"
                    "(domain,value,label_fa) VALUES(?,?,?)",
                    (domain, value, label))
            else:
                db.execute(
                    "INSERT OR IGNORE INTO enum_registry(domain,value)"
                    " VALUES(?,?)", (domain, value))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='enum_columns'").fetchone():
        cols = [r[1] for r in db.execute(
            "PRAGMA table_info(enum_columns)")]
        for table, column, domain in _ENUM_COLUMNS:
            vals = {"table_name": table, "column_name": column,
                    "domain": domain, "kind": "converted",
                    "notes": "clean codes; CHECK + registry-validated"
                             " (v1.25.0 basalam analytics)"}
            use = [c for c in cols if c in vals]
            if {"table_name", "column_name", "domain", "kind"} <= set(use):
                db.execute(
                    f"INSERT OR IGNORE INTO enum_columns"
                    f"({','.join(use)}) VALUES"
                    f"({','.join('?' * len(use))})",
                    [vals[c] for c in use])


    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='schema_migrations'").fetchone():
        db.execute(
            "INSERT OR IGNORE INTO schema_migrations"
            "(version, applied_at, note) VALUES(9, ?, ?)",
            (_now_iso(),
             "basalam analytics v1.25.0: daily snapshots, product "
             "tracking, capped alerts/bundles (seller 2026-12-22)"))


def _meta(db, key, default=None):
    try:
        row = db.execute("SELECT value FROM meta_kv WHERE key=?",
                         (key,)).fetchone()
    except sqlite3.Error:
        return default
    return row[0] if row else default


def alert_type_enabled(db, alert_type: str) -> bool:
    """Stock/discount alerts are opt-in after live verification."""
    if alert_type == "stock_cover":
        return _meta(db, "basalam_analytics_stock_verified") == "1"
    if alert_type == "discount_ending":
        return _meta(db, "basalam_analytics_discount_verified") == "1"
    return True


# ------------------------------------------------------------------
# Snapshot + tracking
# ------------------------------------------------------------------

def seed_tracking(db) -> int:
    """Baseline tracking rows for every known product (idempotent).

    first_seen: earliest price-history observation, else the
    2026-12-20 baseline (labelled, never claimed as real listing
    date). last_price_change_at: last observed price change in
    basalam_price_history, else NULL (baseline applies)."""
    ensure_schema(db)
    hist = {}
    try:
        rows = db.execute(
            "SELECT pid, price_toman, observed_at "
            "FROM basalam_price_history ORDER BY pid, observed_at"
        ).fetchall()
    except sqlite3.Error:
        rows = []
    for pid, price, observed in rows:
        h = hist.setdefault(pid, {"first": observed, "last_change": None,
                                  "prev": None})
        if h["prev"] is not None and price != h["prev"]:
            h["last_change"] = observed
        h["prev"] = price
    added = 0
    for r in db.execute(
            "SELECT pid, price_toman FROM basalam_products").fetchall():
        pid, price = r[0], r[1]
        h = hist.get(pid)
        cur = db.execute(
            "INSERT OR IGNORE INTO basalam_product_tracking"
            "(pid, first_seen_at, first_seen_source, last_seen_at,"
            " last_price_toman, last_price_change_at, price_baseline_at)"
            " VALUES(?,?,?,?,?,?,?)",
            (pid,
             h["first"] if h else BASELINE_DATE,
             "price_history" if h else "baseline_2026_12_20",
             _now_iso(), price,
             h["last_change"] if h else None,
             BASELINE_DATE))
        added += cur.rowcount
    return added


def take_snapshot(db, snapshot_date: str | None = None) -> dict:
    """One row per product per Tehran day; idempotent re-runs update
    the same day's row. Also maintains tracking (first-seen for new
    products, last price change). Returns counts."""
    ensure_schema(db)
    seed_tracking(db)
    day = snapshot_date or date.today().isoformat()
    now = _now_iso()
    products = db.execute(
        "SELECT pid, price_toman, original_price_toman, stock,"
        " sales_count, discount_pct, discount_ends, deleted_at"
        " FROM basalam_products").fetchall()
    new_products = price_changes = 0
    for r in products:
        status = "deleted" if r["deleted_at"] else "live"
        db.execute(
            "INSERT INTO basalam_daily_snapshots"
            "(pid, snapshot_date, price_toman, original_price_toman,"
            " stock, sales_count, discount_pct, discount_ends, status,"
            " captured_at) VALUES(?,?,?,?,?,?,?,?,?,?)"
            " ON CONFLICT(pid, snapshot_date) DO UPDATE SET"
            " price_toman=excluded.price_toman,"
            " original_price_toman=excluded.original_price_toman,"
            " stock=excluded.stock, sales_count=excluded.sales_count,"
            " discount_pct=excluded.discount_pct,"
            " discount_ends=excluded.discount_ends,"
            " status=excluded.status, captured_at=excluded.captured_at",
            (r["pid"], day, r["price_toman"], r["original_price_toman"],
             r["stock"], r["sales_count"], r["discount_pct"],
             r["discount_ends"], status, now))
        tr = db.execute(
            "SELECT last_price_toman FROM basalam_product_tracking"
            " WHERE pid=?", (r["pid"],)).fetchone()
        if tr is None:
            db.execute(
                "INSERT INTO basalam_product_tracking"
                "(pid, first_seen_at, first_seen_source, last_seen_at,"
                " last_price_toman, last_price_change_at,"
                " price_baseline_at) VALUES(?,?,?,?,?,NULL,?)",
                (r["pid"], day, "snapshot", now, r["price_toman"], day))
            new_products += 1
        else:
            changed = (tr[0] is not None
                       and r["price_toman"] is not None
                       and tr[0] != r["price_toman"])
            if changed:
                price_changes += 1
            db.execute(
                "UPDATE basalam_product_tracking SET last_seen_at=?,"
                " last_price_toman=?,"
                " last_price_change_at=CASE WHEN ? THEN ?"
                " ELSE last_price_change_at END WHERE pid=?",
                (now, r["price_toman"], 1 if changed else 0, day,
                 r["pid"]))
    db.commit()
    return {"date": day, "products": len(products),
            "new_products": new_products,
            "price_changes": price_changes}


def snapshot_dates(db) -> list[str]:
    try:
        return [r[0] for r in db.execute(
            "SELECT DISTINCT snapshot_date FROM basalam_daily_snapshots"
            " ORDER BY snapshot_date")]
    except sqlite3.Error:
        return []


# ------------------------------------------------------------------
# Shared query helpers (Basalam tables only)
# ------------------------------------------------------------------

def _live(db):
    return db.execute(
        "SELECT * FROM basalam_products WHERE deleted_at IS NULL"
    ).fetchall()


def _title_link(row) -> str:
    title = escape((row["title"] or "بدون عنوان").strip())
    url = row["url"] or f"https://basalam.com/p/{row['pid']}"
    return f"<b>{title}</b>\n• <a href=\"{escape(url, quote=True)}\">" \
           f"مشاهده در باسلام</a>"


def velocity_map(db, days: int = 7) -> dict:
    """pid -> sales per day from snapshots ({} until 2+ snapshots)."""
    dates = snapshot_dates(db)
    if len(dates) < 2:
        return {}
    latest = dates[-1]
    target = (date.fromisoformat(latest)
              - timedelta(days=days)).isoformat()
    earlier = max([d for d in dates if d <= target], default=dates[0])
    if earlier == latest:
        earlier = dates[-2]
    span = max(1, (date.fromisoformat(latest)
                   - date.fromisoformat(earlier)).days)
    out = {}
    for r in db.execute(
            "SELECT a.pid, a.sales_count AS now_sales,"
            " b.sales_count AS then_sales"
            " FROM basalam_daily_snapshots a"
            " JOIN basalam_daily_snapshots b ON b.pid=a.pid"
            " WHERE a.snapshot_date=? AND b.snapshot_date=?",
            (latest, earlier)):
        if r["now_sales"] is not None and r["then_sales"] is not None:
            out[r["pid"]] = max(0, r["now_sales"] - r["then_sales"]) / span
    return out


def stale_days(row_tracking, today: date) -> int:
    """Days since last observed price change (baseline-capped)."""
    ref = (row_tracking["last_price_change_at"]
           or row_tracking["price_baseline_at"] or BASELINE_DATE)
    ref_date = date.fromisoformat(str(ref)[:10])
    return max(0, (today - ref_date).days)


def overview(db, today: date | None = None) -> dict:
    today = today or date.today()
    r = db.execute(
        "SELECT COUNT(*) AS live,"
        " SUM(CASE WHEN COALESCE(sales_count,0)>0 THEN 1 ELSE 0 END)"
        " AS with_sales,"
        " SUM(COALESCE(sales_count,0)) AS total_sales,"
        " SUM(CASE WHEN stock=1 THEN 1 ELSE 0 END) AS stock_one,"
        " SUM(CASE WHEN COALESCE(discount_pct,0)>0"
        "  AND discount_ends IS NOT NULL"
        "  AND substr(discount_ends,1,10)<? THEN 1 ELSE 0 END)"
        " AS stale_discount"
        " FROM basalam_products WHERE deleted_at IS NULL",
        (today.isoformat(),)).fetchone()
    out = {
        "live": r["live"] or 0,
        "with_sales": r["with_sales"] or 0,
        "zero_sales": (r["live"] or 0) - (r["with_sales"] or 0),
        "total_sales": r["total_sales"] or 0,
        "stock_one": r["stock_one"] or 0,
        "stale_discount": r["stale_discount"] or 0,
        "snapshot_days": len(snapshot_dates(db)),
    }
    dates = snapshot_dates(db)
    if len(dates) >= 2:
        for label, ref in (("yesterday", dates[-2]),
                           ("week", dates[0] if len(dates) < 8
                            else dates[-8])):
            row = db.execute(
                "SELECT SUM(status='live') AS live,"
                " SUM(sales_count) AS sales"
                " FROM basalam_daily_snapshots WHERE snapshot_date=?",
                (ref,)).fetchone()
            out[f"live_{label}"] = row["live"]
            out[f"sales_{label}"] = row["sales"]
            out[f"ref_{label}"] = ref
    return out


def bestsellers(db, limit=5):
    return db.execute(
        "SELECT * FROM basalam_products WHERE deleted_at IS NULL"
        " AND COALESCE(sales_count,0)>0"
        " ORDER BY sales_count DESC, pid LIMIT ?", (limit,)).fetchall()


def trending(db, limit=5):
    vel = velocity_map(db)
    if not vel:
        return []
    rows = {r["pid"]: r for r in _live(db)}
    ranked = sorted(((v, pid) for pid, v in vel.items()
                     if v > 0 and pid in rows), reverse=True)
    return [(rows[pid], v) for v, pid in ranked[:limit]]


def zero_sales_top(db, limit=5):
    """Zero-sales, highest tied-up value first (stock x price)."""
    return db.execute(
        "SELECT *, COALESCE(stock,0)*COALESCE(price_toman,0) AS tied"
        " FROM basalam_products WHERE deleted_at IS NULL"
        " AND COALESCE(sales_count,0)=0"
        " ORDER BY tied DESC, pid LIMIT ?", (limit,)).fetchall()


_STALE_DAYS_SQL = (
    "CAST(julianday(?) - julianday(substr(COALESCE("
    "t.last_price_change_at, t.price_baseline_at),1,10)) AS INTEGER)")


def stale_price_rows(db, today=None, min_days=14, limit=5,
                     selling=None):
    today = today or date.today()
    cond = ""
    if selling is True:
        cond = " AND COALESCE(b.sales_count,0)>0"
    elif selling is False:
        cond = " AND COALESCE(b.sales_count,0)=0"
    total = db.execute(
        f"SELECT COUNT(*) FROM basalam_products b"
        f" JOIN basalam_product_tracking t ON t.pid=b.pid"
        f" WHERE b.deleted_at IS NULL{cond}"
        f" AND {_STALE_DAYS_SQL}>=?",
        (today.isoformat(), min_days)).fetchone()[0]
    rows = db.execute(
        f"SELECT b.pid, b.title, b.url, b.price_toman, b.sales_count,"
        f" b.stock, b.category_path,"
        f" {_STALE_DAYS_SQL} AS stale_d"
        f" FROM basalam_products b"
        f" JOIN basalam_product_tracking t ON t.pid=b.pid"
        f" WHERE b.deleted_at IS NULL{cond}"
        f" AND {_STALE_DAYS_SQL}>=?"
        f" ORDER BY stale_d DESC, COALESCE(b.sales_count,0) DESC, b.pid"
        f" LIMIT ?",
        (today.isoformat(), today.isoformat(), min_days, limit)
    ).fetchall()
    return [(r["stale_d"], r) for r in rows], total


def price_changes(db, limit=5):
    """Latest snapshot vs previous: (row, old, new, pct) biggest first.
    Falls back to price-history observations of the last 2 days."""
    dates = snapshot_dates(db)
    out = []
    if len(dates) >= 2:
        latest, prev = dates[-1], dates[-2]
        for r in db.execute(
                "SELECT b.*, a.price_toman AS new_price,"
                " c.price_toman AS old_price"
                " FROM basalam_daily_snapshots a"
                " JOIN basalam_daily_snapshots c ON c.pid=a.pid"
                " JOIN basalam_products b ON b.pid=a.pid"
                " WHERE a.snapshot_date=? AND c.snapshot_date=?"
                " AND a.price_toman IS NOT NULL"
                " AND c.price_toman IS NOT NULL"
                " AND a.price_toman<>c.price_toman",
                (latest, prev)):
            pct = (r["new_price"] - r["old_price"]) / r["old_price"] * 100 \
                if r["old_price"] else 0
            out.append((abs(pct), r, r["old_price"], r["new_price"], pct))
    out.sort(key=lambda x: -x[0])
    return [(r, old, new, pct) for _, r, old, new, pct in out[:limit]], \
        len(out)


def category_stats(db, limit=8):
    return db.execute(
        "SELECT COALESCE(category_path,'نامشخص') AS cat,"
        " COUNT(*) AS n, SUM(COALESCE(sales_count,0)) AS sales,"
        " SUM(CASE WHEN COALESCE(sales_count,0)=0 THEN 1 ELSE 0 END)"
        " AS zero"
        " FROM basalam_products WHERE deleted_at IS NULL"
        " GROUP BY cat ORDER BY n DESC LIMIT ?", (limit,)).fetchall()


def price_band_stats(db):
    return db.execute(
        "SELECT CASE WHEN price_toman<50000 THEN 'کمتر از ۵۰ هزار'"
        " WHEN price_toman<200000 THEN '۵۰ تا ۲۰۰ هزار'"
        " WHEN price_toman<500000 THEN '۲۰۰ تا ۵۰۰ هزار'"
        " ELSE 'بیش از ۵۰۰ هزار' END AS band,"
        " COUNT(*) AS n, SUM(COALESCE(sales_count,0)) AS sales,"
        " SUM(CASE WHEN COALESCE(sales_count,0)=0 THEN 1 ELSE 0 END)"
        " AS zero"
        " FROM basalam_products WHERE deleted_at IS NULL"
        " GROUP BY band ORDER BY MIN(price_toman)").fetchall()


def health_score(row, stale_d: int, velocity: float = 0.0) -> int:
    """Basalam-only 0..100; documented, deterministic."""
    score = 100
    sales = row["sales_count"] or 0
    if sales == 0:
        score -= 30
    elif sales < 3:
        score -= 12
    if stale_d >= 60:
        score -= 15
    elif stale_d >= 30:
        score -= 8
    stock = row["stock"]
    if stock is not None and stock <= 0:
        score -= 25
    elif stock == 1 and sales > 0:
        score -= 10
    if (row["discount_pct"] or 0) > 0 and row["discount_ends"] \
            and str(row["discount_ends"])[:10] < date.today().isoformat():
        score -= 10
    if not (row["review_count"] or 0):
        score -= 5
    if row["rating"] is not None and row["rating"] < 4:
        score -= 10
    if velocity > 0:
        score += 5
    return max(0, min(100, score))


def worst_health(db, limit=5, today=None):
    today = today or date.today()
    vel = velocity_map(db)
    rows = db.execute(
        "SELECT b.pid, b.title, b.url, b.price_toman, b.sales_count,"
        " b.stock, b.discount_pct, b.discount_ends, b.review_count,"
        " b.rating, t.last_price_change_at, t.price_baseline_at"
        " FROM basalam_products b"
        " JOIN basalam_product_tracking t ON t.pid=b.pid"
        " WHERE b.deleted_at IS NULL").fetchall()
    scored = []
    for r in rows:
        d = stale_days(r, today)
        scored.append((health_score(r, d, vel.get(r["pid"], 0)), d, r))
    scored.sort(key=lambda x: (x[0], -(x[2]["price_toman"] or 0),
                               x[2]["pid"]))
    return scored[:limit]


def newest_removed(db, limit=5):
    newest = db.execute(
        "SELECT b.*, t.first_seen_at FROM basalam_products b"
        " JOIN basalam_product_tracking t ON t.pid=b.pid"
        " WHERE b.deleted_at IS NULL"
        " AND t.first_seen_source='snapshot'"
        " ORDER BY t.first_seen_at DESC, b.pid DESC LIMIT ?",
        (limit,)).fetchall()
    removed = db.execute(
        "SELECT * FROM basalam_products WHERE deleted_at IS NOT NULL"
        " ORDER BY deleted_at DESC, pid DESC LIMIT ?",
        (limit,)).fetchall()
    return newest, removed


def data_quality(db, today=None) -> dict:
    today = today or date.today()
    ov = overview(db, today)
    return {
        **ov,
        "missing_price": db.execute(
            "SELECT COUNT(*) FROM basalam_products"
            " WHERE deleted_at IS NULL AND (price_toman IS NULL"
            " OR price_toman<=0)").fetchone()[0],
        "price_history_pids": db.execute(
            "SELECT COUNT(DISTINCT pid) FROM basalam_price_history"
        ).fetchone()[0] if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND"
            " name='basalam_price_history'").fetchone() else 0,
        "stock_alert_enabled": alert_type_enabled(db, "stock_cover"),
        "discount_alert_enabled": alert_type_enabled(
            db, "discount_ending"),
        "stock_note": _meta(db, "basalam_analytics_stock_note", ""),
        "discount_note": _meta(db, "basalam_analytics_discount_note",
                               ""),
    }


# ------------------------------------------------------------------
# Alerts: narrow candidates, dedupe/cooldown/ack, capped bundle
# ------------------------------------------------------------------

def _priority(row, severity: float) -> float:
    """Sales amount at risk x severity; never id order."""
    amount = (row["sales_count"] or 0) * (row["price_toman"] or 0)
    return round(severity * (1 + amount / 1_000_000), 3)


def alert_candidates(db, today=None) -> list[dict]:
    """Narrow immediate-alert candidates only. Broad conditions are
    deliberately absent here (aggregate counts in reports)."""
    today = today or date.today()
    out = []
    # price jump >=10% vs previous snapshot, product has sales
    changes, _ = price_changes(db, limit=100000)
    for row, old, new, pct in changes:
        if abs(pct) >= PRICE_JUMP_PCT and (row["sales_count"] or 0) > 0:
            out.append({
                "pid": row["pid"], "alert_type": "price_jump",
                "priority": _priority(row, abs(pct) / 10),
                "reason_fa": f"قیمت {fa_num(round(abs(pct)))}٪ "
                             f"{'افزایش' if pct > 0 else 'کاهش'} یافت",
                "evidence": {"old_price_toman": old,
                             "new_price_toman": new,
                             "pct": round(pct, 1),
                             "sales_count": row["sales_count"]},
                "row": row})
    # removed / out of stock, had sales (transition in snapshots)
    dates = snapshot_dates(db)
    if len(dates) >= 2:
        for r in db.execute(
                "SELECT b.* FROM basalam_daily_snapshots a"
                " JOIN basalam_daily_snapshots c ON c.pid=a.pid"
                " JOIN basalam_products b ON b.pid=a.pid"
                " WHERE a.snapshot_date=? AND c.snapshot_date=?"
                " AND c.status='live' AND a.status='deleted'"
                " AND COALESCE(b.sales_count,0)>0",
                (dates[-1], dates[-2])):
            out.append({
                "pid": r["pid"], "alert_type": "removed_with_sales",
                "priority": _priority(r, 3),
                "reason_fa": "کالای فروش‌دار حذف/ناموجود شد",
                "evidence": {"sales_count": r["sales_count"]},
                "row": r})
    # stock cover — only after live verification flag
    if alert_type_enabled(db, "stock_cover"):
        vel = velocity_map(db)
        for r in _live(db):
            v = vel.get(r["pid"], 0)
            if v > 0 and r["stock"] is not None \
                    and r["stock"] / v < 7:
                out.append({
                    "pid": r["pid"], "alert_type": "stock_cover",
                    "priority": _priority(r, 2),
                    "reason_fa": "موجودی با سرعت فروش فعلی کمتر از "
                                 "۷ روز دیگر تمام می‌شود",
                    "evidence": {"stock": r["stock"],
                                 "sales_per_day": round(v, 2),
                                 "days_cover": round(r["stock"] / v, 1)},
                    "row": r})
    # discount ending — only after data verified fresh/real
    if alert_type_enabled(db, "discount_ending"):
        horizon = (today + timedelta(days=2)).isoformat()
        for r in _live(db):
            ends = str(r["discount_ends"] or "")[:10]
            if (r["discount_pct"] or 0) > 0 \
                    and today.isoformat() <= ends <= horizon \
                    and (r["sales_count"] or 0) > 0:
                out.append({
                    "pid": r["pid"], "alert_type": "discount_ending",
                    "priority": _priority(r, 1),
                    "reason_fa": "تخفیف کالا حداکثر ۲ روز دیگر تمام "
                                 "می‌شود",
                    "evidence": {"discount_pct": r["discount_pct"],
                                 "discount_ends": ends,
                                 "sales_count": r["sales_count"]},
                    "row": r})
    out.sort(key=lambda c: -c["priority"])
    return out


def compute_alerts(db, today=None) -> dict:
    """Upsert candidates with dedupe/cooldown/ack rules and
    auto-resolve cleared state alerts. Does not send anything."""
    ensure_schema(db)
    today = today or date.today()
    now = _now_iso()
    candidates = alert_candidates(db, today)
    cand_keys = {(c["pid"], c["alert_type"]) for c in candidates}
    created = updated = suppressed = 0
    for c in candidates:
        existing = db.execute(
            "SELECT * FROM basalam_alerts WHERE pid=? AND alert_type=?"
            " AND deleted_at IS NULL ORDER BY id DESC LIMIT 1",
            (c["pid"], c["alert_type"])).fetchone()
        if existing and existing["status"] in ("new", "seen"):
            db.execute(
                "UPDATE basalam_alerts SET last_detected_at=?,"
                " priority_score=?, reason_fa=?, evidence_json=?"
                " WHERE id=?",
                (now, c["priority"], c["reason_fa"],
                 json.dumps(c["evidence"], ensure_ascii=False),
                 existing["id"]))
            updated += 1
            continue
        if existing:
            # cooldown after ack/resolve unless materially worse
            ref = existing["acked_at"] or existing["resolved_at"] \
                or existing["last_detected_at"]
            ref_date = date.fromisoformat(str(ref)[:10])
            snoozed = existing["snooze_until"] and \
                str(existing["snooze_until"])[:10] > today.isoformat()
            worse = c["priority"] >= 1.5 * max(
                existing["priority_score"] or 0, 0.001)
            if (snoozed or (today - ref_date).days < COOLDOWN_DAYS) \
                    and not worse:
                suppressed += 1
                continue
        db.execute(
            "INSERT INTO basalam_alerts(pid, alert_type, status,"
            " priority_score, reason_fa, evidence_json,"
            " first_detected_at, last_detected_at)"
            " VALUES(?,?,'new',?,?,?,?,?)",
            (c["pid"], c["alert_type"], c["priority"], c["reason_fa"],
             json.dumps(c["evidence"], ensure_ascii=False), now, now))
        created += 1
    # auto-resolve state alerts whose condition cleared
    resolved = 0
    for a in db.execute(
            "SELECT * FROM basalam_alerts WHERE status IN"
            " ('new','seen') AND deleted_at IS NULL").fetchall():
        if a["alert_type"] in STATE_ALERT_TYPES and \
                (a["pid"], a["alert_type"]) not in cand_keys:
            db.execute(
                "UPDATE basalam_alerts SET status='resolved',"
                " resolved_at=? WHERE id=?", (now, a["id"]))
            resolved += 1
    db.commit()
    return {"candidates": len(candidates), "created": created,
            "updated": updated, "suppressed": suppressed,
            "resolved": resolved}


def pending_alerts(db, status="new", page=0, page_size=5):
    total = db.execute(
        "SELECT COUNT(*) FROM basalam_alerts WHERE status=?"
        " AND deleted_at IS NULL", (status,)).fetchone()[0]
    rows = db.execute(
        "SELECT a.*, b.title, b.url, b.price_toman, b.sales_count"
        " FROM basalam_alerts a"
        " LEFT JOIN basalam_products b ON b.pid=a.pid"
        " WHERE a.status=? AND a.deleted_at IS NULL"
        " ORDER BY a.priority_score DESC, a.id"
        " LIMIT ? OFFSET ?", (status, page_size, page * page_size)
    ).fetchall()
    return rows, total


def ack_alert(db, alert_id: int, by: str) -> bool:
    now = _now_iso()
    snooze = (date.today() + timedelta(days=ACK_SNOOZE_DAYS)).isoformat()
    cur = db.execute(
        "UPDATE basalam_alerts SET status='seen', acked_at=?,"
        " acked_by=?, snooze_until=? WHERE id=? AND status='new'"
        " AND deleted_at IS NULL", (now, by, snooze, alert_id))
    db.commit()
    return cur.rowcount > 0


def _alert_block(i: int, a) -> str:
    title = escape((a["title"] or "بدون عنوان").strip())
    url = a["url"] or f"https://basalam.com/p/{a['pid']}"
    ev = {}
    try:
        ev = json.loads(a["evidence_json"] or "{}")
    except Exception:
        pass
    lines = [f"{fa_num(i)}. <b>{title}</b>",
             f"• {escape(a['reason_fa'])}"]
    if ev.get("old_price_toman") is not None:
        lines.append(
            f"• قیمت: {fmt_toman(ev['old_price_toman'])} ← "
            f"{fmt_toman(ev['new_price_toman'])}")
    if ev.get("stock") is not None:
        lines.append(
            f"• موجودی: {fa_num(ev['stock'])} — پوشش حدود "
            f"{fa_num(ev.get('days_cover'))} روز")
    if ev.get("discount_ends"):
        lines.append(
            f"• تخفیف {fa_num(ev.get('discount_pct'))}٪ تا "
            f"{fmt_jalali(ev['discount_ends'])}")
    if ev.get("sales_count") is not None:
        lines.append(f"• فروش ثبت‌شده: {fa_num(ev['sales_count'])}")
    lines.append(f"• <a href=\"{escape(url, quote=True)}\">"
                 f"مشاهده در باسلام</a>")
    return "\n".join(lines)


def build_alert_bundle(db, today=None):
    """(text, item_ids, overflow) or None. Enforces the cap: at most
    one bundle per day, at most 5 items, bounded length. Marks the
    bundle sent only when mark_sent() is called by the sender after
    a successful send."""
    ensure_schema(db)
    today = today or date.today()
    if db.execute("SELECT 1 FROM basalam_alert_bundles"
                  " WHERE bundle_date=?",
                  (today.isoformat(),)).fetchone():
        return None
    rows = db.execute(
        "SELECT a.*, b.title, b.url FROM basalam_alerts a"
        " LEFT JOIN basalam_products b ON b.pid=a.pid"
        " WHERE a.status='new' AND a.deleted_at IS NULL"
        " AND a.sent_bundle_date IS NULL"
        " AND (a.snooze_until IS NULL OR a.snooze_until<=?)"
        " ORDER BY a.priority_score DESC, a.id",
        (today.isoformat(),)).fetchall()
    if not rows:
        return None
    items = rows[:MAX_BUNDLE_ITEMS]
    overflow = len(rows) - len(items)
    lines = ["⚠️ <b>هشدارهای باسلام — جواهری مسیح</b>",
             f"{fmt_jalali(today.isoformat())} — "
             f"{fa_num(len(items))} مورد مهم‌تر:", ""]
    for i, a in enumerate(items, 1):
        lines.append(_alert_block(i, a))
        lines.append("")
    if overflow:
        lines.append(f"و {fa_num(overflow)} مورد دیگر در بخش "
                     f"«📊 تحلیل باسلام ← هشدارها» است.")
    text = "\n".join(lines).rstrip()
    assert len(text) <= BUNDLE_MAX_CHARS, len(text)
    return text, [a["id"] for a in items], overflow


def mark_bundle_sent(db, item_ids, overflow, today=None) -> None:
    today = today or date.today()
    now = _now_iso()
    db.execute(
        "INSERT OR REPLACE INTO basalam_alert_bundles"
        "(bundle_date, sent_at, item_count, overflow_count)"
        " VALUES(?,?,?,?)",
        (today.isoformat(), now, len(item_ids), overflow))
    for aid in item_ids:
        db.execute("UPDATE basalam_alerts SET sent_bundle_date=?"
                   " WHERE id=?", (today.isoformat(), aid))
    db.commit()


# ------------------------------------------------------------------
# Reports (bounded, count + top 5 / max 20)
# ------------------------------------------------------------------

def _bounded(lines: list[str], max_chars: int) -> str:
    text = "\n".join(lines).rstrip()
    while len(text) > max_chars and len(lines) > 3:
        lines.pop(-2 if lines[-1] == "" else -1)
        text = "\n".join(lines).rstrip()
    return text[:max_chars]


def morning_report(db, today=None) -> str:
    today = today or date.today()
    ov = overview(db, today)
    lines = ["🌅 <b>گزارش صبحگاهی باسلام — جواهری مسیح</b>",
             fmt_jalali(today.isoformat()), "",
             f"• کالای زنده: {fa_num(ov['live'])}"
             + (f" (دیروز {fa_num(ov['live_yesterday'])})"
                if ov.get("live_yesterday") is not None else ""),
             f"• فروش‌دار: {fa_num(ov['with_sales'])} — "
             f"بدون فروش: {fa_num(ov['zero_sales'])}",
             f"• مجموع فروش ثبت‌شده: {fa_num(ov['total_sales'])}"
             + (f" (تغییر نسبت به دیروز: "
                f"{fa_num(ov['total_sales'] - (ov['sales_yesterday'] or 0))})"
                if ov.get("sales_yesterday") is not None else ""),
             ""]
    lines.append("🏆 <b>پرفروش‌ترین‌ها</b>")
    for i, r in enumerate(bestsellers(db, 5), 1):
        lines.append(f"{fa_num(i)}. {escape((r['title'] or '').strip())}"
                     f" — فروش {fa_num(r['sales_count'])}، "
                     f"{fmt_toman(r['price_toman'])}")
    trend = trending(db, 5)
    lines += ["", "📈 <b>در حال رشد فروش</b>"]
    if trend:
        for i, (r, v) in enumerate(trend, 1):
            lines.append(
                f"{fa_num(i)}. {escape((r['title'] or '').strip())}"
                f" — حدود {fa_num(round(v, 1))} فروش در روز")
    else:
        lines.append("سرعت فروش از اسنپ‌شات‌های روزانه ساخته می‌شود؛ "
                     "هنوز داده کافی جمع نشده است.")
    changes, n_changes = price_changes(db, 5)
    lines += ["", f"💱 <b>تغییر قیمت دیروز</b> "
                  f"({fa_num(n_changes)} کالا)"]
    if changes:
        for i, (r, old, new, pct) in enumerate(changes, 1):
            lines.append(
                f"{fa_num(i)}. {escape((r['title'] or '').strip())}"
                f" — {fmt_toman(old)} ← {fmt_toman(new)} "
                f"({fa_num(round(pct))}٪)")
    else:
        lines.append("تغییر قیمتی ثبت نشده است.")
    stale_top, n_stale = stale_price_rows(db, today, 14, 5)
    lines += ["", f"🧊 <b>قیمت راکد</b> — {fa_num(n_stale)} کالا دست‌کم "
                  f"۱۴ روز بدون تغییر قیمت "
                  f"(مبنا: از {BASELINE_FA} بدون تغییر)"]
    for i, (d, r) in enumerate(stale_top, 1):
        lines.append(f"{fa_num(i)}. {escape((r['title'] or '').strip())}"
                     f" — {fa_num(d)} روز، {fmt_toman(r['price_toman'])}،"
                     f" فروش {fa_num(r['sales_count'] or 0)}")
    _, n_alerts = pending_alerts(db, "new", 0, 1)
    lines += ["", f"⚠️ هشدار جدید بررسی‌نشده: {fa_num(n_alerts)} "
                  f"(در بخش «📊 تحلیل باسلام ← هشدارها»)",
              f"کیفیت داده: موجودی «۱» برای {fa_num(ov['stock_one'])} "
              f"کالا، تخفیف کهنه برای {fa_num(ov['stale_discount'])} "
              f"کالا — این‌ها هشدار تکی نمی‌گیرند."]
    return _bounded(lines, MORNING_MAX_CHARS)


def weekly_report(db, today=None) -> str:
    today = today or date.today()
    ov = overview(db, today)
    items: list[str] = []
    seen: set[int] = set()
    for score, d, r in worst_health(db, 10, today):
        if r["pid"] in seen:
            continue
        seen.add(r["pid"])
        items.append(
            f"{escape((r['title'] or '').strip())} — امتیاز سلامت "
            f"{fa_num(score)}، فروش {fa_num(r['sales_count'] or 0)}، "
            f"قیمت {fa_num(d)} روز راکد، {fmt_toman(r['price_toman'])}")
    stale_top, n_stale = stale_price_rows(db, today, 30, 5,
                                          selling=False)
    for d, r in stale_top:
        if r["pid"] in seen or len(items) >= MAX_WEEKLY_ITEMS:
            continue
        seen.add(r["pid"])
        items.append(
            f"{escape((r['title'] or '').strip())} — قیمت "
            f"{fa_num(d)} روز راکد و بدون فروش؛ کاندید تخفیف/بازبینی "
            f"قیمت، {fmt_toman(r['price_toman'])}")
    for r in zero_sales_top(db, 5):
        if r["pid"] in seen or len(items) >= MAX_WEEKLY_ITEMS:
            continue
        seen.add(r["pid"])
        items.append(
            f"{escape((r['title'] or '').strip())} — بدون فروش، "
            f"موجودی {fa_num(r['stock'] or 0)}، "
            f"{fmt_toman(r['price_toman'])}")
    items = items[:MAX_WEEKLY_ITEMS]
    lines = ["🗓 <b>گزارش هفتگی باسلام — جواهری مسیح</b>",
             fmt_jalali(today.isoformat()), "",
             f"• کالای زنده: {fa_num(ov['live'])} — بدون فروش: "
             f"{fa_num(ov['zero_sales'])} — مجموع فروش ثبت‌شده: "
             f"{fa_num(ov['total_sales'])}",
             f"• قیمت راکد دست‌کم ۳۰ روز و بدون فروش: "
             f"{fa_num(n_stale)} کالا (مبنا از {BASELINE_FA})",
             "", f"🎯 <b>لیست اقدام هفته</b> "
                 f"({fa_num(len(items))} مورد مهم‌تر)"]
    for i, item in enumerate(items, 1):
        lines.append(f"{fa_num(i)}. {item}")
    lines += ["", "جزئیات و فهرست کامل در بخش «📊 تحلیل باسلام» است."]
    return _bounded(lines, WEEKLY_MAX_CHARS)


def daily_run(db, today=None) -> dict:
    """Background daily job: snapshot -> alert compute. Sending is
    the scheduler's job (bundle cap enforced in build_alert_bundle)."""
    snap = take_snapshot(db, (today or date.today()).isoformat())
    alerts = compute_alerts(db, today)
    return {"snapshot": snap, "alerts": alerts}
