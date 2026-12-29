#!/usr/bin/env python3
"""Row-level delta-sync live canonical -> central Turso sangstone-canonical.

Rewritten 2026-12-28 (claim muse-main-central-sync-row-delta-2026-12-28)
after the Turso free-plan write quota hit 8,252,330/10,000,000 rows
(82.5%) in five days: the old version rewrote every row of any table
whose count differed (264,071 rows on 2026-12-26, 310,452 on
2026-12-27). This version writes only rows that actually changed.

How: first aligns schema drift live -> central (missing tables/
columns/indexes/views/triggers created, changed views/triggers/
indexes replaced; existing tables never rebuilt). Then, per table,
compares a server-side md5 of a canonical serialization of every
central row against the same hash computed locally for every live
row. Only inserts / updates / deletes are written, in batches.
Reads are ~410k hashed rows/day (separate, much larger quota);
writes are the true daily delta.

Identity: primary key when the table has one (update = INSERT OR
REPLACE of the changed row only); otherwise multiset of content
hashes (delete excess central rowids, insert excess live rows).

account_claims is the one central-authoritative table during the
parallel week: new claims register directly in central (the one
allowed direct central write), so before pushing anything this
script PULLS account_claims central -> live (insert missing,
update shared rows from central, never delete live-only rows),
making live canonical and the repo export complete on claims.
The push direction for claims stays insert-only (a live-only claim
is inserted into central; central rows are never overwritten or
deleted by an older live copy). Pulling writes only local live;
central writes remain row-delta only. (Before 2026-12-29 there was
no pull-back, so central claims grew 115 ahead of live and the bot
shadow test false-alerted — seller: fix the problem, not the
alert.)

Usage: central_delta_sync.py [--dry-run] [--verify]
  --dry-run  report per-table insert/update/delete counts, no writes
  --verify   after syncing, re-hash both sides and fail on mismatch
Never prints the token. Idempotent: a lost-response retry is safe.
"""
import hashlib
import re
import sqlite3
import sys
from collections import Counter

sys.path.insert(0, "/home/hatch/workspace/tools")
from turso_import import pipeline, query

SHADOW = ("search_fts_data", "search_fts_idx", "search_fts_content",
          "search_fts_docsize", "search_fts_config")
INSERT_ONLY = ("account_claims",)
# Scan/compute timestamps refreshed wholesale by daily jobs (rescore,
# panel/Basalam scans). Excluded from the comparison hash only: a row
# written for a real change still carries its current timestamp, but
# a timestamp-only refresh does not rewrite the row in central (that
# alone was ~50k rows/day: photo scores/checks, dk_products/variants
# fetched_at). Same volatile set validate_pipeline.py reports on,
# extended with the photo-scoring compute stamps. Central copies of
# these columns may therefore lag live until the row next changes.
VOLATILE_COLS = {"fetched_at", "updated_at", "checked_at", "computed_at",
                 "scored_at", "score_a_computed_at", "score_b_computed_at",
                 "last_seen_at"}
PAGE = 2000          # central hash rows per request
WRITE_ROWS = 100     # rows per INSERT statement
WRITE_STMTS = 20     # statements per pipeline batch


def norm(sql):
    s = re.sub(r"\s+", " ", sql or "").strip().rstrip(";")
    return s.replace('"', "").replace("( ", "(").replace(" )", ")")


