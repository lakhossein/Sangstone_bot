#!/usr/bin/env python3
"""Divergence check: repo export vs canonical.db (seller 2026-12-22:
«به‌روزترین داده‌ها در دیتابیس باید ذخیره شده باشه. نباید اختلافی بین
دو اکانت باشه از این بابت.»).

canonical.db (muse-main) is the baseline; digikala/canonical.sql.gz is its
deterministic export and carries a `-- freshness ...` stamp derived
from DB content. This check fails (exit 1) when the export lags
canonical on substantive data, so a stale export is caught before
another account builds work on it.

Usage:
  check_data_freshness.py            stamp-level (fast): stamp in
                                     canonical.sql.gz vs canonical.db
  check_data_freshness.py --full     also imports canonical.sql.gz and
                                     compares key tables content-level
                                     (fetched_at/updated_at churn ignored)
  check_data_freshness.py --stamp    print the stamp only (other
                                     accounts: compare with your local
                                     DB; newer stamp = pull + rebuild
                                     from canonical.sql.gz (gunzip) before working)
"""
from __future__ import annotations
import argparse, gzip, hashlib, re, sqlite3, sys, tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_DB = Path.home() / "workspace/sangstonebot/data/canonical.db"
EXPORT = HERE / "canonical.sql.gz"
if not EXPORT.exists():
    EXPORT = HERE / "canonical.sql"  # legacy fallback


def export_text() -> str:
    if EXPORT.suffix == ".gz":
        return gzip.decompress(EXPORT.read_bytes()).decode("utf-8")
    return EXPORT.read_text(encoding="utf-8")
CHURN = {"fetched_at", "updated_at"}
# Columns export_canonical.py redacts for the public repo (identity).
REDACTED = {"manual_matches": {"matched_by"},
            "duplicate_cases": {"recorded_by"}, "actions": {"actor"}}
FULL_TABLES = ["matches", "duplicate_cases", "dk_products", "dk_variants",
               "basalam_products", "manual_matches"]


def read_stamp(path: Path) -> dict:
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="utf-8") as f:
        for _ in range(5):
            line = f.readline()
            if line.startswith("-- freshness "):
                return dict(re.findall(r"(\w+)=(\S+)", line))
    return {}


def db_facts(db: sqlite3.Connection) -> dict:
    meta = dict(db.execute("SELECT key,value FROM meta_kv"))
    pairs = db.execute("SELECT dkp,basalam_pid FROM matches "
                       "WHERE deleted_at IS NULL ORDER BY dkp").fetchall()
    return {
        "panel_scan_last_complete": meta.get(
            "panel_scan_last_complete", "?").replace(" ", ";"),
        "matches": str(len(pairs)),
        "matches_sha256": hashlib.sha256(
            "\n".join(f"{d}|{p}" for d, p in pairs).encode()).hexdigest(),
        "dk_products": str(db.execute(
            "SELECT COUNT(*) FROM dk_products").fetchone()[0]),
        "duplicate_cases": str(db.execute(
            "SELECT COUNT(*) FROM duplicate_cases").fetchone()[0]),
    }


def full_compare(can: sqlite3.Connection) -> list[str]:
    problems = []
    with tempfile.NamedTemporaryFile(suffix=".db", delete=True) as tmp:
        repo = sqlite3.connect(tmp.name)
        repo.executescript(export_text())
        for t in FULL_TABLES:
            cols = [r[1] for r in can.execute(f"PRAGMA table_info({t})")
                    if r[1] not in CHURN and r[1] not in REDACTED.get(t, set())]
            sel = ",".join(f'"{c}"' for c in cols)
            a = sorted(map(repr, repo.execute(f"SELECT {sel} FROM {t}")))
            b = sorted(map(repr, can.execute(f"SELECT {sel} FROM {t}")))
            if a != b:
                problems.append(
                    f"{t}: repo {len(a)} rows vs canonical {len(b)} rows, "
                    f"{len(set(a) - set(b))} repo-only / "
                    f"{len(set(b) - set(a))} canonical-only substantive rows")
        repo.close()
    return problems


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(DEFAULT_DB))
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--stamp", action="store_true")
    a = ap.parse_args()
    stamp = read_stamp(EXPORT)
    if a.stamp:
        print(" ".join(f"{k}={v}" for k, v in stamp.items()) or "NO STAMP")
        return 0 if stamp else 1
    if not stamp:
        print("DIVERGED: canonical.sql.gz has no freshness stamp; "
              "regenerate with digikala/export_canonical.py")
        return 1
    if not Path(a.db).exists():
        print(f"canonical.db not found at {a.db}; stamp only: {stamp}")
        return 0
    can = sqlite3.connect(f"file:{a.db}?mode=ro", uri=True)
    facts = db_facts(can)
    problems = [f"{k}: export stamp {stamp.get(k)!r} != canonical {v!r}"
                for k, v in facts.items() if stamp.get(k) != v]
    if a.full:
        problems += full_compare(can)
    if problems:
        print("DIVERGED: repo export lags canonical.db (baseline):")
        for p in problems:
            print(" -", p)
        print("Fix: python3 digikala/export_canonical.py && "
              "python3 digikala/build_products_sql.py, verify, commit, push.")
        return 1
    print(f"OK: export stamp == canonical.db "
          f"(matches={facts['matches']}, "
          f"panel_scan_last_complete={facts['panel_scan_last_complete']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
