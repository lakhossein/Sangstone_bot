#!/usr/bin/env python3
"""Weekly 5% pricing ramp (seller approved 2026-12-20 14:26 Tehran).

Rule, purchase-price based only:
  purchase_rial = 70% of exact Basalam undiscounted price (javaheri_masih)
  target_sale   = max(2.43*purchase, (purchase + 220,000 Rial)/0.448)
                  rounded UP to nearest 100 Rial
  weekly step   = min(target, current * 1.05)  (1.025 if previously blocked)
Never decreases. Only active matched variants below target.
Excluded: inactive, AV01 DKP-23188873, onakit DKP-14052042.

Modes:
  --plan            recompute pricing_ramp in canonical, print counts + first batch
  --apply           write step prices via seller batch API, read-back verify,
                    price history + action log. Intent recorded BEFORE write.
                    Resumable: rows already at/above step price are skipped.
Units: Basalam Toman in DB, all sale/purchase amounts Rial.
"""
from __future__ import annotations
import argparse, json, math, os, sqlite3, sys, time, urllib.request, urllib.error
from datetime import datetime, timezone, timedelta
from pathlib import Path

DB_DEFAULT = str(Path.home() / "workspace/sangstonebot/data/canonical.db")
TOKENS = Path.home() / "workspace/sangstonebot/secrets/digikala_tokens.json"
LIVE_BASE = "https://seller.digikala.com/open-api/v1"
EXCLUDED = {"DKP-23188873": "AV01 deletion-ticket guard",
            "DKP-14052042": "onakit reference-price request pending"}

SCHEMA = """
CREATE TABLE IF NOT EXISTS pricing_ramp(
  id INTEGER PRIMARY KEY,
  dkp TEXT NOT NULL REFERENCES dk_products(dkp),
  variant_id INTEGER UNIQUE REFERENCES dk_variants(variant_id),
  basalam_pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  basalam_price_toman INTEGER,
  basalam_original_price_toman INTEGER,
  purchase_price_rial INTEGER,
  target_sale_rial INTEGER,
  current_sale_rial INTEGER,
  current_k REAL,
  target_k REAL,
  gap_pct REAL,
  weeks_remaining INTEGER,
  step_pct REAL NOT NULL DEFAULT 5.0,
  next_step_sale_rial INTEGER,
  status TEXT NOT NULL,
  blocked_reason TEXT,
  blocked_count INTEGER NOT NULL DEFAULT 0,
  last_raised_at TEXT,
  last_intent_at TEXT,
  updated_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT,
  UNIQUE(dkp, variant_id));
CREATE INDEX IF NOT EXISTS idx_pricing_ramp_status ON pricing_ramp(status);
CREATE INDEX IF NOT EXISTS idx_pricing_ramp_dkp ON pricing_ramp(dkp);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pricing_ramp_no_variant
  ON pricing_ramp(dkp) WHERE variant_id IS NULL;
"""

def ceil100(x: float) -> int:
    return int(math.ceil(x / 100.0) * 100)

def target_sale(purchase_rial: int) -> int:
    return ceil100(max(2.43 * purchase_rial,
                       (purchase_rial + 220_000) / 0.448))

def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")

def ensure_schema(db: sqlite3.Connection) -> None:
    db.executescript(SCHEMA.split("CREATE UNIQUE INDEX")[0])
    # SQLite treats NULLs as distinct in UNIQUE(dkp, variant_id): drop
    # duplicate no-variant rows accumulated before the partial index.
    db.execute("""DELETE FROM pricing_ramp WHERE variant_id IS NULL AND id NOT IN
                  (SELECT max(id) FROM pricing_ramp WHERE variant_id IS NULL
                   GROUP BY dkp)""")
    db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_pricing_ramp_no_variant "
               "ON pricing_ramp(dkp) WHERE variant_id IS NULL")
    db.execute("INSERT OR IGNORE INTO schema_migrations(version, applied_at, note) "
               "VALUES(5, ?, 'pricing_ramp weekly 5% ramp 2026-12-20')", (now_iso(),))
    db.commit()

