#!/usr/bin/env python3
"""Price flow dry-run: Basalam (canonical) -> purchase/sale computation -> diff.
No panel write in dry-run. Rules: purchase=70% Basalam undiscounted;
active variant weekly sync = current Basalam price x1.4, never decreased.
Toman/Rial explicit. AV01 DKP-23188873 guarded (deletion ticket pending)."""
from __future__ import annotations
import argparse, sqlite3
from pathlib import Path
GUARDED = {"DKP-23188873"}
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--db",default=str(Path.home()/"workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--dry-run",action="store_true",required=True)
    a=ap.parse_args()
    db=sqlite3.connect(f"file:{a.db}?mode=ro",uri=True)
    rows=db.execute("""SELECT p.dkp,v.variant_id,v.price_sale_rial,b.price_toman,
        b.original_price_toman FROM dk_variants v
        JOIN dk_products p ON p.dkp=v.dkp AND p.deleted_at IS NULL
        JOIN matches m ON m.dkp=p.dkp AND m.deleted_at IS NULL
        JOIN basalam_products b ON b.pid=m.basalam_pid
        WHERE v.active=1 AND v.deleted_at IS NULL""").fetchall()
    changes=blocked=same=0
    for dkp,vid,sale,price_t,orig_t in rows:
        if dkp in GUARDED:
            blocked+=1; print("GUARDED",dkp,vid); continue
        if not price_t: continue
        target=int(round(price_t*10*1.4/100.0)*100)
        purchase=int(round((orig_t or price_t)*10*0.7/100.0)*100)
        if sale is not None and target>sale:
            changes+=1
            if changes<=20: print(f"CHANGE {dkp} variant={vid} sale {sale} -> {target} Rial (purchase {purchase} Rial, Basalam {price_t} Toman)")
        else:
            same+=1
    print(f"active matched variants={len(rows)} would_raise={changes} unchanged_or_never_decrease={same} guarded={blocked}")
if __name__=="__main__": main()
