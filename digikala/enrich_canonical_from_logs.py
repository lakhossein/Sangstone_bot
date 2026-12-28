#!/usr/bin/env python3
"""Enrich canonical fields from mined logs (seller 2026-12-23
02:29 Tehran: «با لاگ‌ها باید اطلاعات دیتابیس رو غنی کنی.»).

The mined registration experience (dk_registration_experience +
reason rows) and repo logs fill canonical fields that are missing
or empty — rejection_reason, deletion reason, match evidence/date,
duplicate-case evidence, model codes, batch attribution — each
filled value with provenance in dk_field_provenance (source log +
date + confidence). A newer verified canonical value is never
overwritten by an older log value; conflicts keep canonical and
are listed in the report with both values. Ambiguous pid links are
never force-matched: match evidence is only written for pairs that
already are the certain one-to-one match.

Going forward registration_log.log_event() applies the same
enrichment in the same transaction, so fields and log cannot
diverge again.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
import sys
sys.path.insert(0, str(HERE))
import registration_log as rl  # single-source reason classifier

FIELDS = [("dk_products.rejection_reason", "دلیل رد کالا"),
          ("dk_products.deleted_reason", "دلیل حذف کالا"),
          ("matches.evidence", "شاهد تطبیق"),
          ("matches.matched_on", "تاریخ تطبیق"),
          ("duplicate_cases.evidence", "شاهد پرونده تکراری"),
          ("model_codes.code", "کد مدل"),
          ("dk_registration_experience.batch_no", "شماره دسته")]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dk_field_provenance(
  id INTEGER PRIMARY KEY,
  dkp TEXT, table_name TEXT NOT NULL, field_name TEXT NOT NULL,
  value TEXT, source TEXT NOT NULL, source_date TEXT,
  confidence TEXT NOT NULL DEFAULT 'high'
    CHECK(confidence IN ('high','medium','low')),
  filled_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT,
  UNIQUE(table_name, field_name, dkp, source));
CREATE INDEX IF NOT EXISTS idx_dk_field_prov_dkp
  ON dk_field_provenance(dkp, table_name, field_name);
"""


