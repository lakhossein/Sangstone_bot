#!/usr/bin/env python3
"""Fix-previous score+reason queue tests (seller 2026-12-28).

In-memory fixture mirroring the canonical columns fix_queue reads:
tier assignment (only-non-photo / single / pipeline-only / hard /
mixed hard+field), ordering (tier, score_b desc, unmatched/no-score
last flagged), exclusions, taxonomy-set partition, SQL view parity,
and the CLI JSON shape. No live DB is touched.
"""
import contextlib
import io
import json
import sqlite3
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import fix_queue as fq
from registration_log import REASON_TAXONOMY

SCHEMA = """
CREATE TABLE dk_products(dkp TEXT PRIMARY KEY,
  panel_status_enum TEXT, deleted_at TEXT);
CREATE TABLE dk_registration_event_reasons(id INTEGER PRIMARY KEY,
  event_id INTEGER, dkp TEXT, reason_enum TEXT, source TEXT,
  deleted_at TEXT);
CREATE TABLE matches(dkp TEXT, basalam_pid INTEGER, deleted_at TEXT);
CREATE TABLE basalam_product_main_photo(pid INTEGER,
  score_a REAL, score_b REAL);
CREATE TABLE basalam_products(pid INTEGER, stock INTEGER,
  deleted_at TEXT);
"""


def make_db():
    db = sqlite3.connect(":memory:")
    db.executescript(SCHEMA)
    return db


def add(db, dkp, reasons, status="needs_edit", pid=None,
        score_a=None, score_b=None, stock=None,
        source=fq.REASON_SOURCE, deleted_reason=False):
    db.execute("INSERT INTO dk_products VALUES (?,?,NULL)",
               (dkp, status))
    for i, code in enumerate(reasons):
        db.execute(
            "INSERT INTO dk_registration_event_reasons"
            "(event_id,dkp,reason_enum,source,deleted_at)"
            " VALUES (?,?,?,?,?)",
            (1, dkp, code, source,
             "2026-12-28" if deleted_reason and i == 0 else None))
    if pid is not None:
        db.execute("INSERT INTO matches VALUES (?,?,NULL)", (dkp, pid))
        if score_a is not None or score_b is not None:
            db.execute(
                "INSERT INTO basalam_product_main_photo VALUES (?,?,?)",
                (pid, score_a, score_b))
        if stock is not None:
            db.execute("INSERT INTO basalam_products VALUES (?,?,NULL)",
                       (pid, stock))
    db.commit()


def test_taxonomy_partition():
    assert not (fq.HARD_NEW_PHOTO & fq.PIPELINE_FIELD)
    assert fq.HARD_NEW_PHOTO <= set(REASON_TAXONOMY)
    assert fq.PIPELINE_FIELD <= set(REASON_TAXONOMY)
    # every taxonomy code is classified or consciously in REST_CODES;
    # a new code must be placed in fix_queue, not silently tiered
    assert fq.REST_CODES == {
        "prohibited_approved_price", "license_permit",
        "moderation_policy", "moderation_deleted",
        "duplicate", "other", "unknown"}, fq.REST_CODES
    non_photo = {c for c, (g, *_r) in REASON_TAXONOMY.items()
                 if g == "non_photo"}
    assert non_photo <= fq.PIPELINE_FIELD
    print("taxonomy partition ok")


def test_tiers():
    cases = [
        # only-non-photo (multi) -> 1
        (["title_format", "package_dimensions"], 1),
        (["other"], 1),
        (["title_format", "other"], 1),
        # single photo reason (pipeline-fixable) -> 1
        (["photo_background"], 1),
        (["photo_reference_link"], 1),
        # pipeline/field-only multi -> 2 (reference link rides along)
        (["photo_background", "photo_occupancy", "title_format",
          "photo_reference_link"], 2),
        (["photo_shadow", "photo_halo_edge", "photo_crop_frame",
          "authenticity_non_original"], 2),
        # hard reason -> 3, even single (needs a new photo)
        (["photo_quality"], 3),
        (["photo_hand_model", "photo_background"], 3),
        # mixed hard + field -> 3
        (["photo_lighting_color", "title_format",
          "package_dimensions"], 3),
        (["photo_unit_count", "photo_album_count"], 3),
        # unread / manual mixes park in 3
        (["unknown"], 3),
        (["photo_background", "moderation_policy"], 3),
        (["photo_background", "other"], 3),
    ]
    for reasons, expected in cases:
        tier, tier_reason = fq.classify_tier(reasons)
        assert tier == expected, (reasons, tier, tier_reason)
    print("tiers ok")


