#!/usr/bin/env python3
"""Fixture test: deleted_unknown feedback class + moderation park.

Run: python3 digikala/test_photo_feedback_deleted.py
Covers (2026-12-22 batch-276 GN20627/GN20631 gap):
- tracked submission (in_review_pending) flipping to deleted is
  captured once as deleted_unknown, never photo_rejected, and is
  excluded from labeled_set training;
- untracked historical deletion (no pending row) is NOT labeled;
- capture is idempotent;
- moderation_deleted park tag is not auto-cleared by the daily
  clear_stale_park_tags (active match / new photo), while a normal
  needs_new_photo park still clears on a new photo.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import photo_feedback as pf
import score_basalam_photos as sbp

NOW = "2026-12-22T06:30:00+00:00"


def fixture():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY, title TEXT,
      url TEXT, stock INTEGER, price_toman INTEGER,
      original_price_toman INTEGER, deleted_at TEXT);
    CREATE TABLE basalam_photos(id INTEGER PRIMARY KEY, pid INTEGER,
      url TEXT, file_hash TEXT);
    CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, panel_status TEXT,
      moderation_status TEXT, rejection_reason TEXT);
    CREATE TABLE matches(dkp TEXT PRIMARY KEY, basalam_pid INTEGER,
      deleted_at TEXT);
    CREATE TABLE rejection_reasons(dkp TEXT, category TEXT);
    CREATE TABLE dk_status_history(id INTEGER PRIMARY KEY, dkp TEXT,
      old_status TEXT, new_status TEXT, changed_at TEXT, source TEXT);
    CREATE TABLE photo_scoring_config(id INTEGER PRIMARY KEY,
      scorer_version TEXT, threshold REAL);
    INSERT INTO photo_scoring_config VALUES (1,'photo-score-v1',0.65);
    """)
    sbp.ensure_schema(db)
    pf.ensure_schema(db)
    # pid 1: tracked submission, deleted by moderation, no reason.
    # pid 2: historical deletion, no pending row (duplicate loser).
    # pid 3: still in review.
    for pid, dkp, status in [(1, "DKP-1", "deleted"),
                             (2, "DKP-2", "deleted"),
                             (3, "DKP-3", "in_review")]:
        db.execute("INSERT INTO basalam_products VALUES "
                   "(?,?,?,?,?,?,NULL)",
                   (pid, f"title {pid}", f"https://basalam.com/p/{pid}",
                    50, 1000, 1000))
        db.execute("INSERT INTO basalam_photos(id,pid,url,file_hash) "
                   "VALUES (?,?,?,?)",
                   (pid * 10, pid, f"https://img/{pid}", f"hash{pid}"))
        db.execute("INSERT INTO dk_products VALUES (?,?,?,NULL)",
                   (dkp, status, "removed" if status == "deleted"
                    else "waiting_for_confirm"))
        db.execute("INSERT INTO matches VALUES (?,?,NULL)", (dkp, pid))
        db.execute("INSERT INTO basalam_product_main_photo"
                   "(pid,photo_id,score,acceptable,selected_at,method) "
                   "VALUES (?,?,0.96,1,?,'best_score')",
                   (pid, pid * 10, NOW))
        db.execute("INSERT INTO basalam_photo_scores"
                   "(photo_id,pid,score,score_percent,acceptable,"
                   "components_json,reasons_json,scorer_version,"
                   "threshold,scored_at)"
                   " VALUES (?,?,0.96,96,1,'{}','[]',"
                   "'photo-score-v1',0.65,?)",
                   (pid * 10, pid, NOW))
    db.execute("INSERT INTO photo_outcomes(pid,dkp,photo_id,score,"
               "scorer_version,threshold,outcome,source,captured_at) "
               "VALUES (1,'DKP-1',10,0.96,'photo-score-v1',0.65,"
               "'in_review_pending','registration_batch276',?)", (NOW,))
    db.execute("INSERT INTO dk_status_history VALUES "
               "(1,'DKP-1','in_review','deleted',"
               "'2026-12-22T05:50:52+00:00','seller-api')")
    db.commit()
    return db


def main():
    db = fixture()
    counts = pf.capture(db, NOW)
    assert counts.get("deleted_unknown") == 1, counts
    rows = list(db.execute(
        "SELECT pid,dkp,outcome,reason_codes,outcome_at "
        "FROM photo_outcomes WHERE outcome='deleted_unknown'"))
    assert rows == [(1, "DKP-1", "deleted_unknown",
                     '["moderation_removed_no_reason"]',
                     "2026-12-22T05:50:52+00:00")], rows
    # untracked historical deletion unlabeled; no photo_rejected
    assert not db.execute(
        "SELECT 1 FROM photo_outcomes WHERE pid=2").fetchone()
    assert not db.execute(
        "SELECT 1 FROM photo_outcomes "
        "WHERE outcome='photo_rejected'").fetchone()
    # excluded from training labels
    assert all(pid != 1 for pid, *_ in pf.labeled_set(db))
    # idempotent
    assert pf.capture(db, NOW).get("deleted_unknown", 0) == 0

    # Park both a moderation_deleted and a needs_new_photo product;
    # daily clear must keep the former, clear the latter on new photo.
    sbp.park_products(db, [
        {"pid": 1, "reason_category": "moderation_deleted",
         "reason_code": "moderation_deleted_pending_reason",
         "detail_fa": "حذف ممیزی، علت نامعلوم",
         "needed_fa": "دلیل حذف از پنل گرفته شود"},
        {"pid": 3, "reason_category": "needs_new_photo",
         "reason_code": "single_bead_no_single_photo",
         "detail_fa": "عکس تازه لازم", "needed_fa": "عکس تک‌مهره"},
    ], NOW, "test")
    db.execute("INSERT INTO basalam_photos(id,pid,url,file_hash) "
               "VALUES (31,3,'https://img/3b','hash3b')")
    db.commit()
    res = sbp.clear_stale_park_tags(db, NOW)
    active = {r[0] for r in db.execute(
        "SELECT pid FROM basalam_registration_park_tags "
        "WHERE active=1")}
    assert active == {1}, (active, res)
    print("OK deleted_unknown capture + moderation park fixture")


if __name__ == "__main__":
    main()
