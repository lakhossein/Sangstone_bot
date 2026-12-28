#!/usr/bin/env python3
"""Backfill photo score + registration experience for previously
registered Digikala products from old logs (seller 2026-12-23 02:23
Tehran: «ولی در کل می‌خوام بردی کالاهای قبلی ثبت شده هم امتیاز ثبت
بشه از لاگ‌های قدیمی‌ای که براش وجود داره. نمی‌خوام تجربه کسب شده در
وارد کردن محصولات قبلی از دست بره.»).

What it does (idempotent, incremental, no panel writes):
1. dk_registration_coverage — one row per live dk_products row:
   best-photo score via the certain one-to-one Basalam match, or an
   explicit unscored enum reason (no_match / no_basalam_photo).
   A pid is never guessed for unmatched products.
2. dk_registration_experience — durable per-product event history
   mined from canonical structured logs (dk_status_history, actions,
   rejection_reasons, duplicate_cases, park tags, existing
   photo_outcomes), digikala/panel_review_updates.json and repo
   markdown reports. Every row carries provenance (source file/log),
   event/source date and confidence. A photo_rejected label is only
   written where log evidence shows a photo reason; otherwise the
   rejection stays rejected_unknown. An unread deletion is never a
   photo rejection. Current status never erases earlier events: an
   approved product photo-rejected twice before keeps all three.
3. photo_outcomes — matched mined approved/photo_rejected labels are
   added with source 'legacy-report:<file>' so the feedback loop and
   calibration keep them; existing verified labels are preserved.
   Scoreless outcome rows are filled from the matched best photo
   where one exists and otherwise left explicitly scoreless (the
   coverage table records why). Matched products with no outcome row
   (deleted/duplicate statuses capture() skips) get an explicit
   current-status outcome so coverage is auditable.

Score priority stays new-registration-queue only; this backfill does
not reorder needs-edit batches.

Usage:
  python3 digikala/backfill_legacy_experience.py [--db PATH]
      [--repo PATH] [--dry-run] [--report PATH]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent

EVENT_TYPES = [
    ("submitted", "ارسال برای بررسی"),
    ("correction_submitted", "ارسال اصلاح"),
    ("approved", "تأییدشده"),
    ("photo_rejected", "ردشده به دلیل عکس"),
    ("non_photo_rejected", "ردشده غیرعکسی"),
    ("rejected_unknown", "ردشده با دلیل نامشخص"),
    ("in_review", "در حال بررسی"),
    ("photo_parked", "پارک عکس"),
    ("parked", "پارک‌شده"),
    ("blocked", "مسدود"),
    ("duplicate", "تکراری"),
    ("deletion_requested", "درخواست حذف"),
    ("deleted", "حذف‌شده"),
    ("score_recorded", "امتیاز عکس ثبت‌شده"),
]
CONFIDENCE = [("high", "بالا"), ("medium", "متوسط"), ("low", "پایین")]
SCORE_STATUS = [("scored", "امتیاز دارد"),
                ("unscored_no_match", "بی‌امتیاز — بدون تطبیق باسلام"),
                ("unscored_no_basalam_photo",
                 "بی‌امتیاز — کالای باسلام عکس ندارد")]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dk_registration_coverage(
  dkp TEXT PRIMARY KEY,
  pid INTEGER,
  photo_id INTEGER, score REAL, scorer_version TEXT, threshold REAL,
  score_status TEXT NOT NULL CHECK(score_status IN
    ('scored','unscored_no_match','unscored_no_basalam_photo')),
  panel_status TEXT,
  outcome_rows INTEGER NOT NULL DEFAULT 0,
  experience_rows INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL, updated_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_reg_coverage_status
  ON dk_registration_coverage(score_status);
CREATE TABLE IF NOT EXISTS dk_registration_experience(
  id INTEGER PRIMARY KEY,
  dkp TEXT NOT NULL, pid INTEGER,
  event_type TEXT NOT NULL CHECK(event_type IN
    ('submitted','correction_submitted','approved','photo_rejected',
     'non_photo_rejected','rejected_unknown','in_review',
     'photo_parked','parked','blocked','duplicate',
     'deletion_requested','deleted','score_recorded')),
  reason_text TEXT, reason_codes TEXT,
  photo_id INTEGER, score REAL, scorer_version TEXT, threshold REAL,
  event_at TEXT, source TEXT NOT NULL, source_date TEXT,
  confidence TEXT NOT NULL CHECK(confidence IN
    ('high','medium','low')),
  dedupe_key TEXT NOT NULL UNIQUE,
  captured_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_reg_exp_dkp
  ON dk_registration_experience(dkp, event_type);
CREATE INDEX IF NOT EXISTS idx_dk_reg_exp_event
  ON dk_registration_experience(event_type, event_at);
CREATE VIEW IF NOT EXISTS v_dk_registration_coverage AS
  SELECT c.*, dk.title_fa
  FROM dk_registration_coverage c
  JOIN dk_products dk ON dk.dkp = c.dkp
  WHERE c.deleted_at IS NULL AND dk.deleted_at IS NULL;
"""


