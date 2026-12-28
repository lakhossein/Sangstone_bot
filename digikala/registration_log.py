#!/usr/bin/env python3
"""Clean forward registration/correction event log (seller
2026-12-23 02:27 Tehran: «خب حداقل برای اصلاحات جدید این کار رو
انجام بده تا امتیازها تکمیل بشه. دلیل ردها معلوم بشه. دلایل
غیرعکسی هم اهمیت داره. یعنی می‌خوام به غیر از عکس رو هم دلیل براش
ثبت کنی که بعدا روی اون‌ها هم تحلیل انجام بدیم. خلاصه می‌خوام یه
سری لاگ تر و تمیز اضافه کنی که بعدا ازش استفاده کنیم.»).

One append-only, analysis-ready event per correction / submission /
resubmission / review outcome, in canonical
dk_registration_experience (the same table the 2026-12-23 legacy
backfill mined into, so history and future are one log):

  dkp, pid, batch_no, actor (account), event_type, status_before,
  status_after, photo_id + score + scorer_version + threshold,
  event_at, source, confidence, verbatim reason_text, and one row
  per reason in dk_registration_event_reasons with a queryable
  reason_enum. Non-photo reasons are first-class, equal to photo.
  A rejection/deletion/duplicate without a captured reason is
  recorded reason_enum='unknown' explicitly (countable), never
  silently empty; where the panel reason needs the edit wizard the
  event says it awaits reason read. Reasons are never guessed.

Automatic wiring: photo_feedback.capture() (04:00/21:00 snapshots)
logs every newly captured outcome here. Batch bookkeeping calls
log_event() directly for submissions/corrections (see
digikala/REGISTRATION-LOG.md). Both accounts log identically.

Analysis views:
  v_registration_rejections_by_reason  (month x reason_enum)
  v_registration_events_by_batch_actor (batch/account x event)
  v_registration_score_by_outcome      (score distribution incl.
                                        non-photo rejections)
Backfill rows carry source 'legacy-%' / 'canonical:%' and new events
'registration-log:%' / 'canonical:photo_feedback_capture', so views
can separate mined history from live logging without double-count:
each real-world event is one row (dedupe_key), reasons are child
rows of that row.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone

# reason taxonomy: value -> (label_fa, keywords in verbatim text)
REASON_TAXONOMY = {
    "photo_main": ("عکس اصلی", ["عکس اصلی"]),
    "photo_album": ("عکس آلبوم", ["آلبوم", "نماد اسلامی",
                                   "تصاویر آلبوم با عکس اصلی متفاوت"]),
    "photo_background": ("پس‌زمینه عکس",
                         ["پس‌زمینه", "پس زمینه", "لکه"]),
    "photo_shadow": ("سایه عکس", ["سایه"]),
    "photo_crop_frame": ("برش/قاب عکس",
                         ["برش", "کادر", "قاب عکس", "بریده",
                          "خارج از کادر", "چیدمان", "وسط قاب",
                          "درصد قاب"]),
    "photo_unit_count": ("تعداد واحد در عکس",
                         ["تعداد با عنوان", "مغایرت تعداد",
                          "عکس چندتایی", "عکس ریسه", "دوتایی در آلبوم",
                          "تعداد واحد",
                          "تعداد قرار داده شده در عکس اصلی",
                          "چند عددی فروخته می‌شود",
                          "تعداد دقیق آن در انتهای عنوان"]),
    "photo_hand_model": ("دست/مدل در عکس",
                         ["دست در عکس", "روی دست", "انگشت", "مدلینگ",
                          "روی مچ"]),
    "photo_text_watermark": ("متن/واترمارک عکس",
                             ["واترمارک", "متن روی عکس", "لوگو در عکس"]),
    "photo_quality": ("کیفیت/نور عکس",
                      ["کیفیت عکس", "وضوح", "تار", "رزولوشن",
                       "نور عکس", "بازتاب", "هاله", "دوربری"]),
    "photo_other": ("عکس (سایر)", ["مرحلهٔ عکس", "مرحله عکس",
                                   "علامت رد در عکس", "ایراد عکس",
                                   "مشکل عکس"]),
    "title": ("عنوان", ["عنوان"]),
    "description": ("شرح/توضیحات", ["شرح", "توضیحات"]),
    "category": ("دسته‌بندی", ["دسته‌بندی", "دسته کالا", "دستهٔ",
                               "دسته رد", "نوع کالا"]),
    "brand": ("برند/اصل", ["برند", "غیراصل", "اصل/متفرقه",
                           "متفرقه", "کشور مبدا", "مبدأ", "مبدا"]),
    "attributes_specs": ("مشخصات/ویژگی‌ها",
                         ["مشخصات", "جنس", "ویژگی", "فیلد"]),
    "dimensions_weight": ("ابعاد/وزن", ["ابعاد", "وزن", "سانتیمتر",
                                        "میلیمتر"]),
    "prohibited_approved_price": ("ممنوعه/قیمت مصوب",
                                  ["ممنوعه", "قیمت مصوب"]),
    "duplicate": ("تکراری", ["تکراری"]),
    "price_reference": ("قیمت/قیمت مرجع",
                        ["قیمت مرجع", "بازه قیمت", "قیمت فروش"]),
    "stock": ("موجودی", ["موجودی"]),
    "sales_unit_pack": ("واحد فروش/پک",
                        ["واحد فروش", "پک", "بسته‌بندی فروش",
                         "بدون زنجیر", "همراه زنجیر"]),
    "ring_size": ("سایز انگشتر", ["سایز انگشتر", "سایز نامعلوم"]),
    "moderation_deleted": ("حذف ممیزی", ["حذف ممیزی", "حذف‌شدهٔ ممیزی",
                                         "moderation"]),
    "unknown": ("نامشخص", []),
}
PHOTO_REASONS = {k for k in REASON_TAXONOMY if k.startswith("photo_")}

EXTRA_COLUMNS = [
    ("batch_no", "INTEGER"), ("actor", "TEXT"),
    ("status_before", "TEXT"), ("status_after", "TEXT"),
]

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS dk_registration_event_reasons(
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL
    REFERENCES dk_registration_experience(id),
  dkp TEXT NOT NULL,
  reason_enum TEXT NOT NULL,
  reason_text TEXT,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT,
  UNIQUE(event_id, reason_enum));
CREATE INDEX IF NOT EXISTS idx_dk_reg_reasons_enum
  ON dk_registration_event_reasons(reason_enum, dkp);
CREATE VIEW IF NOT EXISTS v_registration_rejections_by_reason AS
  SELECT substr(e.event_at,1,7) AS month, r.reason_enum,
         COUNT(DISTINCT e.id) AS events,
         COUNT(DISTINCT e.dkp) AS products
  FROM dk_registration_experience e
  JOIN dk_registration_event_reasons r ON r.event_id = e.id
  WHERE e.deleted_at IS NULL AND r.deleted_at IS NULL
    AND e.event_type IN ('photo_rejected','non_photo_rejected',
                         'rejected_unknown','blocked','photo_parked',
                         'parked','deleted','duplicate')
  GROUP BY month, r.reason_enum;
CREATE VIEW IF NOT EXISTS v_registration_events_by_batch_actor AS
  SELECT batch_no, actor, event_type, COUNT(*) AS events,
         COUNT(DISTINCT dkp) AS products
  FROM dk_registration_experience
  WHERE deleted_at IS NULL
  GROUP BY batch_no, actor, event_type;
CREATE VIEW IF NOT EXISTS v_registration_score_by_outcome AS
  SELECT event_type, COUNT(*) AS events,
         COUNT(score) AS scored,
         ROUND(AVG(score),4) AS avg_score,
         ROUND(MIN(score),4) AS min_score,
         ROUND(MAX(score),4) AS max_score,
         SUM(CASE WHEN score >= threshold THEN 1 ELSE 0 END)
           AS above_threshold
  FROM dk_registration_experience
  WHERE deleted_at IS NULL
  GROUP BY event_type;
"""


