#!/usr/bin/env python3
"""Fixture test: legacy registration-experience backfill.

Run: python3 digikala/test_backfill_legacy_experience.py
Covers (seller order 2026-12-23):
- every live dk product gets a coverage row: scored via the certain
  match, or explicit unscored enum (no_match / no_basalam_photo);
  no pid is guessed;
- mined photo_rejected only with photo evidence in the log line;
  unread/generic rejection stays rejected_unknown; blocked-for-photo
  is photo_parked, not a rejection; list lines (>3 DKP) are skipped;
- history is preserved: photo-rejected then approved keeps both;
- idempotent rerun adds nothing;
- snapshot capture() cannot reclassify a mined photo rejection as
  non_photo_rejected;
- calibration labeled_set: one row per pid, latest label wins,
  same-date conflict excluded, duplicates collapsed.
"""
import sqlite3
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import backfill_legacy_experience as bf
import photo_feedback as pf
import registration_log as rl

NOW = "2026-12-23T00:00:00+00:00"


def fixture(repo: Path):
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE enum_registry(domain TEXT, value TEXT,
      label_fa TEXT, description TEXT, sort_order INTEGER,
      active INTEGER, PRIMARY KEY(domain,value));
    CREATE TABLE enum_columns(table_name TEXT, column_name TEXT,
      domain TEXT, kind TEXT, enum_column TEXT, notes TEXT,
      PRIMARY KEY(table_name,column_name));
    INSERT INTO enum_registry VALUES
      ('photo_outcome','approved','x',NULL,0,1),
      ('photo_outcome','photo_rejected','x',NULL,0,1),
      ('photo_outcome','non_photo_rejected','x',NULL,0,1),
      ('photo_outcome','in_review_pending','x',NULL,0,1),
      ('photo_outcome','photo_parked','x',NULL,0,1),
      ('photo_outcome','deleted_unknown','x',NULL,0,1);
    CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, title_fa TEXT,
      panel_status TEXT, deleted_at TEXT,
      rejection_reason TEXT);
    CREATE TABLE matches(dkp TEXT PRIMARY KEY, basalam_pid INTEGER,
      deleted_at TEXT);
    CREATE TABLE basalam_product_main_photo(pid INTEGER PRIMARY KEY,
      photo_id INTEGER, score REAL);
    CREATE TABLE basalam_photo_scores(photo_id INTEGER, pid INTEGER,
      components_json TEXT,
      scorer_version TEXT, threshold REAL);
    CREATE TABLE photo_scoring_config(id INTEGER PRIMARY KEY,
      scorer_version TEXT, threshold REAL);
    INSERT INTO photo_scoring_config VALUES (1,'photo-score-v1',0.65);
    CREATE TABLE dk_status_history(dkp TEXT, old_status TEXT,
      new_status TEXT, changed_at TEXT);
    CREATE TABLE rejection_reasons(dkp TEXT, category TEXT,
      raw_text TEXT, observed_at TEXT);
    CREATE TABLE actions(action_id INTEGER PRIMARY KEY,
      action_type TEXT, created_at TEXT, summary TEXT);
    CREATE TABLE action_products(action_id INTEGER, dkp TEXT);
    CREATE TABLE duplicate_cases(claimant_dkp TEXT, holder_dkp TEXT,
      status TEXT, ticket_code TEXT, evidence TEXT, recorded_at TEXT);
    CREATE TABLE basalam_registration_park_tags(pid INTEGER,
      reason_category TEXT, reason_code TEXT, detail_fa TEXT,
      tagged_at TEXT);
    """)
    pf.ensure_schema(db)
    # DKP-1000001 matched+scored, approved now, photo-rejected before.
    # DKP-1000002 matched, Basalam product has no photo.
    # DKP-1000003 unmatched.
    # DKP-1000004 matched+scored, needs_edit, generic rejection only.
    for dkp, status in [("DKP-1000001", "approved"), ("DKP-1000002", "deleted"),
                        ("DKP-1000003", "needs_edit"),
                        ("DKP-1000004", "needs_edit")]:
        db.execute("INSERT INTO dk_products VALUES (?,?,?,NULL,NULL)",
                   (dkp, "t", status))
    for dkp, pid in [("DKP-1000001", 11), ("DKP-1000002", 22), ("DKP-1000004", 44)]:
        db.execute("INSERT INTO matches VALUES (?,?,NULL)", (dkp, pid))
    for pid, photo, score in [(11, 110, 0.9), (44, 440, 0.7)]:
        db.execute("INSERT INTO basalam_product_main_photo "
                   "VALUES (?,?,?)", (pid, photo, score))
        db.execute("INSERT INTO basalam_photo_scores VALUES "
                   "(?,?,?,?,?)", (photo, pid, "{}",
                    "photo-score-v1", 0.65))
    db.execute("INSERT INTO dk_status_history VALUES "
               "('DKP-1000001','in_review','needs_edit','2026-12-10')")
    db.execute("INSERT INTO dk_status_history VALUES "
               "('DKP-1000001','in_review','approved','2026-12-15')")
    db.execute("INSERT INTO rejection_reasons VALUES "
               "('DKP-1000004','other','کالا تایید نشده. آن را ویرایش کنید',"
               "'2026-12-11')")
    (repo / "accounts").mkdir(parents=True)
    (repo / "accounts/report-2026-12-12.md").write_text(
        "- DKP-1000001 نیاز به ویرایش برگشت؛ دلیل تازه سایه و لکهٔ "
        "عکس اصلی بود.\n"
        "- DKP-1000004 مسدود: تنها عکس بریده است؛ عکس کامل لازم است.\n"
        "- فهرست DKP-1000001 و DKP-1000002 و DKP-1000003 و DKP-1000004 نیاز به ویرایش "
        "عکس اصلی دارند.\n", encoding="utf-8")
    db.commit()
    return db


def main():
    # classifier guards
    assert bf.classify_reason("چیدمان عکس اصلی نادرست بود") == "photo"
    assert bf.classify_reason("عنوان فارسی ناقص بود") == "non_photo"
    assert bf.classify_reason("کالا تایید نشده") == "unknown"
    assert bf.classify_reason(
        "مرحلهٔ عکس علامت داشت ولی دلیل عکس دیده نشد") == "unknown"
    assert bf.classify_line(
        "DKP-9 مسدود: عکس بریده، عکس کامل لازم") == "photo_parked"

    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        db = fixture(repo)
        res = bf.run(db, repo, NOW)
        cov = dict(db.execute(
            "SELECT dkp, score_status FROM dk_registration_coverage"))
        assert cov == {"DKP-1000001": "scored",
                       "DKP-1000002": "unscored_no_basalam_photo",
                       "DKP-1000003": "unscored_no_match",
                       "DKP-1000004": "scored"}, cov
        assert db.execute(
            "SELECT pid FROM dk_registration_coverage "
            "WHERE dkp='DKP-1000003'").fetchone()[0] is None
        events1 = {r[0] for r in db.execute(
            "SELECT event_type FROM dk_registration_experience "
            "WHERE dkp='DKP-1000001'")}
        assert {"photo_rejected", "approved", "score_recorded"} \
            <= events1, events1
        events4 = {r[0] for r in db.execute(
            "SELECT event_type FROM dk_registration_experience "
            "WHERE dkp='DKP-1000004'")}
        assert "photo_parked" in events4, events4
        assert "photo_rejected" not in events4, events4
        assert "rejected_unknown" in events4, events4
        # mined label mirrored to photo_outcomes with provenance
        assert db.execute(
            "SELECT COUNT(*) FROM photo_outcomes WHERE dkp='DKP-1000001' "
            "AND outcome='photo_rejected' AND source LIKE "
            "'legacy-report:%'").fetchone()[0] == 1
        # deleted matched product got explicit deleted_unknown
        assert db.execute(
            "SELECT COUNT(*) FROM photo_outcomes WHERE dkp='DKP-1000002' "
            "AND outcome='deleted_unknown'").fetchone()[0] == 1
        # idempotent
        n_exp = db.execute(
            "SELECT COUNT(*) FROM dk_registration_experience"
        ).fetchone()[0]
        n_out = db.execute(
            "SELECT COUNT(*) FROM photo_outcomes").fetchone()[0]
        bf.run(db, repo, NOW)
        assert db.execute(
            "SELECT COUNT(*) FROM dk_registration_experience"
        ).fetchone()[0] == n_exp
        assert db.execute(
            "SELECT COUNT(*) FROM photo_outcomes").fetchone()[0] \
            == n_out
        # capture cannot contradict mined photo evidence:
        # DKP-1000001 flips to needs_edit in a later snapshot
        db.execute("UPDATE dk_products SET panel_status='needs_edit' "
                   "WHERE dkp='DKP-1000001'")
        db.commit()
        pf.capture(db, NOW)
        assert not db.execute(
            "SELECT 1 FROM photo_outcomes WHERE dkp='DKP-1000001' "
            "AND outcome='non_photo_rejected'").fetchone()
        # labeled_set: latest wins, duplicates collapsed, conflict out
        db.execute("INSERT INTO photo_outcomes(pid,dkp,score,outcome,"
                   "outcome_at,source,captured_at) VALUES "
                   "(11,'DKP-1000001',0.9,'approved','2026-12-24',"
                   "'canonical_status',?)", (NOW,))
        db.execute("INSERT INTO photo_outcomes(pid,dkp,score,outcome,"
                   "outcome_at,source,captured_at) VALUES "
                   "(44,'DKP-1000004',0.7,'approved','2026-12-12','a',?)",
                   (NOW,))
        db.execute("INSERT INTO photo_outcomes(pid,dkp,score,outcome,"
                   "outcome_at,source,captured_at) VALUES "
                   "(44,'DKP-1000004',0.7,'photo_rejected','2026-12-12',"
                   "'b',?)", (NOW,))
        db.commit()
        labels = {pid: label for pid, _s, _c, label
                  in pf.labeled_set(db)}
        assert labels.get(11) == 1, labels
        assert 44 not in labels, labels
    # --- forward clean log (seller 2026-12-23 02:27) ---
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp)
        db = fixture(repo)
        bf.run(db, repo, NOW)
        out = rl.backfill_reason_rows(db, NOW)
        assert out["reason_rows_added"], out
        # multi-reason preserved, verbatim kept
        eid = rl.log_event(
            db, dkp="DKP-1000004", event_type="non_photo_rejected",
            actor="muse-main", batch_no=302,
            status_before="in_review", status_after="needs_edit",
            reason_text="عنوان ناقص است و دسته‌بندی رد شده؛ "
                        "سایهٔ عکس اصلی هم ایراد دارد",
            source="registration-log:test", event_at="2026-12-23",
            now=NOW)
        assert eid
        reasons = {r[0] for r in db.execute(
            "SELECT reason_enum FROM dk_registration_event_reasons "
            "WHERE event_id=?", (eid,))}
        # 2026-12-28 taxonomy: title split to title_format,
        # generic photo_main suppressed by specific photo_shadow
        assert {"title_format", "category",
                "photo_shadow"} <= reasons, reasons
        row = db.execute(
            "SELECT batch_no, actor, status_before, status_after, "
            "score FROM dk_registration_experience WHERE id=?",
            (eid,)).fetchone()
        assert row[:4] == (302, "muse-main", "in_review",
                           "needs_edit") and row[4] == 0.7, row
        # idempotent
        assert rl.log_event(
            db, dkp="DKP-1000004", event_type="non_photo_rejected",
            actor="muse-main", batch_no=302,
            reason_text="عنوان ناقص است و دسته‌بندی رد شده؛ "
                        "سایهٔ عکس اصلی هم ایراد دارد",
            source="registration-log:test", event_at="2026-12-23",
            now=NOW) is None
        # enum enforcement
        try:
            rl.log_event(db, dkp="DKP-1000004",
                         event_type="blocked", reasons=["bogus"],
                         source="registration-log:test", now=NOW)
            raise AssertionError("bogus reason accepted")
        except ValueError:
            pass
        try:
            db.execute(
                "INSERT INTO dk_registration_event_reasons"
                "(event_id,dkp,reason_enum,source,created_at) "
                "VALUES (?,?,'bogus','x',?)",
                (eid, "DKP-1000004", NOW))
            raise AssertionError("enum trigger missing")
        except Exception as e:
            assert "enum violation" in str(e), e
        db.rollback()
        # capture writes a clean event; unknown reason surfaces
        db.execute("UPDATE dk_products SET panel_status='needs_edit' "
                   "WHERE dkp='DKP-1000001'")
        db.commit()
        pf.capture(db, "2026-12-24T00:00:00+00:00")
        ev = db.execute(
            "SELECT id, event_type, actor FROM "
            "dk_registration_experience WHERE dkp='DKP-1000001' "
            "AND source='canonical:photo_feedback_capture'"
        ).fetchone()
        assert ev and ev[1] == "photo_rejected", ev
        # analysis views work, one event counted once per reason
        assert db.execute(
            "SELECT COUNT(*) FROM "
            "v_registration_rejections_by_reason").fetchone()[0] > 0
        assert db.execute(
            "SELECT COUNT(*) FROM v_registration_score_by_outcome"
        ).fetchone()[0] > 0
        assert db.execute(
            "SELECT events FROM "
            "v_registration_events_by_batch_actor "
            "WHERE batch_no=302 AND actor='muse-main'"
        ).fetchone()[0] == 1
        # forward enrichment: log event fills canonical field
        assert db.execute(
            "SELECT rejection_reason FROM dk_products "
            "WHERE dkp='DKP-1000004'").fetchone()[0].startswith(
                "عنوان ناقص")
    print("OK legacy experience backfill fixture")


if __name__ == "__main__":
    main()
