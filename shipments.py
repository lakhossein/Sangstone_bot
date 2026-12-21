"""Shipment (محموله) model — v1.19.0, seller approved 2026-12-22.

Two distinct Digikala concepts share the name:
- warehouse_delivery: a package the seller builds from confirmed
  order items and delivers to a Digikala warehouse. Package rows
  aggregate by variant (dkpc/delivered_count) with NO order_id; one
  package carries items of many orders and one order's items can
  split across packages. The commitment deadline lives on the order
  item, not the package.
- customer_parcel: grouping of one order's items shipped to the
  customer; history items carry an explicit shipment_id + serials.

Allocation of warehouse units to order items is therefore DERIVED,
never explicit: FIFO by commitment date (processed history first,
their units sit in the same packages), a package only covers orders
created before its received_at, and an order counts delivered only
on full coverage (v1.18.3 rule, unchanged). Every allocation row
records its method and confidence; when several orders could own a
variant's units the row is flagged ambiguous instead of pretending
certainty. Partial coverage is recorded as fifo_partial so the
uncovered remainder is visible for the deadline alert, but it never
marks an order delivered.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import Counter
from datetime import datetime, timezone

CANON_DDL = """
CREATE TABLE IF NOT EXISTS dk_shipments(
  shipment_id TEXT PRIMARY KEY,
  shipment_type TEXT NOT NULL,
  external_number TEXT,
  status_key TEXT, status_title TEXT,
  warehouse_title TEXT, delivery_type TEXT,
  order_id INTEGER REFERENCES dk_orders(order_id),
  created_at TEXT, delivered_at TEXT, received_at TEXT,
  shipped_at TEXT, tracking_code TEXT, serials_json TEXT,
  source TEXT, raw_hash TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_shipments_type_status
  ON dk_shipments(shipment_type, status_key);
CREATE INDEX IF NOT EXISTS idx_dk_shipments_order
  ON dk_shipments(order_id);
CREATE TABLE IF NOT EXISTS dk_shipment_items(
  id INTEGER PRIMARY KEY,
  shipment_id TEXT NOT NULL REFERENCES dk_shipments(shipment_id),
  order_id INTEGER, order_item_id TEXT,
  variant_id TEXT, dkp TEXT, product_title TEXT,
  quantity INTEGER NOT NULL DEFAULT 0,
  allocated_quantity INTEGER NOT NULL DEFAULT 0,
  allocation_method TEXT NOT NULL,
  confidence TEXT NOT NULL DEFAULT 'derived',
  ambiguous INTEGER NOT NULL DEFAULT 0,
  serials_json TEXT, source TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_shipment_items_shipment
  ON dk_shipment_items(shipment_id);
CREATE INDEX IF NOT EXISTS idx_dk_shipment_items_order
  ON dk_shipment_items(order_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_dk_shipment_items_unique
  ON dk_shipment_items(shipment_id, COALESCE(order_id,-1),
     COALESCE(order_item_id,''), COALESCE(variant_id,''),
     allocation_method) WHERE deleted_at IS NULL;
"""

BOT_DDL = """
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
"""

# Full Digikala status set, labels exactly as panel/API wording.
# Warehouse packages: panel meta_data.filters.package_statuses
# (live-verified 2026-12-22) + "error" from the Seller API spec
# enum (new/received/partially_received/rejected/error/deleted),
# which the panel filter list omits. Customer parcels derive from
# /orders/history order_type enum (processed/returned/canceled)
# with live status_title wording.
SHIPMENT_STATUS_FILTERS = [
    ("new", "اماده ارسال/تحویل", "warehouse_delivery"),
    ("received", "دریافت شده", "warehouse_delivery"),
    ("partially_received", "دریافت ناقص", "warehouse_delivery"),
    ("rejected", "دریافت نشده", "warehouse_delivery"),
    ("error", "خطا", "warehouse_delivery"),
    ("deleted", "حذف شده", "warehouse_delivery"),
    ("processed", "فروخته‌شده", "customer_parcel"),
    ("canceled", "لغوشده", "customer_parcel"),
    ("returned", "مرجوعی", "customer_parcel"),
]
SHIPMENT_STATUS_FA = {k: fa for k, fa, _t in SHIPMENT_STATUS_FILTERS}
SHIPMENT_STATUS_FA["awaiting_shipment"] = "در انتظار ارسال"


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def ensure_canonical_schema(con: sqlite3.Connection) -> None:
    con.executescript(CANON_DDL)


def ensure_bot_schema(con: sqlite3.Connection) -> None:
    con.executescript(BOT_DDL)


def allocate_warehouse_units(open_by: dict, hist_by: dict,
                             received_packages: list[dict]):
    """Explicit FIFO allocation of received package units to orders.

    Returns (delivered_order_ids, allocations, uncovered) where
    allocations are dicts per (package, order, variant) take and
    uncovered maps (order_id, variant_id) -> units still missing for
    open orders. Delivered semantics identical to v1.18.3
    derive_warehouse_received: processed first, full coverage only.
    """
    # pool[variant] = list of [received_at, units_left, package_id]
    pool: dict[str, list] = {}
    pkg_units: dict[tuple, int] = {}
    for pkg in received_packages:
        recv = str(pkg.get("received_at") or "")
        pid = str(pkg.get("package_id") or "")
        for row in pkg.get("products") or []:
            vid = str(row.get("variant_id") or "")
            units = int(row.get("delivered_count") or 0)
            if vid and units > 0:
                pool.setdefault(vid, []).append([recv, units, pid])
                pkg_units[(pid, vid)] = pkg_units.get((pid, vid), 0) + units
    for entries in pool.values():
        entries.sort(key=lambda e: e[0])

    # Candidate orders per variant (for ambiguity flag): if more than
    # one order could own the units, allocation is a FIFO derivation,
    # not a fact.
    candidates: dict[str, set] = {}
    for by in (hist_by, open_by):
        for oid, items in by.items():
            for i in items:
                vid = str(i.get("product_variant_id") or "")
                if vid:
                    candidates.setdefault(vid, set()).add(str(oid))

    allocations: list[dict] = []

    def _need(items) -> Counter:
        need = Counter()
        for i in items:
            vid = str(i.get("product_variant_id") or "")
            if vid:
                need[vid] += int(i.get("quantity") or 1)
        return need

    def _take(oid, items, created_at, method):
        """Consume pool units for this order; record allocations.
        Returns units still missing per variant ({} when full)."""
        need = _need(items)
        titles = {}
        item_ids = {}
        for i in items:
            vid = str(i.get("product_variant_id") or "")
            titles.setdefault(vid, i.get("product_title") or "")
            if i.get("order_item_id"):
                item_ids.setdefault(vid, str(i["order_item_id"]))
        missing = {}
        for vid, qty in need.items():
            left = qty
            for entry in pool.get(vid, []):
                if left <= 0:
                    break
                if created_at and entry[0] and created_at > entry[0]:
                    continue
                take = min(entry[1], left)
                if take <= 0:
                    continue
                entry[1] -= take
                left -= take
                amb = 1 if len(candidates.get(vid, ())) > 1 else 0
                allocations.append({
                    "shipment_id": entry[2], "order_id": str(oid),
                    "order_item_id": item_ids.get(vid),
                    "variant_id": vid, "product_title": titles.get(vid, ""),
                    "quantity": qty, "allocated_quantity": take,
                    "allocation_method": method,
                    "confidence": "certain" if not amb else "derived",
                    "ambiguous": amb,
                })
            if left > 0:
                missing[vid] = left
        return missing

    def _avail(vid, created_at):
        return sum(u for recv, u, _ in pool.get(vid, [])
                   if not created_at or not recv or created_at <= recv)

    def _full(items, created_at):
        need = _need(items)
        return bool(need) and all(
            _avail(vid, created_at) >= qty for vid, qty in need.items())

    # Pass 1: full-coverage allocation, processed history first.
    for oid, items in hist_by.items():
        if any((i.get("status") or "") == "processed" for i in items):
            created = str(items[0].get("order_created_at") or "")
            if _full(items, created):
                _take(oid, items, created, "fifo_commitment")
    delivered = set()
    open_sorted = sorted(open_by, key=lambda o: (
        str(open_by[o][0].get("commitment_date") or "9999"),
        str(open_by[o][0].get("order_created_at") or ""), str(o)))
    for oid in open_sorted:
        items = open_by[oid]
        created = str(items[0].get("order_created_at") or "")
        if _full(items, created):
            _take(oid, items, created, "fifo_commitment")
            delivered.add(oid)
    # Pass 2: partial allocation of what remains, so uncovered
    # remainders are explicit. Never marks an order delivered.
    uncovered: dict[tuple, int] = {}
    for oid in open_sorted:
        if oid in delivered:
            continue
        items = open_by[oid]
        created = str(items[0].get("order_created_at") or "")
        missing = _take(oid, items, created, "fifo_partial")
        for vid, left in missing.items():
            uncovered[(str(oid), vid)] = left
    # Remainder units belong to no known order: record, don't guess.
    allocated_pkg: Counter = Counter()
    for a in allocations:
        allocated_pkg[(a["shipment_id"], a["variant_id"])] += \
            a["allocated_quantity"]
    for (pid, vid), units in sorted(pkg_units.items()):
        left = units - allocated_pkg.get((pid, vid), 0)
        if left > 0:
            allocations.append({
                "shipment_id": pid, "order_id": None,
                "order_item_id": None, "variant_id": vid,
                "product_title": "", "quantity": units,
                "allocated_quantity": left,
                "allocation_method": "unallocated",
                "confidence": "unknown", "ambiguous": 1,
            })
    return delivered, allocations, uncovered


def _hash(obj) -> str:
    return hashlib.sha256(
        json.dumps(obj, sort_keys=True, ensure_ascii=False,
                   default=str).encode()).hexdigest()[:16]


def sync_shipments_canonical(con: sqlite3.Connection, packages: list[dict],
                             history_items: list[dict],
                             allocations: list[dict],
                             bot_db: str | None = None,
                             packages_complete: bool = True) -> dict:
    """Upsert warehouse packages + customer parcels + allocations
    into canonical. Returns counts and status-change events emitted.
    Packages list is complete (paged), so missing warehouse rows are
    soft-deleted; customer parcels accumulate from history and are
    never pruned. Allocation rows are recomputed each refresh:
    previous derived rows are soft-deleted and replaced, explicit
    parcel rows are upserted."""
    ensure_canonical_schema(con)
    now = _now()
    old = {r[0]: r[1] for r in con.execute(
        "SELECT shipment_id,status_key FROM dk_shipments"
        " WHERE deleted_at IS NULL")}
    events = []
    seen_wh = set()
    for p in packages:
        sid = str(p.get("package_id") or "")
        if not sid:
            continue
        seen_wh.add(sid)
        status = str(p.get("status") or "")
        con.execute(
            "INSERT INTO dk_shipments(shipment_id,shipment_type,"
            "external_number,status_key,status_title,warehouse_title,"
            "delivery_type,order_id,created_at,delivered_at,received_at,"
            "shipped_at,tracking_code,serials_json,source,raw_hash,"
            "fetched_at,deleted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)"
            " ON CONFLICT(shipment_id) DO UPDATE SET"
            " external_number=excluded.external_number,"
            " status_key=excluded.status_key,"
            " status_title=excluded.status_title,"
            " warehouse_title=excluded.warehouse_title,"
            " delivery_type=excluded.delivery_type,"
            " created_at=excluded.created_at,"
            " received_at=excluded.received_at,"
            " source=excluded.source, raw_hash=excluded.raw_hash,"
            " fetched_at=excluded.fetched_at, deleted_at=NULL",
            (sid, "warehouse_delivery", str(p.get("package_number") or ""),
             status, str(p.get("status_title") or ""),
             str(p.get("warehouse") or ""),
             str(p.get("delivery_type") or ""), None,
             str(p.get("created_at") or "") or None, None,
             str(p.get("received_at") or "") or None, None, None, None,
             "digikala-packages", _hash(p), now))
        if sid not in old:
            events.append(("shipment_created", sid, status))
        elif old[sid] != status:
            events.append(("shipment_status", sid, status))
            if status == "received":
                events.append(("shipment_received", sid, status))
    if seen_wh and packages_complete:
        marks = ",".join("?" * len(seen_wh))
        con.execute(
            f"UPDATE dk_shipments SET deleted_at=? WHERE"
            f" shipment_type='warehouse_delivery' AND deleted_at IS NULL"
            f" AND shipment_id NOT IN ({marks})",
            (now, *sorted(seen_wh)))
    # Customer parcels from history items (explicit shipment_id).
    parcels: dict[str, dict] = {}
    for h in history_items:
        sid = str(h.get("shipment_id") or "")
        if not sid:
            continue
        par = parcels.setdefault(sid, {
            "order_id": str(h.get("order_id") or ""),
            "status": str(h.get("order_status") or h.get("status") or ""),
            "status_title": str(h.get("order_status_title") or ""),
            "warehouse": "", "shipped_at": "", "items": []})
        serials = h.get("serials") or []
        for s in serials:
            if isinstance(s, dict):
                if s.get("warehouse_title") and not par["warehouse"]:
                    par["warehouse"] = str(s["warehouse_title"])
                sa = str(s.get("order_shipped_at") or "")
                if sa and (not par["shipped_at"] or sa < par["shipped_at"]):
                    par["shipped_at"] = sa
        par["items"].append(h)
    for sid, par in parcels.items():
        try:
            oid = int(par["order_id"])
        except (TypeError, ValueError):
            oid = None
        # FK: only link when the order row exists in canonical.
        if oid is not None and not con.execute(
                "SELECT 1 FROM dk_orders WHERE order_id=?",
                (oid,)).fetchone():
            oid = None
        con.execute(
            "INSERT INTO dk_shipments(shipment_id,shipment_type,"
            "external_number,status_key,status_title,warehouse_title,"
            "delivery_type,order_id,created_at,delivered_at,received_at,"
            "shipped_at,tracking_code,serials_json,source,raw_hash,"
            "fetched_at,deleted_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)"
            " ON CONFLICT(shipment_id) DO UPDATE SET"
            " status_key=excluded.status_key,"
            " status_title=excluded.status_title,"
            " warehouse_title=excluded.warehouse_title,"
            " order_id=excluded.order_id,"
            " shipped_at=excluded.shipped_at,"
            " source=excluded.source, raw_hash=excluded.raw_hash,"
            " fetched_at=excluded.fetched_at, deleted_at=NULL",
            (sid, "customer_parcel", sid, par["status"],
             par["status_title"], par["warehouse"], "digikala", oid,
             None, None, None, par["shipped_at"] or None, None, None,
             "digikala-history", _hash(par["items"]), now))
        if sid not in old:
            events.append(("shipment_created", sid, par["status"]))
        elif old[sid] != par["status"]:
            events.append(("shipment_status", sid, par["status"]))
    # Allocation rows: replace derived set wholesale each refresh.
    if allocations:
        con.execute(
            "UPDATE dk_shipment_items SET deleted_at=? WHERE deleted_at"
            " IS NULL AND allocation_method IN"
            " ('fifo_commitment','fifo_partial','unallocated')", (now,))
    for a in allocations:
        oid = None
        if a.get("order_id"):
            try:
                oid = int(a["order_id"])
            except (TypeError, ValueError):
                oid = None
        con.execute(
            "INSERT INTO dk_shipment_items(shipment_id,order_id,"
            "order_item_id,variant_id,dkp,product_title,quantity,"
            "allocated_quantity,allocation_method,confidence,ambiguous,"
            "serials_json,source,fetched_at,deleted_at)"
            " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
            (a["shipment_id"], oid, a.get("order_item_id"),
             a.get("variant_id"), a.get("dkp"),
             a.get("product_title") or "", int(a.get("quantity") or 0),
             int(a.get("allocated_quantity") or 0),
             a["allocation_method"], a.get("confidence") or "derived",
             int(a.get("ambiguous") or 0), None,
             "fifo-allocation", now))
    # Explicit parcel items.
    for sid, par in parcels.items():
        for h in par["items"]:
            vid = str(h.get("product_variant_id") or "")
            oid = None
            try:
                oid = int(par["order_id"])
            except (TypeError, ValueError):
                pass
            serials = json.dumps(h.get("serials") or [],
                                 ensure_ascii=False)
            con.execute(
                "INSERT INTO dk_shipment_items(shipment_id,order_id,"
                "order_item_id,variant_id,dkp,product_title,quantity,"
                "allocated_quantity,allocation_method,confidence,"
                "ambiguous,serials_json,source,fetched_at,deleted_at)"
                " VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)"
                " ON CONFLICT(shipment_id,COALESCE(order_id,-1),"
                "COALESCE(order_item_id,''),COALESCE(variant_id,''),"
                "allocation_method) WHERE deleted_at IS NULL"
                " DO UPDATE SET quantity=excluded.quantity,"
                " allocated_quantity=excluded.allocated_quantity,"
                " product_title=excluded.product_title,"
                " serials_json=excluded.serials_json,"
                " fetched_at=excluded.fetched_at",
                (sid, oid, str(h.get("order_item_id") or "") or None,
                 vid, None, h.get("product_title") or "",
                 int(h.get("quantity") or 1),
                 int(h.get("quantity") or 1), "explicit", "certain", 0,
                 serials, "digikala-history", now))
    con.commit()
    # Monitoring events (best effort, never blocks sync).
    try:
        from eventlog import log_event
        for ev, sid, status in events:
            log_event("order", ev, entity=sid, outcome=status,
                      detail={"status": status, "shipment_id": sid},
                      bot_db=bot_db)
    except Exception:
        pass
    counts = {
        "shipments": con.execute(
            "SELECT count(*) FROM dk_shipments WHERE deleted_at IS NULL"
        ).fetchone()[0],
        "shipment_items": con.execute(
            "SELECT count(*) FROM dk_shipment_items"
            " WHERE deleted_at IS NULL").fetchone()[0],
        "events": len(events),
    }
    return counts


def materialize_shipments_to_bot(bot: sqlite3.Connection,
                                 canon: sqlite3.Connection) -> dict:
    """Canonical -> bot deterministic materialization (replace set)."""
    ensure_canonical_schema(canon)
    ensure_bot_schema(bot)
    bot.execute("DELETE FROM shipment_items")
    bot.execute("DELETE FROM shipments")
    cols = ("shipment_id,shipment_type,external_number,status_key,"
            "status_title,warehouse_title,delivery_type,order_id,"
            "created_at,delivered_at,received_at,shipped_at,"
            "tracking_code,serials_json,source,fetched_at,deleted_at")
    rows = canon.execute(
        f"SELECT {cols} FROM dk_shipments WHERE deleted_at IS NULL"
    ).fetchall()
    bot.executemany(
        f"INSERT INTO shipments({cols}) VALUES"
        f"({','.join('?' * len(cols.split(',')))})",
        [tuple(str(r[7]) if i == 7 and r[7] is not None else r[i]
               for i in range(len(r))) for r in rows])
    icols = ("shipment_id,order_id,order_item_id,variant_id,dkp,"
             "product_title,quantity,allocated_quantity,"
             "allocation_method,confidence,ambiguous,serials_json,"
             "source,fetched_at,deleted_at")
    irows = canon.execute(
        f"SELECT {icols} FROM dk_shipment_items WHERE deleted_at IS NULL"
    ).fetchall()
    bot.executemany(
        f"INSERT INTO shipment_items({icols}) VALUES"
        f"({','.join('?' * len(icols.split(',')))})",
        [tuple(str(r[1]) if i == 1 and r[1] is not None else r[i]
               for i in range(len(r))) for r in irows])
    bot.commit()
    return {"shipments": len(rows), "shipment_items": len(irows)}


def backfill_from_raw(con: sqlite3.Connection,
                      bot_db: str | None = None) -> dict:
    """Backfill parcels/packages from canonical source_raw payloads
    (no panel call). Warehouse allocation needs order items, which
    the refresh recomputes; here only shipment rows + explicit
    parcel items are restored."""
    ensure_canonical_schema(con)
    packages, history = [], []
    for entity, payload in con.execute(
            "SELECT entity,payload_json FROM source_raw WHERE entity IN"
            " ('package','order_history') ORDER BY fetched_at"):
        try:
            d = json.loads(payload)
        except Exception:
            continue
        if entity == "package":
            st = d.get("status") or {}
            packages.append({
                "package_id": str(d.get("package_id") or ""),
                "package_number": d.get("package_number") or "",
                "status": st.get("key") or "",
                "status_title": st.get("title") or "",
                "delivery_type": (d.get("delivery_type") or {}).get(
                    "title") or "",
                "warehouse": (d.get("warehouse") or {}).get("title") or "",
                "created_at": d.get("created_at") or "",
                "received_at": d.get("received_at") or "",
            })
        else:
            st = d.get("order_status") or {}
            history.append({
                "order_id": str(d.get("order_id") or ""),
                "shipment_id": str(d.get("shipment_id") or ""),
                "product_variant_id": str(
                    d.get("product_variant_id") or ""),
                "product_title": d.get("product_variant_title") or "",
                "quantity": int(d.get("quantity") or 1),
                "order_status": st.get("key") or "",
                "order_status_title": st.get("title") or "",
                "serials": d.get("serials") or [],
            })
    # Latest payload per package wins.
    by_id = {p["package_id"]: p for p in packages if p["package_id"]}
    return sync_shipments_canonical(
        con, list(by_id.values()), history, [], bot_db=bot_db,
        packages_complete=False)
