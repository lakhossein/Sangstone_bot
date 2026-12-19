#!/usr/bin/env python3
"""Regenerate the Sangstone bot seed basalam_map.json from products.sql.

Source of truth is the one-to-one digikala_basalam_matches table (FKs,
UNIQUE basalam_pid, Basalam + Digikala links). The bot seed carries
dkp number + basalam_pid + Digikala title; the bot reseeds its
basalam_map table automatically when the seed file hash changes.

Usage:
  python3 digikala/regen_bot_basalam_map.py [--products-sql PATH]
      [--out PATH ...]   (default: repo-root basalam_map.json and
                          ~/workspace/sangstonebot/basalam_map.json if present)
"""
import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--products-sql", default=str(REPO / "digikala/products.sql"))
    ap.add_argument("--out", action="append", default=[])
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        db = Path(td) / "products.db"
        con = sqlite3.connect(db)
        con.executescript(Path(args.products_sql).read_text(encoding="utf-8"))
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise SystemExit(f"foreign_key_check failed: {fk[:5]}")
        rows = con.execute(
            "SELECT m.dkp, m.basalam_pid, d.title FROM digikala_basalam_matches m "
            "JOIN digikala_products d ON d.dkp = m.dkp ORDER BY m.dkp").fetchall()
        con.close()
    seed = [{"dkp": dkp.removeprefix("DKP-"), "basalam_pid": pid, "title": title or ""}
            for dkp, pid, title in rows]
    if len({r["dkp"] for r in seed}) != len(seed) or \
            len({r["basalam_pid"] for r in seed}) != len(seed):
        raise SystemExit("one-to-one violation in seed")
    outs = [Path(p) for p in args.out] or [REPO / "basalam_map.json"]
    live = Path.home() / "workspace/sangstonebot/basalam_map.json"
    if not args.out and live.parent.exists() and live.resolve() != outs[0].resolve():
        outs.append(live)
    text = json.dumps(seed, ensure_ascii=False)
    for out in outs:
        out.write_text(text, encoding="utf-8")
        print(f"wrote {out} rows={len(seed)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
