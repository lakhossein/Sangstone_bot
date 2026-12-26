"""v1.15.0: bot reads catalog/mapping/photos from canonical.db (schema v4).
v1.15.2 root fix (seller 2026-12-20 «الآن همچنان در ربات آونتورین
تطبیق نداره!»): canonical DKPs carry the 'DKP-' prefix, every bot
table stores the bare number. The v1.15.0 sync compared/inserted the
prefixed form, so basalam_map rows never joined (order Basalam info
and purchase price stayed empty) and the seed-based reconcile deleted
them again each round, reverting the catalog to the stale seed.
All comparisons/inserts here now normalize to the bare number, stale
soft-delete rows are de-duplicated, and a manual match only survives
canonical sync while its pid AND dkp are still free in canonical
(unsynced bot match); a conflicting manual row is stale — canonical,
which already absorbed it or superseded it by a seller decision,
wins.

Bot tables digikala_catalog / basalam_map / basalam_catalog /
digikala_image_urls are deterministic materializations of the canonical
DB. Soft-delete rule (seller 2026-12-20): stale rows are NEVER hard
deleted — catalog rows are flagged not_in_panel, stale map rows move to
basalam_map_soft_deleted with reason/keeper. Operational bot data
(users, procurement, flows) stays bot-local. Missing canonical DB =
no-op (bot keeps working on its last materialization).

v1.16.4 (seller 2026-12-21 «همه رو با هم سینک کن»): the bot 15-min
panel scan used to write digikala_catalog directly while canonical
snapshotted 4x/day, so the bot ran 146 products ahead of canonical.
Now the scan writes THROUGH canonical (push_panel_catalog) and the
bot catalog is only a materialization of canonical; sync_canonical_
to_bot hides bot completed rows canonical does not hold, and
sync_health() proves per-status count equality after every refresh.
Sync failure keeps the last complete materialization and is logged
loudly — never silent divergence.

v1.16.9: a manual match to a Basalam pid missing from canonical
basalam_products (catalog snapshot lag, e.g. pid 12866628 on
2026-12-21) was silently skipped by match completion, leaving bot
1,973 vs canonical 1,972. Completion now fetches the product live
from Basalam, verifies vendor javaheri_masih, inserts product +
photos + attributes + purchase price in an FK-checked savepoint,
then completes the match; fetch/vendor failure is a loud
bidirectional_error (sync_health alert), never a silent skip."""
from __future__ import annotations
import logging, os, sqlite3
from pathlib import Path
from urllib.parse import quote
from dbconn import connect_sync
logger = logging.getLogger(__name__)

# bare-number normalization for a bot-side dkp column/expression
def _bare(expr: str) -> str:
    return (f"CASE WHEN {expr} LIKE 'DKP-%' THEN substr({expr},5) "
            f"ELSE {expr} END")

def readonly_uri(path) -> str:
    """SQLite read-only URI for a filesystem path (v1.16.6).

    The path must be percent-escaped and the connection opened
    with uri=True: an unescaped path containing '?', '#' or '%'
    (or a plain connect() of a 'file:...?mode=ro' string, which
    treats the URI as a literal filename) fails or opens the
    wrong file in test environments."""
    return "file:" + quote(str(Path(path).resolve())) + "?mode=ro"


def canonical_path() -> Path:
    return Path(os.environ.get(
        "CANONICAL_DB_PATH",
        str(Path(__file__).resolve().parent / "data/canonical.db")))

# ---- v1.16.9: live Basalam fetch for manual-match pids missing
# from canonical basalam_products ----
def _rial_to_toman(value) -> int:
    try:
        return int(round(float(value or 0) / 10))
    except (TypeError, ValueError):
        return 0


def _photo_urls(data: dict) -> list[str]:
    urls = []
    photos = data.get("photos") or []
    if isinstance(photos, dict):
        photos = [photos]
    for photo in photos:
        url = ""
        if isinstance(photo, str):
            url = photo
        elif isinstance(photo, dict):
            for key in ("large", "medium", "original", "url", "src"):
                v = photo.get(key)
                if isinstance(v, str) and v:
                    url = v
                    break
                if isinstance(v, dict) and (v.get("url") or v.get("src")):
                    url = str(v.get("url") or v.get("src"))
                    break
        if url and url not in urls:
            urls.append(url)
    return urls


def _attribute_pairs(data: dict) -> list[tuple[str, str]]:
    pairs = []
    raw = data.get("attributes")
    if isinstance(raw, dict):
        raw = [{"key": k, "value": v} for k, v in raw.items()]
    for a in raw or []:
        if not isinstance(a, dict):
            continue
        name = str(a.get("key") or a.get("name") or a.get("title") or "").strip()
        value = a.get("value")
        if value is None:
            value = a.get("selected_values") or a.get("selected_values_list")
        if isinstance(value, (list, tuple)):
            value = "، ".join(str(x) for x in value)
        value = str(value or "").strip()
        if name and value and (name, value) not in pairs:
            pairs.append((name, value))
    return pairs


def parse_basalam_payload(payload, pid: int) -> dict:
    """Normalize a live Basalam product payload for canonical insert.
    Prices arrive in Rial; canonical stores Toman + purchase Rial."""
    if not isinstance(payload, dict):
        raise ValueError(f"basalam pid {pid}: payload not an object")
    data = payload
    for key in ("data", "product", "result"):
        nested = data.get(key)
        if isinstance(nested, dict) and (nested.get("title") or nested.get("price")):
            data = nested
            break
    title = str(data.get("title") or data.get("name") or "").strip()
    if not title:
        raise ValueError(f"basalam pid {pid}: no title in payload")
    vendor = data.get("vendor") if isinstance(data.get("vendor"), dict) else {}
    nested_v = vendor.get("vendor") if isinstance(vendor.get("vendor"), dict) else {}
    vendor_id = str(vendor.get("identifier") or nested_v.get("identifier") or "")
    price_toman = _rial_to_toman(data.get("price"))
    original_toman = _rial_to_toman(
        data.get("primary_price") or data.get("original_price")
        or data.get("price"))
    discount = data.get("discount") if isinstance(data.get("discount"), dict) else {}
    category = data.get("category") if isinstance(data.get("category"), dict) else {}
    unit_type = data.get("unit_type") if isinstance(data.get("unit_type"), dict) else {}
    status = data.get("status") if isinstance(data.get("status"), dict) else {}
    try:
        stock = int(float(data.get("inventory") or data.get("stock") or 0))
    except (TypeError, ValueError):
        stock = 0
    return {
        "pid": int(pid), "vendor": vendor_id, "title": title,
        "price_toman": price_toman,
        "original_price_toman": original_toman,
        # purchase = 70% of undiscounted, Rial, nearest 100
        "purchase_price_rial": round(original_toman * 7 / 100) * 100,
        "discount_pct": discount.get("discount_percent"),
        "discount_ends": discount.get("rollback_at"),
        "in_stock": 1 if data.get("is_available", stock > 0) else 0,
        "stock": stock,
        "prep_days": data.get("preparation_day"),
        "weight_g": data.get("net_weight"),
        "sales_count": data.get("salesCount") or data.get("sales_count"),
        "free_shipping": 1 if data.get("is_free_shipping") else 0,
        "rating": data.get("rating"),
        "review_count": data.get("review_count"),
        "category_path": category.get("title"),
        "category_id": category.get("id"),
        "description": data.get("description"),
        "url": f"https://basalam.com/p/{int(pid)}",
        "packaged_weight_g": data.get("packaged_weight"),
        "unit_type": unit_type.get("title"),
        "unit_quantity": data.get("unit_quantity"),
        "basalam_status": status.get("title"),
        "photos": _photo_urls(data),
        "attributes": _attribute_pairs(data),
    }