def _enum_triggers(table, column, domain):
    out = []
    for op in ("insert", "update"):
        when = (f"BEFORE {op.upper()} ON \"{table}\""
                if op == "insert" else
                f"BEFORE UPDATE OF \"{column}\" ON \"{table}\"")
        out.append(
            f"CREATE TRIGGER IF NOT EXISTS "
            f"\"enum_chk_{table}_{column}_{op}\" {when} "
            f"WHEN NEW.\"{column}\" IS NOT NULL AND NOT EXISTS("
            f"SELECT 1 FROM enum_registry WHERE domain='{domain}' "
            f"AND value=NEW.\"{column}\" AND active=1) "
            f"BEGIN SELECT RAISE(ABORT,'enum violation: "
            f"{table}.{column} domain {domain} (insert value into "
            f"enum_registry first)'); END;")
    return out


def ensure_schema(db):
    db.executescript(SCHEMA_SQL)
    for domain, values in (
            ("registration_event", EVENT_TYPES),
            ("experience_confidence", CONFIDENCE),
            ("registration_score_status", SCORE_STATUS)):
        for i, (value, label) in enumerate(values):
            db.execute(
                "INSERT OR IGNORE INTO enum_registry"
                "(domain,value,label_fa,description,sort_order,active) "
                "VALUES (?,?,?,?,?,1)",
                (domain, value, label,
                 "legacy registration experience backfill 2026-12-23",
                 i))
    for stmt in (
            _enum_triggers("dk_registration_experience", "event_type",
                           "registration_event")
            + _enum_triggers("dk_registration_experience",
                             "confidence", "experience_confidence")
            + _enum_triggers("dk_registration_coverage",
                             "score_status",
                             "registration_score_status")):
        db.execute(stmt)
    for table, column, domain in (
            ("dk_registration_experience", "event_type",
             "registration_event"),
            ("dk_registration_experience", "confidence",
             "experience_confidence"),
            ("dk_registration_coverage", "score_status",
             "registration_score_status")):
        db.execute(
            "INSERT OR IGNORE INTO enum_columns"
            "(table_name,column_name,domain,kind,enum_column,notes) "
            "VALUES (?,?,?,'converted',NULL,?)",
            (table, column, domain,
             "clean codes; trigger-validated against enum_registry"))
    db.commit()


# --- classification of free-text log evidence ---------------------

