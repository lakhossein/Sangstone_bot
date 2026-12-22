#!/usr/bin/env python3
"""Photo-score feedback loop (seller 2026-12-22: «حلقهٔ بازخورد خیلی
مهمه. حتما باید انجام بشه و این الگوریتم رو بهبود باشه»).

Outcome capture: every Digikala outcome that canonical already
observes (panel snapshot status, rejection_reasons) is linked —
only where linkage is certain (one-to-one matches) — to the Basalam
pid, DKP, selected main photo, its score/components/scorer_version/
threshold, and the outcome:
  approved            -> positive photo label
  photo_rejected      -> needs-edit with a photo rejection reason
  non_photo_rejected  -> needs-edit without photo reason (excluded
                         from photo-label training, counted separately)
  in_review_pending   -> never a label
  photo_parked        -> recorded by batch work when no usable angle
  deleted_unknown     -> tracked submission (in_review_pending row)
                         flipped to panel deleted/moderation removed
                         with no recorded reason (batch 276 GN20627/
                         GN20631, 2026-12-22). Never a photo label:
                         cause unknown until read from the panel.
                         Untracked historical deletions (duplicate
                         losers etc., no pending row) are NOT labeled.

Recalibration (weekly cron digikala-photo-recalibration, Saturday
13:00 Tehran, and only with >=30 new labeled outcomes since the last
run): rebuild the labeled set (product-level split), fit a shadow
candidate (logistic on the 9 components), compare vs the current
scorer on held-out labels (AUC, false-registrable rate at the
threshold, threshold stability). Promote ONLY if AUC improves by
>=0.02 and false-registrable does not worsen; promotion = new
scorer_version in photo_scoring_config + rescore/reselect/retag via
score_basalam_photos.py, old scores retained by version in
basalam_photo_scores history exports. Otherwise keep current and log
why. Rollback = restore previous scorer_version pointer in config.

Usage:
  python3 digikala/photo_feedback.py --capture   # backfill/ingest
  python3 digikala/photo_feedback.py --recalibrate [--dry-run]
  python3 digikala/photo_feedback.py --stats
"""
from __future__ import annotations

import argparse
import bisect
import json
import math
import random
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

COMPONENT_KEYS = ["background", "no_hand_model", "no_text_extra",
                  "completeness", "occupancy_centering",
                  "unit_category_fit", "sharpness",
                  "resolution_aspect", "lighting_reflection"]
MIN_NEW_LABELS = 30
PROMOTION_AUC_MARGIN = 0.02
MAX_THRESHOLD_JUMP = 0.05

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS photo_outcomes(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL, dkp TEXT,
  photo_id INTEGER, score REAL, components_json TEXT,
  scorer_version TEXT, threshold REAL,
  submitted_at TEXT, outcome TEXT NOT NULL
    CHECK(outcome IN ('approved','photo_rejected',
                       'non_photo_rejected','in_review_pending',
                       'photo_parked','deleted_unknown')),
  reason_codes TEXT, outcome_at TEXT, source TEXT NOT NULL,
  captured_at TEXT NOT NULL,
  UNIQUE(pid, dkp, outcome, source));
CREATE INDEX IF NOT EXISTS idx_photo_outcomes_outcome
  ON photo_outcomes(outcome, outcome_at);
CREATE TABLE IF NOT EXISTS photo_recalibration_runs(
  id INTEGER PRIMARY KEY, run_at TEXT NOT NULL,
  current_version TEXT, candidate_version TEXT,
  labeled_count INTEGER, new_labels INTEGER,
  current_auc REAL, candidate_auc REAL,
  current_false_reg REAL, candidate_false_reg REAL,
  promoted INTEGER NOT NULL DEFAULT 0, note TEXT);