def fetch_basalam_product_sync(pid: int, timeout: float = 15.0) -> dict:
    """Live-fetch one Basalam product (sync; canonical sync is sync).
    Raises on any failure — caller surfaces it loudly."""
    import httpx
    proxy = os.environ.get("https_proxy") or os.environ.get("HTTPS_PROXY") or None
    with httpx.Client(
            proxy=proxy, timeout=timeout, follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) "
                     "AppleWebKit/537.36 (KHTML, like Gecko) "
                     "Chrome/126.0 Safari/537.36",
                     "Accept": "application/json"}) as client:
        resp = client.get(f"https://core.basalam.com/api_v2/product/{int(pid)}")
        resp.raise_for_status()
        return parse_basalam_payload(resp.json(), int(pid))


def ensure_basalam_product(canon: sqlite3.Connection, pid: int,
                           fetcher=None) -> None:
    """Guarantee a live canonical basalam_products row for pid.

    Missing (or soft-deleted) row: fetch live from Basalam, verify
    vendor is javaheri_masih (the only shop ever searched/matched),
    insert product + photos + attributes + purchase price inside an
    FK-checked savepoint. Any failure raises — never a silent skip
    (v1.16.9, pid 12866628)."""
    pid = int(pid)
    row = canon.execute(
        "SELECT deleted_at FROM basalam_products WHERE pid=?",
        (pid,)).fetchone()
    if row is not None and row[0] is None:
        return
    fetch = fetcher or fetch_basalam_product_sync
    info = fetch(pid)
    if not isinstance(info, dict) or int(info.get("pid") or 0) != pid:
        raise RuntimeError(f"basalam pid {pid}: fetch returned no product")
    if info.get("vendor") != "javaheri_masih":
        raise RuntimeError(
            f"basalam pid {pid}: vendor {info.get('vendor')!r} "
            "is not javaheri_masih; refusing manual-match completion")
    cols = [c[1] for c in canon.execute("PRAGMA table_info(basalam_products)")]
    values = {k: v for k, v in info.items() if k in cols}
    values["pid"] = pid
    values["vendor"] = "javaheri_masih"
    if "fetched_at" in cols:
        from datetime import datetime, timezone
        values["fetched_at"] = datetime.now(timezone.utc).isoformat(
            timespec="seconds")
    for dead in ("deleted_at", "deleted_reason", "deleted_by",
                 "deleted_ref", "keeper_dkp"):
        if dead in cols:
            values[dead] = None
    canon.execute("SAVEPOINT ensure_basalam_product")
    try:
        names = list(values)
        canon.execute(
            f"INSERT INTO basalam_products({','.join(names)})"
            f" VALUES({','.join('?' * len(names))})"
            " ON CONFLICT(pid) DO UPDATE SET "
            + ",".join(f"{n}=excluded.{n}" for n in names if n != "pid"),
            [values[n] for n in names])
        if _has(canon, "basalam_photos"):
            pcols = [c[1] for c in canon.execute(
                "PRAGMA table_info(basalam_photos)")]
            for i, url in enumerate(info.get("photos") or [], 1):
                pv = {"pid": pid, "position": i, "url": url,
                      "photo_url": url, "original_url": url}
                pv = {k: v for k, v in pv.items() if k in pcols}
                canon.execute(
                    f"INSERT OR IGNORE INTO basalam_photos"
                    f"({','.join(pv)}) VALUES({','.join('?' * len(pv))})",
                    list(pv.values()))
        if _has(canon, "basalam_attributes"):
            for name, value in info.get("attributes") or []:
                canon.execute(
                    "INSERT OR IGNORE INTO basalam_attributes"
                    "(pid,name,value) VALUES(?,?,?)", (pid, name, value))
        fk = canon.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise RuntimeError(
                f"basalam pid {pid}: FK violations after insert: {fk[:3]}")
        canon.execute("RELEASE ensure_basalam_product")
    except Exception:
        canon.execute("ROLLBACK TO ensure_basalam_product")
        canon.execute("RELEASE ensure_basalam_product")
        raise
    logger.info("basalam pid %s fetched live and inserted into "
                "canonical (was missing from snapshot)", pid)


