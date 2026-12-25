"""Structured monitoring event log subsystem (v1.18.1, approved arch).

log_event() is non-blocking: events go to a bounded in-memory queue
(1000) drained by a batch-writer thread (50 events or 0.5s) into
canonical monitoring_events (append-only, WAL, local only, excluded
from public export) + rotating JSONL data/logs/events.jsonl
(10MB x 10). Critical events write synchronously (guaranteed);
debug events drop under pressure with a drop counter. Redaction at
emission: forbidden keys dropped, secret-shaped values redacted,
message text never logged, actor is platform/system/job (never a
chat ID). Retention 90 days hot, hourly prune. log_event never
raises into callers; user path never waits on disk.
"""
from __future__ import annotations

import json
import logging
import queue
import re
import sqlite3
from dbconn import connect_sync
import threading
import time
import uuid
from datetime import datetime, timedelta, timezone
from logging.handlers import RotatingFileHandler
from pathlib import Path

try:
    from zoneinfo import ZoneInfo
    TEHRAN = ZoneInfo("Asia/Tehran")
except Exception:  # pragma: no cover
    TEHRAN = timezone(timedelta(hours=3, minutes=30))

SCHEMA_VERSION = 1
RETENTION_DAYS = 90
QUEUE_MAX = 1000
BATCH_MAX = 50
BATCH_WAIT_S = 0.5

LEVELS = {"debug", "info", "warning", "error", "critical"}
SUBSYSTEMS = {"bot", "refresh", "sync", "match", "variant", "price",
              "order", "ticket", "job", "deploy", "backup", "monitoring"}
TAXONOMY = {
    "bot": {"update", "handler_error", "start", "polling", "alert_sent"},
    "refresh": {"cycle", "source", "source_error"},
    "sync": {"canonical", "catalog", "health", "divergence", "recovered"},
    "match": {"manual", "manual_completed", "duplicate_case", "round"},
    "variant": {"created", "blocked", "activated", "deactivated"},
    "price": {"changed", "ramp_step", "blocked", "reference_request"},
    "order": {"new", "status", "supply_marked", "pdf",
              "shipment_created", "shipment_received",
              "shipment_status"},
    "ticket": {"filed", "checked", "reply", "question_answered"},
    "job": {"started", "finished", "failed", "missed"},
    "deploy": {"deployed", "restart", "watchdog"},
    "backup": {"created", "restore_test", "failed"},
    "monitoring": {"evaluate", "alert", "recovery", "dropped"},
}
DETAIL_ALLOW = {
    "count", "counts", "alerts", "recovered", "findings", "status",
    "http_status", "endpoint", "rows", "seen", "added", "updated",
    "hidden", "complete", "matches", "unmatched", "error", "reason",
    "price_rial", "old_price_rial", "stock", "duration_s", "job",
    "version", "platform", "queue_depth", "dropped", "dataset",
    "source", "domain", "severity", "key", "title", "pid", "dkp",
    "order_id", "ticket", "variant_id", "attempt", "result",
    "alert_kind", "recipients", "shipment_id",
}
_FORBIDDEN_KEYS = {"token", "password", "secret", "otp", "code",
                   "login_code", "authorization", "cookie", "api_key",
                   "chat_id", "user_id", "text", "message"}
_SECRET_RE = re.compile(
    r"(bot\d{6,}:[A-Za-z0-9_-]{20,}|\b\d{8,}:[A-Za-z0-9_-]{30,}\b|"
    r"Bearer\s+\S+|sk-[A-Za-z0-9]{16,})")

_queue: queue.Queue = queue.Queue(maxsize=QUEUE_MAX)
_writer = None
_writer_lock = threading.Lock()
# v1.23.1: serialize _write_batch — the async writer thread and a
# synchronous critical write hitting the same SQLite file at once
# could lose the critical event (error swallowed), which flaked
# preflight check 41 and could drop real critical alerts.
_write_lock = threading.Lock()
_dropped = 0
_last_prune = 0.0
_file_logger = None
_file_logger_path = None


def sanitize(value):
    if isinstance(value, dict):
        return {k: sanitize(v) for k, v in value.items()
                if str(k).lower() not in _FORBIDDEN_KEYS}
    if isinstance(value, (list, tuple)):
        return [sanitize(v) for v in value]
    if isinstance(value, str):
        return _SECRET_RE.sub("[REDACTED]", value)[:2000]
    return value


def _sanitize_detail(detail):
    if not isinstance(detail, dict):
        return sanitize(detail)
    return {k: sanitize(v) for k, v in detail.items()
            if k in DETAIL_ALLOW and str(k).lower() not in _FORBIDDEN_KEYS}


def _paths(bot_db):
    data = Path(bot_db).parent if bot_db else Path("data")
    return data / "canonical.db", data / "logs" / "events.jsonl"


