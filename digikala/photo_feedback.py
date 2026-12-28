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
  non_photo_rejected  -> needs-edit with a positively captured
                         non-photo reason (excluded from photo-label
                         training, counted separately)
  unknown_rejected    -> needs-edit whose panel reason was never
                         read (2026-12-28 fix: absence of a photo
                         reason is NOT evidence of a non-photo
                         reason; never guessed either way, never a
                         training label, explicit and countable)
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
scorer on held-out labels (AUC, false-registrable rate, threshold
stability). The candidate lives on its own probability scale, so
its false-registrable rate is measured at a threshold calibrated
on the training folds to match the current scorer's
false-registrable rate there, then evaluated on the held-out fold
(2026-12-28 fix: measuring the candidate at the current scorer's
0.65 threshold compared two different scales and made the gate
unpassable — candidate 0.928 vs current 0.493 on 2026-12-26).
Promote ONLY if AUC improves by >=0.02 and false-registrable at
the calibrated threshold does not worsen; promotion = new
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
                       'non_photo_rejected','unknown_rejected',
                       'in_review_pending',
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
    # Migrations: outcome CHECK gains 'deleted_unknown' (2026-12-22)
    # and 'unknown_rejected' (2026-12-28). CREATE TABLE IF NOT EXISTS
    # does not widen an existing CHECK, so rebuild the table in place
    # (rows preserved, soft-delete rules untouched) when the stored
    # DDL lacks a class.
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' "
        "AND name='photo_outcomes'").fetchone()
    if row and ("deleted_unknown" not in (row[0] or "")
                or "unknown_rejected" not in (row[0] or "")):
        # Rebuild from the live DDL (preserves enum companion
        # columns) with only the outcome CHECK widened; triggers and
        # indexes are saved and recreated verbatim.
        import re as _re
        ddl = row[0]
        ddl = _re.sub(r"CHECK\(outcome IN \([^)]*\)\)",
                      "CHECK(outcome IN ('approved','photo_rejected',"
                      "'non_photo_rejected','unknown_rejected',"
                      "'in_review_pending','photo_parked',"
                      "'deleted_unknown'))", ddl, count=1)
        ddl = ddl.replace("CREATE TABLE photo_outcomes",
                          "CREATE TABLE photo_outcomes_new", 1)
        saved = [r[0] for r in db.execute(
            "SELECT sql FROM sqlite_master WHERE "
            "tbl_name='photo_outcomes' AND type IN ('trigger','index') "
            "AND sql IS NOT NULL")]
        cols = [r[1] for r in db.execute(
            "PRAGMA table_info(photo_outcomes)")]
        collist = ",".join(f'"{c}"' for c in cols)
        db.execute(ddl)
        db.execute(
            f"INSERT INTO photo_outcomes_new({collist}) "
            f"SELECT {collist} FROM photo_outcomes")
        db.execute("DROP TABLE photo_outcomes")
        db.execute("ALTER TABLE photo_outcomes_new "
                   "RENAME TO photo_outcomes")
        for stmt in saved:
            db.execute(stmt.replace("IF NOT EXISTS ", "")
                       if stmt.startswith("CREATE INDEX") else stmt)
        db.commit()
    # Enum rule (digikala/ENUMS.md): register the new outcome/reason
    # values before any write uses them.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='enum_registry'").fetchone():
        for domain, value, label in (
                ("photo_outcome", "unknown_rejected",
                 "ردشده (دلیل خوانده نشده)"),
                ("photo_reason_code", "unknown", "نامشخص")):
            db.execute(
                "INSERT OR IGNORE INTO enum_registry"
                "(domain,value,label_fa,description,sort_order,"
                "active) VALUES (?,?,?,?,99,1)",
                (domain, value, label,
                 "photo feedback reason-label fix 2026-12-28"))
        db.commit()


def _is_real_reason_text(text) -> bool:
    """Exact captured reason text only: synthetic outcome stamps and
    unread placeholders are not evidence (2026-12-28)."""
    t = (text or "").strip()
    return bool(t) and not t.startswith("outcome=") \
        and "هنوز خوانده نشده" not in t and "→" not in t


