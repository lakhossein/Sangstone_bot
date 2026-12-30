#!/usr/bin/env python3
"""Daily Basalam refresh (job basalam-weekly-info-check, 03:00 Tehran).

Full list scan of shop javaheri_masih ONLY, detail fetch for new/changed
products, canonical.db update (raw payloads in source_raw, price/stock
history, soft-delete for products gone from the list, photo/attribute/
option sync for fetched details), one actions row. Never writes the
Digikala panel. Photo archiving + scoring and pricing_ramp --plan run
after this script (see digikala/UPDATE-FLOWS.md).

Guard: stub rows that never appeared in a list scan (basalam_status
'not_in_snapshot'/NULL, e.g. manual-match stubs) are never soft-deleted
for list absence. A scan far below the reported total aborts with no
writes. On persistent 403/429 the Puller raises Blocked before any write.

Usage: python3 digikala/basalam_daily_refresh.py [--db PATH]
Prints a JSON summary as the last line.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from pull_basalam_catalog import (  # noqa: E402
    CORE, VENDOR, Blocked, Puller, _category_path, _original_url,
    _scan_list, _toman, purchase_price_rial,
)

DB_DEFAULT = str(Path.home() / "workspace/sangstonebot/data/canonical.db")


def _hash(payload: dict) -> str:
    return hashlib.sha256(json.dumps(
        payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=DB_DEFAULT)
    args = ap.parse_args()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    today_tehran = datetime.now(ZoneInfo("Asia/Tehran")).strftime("%Y-%m-%d")

    db = sqlite3.connect(args.db)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")

    # Backup before any write.
    backup = (Path(args.db).parent / "backups" /
              f"canonical-{today_tehran.replace('-', '')}-0300-basalam.db")
    backup.parent.mkdir(parents=True, exist_ok=True)
    if backup.exists():  # never skip the backup on a same-day rerun
        backup = backup.with_name(
            backup.stem + "-" + datetime.now(
                ZoneInfo("Asia/Tehran")).strftime("%H%M") + ".db")
    dst = sqlite3.connect(backup)
    db.backup(dst)
    dst.close()
    print(f"backup: {backup}", flush=True)

    # Migration 2026-12-24: soft-delete columns on basalam_photos.
    # A photo removed/reordered in the album must never be hard-deleted:
    # scores/main-photo/labels reference it (FK) and the seller rule is
    # soft delete everywhere. Removed photos get deleted_at set; the
    # score script then reselects the main photo among live photos.
    cols = {r[1] for r in db.execute("PRAGMA table_info(basalam_photos)")}
    for col in ("deleted_at", "deleted_reason"):
        if col not in cols:
            db.execute(f"ALTER TABLE basalam_photos ADD COLUMN {col} TEXT")
    db.commit()

    p = Puller()
    _, shop = p.get(f"{CORE}/vendor/identifier/{VENDOR}")
    if shop.get("identifier") != VENDOR:
        print(f"ABORT: shop identifier {shop.get('identifier')!r} != {VENDOR}",
              flush=True)
        return 2
    listing = _scan_list(p, int(shop.get("product_count") or 0))
    cards = {int(k): v for k, v in listing["cards"].items()}
    total = listing["total_reported"] or 0
    print(f"scan: unique={len(cards)} total_reported={total} "
          f"requests={p.requests_made}", flush=True)
    if total and len(cards) < total * 0.98:
        print("ABORT: scan far below reported total; no writes", flush=True)
        return 2

    existing = {r["pid"]: dict(r) for r in db.execute(
        "SELECT * FROM basalam_products")}
    matched = {r[0]: r[1] for r in db.execute(
        "SELECT basalam_pid, dkp FROM matches WHERE deleted_at IS NULL")}

    def card_vals(c: dict) -> dict:
        price, primary = c.get("price"), c.get("primaryPrice")
        return {
            "title": c.get("name"),
            "price_toman": _toman(price),
            "original_price_toman": _toman(primary)
                if primary and price and primary > price else None,
            "stock": c.get("stock"),
            "in_stock": 1 if c.get("IsAvailable") else 0,
        }

    new_pids, changed, price_changes, stock_changes = [], {}, [], []
    for pid, card in cards.items():
        vals = card_vals(card)
        old = existing.get(pid)
        if old is None or old["deleted_at"] is not None:
            new_pids.append(pid)
            continue
        diffs = {k: (old[k], v) for k, v in vals.items()
                 if old[k] is not None and v is not None and old[k] != v}
        # A price appearing/disappearing also counts.
        for k in ("price_toman", "original_price_toman"):
            if (old[k] is None) != (vals[k] is None):
                diffs[k] = (old[k], vals[k])
        if diffs:
            changed[pid] = diffs
            if "price_toman" in diffs or "original_price_toman" in diffs:
                price_changes.append(pid)
            if "stock" in diffs or "in_stock" in diffs:
                stock_changes.append(pid)
    # Only products seen in the previous scan can be declared gone: ~94
    # canonical rows never appear in list scans (40 matched) and must
    # never be soft-deleted for list absence (seller guard 2026-12-20).
    # The previous scan cohort shares one fetched_at (the run's `now`),
    # so its timestamp is the mode among live available rows. A fixed
    # 48h window missed 23 gone products on 2026-12-30 after a 2-day
    # Basalam outage pushed the last successful scan past 48h.
    from collections import Counter
    cohort = Counter(old["fetched_at"] for old in existing.values()
                     if old["deleted_at"] is None
                     and old["basalam_status"] == "در دسترس"
                     and old["fetched_at"]).most_common(1)
    prev_scan_at = cohort[0][0] if cohort else None
    missing = [pid for pid, old in existing.items()
               if pid not in cards and old["deleted_at"] is None
               and old["basalam_status"] == "در دسترس"
               and prev_scan_at is not None
               and old["fetched_at"] == prev_scan_at]
    print(f"new={len(new_pids)} changed={len(changed)} "
          f"price={len(price_changes)} stock={len(stock_changes)} "
          f"missing={len(missing)}", flush=True)

    # Detail fetch for new + changed only.
    details, failures = {}, []
    for pid in sorted(set(new_pids) | set(changed)):
        try:
            status, body = p.get(f"{CORE}/product/{pid}")
        except Blocked as e:
            print(f"BLOCKED during details: {e}; no writes", flush=True)
            return 3
        if status == 404 or body is None:
            failures.append({"pid": pid, "error": f"HTTP {status}"})
            continue
        details[pid] = body
    print(f"details fetched={len(details)} failures={failures} "
          f"requests={p.requests_made}", flush=True)

    raw_added = photos_added = photos_removed = 0
    with db:  # single transaction
        def add_raw(source, entity, ext_id, payload):
            nonlocal raw_added
            cur = db.execute(
                "INSERT OR IGNORE INTO source_raw"
                "(source,entity,external_id,payload_json,payload_hash,"
                "fetched_at) VALUES(?,?,?,?,?,?)",
                (source, entity, str(ext_id),
                 json.dumps(payload, ensure_ascii=False, sort_keys=True),
                 _hash(payload), now))
            raw_added += cur.rowcount

        add_raw("basalam", "shop", shop.get("id"), shop)
        for pid in details:
            add_raw("basalam-list", "product_card", pid, cards[pid])
            add_raw("basalam", "product_detail", pid, details[pid])

        # Unchanged scanned products: refresh fetched_at + sales/free-ship.
        db.executemany(
            "UPDATE basalam_products SET fetched_at=?, sales_count="
            "COALESCE(?,sales_count), free_shipping=? WHERE pid=?",
            [(now, cards[pid].get("sales_count"),
              1 if cards[pid].get("isFreeShipping") else 0, pid)
             for pid in cards if pid not in details
             and pid in existing and existing[pid]["deleted_at"] is None])

        for pid, d in details.items():
            price, primary = d.get("price"), d.get("primary_price")
            disc = d.get("discount") or {}
            discount_pct = disc.get("discount_percent")
            if discount_pct is None and primary and price and primary > price:
                discount_pct = round((1 - price / primary) * 100)
            limits = ((d.get("free_shipping") or {}).get("meta_data")
                      or {}).get("limits") or {}
            row = {
                "pid": pid, "title": d.get("title"),
                "price_toman": _toman(price),
                "original_price_toman": _toman(primary)
                    if primary and price and primary > price else None,
                "purchase_price_rial": purchase_price_rial(
                    _toman(primary) if primary else _toman(price)),
                "discount_pct": discount_pct,
                "discount_ends": disc.get("rollback_at"),
                "in_stock": 1 if d.get("is_available") else 0,
                "stock": d.get("inventory"),
                "prep_days": d.get("preparation_day"),
                "weight_g": d.get("net_weight"),
                "sales_count": cards[pid].get("sales_count"),
                "free_shipping": 1 if d.get("is_free_shipping") else 0,
                "free_shipping_over_toman": _toman(limits.get("to_iran")),
                "rating": d.get("rating") or None,
                "review_count": d.get("review_count"),
                "category_path": _category_path(d.get("category")),
                "category_id": (d.get("category") or {}).get("id"),
                "description": d.get("description"),
                "url": f"https://basalam.com/p/{pid}",
                "packaged_weight_g": d.get("packaged_weight"),
                "packaging_dimensions_json": json.dumps(
                    d.get("packaging_dimensions"), ensure_ascii=False)
                    if d.get("packaging_dimensions") is not None else None,
                "unit_type": (d.get("unit_type") or {}).get("title"),
                "unit_quantity": d.get("unit_quantity"),
                "per_piece_wording": 1 if any(
                    w in " ".join([d.get("title") or "",
                                   d.get("description") or ""]
                                  + [str(a.get("value") or "")
                                     for a in d.get("attributes") or []])
                    for w in ("یک عدد", "تک مهره", "قیمت برای یک",
                              "هر عدد")) else 0,
                "basalam_status": (d.get("status") or {}).get("title"),
                "fetched_at": now,
            }
            cols = list(row)
            db.execute(
                f"INSERT INTO basalam_products({','.join(cols)}) "
                f"VALUES({','.join('?' * len(cols))}) "
                f"ON CONFLICT(pid) DO UPDATE SET " +
                ",".join(f"{c}=excluded.{c}" for c in cols if c != "pid") +
                ",deleted_at=NULL,deleted_reason=NULL,deleted_by=NULL,"
                "deleted_ref=NULL",
                [row[c] for c in cols])
            db.execute(
                "INSERT OR IGNORE INTO basalam_price_history"
                "(pid,price_toman,original_price_toman,stock,observed_at)"
                " VALUES(?,?,?,?,?)",
                (pid, row["price_toman"], row["original_price_toman"],
                 row["stock"], today_tehran))

            # Photos: sync album by URL (multiset). Reorder updates
            # position in place (score/labels stay attached); a photo
            # gone from the album is soft-deleted, never hard-deleted
            # (FK from scores/main/labels + seller soft-delete rule);
            # a returning photo is revived. Score script then
            # reselects main photo / tags among live photos.
            new_photos = []
            for i, ph in enumerate(d.get("photos") or [], 1):
                url = ph.get("large") or ph.get("medium") or ph.get("small")
                if url:
                    new_photos.append((i, url, _original_url(url)))
            existing_photos = {}
            for r in db.execute(
                    "SELECT id,position,url,deleted_at FROM basalam_photos"
                    " WHERE pid=? ORDER BY id", (pid,)):
                existing_photos.setdefault(r[2], []).append(r)
            matched_photos = []
            for pos, url, orig in new_photos:
                bucket = existing_photos.get(url) or []
                if bucket:
                    matched_photos.append((bucket.pop(0), pos, orig))
                else:
                    cur = db.execute(
                        "INSERT OR IGNORE INTO basalam_photos"
                        "(pid,position,url,original_url) VALUES(?,?,?,?)",
                        (pid, pos, url, orig))
                    photos_added += cur.rowcount
            # Two-phase position update: UNIQUE(pid,position,url) must
            # not collide mid-swap (duplicate URLs in one album).
            for row, pos, orig in matched_photos:
                if row[1] != pos or row[3] is not None:
                    db.execute(
                        "UPDATE basalam_photos SET position=-id WHERE id=?",
                        (row[0],))
            for row, pos, orig in matched_photos:
                if row[1] != pos or row[3] is not None:
                    db.execute(
                        "UPDATE basalam_photos SET position=?,"
                        "original_url=?,deleted_at=NULL,"
                        "deleted_reason=NULL WHERE id=?",
                        (pos, orig, row[0]))
                    if row[3] is not None:
                        photos_added += 1
            for bucket in existing_photos.values():
                for row in bucket:
                    if row[3] is None:
                        db.execute(
                            "UPDATE basalam_photos SET deleted_at=?,"
                            "deleted_reason=? WHERE id=?",
                            (now, f"not in javaheri_masih album "
                                  f"{today_tehran}", row[0]))
                        photos_removed += 1

            db.execute("DELETE FROM basalam_attributes WHERE pid=?", (pid,))
            db.executemany(
                "INSERT OR IGNORE INTO basalam_attributes(pid,name,value)"
                " VALUES(?,?,?)",
                [(pid, a.get("key"), a.get("value"))
                 for a in d.get("attributes") or []])
            db.execute("DELETE FROM basalam_options WHERE pid=?", (pid,))
            opts = []
            for i, o in enumerate(d.get("variants") or [], 1):
                name = ", ".join(
                    str((x.get("value") or {}).get("title"))
                    for x in o.get("properties") or []
                    if (x.get("value") or {}).get("title")) or None
                opts.append((pid, i, o.get("id"), name,
                             _toman(o.get("price")), o.get("stock"),
                             json.dumps(o, ensure_ascii=False,
                                        sort_keys=True)))
            db.executemany(
                "INSERT OR IGNORE INTO basalam_options"
                "(pid,position,option_id,name,price_toman,stock,raw_json)"
                " VALUES(?,?,?,?,?,?,?)", opts)

        for pid in missing:
            db.execute(
                "UPDATE basalam_products SET deleted_at=?,"
                "deleted_reason=?,deleted_by='muse-main',"
                "deleted_ref='basalam-weekly-info-check' WHERE pid=?",
                (now, f"not in javaheri_masih list scan {today_tehran}", pid))

        summary = (
            f"Basalam javaheri_masih daily refresh {today_tehran}: "
            f"scanned {len(cards)}, new {len(new_pids)}, "
            f"price changes {len(price_changes)}, "
            f"stock changes {len(stock_changes)}, "
            f"soft-deleted {len(missing)}")
        cur = db.execute(
            "INSERT INTO actions(action_type,actor,created_at,external_ref,"
            "summary,payload_json) VALUES('basalam_daily_refresh',"
            "'muse-main',?,?,?,?)",
            (now, f"basalam-daily-{today_tehran}", summary,
             json.dumps({"scanned": len(cards), "total_reported": total,
                         "new": new_pids, "price_changes": price_changes,
                         "stock_changes": stock_changes,
                         "missing": missing, "failures": failures,
                         "photos_added": photos_added,
                         "photos_removed": photos_removed,
                         "requests": p.requests_made},
                        ensure_ascii=False)))
        action_id = cur.lastrowid
        for pid in sorted(set(new_pids) | set(price_changes)
                          | set(stock_changes) | set(missing)):
            role = "basalam_refresh"  # registered enum value
            db.execute(
                "INSERT OR IGNORE INTO action_products"
                "(action_id,dkp,basalam_pid,role) VALUES(?,?,?,?)",
                (action_id, matched.get(pid), pid, role))

    fk = db.execute("PRAGMA foreign_key_check").fetchall()
    integrity = db.execute("PRAGMA integrity_check").fetchone()[0]
    result = {
        "date": today_tehran, "scanned": len(cards),
        "total_reported": total, "new": new_pids,
        "changed": len(changed), "price_changes": price_changes,
        "stock_changes": len(stock_changes), "missing": missing,
        "details": len(details), "failures": failures,
        "raw_added": raw_added, "photos_added": photos_added,
        "photos_removed": photos_removed, "requests": p.requests_made,
        "backup": str(backup), "fk_violations": len(fk),
        "integrity": integrity,
        "price_change_detail": [
            {"pid": pid, "title": existing[pid]["title"],
             "dkp": matched.get(pid),
             "old_price_toman": existing[pid]["price_toman"],
             "old_original_toman": existing[pid]["original_price_toman"],
             "new_price_toman": card_vals(cards[pid])["price_toman"],
             "new_original_toman":
                 card_vals(cards[pid])["original_price_toman"]}
            for pid in price_changes],
        "new_detail": [
            {"pid": pid, "title": cards[pid].get("name"),
             **card_vals(cards[pid])} for pid in new_pids],
        "missing_detail": [
            {"pid": pid, "title": existing[pid]["title"],
             "dkp": matched.get(pid)} for pid in missing],
    }
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
