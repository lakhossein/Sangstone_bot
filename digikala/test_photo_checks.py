#!/usr/bin/env python3
"""Tests for photo checks v1 (batch371 finding 2026-12-25):
duplicate / object-count / album caps and A/B score storage."""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from PIL import Image, ImageDraw  # noqa: E402
from score_basalam_photos import (  # noqa: E402
    analyze_count, declared_quantity, ensure_checks_schema,
    run_photo_checks, reselect_mains, CHECKER_VERSION)

TMP = Path("/tmp/photo_checks_test")
TMP.mkdir(exist_ok=True)


def make(name, draw):
    p = TMP / name
    im = Image.new("RGB", (600, 600), (255, 255, 255))
    draw(ImageDraw.Draw(im))
    im.save(p)
    return str(p)


def beads(n, r=26):
    def draw(d):
        cols = 6
        for i in range(n):
            x = 70 + (i % cols) * 92
            y = 90 + (i // cols) * 92
            d.ellipse([x - r, y - r, x + r, y + r], fill=(30, 60, 140))
    return draw


def test_declared():
    assert declared_quantity("مهره سایز ۸", "عددی", 1)[0] == 1
    assert declared_quantity("بست عینک 10 عددی", "عددی", 10)[0] == 10
    assert declared_quantity("پک 2عددی", "عددی", 1)[0] == 2
    assert declared_quantity("سنگ راف", "گرم", 5)[0] is None
    assert declared_quantity("گوشواره", "جفت", 1)[0] == 2


def test_count():
    single = make("single.jpg", beads(1, r=150))
    r = analyze_count(single, "مهره سایز ۱۰", "عددی", 1)
    assert r["status"] == "pass", r
    pile = make("pile.jpg", beads(30))
    r = analyze_count(pile, "مهره سایز ۶", "عددی", 1)
    assert r["status"] == "fail" and r["reason_code"] == \
        "count_mismatch", r
    six = make("six.jpg", beads(6, r=34))
    r = analyze_count(six, "بست 10 عددی", "عددی", 10)
    assert r["status"] == "fail" and r["visible_count"] == 6, r
    r = analyze_count(six, "بست 6 عددی", "عددی", 6)
    assert r["status"] == "pass", r
    r = analyze_count(pile, "سنگ راف", "گرم", 5)
    assert r["status"] == "not_applicable", r


def test_db_ab_and_duplicate():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY, title TEXT,
      unit_type TEXT, unit_quantity REAL, stock INTEGER,
      deleted_at TEXT);
    CREATE TABLE basalam_photos(id INTEGER PRIMARY KEY, pid INTEGER,
      position INTEGER, file_path TEXT, file_hash TEXT,
      deleted_at TEXT);
    CREATE TABLE basalam_photo_scores(photo_id INTEGER PRIMARY KEY,
      pid INTEGER, scorer_version TEXT, score REAL,
      score_percent REAL, acceptable INTEGER, threshold REAL,
      components_json TEXT, reasons_json TEXT, file_hash TEXT,
      width INTEGER, height INTEGER, confidence REAL, phash TEXT,
      scored_at TEXT);
    CREATE TABLE basalam_product_main_photo(pid INTEGER PRIMARY KEY,
      photo_id INTEGER, score REAL, acceptable INTEGER,
      selected_at TEXT, method TEXT);
    CREATE TABLE matches(dkp TEXT, basalam_pid INTEGER,
      deleted_at TEXT);
    CREATE TABLE enum_registry(domain TEXT, value TEXT,
      label_fa TEXT, description TEXT, sort_order INTEGER,
      active INTEGER, PRIMARY KEY(domain, value));
    CREATE TABLE enum_columns(table_name TEXT, column_name TEXT,
      domain TEXT, kind TEXT, enum_column TEXT, notes TEXT,
      PRIMARY KEY(table_name, column_name));
    """)
    pile = make("pile2.jpg", beads(30))
    single = make("single2.jpg", beads(1, r=150))
    for pid, path, fhash in [(1, pile, "hash-pile"),
                             (2, pile, "hash-pile"),
                             (3, single, "hash-single")]:
        db.execute("INSERT INTO basalam_products VALUES"
                   "(?,?,?,?,?,NULL)",
                   (pid, "مهره سایز ۶", "عددی", 1, 20))
        db.execute("INSERT INTO basalam_photos VALUES"
                   "(?, ?,1,?,?,NULL)", (pid, pid, path, fhash))
        db.execute("INSERT INTO basalam_photo_scores VALUES"
                   "(?,?,'photo-score-v1',0.97,97,1,0.65,'{}','[]',"
                   "?,600,600,0.9,?, '2026-12-25')",
                   (pid, pid, fhash, format(pid, "016x")))
    db.execute("INSERT INTO matches VALUES('DKP-1',2,NULL)")
    ensure_checks_schema(db)
    summary = run_photo_checks(db, "2026-12-25T00:00:00+00:00",
                               workers=1)
    assert summary["duplicate_photo:fail"] == 2, summary
    assert summary["object_count:fail"] == 2, summary
    a, b = db.execute("SELECT score_a, score_b FROM "
                      "basalam_photo_scores WHERE photo_id=1"
                      ).fetchone()
    assert a == 0.97 and b == 0.50, (a, b)  # A kept, B capped
    a3, b3 = db.execute("SELECT score_a, score_b FROM "
                        "basalam_photo_scores WHERE photo_id=3"
                        ).fetchone()
    assert a3 == b3 == 0.97
    dup = db.execute("SELECT duplicate_pid, duplicate_dkp FROM "
                     "basalam_photo_checks WHERE photo_id=1 AND "
                     "check_code='duplicate_photo'").fetchone()
    assert dup == (2, "DKP-1"), dup
    reselect_mains(db, "2026-12-25T00:00:00+00:00")
    row = db.execute("SELECT score, score_a, score_b, check_status "
                     "FROM basalam_product_main_photo WHERE pid=1"
                     ).fetchone()
    assert row == (0.50, 0.97, 0.50, "fail"), row


if __name__ == "__main__":
    test_declared()
    test_count()
    test_db_ab_and_duplicate()
    print("photo checks tests ok", CHECKER_VERSION)