def fixture_queue():
    db = make_db()
    # tier 1: only-non-photo, high score
    add(db, "DKP-1", ["title_format", "category"], pid=101,
        score_a=0.9, score_b=0.80, stock=9)
    # tier 1: single photo reason, lower score
    add(db, "DKP-2", ["photo_background"], pid=102,
        score_a=0.7, score_b=0.60, stock=9)
    # tier 1: single reason, unmatched -> last in tier, flagged
    add(db, "DKP-3", ["photo_crop_frame"])
    # tier 1: single reason, matched but no score -> before
    # unmatched only by dkp tiebreak, flagged no_score
    add(db, "DKP-4", ["photo_shadow"], pid=104, stock=3)
    # tier 2: pipeline-only multi, highest score overall but tier 2
    add(db, "DKP-5", ["photo_background", "photo_occupancy",
                      "photo_reference_link", "title_format"],
        pid=105, score_a=0.95, score_b=0.99, stock=20,
        status="needs_reedit")
    # tier 2: pipeline-only, lower score
    add(db, "DKP-6", ["photo_halo_edge", "photo_shadow"], pid=106,
        score_a=0.5, score_b=0.40, stock=20)
    # tier 3: hard, high score must not jump the queue
    add(db, "DKP-7", ["photo_quality", "title_format"], pid=107,
        score_a=0.99, score_b=0.98, stock=20)
    # tier 3: mixed hard + field, unmatched
    add(db, "DKP-8", ["photo_hand_model", "package_dimensions"])
    # excluded: approved, wrong source, soft-deleted reason only
    add(db, "DKP-9", ["photo_background"], status="approved")
    add(db, "DKP-10", ["photo_background"], source="canonical:other")
    add(db, "DKP-11", ["photo_background"], deleted_reason=True)
    return db


def test_queue_ordering_and_flags():
    db = fixture_queue()
    queue = fq.build_fix_queue(db)
    assert [e["dkp"] for e in queue] == [
        "DKP-1", "DKP-2", "DKP-3", "DKP-4",   # tier 1, score desc,
                                              # no-score last
        "DKP-5", "DKP-6",                     # tier 2
        "DKP-7", "DKP-8",                     # tier 3
    ], queue
    by_dkp = {e["dkp"]: e for e in queue}
    assert by_dkp["DKP-1"]["tier"] == 1
    assert by_dkp["DKP-1"]["tier_reason"] == "only_non_photo"
    assert by_dkp["DKP-2"]["tier_reason"] == \
        "single_reason:photo_background"
    assert by_dkp["DKP-3"]["flags"] == ["unmatched"]
    assert by_dkp["DKP-3"]["pid"] is None
    assert by_dkp["DKP-4"]["flags"] == ["no_score"]
    assert by_dkp["DKP-4"]["stock"] == 3
    assert by_dkp["DKP-5"]["tier"] == 2
    assert by_dkp["DKP-5"]["reasons"] == sorted(
        by_dkp["DKP-5"]["reasons"])
    assert by_dkp["DKP-7"]["tier"] == 3
    assert by_dkp["DKP-7"]["tier_reason"] == \
        "hard_new_photo:photo_quality"
    assert fq.tier_counts(queue) == {1: 4, 2: 2, 3: 2}
    print("queue ordering/flags ok")
    return db, queue


def test_view_sql_parity(db, queue):
    # applied only to the in-memory fixture, never to canonical here
    db.execute(fq.QUEUE_VIEW_SQL)
    rows = db.execute(
        "SELECT dkp, pid, score_b, stock, tier, flags"
        " FROM v_fix_previous_queue ORDER BY queue_rank").fetchall()
    assert [r[0] for r in rows] == [e["dkp"] for e in queue], rows
    for row, entry in zip(rows, queue):
        assert row[1] == entry["pid"], (row, entry)
        assert row[2] == entry["score_b"], (row, entry)
        assert row[3] == entry["stock"], (row, entry)
        assert row[4] == entry["tier"], (row, entry)
        assert row[5] == ",".join(entry["flags"]), (row, entry)
    print("view SQL parity ok")


def test_cli_json():
    db = fixture_queue()
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "canonical.db")
        file_db = sqlite3.connect(path)
        db.backup(file_db)
        file_db.close()
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = fq.main(["--db", path, "--limit", "2", "--json"])
        assert rc == 0
        payload = json.loads(out.getvalue())
    assert payload["total"] == 8, payload
    assert payload["counts"] == {"1": 4, "2": 2, "3": 2}, payload
    assert [e["dkp"] for e in payload["top"]] == ["DKP-1", "DKP-2"]
    print("cli json ok")


if __name__ == "__main__":
    test_taxonomy_partition()
    test_tiers()
    _db, _queue = test_queue_ordering_and_flags()
    test_view_sql_parity(_db, _queue)
    test_cli_json()
    print("ALL PASS")