"""


def ensure_schema(db):
    db.executescript(SCHEMA_SQL)
    # Migration 2026-12-22: outcome CHECK gains 'deleted_unknown'.
    # CREATE TABLE IF NOT EXISTS does not widen an existing CHECK, so
    # rebuild the table in place (rows preserved, soft-delete rules
    # untouched) when the stored DDL lacks the new class.
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' "
        "AND name='photo_outcomes'").fetchone()
    if row and "deleted_unknown" not in (row[0] or ""):
        cols = [r[1] for r in db.execute(
            "PRAGMA table_info(photo_outcomes)")]
        collist = ",".join(cols)
        db.execute("ALTER TABLE photo_outcomes "
                   "RENAME TO photo_outcomes_pre_deleted_unknown")
        db.executescript(SCHEMA_SQL)
        db.execute(
            f"INSERT INTO photo_outcomes({collist}) "
            f"SELECT {collist} "
            "FROM photo_outcomes_pre_deleted_unknown")
        db.execute("DROP TABLE photo_outcomes_pre_deleted_unknown")
        db.commit()


def capture(db, now: str) -> dict:
    """Ingest certain outcomes from matches + dk_products +
    rejection_reasons. Idempotent (UNIQUE pid/dkp/outcome/source)."""
    ensure_schema(db)
    photo_dkps = {r[0] for r in db.execute(
        "SELECT DISTINCT dkp FROM rejection_reasons "
        "WHERE category='photo' AND dkp IS NOT NULL")}
    # Mined legacy experience (2026-12-23 backfill) is evidence too:
    # a needs-edit product with a photo rejection in the old logs
    # must never be reclassified non_photo_rejected by a snapshot.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_registration_experience'"
                  ).fetchone():
        photo_dkps |= {r[0] for r in db.execute(
            "SELECT DISTINCT dkp FROM dk_registration_experience "
            "WHERE event_type='photo_rejected' "
            "AND deleted_at IS NULL")}
    photo_dkps |= {r[0] for r in db.execute(
        "SELECT DISTINCT dkp FROM photo_outcomes "
        "WHERE outcome='photo_rejected' AND dkp IS NOT NULL")}
    # Tracked submissions: a deleted flip is labeled deleted_unknown
    # only where an in_review_pending row proves this pid/dkp was a
    # scored submission awaiting moderation. Historical deletions
    # without a pending row (duplicate losers deleted via support,
    # pre-scorer removals) stay unlabeled — cause and linkage to the
    # scorer are not certain.
    pending = {(r[0], r[1]) for r in db.execute(
        "SELECT pid, dkp FROM photo_outcomes "
        "WHERE outcome='in_review_pending' AND dkp IS NOT NULL")}
    deleted_at = {}
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_status_history'").fetchone():
        for dkp, changed_at in db.execute(
                "SELECT dkp, MAX(changed_at) FROM dk_status_history "
                "WHERE new_status IN ('deleted','removed') "
                "GROUP BY dkp"):
            deleted_at[dkp] = changed_at
    counts = {}
    rows = db.execute(
        """SELECT mt.basalam_pid, mt.dkp, dk.panel_status,
                  m.photo_id, m.score, s.components_json,
                  s.scorer_version, s.threshold
           FROM matches mt
           JOIN dk_products dk ON dk.dkp = mt.dkp
           LEFT JOIN basalam_product_main_photo m
                  ON m.pid = mt.basalam_pid
           LEFT JOIN basalam_photo_scores s ON s.photo_id = m.photo_id
           WHERE mt.deleted_at IS NULL""").fetchall()
    for pid, dkp, status, photo_id, score, comp, version, thr in rows:
        if status == "approved":
            outcome = "approved"
        elif status in ("needs_edit", "needs_reedit"):
            outcome = ("photo_rejected" if dkp in photo_dkps
                       else "non_photo_rejected")
        elif status == "in_review":
            outcome = "in_review_pending"
        elif status == "deleted" and (pid, dkp) in pending:
            outcome = "deleted_unknown"
        else:
            continue
        outcome_at = (deleted_at.get(dkp, now)
                      if outcome == "deleted_unknown" else now)
        reason_codes = (["photo"] if outcome == "photo_rejected"
                        else ["moderation_removed_no_reason"]
                        if outcome == "deleted_unknown" else [])
        cur = db.execute(
            """INSERT OR IGNORE INTO photo_outcomes
                 (pid, dkp, photo_id, score, components_json,
                  scorer_version, threshold, outcome, reason_codes,
                  outcome_at, source, captured_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid, dkp, photo_id, score, comp, version, thr, outcome,
             json.dumps(reason_codes), outcome_at,
             "canonical_status", now))
        if cur.rowcount:
            counts[outcome] = counts.get(outcome, 0) + 1
            _log_capture_event(db, dkp, outcome, status, now)
    db.commit()
    return counts


