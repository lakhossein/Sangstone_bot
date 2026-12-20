"""v1.15.0: bot reads catalog/mapping/photos from canonical.db (schema v4).

Bot tables digikala_catalog / basalam_map / basalam_catalog /
digikala_image_urls are deterministic materializations of the canonical
DB. Soft-delete rule (seller 2026-12-20): stale rows are NEVER hard
deleted — catalog rows are flagged not_in_panel, stale map rows move to
basalam_map_soft_deleted with reason/keeper. Operational bot data
(users, procurement, flows) stays bot-local. Missing canonical DB =
no-op (bot keeps working on its last materialization)."""
from __future__ import annotations
import logging, os, sqlite3
from pathlib import Path
logger = logging.getLogger(__name__)

def canonical_path() -> Path:
    return Path(os.environ.get(
        "CANONICAL_DB_PATH",
        str(Path(__file__).resolve().parent / "data/canonical.db")))

def sync_canonical_to_bot(bot_db: str, canonical_db: str | None = None) -> dict:
    src = Path(canonical_db) if canonical_db else canonical_path()
    if not src.exists():
        return {"skipped": True, "reason": "canonical missing"}
    db = sqlite3.connect(bot_db)
    try:
        db.execute("ATTACH DATABASE ? AS canon", (f"file:{src}?mode=ro",))
        db.execute("""CREATE TABLE IF NOT EXISTS basalam_map_soft_deleted(
            dkp TEXT, basalam_pid INTEGER, deleted_at TEXT,
            deleted_reason TEXT, keeper_dkp TEXT)""")
        # catalog materialization (live rows only; soft-deleted hidden)
        db.execute("""INSERT INTO digikala_catalog(product_key,dkp,draft_id,title,panel_status,basalam_pid,not_in_panel)
            SELECT 'd'||substr(p.dkp,5), p.dkp, p.draft_id, COALESCE(p.title_fa,''),
                   COALESCE(p.panel_status,'in_review'), m.basalam_pid,
                   CASE WHEN p.deleted_at IS NOT NULL THEN 1 ELSE p.not_in_panel END
            FROM canon.dk_products p
            LEFT JOIN canon.matches m ON m.dkp=p.dkp AND m.deleted_at IS NULL
            WHERE p.dkp LIKE 'DKP-%'
            ON CONFLICT(product_key) DO UPDATE SET
              title=excluded.title, panel_status=excluded.panel_status,
              basalam_pid=excluded.basalam_pid, not_in_panel=excluded.not_in_panel""")
        # map materialization; stale rows soft-deleted, never lost
        db.execute("""INSERT INTO basalam_map_soft_deleted
            SELECT bm.dkp, bm.basalam_pid, datetime('now'), 'not_in_canonical', NULL
            FROM basalam_map bm WHERE NOT EXISTS (
              SELECT 1 FROM canon.matches m WHERE m.dkp=bm.dkp
                AND m.basalam_pid=bm.basalam_pid AND m.deleted_at IS NULL)
              AND NOT EXISTS (SELECT 1 FROM manual_matches mm
                WHERE mm.dkp=bm.dkp AND mm.basalam_pid=bm.basalam_pid)""")
        db.execute("""DELETE FROM basalam_map WHERE NOT EXISTS (
              SELECT 1 FROM canon.matches m WHERE m.dkp=basalam_map.dkp
                AND m.basalam_pid=basalam_map.basalam_pid AND m.deleted_at IS NULL)
              AND NOT EXISTS (SELECT 1 FROM manual_matches mm
                WHERE mm.dkp=basalam_map.dkp AND mm.basalam_pid=basalam_map.basalam_pid)""")
        db.execute("""INSERT OR REPLACE INTO basalam_map(dkp,basalam_pid)
            SELECT dkp,basalam_pid FROM canon.matches WHERE deleted_at IS NULL""")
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
        db.execute("""INSERT OR REPLACE INTO digikala_image_urls(dkp,image_url,fetched_at)
            SELECT substr(dkp,5),main_image_url,fetched_at FROM canon.dk_products
            WHERE main_image_url IS NOT NULL AND deleted_at IS NULL""")
        db.commit()
        out = {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
               for t in ("digikala_catalog","basalam_map","basalam_catalog","digikala_image_urls")}
        logger.info("canonical sync: %s", out)
        return out
    finally:
        db.close()