def sync_canonical_to_bot(bot_db: str, canonical_db: str | None = None) -> dict:
    src = Path(canonical_db) if canonical_db else canonical_path()
    if not src.exists():
        return {"skipped": True, "reason": "canonical missing"}
    # uri=True is required or the ATTACH URI is a literal filename
    # and canon.* silently points at an empty DB (review P1).
    db = connect_sync("file:" + quote(str(Path(bot_db).resolve())),
                         uri=True, busy_timeout_ms=30000)
    try:
        db.execute("ATTACH DATABASE ? AS canon", (readonly_uri(src),))
        # Prove the attach really is canonical before touching data.
        _probe = db.execute(
            "SELECT count(*) FROM canon.dk_products").fetchone()[0]
        if not _probe:
            raise RuntimeError("canonical attach probe: dk_products empty")
        db.execute("CREATE TABLE IF NOT EXISTS sync_state("
                   "key TEXT PRIMARY KEY, value TEXT, updated_at TEXT)")
        db.execute("""CREATE TABLE IF NOT EXISTS basalam_map_soft_deleted(
            dkp TEXT, basalam_pid INTEGER, deleted_at TEXT,
            deleted_reason TEXT, keeper_dkp TEXT)""")
        # v1.16.0 bidirectional flow (seller 2026-12-20: «داده‌هایی
        # که در ربات اضافه می‌شه، به دیتابیس ریخته بشه و آپدیت
        # بشه. یعنی کلا جریان ورودی و خروجی به دیتابیس کار بکنه»).
        # Bot-entered operational data pushes to canonical first,
        # then canonical operational rows pull back — refresh and
        # restart can never lose or revert either side.
        _bidir_error = None
        try:
            _bstats = _bidirectional(db, src)
            if _bstats.get("manual_match_errors"):
                _bidir_error = "; ".join(_bstats["manual_match_errors"])
        except Exception as exc:  # surfaced, never hidden (P0/P1)
            logger.exception("bidirectional bot<->canonical sync failed")
            _bidir_error = f"{type(exc).__name__}: {exc}"
        db.execute(
            "INSERT INTO sync_state(key,value,updated_at) VALUES"
            "('bidirectional_error',?,datetime('now'))"
            " ON CONFLICT(key) DO UPDATE SET value=excluded.value,"
            " updated_at=excluded.updated_at", (_bidir_error,))
        # A submitted draft becomes a DKP product in canonical with
        # the same draft_id, while the bot still holds the old
        # incomplete_draft row (r<draft_id>). The unique draft index
        # then blocks the whole materialization. Soft-retire the
        # stale draft row (never hard delete): free its draft_id
        # for the canonical row and flag it not_in_panel.
        db.execute("""UPDATE digikala_catalog
            SET draft_id=NULL, not_in_panel=1
            WHERE draft_id IS NOT NULL AND EXISTS (
              SELECT 1 FROM canon.dk_products p
              WHERE p.draft_id=digikala_catalog.draft_id
                AND digikala_catalog.product_key
                    <> 'd'||substr(p.dkp,5))""")
        # catalog materialization (live rows only; soft-deleted hidden).
        # dkp is stored bare everywhere in the bot.
        db.execute("""INSERT INTO digikala_catalog(product_key,dkp,draft_id,title,panel_status,basalam_pid,not_in_panel)
            SELECT 'd'||substr(p.dkp,5), substr(p.dkp,5), p.draft_id,
                   COALESCE(p.title_fa,''),
                   COALESCE(p.panel_status,'in_review'), m.basalam_pid,
                   CASE WHEN p.deleted_at IS NOT NULL THEN 1 ELSE p.not_in_panel END
            FROM canon.dk_products p
            LEFT JOIN canon.matches m ON m.dkp=p.dkp AND m.deleted_at IS NULL
            WHERE p.dkp LIKE 'DKP-%'
            ON CONFLICT(product_key) DO UPDATE SET
              dkp=excluded.dkp, draft_id=excluded.draft_id,
              title=excluded.title, panel_status=excluded.panel_status,
              basalam_pid=excluded.basalam_pid, not_in_panel=excluded.not_in_panel""")
        # Bot completed rows canonical does not hold (visible) are
        # hidden — the bot catalog is a materialization, never ahead
        # of canonical. Drafts (no DKP) are exempt. Soft flag only.
        db.execute("""UPDATE digikala_catalog SET not_in_panel=1
            WHERE dkp IS NOT NULL AND not_in_panel=0 AND NOT EXISTS (
              SELECT 1 FROM canon.dk_products p
              WHERE substr(p.dkp,5)=digikala_catalog.dkp
                AND p.deleted_at IS NULL AND p.not_in_panel=0)""")
        # A bot map row survives only if it IS a canonical pair, or a
        # still-unsynced manual match whose pid and dkp are both free
        # in canonical. Everything else is stale: soft-delete once
        # (de-duplicated), then remove from the live map.
        survives = f"""(
              EXISTS (SELECT 1 FROM canon.matches m
                WHERE substr(m.dkp,5)={_bare('bm.dkp')}
                  AND m.basalam_pid=bm.basalam_pid
                  AND m.deleted_at IS NULL)
              OR EXISTS (SELECT 1 FROM manual_matches mm
                WHERE {_bare('mm.dkp')}={_bare('bm.dkp')}
                  AND mm.basalam_pid=bm.basalam_pid
                  AND NOT EXISTS (SELECT 1 FROM canon.matches m2
                    WHERE m2.deleted_at IS NULL AND (
                      m2.basalam_pid=bm.basalam_pid
                      OR substr(m2.dkp,5)={_bare('bm.dkp')}))))"""
        db.execute(f"""INSERT INTO basalam_map_soft_deleted
            SELECT {_bare('bm.dkp')}, bm.basalam_pid, datetime('now'),
                   'not_in_canonical', NULL
            FROM basalam_map bm WHERE NOT {survives}
              AND NOT EXISTS (SELECT 1 FROM basalam_map_soft_deleted sd
                WHERE sd.dkp={_bare('bm.dkp')}
                  AND sd.basalam_pid=bm.basalam_pid
                  AND sd.deleted_reason='not_in_canonical')""")
        db.execute(f"""DELETE FROM basalam_map WHERE rowid IN (
                     SELECT bm.rowid FROM basalam_map bm
                     WHERE NOT {survives})""")
        db.execute("""INSERT INTO basalam_map(dkp,basalam_pid,title)
            SELECT substr(m.dkp,5), m.basalam_pid,
                   COALESCE(p.title_fa,'')
            FROM canon.matches m
            LEFT JOIN canon.dk_products p ON p.dkp=m.dkp
            WHERE m.deleted_at IS NULL
            ON CONFLICT(dkp) DO UPDATE SET
              basalam_pid=excluded.basalam_pid, title=excluded.title""")
        # basalam catalog + main photos
        db.execute("""INSERT INTO basalam_catalog(pid,title,price_toman,original_price_toman,stock,photo_url,vendor)
            SELECT b.pid,COALESCE(b.title,''),COALESCE(b.price_toman,0),
                   COALESCE(b.original_price_toman,0),COALESCE(b.stock,0),
                   (SELECT url FROM canon.basalam_photos ph WHERE ph.pid=b.pid ORDER BY ph.position LIMIT 1),
                   'javaheri_masih'
            FROM canon.basalam_products b WHERE b.deleted_at IS NULL
            ON CONFLICT(pid) DO UPDATE SET title=excluded.title,
              price_toman=excluded.price_toman,
              original_price_toman=excluded.original_price_toman,
              stock=excluded.stock, photo_url=excluded.photo_url""")
        # Soft-deleted canonical Basalam rows leave the bot catalog
        # (materialization only; canonical keeps the soft row) so
        # they are never suggested/matched again.
        db.execute("""DELETE FROM basalam_catalog WHERE pid NOT IN
            (SELECT pid FROM canon.basalam_products
             WHERE deleted_at IS NULL)""")
        # v1.19.0 shipments materialization (canonical -> bot).
        try:
            from shipments import ensure_bot_schema as _ebs
            _ebs(db)
            if db.execute("SELECT 1 FROM canon.sqlite_master WHERE"
                          " type='table' AND name='dk_shipments'"
                          ).fetchone():
                db.execute("DELETE FROM shipment_items")
                db.execute("DELETE FROM shipments")
                db.execute("""INSERT INTO shipments(shipment_id,
                    shipment_type,external_number,status_key,status_title,
                    warehouse_title,delivery_type,order_id,created_at,
                    delivered_at,received_at,shipped_at,tracking_code,
                    serials_json,source,fetched_at,deleted_at)
                    SELECT shipment_id,shipment_type,external_number,
                    status_key,status_title,warehouse_title,delivery_type,
                    CAST(order_id AS TEXT),created_at,delivered_at,
                    received_at,shipped_at,tracking_code,serials_json,
                    source,fetched_at,deleted_at FROM canon.dk_shipments
                    WHERE deleted_at IS NULL""")
                db.execute("""INSERT INTO shipment_items(shipment_id,
                    order_id,order_item_id,variant_id,dkp,product_title,
                    quantity,allocated_quantity,allocation_method,
                    confidence,ambiguous,serials_json,source,fetched_at,
                    deleted_at)
                    SELECT shipment_id,CAST(order_id AS TEXT),
                    order_item_id,variant_id,dkp,product_title,quantity,
                    allocated_quantity,allocation_method,confidence,
                    ambiguous,serials_json,source,fetched_at,deleted_at
                    FROM canon.dk_shipment_items
                    WHERE deleted_at IS NULL""")
        except Exception as exc:
            logger.warning("shipments materialization failed: %s", exc)
            _bidir_error = _bidir_error or f"shipments: {exc}"
        db.execute("""INSERT OR REPLACE INTO digikala_image_urls(dkp,image_url,fetched_at)
            SELECT substr(dkp,5),main_image_url,fetched_at FROM canon.dk_products
            WHERE main_image_url IS NOT NULL AND deleted_at IS NULL""")
        db.commit()
        out = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
               for t in ("digikala_catalog","basalam_map","basalam_catalog","digikala_image_urls")}
        out["bidirectional_error"] = _bidir_error
        logger.info("canonical sync: %s", out)
        try:
            from eventlog import log_event as _le
            _le("sync", "canonical",
                level="error" if out.get("bidirectional_error") else "info",
                outcome="error" if out.get("bidirectional_error") else "ok",
                detail={"matches": out.get("basalam_map"),
                        "rows": out.get("digikala_catalog"),
                        "count": out.get("basalam_catalog")},
                bot_db=bot_db)
        except Exception as _le_exc:
            logger.warning("canonical sync event log failed: %s",
                           _le_exc)
        return out
    finally:
        db.close()