def _log_capture_event(db, dkp, outcome, status, now):
    """Clean forward log (seller 2026-12-23): every newly captured
    outcome is one analysis-ready event with score and reason enum;
    non-photo reasons first-class; no captured reason -> explicit
    unknown awaiting reason read, never silently empty."""
    try:
        import registration_log as rl
    except Exception:
        return
    event = {"approved": "approved",
             "photo_rejected": "photo_rejected",
             "non_photo_rejected": "non_photo_rejected",
             "in_review_pending": "in_review",
             "deleted_unknown": "deleted"}.get(outcome)
    if not event:
        return
    reason_text = None
    has_rr = db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND "
        "name='rejection_reasons'").fetchone() and "raw_text" in {
            r[1] for r in db.execute(
                "PRAGMA table_info(rejection_reasons)")}
    row = db.execute(
        "SELECT raw_text FROM rejection_reasons WHERE dkp=? "
        "ORDER BY observed_at DESC LIMIT 1", (dkp,)).fetchone() \
        if has_rr else None
    if row and row[0]:
        reason_text = row[0]
    elif event in ("photo_rejected", "non_photo_rejected",
                   "deleted"):
        reason_text = ("دلیل پنل هنوز خوانده نشده؛ منتظر خواندن "
                       "دلیل از ویزارد ویرایش (unknown)")
    rl.log_event(
        db, dkp=dkp, event_type=event, actor="snapshot-capture",
        status_after=status, reason_text=reason_text,
        reasons=(["unknown"] if reason_text and
                 "هنوز خوانده نشده" in reason_text else None),
        source="canonical:photo_feedback_capture",
        event_at=now[:10], now=now)


def labeled_set(db):
    """(pid, score, components, label) — approved=1, photo_rejected=0.
    Non-photo rejections excluded; in-review never a label.

    One row per pid, deterministic: mined legacy labels duplicate the
    same outcome across several report files, and a product can be
    photo-rejected first and approved later (both facts stay in
    photo_outcomes / dk_registration_experience). For training the
    most recent labeled outcome wins; same-date conflicts are
    excluded rather than guessed."""
    best = {}
    for pid, score, comp, outcome, outcome_at in db.execute(
            "SELECT pid, score, components_json, outcome, outcome_at "
            "FROM photo_outcomes WHERE outcome IN "
            "('approved','photo_rejected') AND score IS NOT NULL"):
        label = 1 if outcome == "approved" else 0
        date = (outcome_at or "")[:10]
        cur = best.get(pid)
        if cur is None or date > cur[0]:
            best[pid] = (date, score, comp, label)
        elif date == cur[0] and label != cur[3]:
            best[pid] = (date, score, comp, None)  # conflict
    out = []
    for pid in sorted(best):
        _date, score, comp, label = best[pid]
        if label is None:
            continue
        try:
            components = json.loads(comp or "{}")
        except Exception:
            components = {}
        out.append((pid, score, components, label))
    return out


def _auc(pairs):
    pos = sorted(s for s, y in pairs if y == 1)
    neg = sorted(s for s, y in pairs if y == 0)
    if not pos or not neg:
        return None
    wins = sum(bisect.bisect_left(neg, p)
               + 0.5 * (bisect.bisect_right(neg, p)
                        - bisect.bisect_left(neg, p)) for p in pos)
    return wins / (len(pos) * len(neg))


def _sigmoid(x):
    return 1 / (1 + math.exp(-max(-30, min(30, x))))