def _ensure(con):
    con.execute("""CREATE TABLE IF NOT EXISTS monitoring_events(
        id INTEGER PRIMARY KEY, schema_version INTEGER DEFAULT 1,
        ts_utc TEXT, ts_tehran TEXT, level TEXT, subsystem TEXT,
        event_type TEXT, actor TEXT, entity TEXT, correlation_id TEXT,
        run_id TEXT, duration_ms INTEGER, outcome TEXT, detail TEXT)""")
    cols = {r[1] for r in con.execute("PRAGMA table_info(monitoring_events)")}
    for col, ddl in (("schema_version", "INTEGER DEFAULT 1"),
                     ("correlation_id", "TEXT")):
        if col not in cols:
            con.execute(f"ALTER TABLE monitoring_events ADD COLUMN {col} {ddl}")
    for name, cols_ in (("idx_mevents_ts", "ts_utc"),
                        ("idx_mevents_entity", "entity, ts_utc"),
                        ("idx_mevents_sub", "subsystem, level, ts_utc"),
                        ("idx_mevents_corr", "correlation_id")):
        con.execute(f"CREATE INDEX IF NOT EXISTS {name} "
                    f"ON monitoring_events({cols_})")


_COLS = ("schema_version", "ts_utc", "ts_tehran", "level", "subsystem",
         "event_type", "actor", "entity", "correlation_id", "run_id",
         "duration_ms", "outcome", "detail")


def _write_batch(items):
    with _write_lock:
        _write_batch_locked(items)


def _write_batch_locked(items):
    # v1.25.4: the SQLite sink and the rotating-file sink are
    # independent — a failure in one must neither leak its
    # connection nor lose the other copy, and neither failure is
    # swallowed silently (journal line via the module logger).
    global _last_prune, _file_logger, _file_logger_path
    by_path = {}
    for rec, bot_db in items:
        by_path.setdefault(bot_db, []).append(rec)
    for bot_db, recs in by_path.items():
        canonical, logfile = _paths(bot_db)
        if canonical.exists():
            con = None
            try:
                con = connect_sync(canonical, busy_timeout_ms=30000)
                con.execute("PRAGMA journal_mode=WAL")
                _ensure(con)
                con.executemany(
                    f"INSERT INTO monitoring_events({','.join(_COLS)}) "
                    f"VALUES ({','.join('?' * len(_COLS))})",
                    [tuple(r[k] for k in _COLS) for r in recs])
                if time.time() - _last_prune > 3600:
                    _last_prune = time.time()
                    con.execute(
                        "DELETE FROM monitoring_events WHERE ts_utc < ?",
                        ((datetime.now(timezone.utc)
                          - timedelta(days=RETENTION_DAYS)).isoformat(),))
                con.commit()
            except Exception:
                logging.getLogger(__name__).exception(
                    "eventlog: canonical write failed (%d events); "
                    "file sink still attempted", len(recs))
            finally:
                if con is not None:
                    con.close()
        try:
            logfile.parent.mkdir(parents=True, exist_ok=True)
            if _file_logger is None or _file_logger_path != str(logfile):
                _file_logger = logging.getLogger(
                    "sangstone.events." + uuid.uuid4().hex[:8])
                _file_logger.setLevel(logging.INFO)
                _file_logger.propagate = False
                _file_logger.addHandler(RotatingFileHandler(
                    logfile, maxBytes=10_000_000, backupCount=10,
                    encoding="utf-8"))
                _file_logger_path = str(logfile)
            for r in recs:
                _file_logger.info(json.dumps(r, ensure_ascii=False))
        except Exception:
            logging.getLogger(__name__).exception(
                "eventlog: file write failed (%d events); "
                "canonical sink already attempted", len(recs))


def _writer_loop():
    while True:
        try:
            first = _queue.get(timeout=5)
        except queue.Empty:
            continue
        batch = [first]
        deadline = time.time() + BATCH_WAIT_S
        while len(batch) < BATCH_MAX:
            try:
                batch.append(_queue.get(
                    timeout=max(0.01, deadline - time.time())))
            except queue.Empty:
                break
        _write_batch(batch)
        for _ in batch:
            _queue.task_done()


def _ensure_writer():
    global _writer
    with _writer_lock:
        if _writer is None or not _writer.is_alive():
            _writer = threading.Thread(target=_writer_loop, daemon=True,
                                       name="eventlog-writer")
            _writer.start()