def push_panel_catalog(rows: list[dict], complete: bool,
                       canonical_db: str | None = None) -> dict:
    """Write one panel /products/seller scan THROUGH canonical.

    rows: [{dkp(bare), title, panel_status, moderation_status,
    image_url}]. Upserts dk_products (soft rules: absence in a
    COMPLETE scan only flags not_in_panel=1, never deletes), records
    dk_status_history, returns counts + status events for the bot
    daily digest. Matches are never touched."""
    from datetime import datetime, timezone
    src = Path(canonical_db) if canonical_db else canonical_path()
    if not src.exists():
        raise FileNotFoundError(f"canonical DB missing: {src}")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    clean = {}
    for r in rows or []:
        dkp = str(r.get("dkp") or "").removeprefix("DKP-").strip()
        if dkp.isdigit():
            clean[dkp] = r
    db = connect_sync(src, busy_timeout_ms=30000)
    try:
        before = {str(r[0])[4:]: (r[1], int(r[2] or 0)) for r in db.execute(
            "SELECT dkp,panel_status,not_in_panel FROM dk_products")}
        added = updated = hidden = 0
        events = []
        for dkp, r in clean.items():
            status = str(r.get("panel_status") or "in_review")
            title = str(r.get("title") or "")
            img = str(r.get("image_url") or "") or None
            if dkp in before:
                old, was_hidden = before[dkp]
                # Moderation mapping is direct (seller-approved fix
                # 2026-12-26): waiting_for_confirm = panel in_review,
                # in_review = panel needs_edit (catalog_sync mapping,
                # verified 2026-12-18 cross-tab + batch391 12/12
                # waiting_for_confirm). No status preservation: the
                # old rule kept 716 needs-edit products classified
                # in_review in canonical vs the panel filter.
                if was_hidden:
                    events.append((dkp, "not_in_panel", status))
                elif old != status:
                    events.append((dkp, old, status))
                db.execute(
                    "UPDATE dk_products SET title_fa=CASE WHEN ?<>''"
                    " THEN ? ELSE title_fa END, panel_status=?,"
                    " moderation_status=COALESCE(?,moderation_status),"
                    " main_image_url=COALESCE(?,main_image_url),"
                    " not_in_panel=0, source='seller-api', fetched_at=?,"
                    " updated_at=? WHERE dkp=?",
                    (title, title, status, r.get("moderation_status"),
                     img, now, now, f"DKP-{dkp}"))
                updated += 1
            else:
                db.execute(
                    "INSERT INTO dk_products(dkp,title_fa,panel_status,"
                    "moderation_status,main_image_url,digikala_url,"
                    "not_in_panel,source,fetched_at,updated_at)"
                    " VALUES(?,?,?,?,?,?,0,'seller-api',?,?)",
                    (f"DKP-{dkp}", title, status,
                     r.get("moderation_status"), img,
                     f"https://www.digikala.com/product/dkp-{dkp}/",
                     now, now))
                added += 1
                events.append((dkp, None, status))
        _visible_before = sum(1 for _st, _hid in before.values()
                              if not _hid)
        _guard_ok = (len(clean) >= 500
                     and len(clean) >= 0.9 * max(_visible_before, 1))
        if complete and not _guard_ok:
            # Sudden-drop guard: a "complete" scan far below the
            # last visible catalog is treated incomplete — seen
            # rows upsert, absent rows are NOT hidden.
            logger.error(
                "panel scan guard: complete scan %d vs visible %d; "
                "treating as incomplete, hiding nothing",
                len(clean), _visible_before)
            complete = False
        if complete and _guard_ok:
            absent = [d for d, (st, hid) in before.items()
                      if d not in clean and not hid]
            for dkp in absent:
                events.append((dkp, before[dkp][0], "not_in_panel"))
            if absent:
                cur = db.execute(
                    "UPDATE dk_products SET not_in_panel=1, updated_at=?"
                    " WHERE deleted_at IS NULL AND not_in_panel=0"
                    f" AND dkp IN ({','.join('?' * len(absent))})",
                    [now] + [f"DKP-{d}" for d in absent])
                hidden = int(cur.rowcount or 0)
        if _has(db, "dk_status_history"):
            db.executemany(
                "INSERT OR IGNORE INTO dk_status_history"
                "(dkp,old_status,new_status,changed_at,source)"
                " VALUES(?,?,?,?, 'seller-api')",
                [(f"DKP-{d}", o, n, now) for d, o, n in events])
        # Record attempt vs last complete scan separately.
        try:
            db.execute("CREATE TABLE IF NOT EXISTS meta_kv("
                       "key TEXT PRIMARY KEY, value TEXT)")
            db.execute("INSERT INTO meta_kv VALUES"
                       "('panel_scan_last_attempt',?) ON CONFLICT(key)"
                       " DO UPDATE SET value=excluded.value",
                       (f"{now} seen={len(clean)} complete={bool(complete)}",))
            if complete:
                db.execute("INSERT INTO meta_kv VALUES"
                           "('panel_scan_last_complete',?)"
                           " ON CONFLICT(key) DO UPDATE SET"
                           " value=excluded.value",
                           (f"{now} seen={len(clean)}",))
        except Exception:
            logger.exception("panel scan meta record failed")
        db.commit()
        out = {"seen": len(clean), "added": added, "updated": updated,
               "hidden": hidden, "complete": bool(complete),
               "events": events}
        logger.info("panel catalog -> canonical: %s",
                    {k: v for k, v in out.items() if k != "events"})
        try:
            from eventlog import log_event as _le
            from config import settings as _s
            _le("sync", "catalog",
                level="info" if complete else "warning",
                outcome="complete" if complete else "incomplete",
                detail={"seen": out["seen"], "added": out["added"],
                        "updated": out["updated"], "hidden": out["hidden"],
                        "complete": bool(complete)},
                bot_db=_s.database_path)
        except Exception as _le_exc:
            logger.warning("catalog sync event log failed: %s",
                           _le_exc)
        return out
    finally:
        db.close()


class _SkipShipmentsHealth(Exception):
    pass