def sync_purchase_prices(db: sqlite3.Connection) -> dict:
    """Keep every purchase-price surface equal to the matched Basalam
    source (70% of undiscounted price, Rial, nearest 100).

    Root cause 2026-12-26: dk_products.purchase_price_rial was only
    written at canonical build time, so 120 matched products showed
    empty purchase in bot monitoring while basalam_products and
    pricing_ramp held the price for 98 of them. This sweep runs on
    every --plan (daily 03:00) so the columns cannot diverge again.
    Rows whose Basalam source price is genuinely unknown stay NULL.
    """
    cur = db.execute("""
        UPDATE basalam_products
        SET purchase_price_rial =
            CAST(round(coalesce(nullif(original_price_toman,0),
                                price_toman) * 7.0 / 100) * 100 AS INTEGER)
        WHERE coalesce(nullif(original_price_toman,0), price_toman) > 0
          AND coalesce(purchase_price_rial,0) <>
            CAST(round(coalesce(nullif(original_price_toman,0),
                                price_toman) * 7.0 / 100) * 100 AS INTEGER)""")
    basalam_fixed = cur.rowcount
    cur = db.execute("""
        UPDATE dk_products
        SET purchase_price_rial = (
            SELECT b.purchase_price_rial FROM matches m
            JOIN basalam_products b ON b.pid = m.basalam_pid
            WHERE m.dkp = dk_products.dkp AND m.deleted_at IS NULL)
        WHERE dkp IN (SELECT dkp FROM matches WHERE deleted_at IS NULL)
          AND coalesce(purchase_price_rial,0) <> coalesce((
            SELECT b.purchase_price_rial FROM matches m
            JOIN basalam_products b ON b.pid = m.basalam_pid
            WHERE m.dkp = dk_products.dkp AND m.deleted_at IS NULL),0)""")
    dk_fixed = cur.rowcount
    db.commit()
    print(f"purchase-price sync: basalam_fixed={basalam_fixed} "
          f"dk_fixed={dk_fixed}")
    return {"basalam_fixed": basalam_fixed, "dk_fixed": dk_fixed}