def log_event(subsystem, event_type, level="info", actor="system",
              entity=None, run_id=None, correlation_id=None,
              duration_ms=None, outcome=None, detail=None,
              bot_db=None) -> None:
    global _dropped
    try:
        if subsystem not in SUBSYSTEMS:
            subsystem = "monitoring"
        if level not in LEVELS:
            level = "info"
        now = datetime.now(timezone.utc)
        corr = correlation_id or run_id or uuid.uuid4().hex[:12]
        rec = dict(schema_version=SCHEMA_VERSION, ts_utc=now.isoformat(),
                   ts_tehran=now.astimezone(TEHRAN).isoformat(),
                   level=level, subsystem=subsystem, event_type=event_type,
                   actor=sanitize(str(actor))[:40],
                   entity=sanitize(entity) if entity else None,
                   correlation_id=corr, run_id=run_id or corr,
                   duration_ms=duration_ms,
                   outcome=sanitize(outcome) if outcome else None,
                   detail=json.dumps(_sanitize_detail(detail),
                                     ensure_ascii=False)
                   if detail is not None else None)
        if level == "critical":
            _write_batch([(rec, bot_db)])
            return
        _ensure_writer()
        try:
            _queue.put_nowait((rec, bot_db))
        except queue.Full:
            if level == "debug":
                _dropped += 1
                return
            _write_batch([(rec, bot_db)])
    except Exception:
        pass


def flush(timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _queue.unfinished_tasks == 0:
            return True
        time.sleep(0.02)
    return _queue.unfinished_tasks == 0


def saturation():
    return {"queue_depth": _queue.qsize(), "queue_max": QUEUE_MAX,
            "dropped_debug": _dropped}


def query_events(bot_db, entity=None, subsystem=None, level=None,
                 correlation_id=None, limit=20, offset=0):
    canonical, _ = _paths(bot_db)
    if not canonical.exists():
        return []
    con = connect_sync(f"file:{canonical}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE "
                           "name='monitoring_events'").fetchone():
            return []
        sql, args = "SELECT * FROM monitoring_events WHERE 1=1", []
        for col, val in (("entity", entity), ("subsystem", subsystem),
                         ("level", level),
                         ("correlation_id", correlation_id)):
            if val:
                sql += f" AND {col}=?"; args.append(val)
        sql += " ORDER BY id DESC LIMIT ? OFFSET ?"
        args += [limit, offset]
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def event_counts(bot_db, hours=24):
    canonical, _ = _paths(bot_db)
    if not canonical.exists():
        return {}
    con = connect_sync(f"file:{canonical}?mode=ro", uri=True)
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE "
                           "name='monitoring_events'").fetchone():
            return {}
        since = (datetime.now(timezone.utc)
                 - timedelta(hours=hours)).isoformat()
        return {f"{s}/{l}": n for s, l, n in con.execute(
            "SELECT subsystem,level,count(*) FROM monitoring_events "
            "WHERE ts_utc>=? GROUP BY subsystem,level", (since,))}
    finally:
        con.close()


def red_metrics(bot_db, hours=24):
    canonical, _ = _paths(bot_db)
    if not canonical.exists():
        return {}
    con = connect_sync(f"file:{canonical}?mode=ro", uri=True)
    try:
        if not con.execute("SELECT name FROM sqlite_master WHERE "
                           "name='monitoring_events'").fetchone():
            return {}
        since = (datetime.now(timezone.utc)
                 - timedelta(hours=hours)).isoformat()
        out = {}
        for sub, n, errs in con.execute(
                "SELECT subsystem,count(*),"
                "sum(level IN ('error','critical')) FROM monitoring_events "
                "WHERE ts_utc>=? GROUP BY subsystem", (since,)):
            durs = sorted(r[0] for r in con.execute(
                "SELECT duration_ms FROM monitoring_events WHERE ts_utc>=? "
                "AND subsystem=? AND duration_ms IS NOT NULL", (since, sub)))

            def pct(p, durs=durs):
                return durs[min(len(durs) - 1, int(p * len(durs)))] \
                    if durs else None
            out[sub] = {"rate_per_h": round(n / hours, 2), "count": n,
                        "error_pct": round(100 * (errs or 0) / n, 2) if n else 0,
                        "p50_ms": pct(0.50), "p95_ms": pct(0.95)}
        return out
    finally:
        con.close()


def events_text(bot_db, limit=15, offset=0, entity=None):
    rows = query_events(bot_db, entity=entity, limit=limit, offset=offset)
    counts = event_counts(bot_db)
    sat = saturation()
    lines = ["🧾 <b>رویدادهای اخیر سیستم</b>",
             "۲۴ ساعت گذشته: " + ("، ".join(f"{k}: {v}" for k, v in
                                            sorted(counts.items())) or "—"),
             f"صف لاگ: {sat['queue_depth']}/{sat['queue_max']}"
             + (f" — debug حذف‌شده: {sat['dropped_debug']}"
                if sat["dropped_debug"] else "")]
    icon = {"critical": "🚨", "error": "🔴", "warning": "🟡", "info": "⚪"}
    for r in rows:
        lines.append(f"{icon.get(r['level'], '⚪')} {r['ts_tehran'][11:16]} "
                     f"{r['subsystem']}/{r['event_type']}"
                     + (f" {r['entity']}" if r["entity"] else "")
                     + (f" — {r['outcome']}" if r["outcome"] else ""))
    return "\n".join(lines)