def _triggers(table, column, domain):
    out = []
    for op in ("insert", "update"):
        when = (f"BEFORE INSERT ON \"{table}\"" if op == "insert"
                else f"BEFORE UPDATE OF \"{column}\" ON \"{table}\"")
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
    """Idempotent: taxonomy registry + reasons table + views +
    extra event columns. Safe on a DB without the backfill tables
    only if dk_registration_experience exists; creates it via the
    backfill schema when missing."""
    db.executescript("""
    CREATE TABLE IF NOT EXISTS enum_registry(domain TEXT NOT NULL,
      value TEXT NOT NULL, label_fa TEXT NOT NULL, description TEXT,
      sort_order INTEGER NOT NULL DEFAULT 0,
      active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(domain,value));
    CREATE TABLE IF NOT EXISTS enum_columns(table_name TEXT NOT NULL,
      column_name TEXT NOT NULL, domain TEXT NOT NULL,
      kind TEXT NOT NULL, enum_column TEXT, notes TEXT,
      PRIMARY KEY(table_name,column_name));""")
    if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='dk_registration_experience'").fetchone():
        import backfill_legacy_experience as bf
        bf.ensure_schema(db)
    cols = {r[1] for r in db.execute(
        "PRAGMA table_info(dk_registration_experience)")}
    for name, typ in EXTRA_COLUMNS:
        if name not in cols:
            db.execute(f"ALTER TABLE dk_registration_experience "
                       f"ADD COLUMN {name} {typ}")
    db.executescript(SCHEMA_SQL)
    for i, (value, (label, _kw)) in enumerate(
            REASON_TAXONOMY.items()):
        db.execute(
            "INSERT OR IGNORE INTO enum_registry"
            "(domain,value,label_fa,description,sort_order,active) "
            "VALUES ('registration_reason',?,?,?,?,1)",
            (value, label,
             "registration/correction log reason taxonomy "
             "2026-12-23", i))
    for stmt in _triggers("dk_registration_event_reasons",
                          "reason_enum", "registration_reason"):
        db.execute(stmt)
    db.execute(
        "INSERT OR IGNORE INTO enum_columns"
        "(table_name,column_name,domain,kind,enum_column,notes) "
        "VALUES ('dk_registration_event_reasons','reason_enum',"
        "'registration_reason','converted',NULL,"
        "'clean codes; trigger-validated against enum_registry')")
    db.commit()