PHOTO_DEFECT = [
    "عکس اصلی", "سایه", "لکه", "چیدمان", "پس‌زمینه", "پس زمینه",
    "واترمارک", "کیفیت عکس", "نور عکس", "برش عکس", "کادر عکس",
    "قاب عکس", "آلبوم متفاوت", "عکس آلبوم", "بازتاب", "هاله",
    "دوربری", "دست در عکس", "انگشت", "نماد اسلامی", "عکس تکراری",
    "عکس متفاوت", "عکس چندتایی", "عکس ریسه", "زنجیر از بالای کادر",
    "خارج از کادر", "بریده", "تار", "رزولوشن",
]
NON_PHOTO = [
    "عنوان", "شرح", "توضیحات", "دسته‌بندی", "دسته کالا", "تکراری",
    "ممنوعه", "قیمت مصوب", "برند", "مشخصات", "ابعاد", "مبدأ",
    "مبدا", "غیراصل", "جنس", "سایز", "واحد فروش", "قیمت مرجع",
    "کشور", "اصل/متفرقه", "متفرقه",
]
REJECTION_CTX = [
    "رد شد", "ردشده", "رد شده", "نیاز به ویرایش", "علت رد",
    "دلیل رد", "ایراد", "مشکل عکس", "برگشت", "تأیید نشده",
    "تایید نشده", "عدم تأیید", "مسدود",
]
RULE_LINE = ["چک‌لیست", "قاعده", "پیش از ارسال", "هرگز", "نباید",
             "اگر ", "پروتکل"]


def classify_reason(text):
    """photo / non_photo / unknown for a rejection reason text.
    Never invents: no keyword evidence -> unknown."""
    t = text or ""
    if "دیده نشد" in t or "خوانده نشد" in t or "نامشخص" in t:
        # reason explicitly unread; a marked photo stage alone is
        # not a photo-rejection label
        if any(k in t for k in NON_PHOTO) and "عکس" not in t:
            return "non_photo"
        return "unknown"
    photo = any(k in t for k in PHOTO_DEFECT) or (
        "عکس" in t and any(k in t for k in
                           ("علامت رد", "مرحلهٔ عکس", "مرحله عکس",
                            "مراحل قرمز", "مرحلهٔ قرمز")))
    non = any(k in t for k in NON_PHOTO)
    if photo and not non:
        return "photo"
    if non and not photo:
        return "non_photo"
    if photo and non:
        # both mentioned: photo only if the defect is stated as the
        # cause, not merely that the photo was also edited
        if re.search(r"(دلیل|علت|ایراد|مشکل)[^.|]{0,40}عکس", t) or \
                "عکس اصلی" in t and any(
                    k in t for k in ("نادرست", "ایراد", "مشکل", "رد")):
            return "photo"
        return "unknown"
    return "unknown"


def classify_line(line):
    """Event type evidenced by one report line, or None.
    Conservative: generic rule/checklist lines are not evidence."""
    t = line.strip()
    if not t or any(k in t for k in RULE_LINE):
        return None
    if "پارک" in t and "عکس" in t:
        return "photo_parked"
    if "درخواست حذف" in t or "تیکت حذف" in t:
        return "deletion_requested"
    if "حذف عکس‌های ردشده" in t or "حذف عکسهای ردشده" in t:
        return None
    # blocked for a photo reason is parked experience, not a
    # moderation rejection
    if "مسدود" in t and not any(
            k in t for k in ("رد شد", "ردشده", "نیاز به ویرایش",
                             "برگشت")):
        if any(k in t for k in PHOTO_DEFECT) or "عکس" in t:
            return "photo_parked"
        return "blocked"
    rejected = any(k in t for k in REJECTION_CTX)
    if rejected:
        cls = classify_reason(t)
        if cls == "photo":
            return "photo_rejected"
        if cls == "non_photo":
            return "non_photo_rejected"
        if "نیاز به ویرایش" in t or "رد" in t:
            return "rejected_unknown"
        return None
    if ("حذف شد" in t or "حذف‌شده" in t or "حذف ممیزی" in t) \
            and "حذف شود" not in t and "برای حذف" not in t:
        return "deleted"
    if ("تأیید شد" in t or "تایید شد" in t or "تأییدشده است" in t
            or "تاییدشده است" in t or "| تایید شده |" in t
            or "| تأیید شده |" in t) and "نشده" not in t \
            and "بازخوانی" not in t and "قیمت" not in t:
        return "approved"
    if "تکراری" in t and ("رد" in t or "پرونده" in t):
        return "duplicate"
    if any(k in t for k in ("ارسال شد", "منتشر شد", "ثبت شد",
                            "در حال بررسی رفت", "برای بررسی ارسال")):
        return "submitted"
    return None