def recompute(db: sqlite3.Connection) -> list[dict]:
    """Refresh pricing_ramp for ALL matched products; return ramping rows."""
    ensure_schema(db)
    sync_purchase_prices(db)
    prev = {r[0]: r for r in db.execute(
        "SELECT variant_id, blocked_count, blocked_reason, last_raised_at, step_pct "
        "FROM pricing_ramp WHERE variant_id IS NOT NULL")}
    matches = db.execute("""
        SELECT m.dkp, m.basalam_pid, b.price_toman, b.original_price_toman,
               p.deleted_at
        FROM matches m
        JOIN basalam_products b ON b.pid = m.basalam_pid
        JOIN dk_products p ON p.dkp = m.dkp
        WHERE m.deleted_at IS NULL AND b.deleted_at IS NULL
          AND p.deleted_at IS NULL AND p.not_in_panel=0""").fetchall()
    ts = now_iso()
    seen_variants: set[int] = set()
    ramping: list[dict] = []
    counts: dict[str, int] = {}
    for dkp, pid, price_t, orig_t, prod_deleted in matches:
        base_t = orig_t or price_t
        purchase = int(round(base_t * 10 * 0.7)) if base_t else None
        target = target_sale(purchase) if purchase else None
        variants = db.execute(
            "SELECT variant_id, active, price_sale_rial FROM dk_variants "
            "WHERE dkp=? AND deleted_at IS NULL", (dkp,)).fetchall()
        rows = variants if variants else [(None, None, None)]
        for vid, active, current in rows:
            if vid is not None:
                seen_variants.add(vid)
            blocked_count, blocked_reason, last_raised, step_pct = (
                prev.get(vid, (None, 0, None, None, 5.0))[1:] if vid else (0, None, None, 5.0))
            step_pct = 2.5 if blocked_count else 5.0
            if prod_deleted:
                status = "excluded"
            elif dkp in EXCLUDED:
                status = "excluded"
            elif vid is None:
                status = "no_variant"
            elif not purchase or current is None:
                status = "no_price"
            elif not active:
                status = "inactive"
            elif current >= target * 0.995:
                # 0.5% tolerance: legacy x1.7-of-Basalam prices sit 0.06%
                # below 2.43x purchase (2.43*0.7=1.701); not worth a write.
                status = "above" if current > target else "reached"
            else:
                status = "blocked" if blocked_count else "ramping"
            nxt = None
            weeks = None
            if status in ("ramping", "blocked") and current and target:
                nxt = min(target, ceil100(current * (1 + step_pct / 100.0)))
                if nxt <= current:
                    nxt = min(target, current + 100)
                weeks = max(1, math.ceil(math.log(target / current) /
                                         math.log(1 + step_pct / 100.0)))
            counts[status] = counts.get(status, 0) + 1
            conflict = ("ON CONFLICT(dkp) WHERE variant_id IS NULL" if vid is None
                        else "ON CONFLICT(dkp, variant_id)")
            db.execute(f"""
                INSERT INTO pricing_ramp(dkp, variant_id, basalam_pid,
                  basalam_price_toman, basalam_original_price_toman,
                  purchase_price_rial, target_sale_rial, current_sale_rial,
                  current_k, target_k, gap_pct, weeks_remaining, step_pct,
                  next_step_sale_rial, status, blocked_reason, blocked_count,
                  last_raised_at, updated_at)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                {conflict} DO UPDATE SET
                  basalam_pid=excluded.basalam_pid,
                  basalam_price_toman=excluded.basalam_price_toman,
                  basalam_original_price_toman=excluded.basalam_original_price_toman,
                  purchase_price_rial=excluded.purchase_price_rial,
                  target_sale_rial=excluded.target_sale_rial,
                  current_sale_rial=excluded.current_sale_rial,
                  current_k=excluded.current_k, target_k=excluded.target_k,
                  gap_pct=excluded.gap_pct,
                  weeks_remaining=excluded.weeks_remaining,
                  step_pct=excluded.step_pct,
                  next_step_sale_rial=excluded.next_step_sale_rial,
                  status=excluded.status, updated_at=excluded.updated_at,
                  deleted_at=NULL""",
                (dkp, vid, pid, price_t, orig_t, purchase, target, current,
                 round(current / purchase, 4) if current and purchase else None,
                 round(target / purchase, 4) if target and purchase else None,
                 round((target / current - 1) * 100, 2) if current and target else None,
                 weeks, step_pct, nxt, status, blocked_reason, blocked_count,
                 last_raised, ts))
            # Weekly guard: a variant raised within the last 6 days must not
            # get another step if --apply runs again (double-step prevention).
            recently_raised = False
            if last_raised:
                try:
                    lr = datetime.fromisoformat(str(last_raised).replace("Z", "+00:00"))
                    recently_raised = (datetime.now(timezone.utc) - lr
                                       < timedelta(days=6))
                except Exception:
                    recently_raised = False
            if status in ("ramping", "blocked") and recently_raised:
                counts["raised_this_week"] = counts.get("raised_this_week", 0) + 1
            elif status in ("ramping", "blocked"):
                ramping.append({"dkp": dkp, "variant_id": vid, "basalam_pid": pid,
                                "purchase_rial": purchase, "target_rial": target,
                                "current_rial": current, "next_step_rial": nxt,
                                "step_pct": step_pct, "weeks_remaining": weeks,
                                "reaches_target": nxt >= target})
    # soft-delete ramp rows whose variant vanished
    for (vid,) in db.execute("SELECT variant_id FROM pricing_ramp "
                             "WHERE variant_id IS NOT NULL AND deleted_at IS NULL"):
        if vid not in seen_variants:
            db.execute("UPDATE pricing_ramp SET deleted_at=?, status='excluded', "
                       "deleted_reason='variant no longer present', updated_at=? "
                       "WHERE variant_id=?", (ts, ts, vid))
    db.commit()
    print("pricing_ramp counts:", json.dumps(counts, ensure_ascii=False))
    print(f"matched products={len(matches)} ramping/blocked={len(ramping)} "
          f"reaches_target_this_step={sum(r['reaches_target'] for r in ramping)}")
    return ramping

# ---- seller API (apply only) ----
def _tokens() -> dict:
    data = json.loads(TOKENS.read_text())
    return data.get("data") or data