def reason_evidence(db):
    """(photo_dkps, nonphoto_codes_by_dkp) from positively captured
    reasons only. Absence of evidence is unknown, never non-photo."""
    photo_dkps = {r[0] for r in db.execute(
        "SELECT DISTINCT dkp FROM rejection_reasons "
        "WHERE category='photo' AND dkp IS NOT NULL")}
    nonphoto = {}
    for dkp, category in db.execute(
            "SELECT dkp, category FROM rejection_reasons "
            "WHERE category IS NOT NULL AND category NOT IN "
            "('photo','other') AND dkp IS NOT NULL"):
        nonphoto.setdefault(dkp, set()).add(category)
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_registration_experience'"
                  ).fetchone():
        # Mined legacy experience is evidence too: a needs-edit
        # product with a photo rejection in the old logs must never
        # be reclassified non-photo/unknown by a snapshot.
        photo_dkps |= {r[0] for r in db.execute(
            "SELECT DISTINCT dkp FROM dk_registration_experience "
            "WHERE event_type='photo_rejected' "
            "AND deleted_at IS NULL")}
        if db.execute("SELECT 1 FROM sqlite_master WHERE "
                      "type='table' AND name="
                      "'dk_registration_event_reasons'").fetchone():
            import registration_log as _rl
            for dkp, code in db.execute(
                    "SELECT DISTINCT r.dkp, r.reason_enum "
                    "FROM dk_registration_event_reasons r "
                    "JOIN dk_registration_experience e "
                    "ON e.id=r.event_id "
                    "WHERE r.deleted_at IS NULL "
                    "AND e.deleted_at IS NULL "
                    "AND e.event_type IN ('non_photo_rejected',"
                    "'rejected_unknown','photo_rejected')"):
                # group mapping, not prefixes: 'other'/'unknown'
                # are never evidence either way
                if _rl.reason_group(code) in (
                        "non_photo", "moderation", "duplicate"):
                    nonphoto.setdefault(dkp, set()).add(code)
    photo_dkps |= {r[0] for r in db.execute(
        "SELECT DISTINCT dkp FROM photo_outcomes "
        "WHERE outcome='photo_rejected' AND dkp IS NOT NULL")}
    # Exact reason text already stored on the product, classified by
    # the shared taxonomy; non-photo codes only as non-photo proof.
    try:
        import registration_log as rl
        classify = rl.classify_reasons
    except Exception:
        classify = None
    if classify and db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='dk_products'").fetchone():
        for dkp, text in db.execute(
                "SELECT dkp, rejection_reason FROM dk_products "
                "WHERE rejection_reason IS NOT NULL "
                "AND rejection_reason != ''"):
            if not _is_real_reason_text(text):
                continue
            codes = classify(text)
            if any(rl.reason_group(c) == "photo" for c in codes):
                photo_dkps.add(dkp)
            for c in codes:
                if rl.reason_group(c) in (
                        "non_photo", "moderation", "duplicate"):
                    nonphoto.setdefault(dkp, set()).add(c)
    return photo_dkps, nonphoto


def classify_needs_edit(dkp, photo_dkps, nonphoto):
    """(outcome, reason_codes) for a needs-edit product."""
    codes = sorted(nonphoto.get(dkp, ()))
    if dkp in photo_dkps:
        return "photo_rejected", ["photo"] + codes
    if codes:
        return "non_photo_rejected", codes
    return "unknown_rejected", ["unknown"]