DKP_RE = re.compile(r"DKP-\d{7,8}")
DATE_RE = re.compile(r"(20\d\d-\d\d-\d\d)")


def file_dates(repo):
    """Latest commit date per repo file (one git log pass)."""
    try:
        out = subprocess.run(
            ["git", "-C", str(repo), "log", "--format=%cs",
             "--name-only", "--no-renames"],
            capture_output=True, text=True, timeout=120).stdout
    except Exception:
        return {}
    dates, cur = {}, None
    for line in out.splitlines():
        if DATE_RE.fullmatch(line.strip()):
            cur = line.strip()
        elif line.strip() and cur and line.strip() not in dates:
            dates[line.strip()] = cur
    return dates


def dedupe_key(dkp, event, source, event_at, reason):
    raw = "|".join([dkp, event, source, event_at or "",
                    (reason or "")[:200]])
    return hashlib.sha256(raw.encode()).hexdigest()


class Miner:
    def __init__(self, db, repo, now):
        self.db, self.repo, self.now = db, repo, now
        self.live = {r[0]: r[1] for r in db.execute(
            "SELECT dkp, panel_status FROM dk_products "
            "WHERE deleted_at IS NULL")}
        self.match = {r[0]: r[1] for r in db.execute(
            "SELECT dkp, basalam_pid FROM matches "
            "WHERE deleted_at IS NULL")}
        self.best = {}
        for pid, photo_id, score in db.execute(
                "SELECT pid, photo_id, score "
                "FROM basalam_product_main_photo"):
            self.best[pid] = (photo_id, score)
        cfg = db.execute("SELECT scorer_version, threshold "
                         "FROM photo_scoring_config WHERE id=1"
                         ).fetchone()
        self.version, self.threshold = cfg or ("photo-score-v1", 0.65)
        self.components = {}
        for photo_id, comp in db.execute(
                "SELECT photo_id, components_json "
                "FROM basalam_photo_scores"):
            self.components[photo_id] = comp
        self.added = {}
        self.outcome_added = {}

    def score_of(self, dkp):
        pid = self.match.get(dkp)
        if pid is None:
            return None, None, None
        photo_id, score = self.best.get(pid, (None, None))
        return pid, photo_id, score

    def add(self, dkp, event, source, reason=None, event_at=None,
            source_date=None, confidence="high", reason_codes=None):
        if dkp not in self.live:
            return False
        pid, photo_id, score = self.score_of(dkp)
        key = dedupe_key(dkp, event, source, event_at, reason)
        cur = self.db.execute(
            """INSERT OR IGNORE INTO dk_registration_experience
               (dkp,pid,event_type,reason_text,reason_codes,photo_id,
                score,scorer_version,threshold,event_at,source,
                source_date,confidence,dedupe_key,captured_at)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (dkp, pid, event, (reason or "")[:600] or None,
             json.dumps(reason_codes or [], ensure_ascii=False),
             photo_id, score,
             self.version if score is not None else None,
             self.threshold if score is not None else None,
             event_at, source, source_date or event_at, confidence,
             key, self.now))
        if cur.rowcount:
            self.added[event] = self.added.get(event, 0) + 1
            return True
        return False

    def add_outcome_label(self, dkp, outcome, source, outcome_at,
                          reason_codes):
        """Mirror a mined label into photo_outcomes (matched only)."""
        pid, photo_id, score = self.score_of(dkp)
        if pid is None:
            return
        cur = self.db.execute(
            """INSERT OR IGNORE INTO photo_outcomes
               (pid,dkp,photo_id,score,components_json,scorer_version,
                threshold,outcome,reason_codes,outcome_at,source,
                captured_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)""",
            (pid, dkp, photo_id, score,
             self.components.get(photo_id),
             self.version if score is not None else None,
             self.threshold if score is not None else None,
             outcome, json.dumps(reason_codes, ensure_ascii=False),
             outcome_at, source, self.now))
        if cur.rowcount:
            self.outcome_added[outcome] = \
                self.outcome_added.get(outcome, 0) + 1

    # -- structured canonical logs --------------------------------
    def mine_status_history(self):
        mapping = {"approved": "approved",
                   "needs_edit": "rejected_unknown",
                   "needs_reedit": "rejected_unknown",
                   "in_review": "submitted",
                   "waiting_for_confirm": "submitted",
                   "in_review_after_approved": "submitted",
                   "edit_after_approved": "submitted",
                   "deleted": "deleted", "removed": "deleted",
                   "duplicate": "duplicate"}
        for dkp, old, new, changed in self.db.execute(
                "SELECT dkp, old_status, new_status, changed_at "
                "FROM dk_status_history"):
            event = mapping.get(new)
            if event:
                self.add(dkp, event, "canonical:dk_status_history",
                         reason=f"{old or '∅'} → {new}",
                         event_at=(changed or "")[:10] or None)

    def mine_rejection_reasons(self):
        for dkp, category, raw, observed in self.db.execute(
                "SELECT dkp, category, raw_text, observed_at "
                "FROM rejection_reasons WHERE dkp IS NOT NULL"):
            cls = classify_reason(raw)
            if category == "photo" and cls == "photo":
                event = "photo_rejected"
            elif cls == "photo":
                event = "photo_rejected"
            elif cls == "non_photo":
                event = "non_photo_rejected"
            else:
                event = "rejected_unknown"
            self.add(dkp, event, "canonical:rejection_reasons",
                     reason=raw, event_at=(observed or "")[:10] or None,
                     reason_codes=["photo"] if event ==
                     "photo_rejected" else [])

    def mine_actions(self):
        mapping = {"registration_submitted": "submitted",
                   "registered": "submitted",
                   "registration_batch": "submitted",
                   "correction_submitted": "correction_submitted",
                   "correction_blocked": "blocked",
                   "deletion_requested": "deletion_requested"}
        for atype, created, summary, dkp in self.db.execute(
                """SELECT a.action_type, a.created_at, a.summary,
                          ap.dkp FROM actions a
                   JOIN action_products ap
                     ON ap.action_id = a.action_id
                   WHERE ap.dkp IS NOT NULL"""):
            event = mapping.get(atype)
            if event:
                self.add(dkp, event, "canonical:actions",
                         reason=summary,
                         event_at=(created or "")[:10] or None)

    def mine_duplicate_cases(self):
        for claimant, holder, status, ticket, evidence, recorded in \
                self.db.execute(
                    "SELECT claimant_dkp, holder_dkp, status, "
                    "ticket_code, evidence, recorded_at "
                    "FROM duplicate_cases"):
            reason = (f"status={status} ticket={ticket or '-'} "
                      f"{evidence or ''}").strip()
            for dkp in (claimant, holder):
                if dkp:
                    self.add(dkp, "duplicate",
                             "canonical:duplicate_cases",
                             reason=reason,
                             event_at=(recorded or "")[:10] or None)

    def mine_park_tags(self):
        pid2dkp = {v: k for k, v in self.match.items()}
        for pid, category, code, detail, tagged in self.db.execute(
                "SELECT pid, reason_category, reason_code, "
                "detail_fa, tagged_at "
                "FROM basalam_registration_park_tags"):
            dkp = pid2dkp.get(pid)
            if not dkp:
                continue
            event = ("photo_parked" if category == "needs_new_photo"
                     else "parked")
            self.add(dkp, event, "canonical:park_tags",
                     reason=f"{category}/{code}: {detail}",
                     event_at=(tagged or "")[:10] or None)

    def mine_existing_outcomes(self):
        mapping = {"approved": "approved",
                   "photo_rejected": "photo_rejected",
                   "non_photo_rejected": "non_photo_rejected",
                   "in_review_pending": "in_review",
                   "photo_parked": "photo_parked",
                   "deleted_unknown": "deleted",
                   "unknown_rejected": "rejected_unknown"}
        for dkp, outcome, source, outcome_at, codes in \
                self.db.execute(
                    "SELECT dkp, outcome, source, outcome_at, "
                    "reason_codes FROM photo_outcomes "
                    "WHERE dkp IS NOT NULL AND source NOT LIKE "
                    "'legacy-%'"):
            event = mapping.get(outcome)
            if event:
                try:
                    rc = json.loads(codes or "[]")
                except Exception:
                    rc = []
                self.add(dkp, event,
                         f"canonical:photo_outcomes:{source}",
                         reason=f"outcome={outcome} source={source}",
                         event_at=(outcome_at or "")[:10] or None,
                         reason_codes=rc)

    def mine_panel_review_json(self):
        path = self.repo / "digikala/panel_review_updates.json"
        if not path.exists():
            return
        data = json.loads(path.read_text(encoding="utf-8"))
        for dkp, rec in data.items():
            checked = (rec.get("review_checked_at") or "")[:10] or None
            reason = rec.get("rejection_reason")
            if reason:
                cls = classify_reason(reason)
                event = {"photo": "photo_rejected",
                         "non_photo": "non_photo_rejected"}.get(
                             cls, "rejected_unknown")
                src = "legacy-report:digikala/panel_review_updates.json"
                if self.add(dkp, event, src, reason=reason,
                            event_at=checked,
                            reason_codes=["photo"] if event ==
                            "photo_rejected" else []):
                    if event in ("photo_rejected",):
                        self.add_outcome_label(
                            dkp, event, src, checked, ["photo"])
            status = rec.get("review_status")
            event = {"approved": "approved",
                     "in_review": "in_review",
                     "needs_edit": "rejected_unknown"}.get(status)
            if event:
                self.add(dkp, event,
                         "legacy-report:digikala/"
                         "panel_review_updates.json:status",
                         reason=rec.get("note"), event_at=checked)

    # -- repo markdown reports ------------------------------------
    def mine_markdown(self):
        dates = file_dates(self.repo)
        patterns = ["accounts/**/*.md", "digikala/batches/*.md",
                    "digikala/notes/*.md", "digikala/handoff/*.md",
                    "digikala/claims/*.md", "digikala/*.md"]
        seen_files = set()
        unknown_dkps = set()
        for pat in patterns:
            for path in sorted(self.repo.glob(pat)):
                rel = str(path.relative_to(self.repo))
                if rel in seen_files or rel in (
                        "PROTOCOL.md", "digikala/ENUMS.md"):
                    continue
                seen_files.add(rel)
                m = DATE_RE.search(path.name)
                fdate = m.group(1) if m else dates.get(rel)
                emitted = set()
                for line in path.read_text(
                        encoding="utf-8", errors="ignore"
                        ).splitlines():
                    dkps = DKP_RE.findall(line)
                    # list/range lines name many products; the event
                    # cannot be attributed to each of them safely
                    if not dkps or len(set(dkps)) > 3:
                        continue
                    event = classify_line(line)
                    if not event:
                        continue
                    for dkp in dkps:
                        if dkp not in self.live:
                            unknown_dkps.add(dkp)
                            continue
                        if (dkp, event) in emitted:
                            continue
                        emitted.add((dkp, event))
                        src = f"legacy-report:{rel}"
                        if self.add(dkp, event, src,
                                    reason=line.strip(),
                                    event_at=fdate,
                                    source_date=fdate,
                                    confidence="medium",
                                    reason_codes=["photo"] if event
                                    == "photo_rejected" else []):
                            if event in ("photo_rejected",
                                         "approved"):
                                self.add_outcome_label(
                                    dkp, event, src, fdate,
                                    ["photo"] if event ==
                                    "photo_rejected" else [])
        return {"files_scanned": len(seen_files),
                "dkp_not_in_canonical": len(unknown_dkps)}

    # -- coverage + outcome completion ----------------------------
    def fill_outcomes(self):
        """Fill scoreless rows from best photo; explicit outcome for
        matched products capture() skips (deleted/duplicate)."""
        filled = 0
        for oid, pid in self.db.execute(
                "SELECT id, pid FROM photo_outcomes "
                "WHERE score IS NULL").fetchall():
            photo_id, score = self.best.get(pid, (None, None))
            if score is not None:
                self.db.execute(
                    "UPDATE photo_outcomes SET photo_id=?, score=?, "
                    "components_json=?, scorer_version=?, "
                    "threshold=? WHERE id=?",
                    (photo_id, score, self.components.get(photo_id),
                     self.version, self.threshold, oid))
                filled += 1
        explicit = {}
        for dkp, status in self.live.items():
            pid = self.match.get(dkp)
            if pid is None:
                continue
            has = self.db.execute(
                "SELECT 1 FROM photo_outcomes WHERE dkp=? LIMIT 1",
                (dkp,)).fetchone()
            if has:
                continue
            outcome = {"deleted": "deleted_unknown",
                       "duplicate": "non_photo_rejected",
                       "approved": "approved",
                       "in_review": "in_review_pending",
                       "needs_edit": "unknown_rejected",
                       "needs_reedit": "unknown_rejected"}.get(status)
            if not outcome:
                continue
            # a mined photo rejection outranks the generic class
            mined = self.db.execute(
                "SELECT 1 FROM dk_registration_experience "
                "WHERE dkp=? AND event_type='photo_rejected' "
                "LIMIT 1", (dkp,)).fetchone()
            if mined and outcome == "unknown_rejected":
                outcome = "photo_rejected"
            src = "legacy-backfill:2026-12-23"
            self.add_outcome_label(
                dkp, outcome, src, self.now[:10],
                ["photo"] if outcome == "photo_rejected" else
                ["moderation_removed_no_reason"] if outcome ==
                "deleted_unknown" else
                ["unknown"] if outcome == "unknown_rejected"
                else [])
            explicit[outcome] = explicit.get(outcome, 0) + 1
        return {"scoreless_filled": filled, "explicit": explicit}

    def build_coverage(self):
        counts = {}
        for dkp, status in self.live.items():
            pid, photo_id, score = self.score_of(dkp)
            if pid is None:
                sstat = "unscored_no_match"
            elif score is None:
                sstat = "unscored_no_basalam_photo"
            else:
                sstat = "scored"
            counts[sstat] = counts.get(sstat, 0) + 1
            outcomes = self.db.execute(
                "SELECT COUNT(*) FROM photo_outcomes WHERE dkp=?",
                (dkp,)).fetchone()[0]
            experience = self.db.execute(
                "SELECT COUNT(*) FROM dk_registration_experience "
                "WHERE dkp=? AND deleted_at IS NULL",
                (dkp,)).fetchone()[0]
            self.db.execute(
                """INSERT INTO dk_registration_coverage
                   (dkp,pid,photo_id,score,scorer_version,threshold,
                    score_status,panel_status,outcome_rows,
                    experience_rows,source,updated_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(dkp) DO UPDATE SET
                     pid=excluded.pid, photo_id=excluded.photo_id,
                     score=excluded.score,
                     scorer_version=excluded.scorer_version,
                     threshold=excluded.threshold,
                     score_status=excluded.score_status,
                     panel_status=excluded.panel_status,
                     outcome_rows=excluded.outcome_rows,
                     experience_rows=excluded.experience_rows,
                     source=excluded.source,
                     updated_at=excluded.updated_at,
                     deleted_at=NULL""",
                (dkp, pid, photo_id, score,
                 self.version if score is not None else None,
                 self.threshold if score is not None else None,
                 sstat, status, outcomes, experience,
                 "legacy-backfill:2026-12-23", self.now))
            if score is not None:
                self.add(dkp, "score_recorded",
                         "legacy-backfill:2026-12-23:score",
                         reason=(f"best Basalam photo {photo_id} "
                                 f"score {score:.4f} "
                                 f"({self.version}, threshold "
                                 f"{self.threshold})"),
                         event_at=self.now[:10])
        # soft-delete coverage rows for products no longer live
        self.db.execute(
            """UPDATE dk_registration_coverage
               SET deleted_at=?, deleted_reason='dk no longer live',
                   deleted_by='muse-main'
               WHERE deleted_at IS NULL AND dkp NOT IN
                 (SELECT dkp FROM dk_products
                  WHERE deleted_at IS NULL)""", (self.now,))
        return counts


def snapshot(db):
    q = lambda sql: db.execute(sql).fetchone()[0]
    return {
        "dk_live": q("SELECT COUNT(*) FROM dk_products "
                     "WHERE deleted_at IS NULL"),
        "matches": q("SELECT COUNT(*) FROM matches "
                     "WHERE deleted_at IS NULL"),
        "photo_outcomes": q("SELECT COUNT(*) FROM photo_outcomes"),
        "photo_outcomes_by": dict(db.execute(
            "SELECT outcome, COUNT(*) FROM photo_outcomes "
            "GROUP BY outcome")),
        "outcome_dkp": q("SELECT COUNT(DISTINCT dkp) "
                         "FROM photo_outcomes"),
        "scoreless_outcomes": q("SELECT COUNT(*) FROM photo_outcomes "
                                "WHERE score IS NULL"),
    }


def run(db, repo, now):
    ensure_schema(db)
    before = snapshot(db)
    miner = Miner(db, repo, now)
    miner.mine_status_history()
    miner.mine_rejection_reasons()
    miner.mine_actions()
    miner.mine_duplicate_cases()
    miner.mine_park_tags()
    miner.mine_existing_outcomes()
    miner.mine_panel_review_json()
    md = miner.mine_markdown()
    filled = miner.fill_outcomes()
    coverage = miner.build_coverage()
    db.commit()
    after = snapshot(db)
    exp_by = dict(db.execute(
        "SELECT event_type, COUNT(*) FROM dk_registration_experience "
        "WHERE deleted_at IS NULL GROUP BY event_type"))
    exp_dkp = db.execute(
        "SELECT COUNT(DISTINCT dkp) FROM dk_registration_experience "
        "WHERE deleted_at IS NULL").fetchone()[0]
    photo_dkp = db.execute(
        "SELECT COUNT(DISTINCT dkp) FROM dk_registration_experience "
        "WHERE event_type='photo_rejected' AND deleted_at IS NULL"
    ).fetchone()[0]
    no_evidence = db.execute(
        """SELECT COUNT(*) FROM dk_products dk
           WHERE dk.deleted_at IS NULL AND NOT EXISTS(
             SELECT 1 FROM dk_registration_experience e
             WHERE e.dkp=dk.dkp AND e.event_type NOT IN
               ('score_recorded') AND e.deleted_at IS NULL)"""
    ).fetchone()[0]
    return {"before": before, "after": after, "markdown": md,
            "experience_added": miner.added,
            "outcome_labels_added": miner.outcome_added,
            "filled": filled, "coverage": coverage,
            "experience_by_event": exp_by,
            "experience_dkp": exp_dkp,
            "photo_rejected_dkp": photo_dkp,
            "dk_without_experience_evidence": no_evidence}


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
        db = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        db2 = sqlite3.connect(":memory:")
        db.backup(db2)
        db.close()
        db = db2
    else:
        db = sqlite3.connect(args.db)
    result = run(db, Path(args.repo), now)
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if args.report:
        Path(args.report).write_text(
            json.dumps(result, ensure_ascii=False, indent=1),
            encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