def _save_tokens(tok: dict) -> None:
    tmp = TOKENS.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"status": "ok", "data": tok}, ensure_ascii=False))
    os.chmod(tmp, 0o600); os.replace(tmp, TOKENS); os.chmod(TOKENS, 0o600)

def _req(method: str, path: str, body: dict | None = None) -> tuple[int, dict]:
    # curl, not urllib: urllib responses truncate at ~130KB through the
    # egress proxy (IncompleteRead on every /variants page, 2026-12-21),
    # while curl reads the full 174KB page. Token goes via stdin config,
    # never argv. GETs retry on transport failure; POSTs never retry
    # (a lost batch response must not become a duplicate job).
    import subprocess
    tok = _tokens()
    cfg = (f'header = "Authorization: Bearer {tok["access_token"]}"\n'
           'header = "User-Agent: DigikalaTrustedBot/SelfToken/1948836"\n'
           'header = "Accept: application/json"\n'
           'header = "Content-Type: application/json"\n')
    attempts = 3 if method == "GET" else 1
    last_err = ""
    for attempt in range(attempts):
        cmd = ["curl", "-sS", "--max-time", "60", "-K", "-",
               "-X", method, "-w", "\n%{http_code}"]
        if body is not None:
            # body carries no secret (variant ids/prices, or refresh tokens
            # for /auth/refresh-token -- keep that one off argv too via a
            # second stdin is impossible, so use --data-binary @/dev/stdin
            # is also taken; fall back to argv only for non-auth bodies).
            if "refresh-token" in path:
                cfg += f'data-binary = {json.dumps(json.dumps(body))}\n'
            else:
                cmd += ["--data-binary", json.dumps(body)]
        payload = cfg
        r = subprocess.run(cmd + [LIVE_BASE + path], input=payload.encode(),
                           capture_output=True)
        out = r.stdout.decode(errors="replace")
        if r.returncode == 0 and "\n" in out:
            raw, _, code = out.rpartition("\n")
            try:
                return int(code), json.loads(raw or "{}")
            except Exception:
                return int(code), {"raw": raw[:500]}
        last_err = r.stderr.decode(errors="replace")[:300]
        if attempt + 1 < attempts:
            time.sleep(10)
    raise SystemExit(f"seller API {method} {path} transport failed: {last_err}")

def ensure_token() -> None:
    tok = _tokens()
    exp = tok.get("access_token_expires_at")
    need = True
    if exp:
        try:
            if isinstance(exp, dict):
                # {'date': '2026-12-21 10:18:00.073433', 'timezone': 'Asia/Tehran'}
                from zoneinfo import ZoneInfo
                e = datetime.fromisoformat(exp["date"]).replace(
                    tzinfo=ZoneInfo(exp.get("timezone") or "Asia/Tehran"))
            else:
                e = datetime.fromisoformat(str(exp).replace("Z", "+00:00"))
            need = e - datetime.now(timezone.utc) < timedelta(minutes=10)
        except Exception:
            need = True
    if need:
        status, data = _req("POST", "/auth/refresh-token",
                            {"access_token": tok.get("access_token"),
                             "refresh_token": tok.get("refresh_token")})
        new = data.get("data") or data
        if status != 200 or "access_token" not in new:
            raise SystemExit(f"token refresh failed: HTTP {status}")
        if "refresh_token" not in new and tok.get("refresh_token"):
            new["refresh_token"] = tok["refresh_token"]
        _save_tokens(new)

def fetch_live_variants() -> dict[int, dict]:
    out: dict[int, dict] = {}
    page = 1
    while True:
        status, data = _req("GET", f"/variants?page={page}")
        if status == 429:
            raise SystemExit("seller API 429 — stopping this source, report partial")
        if status != 200:
            raise SystemExit(f"GET /variants HTTP {status}: {str(data)[:300]}")
        items = (data.get("data") or {}).get("items") or data.get("data") or []
        if isinstance(items, dict):
            items = items.get("items") or []
        if not items:
            break
        for it in items:
            vid = it.get("variant_id") or it.get("id")
            if vid:
                out[int(vid)] = it
        if len(items) < 50:
            break
        page += 1
        time.sleep(7)  # seller API rate limit is 10 req/min; pace pagination
    return out

