#!/usr/bin/env python3
"""Fixture test: candidate threshold calibration + reason labels.

Run: python3 digikala/test_photo_feedback_calibration.py
Covers (seller order 2026-12-28, before 2027-01-02 recalibration):
- candidate false-registrable is measured at a threshold calibrated
  on the candidate's own scale (training folds), not at the current
  scorer's 0.65; a candidate whose probabilities sit above 0.65 for
  negatives can still pass the gate when it separates better;
- dry-run recalibration writes nothing (no capture, no run row);
- needs-edit classification is evidence-based: photo only with a
  captured photo reason, non-photo only with a captured non-photo
  reason, otherwise unknown_rejected (never guessed);
- tracked pending submission with a lost match reconciles to its
  terminal outcome from current panel status;
- reason_completeness counts exact text vs explicit unknown.
"""
import json
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import photo_feedback as pf

NOW = "2026-12-28T07:30:00+00:00"
COMP = {k: 0.5 for k in pf.COMPONENT_KEYS}


def fixture():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, panel_status TEXT,
      rejection_reason TEXT, rejection_reason_enum TEXT,
      deleted_at TEXT);
    CREATE TABLE matches(dkp TEXT PRIMARY KEY, basalam_pid INTEGER,
      deleted_at TEXT);
    CREATE TABLE rejection_reasons(dkp TEXT, category TEXT,
      raw_text TEXT, observed_at TEXT);
    CREATE TABLE basalam_product_main_photo(pid INTEGER PRIMARY KEY,
      photo_id INTEGER, score REAL);
    CREATE TABLE basalam_photo_scores(photo_id INTEGER PRIMARY KEY,
      components_json TEXT, scorer_version TEXT, threshold REAL);
    CREATE TABLE photo_scoring_config(id INTEGER PRIMARY KEY,
      scorer_version TEXT, threshold REAL);
    INSERT INTO photo_scoring_config VALUES (1,'photo-score-v1',0.65);
    """)
    pf.ensure_schema(db)
    return db


def add_product(db, pid, dkp, status, reason=None, matched=True):
    db.execute("INSERT INTO dk_products VALUES (?,?,?,NULL,NULL)",
               (dkp, status, reason))
    if matched:
        db.execute("INSERT INTO matches VALUES (?,?,NULL)", (dkp, pid))
    db.execute("INSERT INTO basalam_product_main_photo VALUES (?,?,0.8)",
               (pid, pid * 10))
    db.execute("INSERT INTO basalam_photo_scores VALUES (?,?,"
               "'photo-score-v1',0.65)",
               (pid * 10, json.dumps(COMP)))


def test_reason_labels():
    db = fixture()
    # 1: needs-edit, no captured reason -> unknown, never non-photo
    add_product(db, 1, "DKP-1", "needs_edit")
    # 2: needs-edit with captured photo reason
    add_product(db, 2, "DKP-2", "needs_edit")
    db.execute("INSERT INTO rejection_reasons VALUES "
               "('DKP-2','photo','عکس اصلی رد شد',?)", (NOW,))
    # 3: needs-edit with captured non-photo reason
    add_product(db, 3, "DKP-3", "needs_edit")
    db.execute("INSERT INTO rejection_reasons VALUES "
               "('DKP-3','title','عنوان ناقص است',?)", (NOW,))
    # 4: synthetic stamp is not evidence -> unknown
    add_product(db, 4, "DKP-4", "needs_edit",
                reason="outcome=non_photo_rejected "
                       "source=canonical_status")
    # 5: tracked pending, match lost, now needs-edit -> reconciled
    add_product(db, 5, "DKP-5", "needs_edit", matched=False)
    db.execute("INSERT INTO photo_outcomes(pid,dkp,photo_id,score,"
               "scorer_version,threshold,outcome,source,captured_at) "
               "VALUES (5,'DKP-5',50,0.8,'photo-score-v1',0.65,"
               "'in_review_pending','batch999_submission',?)", (NOW,))
    db.commit()
    counts = pf.capture(db, NOW)
    got = dict(db.execute(
        "SELECT dkp, outcome FROM photo_outcomes "
        "WHERE outcome != 'in_review_pending'"))
    assert got == {"DKP-1": "unknown_rejected",
                   "DKP-2": "photo_rejected",
                   "DKP-3": "non_photo_rejected",
                   "DKP-4": "unknown_rejected",
                   "DKP-5": "unknown_rejected"}, got
    codes = dict(db.execute(
        "SELECT dkp, reason_codes FROM photo_outcomes "
        "WHERE outcome != 'in_review_pending'"))
    assert json.loads(codes["DKP-1"]) == ["unknown"], codes
    assert json.loads(codes["DKP-3"]) == ["title"], codes
    # unknown is never a training label
    assert all(pid not in (1, 4, 5) for pid, *_ in pf.labeled_set(db))
    # idempotent
    assert pf.capture(db, NOW) == {}, counts
    rc = pf.reason_completeness(db)
    assert rc["needs_edit"]["total"] == 5, rc
    # capture enrichment stored the 2 exact captured reasons
    assert rc["needs_edit"]["exact_reason_text"] == 2, rc
    assert rc["needs_edit"]["unknown"] == 3, rc
    assert rc["pending_without_terminal_dkps"] == 0, rc
    print("OK evidence-based reason labels + pending reconcile")


def test_calibration():
    db = fixture()
    # 120 labels: current score overlaps (AUC ~0.5, false-registrable
    # 0.5 at 0.65); one component separates cleanly, so the candidate
    # AUC is ~1 but its probabilities live on their own scale.
    # Calibrated threshold must let the candidate pass the gate.
    for i in range(120):
        y = 1 if i % 2 == 0 else 0
        comp = dict(COMP)
        for k in pf.COMPONENT_KEYS:
            comp[k] = 0.95 if y else 0.80
        db.execute(
            "INSERT INTO photo_outcomes(pid,dkp,score,"
            "components_json,scorer_version,threshold,outcome,"
            "outcome_at,source,captured_at) VALUES (?,?,?,?,?,0.65,"
            "?,?,?,?)",
            (1000 + i, f"DKP-{1000 + i}",
             0.90 if i % 4 in (0, 1) else 0.60,
             json.dumps(comp), "photo-score-v1",
             "approved" if y else "photo_rejected",
             "2026-12-27", "fixture", NOW))
    db.execute("INSERT INTO photo_recalibration_runs(run_at,"
               "labeled_count,new_labels,promoted) VALUES "
               "('2026-12-26',80,80,0)")
    db.commit()
    before = db.execute(
        "SELECT COUNT(*) FROM photo_outcomes").fetchone()[0]
    res = pf.recalibrate(db, NOW, dry_run=True)
    # dry-run writes nothing
    assert db.execute("SELECT COUNT(*) FROM photo_outcomes"
                      ).fetchone()[0] == before
    assert db.execute("SELECT COUNT(*) FROM photo_recalibration_runs"
                      ).fetchone()[0] == 1
    assert res["labeled"] == 120 and res["new_labels"] == 40, res
    assert res["candidate_auc"] > res["current_auc"] + 0.02, res
    assert res["candidate_threshold"] is not None, res
    assert res["candidate_false_reg"] <= \
        res["current_false_reg"] + 0.01, res
    assert res["promotable"] is True, res
    assert "data quality" in res["note"], res["note"]
    print("OK calibrated candidate threshold gate + dry-run purity",
          {k: res[k] for k in ("current_auc", "candidate_auc",
                               "current_false_reg",
                               "candidate_false_reg",
                               "candidate_threshold",
                               "candidate_false_reg_at_current_threshold")})


if __name__ == "__main__":
    test_reason_labels()
    test_calibration()
