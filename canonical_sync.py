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
no-op (bot keeps working on its last materialization)."""
from __future__ import annotations
import logging, os, sqlite3
from pathlib import Path
logger = logging.getLogger(__name__)

# bare-number normalization for a bot-side dkp column/expression
def _bare(expr: str) -> str:
    return (f"CASE WHEN {expr} LIKE 'DKP-%' THEN substr({expr},5) "
            f"ELSE {expr} END")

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