def apply(db: sqlite3.Connection, ramping: list[dict], limit: int | None) -> dict:
    ensure_token()
    live = fetch_live_variants()
    print(f"live variants fetched={len(live)}")
    todo = []
    for r in ramping:
        lv = live.get(r["variant_id"])
        if not lv:
            r["result"] = "blocked: variant not in live list"; continue
        live_price = lv.get("price_sale") or lv.get("selling_price") or lv.get("price")
        live_active = lv.get("active")
        if live_active in (False, 0):
            r["result"] = "blocked: inactive live"; continue
        if live_price and int(live_price) >= r["next_step_rial"]:
            r["result"] = f"already_at_or_above_step live={live_price}"; continue
        r["live_before"] = int(live_price) if live_price else r["current_rial"]
        todo.append(r)
    if limit:
        todo = todo[:limit]
    print(f"to_write={len(todo)}")
    if not todo:
        return {"written": 0, "blocked": [r for r in ramping if r.get("result")]}
    ts = now_iso()
    # intent BEFORE write
    cur = db.execute(
        "INSERT INTO actions(action_type, actor, created_at, external_ref, summary, payload_json) "
        "VALUES('pricing_ramp_intent','muse-main',?,?,?,?)",
        (ts, f"ramp-{ts}", f"Weekly 5% ramp intent: {len(todo)} variants",
         json.dumps(todo, ensure_ascii=False)))
    intent_id = cur.lastrowid
    for r in todo:
        db.execute("INSERT OR IGNORE INTO action_products(action_id, dkp) VALUES(?,?)",
                   (intent_id, r["dkp"]))
        db.execute("UPDATE pricing_ramp SET last_intent_at=? WHERE variant_id=?",
                   (ts, r["variant_id"]))
    db.commit()
    # write in chunks; first chunk = 1 item to verify endpoint behaviour
    # API deadline is a duration in seconds and must be < 3600 (epoch rejected
    # with HTTP 400 on 2026-12-20); 1800s processing window.
    deadline = 1800
    # Batch API caps items at 50 per job (HTTP 400 validation,
    # 2026-12-21: n=187 rejected, nothing written) and rejects a new job
    # while one is in_progress (HTTP 425, 2026-12-20). So: chunks of <=50,
    # 90s pause between jobs, stop at once on 425/429 (seller rule, no
    # back-to-back retries) but still read-back-mark submitted chunks.
    chunks = [todo[i:i + 50] for i in range(0, len(todo), 50)]
    batch_refs = []
    submitted: list[dict] = []
    stop_reason = None
    for idx, chunk in enumerate(chunks):
        body = {"deadline": deadline,
                "items": [{"variant_id": r["variant_id"],
                           "payload": {"selling_price": r["next_step_rial"]}} for r in chunk]}
        status, data = _req("POST", "/batch/variant/update", body)
        print(f"batch write chunk {idx + 1}/{len(chunks)} n={len(chunk)} "
              f"HTTP {status}: {str(data)[:300]}")
        if status in (429, 425):
            stop_reason = f"seller API {status} on chunk {idx + 1} — stopped"
            break
        batch_refs.append(str(data)[:500])
        if status not in (200, 201, 202):
            stop_reason = f"batch HTTP {status} on chunk {idx + 1} — stopped"
            break
        submitted.extend(chunk)
        if idx + 1 < len(chunks):
            time.sleep(90)
    for r in todo:
        if r not in submitted:
            r["result"] = f"not_submitted: {stop_reason}"
    if stop_reason:
        print("STOP:", stop_reason, f"submitted={len(submitted)}/{len(todo)}")
    if not submitted:
        return {"written": 0, "blocked": todo, "stop_reason": stop_reason}
    todo_all, todo = todo, submitted
    # Batch jobs process asynchronously: wait, then read-back verify every
    # write. A 429 here means submitted-but-unverified (resumable: next run
    # skips live prices already at/above the step), never "blocked".
    def _verified(live_map: dict) -> int:
        n = 0
        for r in todo:
            lv = live_map.get(r["variant_id"]) or {}
            price = lv.get("price_sale") or lv.get("selling_price") or lv.get("price")
            if price and int(price) == r["next_step_rial"]:
                n += 1
        return n
    live2 = {}
    for wait_s in (90, 120):
        time.sleep(wait_s)
        try:
            live2 = fetch_live_variants()
        except SystemExit:
            raise SystemExit("batch submitted but read-back hit seller API "
                             "limit — unverified, intent logged, resumable")
        print(f"read-back after {wait_s}s wait: verified={_verified(live2)}/{len(todo)}")
        if _verified(live2) == len(todo):
            break
    raised = reached = 0
    for r in todo:
        lv = live2.get(r["variant_id"]) or {}
        price = lv.get("price_sale") or lv.get("selling_price") or lv.get("price")
        if price and int(price) == r["next_step_rial"]:
            r["result"] = "raised_verified"; raised += 1
            if r["next_step_rial"] >= r["target_rial"]:
                reached += 1
            db.execute("INSERT OR IGNORE INTO dk_price_history(variant_id, price_sale_rial, "
                       "stock, active, observed_at, source) VALUES(?,?,?,?,?,?)",
                       (r["variant_id"], r["next_step_rial"],
                        lv.get("marketplace_stock") or lv.get("stock"), 1, ts,
                        "pricing-ramp-5pct"))
            db.execute("UPDATE dk_variants SET price_sale_rial=?, fetched_at=? WHERE variant_id=?",
                       (r["next_step_rial"], ts, r["variant_id"]))
            db.execute("UPDATE pricing_ramp SET current_sale_rial=?, last_raised_at=?, "
                       "blocked_count=0, blocked_reason=NULL, status=?, updated_at=? "
                       "WHERE variant_id=?",
                       (r["next_step_rial"], ts,
                        "reached" if r["next_step_rial"] >= r["target_rial"] else "ramping",
                        ts, r["variant_id"]))
        else:
            r["result"] = f"blocked: read-back price={price} expected={r['next_step_rial']}"
            db.execute("UPDATE pricing_ramp SET status='blocked', blocked_count=blocked_count+1, "
                       "blocked_reason=?, step_pct=2.5, updated_at=? WHERE variant_id=?",
                       (r["result"], ts, r["variant_id"]))
    cur = db.execute(
        "INSERT INTO actions(action_type, actor, created_at, external_ref, summary, payload_json) "
        "VALUES('pricing_ramp_applied','muse-main',?,?,?,?)",
        (now_iso(), f"ramp-applied-{ts}",
         f"Weekly 5% ramp: raised_verified={raised} reached_target={reached} "
         f"blocked={len(todo)-raised} not_submitted={len(todo_all)-len(todo)}"
         + (f" stop={stop_reason}" if stop_reason else ""),
         json.dumps({"batch_refs": batch_refs, "rows": todo_all,
                     "stop_reason": stop_reason}, ensure_ascii=False)))
    for r in todo_all:
        db.execute("INSERT OR IGNORE INTO action_products(action_id, dkp) VALUES(?,?)",
                   (cur.lastrowid, r["dkp"]))
    db.commit()
    return {"written": raised, "reached": reached, "stop_reason": stop_reason,
            "blocked": [r for r in todo_all if r.get("result") != "raised_verified"]}

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=DB_DEFAULT)
    ap.add_argument("--plan", action="store_true")
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--out", help="write first-batch JSON list here")
    a = ap.parse_args()
    if not (a.plan or a.apply):
        ap.error("choose --plan or --apply")
    db = sqlite3.connect(a.db)
    db.execute("PRAGMA foreign_keys=ON")
    ramping = recompute(db)
    if a.out:
        Path(a.out).write_text(json.dumps(ramping, ensure_ascii=False, indent=1))
        print("wrote", a.out, len(ramping))
    for r in ramping[:10]:
        print(r)
    if a.apply:
        res = apply(db, ramping, a.limit)
        print(json.dumps({k: (len(v) if isinstance(v, list) else v)
                          for k, v in res.items()}, ensure_ascii=False))
        for b in res.get("blocked", [])[:250]:
            print("BLOCKED", b["dkp"], b["variant_id"], b.get("result"))

if __name__ == "__main__":
    main()