def sync_health(bot_db: str, canonical_db: str | None = None) -> dict:
    """Per-domain canonical vs bot count equality (v1.16.4).

    Completed catalog per status + unmatched, map pairs, Basalam
    catalog. Drafts counted separately (bot-only by design until
    submitted). Returns {ok, domains:{name:(canon,bot)}, problems}."""
    src = Path(canonical_db) if canonical_db else canonical_path()
    canon = connect_sync(readonly_uri(src), uri=True)
    bot = connect_sync(readonly_uri(bot_db), uri=True)
    try:
        domains, problems = {}, []
        def cmp(name, c, b):
            domains[name] = (int(c), int(b))
            if int(c) != int(b):
                problems.append(f"{name}: canonical={c} bot={b}")
        cstat = dict(canon.execute(
            "SELECT panel_status,count(*) FROM dk_products"
            " WHERE deleted_at IS NULL AND not_in_panel=0"
            " GROUP BY 1").fetchall())
        bstat = dict(bot.execute(
            "SELECT panel_status,count(*) FROM digikala_catalog"
            " WHERE not_in_panel=0 AND dkp IS NOT NULL"
            " GROUP BY 1").fetchall())
        for st in sorted(set(cstat) | set(bstat)):
            cmp(f"catalog:{st}", cstat.get(st, 0), bstat.get(st, 0))
        cmp("catalog:completed", sum(cstat.values()), sum(bstat.values()))
        cmp("unmatched",
            canon.execute(
                "SELECT count(*) FROM dk_products p WHERE"
                " p.deleted_at IS NULL AND p.not_in_panel=0 AND NOT EXISTS"
                " (SELECT 1 FROM matches m WHERE m.dkp=p.dkp"
                "  AND m.deleted_at IS NULL)").fetchone()[0],
            bot.execute(
                "SELECT count(*) FROM digikala_catalog"
                " WHERE not_in_panel=0 AND dkp IS NOT NULL"
                " AND basalam_pid IS NULL").fetchone()[0])
        cmp("matches",
            canon.execute("SELECT count(*) FROM matches"
                          " WHERE deleted_at IS NULL").fetchone()[0],
            bot.execute("SELECT count(*) FROM basalam_map").fetchone()[0])
        cmp("basalam_catalog",
            canon.execute("SELECT count(*) FROM basalam_products"
                          " WHERE deleted_at IS NULL").fetchone()[0],
            bot.execute("SELECT count(*) FROM basalam_catalog").fetchone()[0])
        dup = canon.execute(
            "SELECT count(*) FROM (SELECT basalam_pid FROM matches"
            " WHERE deleted_at IS NULL GROUP BY 1 HAVING count(*)>1)"
        ).fetchone()[0]
        if dup:
            problems.append(f"matches: {dup} duplicate pids")
        fk = canon.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            problems.append(f"canonical FK violations: {len(fk)}")
        # Content equality, not counts only (review P1: one changed
        # match/price/ID left health ok). Pair-set + row hashes.
        import hashlib as _hl
        def _hash(rows):
            h = _hl.sha256()
            for row in sorted(rows):
                h.update(repr(row).encode())
            return h.hexdigest()[:16]
        def cmp_content(name, crows, brows):
            ch, bh = _hash(crows), _hash(brows)
            domains[name + ":hash"] = (ch, bh)
            if ch != bh:
                _cs, _bs = set(crows), set(brows)
                problems.append(
                    f"{name} content differs: canonical-only "
                    f"{len(_cs - _bs)}, bot-only {len(_bs - _cs)}")
        cmp_content("matches",
            [(str(r[0])[4:], r[1]) for r in canon.execute(
                "SELECT dkp,basalam_pid FROM matches"
                " WHERE deleted_at IS NULL")],
            [(str(r[0]).removeprefix("DKP-"), r[1]) for r in bot.execute(
                "SELECT dkp,basalam_pid FROM basalam_map")])
        cmp_content("catalog",
            [(str(r[0])[4:], r[1], r[2]) for r in canon.execute(
                "SELECT p.dkp,p.panel_status,m.basalam_pid"
                " FROM dk_products p LEFT JOIN matches m"
                "  ON m.dkp=p.dkp AND m.deleted_at IS NULL"
                " WHERE p.deleted_at IS NULL AND p.not_in_panel=0")],
            [(str(r[0]), r[1], r[2]) for r in bot.execute(
                "SELECT dkp,panel_status,basalam_pid"
                " FROM digikala_catalog"
                " WHERE not_in_panel=0 AND dkp IS NOT NULL")])
        cmp_content("basalam_catalog",
            [tuple(r) for r in canon.execute(
                "SELECT pid,COALESCE(price_toman,0),"
                "COALESCE(original_price_toman,0),COALESCE(stock,0)"
                " FROM basalam_products WHERE deleted_at IS NULL")],
            [tuple(r) for r in bot.execute(
                "SELECT pid,price_toman,original_price_toman,stock"
                " FROM basalam_catalog")])
        # Attach/transfer failure must fail health loudly.
        try:
            _err = bot.execute(
                "SELECT value FROM sync_state"
                " WHERE key='bidirectional_error'").fetchone()
            if _err and _err[0]:
                problems.append(f"bidirectional sync incomplete: {_err[0]}")
        except Exception as _ss_exc:
            # Only a missing sync_state table (pre-v1.16.7 bot DB)
            # is benign; anything else must not hide a recorded
            # bidirectional_error from health (v1.25.2 audit).
            if "no such table" not in str(_ss_exc):
                problems.append(
                    f"sync_state read failed: {_ss_exc}")
        # Canonical-side completeness probes (attach failure zeroes).
        for _t in ("dk_photos", "dk_buyer_questions", "duplicate_cases"):
            try:
                _n = canon.execute(
                    f"SELECT count(*) FROM {_t}").fetchone()[0]
                domains[f"canonical:{_t}"] = (int(_n), int(_n))
                if not _n:
                    problems.append(f"canonical {_t} is empty")
            except Exception as exc:
                problems.append(f"canonical {_t} unreadable: {exc}")
        # v1.19.0 shipments content equality. Pre-v1.19 fixtures
        # have neither table: both absent = 0/0, not divergence;
        # one side holding rows the other lacks still fails.
        try:
            _ct = canon.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table'"
                " AND name='dk_shipments'").fetchone()
            _bt = bot.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table'"
                " AND name='shipments'").fetchone()
            if not _ct or not _bt:
                _other = 0
                if _bt:
                    _other = bot.execute(
                        "SELECT count(*) FROM shipments"
                        " WHERE deleted_at IS NULL").fetchone()[0]
                elif _ct:
                    _other = canon.execute(
                        "SELECT count(*) FROM dk_shipments"
                        " WHERE deleted_at IS NULL").fetchone()[0]
                if not _other:
                    domains["shipments"] = (0, 0)
                    raise _SkipShipmentsHealth
                problems.append(
                    "shipments table missing on one side with"
                    f" {_other} rows on the other")
                raise _SkipShipmentsHealth
            _cs = canon.execute(
                "SELECT count(*) FROM dk_shipments"
                " WHERE deleted_at IS NULL").fetchone()[0]
            _bs = bot.execute(
                "SELECT count(*) FROM shipments"
                " WHERE deleted_at IS NULL").fetchone()[0]
            cmp("shipments", _cs, _bs)
            cmp_content("shipments",
                [tuple(r) for r in canon.execute(
                    "SELECT shipment_id,shipment_type,"
                    "COALESCE(status_key,''),COALESCE(order_id,0)"
                    " FROM dk_shipments WHERE deleted_at IS NULL")],
                [(r[0], r[1], r[2], int(r[3]) if r[3] else 0)
                 for r in bot.execute(
                    "SELECT shipment_id,shipment_type,"
                    "COALESCE(status_key,''),order_id FROM shipments"
                    " WHERE deleted_at IS NULL")])
            cmp("shipment_items",
                canon.execute(
                    "SELECT count(*) FROM dk_shipment_items"
                    " WHERE deleted_at IS NULL").fetchone()[0],
                bot.execute(
                    "SELECT count(*) FROM shipment_items"
                    " WHERE deleted_at IS NULL").fetchone()[0])
            cmp_content("shipment_items",
                [(r[0], r[1] or 0, r[2] or "", r[3], r[4])
                 for r in canon.execute(
                    "SELECT shipment_id,order_id,variant_id,"
                    "allocated_quantity,allocation_method"
                    " FROM dk_shipment_items WHERE deleted_at IS NULL")],
                [(r[0], int(r[1]) if r[1] else 0, r[2] or "", r[3], r[4])
                 for r in bot.execute(
                    "SELECT shipment_id,order_id,variant_id,"
                    "allocated_quantity,allocation_method"
                    " FROM shipment_items WHERE deleted_at IS NULL")])
        except _SkipShipmentsHealth:
            pass
        except Exception as exc:
            problems.append(f"shipments health unreadable: {exc}")
        domains["drafts_bot_only"] = (0, bot.execute(
            "SELECT count(*) FROM digikala_catalog"
            " WHERE not_in_panel=0 AND dkp IS NULL").fetchone()[0])
        return {"ok": not problems, "domains": domains,
                "problems": problems}
    finally:
        canon.close(); bot.close()

