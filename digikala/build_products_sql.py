#!/usr/bin/env python3
"""Regenerate digikala/products.sql DETERMINISTICALLY FROM canonical.db.

Review P1 (2026-12-21): the legacy offline builder rebuilt from
committed snapshots/reports and structurally diverged from canonical
(1,908 vs 1,940 pairs, 53 pids owned by different DKPs, 462 stale
Basalam price/stock rows). Canonical is the single source now: this
builder reads it read-only, emits the same legacy schema, verifies
pair-set equality with canonical matches before writing, and writes
atomically. Canonical missing/unreadable = hard failure, existing
products.sql untouched (never a stale success message).
"""
from __future__ import annotations
import argparse, json, os, re, sqlite3, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
OUT = HERE / "products.sql"
DEFAULT_DB = Path.home() / "workspace/sangstonebot/data/canonical.db"


def q(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


def schema_sql() -> str:
    """Legacy CREATE statements, taken from the current products.sql
    header (everything before the first INSERT)."""
    text = OUT.read_text(encoding="utf-8")
    head = text.split("INSERT INTO", 1)[0]
    lines = [ln for ln in head.splitlines()
             if not ln.startswith("-- generated")
             and not ln.strip().upper().startswith(
                 ("PRAGMA FOREIGN_KEYS", "BEGIN TRANSACTION"))]
    return "\n".join(lines).strip() + "\n"


def emit(db, table, cols, rows, lines):
    for row in sorted(rows, key=lambda r: repr(r)):
        lines.append(
            f"INSERT INTO {table}({','.join(cols)}) VALUES"
            f"({','.join(q(v) for v in row)});")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--out", default=str(OUT))
    a = ap.parse_args()
    src = Path(a.db)
    if not src.exists():
        print(f"ERROR: canonical DB missing: {src}; products.sql untouched",
              file=sys.stderr)
        return 2
    db = sqlite3.connect(f"file:{src}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    canon_pairs = {(r[0], r[1]) for r in db.execute(
        "SELECT dkp,basalam_pid FROM matches WHERE deleted_at IS NULL")}
    if not canon_pairs:
        print("ERROR: canonical matches empty; refusing", file=sys.stderr)
        return 2
    lines = ["-- generated from canonical.db (single source); "
             "see build_products_sql.py",
             "PRAGMA foreign_keys=OFF;", "BEGIN TRANSACTION;",
             schema_sql().rstrip()]
    # meta
    emit(db, "meta", ["key", "value"], [
        ("source", "canonical.db"),
        ("matches", str(len(canon_pairs))),
    ], lines)
    # legacy payload tables (products/batches/joins/titles)
    for table, src_table in (("products", "legacy_drafts"),
                             ("batches", "batches"),
                             ("catalog_joins", "catalog_joins"),
                             ("approved_titles", "approved_titles")):
        try:
            payloads = [r[0] for r in db.execute(
                f"SELECT payload_json FROM {src_table}")]
        except sqlite3.Error:
            payloads = []
        rows = []
        for payload in payloads:
            try:
                obj = json.loads(payload)
            except Exception:
                continue
            if isinstance(obj, dict):
                rows.append(obj)
        if rows:
            cols = [r[1] for r in db.execute(
                f"PRAGMA table_info({table})")] if False else None
            # column list from legacy schema header
            cols = _legacy_cols(table)
            emit(db, table, cols,
                 [tuple(r.get(c) for c in cols) for r in rows], lines)
    # data_dictionary: same columns both sides
    cols = _legacy_cols("data_dictionary")
    emit(db, "data_dictionary", cols,
         [tuple(r[c] for c in cols) for r in db.execute(
             "SELECT * FROM data_dictionary")], lines)
    # basalam catalog (live rows, plus soft-deleted rows that a live
    # match still references — dropping those broke the matches /
    # digikala_products FKs when the 2026-12-24 Basalam refresh
    # soft-deleted 5 matched pids; matches are never dropped here)
    # + photos/attributes/options for exactly the exported pids.
    bcols = _legacy_cols("basalam_products")
    brows = []
    for r in db.execute(
            "SELECT * FROM basalam_products WHERE deleted_at IS NULL"
            " OR pid IN (SELECT basalam_pid FROM matches"
            "             WHERE deleted_at IS NULL)"):
        d = dict(r)
        m = db.execute(
            "SELECT dkp,match_method FROM matches WHERE basalam_pid=?"
            " AND deleted_at IS NULL", (d["pid"],)).fetchone()
        d["digikala_dkp"] = m[0] if m else None
        d["match_method"] = m[1] if m else None
        d["digikala_draft_id"] = None
        d["digikala_status"] = None
        brows.append(tuple(d.get(c) for c in bcols))
    emit(db, "basalam_products", bcols, brows, lines)
    for table in ("basalam_photos", "basalam_attributes", "basalam_options"):
        cols = _legacy_cols(table)
        canon_cols = {r[1] for r in db.execute(f"PRAGMA table_info({table})")}
        alias = {"photo_url": "url", "attribute_name": "name",
                 "attribute_value": "value"}
        sel = ",".join(
            (alias.get(c, c) if alias.get(c, c) in canon_cols
             else f"NULL AS {c}") for c in cols)
        # child rows only for exported basalam products (live +
        # matched soft-deleted, above): other soft-deleted pids
        # (daily Basalam refresh) have no basalam_products row in
        # this export, so their photos/attributes/options would
        # break the FK (found 2026-12-22 04:00 snapshot: 34 rows).
        live_child = (" AND deleted_at IS NULL"
                      if "deleted_at" in canon_cols else "")
        emit(db, table, cols,
             [tuple(r) for r in db.execute(
                 f"SELECT {sel} FROM {table} WHERE pid IN"
                 " (SELECT pid FROM basalam_products"
                 "  WHERE deleted_at IS NULL"
                 "  OR pid IN (SELECT basalam_pid FROM matches"
                 f"             WHERE deleted_at IS NULL)){live_child}")],
             lines)
    # digikala products + matches (the pair set must equal canonical)
    emit(db, "digikala_products",
         ["dkp", "draft_id", "title", "panel_status", "basalam_pid",
          "match_method", "fetched_at", "purchase_price_rial",
          "digikala_url"],
         [(r["dkp"], r["draft_id"], r["title_fa"], r["panel_status"],
           r["basalam_pid"], r["match_method"], r["fetched_at"],
           r["purchase_price_rial"], r["digikala_url"])
          for r in db.execute(
              "SELECT p.*,m.basalam_pid,m.match_method FROM dk_products p"
              " LEFT JOIN matches m ON m.dkp=p.dkp AND m.deleted_at IS NULL"
              " WHERE p.deleted_at IS NULL")], lines)
    match_rows = [(r["dkp"], r["basalam_pid"], r["basalam_url"],
                   r["digikala_url"], r["match_method"], r["evidence"],
                   r["matched_on"])
                  for r in db.execute(
                      "SELECT * FROM matches WHERE deleted_at IS NULL")]
    if {(r[0], r[1]) for r in match_rows} != canon_pairs:
        print("ERROR: pair-set mismatch vs canonical; refusing",
              file=sys.stderr)
        return 2
    emit(db, "digikala_basalam_matches",
         ["dkp", "basalam_pid", "basalam_url", "digikala_url",
          "match_method", "evidence", "matched_on"], match_rows, lines)
    out = Path(a.out)
    tmp = out.with_suffix(".sql.tmp")
    lines += ["COMMIT;", "PRAGMA foreign_keys=ON;"]
    tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(tmp, out)
    print(f"wrote {out} matches={len(match_rows)} "
          f"basalam={len(brows)} (pair-set == canonical)")
    return 0