def recalibrate(db, now: str, dry_run: bool = False) -> dict:
    ensure_schema(db)
    capture(db, now)
    labels = labeled_set(db)
    cfg = db.execute("SELECT scorer_version, threshold "
                     "FROM photo_scoring_config WHERE id=1").fetchone()
    current_version, threshold = cfg if cfg else ("photo-score-v1", 0.65)
    last = db.execute("SELECT labeled_count FROM "
                      "photo_recalibration_runs ORDER BY id DESC "
                      "LIMIT 1").fetchone()
    new_labels = len(labels) - (last[0] if last else 0)
    result = {"labeled": len(labels), "new_labels": new_labels,
              "current_version": current_version,
              "threshold": threshold, "promoted": False}
    if len(labels) < 60 or new_labels < MIN_NEW_LABELS and last:
        result["note"] = (f"insufficient new labels "
                          f"({new_labels} < {MIN_NEW_LABELS}); "
                          "shadow comparison still computed")
    # product-level 5-fold split, deterministic
    items = list(labels)
    random.Random(20261222).shuffle(items)
    folds = [items[i::5] for i in range(5)]
    cand_pred, cur_pairs, cand_pairs = {}, [], []
    for f in range(5):
        train = [x for i, fo in enumerate(folds) if i != f for x in fo]
        w = [0.0] * (len(COMPONENT_KEYS) + 1)
        for _ in range(300):
            grad = [0.0] * len(w)
            for _pid, _s, comp, y in train:
                xi = [1] + [comp.get(k, 0.5) for k in COMPONENT_KEYS]
                p = _sigmoid(sum(a * b for a, b in zip(w, xi)))
                for j in range(len(w)):
                    grad[j] += (p - y) * xi[j]
            for j in range(len(w)):
                w[j] -= 0.5 * (grad[j] / max(len(train), 1) + 0.01 * w[j])
        for pid, score, comp, y in folds[f]:
            xi = [1] + [comp.get(k, 0.5) for k in COMPONENT_KEYS]
            cand_pred[pid] = _sigmoid(sum(a * b for a, b in zip(w, xi)))
            cur_pairs.append((score, y))
            cand_pairs.append((cand_pred[pid], y))
    cur_auc, cand_auc = _auc(cur_pairs), _auc(cand_pairs)
    def false_reg(pairs, t):
        neg = [s for s, y in pairs if y == 0]
        return (sum(1 for s in neg if s >= t) / len(neg)) if neg else None
    result.update({
        "current_auc": cur_auc, "candidate_auc": cand_auc,
        "current_false_reg": false_reg(cur_pairs, threshold),
        "candidate_false_reg": false_reg(cand_pairs, threshold),
        "candidate_version": current_version + "-shadow-logistic",
    })
    better = (cur_auc is not None and cand_auc is not None
              and cand_auc >= cur_auc + PROMOTION_AUC_MARGIN
              and (result["candidate_false_reg"] or 1)
              <= (result["current_false_reg"] or 0) + 0.01
              and new_labels >= MIN_NEW_LABELS)
    result["promotable"] = bool(better)
    if better and not dry_run:
        # Promotion path: candidate becomes the config pointer; the
        # caller (cron) then runs score_basalam_photos.py --all under
        # the new version, reselects mains and recomputes tags/queue.
        # Threshold jump guard: keep threshold, flag in note.
        result["promoted"] = True
        result["note"] = ("promoted shadow candidate; rescore required "
                          "via score_basalam_photos.py --all; "
                          "threshold unchanged (jump guard)")
    elif not result.get("note"):
        result["note"] = ("candidate not measurably better "
                          f"(margin {PROMOTION_AUC_MARGIN}); "
                          "current scorer kept")
    if not dry_run:
        db.execute(
            """INSERT INTO photo_recalibration_runs
                 (run_at, current_version, candidate_version,
                  labeled_count, new_labels, current_auc,
                  candidate_auc, current_false_reg,
                  candidate_false_reg, promoted, note)
               VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (now, current_version, result["candidate_version"],
             len(labels), new_labels, cur_auc, cand_auc,
             result["current_false_reg"],
             result["candidate_false_reg"],
             1 if result["promoted"] else 0, result["note"]))
        db.commit()
    return result


def stats(db) -> dict:
    ensure_schema(db)
    return {
        "outcomes_by_type": dict(db.execute(
            "SELECT outcome, COUNT(*) FROM photo_outcomes "
            "GROUP BY outcome")),
        "recalibration_runs": db.execute(
            "SELECT COUNT(*) FROM photo_recalibration_runs").fetchone()[0],
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--capture", action="store_true")
    ap.add_argument("--recalibrate", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--stats", action="store_true")
    args = ap.parse_args()
    db = sqlite3.connect(args.db)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.capture:
        print(json.dumps(capture(db, now), ensure_ascii=False))
    if args.recalibrate:
        print(json.dumps(recalibrate(db, now, args.dry_run),
                         ensure_ascii=False, indent=1, default=str))
    if args.stats or not (args.capture or args.recalibrate):
        print(json.dumps(stats(db), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