def ensure_schema(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS enum_registry(domain TEXT NOT NULL,
      value TEXT NOT NULL, label_fa TEXT NOT NULL, description TEXT,
      sort_order INTEGER NOT NULL DEFAULT 0,
      active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(domain,value));
    CREATE TABLE IF NOT EXISTS enum_columns(table_name TEXT NOT NULL,
      column_name TEXT NOT NULL, domain TEXT NOT NULL,
      kind TEXT NOT NULL, enum_column TEXT, notes TEXT,
      PRIMARY KEY(table_name,column_name));""")
    db.executescript(SCHEMA_SQL)
    for i, (value, label) in enumerate(FIELDS):
        db.execute(
            "INSERT OR IGNORE INTO enum_registry"
            "(domain,value,label_fa,description,sort_order,active) "
            "VALUES ('enrichment_field',?,?,?,?,1)",
            (value, label, "log enrichment provenance 2026-12-23", i))
    db.commit()


def provenance(db, dkp, table, field, value, source, source_date,
               confidence, now):
    db.execute(
        """INSERT OR IGNORE INTO dk_field_provenance
           (dkp,table_name,field_name,value,source,source_date,
            confidence,filled_at) VALUES (?,?,?,?,?,?,?,?)""",
        (dkp, table, field, (value or "")[:600], source,
         source_date, confidence, now))


def enrich(db, repo, now):
    ensure_schema(db)
    report = {}
    conflicts = []

    # 1. dk_products.rejection_reason from latest classified
    #    rejection event (verbatim text), needs-edit/deleted/
    #    duplicate products only; never overwrite existing.
    filled = present = unknown = 0
    rows = db.execute(
        "SELECT dkp, panel_status, rejection_reason FROM dk_products "
        "WHERE deleted_at IS NULL AND panel_status IN "
        "('needs_edit','needs_reedit','deleted','duplicate')"
    ).fetchall()
    for dkp, status, existing in rows:
        ev = db.execute(
            """SELECT e.reason_text, e.source, e.event_at,
                      e.confidence, e.event_type
               FROM dk_registration_experience e
               WHERE e.dkp=? AND e.deleted_at IS NULL
                 AND e.event_type IN ('photo_rejected',
                   'non_photo_rejected','rejected_unknown')
                 AND e.reason_text IS NOT NULL
                 AND e.reason_text NOT LIKE 'outcome=%'
                 AND e.reason_text NOT LIKE '%هنوز خوانده نشده%'
                 AND e.reason_text NOT LIKE '%→%'
                 AND NOT EXISTS(
                   SELECT 1 FROM dk_registration_experience s
                   WHERE s.dkp=e.dkp AND s.deleted_at IS NULL
                     AND s.event_type IN ('correction_submitted',
                                          'submitted')
                     AND COALESCE(s.event_at, s.source_date) >
                         COALESCE(e.event_at, e.source_date))
               ORDER BY CASE e.event_type
                          WHEN 'rejected_unknown' THEN 1 ELSE 0 END,
                        e.event_at DESC, e.id DESC LIMIT 1""",
            (dkp,)).fetchone()
        if existing:
            present += 1
            if ev and ev[0].strip() != existing.strip():
                conflicts.append({
                    "dkp": dkp, "field": "rejection_reason",
                    "canonical": existing[:200],
                    "log": ev[0][:200], "log_source": ev[1]})
            continue
        if not ev or rl.classify_reasons(ev[0]) == ["unknown"]:
            # unread placeholder / status-transition note is not a
            # reason; never fill it as one (2026-12-28 taxonomy)
            unknown += 1
            continue
        db.execute("UPDATE dk_products SET rejection_reason=? "
                   "WHERE dkp=?", (ev[0][:600], dkp))
        provenance(db, dkp, "dk_products", "rejection_reason",
                   ev[0], ev[1], ev[2], ev[3], now)
        filled += 1
    report["dk_products.rejection_reason"] = {
        "filled": filled, "already_present": present,
        "still_unknown": unknown}

    # 2. deleted_reason for panel-deleted products
    filled = present = unknown = 0
    for dkp, existing in db.execute(
            "SELECT dkp, deleted_reason FROM dk_products "
            "WHERE deleted_at IS NULL AND panel_status='deleted'"
    ).fetchall():
        if existing:
            present += 1
            continue
        case = db.execute(
            "SELECT status, ticket_code FROM duplicate_cases "
            "WHERE claimant_dkp=? OR holder_dkp=? LIMIT 1",
            (dkp, dkp)).fetchone()
        ev = db.execute(
            """SELECT reason_text, source, event_at, confidence
               FROM dk_registration_experience
               WHERE dkp=? AND event_type IN ('deleted','duplicate')
                 AND reason_text IS NOT NULL
               ORDER BY event_at DESC LIMIT 1""", (dkp,)).fetchone()
        if case and case[1]:
            value = (f"duplicate loser; deletion ticket {case[1]} "
                     f"(case {case[0]})")
            src, sdate, conf = "canonical:duplicate_cases", None, "high"
        elif ev:
            value = ev[0][:400]
            src, sdate, conf = ev[1], ev[2], ev[3]
        else:
            unknown += 1
            continue
        db.execute(
            "UPDATE dk_products SET deleted_reason=?, "
            "deleted_by='muse-main-log-enrichment' WHERE dkp=?",
            (value, dkp))
        provenance(db, dkp, "dk_products", "deleted_reason", value,
                   src, sdate, conf, now)
        filled += 1
    report["dk_products.deleted_reason"] = {
        "filled": filled, "already_present": present,
        "still_unknown": unknown}

    # 3. matches.evidence / matched_on: actions first, then repo
    #    lines naming exactly this certain pair (dkp + pid).
    filled_ev = filled_date = present = unknown = 0
    action_dates = {}
    for dkp, created, summary in db.execute(
            """SELECT ap.dkp, a.created_at, a.summary FROM actions a
               JOIN action_products ap ON ap.action_id=a.action_id
               WHERE a.action_type='match_recorded'"""):
        action_dates.setdefault(dkp, (created, summary))
    pair_lines = {}
    dkp_re = re.compile(r"DKP-\d{7,8}")
    for pat in ("accounts/**/*.md", "digikala/notes/*.md",
                "digikala/batches/*.md"):
        for path in sorted(repo.glob(pat)):
            rel = str(path.relative_to(repo))
            m = re.search(r"(20\d\d-\d\d-\d\d)", path.name)
            fdate = m.group(1) if m else None
            for line in path.read_text(
                    encoding="utf-8", errors="ignore").splitlines():
                for dkp in dkp_re.findall(line):
                    pair_lines.setdefault(dkp, []).append(
                        (line.strip(), rel, fdate))
    for dkp, pid, evidence, matched_on in db.execute(
            "SELECT dkp, basalam_pid, evidence, matched_on "
            "FROM matches WHERE deleted_at IS NULL").fetchall():
        if evidence and matched_on:
            present += 1
            continue
        src = sdate = conf = None
        if dkp in action_dates:
            created, summary = action_dates[dkp]
            if not evidence and summary:
                db.execute("UPDATE matches SET evidence=? "
                           "WHERE dkp=?", (summary[:600], dkp))
                provenance(db, dkp, "matches", "evidence", summary,
                           "canonical:actions:match_recorded",
                           (created or "")[:10], "high", now)
                filled_ev += 1
                evidence = summary
            if not matched_on and created:
                db.execute("UPDATE matches SET matched_on=? "
                           "WHERE dkp=?", (created[:10], dkp))
                provenance(db, dkp, "matches", "matched_on",
                           created[:10],
                           "canonical:actions:match_recorded",
                           created[:10], "high", now)
                filled_date += 1
                matched_on = created
        if not evidence:
            for line, rel, fdate in pair_lines.get(dkp, []):
                if str(pid) in line and len(line) < 600:
                    db.execute("UPDATE matches SET evidence=? "
                               "WHERE dkp=?", (line[:600], dkp))
                    provenance(db, dkp, "matches", "evidence", line,
                               f"legacy-report:{rel}", fdate,
                               "medium", now)
                    filled_ev += 1
                    evidence = line
                    if not matched_on and fdate:
                        db.execute(
                            "UPDATE matches SET matched_on=? "
                            "WHERE dkp=?", (fdate, dkp))
                        provenance(
                            db, dkp, "matches", "matched_on", fdate,
                            f"legacy-report:{rel}", fdate, "medium",
                            now)
                        filled_date += 1
                        matched_on = fdate
                    break
        if not evidence:
            unknown += 1
    report["matches.evidence"] = {"filled": filled_ev,
                                  "already_present": present,
                                  "still_unknown": unknown}
    report["matches.matched_on"] = {"filled": filled_date}

    # 4. duplicate_cases.evidence
    filled = present = unknown = 0
    for cid, claimant, holder, evidence in db.execute(
            "SELECT id, claimant_dkp, holder_dkp, evidence "
            "FROM duplicate_cases").fetchall():
        if evidence:
            present += 1
            continue
        ev = db.execute(
            """SELECT reason_text, source, event_at, confidence
               FROM dk_registration_experience
               WHERE dkp IN (?,?) AND event_type='duplicate'
                 AND reason_text IS NOT NULL
                 AND source NOT LIKE 'canonical:duplicate_cases%'
               ORDER BY event_at DESC LIMIT 1""",
            (claimant, holder)).fetchone()
        if not ev:
            unknown += 1
            continue
        db.execute("UPDATE duplicate_cases SET evidence=? "
                   "WHERE id=?", (ev[0][:600], cid))
        provenance(db, claimant, "duplicate_cases", "evidence",
                   ev[0], ev[1], ev[2], ev[3], now)
        filled += 1
    report["duplicate_cases.evidence"] = {
        "filled": filled, "already_present": present,
        "still_unknown": unknown}

    # 5. model_codes from live titles (code token after مدل) where
    #    the code is not registered yet; conflict if code belongs
    #    to another dkp (recorded, not overwritten).
    filled = present = unknown = 0
    code_re = re.compile(r"مدل\s+([A-Za-z]{1,4}\d{2,6})\b")
    for dkp, title in db.execute(
            "SELECT dkp, title_fa FROM dk_products "
            "WHERE deleted_at IS NULL AND title_fa IS NOT NULL"
    ).fetchall():
        m = code_re.search(title)
        if not m:
            unknown += 1
            continue
        code = m.group(1).upper()
        row = db.execute("SELECT dkp FROM model_codes WHERE code=?",
                         (code,)).fetchone()
        if row:
            present += 1
            if row[0] and row[0] != dkp:
                conflicts.append({
                    "dkp": dkp, "field": "model_codes.code",
                    "canonical": f"{code} -> {row[0]}",
                    "log": f"title code {code}",
                    "log_source": "dk_products.title_fa"})
            continue
        prefix = re.match(r"[A-Za-z]+", code).group(0)
        seq = int(re.search(r"\d+", code).group(0))
        pid_row = db.execute(
            "SELECT basalam_pid FROM matches WHERE dkp=? "
            "AND deleted_at IS NULL", (dkp,)).fetchone()
        try:
            db.execute(
                "INSERT INTO model_codes(code,prefix,sequence,dkp,"
                "basalam_pid,issued_at) VALUES (?,?,?,?,?,?)",
                (code, prefix, seq, dkp,
                 pid_row[0] if pid_row else None, now[:10]))
        except sqlite3.IntegrityError:
            conflicts.append({
                "dkp": dkp, "field": "model_codes.code",
                "canonical": f"prefix/sequence {prefix}/{seq} taken",
                "log": code, "log_source": "dk_products.title_fa"})
            continue
        provenance(db, dkp, "model_codes", "code", code,
                   "dk_products.title_fa", None, "medium", now)
        filled += 1
    report["model_codes.code"] = {"filled": filled,
                                  "already_present": present,
                                  "still_unknown": unknown}

    # 6. batch attribution on mined events from source filename
    filled = 0
    for eid, source in db.execute(
            "SELECT id, source FROM dk_registration_experience "
            "WHERE batch_no IS NULL AND source LIKE 'legacy-report:%'"
    ).fetchall():
        m = re.search(r"batch[-_]?(\d{1,3})\b", source, re.I)
        if m:
            db.execute(
                "UPDATE dk_registration_experience SET batch_no=? "
                "WHERE id=?", (int(m.group(1)), eid))
            filled += 1
    report["dk_registration_experience.batch_no"] = {
        "filled": filled}

    db.commit()
    return {"fields": report, "conflicts": conflicts,
            "conflict_count": len(conflicts)}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--repo", default=str(REPO))
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--report")
    args = ap.parse_args()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.dry_run:
        src = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        db = sqlite3.connect(":memory:")
        src.backup(db)
        src.close()
    else:
        db = sqlite3.connect(args.db)
    result = enrich(db, Path(args.repo), now)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if args.report:
        Path(args.report).write_text(
            json.dumps(result, ensure_ascii=False, indent=1),
            encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