_CANON_OP_TABLES = """
CREATE TABLE IF NOT EXISTS dk_order_item_procurement(
  order_id TEXT NOT NULL, item_key TEXT NOT NULL,
  order_item_id TEXT, variant_id TEXT, product_title TEXT,
  procured_at TEXT, procured_by_platform TEXT,
  procured_by_chat_id INTEGER, procured_by_name TEXT,
  updated_at TEXT, PRIMARY KEY(order_id, item_key));
CREATE TABLE IF NOT EXISTS sales_goals(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, month TEXT NOT NULL,
  target_amount INTEGER NOT NULL, created_at TEXT,
  UNIQUE(user_id, month));
CREATE TABLE IF NOT EXISTS bot_match_skips(
  product_key TEXT PRIMARY KEY, skipped_at TEXT, skipped_by TEXT);
CREATE TABLE IF NOT EXISTS bot_stock_confirmations(
  id INTEGER PRIMARY KEY, dkp TEXT, title TEXT, basalam_pid INTEGER,
  basalam_title TEXT, proposed_price_rial INTEGER,
  basalam_primary_toman INTEGER, status TEXT, confirmed_stock INTEGER,
  confirmed_price_rial INTEGER, decided_by_platform TEXT,
  decided_by_chat_id INTEGER, decided_at TEXT, decision_seq INTEGER,
  queue_order REAL, created_at TEXT, source TEXT, block_reason TEXT,
  variant_id TEXT, result_at TEXT);
CREATE TABLE IF NOT EXISTS bot_feature_requests(
  id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT, created_at TEXT);
"""


def _has(db, table: str) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchone() is not None


