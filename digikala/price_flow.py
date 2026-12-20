#!/usr/bin/env python3
"""Price flow entry point — superseded by pricing_ramp.py (2026-12-20).

Single purchase-based rule: purchase = 70% Basalam undiscounted;
target sale = max(2.43*purchase, (purchase+22,000 Toman)/0.448),
rounded up to 100 Rial; active variants ramp +5%/week to target.
--dry-run kept for compatibility: recomputes pricing_ramp, no panel write.
"""
from __future__ import annotations
import argparse, sqlite3
import pricing_ramp

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=pricing_ramp.DB_DEFAULT)
    ap.add_argument("--dry-run", action="store_true", required=True)
    a = ap.parse_args()
    db = sqlite3.connect(a.db)
    ramping = pricing_ramp.recompute(db)
    for r in ramping[:20]:
        print(f"STEP {r['dkp']} variant={r['variant_id']} "
              f"{r['current_rial']} -> {r['next_step_rial']} Rial "
              f"(target {r['target_rial']}, purchase {r['purchase_rial']})")

if __name__ == "__main__":
    main()
