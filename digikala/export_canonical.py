#!/usr/bin/env python3
"""Deterministic PUBLIC export of canonical.db -> digikala/canonical.sql.gz
(gzip, mtime=0; plain SQL exceeded GitHub 100MiB limit 2026-12-25.
Rebuild: gunzip -c digikala/canonical.sql.gz | sqlite3 canonical.db).

Privacy (review P0, 2026-12-21): operational tables are EXCLUDED —
orders/items/packages/shipments/settlements/procurement/goals/stock
confirmations/feature requests/match skips and raw source payloads
stay in the local canonical DB only (incl. basalam_alerts/
basalam_alert_bundles ack/delivery state; chat IDs, names, financial
rows never enter the public repo). Schema still creates them empty
so a restore works; operational data re-syncs from the bot/panel.
Sorted rows, stable quoting; export->import->export identical."""
from __future__ import annotations
import argparse, gzip, hashlib, sqlite3
from pathlib import Path
HERE = Path(__file__).resolve().parent
TABLES = ["enum_registry","enum_columns","schema_migrations","meta_kv","dk_products","dk_variants",
 "dk_photos","dk_attributes","dk_status_history","dk_price_history",
 "dk_buyer_questions","dk_tickets","dk_promotions","dk_seller_performance","basalam_shop",
 "basalam_products","basalam_photos","basalam_attributes","basalam_options",
 "basalam_price_history","matches","duplicate_cases","match_candidates",
 "manual_matches","counterpart_resolutions","actions","action_products","batches","legacy_drafts","catalog_joins","approved_titles",
 "data_dictionary","model_codes","rejection_reasons","answer_library","dk_returns",
 "pricing_ramp","basalam_photo_scores",
 "basalam_product_main_photo","photo_scoring_config",
 "basalam_product_photo_tags","basalam_registration_park_tags",
 "basalam_photo_labels",
 "photo_outcome_feedback","basalam_photo_mask_checks",
 "photo_outcomes","photo_recalibration_runs","basalam_photo_checks",
 "basalam_product_photo_checks","photo_ab_experiments","photo_ab_assignments",
 "dk_registration_coverage","dk_registration_experience",
 "dk_registration_event_reasons","dk_field_provenance",
 "basalam_daily_snapshots","basalam_product_tracking","account_claims"]
# Actor columns may carry platform/chat identity: export platform only.
REDACT = {"manual_matches": {"matched_by"}, "duplicate_cases": {"recorded_by"},
          "actions": {"actor"}}
def q(v):
    if v is None: return "NULL"
    if isinstance(v,(int,float)): return repr(v)
    return "'" + str(v).replace("'","''") + "'"
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default=str(Path.home()/"workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--out",default=str(HERE/"canonical.sql.gz"))
    a=ap.parse_args()
    db=sqlite3.connect(f"file:{a.db}?mode=ro",uri=True)
    # Freshness stamp (seller 2026-12-22: freshest data in the DB, no
    # inter-account discrepancy). Derived only from DB content, so the
    # export stays deterministic: any account can compare the stamp in
    # the pulled canonical.sql.gz against its local DB before working
    # and must rebuild from it (gunzip) when the stamp is newer.
    # digikala/check_data_freshness.py verifies stamp vs canonical.db.
    meta=dict(db.execute("SELECT key,value FROM meta_kv"))
    pairs=db.execute("SELECT dkp,basalam_pid FROM matches "
                     "WHERE deleted_at IS NULL ORDER BY dkp").fetchall()
    pairs_hash=hashlib.sha256(
        "\n".join(f"{d}|{p}" for d,p in pairs).encode()).hexdigest()
    stamp=(f"-- freshness panel_scan_last_complete={meta.get('panel_scan_last_complete','?').replace(' ',';')} "
           f"matches={len(pairs)} matches_sha256={pairs_hash} "
           f"dk_products={db.execute('SELECT COUNT(*) FROM dk_products').fetchone()[0]} "
           f"duplicate_cases={db.execute('SELECT COUNT(*) FROM duplicate_cases').fetchone()[0]}")
    lines=["-- canonical export v4; see DATABASE.md",stamp,
           "PRAGMA foreign_keys=OFF;","BEGIN TRANSACTION;"]
    schema=(HERE/"schema_v4.sql").read_text().replace("PRAGMA journal_mode=WAL;","").replace("PRAGMA foreign_keys=ON;","")
    # Guard (2026-12-29): export once shipped INSERTs for
    # counterpart_resolutions without its CREATE (schema appended after
    # the export was generated), breaking plain rebuild. Fail loudly if
    # any exported table lacks a CREATE in the schema text.
    import re
    missing=[t for t in TABLES
             if not re.search(rf"CREATE TABLE( IF NOT EXISTS)?\s+{t}\b",schema)]
    if missing:
        raise SystemExit(f"schema_v4.sql lacks CREATE TABLE for exported: {missing}")
    lines.append(schema)
    for t in TABLES:
        cols=sorted(r[1] for r in db.execute(f"PRAGMA table_info({t})"))
        order=",".join(f'"{c}"' for c in cols)
        def _vals(row):
            out=[]
            for c,v in zip(cols,row):
                if c in REDACT.get(t,set()) and v:
                    v=str(v).split(":")[0].split()[0]
                    if v not in ("telegram","bale","muse-main","seller","system"):
                        v="redacted"
                out.append(q(v))
            return ",".join(out)
        rows=[f"INSERT INTO {t}({','.join(cols)}) VALUES({_vals(row)});"
              for row in db.execute(f"SELECT {order} FROM {t}")]
        lines.extend(sorted(rows))
    lines += ["COMMIT;","PRAGMA foreign_keys=ON;"]
    text="\n".join(lines)+"\n"
    if a.out.endswith(".gz"):
        with open(a.out,"wb") as f:
            f.write(gzip.compress(text.encode(),compresslevel=9,mtime=0))
    else:
        Path(a.out).write_text(text)
    print("wrote",a.out,Path(a.out).stat().st_size)
if __name__=="__main__": main()