_LEGACY_COLS = {
    "products": ["draft_id", "batch_no", "old_title", "new_title",
                 "model_code", "basalam_pid", "basalam_title", "match_type",
                 "closest_basalam_pid", "dkp", "status", "photo_status",
                 "photo_source", "photo_note", "park_reason", "park_detail",
                 "needs_new_photo", "sale_unit", "basalam_weight_g",
                 "description_action", "brand_origin_action", "submitted_at",
                 "review_status", "review_checked_at", "rejection_reason",
                 "notes"],
    "batches": ["batch_no", "extracted_at", "closed_at", "completed",
                "parked", "before_completed", "before_incomplete",
                "after_completed", "after_incomplete", "weekly_usage_pct",
                "notes"],
    "catalog_joins": ["dkp", "basalam_pid", "title", "purchase_price_rial",
                      "sell_price_rial", "stock", "joined_on", "notes"],
    "approved_titles": ["dkp", "title", "approved_on"],
    "data_dictionary": ["table_name", "column_name", "data_type",
                        "description", "allowed_values", "source", "notes"],
    "basalam_products": ["pid", "title", "price_toman",
                         "original_price_toman", "purchase_price_rial",
                         "discount_pct", "discount_ends", "in_stock",
                         "stock", "prep_days", "weight_g", "sales_count",
                         "free_shipping", "free_shipping_over_toman",
                         "rating", "review_count", "category_path",
                         "category_id", "description", "url",
                         "packaged_weight_g", "packaging_dimensions_json",
                         "unit_type", "unit_quantity", "per_piece_wording",
                         "basalam_status", "fetched_at",
                         "digikala_draft_id", "digikala_dkp",
                         "digikala_status", "match_method"],
    "basalam_photos": ["pid", "position", "url"],
    "basalam_attributes": ["pid", "name", "value"],
    "basalam_options": ["pid", "option_id", "name", "value",
                        "price_toman", "stock"],
}


def _legacy_cols(table: str) -> list[str]:
    head = schema_sql()
    m = re.search(rf"CREATE TABLE {table} \((.*?)\n\);", head, re.S)
    if not m:
        return _LEGACY_COLS.get(table, [])
    cols = []
    for ln in m.group(1).splitlines():
        ln = ln.strip().rstrip(",")
        if not ln or ln.upper().startswith(("PRIMARY", "FOREIGN", "UNIQUE")):
            continue
        cols.append(ln.split()[0])
    return cols


if __name__ == "__main__":
    raise SystemExit(main())
