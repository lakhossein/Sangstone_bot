"""Central-database shadow testing (v1.25.5, seller 2026-12-25:
«ربات رو هم به مرکزی وصل کن که تست بشه. در بازه‌هایی از روز.»).

During the parallel-database week (to 2026-12-31) the bot keeps
reading LIVE canonical for every user-facing behavior; cutover only
after the seller confirms. This module only TESTS the central Turso
database from inside the bot process, every few hours: connectivity,
read latency, and divergence magnitude vs live canonical. It never
writes to central and never feeds user-facing screens.

Known expected lags (not alerts): central dk/basalam/matches behind
live between daily syncs; central account_claims ahead of live
(new claims register directly in central and are pulled back to
live by the daily sync, so between syncs central-ahead claims of
ANY magnitude is expected and never alerts); registration-queue
content lag. Alerts fire only on connection failure, unexpected
direction (central ahead on catalog/matches, live ahead on claims),
or catalog/matches divergence beyond a generous daily-lag
threshold. Thresholds are direction-aware (v1.25.7): the old
generic |delta| loop also fired on expected central-ahead claims
(delta 115 > 100 on 2026-12-29) and would have alerted forever.
Dedupe/cooldown 12h with a recovery message, per monitoring rules.

Disable quickly: CENTRAL_SHADOW_ENABLED=0 in env. Interval:
CENTRAL_SHADOW_INTERVAL_HOURS (default 3). Token file:
CENTRAL_SHADOW_TOKEN_FILE or secrets/turso_db_token_muse_main —
read at call time, never logged or printed.
Manual run (ops): python central_shadow.py --once
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import sqlite3
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

logger = logging.getLogger(__name__)

HOST = os.environ.get(
    "CENTRAL_SHADOW_HOST",
    "sangstone-canonical-sangestoon.aws-eu-central-1.turso.io")
TIMEOUT_S = 20
COOLDOWN_S = 12 * 3600
# Generous daily-lag thresholds for the EXPECTED direction only:
# central behind live on catalog/matches between daily syncs (a
# normal day moves dk ~20, matches ~15; counts move less). The
# unexpected direction (central ahead on catalog/matches, live
# ahead on claims) alerts at any magnitude in compare() itself.
# Claims central-ahead has NO magnitude threshold: new claims
# register directly in central and only reach live at the daily
# pull-back, so that delta grows between syncs by design.
# Queue excluded: its central value is known-stale (128 vs live 0 on
# 2026-12-25, park-tag lag) — note only, never an alert by itself.
THRESHOLDS = {"dk_products": 100, "basalam_products": 100,
              "matches": 100}

METRICS_SQL = (
    "SELECT (SELECT count(*) FROM dk_products),"
    "(SELECT count(*) FROM basalam_products),"
    "(SELECT count(*) FROM matches WHERE deleted_at IS NULL),"
    "(SELECT count(*) FROM account_claims),"
    "(SELECT count(*) FROM account_claims WHERE released_at IS NULL),"
    "(SELECT count(*) FROM v_digikala_registration_queue)")
# Matches fingerprint computed server-side: fetching all 2k pairs
# (~160KB) repeatedly truncated through the egress proxy
# (IncompleteRead, 2026-12-25). Sums over both ids + cross term
# detect content divergence in one small row.
PAIRS_SQL = ("SELECT count(*),coalesce(sum(basalam_pid),0),"
             "coalesce(sum(cast(substr(dkp,5) as integer)),0),"
             "coalesce(sum(basalam_pid*"
             "(cast(substr(dkp,5) as integer)%100000)),0) "
             "FROM matches WHERE deleted_at IS NULL")
KEYS = ("dk_products", "basalam_products", "matches", "claims",
        "claims_open", "queue")


def enabled() -> bool:
    return os.environ.get("CENTRAL_SHADOW_ENABLED", "1").lower() \
        not in ("0", "false", "no")


def interval_hours() -> float:
    try:
        return max(0.25, float(os.environ.get(
            "CENTRAL_SHADOW_INTERVAL_HOURS", "3")))
    except ValueError:
        return 3.0


def _token_path() -> Path:
    env = os.environ.get("CENTRAL_SHADOW_TOKEN_FILE")
    if env:
        return Path(env)
    return Path(__file__).resolve().parent / "secrets" / \
        "turso_db_token_muse_main"


def build_pipeline() -> dict:
    return {"requests": [
        {"type": "execute", "stmt": {"sql": METRICS_SQL}},
        {"type": "execute", "stmt": {"sql": PAIRS_SQL}},
        {"type": "close"}]}


def _rows(result: dict) -> list:
    return [[c.get("value") for c in row]
            for row in result["response"]["result"]["rows"]]


def parse_pipeline(payload: dict) -> dict:
    results = payload["results"]
    for r in results:
        if r.get("type") == "error":
            raise RuntimeError(f"central error: {r.get('error')}")
    metrics = {k: int(v) for k, v in zip(KEYS, _rows(results[0])[0])}
    metrics["matches_hash"] = "-".join(
        str(v) for v in _rows(results[1])[0])
    return metrics


def fetch_central() -> tuple[dict, int]:
    """Blocking Hrana HTTPS read; call via asyncio.to_thread."""
    token = _token_path().read_text(encoding="utf-8").strip()
    body = json.dumps(build_pipeline()).encode()
    # The pairs payload is ~160KB and the egress proxy sometimes
    # truncates it (IncompleteRead, seen 2026-12-25); retry bounded.
    last_exc = None
    url = f"https://{HOST}/v2/pipeline"
    for attempt in range(3):
        t0 = time.monotonic()
        try:
            req = urllib.request.Request(
                url, data=body,
                headers={"Authorization": f"Bearer {token}",
                         "Content-Type": "application/json"})
            try:
                with urllib.request.urlopen(req,
                                            timeout=TIMEOUT_S) as resp:
                    payload = json.load(resp)
            except urllib.error.HTTPError as exc:
                # Turso sometimes 308-redirects the pipeline POST;
                # urllib will not re-POST, so follow Location manually
                # (same host only).
                loc = exc.headers.get("Location") if exc.headers else None
                if exc.code not in (307, 308) or not loc or \
                        urllib.parse.urlparse(loc).netloc != HOST:
                    raise
                url = loc
                continue
            latency_ms = int((time.monotonic() - t0) * 1000)
            return parse_pipeline(payload), latency_ms
        except Exception as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
    raise last_exc


def live_metrics(canonical_db: str) -> dict:
    con = sqlite3.connect(f"file:{canonical_db}?mode=ro", uri=True)
    try:
        row = con.execute(METRICS_SQL).fetchone()
        pairs = con.execute(PAIRS_SQL).fetchone()
    finally:
        con.close()
    metrics = {k: int(v) for k, v in zip(KEYS, row)}
    metrics["matches_hash"] = "-".join(str(v) for v in pairs)
    return metrics


def compare(live: dict, central: dict) -> dict:
    """Return {deltas, problems, notes}; deltas = central - live."""
    deltas = {k: central[k] - live[k] for k in KEYS}
    problems, notes = [], []
    for k in ("dk_products", "basalam_products", "matches"):
        if deltas[k] > 0:
            problems.append(f"{k}: central ahead by {deltas[k]}")
        elif deltas[k] < 0:
            notes.append(f"{k}: central behind live by {-deltas[k]} "
                         "(expected between daily syncs)")
    if deltas["claims"] < 0:
        problems.append(f"claims: live ahead of central by "
                        f"{-deltas['claims']}")
    elif deltas["claims"] > 0:
        notes.append(f"claims: central ahead by {deltas['claims']} "
                     "(expected, direct central claims)")
    if deltas["queue"] != 0:
        notes.append(f"queue delta {deltas['queue']} "
                     "(content lag known)")
    # Direction-aware magnitude guard: only central BEHIND live on
    # catalog/matches beyond the daily-lag threshold is a problem.
    # Central-ahead there already alerted above at any magnitude;
    # claims central-ahead never alerts by magnitude (expected).
    for k, limit in THRESHOLDS.items():
        if deltas[k] < -limit:
            problems.append(
                f"{k}: central behind live by {-deltas[k]} > {limit}")
    if live["matches"] == central["matches"] and \
            live["matches_hash"] != central["matches_hash"]:
        notes.append("matches count equal but pairs hash differs "
                     "(content lag)")
    return {"deltas": deltas, "problems": problems, "notes": notes}


def _state_path(bot_db: str) -> Path:
    return Path(bot_db).parent / "central_shadow_state.json"


def _load_state(bot_db: str) -> dict:
    try:
        return json.loads(_state_path(bot_db).read_text(
            encoding="utf-8"))
    except Exception:
        return {}


def _save_state(bot_db: str, state: dict) -> None:
    try:
        _state_path(bot_db).write_text(
            json.dumps(state, ensure_ascii=False), encoding="utf-8")
    except Exception:
        logger.warning("central_shadow: state save failed", exc_info=True)


async def run_shadow_check(notifier=None, bot_db: str | None = None,
                           canonical_db: str | None = None) -> dict:
    """One shadow check; never raises into the scheduler."""
    from config import settings
    bot_db = bot_db or settings.database_path
    if canonical_db is None:
        from canonical_sync import canonical_path
        canonical_db = str(canonical_path())
    result: dict = {"ok": False}
    try:
        live = await asyncio.to_thread(live_metrics, canonical_db)
        central, latency_ms = await asyncio.to_thread(fetch_central)
        cmp_ = compare(live, central)
        result = {"ok": not cmp_["problems"], "live": live,
                  "central": central, "latency_ms": latency_ms,
                  **cmp_}
    except Exception as exc:  # connection/read failure is the finding
        result = {"ok": False, "error": f"{type(exc).__name__}: {exc}"[:300]}
        logger.warning("central_shadow failed: %s", result["error"])
    # Record in monitoring events (existing taxonomy: sync/health).
    try:
        from eventlog import log_event
        log_event(
            "sync", "health",
            level="info" if result["ok"] else "warning",
            actor="job", entity="central_shadow",
            duration_ms=result.get("latency_ms"),
            outcome="ok" if result["ok"] else "incomplete",
            detail={"source": "central_shadow",
                    "counts": {k: result.get("central", {}).get(k)
                               for k in KEYS},
                    "result": ("ok" if result["ok"] else
                               "; ".join(result.get("problems") or
                                         [result.get("error", "?")]))[:300]},
            bot_db=bot_db)
    except Exception:
        logger.warning("central_shadow: event log failed", exc_info=True)
    # Alert managers on failure/problem only, deduped 12h + recovery.
    state = _load_state(bot_db)
    now = time.time()
    if not result["ok"]:
        key = ";".join(result.get("problems") or
                       [result.get("error", "?")])[:200]
        if notifier is not None and (
                state.get("alert_key") != key
                or now - state.get("alert_at", 0) > COOLDOWN_S):
            from admins import notify_admins
            await notify_admins(
                notifier,
                "⚠️ تست سایه دیتابیس مرکزی مشکل دارد:\n"
                + "\n".join(result.get("problems")
                            or [result.get("error", "?")]))
            state = {"alert_key": key, "alert_at": now}
    elif state.get("alert_key"):
        if notifier is not None:
            from admins import notify_admins
            await notify_admins(
                notifier, "✅ تست سایه دیتابیس مرکزی دوباره سالم است.")
        state = {}
    state["last"] = {"at": now, "ok": result["ok"],
                     "latency_ms": result.get("latency_ms"),
                     "deltas": result.get("deltas")}
    _save_state(bot_db, state)
    logger.info("central_shadow ok=%s latency=%sms deltas=%s",
                result["ok"], result.get("latency_ms"),
                result.get("deltas"))
    return result


if __name__ == "__main__":
    import sys
    if "--once" in sys.argv:
        print(json.dumps(asyncio.run(run_shadow_check()),
                         ensure_ascii=False, indent=1))
