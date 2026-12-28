#!/usr/bin/env python3
"""Reclassify stored rejection reasons into the full taxonomy
(seller 2026-12-28: complete photo + non-photo enum so 'other' is
rarely used; muse-main owns reason recording).

Derived data only, regenerated from stored exact texts:
1. dk_registration_event_reasons rows are recomputed per event
   from dk_registration_experience.reason_text + event-type
   evidence (registration_log.classify_event_reasons). The verbatim
   text on the event is never touched; unread stays 'unknown',
   read-but-unclassifiable becomes 'other' with exact text kept.
2. photo_outcomes.reason_codes refreshed from classified event
   reasons for the same DKP.
3. dk_products.rejection_reason_enum recomputed by the taxonomy
   trigger (touch rejection_reason; text itself unchanged).
4. One actions row (classification_corrected) when anything
   changed. Idempotent: a second run changes nothing.
"""
from __future__ import annotations

import argparse
import collections
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import registration_log as rl


def _dist(db, sql):
    return dict(db.execute(sql))


def run(db, now, dry_run=False):
    rl.ensure_schema(db)
    before_events = _dist(db, "SELECT reason_enum, COUNT(*) FROM "
                          "dk_registration_event_reasons "
                          "WHERE deleted_at IS NULL "
                          "GROUP BY reason_enum")
    before_dk = _dist(db, "SELECT COALESCE(rejection_reason_enum,"
                      "'<null>'), COUNT(*) FROM dk_products "
                      "WHERE deleted_at IS NULL "
                      "GROUP BY rejection_reason_enum")
    events = db.execute(
        """SELECT e.id, e.dkp, e.event_type, e.reason_text,
                  e.source FROM dk_registration_experience e
           WHERE e.deleted_at IS NULL AND EXISTS(
             SELECT 1 FROM dk_registration_event_reasons r
             WHERE r.event_id=e.id AND r.deleted_at IS NULL)"""
    ).fetchall()
    changed_events = 0
    read_events = specific_events = 0
    for eid, dkp, etype, text, source in events:
        codes = rl.classify_event_reasons(etype, text)
        if codes and codes != ["unknown"]:
            read_events += 1
            if any(c not in ("photo_other", "other")
                   for c in codes):
                specific_events += 1
        old = [r[0] for r in db.execute(
            "SELECT reason_enum FROM dk_registration_event_reasons "
            "WHERE event_id=? AND deleted_at IS NULL "
            "ORDER BY reason_enum", (eid,))]
        if sorted(codes) == old:
            continue
        changed_events += 1
        db.execute("DELETE FROM dk_registration_event_reasons "
                   "WHERE event_id=?", (eid,))
        for code in codes:
            db.execute(
                "INSERT OR IGNORE INTO "
                "dk_registration_event_reasons(event_id,dkp,"
                "reason_enum,reason_text,source,created_at) "
                "VALUES (?,?,?,?,?,?)",
                (eid, dkp, code, text, source, now))
        db.execute(
            "UPDATE dk_registration_experience SET reason_codes=? "
            "WHERE id=?",
            (json.dumps(codes, ensure_ascii=False), eid))
    # photo_outcomes reason_codes from classified event reasons
    outcomes_changed = 0
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='photo_outcomes'").fetchone():
        by_dkp = {}
        for dkp, code in db.execute(
                """SELECT DISTINCT r.dkp, r.reason_enum
                   FROM dk_registration_event_reasons r
                   JOIN dk_registration_experience e
                     ON e.id=r.event_id
                   WHERE r.deleted_at IS NULL
                     AND e.deleted_at IS NULL
                     AND e.event_type IN ('photo_rejected',
                       'non_photo_rejected','rejected_unknown',
                       'duplicate','deleted','blocked')
                     AND r.reason_enum NOT IN ('unknown','other')"""):
            by_dkp.setdefault(dkp, []).append(code)
        order = {v: i for i, v in enumerate(rl.REASON_TAXONOMY)}
        for oid, dkp, outcome, old_codes in db.execute(
                "SELECT id, dkp, outcome, reason_codes "
                "FROM photo_outcomes WHERE dkp IS NOT NULL"):
            codes = sorted(by_dkp.get(dkp, []),
                           key=lambda c: order.get(c, 999))
            if outcome == "photo_rejected" and not any(
                    rl.reason_group(c) == "photo" for c in codes):
                codes = ["photo_other"] + codes
            if not codes:
                continue
            new_json = json.dumps(codes, ensure_ascii=False)
            if new_json != (old_codes or ""):
                outcomes_changed += 1
                db.execute(
                    "UPDATE photo_outcomes SET reason_codes=? "
                    "WHERE id=?", (new_json, oid))
    # dk_products enum via taxonomy trigger (text unchanged)
    dk_touched = 0
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_products'").fetchone():
        rows = db.execute(
            "SELECT dkp, rejection_reason, rejection_reason_enum "
            "FROM dk_products WHERE deleted_at IS NULL").fetchall()
        for dkp, text, old_enum in rows:
            db.execute(
                "UPDATE dk_products SET rejection_reason=? "
                "WHERE dkp=?", (text, dkp))
            new_enum = db.execute(
                "SELECT rejection_reason_enum FROM dk_products "
                "WHERE dkp=?", (dkp,)).fetchone()[0]
            if new_enum != old_enum:
                dk_touched += 1
    after_events = _dist(db, "SELECT reason_enum, COUNT(*) FROM "
                         "dk_registration_event_reasons "
                         "WHERE deleted_at IS NULL "
                         "GROUP BY reason_enum")
    after_dk = _dist(db, "SELECT COALESCE(rejection_reason_enum,"
                     "'<null>'), COUNT(*) FROM dk_products "
                     "WHERE deleted_at IS NULL "
                     "GROUP BY rejection_reason_enum")
    report = {
        "events_with_reasons": len(events),
        "events_changed": changed_events,
        "read_events": read_events,
        "specific_events": specific_events,
        "specific_share_of_read": round(
            specific_events / read_events, 4) if read_events else None,
        "outcomes_reason_codes_changed": outcomes_changed,
        "dk_products_enum_changed": dk_touched,
        "before_event_reasons": before_events,
        "after_event_reasons": after_events,
        "before_dk_products_enum": before_dk,
        "after_dk_products_enum": after_dk,
        "other_event_texts": [r[0][:200] for r in db.execute(
            "SELECT DISTINCT reason_text FROM "
            "dk_registration_event_reasons WHERE deleted_at IS NULL "
            "AND reason_enum='other' LIMIT 20")],
    }
    if not dry_run and (changed_events or outcomes_changed
                        or dk_touched):
        db.execute(
            "INSERT INTO actions(action_type, actor, created_at, "
            "external_ref, summary, payload_json) VALUES "
            "('classification_corrected','muse-main',?,"
            "'rejection-reason-taxonomy-2026-12-28',?,?)",
            (now,
             "طبقه‌بندی کامل دلایل رد دیجی‌کالا (عکسی+غیرعکسی، "
             f"{len(rl.REASON_TAXONOMY)} مقدار): "
             f"{changed_events} رویداد بازطبقه‌بندی، "
             f"other رویدادها {before_events.get('other', 0)}"
             f"→{after_events.get('other', 0)}، "
             f"photo_other {before_events.get('photo_other', 0)}"
             f"→{after_events.get('photo_other', 0)}، "
             f"dk_products other {before_dk.get('other', 0)}"
             f"→{after_dk.get('other', 0)}",
             json.dumps(report, ensure_ascii=False)))
    if not dry_run:
        db.commit()
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.dry_run:
        src = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        db = sqlite3.connect(":memory:")
        src.backup(db)
        src.close()
    else:
        db = sqlite3.connect(args.db, timeout=60)
        db.execute("PRAGMA busy_timeout=60000")
    print(json.dumps(run(db, now, args.dry_run),
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
