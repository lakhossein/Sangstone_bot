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
        # v1.16.0 bidirectional flow (seller 2026-12-20: «داده‌هایی
        # که در ربات اضافه می‌شه، به دیتابیس ریخته بشه و آپدیت
        # بشه. یعنی کلا جریان ورودی و خروجی به دیتابیس کار بکنه»).
        # Bot-entered operational data pushes to canonical first,
        # then canonical operational rows pull back — refresh and
        # restart can never lose or revert either side.
        try:
            _bidirectional(db, src)
        except Exception:
            logger.exception("bidirectional bot<->canonical sync failed")
        # A submitted draft becomes a DKP product in canonical with
        # the same draft_id, while the bot still holds the old
        # incomplete_draft row (r<draft_id>). The unique draft index
        # then blocks the whole materialization. Soft-retire the
        # stale draft row (never hard delete): free its draft_id
        # for the canonical row and flag it not_in_panel.
        db.execute("""UPDATE digikala_catalog
            SET draft_id=NULL, not_in_panel=1
            WHERE draft_id IS NOT NULL AND EXISTS (
              SELECT 1 FROM canon.dk_products p
              WHERE p.draft_id=digikala_catalog.draft_id
                AND digikala_catalog.product_key
                    <> 'd'||substr(p.dkp,5))""")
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


_CANON_OP_TABLES = """
CREATE TABLE IF NOT EXISTS dk_order_item_procurement(
  order_id TEXT NOT NULL, item_key TEXT NOT NULL,
  order_item_id TEXT, variant_id TEXT, product_title TEXT,
  procured_at TEXT, procured_by_platform TEXT,
  procured_by_chat_id INTEGER, procured_by_name TEXT,
  updated_at TEXT, PRIMARY KEY(order_id, item_key));
CREATE TABLE IF NOT EXISTS sales_goals(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, month TEXT NOT NULL,
  target_amount INTEGER NOT NULL, created_at TEXT,
  UNIQUE(user_id, month));
CREATE TABLE IF NOT EXISTS bot_match_skips(
  product_key TEXT PRIMARY KEY, skipped_at TEXT, skipped_by TEXT);
CREATE TABLE IF NOT EXISTS bot_stock_confirmations(
  id INTEGER PRIMARY KEY, dkp TEXT, title TEXT, basalam_pid INTEGER,
  basalam_title TEXT, proposed_price_rial INTEGER,
  basalam_primary_toman INTEGER, status TEXT, confirmed_stock INTEGER,
  confirmed_price_rial INTEGER, decided_by_platform TEXT,
  decided_by_chat_id INTEGER, decided_at TEXT, decision_seq INTEGER,
  queue_order REAL, created_at TEXT, source TEXT, block_reason TEXT,
  variant_id TEXT, result_at TEXT);
CREATE TABLE IF NOT EXISTS bot_feature_requests(
  id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT, created_at TEXT);
"""


def _has(db, table: str) -> bool:
    return db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",
        (table,)).fetchone() is not None