def classify_reasons(text):
    """All taxonomy reasons evidenced by verbatim text (multi-reason
    preserved). No evidence -> ['unknown'], never a guess."""
    t = text or ""
    found = [value for value, (_label, kws) in REASON_TAXONOMY.items()
             if value != "unknown" and any(k in t for k in kws)]
    # generic photo mention with rejection context but no specific
    # photo sub-reason
    if not any(v in PHOTO_REASONS for v in found) and "عکس" in t \
            and any(k in t for k in ("رد", "ایراد", "مشکل", "مسدود",
                                      "نیاز به ویرایش", "علامت")):
        found.append("photo_other")
    return found or ["unknown"]


def _dedupe_key(dkp, event, source, event_at, reason):
    raw = "|".join([dkp, event, source, event_at or "",
                    (reason or "")[:200]])
    return hashlib.sha256(raw.encode()).hexdigest()


def log_event(db, *, dkp, event_type, actor=None, batch_no=None,
              status_before=None, status_after=None, reason_text=None,
              reasons=None, source="registration-log:manual",
              event_at=None, confidence="high", now=None,
              enrich=True):
    """Append one clean event + its reason rows. Idempotent on
    (dkp,event,source,event_at,reason). Returns event id or None if
    the identical event already exists. Score/photo are resolved
    from the certain match's best Basalam photo when not supplied
    via reason_text; unmatched products log pid/score as NULL —
    never guessed."""
    ensure_schema(db)
    now = now or datetime.now(timezone.utc).isoformat(
        timespec="seconds")
    event_at = event_at or now[:10]
    pid = photo_id = score = version = threshold = None
    row = db.execute(
        "SELECT basalam_pid FROM matches WHERE dkp=? "
        "AND deleted_at IS NULL", (dkp,)).fetchone() \
        if db.execute("SELECT 1 FROM sqlite_master WHERE "
                      "type='table' AND name='matches'").fetchone() \
        else None
    if row:
        pid = row[0]
        main_cols = {r[1] for r in db.execute(
            "PRAGMA table_info(basalam_product_main_photo)")}
        score_col = "score_a" if "score_a" in main_cols else "score"
        best = db.execute(
            f"SELECT photo_id, COALESCE({score_col}, score) "
            "FROM basalam_product_main_photo "
            "WHERE pid=?", (pid,)).fetchone() if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND "
            "name='basalam_product_main_photo'").fetchone() else None
        if best:
            photo_id, score = best
            cfg = db.execute(
                "SELECT scorer_version, threshold FROM "
                "photo_scoring_config WHERE id=1").fetchone() \
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' "
                    "AND name='photo_scoring_config'").fetchone() \
                else None
            version, threshold = cfg or ("photo-score-v1", 0.65)
    if reasons is None:
        reasons = classify_reasons(reason_text) if reason_text \
            else (["unknown"] if event_type in (
                "photo_rejected", "non_photo_rejected",
                "rejected_unknown", "blocked", "photo_parked",
                "parked", "deleted", "duplicate") else [])
    for r in reasons:
        if r not in REASON_TAXONOMY:
            raise ValueError(f"unregistered reason_enum: {r}")
    key = _dedupe_key(dkp, event_type, source, event_at, reason_text)
    cur = db.execute(
        """INSERT OR IGNORE INTO dk_registration_experience
           (dkp,pid,event_type,reason_text,reason_codes,photo_id,
            score,scorer_version,threshold,event_at,source,
            source_date,confidence,dedupe_key,captured_at,
            batch_no,actor,status_before,status_after)
           VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
        (dkp, pid, event_type, reason_text,
         json.dumps(reasons, ensure_ascii=False), photo_id, score,
         version, threshold, event_at, source, event_at, confidence,
         key, now, batch_no, actor, status_before, status_after))
    if not cur.rowcount:
        return None
    event_id = cur.lastrowid
    for r in reasons:
        db.execute(
            """INSERT OR IGNORE INTO dk_registration_event_reasons
               (event_id,dkp,reason_enum,reason_text,source,
                created_at) VALUES (?,?,?,?,?,?)""",
            (event_id, dkp, r, reason_text, source, now))
    # Enrich canonical in the same transaction (seller 2026-12-23:
    # «با لاگ‌ها باید اطلاعات دیتابیس رو غنی کنی»): a captured
    # rejection reason updates dk_products.rejection_reason (enum
    # trigger syncs _enum) and empty outcome reason_codes, so the
    # fields and the log can never diverge again. The unknown
    # placeholder never overwrites a real reason.
    if enrich and reason_text \
            and not reason_text.startswith("outcome=") \
            and "هنوز خوانده نشده" not in reason_text \
            and "آن را ویرایش کنید" not in reason_text \
            and event_type in ("photo_rejected",
                               "non_photo_rejected",
                               "rejected_unknown", "deleted",
                               "duplicate", "blocked"):
        if db.execute("SELECT 1 FROM sqlite_master WHERE "
                      "type='table' AND name='dk_products'"
                      ).fetchone() and "rejection_reason" in {
                r[1] for r in db.execute(
                    "PRAGMA table_info(dk_products)")}:
            db.execute(
                "UPDATE dk_products SET rejection_reason=? "
                "WHERE dkp=? AND (rejection_reason IS NULL OR "
                "rejection_reason='' OR ? IN "
                "('needs_edit','needs_reedit','deleted',"
                "'duplicate'))",
                (reason_text[:600], dkp, status_after))
        if reasons and db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' "
                "AND name='photo_outcomes'").fetchone():
            db.execute(
                "UPDATE photo_outcomes SET reason_codes=? "
                "WHERE dkp=? AND (reason_codes IS NULL OR "
                "reason_codes='[]')",
                (json.dumps(reasons, ensure_ascii=False), dkp))
    db.commit()
    return event_id


def backfill_reason_rows(db, now=None):
    """Child reason rows for every existing experience event that
    lacks them (mined history included), classified from its
    verbatim reason_text; rejection-like events without evidence
    get explicit 'unknown'. Also fills photo_outcomes.reason_codes
    '[]' where a classified reason is now known. Idempotent."""
    ensure_schema(db)
    now = now or datetime.now(timezone.utc).isoformat(
        timespec="seconds")
    added = {}
    for eid, dkp, event, reason, source in db.execute(
            """SELECT e.id, e.dkp, e.event_type, e.reason_text,
                      e.source FROM dk_registration_experience e
               WHERE e.deleted_at IS NULL AND NOT EXISTS(
                 SELECT 1 FROM dk_registration_event_reasons r
                 WHERE r.event_id=e.id)""").fetchall():
        if event in ("submitted", "correction_submitted",
                     "approved", "in_review", "score_recorded"):
            reasons = classify_reasons(reason) \
                if reason and "→" not in reason else []
            reasons = [r for r in reasons if r != "unknown"]
        else:
            reasons = classify_reasons(reason)
            if event == "photo_rejected" and not any(
                    r in PHOTO_REASONS for r in reasons):
                reasons = ["photo_other"]
            if event == "duplicate" and "duplicate" not in reasons:
                reasons.append("duplicate")
            if event == "deleted" and reasons == ["unknown"]:
                reasons = ["unknown"]  # unread deletion stays unknown
        for r in reasons:
            cur = db.execute(
                """INSERT OR IGNORE INTO
                   dk_registration_event_reasons
                   (event_id,dkp,reason_enum,reason_text,source,
                    created_at) VALUES (?,?,?,?,?,?)""",
                (eid, dkp, r, reason, source, now))
            if cur.rowcount:
                added[r] = added.get(r, 0) + 1
    # photo_outcomes '[]' -> classified codes where known
    filled = 0
    for oid, dkp, outcome in db.execute(
            "SELECT id, dkp, outcome FROM photo_outcomes "
            "WHERE (reason_codes IS NULL OR reason_codes='[]') "
            "AND dkp IS NOT NULL").fetchall():
        codes = [r[0] for r in db.execute(
            """SELECT DISTINCT r.reason_enum
               FROM dk_registration_event_reasons r
               JOIN dk_registration_experience e ON e.id=r.event_id
               WHERE r.dkp=? AND r.reason_enum!='unknown'
                 AND e.event_type IN ('photo_rejected',
                   'non_photo_rejected','rejected_unknown')
               ORDER BY r.reason_enum""", (dkp,))]
        if codes:
            db.execute("UPDATE photo_outcomes SET reason_codes=? "
                       "WHERE id=?",
                       (json.dumps(codes, ensure_ascii=False), oid))
            filled += 1
    db.commit()
    return {"reason_rows_added": added,
            "outcome_reason_codes_filled": filled}


if __name__ == "__main__":
    import argparse
    from pathlib import Path
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--backfill-reasons", action="store_true")
    args = ap.parse_args()
    db = sqlite3.connect(args.db)
    ensure_schema(db)
    if args.backfill_reasons:
        print(json.dumps(backfill_reason_rows(db),
                         ensure_ascii=False, indent=1))
    else:
        print(json.dumps({
            "rejections_by_reason": db.execute(
                "SELECT * FROM v_registration_rejections_by_reason "
                "ORDER BY month, events DESC").fetchall(),
            "score_by_outcome": db.execute(
                "SELECT * FROM v_registration_score_by_outcome"
            ).fetchall()}, ensure_ascii=False, indent=1,
            default=str))