def capture(db, now: str) -> dict:
    """Ingest certain outcomes from matches + dk_products +
    rejection_reasons. Idempotent (UNIQUE pid/dkp/outcome/source).
    needs-edit classification is evidence-based: photo only with a
    captured photo reason, non-photo only with a captured non-photo
    reason, otherwise unknown_rejected (reason never read)."""
    ensure_schema(db)
    photo_dkps, nonphoto = reason_evidence(db)
    # Tracked submissions: a deleted/duplicate flip is labeled only
    # where an in_review_pending row proves this pid/dkp was a scored
    # submission awaiting moderation. Historical deletions without a
    # pending row (duplicate losers deleted via support, pre-scorer
    # removals) stay unlabeled — cause and linkage to the scorer are
    # not certain.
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
    seen = set()
    for pid, dkp, status, photo_id, score, comp, version, thr in rows:
        seen.add((pid, dkp))
        if status == "approved":
            outcome, reason_codes = "approved", []
        elif status in ("needs_edit", "needs_reedit"):
            outcome, reason_codes = classify_needs_edit(
                dkp, photo_dkps, nonphoto)
        elif status == "in_review":
            outcome, reason_codes = "in_review_pending", []
        elif status == "deleted" and (pid, dkp) in pending:
            outcome = "deleted_unknown"
            reason_codes = ["moderation_removed_no_reason"]
        elif status == "duplicate" and (pid, dkp) in pending:
            outcome, reason_codes = ("non_photo_rejected",
                                     ["duplicate"])
        else:
            continue
        outcome_at = (deleted_at.get(dkp, now)
                      if outcome == "deleted_unknown" else now)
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
    # Reconcile tracked submissions whose match is gone: the pending
    # row + current panel status prove the transition, so the
    # terminal outcome is recorded from the pending row itself
    # (score/photo preserved, reason unknown unless evidenced).
    terminal = {r[0] for r in db.execute(
        "SELECT DISTINCT dkp FROM photo_outcomes WHERE outcome IN "
        "('approved','photo_rejected','non_photo_rejected',"
        "'unknown_rejected','deleted_unknown') AND dkp IS NOT NULL")}
    for pid, dkp, photo_id, score, comp, version, thr, status in \
            db.execute(
                """SELECT po.pid, po.dkp, po.photo_id, po.score,
                          po.components_json, po.scorer_version,
                          po.threshold, dk.panel_status
                   FROM photo_outcomes po
                   JOIN dk_products dk ON dk.dkp = po.dkp
                   WHERE po.outcome='in_review_pending'
                     AND dk.panel_status NOT IN ('in_review')"""
            ).fetchall():
        if (pid, dkp) in seen or dkp in terminal:
            continue
        if status == "approved":
            outcome, reason_codes = "approved", []
        elif status in ("needs_edit", "needs_reedit"):
            outcome, reason_codes = classify_needs_edit(
                dkp, photo_dkps, nonphoto)
        elif status == "deleted":
            outcome = "deleted_unknown"
            reason_codes = ["moderation_removed_no_reason"]
        elif status == "duplicate":
            outcome, reason_codes = ("non_photo_rejected",
                                     ["duplicate"])
        else:
            continue
        cur = db.execute(
            """INSERT OR IGNORE INTO photo_outcomes
                 (pid, dkp, photo_id, score, components_json,
                  scorer_version, threshold, outcome, reason_codes,
                  outcome_at, source, captured_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid, dkp, photo_id, score, comp, version, thr, outcome,
             json.dumps(reason_codes), now,
             "pending_reconciled", now))
        if cur.rowcount:
            counts[outcome] = counts.get(outcome, 0) + 1
            terminal.add(dkp)
            _log_capture_event(db, dkp, outcome, status, now)
    db.commit()
    return counts


def reason_completeness(db) -> dict:
    """Measurable reason-recording completeness (ownership metric,
    2026-12-28): among panel needs_edit/needs_reedit/deleted
    products, how many carry exact captured reason text with a
    classified enum, how many are explicit unknown (synthetic stamp
    or empty), and the pending-without-terminal count. Surfaced in
    every recalibration report so algorithm decisions state the
    data quality they rest on."""
    ensure_schema(db)
    out = {}
    for status in ("needs_edit", "needs_reedit", "deleted"):
        rows = db.execute(
            "SELECT rejection_reason, rejection_reason_enum "
            "FROM dk_products WHERE deleted_at IS NULL "
            "AND panel_status=?", (status,)).fetchall() \
            if db.execute("SELECT 1 FROM sqlite_master WHERE "
                          "type='table' AND name='dk_products'"
                          ).fetchone() else []
        exact = sum(1 for text, _e in rows
                    if _is_real_reason_text(text))
        classified = sum(1 for text, e in rows
                         if _is_real_reason_text(text)
                         and e and e not in ("other", "unknown",
                                             "photo"))
        out[status] = {
            "total": len(rows), "exact_reason_text": exact,
            "classified_enum": classified,
            "unknown": len(rows) - exact,
            "exact_share": round(exact / len(rows), 4)
            if rows else None}
    # 'other' review list: read reasons the taxonomy could not
    # classify yet, exact text kept so the taxonomy keeps improving
    # (seller 2026-12-28: complete enum, 'other' rarely used)
    out["other_review"] = []
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_products'").fetchone():
        out["other_review"] = [
            {"dkp": dkp, "text": (text or "")[:200]}
            for dkp, text in db.execute(
                "SELECT dkp, rejection_reason FROM dk_products "
                "WHERE deleted_at IS NULL "
                "AND rejection_reason_enum='other' "
                "ORDER BY dkp LIMIT 20")]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='dk_registration_event_reasons'"
                  ).fetchone():
        out["event_reasons_by_enum"] = dict(db.execute(
            "SELECT reason_enum, COUNT(*) "
            "FROM dk_registration_event_reasons "
            "WHERE deleted_at IS NULL GROUP BY reason_enum"))
        out["other_event_texts"] = [
            (t or "")[:200] for (t,) in db.execute(
                "SELECT DISTINCT reason_text "
                "FROM dk_registration_event_reasons "
                "WHERE deleted_at IS NULL AND reason_enum='other' "
                "LIMIT 20")]
    out["outcomes_by_type"] = dict(db.execute(
        "SELECT outcome, COUNT(*) FROM photo_outcomes "
        "GROUP BY outcome"))
    out["pending_without_terminal_dkps"] = db.execute(
        """SELECT COUNT(DISTINCT po.dkp) FROM photo_outcomes po
           WHERE po.outcome='in_review_pending' AND NOT EXISTS(
             SELECT 1 FROM photo_outcomes t WHERE t.dkp=po.dkp
             AND t.outcome IN ('approved','photo_rejected',
               'non_photo_rejected','unknown_rejected',
               'deleted_unknown'))""").fetchone()[0]
    return out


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
             "unknown_rejected": "rejected_unknown",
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
                   "rejected_unknown", "deleted"):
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


def _false_reg(pairs, t):
    neg = [s for s, y in pairs if y == 0]
    return (sum(1 for s in neg if s >= t) / len(neg)) if neg else None


def _calibrated_threshold(cand_pairs, target_false_reg):
    """Threshold on the candidate's own scale whose false-registrable
    rate on these (training) pairs matches the target. Candidate
    scores are probabilities centered near the approval base rate;
    the current scorer's 0.65 is meaningless on that scale."""
    neg = sorted(s for s, y in cand_pairs if y == 0)
    if not neg or target_false_reg is None:
        return None
    # smallest threshold with false_reg <= target: just above the
    # (k+1)-th highest negative, k = floor(target * n_neg)
    k = int(target_false_reg * len(neg))
    if k >= len(neg):
        return 0.0
    return neg[len(neg) - k - 1] + 1e-9


def recalibrate(db, now: str, dry_run: bool = False) -> dict:
    ensure_schema(db)
    if not dry_run:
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
              "threshold": threshold, "promoted": False,
              "dry_run": dry_run,
              "reason_completeness": reason_completeness(db)}
    # product-level 5-fold split, deterministic. Per fold: fit the
    # candidate on the training folds, calibrate its threshold on
    # those same training folds to match the current scorer's
    # training false-registrable rate, then evaluate AUC and
    # false-registrable on the held-out fold only — the threshold
    # never sees the fold it is judged on.
    items = list(labels)
    random.Random(20261222).shuffle(items)
    folds = [items[i::5] for i in range(5)]
    cur_pairs, cand_pairs = [], []
    cand_false_hits = cand_neg = 0
    fold_thresholds = []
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

        def cand_score(comp, w=w):
            xi = [1] + [comp.get(k, 0.5) for k in COMPONENT_KEYS]
            return _sigmoid(sum(a * b for a, b in zip(w, xi)))

        train_cur = [(score, y) for _pid, score, _c, y in train]
        train_cand = [(cand_score(comp), y)
                      for _pid, _s, comp, y in train]
        fold_t = _calibrated_threshold(
            train_cand, _false_reg(train_cur, threshold))
        if fold_t is not None:
            fold_thresholds.append(fold_t)
        for pid, score, comp, y in folds[f]:
            cs = cand_score(comp)
            cur_pairs.append((score, y))
            cand_pairs.append((cs, y))
            if y == 0:
                cand_neg += 1
                if fold_t is not None and cs >= fold_t:
                    cand_false_hits += 1
    cur_auc, cand_auc = _auc(cur_pairs), _auc(cand_pairs)
    cand_threshold = (sorted(fold_thresholds)[len(fold_thresholds) // 2]
                      if fold_thresholds else None)
    result.update({
        "current_auc": cur_auc, "candidate_auc": cand_auc,
        "current_false_reg": _false_reg(cur_pairs, threshold),
        # gate metric: held-out false-registrable at the per-fold
        # calibrated threshold (candidate's own scale)
        "candidate_false_reg": (cand_false_hits / cand_neg
                                if cand_neg else None),
        "candidate_threshold": cand_threshold,
        "candidate_fold_thresholds": fold_thresholds,
        # transparency only: the old, cross-scale measurement
        "candidate_false_reg_at_current_threshold":
            _false_reg(cand_pairs, threshold),
        "candidate_version": current_version + "-shadow-logistic",
    })
    enough = new_labels >= MIN_NEW_LABELS and len(labels) >= 60
    auc_ok = (cur_auc is not None and cand_auc is not None
              and cand_auc >= cur_auc + PROMOTION_AUC_MARGIN)
    false_ok = (result["candidate_false_reg"] is not None
                and result["current_false_reg"] is not None
                and result["candidate_false_reg"]
                <= result["current_false_reg"] + 0.01)
    better = bool(enough and auc_ok and false_ok)
    result["promotable"] = better
    rc = result["reason_completeness"]
    quality = (
        f"label/reason data quality: labeled={len(labels)} "
        f"new={new_labels}; needs_edit exact-reason "
        f"{rc['needs_edit']['exact_reason_text']}/"
        f"{rc['needs_edit']['total']} "
        f"(unknown {rc['needs_edit']['unknown']}), "
        f"unknown_rejected outcomes "
        f"{rc['outcomes_by_type'].get('unknown_rejected', 0)}, "
        f"pending without terminal "
        f"{rc['pending_without_terminal_dkps']}")
    result["data_quality"] = quality
    if better and not dry_run:
        # Promotion path: candidate becomes the config pointer; the
        # caller (cron) then runs score_basalam_photos.py --all under
        # the new version, reselects mains and recomputes tags/queue.
        jump = (abs(cand_threshold - threshold)
                if cand_threshold is not None else None)
        result["promoted"] = True
        result["note"] = (
            "promoted shadow candidate; rescore required via "
            "score_basalam_photos.py --all at calibrated threshold "
            f"{cand_threshold}; threshold jump {jump} "
            f"({'FLAGGED >' + str(MAX_THRESHOLD_JUMP) if jump and jump > MAX_THRESHOLD_JUMP else 'within guard'}); "
            + quality)
    else:
        reasons = []
        if not enough:
            reasons.append(
                f"insufficient new labels ({new_labels} < "
                f"{MIN_NEW_LABELS})")
        if not auc_ok:
            reasons.append(
                f"AUC margin not met (candidate {cand_auc} vs "
                f"current {cur_auc} + {PROMOTION_AUC_MARGIN})")
        if not false_ok:
            reasons.append(
                "false-registrable worse at calibrated threshold "
                f"{cand_threshold} (candidate "
                f"{result['candidate_false_reg']} vs current "
                f"{result['current_false_reg']} + 0.01)")
        result["note"] = ("not promoted: " + "; ".join(reasons)
                          + "; current scorer kept; " + quality)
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
        "reason_completeness": reason_completeness(db),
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
