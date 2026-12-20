#!/usr/bin/env python3
"""Deterministic text export of canonical.db -> digikala/canonical.sql.
Sorted rows, stable quoting; export->import->export must be identical.
Excludes nothing canonical (personal data already redacted at ingest)."""
from __future__ import annotations
import argparse, sqlite3
from pathlib import Path
HERE = Path(__file__).resolve().parent
TABLES = ["schema_migrations","meta_kv","source_raw","dk_products","dk_variants",
 "dk_photos","dk_attributes","dk_status_history","dk_price_history",
 "dk_buyer_questions","dk_tickets","dk_orders","dk_order_items","dk_packages",
 "dk_settlements","dk_promotions","dk_seller_performance","basalam_shop",
 "basalam_products","basalam_photos","basalam_attributes","basalam_options",
 "basalam_price_history","matches","duplicate_cases","match_candidates",
 "manual_matches","actions","action_products","batches","legacy_drafts","catalog_joins","approved_titles",
 "data_dictionary","model_codes","rejection_reasons","answer_library","dk_returns",
 "pricing_ramp","dk_order_item_procurement","sales_goals",
 "bot_match_skips","bot_stock_confirmations","bot_feature_requests"]
def q(v):
    if v is None: return "NULL"
    if isinstance(v,(int,float)): return repr(v)
    return "'" + str(v).replace("'","''") + "'"
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default=str(Path.home()/"workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--out",default=str(HERE/"canonical.sql"))
    a=ap.parse_args()
    db=sqlite3.connect(f"file:{a.db}?mode=ro",uri=True)
    lines=["-- canonical export v4; see DATABASE.md","PRAGMA foreign_keys=OFF;","BEGIN TRANSACTION;"]
    lines.append((HERE/"schema_v4.sql").read_text().replace("PRAGMA journal_mode=WAL;","").replace("PRAGMA foreign_keys=ON;",""))
    for t in TABLES:
        cols=sorted(r[1] for r in db.execute(f"PRAGMA table_info({t})"))
        order=",".join(f'"{c}"' for c in cols)
        rows=[f"INSERT INTO {t}({','.join(cols)}) VALUES({','.join(q(v) for v in row)});"
              for row in db.execute(f"SELECT {order} FROM {t}")]
        lines.extend(sorted(rows))
    lines += ["COMMIT;","PRAGMA foreign_keys=ON;"]
    Path(a.out).write_text("\n".join(lines)+"\n")
    print("wrote",a.out,Path(a.out).stat().st_size)
if __name__=="__main__": main()
