#!/usr/bin/env python3
"""Regenerate the Sangstone bot seeds from canonical.db.

v1.15.2 root fix: this script used to read the legacy products.sql
(1,844 matches) while canonical.db already held 1,870 — the bot
seed stayed stale and reconcile kept reverting canonical transfers
(seller 2026-12-20: aventurine DKP-23578584 showed unmatched in the
bot). Source of truth is now canonical.db matches (one-to-one,
FK-checked) + dk_products for the catalog seed. products.sql is
only a fallback when canonical.db is missing.

Writes basalam_map.json and digikala_catalog.json (repo root + live
bot tree when present). The bot reseeds automatically when a seed
file hash changes; canonical sync at startup/refresh is the
authority, seeds are the shipped snapshot.

Usage:
  python3 digikala/regen_bot_basalam_map.py [--canonical PATH]
      [--out PATH ...]   (map outputs; catalog seed goes beside each)
"""
import argparse
import json
import sqlite3
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--canonical", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--products-sql", default=str(REPO / "digikala/products.sql"))
    ap.add_argument("--out", action="append", default=[])
    args = ap.parse_args()

    catalog = []
    basalam_catalog = []
    canon = Path(args.canonical)
    if canon.exists():
        con = sqlite3.connect(f"file:{canon}?mode=ro", uri=True)
        fk = con.execute("PRAGMA foreign_key_check").fetchall()
        if fk:
            raise SystemExit(f"foreign_key_check failed: {fk[:5]}")
        rows = con.execute(
            "SELECT m.dkp, m.basalam_pid, COALESCE(p.title_fa,'') "
            "FROM matches m LEFT JOIN dk_products p ON p.dkp = m.dkp "
            "WHERE m.deleted_at IS NULL ORDER BY m.dkp").fetchall()
        catalog = [
            {"dkp": dkp.removeprefix("DKP-"), "draft_id": draft,
             "title": title or "", "panel_status": status or "",
             "basalam_pid": pid}
            for dkp, draft, title, status, pid in con.execute(
                "SELECT p.dkp, p.draft_id, p.title_fa, p.panel_status, "
                "m.basalam_pid FROM dk_products p "
                "LEFT JOIN matches m ON m.dkp = p.dkp "
                "AND m.deleted_at IS NULL "
                "WHERE p.dkp LIKE 'DKP-%' AND p.deleted_at IS NULL "
                "ORDER BY p.dkp")]
        basalam_catalog = [
            {"pid": pid, "title": title or "",
             "price_toman": price or 0,
             "original_price_toman": original or 0,
             "stock": stock or 0, "photo_url": photo or "",
             "vendor": "javaheri_masih"}
            for pid, title, price, original, stock, photo in con.execute(
                "SELECT b.pid, b.title, b.price_toman,"
                " b.original_price_toman, b.stock,"
                " (SELECT url FROM basalam_photos ph WHERE ph.pid=b.pid"
                "  ORDER BY ph.position LIMIT 1)"
                " FROM basalam_products b WHERE b.deleted_at IS NULL"
                " ORDER BY b.pid")]
        con.close()
    else:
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
        if catalog:
            cat_out = out.parent / "digikala_catalog.json"
            # Canonical holds completed products only; preserve the
            # incomplete-draft rows already in the seed (dkp null)
            # so a reseed never loses the draft catalog.
            drafts = []
            if cat_out.exists():
                try:
                    drafts = [r for r in json.loads(
                        cat_out.read_text(encoding="utf-8"))
                        if not r.get("dkp") and r.get("draft_id")]
                except Exception:
                    drafts = []
            if basalam_catalog:
                bc_out = out.parent / "basalam_catalog.json"
                bc_out.write_text(json.dumps(basalam_catalog,
                                             ensure_ascii=False),
                                  encoding="utf-8")
                print(f"wrote {bc_out} rows={len(basalam_catalog)}")
            merged = catalog + drafts
            cat_out.write_text(json.dumps(merged, ensure_ascii=False),
                               encoding="utf-8")
            print(f"wrote {cat_out} rows={len(merged)} "
                  f"(canonical {len(catalog)} + drafts {len(drafts)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