def _bidirectional(bot: sqlite3.Connection, src: Path) -> dict:
    """v1.16.0 bot <-> canonical operational-data flow.

    Push (bot-entered wins its own fields): procurement/supply
    marks, sales goals, match skips, stock-confirmation decisions,
    feature requests, orders + order items, manual matches,
    duplicate cases. Pull (canonical wins): duplicate cases
    (pending/deletion-requested, so claimant products show their
    state), procurement marks/goals/skips missing in the bot
    (DB-loss recovery), buyer-question status. Catalog/match
    identity stays canonical-wins in sync_canonical_to_bot.
    Idempotent; DKP prefix normalized both ways. Ephemeral UI
    state (pending link flows, login-code requests, notification
    log) deliberately stays bot-local."""
    canon = connect_sync(src, busy_timeout_ms=30000)
    canon.row_factory = sqlite3.Row
    bot.row_factory = sqlite3.Row
    stats: dict[str, int] = {}
    try:
        canon.executescript(_CANON_OP_TABLES)
        # ---- push: procurement marks (bot operational wins) ----
        if _has(bot, "order_item_procurement"):
            rows = bot.execute(
                "SELECT * FROM order_item_procurement").fetchall()
            for r in rows:
                canon.execute(
                    "INSERT INTO dk_order_item_procurement VALUES"
                    "(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(order_id,item_key)"
                    " DO UPDATE SET order_item_id=excluded.order_item_id,"
                    " variant_id=excluded.variant_id,"
                    " product_title=excluded.product_title,"
                    " procured_at=excluded.procured_at,"
                    " procured_by_platform=excluded.procured_by_platform,"
                    " procured_by_chat_id=excluded.procured_by_chat_id,"
                    " procured_by_name=excluded.procured_by_name,"
                    " updated_at=excluded.updated_at"
                    " WHERE COALESCE(excluded.updated_at,'') >="
                    " COALESCE(dk_order_item_procurement.updated_at,'')",
                    (r["order_id"], r["item_key"], r["order_item_id"],
                     r["product_variant_id"], r["product_title"],
                     r["procured_at"], r["procured_by_platform"],
                     r["procured_by_chat_id"], r["procured_by_name"],
                     r["updated_at"]))
            stats["procurement_pushed"] = len(rows)
        # ---- push: goals / skips / stock decisions / requests ----
        if _has(bot, "goals"):
            for r in bot.execute("SELECT * FROM goals"):
                canon.execute(
                    "INSERT INTO sales_goals(user_id,month,target_amount,"
                    "created_at) VALUES(?,?,?,?)"
                    " ON CONFLICT(user_id,month) DO UPDATE SET"
                    " target_amount=excluded.target_amount",
                    (r["user_id"], r["month"], r["target_amount"],
                     r["created_at"]))
        if _has(bot, "match_skips"):
            for r in bot.execute("SELECT * FROM match_skips"):
                canon.execute(
                    "INSERT OR REPLACE INTO bot_match_skips VALUES(?,?,?)",
                    (r["product_key"], r["skipped_at"], r["skipped_by"]))
        if _has(bot, "stock_confirmations"):
            cols = [c[1] for c in canon.execute(
                "PRAGMA table_info(bot_stock_confirmations)")]
            for r in bot.execute("SELECT * FROM stock_confirmations"):
                vals = [r[c] if c in r.keys() else None for c in cols]
                canon.execute(
                    f"INSERT OR REPLACE INTO bot_stock_confirmations"
                    f"({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                    vals)
        if _has(bot, "feature_requests"):
            for r in bot.execute("SELECT * FROM feature_requests"):
                canon.execute(
                    "INSERT OR REPLACE INTO bot_feature_requests"
                    " VALUES(?,?,?,?)",
                    (r["id"], r["user_id"], r["text"], r["created_at"]))
        # ---- push: orders + items (panel data via bot refresh) ----
        if _has(bot, "orders") and _has(canon, "dk_orders"):
            for r in bot.execute(
                    "SELECT * FROM orders WHERE source='digikala'"):
                if not str(r["order_id"]).isdigit():
                    continue
                canon.execute(
                    "INSERT INTO dk_orders(order_id,order_created_at,"
                    "status,total_price_rial,quantity,commitment_date,"
                    "shipping_type,fetched_at) VALUES(?,?,?,?,?,?,?,"
                    "datetime('now')) ON CONFLICT(order_id) DO UPDATE SET"
                    " status=excluded.status,"
                    " total_price_rial=excluded.total_price_rial,"
                    " quantity=excluded.quantity,"
                    " commitment_date=excluded.commitment_date,"
                    " fetched_at=excluded.fetched_at",
                    (int(r["order_id"]), r["created_at"], r["status"],
                     r["amount"], r["quantity"], r["ship_deadline"],
                     r["shipping_type"]))
            stats["orders_pushed"] = canon.execute(
                "SELECT count(*) FROM dk_orders").fetchone()[0]
        if _has(bot, "order_items") and _has(canon, "dk_order_items"):
            # History items carry no Digikala order_item_id; key
            # them deterministically so they still land in canonical
            # (v1.16.1 audit: 34 such items were skipped).
            cols = [c[1] for c in canon.execute(
                "PRAGMA table_info(dk_order_items)")]
            if "bot_item_key" not in cols:
                canon.execute(
                    "ALTER TABLE dk_order_items ADD COLUMN bot_item_key TEXT")
            # Index must exist even when the column came from a SQL
            # restore (review P0: restored schema had column, no
            # index, first no-ID item rolled back the whole sync).
            _dup_keys = canon.execute(
                "SELECT bot_item_key, count(*) c FROM dk_order_items"
                " WHERE bot_item_key IS NOT NULL"
                " GROUP BY 1 HAVING c>1").fetchall()
            for _k, _c in _dup_keys:
                canon.execute(
                    "UPDATE dk_order_items SET bot_item_key="
                    " bot_item_key||'#dup'||rowid"
                    " WHERE bot_item_key=? AND rowid NOT IN"
                    " (SELECT min(rowid) FROM dk_order_items"
                    "  WHERE bot_item_key=?)", (_k, _k))
            canon.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS"
                " idx_dk_order_items_bot_key"
                " ON dk_order_items(bot_item_key)"
                " WHERE bot_item_key IS NOT NULL")
            for r in bot.execute("SELECT * FROM order_items"):
                variant = (int(r["product_variant_id"])
                           if str(r["product_variant_id"] or "").isdigit()
                           else None)
                if str(r["order_item_id"] or "").isdigit():
                    canon.execute(
                        "INSERT INTO dk_order_items(order_item_id,order_id,"
                        "variant_id,product_title,quantity,"
                        "selling_price_rial,total_price_rial,image_url,"
                        "fetched_at) VALUES(?,?,?,?,?,?,?,?,datetime('now'))"
                        " ON CONFLICT(order_item_id) DO UPDATE SET"
                        " product_title=excluded.product_title,"
                        " quantity=excluded.quantity,"
                        " selling_price_rial=excluded.selling_price_rial,"
                        " total_price_rial=excluded.total_price_rial",
                        (int(r["order_item_id"]), int(r["order_id"]),
                         variant, r["product_title"], r["quantity"],
                         r["unit_price"], r["amount"], r["image_url"]))
                else:
                    key = (f"{r['order_id']}:{r['product_variant_id']}:"
                           f"{r['product_title']}")
                    canon.execute(
                        "INSERT INTO dk_order_items(order_id,variant_id,"
                        "product_title,quantity,selling_price_rial,"
                        "total_price_rial,image_url,fetched_at,bot_item_key)"
                        " VALUES(?,?,?,?,?,?,?,datetime('now'),?)"
                        " ON CONFLICT(bot_item_key)"
                        " WHERE bot_item_key IS NOT NULL DO UPDATE SET"
                        " quantity=excluded.quantity,"
                        " selling_price_rial=excluded.selling_price_rial,"
                        " total_price_rial=excluded.total_price_rial",
                        (int(r["order_id"]), variant, r["product_title"],
                         r["quantity"], r["unit_price"], r["amount"],
                         r["image_url"], key))
            stats["order_items_canon"] = canon.execute(
                "SELECT count(*) FROM dk_order_items").fetchone()[0]
        # ---- push: variants (bot panel scan -> canonical) ----
        # v1.16.4: bot products_cache is the 15-min /variants scan;
        # canonical dk_variants must not lag it (400 vs 404).
        if _has(bot, "products_cache") and _has(canon, "dk_variants"):
            _nv = 0
            for r in bot.execute("SELECT * FROM products_cache"):
                _dkp = str(r["dkp"] or "").removeprefix("DKP-")
                _vid = str(r["product_id"] or "")
                if not (_dkp.isdigit() and _vid.isdigit()):
                    continue
                if not canon.execute(
                        "SELECT 1 FROM dk_products WHERE dkp=?",
                        (f"DKP-{_dkp}",)).fetchone():
                    continue
                canon.execute(
                    "INSERT INTO dk_variants(variant_id,dkp,title,active,"
                    "price_sale_rial,buy_box_price_rial,"
                    "marketplace_stock,image_url,source,fetched_at)"
                    " VALUES(?,?,?,?,?,?,?,?, 'bot-panel-scan',"
                    " datetime('now'))"
                    " ON CONFLICT(variant_id) DO UPDATE SET"
                    " dkp=excluded.dkp,title=excluded.title,"
                    " active=excluded.active,"
                    " price_sale_rial=excluded.price_sale_rial,"
                    " buy_box_price_rial=excluded.buy_box_price_rial,"
                    " marketplace_stock=excluded.marketplace_stock,"
                    " image_url=COALESCE(excluded.image_url,"
                    " dk_variants.image_url),fetched_at=excluded.fetched_at,"
                    " deleted_at=NULL",
                    (int(_vid), f"DKP-{_dkp}", r["title"],
                     int(r["active"] or 0), r["price"],
                     r["buybox_price"], r["stock"], r["image_url"]))
                _nv += 1
            stats["variants_pushed"] = _nv
        # ---- push: manual matches + duplicate cases ----
        if _has(bot, "manual_matches") and _has(canon, "manual_matches"):
            # v1.16.1: canonical manual rows historically stored the
            # BARE dkp; normalize to DKP- prefix and de-duplicate on
            # the normalized code (first v1.16.0 push duplicated
            # all 29 rows with the prefixed form).
            canon.execute(
                "DELETE FROM manual_matches WHERE dkp LIKE 'DKP-%'"
                " AND EXISTS (SELECT 1 FROM manual_matches m2"
                "  WHERE m2.dkp = substr(manual_matches.dkp,5)"
                "  AND m2.basalam_pid = manual_matches.basalam_pid"
                "  AND m2.matched_at IS manual_matches.matched_at)")
            canon.execute(
                "UPDATE manual_matches SET dkp='DKP-'||dkp"
                " WHERE dkp IS NOT NULL AND dkp NOT LIKE 'DKP-%'")
            for r in bot.execute("SELECT * FROM manual_matches"):
                dkp = (f"DKP-{str(r['dkp']).removeprefix('DKP-')}"
                       if r["dkp"] else None)
                canon.execute(
                    "INSERT INTO manual_matches(dkp,draft_id,basalam_pid,"
                    "matched_at,matched_by,source,synced_at)"
                    " SELECT ?,?,?,?,?,?,datetime('now')"
                    " WHERE NOT EXISTS (SELECT 1 FROM manual_matches"
                    "  WHERE dkp IS ? AND basalam_pid=?"
                    "  AND matched_at IS ?)",
                    (dkp, r["draft_id"], r["basalam_pid"], r["matched_at"],
                     (r["matched_by_platform"] if "matched_by_platform" in r.keys() else None), r["source"],
                     dkp, r["basalam_pid"], r["matched_at"]))
        # Complete free manual matches into canon.matches so sync
        # finishes them observably (review P1: queued manual match
        # stayed bot-only, bot 1941 vs canonical 1940). Conflicts
        # (pid/dkp held elsewhere) stay queued + duplicate case.
        if _has(bot, "manual_matches") and _has(canon, "matches"):
            _completed = 0
            for r in bot.execute("SELECT * FROM manual_matches"):
                _dkp = str(r["dkp"] or "").removeprefix("DKP-")
                if not _dkp.isdigit() or not r["basalam_pid"]:
                    continue
                _full = f"DKP-{_dkp}"
                if canon.execute(
                        "SELECT 1 FROM matches WHERE deleted_at IS NULL"
                        " AND (dkp=? OR basalam_pid=?)",
                        (_full, r["basalam_pid"])).fetchone():
                    continue
                if not canon.execute(
                        "SELECT 1 FROM dk_products WHERE dkp=?",
                        (_full,)).fetchone():
                    continue
                # v1.16.9: pid missing from canonical snapshot is
                # fetched live + inserted (vendor-verified), never
                # silently skipped; failure is loud via stats ->
                # bidirectional_error -> sync_health alert.
                try:
                    ensure_basalam_product(canon, int(r["basalam_pid"]))
                except Exception as exc:
                    _msg = (f"manual match {_full} <-> basalam "
                            f"{r['basalam_pid']} not completed: {exc}")
                    logger.error(_msg)
                    stats.setdefault("manual_match_errors", []).append(_msg)
                    continue
                canon.execute(
                    "INSERT INTO matches(dkp,basalam_pid,basalam_url,"
                    "digikala_url,match_method,matched_on,matched_by)"
                    " VALUES(?,?,?,?, 'bot-manual', date('now'), ?)",
                    (_full, r["basalam_pid"],
                     f"https://basalam.com/p/{r["basalam_pid"]}",
                     f"https://www.digikala.com/product/dkp-{_dkp}/",
                     (r["matched_by_platform"] if "matched_by_platform" in r.keys() else None)))
                _completed += 1
            stats["manual_matches_completed"] = _completed
        if _has(bot, "duplicate_cases") and _has(canon, "duplicate_cases"):
            for r in bot.execute("SELECT * FROM duplicate_cases"):
                def _p(v):
                    v = str(v or "").removeprefix("DKP-")
                    return f"DKP-{v}" if v.isdigit() else None
                # One case per claimant+pid (v1.16.5): holder spelling
                # differences must not accumulate a new row per refresh.
                canon.execute(
                    "INSERT INTO duplicate_cases(claimant_dkp,"
                    "holder_dkp,basalam_pid,status,recorded_by,recorded_at)"
                    " SELECT ?,?,?,?,?,? WHERE NOT EXISTS"
                    " (SELECT 1 FROM duplicate_cases WHERE claimant_dkp IS ?"
                    "  AND basalam_pid=?)",
                    (_p(r["claimant_dkp"]), _p(r["holder_dkp"]),
                     r["basalam_pid"], r["status"] or "pending_decision",
                     (r["recorded_by_platform"] if "recorded_by_platform" in r.keys() else None), r["recorded_at"],
                     _p(r["claimant_dkp"]), r["basalam_pid"]))
        canon.commit()

        # ---- pull: duplicate cases -> bot (claimant state) ----
        if _has(bot, "duplicate_cases") and _has(canon, "duplicate_cases"):
            titles = {}
            if _has(bot, "digikala_catalog"):
                titles = {r["dkp"]: (r["product_key"], r["title"],
                                     r["panel_status"])
                          for r in bot.execute(
                              "SELECT product_key,dkp,title,panel_status"
                              " FROM digikala_catalog WHERE dkp IS NOT NULL")}
            n = 0
            for r in canon.execute(
                    "SELECT * FROM duplicate_cases"
                    " WHERE status IN ('pending_decision',"
                    " 'deletion_requested')"):
                cd = str(r["claimant_dkp"] or "").removeprefix("DKP-")
                hd = str(r["holder_dkp"] or "").removeprefix("DKP-")
                if not hd.isdigit():
                    hd = ""
                if not cd:
                    continue
                ck, ct, cs = titles.get(cd, (f"d{cd}", "", ""))
                hk, ht, hs = titles.get(hd, (f"d{hd}", "", ""))
                cur = bot.execute(
                    "INSERT OR IGNORE INTO duplicate_cases("
                    "claimant_product_key,claimant_dkp,claimant_title,"
                    "claimant_status,holder_product_key,holder_dkp,"
                    "holder_title,holder_status,basalam_pid,recorded_at,"
                    "source,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ck, cd, ct, cs, hk, hd or None, ht, hs,
                     r["basalam_pid"], r["recorded_at"],
                     "canonical", r["status"]))
                n += cur.rowcount
                bot.execute(
                    "UPDATE duplicate_cases SET status=?"
                    " WHERE claimant_product_key=? AND basalam_pid=?"
                    " AND source='canonical'",
                    (r["status"], ck, r["basalam_pid"]))
            # Bot mirrors canonical: drop canonical-sourced bot cases
            # canonical no longer holds (dedupe/resolution), v1.16.5.
            _canon_cases = {(str(r[0] or "").removeprefix("DKP-"), r[1])
                            for r in canon.execute(
                                "SELECT claimant_dkp, basalam_pid"
                                " FROM duplicate_cases WHERE status IN"
                                " ('pending_decision','deletion_requested')")}
            for r in bot.execute(
                    "SELECT claimant_dkp, basalam_pid FROM duplicate_cases"
                    " WHERE source='canonical'").fetchall():
                if (str(r[0] or ""), r[1]) not in _canon_cases:
                    bot.execute(
                        "DELETE FROM duplicate_cases WHERE claimant_dkp=?"
                        " AND basalam_pid=? AND source='canonical'",
                        (r[0], r[1]))
            stats["duplicate_cases_pulled"] = n
        # ---- pull: procurement / goals / skips (DB-loss recovery) --
        if _has(bot, "order_item_procurement"):
            # Only marks for orders the bot actually holds — never
            # resurrect marks into a fresh/test DB (v1.16.1).
            _bot_orders = set()
            if _has(bot, "orders"):
                _bot_orders = {str(x[0]) for x in bot.execute(
                    "SELECT order_id FROM orders")}
            for r in canon.execute(
                    "SELECT * FROM dk_order_item_procurement"):
                if str(r["order_id"]) not in _bot_orders:
                    continue
                bot.execute(
                    "INSERT INTO order_item_procurement VALUES"
                    "(?,?,?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(order_id,item_key) DO UPDATE SET"
                    " procured_at=excluded.procured_at,"
                    " procured_by_platform=excluded.procured_by_platform,"
                    " procured_by_chat_id=excluded.procured_by_chat_id,"
                    " procured_by_name=excluded.procured_by_name,"
                    " updated_at=excluded.updated_at"
                    " WHERE COALESCE(excluded.updated_at,'') >"
                    " COALESCE(order_item_procurement.updated_at,'')",
                    (r["order_id"], r["item_key"], r["order_item_id"],
                     r["variant_id"], r["product_title"], r["procured_at"],
                     r["procured_by_platform"], r["procured_by_chat_id"],
                     r["procured_by_name"], r["updated_at"]))
        if _has(bot, "goals"):
            for r in canon.execute("SELECT * FROM sales_goals"):
                bot.execute(
                    "INSERT OR IGNORE INTO goals(user_id,month,"
                    "target_amount,created_at) VALUES(?,?,?,?)",
                    (r["user_id"], r["month"], r["target_amount"],
                     r["created_at"]))
        if _has(bot, "match_skips"):
            for r in canon.execute("SELECT * FROM bot_match_skips"):
                bot.execute(
                    "INSERT OR IGNORE INTO match_skips VALUES(?,?,?)",
                    (r["product_key"], r["skipped_at"], r["skipped_by"]))
        # ---- pull: buyer-question status from canonical ----
        if _has(bot, "buyer_questions") and _has(canon, "dk_buyer_questions"):
            for r in canon.execute("SELECT * FROM dk_buyer_questions"):
                status = ("answered" if (r["answer_count"] or 0) > 0
                          else "unanswered")
                bot.execute(
                    "INSERT INTO buyer_questions(question_id,product_title,"
                    "question,status,dkp,created_at) VALUES(?,?,?,?,?,?)"
                    " ON CONFLICT(question_id) DO UPDATE SET"
                    " status=excluded.status",
                    (str(r["question_id"]), r["product_title"], r["body"],
                     status,
                     str(r["dkp"]).removeprefix("DKP-") if r["dkp"] else None,
                     r["asked_on"]))
        bot.commit()
        logger.info("bidirectional sync: %s", stats)
        try:
            if stats.get("manual_matches_completed"):
                from eventlog import log_event as _le
                from config import settings as _s
                _le("match", "manual_completed",
                    outcome="ok",
                    detail={"count": stats["manual_matches_completed"]},
                    bot_db=_s.database_path)
        except Exception as _le_exc:
            logger.warning("manual match event log failed: %s",
                           _le_exc)
        return stats
    finally:
        canon.close()