def sync_schema(src, dry_run=False):
    live = {(t, n): s for t, n, s in src.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE sql IS NOT NULL")}
    # Paginated: the full schema response (~263KB) repeatedly arrived
    # truncated (IncompleteRead) through the egress proxy on 2026-12-27.
    central = {}
    offset = 0
    while True:
        rows = query(
            "SELECT type, name, sql FROM sqlite_master "
            "WHERE sql IS NOT NULL ORDER BY type, name "
            f"LIMIT 40 OFFSET {offset}")
        if not rows:
            break
        for t, n, s in rows:
            central[(t, n)] = s
        offset += len(rows)
    actions = []

    # 1. Missing tables.
    for (typ, name), sql in sorted(live.items()):
        if typ == "table" and name not in SHADOW \
                and ("table", name) not in central:
            actions.append((f"create table {name}", sql))

    # 2. Missing columns on tables present on both sides.
    for (typ, name) in sorted(live):
        if typ != "table" or name in SHADOW \
                or ("table", name) not in central:
            continue
        live_cols = src.execute(f'PRAGMA table_info("{name}")').fetchall()
        central_cols = {r[1] for r in query(f'PRAGMA table_info("{name}")')}
        for _cid, col, ctype, notnull, dflt, _pk in live_cols:
            if col in central_cols:
                continue
            if notnull and dflt is None:
                raise RuntimeError(
                    f"schema drift: {name}.{col} is NOT NULL without "
                    "default; cannot add to central automatically")
            ddl = f'ALTER TABLE "{name}" ADD COLUMN "{col}" {ctype or ""}'
            if dflt is not None:
                ddl += f" DEFAULT {dflt}"
            if notnull:
                ddl += " NOT NULL"
            actions.append((f"add column {name}.{col}", ddl))

    # 2.5 Table-definition drift with identical columns (e.g. a
    # widened CHECK): rebuild the central table. Column-set drift is
    # handled by ADD COLUMN above and never triggers a rebuild, so
    # large tables are not copied for a new column. Rebuild copies
    # existing central rows (counts as rows written, one-time).
    # First hit 2026-12-28: photo_outcomes CHECK gained
    # 'unknown_rejected' live; central rejected the reclassified rows.
    rebuilds = []
    for (typ, name), sql in sorted(live.items()):
        if typ != "table" or name in SHADOW \
                or ("table", name) not in central:
            continue
        if sql.lstrip().upper().startswith("CREATE VIRTUAL"):
            continue
        if norm(sql) == norm(central[("table", name)]):
            continue
        live_cols = [r[1] for r in
                     src.execute(f'PRAGMA table_info("{name}")')]
        central_cols = [r[1] for r in
                        query(f'PRAGMA table_info("{name}")')]
        if live_cols != central_cols:
            continue
        rebuilds.append(name)
        tmp = f"__rebuild_{name}"
        create = re.sub(r'(CREATE TABLE\s+)"?' + re.escape(name) + r'"?',
                        r'\1"' + tmp + '"', sql, count=1)
        collist = ",".join(f'"{c}"' for c in live_cols)
        actions.append((f"rebuild table {name} (definition drift)",
                        f'DROP TABLE IF EXISTS "{tmp}"'))
        actions.append((f"create {tmp}", create))
        actions.append((f"copy {name} -> {tmp}",
                        f'INSERT INTO "{tmp}" ({collist}) '
                        f'SELECT {collist} FROM "{name}"'))
        actions.append((f"drop old {name}", f'DROP TABLE "{name}"'))
        actions.append((f"rename {tmp} -> {name}",
                        f'ALTER TABLE "{tmp}" RENAME TO "{name}"'))
    if rebuilds:
        # Indexes/triggers on rebuilt tables die with the DROP; forget
        # them in the snapshot so step 3 recreates them.
        names = ",".join(f"'{n}'" for n in rebuilds)
        for typ, obj in query(
                "SELECT type, name FROM sqlite_master "
                f"WHERE tbl_name IN ({names}) AND type IN "
                "('index','trigger') AND sql IS NOT NULL"):
            central.pop((typ, obj), None)

    # 3. Missing or changed indexes, views, triggers (in that order,
    #    so views/triggers can reference new tables and columns).
    for typ in ("index", "view", "trigger"):
        for (t, name), sql in sorted(live.items()):
            if t != typ:
                continue
            if (typ, name) not in central:
                actions.append((f"create {typ} {name}", sql))
            elif norm(sql) != norm(central[(typ, name)]):
                actions.append((f"replace {typ} {name}",
                                f'DROP {typ.upper()} IF EXISTS "{name}"'))
                actions.append((f"create {typ} {name}", sql))

    if not actions:
        print("schema: no drift", flush=True)
        return
    for label, _sql in actions:
        print(f"schema: {label}", flush=True)
    if dry_run:
        print(f"schema: {len(actions)} DDL statements (dry-run, skipped)",
              flush=True)
        return
    stmts = [("PRAGMA foreign_keys=OFF", [])] + \
        [(sql, []) for _label, sql in actions]
    for i in range(0, len(stmts), 50):
        pipeline(stmts[i:i + 50])
    print(f"schema: {len(actions)} DDL statements applied", flush=True)


def _col_expr(col):
    q = f'"{col}"'
    return (f"(CASE typeof({q}) WHEN 'null' THEN 'N' "
            f"WHEN 'blob' THEN 'B'||hex({q}) "
            f"WHEN 'integer' THEN 'I'||{q} "
            f"WHEN 'real' THEN 'R'||quote({q}) "
            f"ELSE 'T'||length({q})||':'||{q} END)")


def _chunk_exprs(cols, size=8):
    # Chunked: a flat 48-column expression exceeds SQLite's
    # expression-tree depth limit (100) on the central side.
    return ["||'|'||".join(_col_expr(c) for c in cols[i:i + size])
            for i in range(0, len(cols), size)]


def _hash_chunks(values):
    joined = "|".join(
        hashlib.md5(v.encode("utf-8")).hexdigest().upper()
        for v in values)
    return hashlib.md5(joined.encode("utf-8")).hexdigest().upper()


def central_hashes(name, cols, pk_cols):
    """Return list of (identity tuple, hash) for every central row.

    Identity is the PK values (as strings, Hrana wire format) for PK
    tables, else the rowid. Hash is computed server-side so large
    payloads (source_raw ~204MB) never cross the wire.
    """
    chunks = _chunk_exprs([c for c in cols if c not in VOLATILE_COLS])
    hash_expr = "hex(md5(" + "||'|'||".join(
        f"hex(md5({c}))" for c in chunks) + "))"
    if pk_cols:
        id_expr = ",".join(f'"{c}"' for c in pk_cols)
        order = id_expr
    else:
        id_expr = "rowid"
        order = "rowid"
    out = []
    offset = 0
    while True:
        rows = query(
            f'SELECT {id_expr}, {hash_expr} FROM "{name}" '
            f"ORDER BY {order} LIMIT {PAGE} OFFSET {offset}")
        if not rows:
            break
        for r in rows:
            out.append((tuple(r[:-1]), r[-1]))
        offset += len(rows)
        if len(rows) < PAGE:
            break
    return out


def live_hashes(src, name, cols, pk_cols):
    """Return list of (identity tuple, hash) for every live row.

    Identity values are stringified to match the Hrana wire format
    (integers arrive as strings; text unchanged; NULL as None).
    """
    chunks = _chunk_exprs([c for c in cols if c not in VOLATILE_COLS])
    if pk_cols:
        id_expr = ",".join(f'"{c}"' for c in pk_cols)
        select = f"{id_expr}, " + ",".join(chunks)
        n_id = len(pk_cols)
    else:
        select = ",".join(chunks)
        n_id = 0
    out = []
    cur = src.execute(f'SELECT {select} FROM "{name}"')
    while True:
        rows = cur.fetchmany(PAGE)
        if not rows:
            break
        for r in rows:
            ident = tuple(None if v is None else str(v)
                          for v in r[:n_id])
            out.append((ident, _hash_chunks(r[n_id:])))
    return out


def fetch_live_rows(src, name, cols, pk_cols, identities):
    """Full live rows for the given PK identities (stringified)."""
    if not identities:
        return []
    collist = ",".join(f'"{c}"' for c in cols)
    wanted = set(identities)
    out = []
    cur = src.execute(f'SELECT {collist} FROM "{name}"')
    pk_idx = [cols.index(c) for c in pk_cols]
    while True:
        rows = cur.fetchmany(PAGE)
        if not rows:
            break
        for r in rows:
            ident = tuple(None if r[i] is None else str(r[i])
                          for i in pk_idx)
            if ident in wanted:
                out.append(r)
    return out


def fetch_live_rows_by_hash(src, name, cols, hash_counts):
    """Full live rows whose content hash is in the needed multiset."""
    if not hash_counts:
        return []
    collist = ",".join(f'"{c}"' for c in cols)
    chunks = _chunk_exprs([c for c in cols if c not in VOLATILE_COLS])
    needed = Counter(hash_counts)
    out = []
    cur = src.execute(
        f'SELECT {collist}, ' + ",".join(chunks) + f' FROM "{name}"')
    n = len(cols)
    while True:
        rows = cur.fetchmany(PAGE)
        if not rows:
            break
        for r in rows:
            h = _hash_chunks(r[n:])
            if needed[h] > 0:
                needed[h] -= 1
                out.append(r[:n])
    return out


def write_batches(stmts):
    """Send write statements in pipeline batches, FK off."""
    for i in range(0, len(stmts), WRITE_STMTS):
        pipeline([("PRAGMA foreign_keys=OFF", [])] + stmts[i:i + WRITE_STMTS])


def insert_stmts(name, cols, rows):
    collist = ",".join(f'"{c}"' for c in cols)
    row_ph = "(" + ",".join("?" * len(cols)) + ")"
    stmts = []
    for i in range(0, len(rows), WRITE_ROWS):
        part = rows[i:i + WRITE_ROWS]
        sql = (f'INSERT OR REPLACE INTO "{name}" ({collist}) VALUES '
               + ",".join(row_ph for _ in part))
        stmts.append((sql, [v for r in part for v in r]))
    return stmts


def delete_stmts(name, pk_cols, identities):
    stmts = []
    if len(pk_cols) == 1:
        col = pk_cols[0]
        for i in range(0, len(identities), WRITE_ROWS):
            part = [ident[0] for ident in identities[i:i + WRITE_ROWS]]
            ph = ",".join("?" * len(part))
            stmts.append((f'DELETE FROM "{name}" WHERE "{col}" IN ({ph})',
                          part))
    else:
        cond = " AND ".join(f'"{c}" IS ?' for c in pk_cols)
        for i in range(0, len(identities), WRITE_ROWS):
            part = identities[i:i + WRITE_ROWS]
            sql = (f'DELETE FROM "{name}" WHERE '
                   + " OR ".join(f"({cond})" for _ in part))
            stmts.append((sql, [v for ident in part for v in ident]))
    return stmts


def sync_table(src, name, dry_run=False):
    info = src.execute(f'PRAGMA table_info("{name}")').fetchall()
    cols = [r[1] for r in info]
    pk_cols = [r[1] for r in sorted((r for r in info if r[5]),
                                    key=lambda r: r[5])]
    central = central_hashes(name, cols, pk_cols)
    live = live_hashes(src, name, cols, pk_cols)

    if pk_cols:
        central_map = dict(central)
        live_map = dict(live)
        insert_ids = [i for i in live_map if i not in central_map]
        update_ids = [i for i in live_map
                      if i in central_map and live_map[i] != central_map[i]]
        delete_ids = [i for i in central_map if i not in live_map]
        if name in INSERT_ONLY:
            # Central is ahead by design; never overwrite or delete.
            update_ids, delete_ids = [], []
        rows = fetch_live_rows(src, name, cols, pk_cols,
                               insert_ids + update_ids)
        stmts = insert_stmts(name, cols, rows) + \
            delete_stmts(name, pk_cols, delete_ids)
        counts = (len(insert_ids), len(update_ids), len(delete_ids))
    else:
        central_counter = Counter(h for _i, h in central)
        live_counter = Counter(h for _i, h in live)
        excess_central = central_counter - live_counter
        excess_live = live_counter - central_counter
        delete_rowids = []
        remaining = Counter(excess_central)
        for rowid, h in central:
            if remaining[h] > 0:
                remaining[h] -= 1
                delete_rowids.append(rowid[0])
        rows = fetch_live_rows_by_hash(src, name, cols, excess_live)
        stmts = insert_stmts(name, cols, rows)
        for i in range(0, len(delete_rowids), WRITE_ROWS):
            part = delete_rowids[i:i + WRITE_ROWS]
            ph = ",".join("?" * len(part))
            stmts.append(
                (f'DELETE FROM "{name}" WHERE rowid IN ({ph})', part))
        counts = (sum(excess_live.values()), 0,
                  sum(excess_central.values()))

    ins, upd, dele = counts
    if ins or upd or dele:
        print(f"{name}: live {len(live)} central {len(central)} "
              f"insert {ins} update {upd} delete {dele}", flush=True)
    if stmts and not dry_run:
        write_batches(stmts)
    return counts, len(live), len(central)


def verify_table(src, name):
    info = src.execute(f'PRAGMA table_info("{name}")').fetchall()
    cols = [r[1] for r in info]
    pk_cols = [r[1] for r in sorted((r for r in info if r[5]),
                                    key=lambda r: r[5])]
    central = central_hashes(name, cols, pk_cols)
    live = live_hashes(src, name, cols, pk_cols)
    if pk_cols:
        central_map, live_map = dict(central), dict(live)
        if name in INSERT_ONLY:
            # After pull+push both sides must agree on every shared
            # row; a central-only row here means the pull-back did
            # not run or a claim registered mid-sync (report it).
            missing = [i for i in live_map if i not in central_map]
            unpulled = [i for i in central_map if i not in live_map]
            differing = [i for i in live_map
                         if i in central_map
                         and live_map[i] != central_map[i]]
            bad = missing + unpulled + differing
            return not bad, (
                f"{len(missing)} live claims missing in central, "
                f"{len(unpulled)} central claims not pulled to live, "
                f"{len(differing)} shared claims differ"
                if bad else "ok")
        if central_map == live_map:
            return True, "ok"
        diff = sum(1 for i in set(central_map) | set(live_map)
                   if central_map.get(i) != live_map.get(i))
        return False, f"{diff} identities differ"
    ok = Counter(h for _i, h in central) == Counter(h for _i, h in live)
    return ok, "ok" if ok else "content multiset differs"


LIVE_DB = "/home/hatch/workspace/sangstonebot/data/canonical.db"


def pull_claims_central_to_live(dry_run=False):
    """Pull account_claims central -> live (central-authoritative).

    Idempotent upsert by primary key in one local transaction;
    live-only rows are preserved and reported, never deleted.
    Returns (inserted, updated, live_only, live_total, central_total).
    """
    con = sqlite3.connect(LIVE_DB, timeout=60)
    try:
        con.execute("PRAGMA busy_timeout=60000")
        info = con.execute('PRAGMA table_info("account_claims")').fetchall()
        cols = [r[1] for r in info]
        types = {r[1]: (r[2] or "").upper() for r in info}
        collist = ",".join(f'"{c}"' for c in cols)
        central_rows = []
        offset = 0
        while True:
            rows = query(
                f'SELECT {collist} FROM "account_claims" '
                f"ORDER BY id LIMIT {PAGE} OFFSET {offset}")
            if not rows:
                break
            for r in rows:
                central_rows.append(tuple(
                    None if v is None else
                    int(v) if "INT" in types[c] else
                    float(v) if "REAL" in types[c] or "FLOA" in types[c]
                    else v
                    for c, v in zip(cols, r)))
            offset += len(rows)
            if len(rows) < PAGE:
                break
        live_rows = {r[0]: tuple(r) for r in con.execute(
            f'SELECT {collist} FROM "account_claims"')}
        central_map = {r[0]: r for r in central_rows}
        to_insert = [r for i, r in central_map.items()
                     if i not in live_rows]
        to_update = [r for i, r in central_map.items()
                     if i in live_rows and live_rows[i] != r]
        live_only = sorted(i for i in live_rows if i not in central_map)
        print(f"account_claims pull central->live: central "
              f"{len(central_map)} live {len(live_rows)} "
              f"insert {len(to_insert)} update {len(to_update)} "
              f"live-only {len(live_only)}"
              + (f" ids={live_only[:20]}" if live_only else "")
              + (" (dry-run)" if dry_run else ""), flush=True)
        if not dry_run and (to_insert or to_update):
            setlist = ",".join(f'"{c}"=excluded."{c}"' for c in cols[1:])
            sql = (f'INSERT INTO "account_claims" ({collist}) VALUES '
                   f'({",".join("?" * len(cols))}) '
                   f"ON CONFLICT(id) DO UPDATE SET {setlist}")
            with con:
                con.executemany(sql, to_insert + to_update)
        live_total = con.execute(
            "SELECT count(*) FROM account_claims").fetchone()[0]
        return (len(to_insert), len(to_update), len(live_only),
                live_total, len(central_map))
    finally:
        con.close()


def main():
    dry_run = "--dry-run" in sys.argv
    verify = "--verify" in sys.argv
    src = sqlite3.connect(
        f"file:{LIVE_DB}?mode=ro", uri=True)
    sync_schema(src, dry_run=dry_run)
    # Claims first: central-authoritative pull-back, so the push
    # below and every live reader see complete claims.
    pull_claims_central_to_live(dry_run=dry_run)
    tables = [r[0] for r in src.execute(
        "SELECT name FROM sqlite_master WHERE type='table' "
        "AND sql IS NOT NULL ORDER BY name") if r[0] not in SHADOW]
    # enum_registry first: enum validation triggers on other tables
    # check against it.
    tables.sort(key=lambda t: t != "enum_registry")
    totals = [0, 0, 0]
    old_style_rows = 0
    for name in tables:
        (ins, upd, dele), n_live, n_central = sync_table(
            src, name, dry_run=dry_run)
        totals[0] += ins
        totals[1] += upd
        totals[2] += dele
        if n_live != n_central or name in (
                "enum_registry", "basalam_products", "dk_products"):
            old_style_rows += n_live
    print(f"TOTAL insert {totals[0]} update {totals[1]} "
          f"delete {totals[2]} rows_written {sum(totals)} "
          f"(old whole-table style would have written "
          f"~{old_style_rows})", flush=True)
    if verify and not dry_run:
        bad = []
        for name in tables:
            ok, detail = verify_table(src, name)
            if not ok:
                bad.append(f"{name}: {detail}")
        if bad:
            print("VERIFY FAILED:", "; ".join(bad), flush=True)
            return 1
        print(f"VERIFY OK: {len(tables)} tables hash-equal "
              f"(account_claims pulled central->live, push "
              f"insert-only)", flush=True)
    print("DELTA SYNC DONE" + (" (dry-run)" if dry_run else ""),
          flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