def _bidirectional(bot: sqlite3.Connection, src: Path) -> dict:
    """v1.16.0 bot <-> canonical operational-data flow.

    Push (bot-entered wins its own fields): procurement/supply
    marks, sales goals, match skips, stock-confirmation decisions,
    feature requests, orders + order items, manual matches,
    duplicate cases. Pull (canonical wins): duplicate cases
    (pending/deletion-requested, so claimant products show their
    state), procurement marks/goals/skips missing in the bot
    (DB-loss recovery), buyer-question status. Catalog/match
    identity stays canonical-wins in sync_canonical_to_bot.
    Idempotent; DKP prefix normalized both ways. Ephemeral UI
    state (pending link flows, login-code requests, notification
    log) deliberately stays bot-local."""
    canon = sqlite3.connect(src, timeout=30)
    canon.row_factory = sqlite3.Row
    bot.row_factory = sqlite3.Row
    stats: dict[str, int] = {}
    try:
        canon.executescript(_CANON_OP_TABLES)
        # ---- push: procurement marks (bot operational wins) ----
        if _has(bot, "order_item_procurement"):
            rows = bot.execute(
                "SELECT * FROM order_item_procurement").fetchall()
            for r in rows:
                canon.execute(
                    "INSERT INTO dk_order_item_procurement VALUES"
                    "(?,?,?,?,?,?,?,?,?,?) ON CONFLICT(order_id,item_key)"
                    " DO UPDATE SET order_item_id=excluded.order_item_id,"
                    " variant_id=excluded.variant_id,"
                    " product_title=excluded.product_title,"
                    " procured_at=excluded.procured_at,"
                    " procured_by_platform=excluded.procured_by_platform,"
                    " procured_by_chat_id=excluded.procured_by_chat_id,"
                    " procured_by_name=excluded.procured_by_name,"
                    " updated_at=excluded.updated_at"
                    " WHERE COALESCE(excluded.updated_at,'') >="
                    " COALESCE(dk_order_item_procurement.updated_at,'')",
                    (r["order_id"], r["item_key"], r["order_item_id"],
                     r["product_variant_id"], r["product_title"],
                     r["procured_at"], r["procured_by_platform"],
                     r["procured_by_chat_id"], r["procured_by_name"],
                     r["updated_at"]))
            stats["procurement_pushed"] = len(rows)
        # ---- push: goals / skips / stock decisions / requests ----
        if _has(bot, "goals"):
            for r in bot.execute("SELECT * FROM goals"):
                canon.execute(
                    "INSERT INTO sales_goals(user_id,month,target_amount,"
                    "created_at) VALUES(?,?,?,?)"
                    " ON CONFLICT(user_id,month) DO UPDATE SET"
                    " target_amount=excluded.target_amount",
                    (r["user_id"], r["month"], r["target_amount"],
                     r["created_at"]))
        if _has(bot, "match_skips"):
            for r in bot.execute("SELECT * FROM match_skips"):
                canon.execute(
                    "INSERT OR REPLACE INTO bot_match_skips VALUES(?,?,?)",
                    (r["product_key"], r["skipped_at"], r["skipped_by"]))
        if _has(bot, "stock_confirmations"):
            cols = [c[1] for c in canon.execute(
                "PRAGMA table_info(bot_stock_confirmations)")]
            for r in bot.execute("SELECT * FROM stock_confirmations"):
                vals = [r[c] if c in r.keys() else None for c in cols]
                canon.execute(
                    f"INSERT OR REPLACE INTO bot_stock_confirmations"
                    f"({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
                    vals)
        if _has(bot, "feature_requests"):
            for r in bot.execute("SELECT * FROM feature_requests"):
                canon.execute(
                    "INSERT OR REPLACE INTO bot_feature_requests"
                    " VALUES(?,?,?,?)",
                    (r["id"], r["user_id"], r["text"], r["created_at"]))
        # ---- push: orders + items (panel data via bot refresh) ----
        if _has(bot, "orders") and _has(canon, "dk_orders"):
            for r in bot.execute(
                    "SELECT * FROM orders WHERE source='digikala'"):
                if not str(r["order_id"]).isdigit():
                    continue
                canon.execute(
                    "INSERT INTO dk_orders(order_id,order_created_at,"
                    "status,total_price_rial,quantity,commitment_date,"
                    "shipping_type,fetched_at) VALUES(?,?,?,?,?,?,?,"
                    "datetime('now')) ON CONFLICT(order_id) DO UPDATE SET"
                    " status=excluded.status,"
                    " total_price_rial=excluded.total_price_rial,"
                    " quantity=excluded.quantity,"
                    " commitment_date=excluded.commitment_date,"
                    " fetched_at=excluded.fetched_at",
                    (int(r["order_id"]), r["created_at"], r["status"],
                     r["amount"], r["quantity"], r["ship_deadline"],
                     r["shipping_type"]))
            stats["orders_pushed"] = canon.execute(
                "SELECT count(*) FROM dk_orders").fetchone()[0]
        if _has(bot, "order_items") and _has(canon, "dk_order_items"):
            # History items carry no Digikala order_item_id; key
            # them deterministically so they still land in canonical
            # (v1.16.1 audit: 34 such items were skipped).
            cols = [c[1] for c in canon.execute(
                "PRAGMA table_info(dk_order_items)")]
            if "bot_item_key" not in cols:
                canon.execute(
                    "ALTER TABLE dk_order_items ADD COLUMN bot_item_key TEXT")
                canon.execute(
                    "CREATE UNIQUE INDEX IF NOT EXISTS"
                    " idx_dk_order_items_bot_key"
                    " ON dk_order_items(bot_item_key)"
                    " WHERE bot_item_key IS NOT NULL")
            for r in bot.execute("SELECT * FROM order_items"):
                variant = (int(r["product_variant_id"])
                           if str(r["product_variant_id"] or "").isdigit()
                           else None)
                if str(r["order_item_id"] or "").isdigit():
                    canon.execute(
                        "INSERT INTO dk_order_items(order_item_id,order_id,"
                        "variant_id,product_title,quantity,"
                        "selling_price_rial,total_price_rial,image_url,"
                        "fetched_at) VALUES(?,?,?,?,?,?,?,?,datetime('now'))"
                        " ON CONFLICT(order_item_id) DO UPDATE SET"
                        " product_title=excluded.product_title,"
                        " quantity=excluded.quantity,"
                        " selling_price_rial=excluded.selling_price_rial,"
                        " total_price_rial=excluded.total_price_rial",
                        (int(r["order_item_id"]), int(r["order_id"]),
                         variant, r["product_title"], r["quantity"],
                         r["unit_price"], r["amount"], r["image_url"]))
                else:
                    key = (f"{r['order_id']}:{r['product_variant_id']}:"
                           f"{r['product_title']}")
                    canon.execute(
                        "INSERT INTO dk_order_items(order_id,variant_id,"
                        "product_title,quantity,selling_price_rial,"
                        "total_price_rial,image_url,fetched_at,bot_item_key)"
                        " VALUES(?,?,?,?,?,?,?,datetime('now'),?)"
                        " ON CONFLICT(bot_item_key)"
                        " WHERE bot_item_key IS NOT NULL DO UPDATE SET"
                        " quantity=excluded.quantity,"
                        " selling_price_rial=excluded.selling_price_rial,"
                        " total_price_rial=excluded.total_price_rial",
                        (int(r["order_id"]), variant, r["product_title"],
                         r["quantity"], r["unit_price"], r["amount"],
                         r["image_url"], key))
            stats["order_items_canon"] = canon.execute(
                "SELECT count(*) FROM dk_order_items").fetchone()[0]
        # ---- push: manual matches + duplicate cases ----
        if _has(bot, "manual_matches") and _has(canon, "manual_matches"):
            # v1.16.1: canonical manual rows historically stored the
            # BARE dkp; normalize to DKP- prefix and de-duplicate on
            # the normalized code (first v1.16.0 push duplicated
            # all 29 rows with the prefixed form).
            canon.execute(
                "DELETE FROM manual_matches WHERE dkp LIKE 'DKP-%'"
                " AND EXISTS (SELECT 1 FROM manual_matches m2"
                "  WHERE m2.dkp = substr(manual_matches.dkp,5)"
                "  AND m2.basalam_pid = manual_matches.basalam_pid"
                "  AND m2.matched_at IS manual_matches.matched_at)")
            canon.execute(
                "UPDATE manual_matches SET dkp='DKP-'||dkp"
                " WHERE dkp IS NOT NULL AND dkp NOT LIKE 'DKP-%'")
            for r in bot.execute("SELECT * FROM manual_matches"):
                dkp = (f"DKP-{str(r['dkp']).removeprefix('DKP-')}"
                       if r["dkp"] else None)
                canon.execute(
                    "INSERT INTO manual_matches(dkp,draft_id,basalam_pid,"
                    "matched_at,matched_by,source,synced_at)"
                    " SELECT ?,?,?,?,?,?,datetime('now')"
                    " WHERE NOT EXISTS (SELECT 1 FROM manual_matches"
                    "  WHERE dkp IS ? AND basalam_pid=?"
                    "  AND matched_at IS ?)",
                    (dkp, r["draft_id"], r["basalam_pid"], r["matched_at"],
                     r["matched_by_platform"], r["source"],
                     dkp, r["basalam_pid"], r["matched_at"]))
        if _has(bot, "duplicate_cases") and _has(canon, "duplicate_cases"):
            for r in bot.execute("SELECT * FROM duplicate_cases"):
                def _p(v):
                    return (f"DKP-{str(v).removeprefix('DKP-')}"
                            if v else None)
                canon.execute(
                    "INSERT OR IGNORE INTO duplicate_cases(claimant_dkp,"
                    "holder_dkp,basalam_pid,status,recorded_by,recorded_at)"
                    " VALUES(?,?,?,?,?,?)",
                    (_p(r["claimant_dkp"]), _p(r["holder_dkp"]),
                     r["basalam_pid"], r["status"] or "pending_decision",
                     r["recorded_by_platform"], r["recorded_at"]))
        canon.commit()

        # ---- pull: duplicate cases -> bot (claimant state) ----
        if _has(bot, "duplicate_cases") and _has(canon, "duplicate_cases"):
            titles = {}
            if _has(bot, "digikala_catalog"):
                titles = {r["dkp"]: (r["product_key"], r["title"],
                                     r["panel_status"])
                          for r in bot.execute(
                              "SELECT product_key,dkp,title,panel_status"
                              " FROM digikala_catalog WHERE dkp IS NOT NULL")}
            n = 0
            for r in canon.execute(
                    "SELECT * FROM duplicate_cases"
                    " WHERE status IN ('pending_decision',"
                    " 'deletion_requested')"):
                cd = str(r["claimant_dkp"] or "").removeprefix("DKP-")
                hd = str(r["holder_dkp"] or "").removeprefix("DKP-")
                if not cd:
                    continue
                ck, ct, cs = titles.get(cd, (f"d{cd}", "", ""))
                hk, ht, hs = titles.get(hd, (f"d{hd}", "", ""))
                cur = bot.execute(
                    "INSERT OR IGNORE INTO duplicate_cases("
                    "claimant_product_key,claimant_dkp,claimant_title,"
                    "claimant_status,holder_product_key,holder_dkp,"
                    "holder_title,holder_status,basalam_pid,recorded_at,"
                    "source,status) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (ck, cd, ct, cs, hk, hd or None, ht, hs,
                     r["basalam_pid"], r["recorded_at"],
                     "canonical", r["status"]))
                n += cur.rowcount
                bot.execute(
                    "UPDATE duplicate_cases SET status=?"
                    " WHERE claimant_product_key=? AND basalam_pid=?"
                    " AND source='canonical'",
                    (r["status"], ck, r["basalam_pid"]))
            stats["duplicate_cases_pulled"] = n
        # ---- pull: procurement / goals / skips (DB-loss recovery) --
        if _has(bot, "order_item_procurement"):
            # Only marks for orders the bot actually holds — never
            # resurrect marks into a fresh/test DB (v1.16.1).
            _bot_orders = set()
            if _has(bot, "orders"):
                _bot_orders = {str(x[0]) for x in bot.execute(
                    "SELECT order_id FROM orders")}
            for r in canon.execute(
                    "SELECT * FROM dk_order_item_procurement"):
                if str(r["order_id"]) not in _bot_orders:
                    continue
                bot.execute(
                    "INSERT INTO order_item_procurement VALUES"
                    "(?,?,?,?,?,?,?,?,?,?)"
                    " ON CONFLICT(order_id,item_key) DO UPDATE SET"
                    " procured_at=excluded.procured_at,"
                    " procured_by_platform=excluded.procured_by_platform,"
                    " procured_by_chat_id=excluded.procured_by_chat_id,"
                    " procured_by_name=excluded.procured_by_name,"
                    " updated_at=excluded.updated_at"
                    " WHERE COALESCE(excluded.updated_at,'') >"
                    " COALESCE(order_item_procurement.updated_at,'')",
                    (r["order_id"], r["item_key"], r["order_item_id"],
                     r["variant_id"], r["product_title"], r["procured_at"],
                     r["procured_by_platform"], r["procured_by_chat_id"],
                     r["procured_by_name"], r["updated_at"]))
        if _has(bot, "goals"):
            for r in canon.execute("SELECT * FROM sales_goals"):
                bot.execute(
                    "INSERT OR IGNORE INTO goals(user_id,month,"
                    "target_amount,created_at) VALUES(?,?,?,?)",
                    (r["user_id"], r["month"], r["target_amount"],
                     r["created_at"]))
        if _has(bot, "match_skips"):
            for r in canon.execute("SELECT * FROM bot_match_skips"):
                bot.execute(
                    "INSERT OR IGNORE INTO match_skips VALUES(?,?,?)",
                    (r["product_key"], r["skipped_at"], r["skipped_by"]))
        # ---- pull: buyer-question status from canonical ----
        if _has(bot, "buyer_questions") and _has(canon, "dk_buyer_questions"):
            for r in canon.execute("SELECT * FROM dk_buyer_questions"):
                status = ("answered" if (r["answer_count"] or 0) > 0
                          else "unanswered")
                bot.execute(
                    "INSERT INTO buyer_questions(question_id,product_title,"
                    "question,status,dkp,created_at) VALUES(?,?,?,?,?,?)"
                    " ON CONFLICT(question_id) DO UPDATE SET"
                    " status=excluded.status",
                    (str(r["question_id"]), r["product_title"], r["body"],
                     status,
                     str(r["dkp"]).removeprefix("DKP-") if r["dkp"] else None,
                     r["asked_on"]))
        bot.commit()
        logger.info("bidirectional sync: %s", stats)
        return stats
    finally:
        canon.close()
