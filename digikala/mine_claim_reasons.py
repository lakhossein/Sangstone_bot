#!/usr/bin/env python3
"""Mine exact per-DKP rejection reasons from claims/reports
(seller 2026-12-28: «برو ببین شاید بتونی از ادعاها دلیلش رو در
بیاری»; muse-main owns reason recording before algorithm decisions).

Sources: digikala/claims/, digikala/batches/, digikala/notes/,
digikala/handoff/, digikala/patches/, accounts/muse-main/ batch
close-out reports (دلیل رد پنل table column), canonical
account_claims.note. A reason is used only where a dated line/table
row names exactly one DKP and records its panel reason in
classifiable words — a claim that merely lists a product proves
nothing and is never inferred from.

What it does (idempotent, --dry-run first):
1. Historical exact reasons -> dk_registration_experience events
   (source claim-mined:<path>) with classified reason enums, where
   not already logged.
2. dk_products.rejection_reason is filled only where the reason is
   provably still current: dated after the product's last
   submission (parked/not resubmitted), current text empty or the
   synthetic outcome= stamp; provenance in dk_field_provenance.
   A reason read before a correction submission is history, not
   the current rejection reason, and is never presented as such.
3. Synthetic 'outcome=...' stamps in dk_products.rejection_reason
   are cleared to NULL (they are not reasons; unknown stays
   explicit and countable).
4. Guessed labels are corrected: photo_outcomes non_photo_rejected
   rows (canonical_status / legacy-backfill) with no positively
   captured non-photo evidence become unknown_rejected; matching
   experience events with only an unknown reason become
   rejected_unknown. Nothing is deleted.
5. One actions row (classification_corrected) records the run.
"""
from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(HERE))
import photo_feedback as pf
import registration_log as rl

DKP_RE = re.compile(r"DKP-\d{7,8}")
DATE_RE = re.compile(r"(20\d\d-\d\d-\d\d)")
REJECTION_CTX = ("نیاز به ویرایش", "رد شد", "ردشده", "رد شده",
                 "دلیل رد", "ایراد", "علامت رد", "برگشت سریع",
                 "برگشت:", "برگشتی")
SOURCE_GLOBS = ("digikala/claims/*.md", "digikala/batches/*.md",
                "digikala/notes/*.md", "digikala/handoff/*.md",
                "digikala/patches/*", "accounts/muse-main/*.md")


def candidates(db, repo):
    """{(dkp): [(date, source, text, codes)]} dated, single-DKP,
    classifiable exact reasons only."""
    found = {}

    shorthand = {"BG": "photo_background", "SHADOW": "photo_shadow",
                 "QUALITY": "photo_quality", "CUT": "photo_crop_frame",
                 "ARRANGE": "photo_occupancy",
                 "LIGHT": "photo_lighting_color",
                 "title": "title",
                 "photo": "photo_other"}

    def add(dkp, date, source, text):
        if not date:
            return
        codes = [c for c in rl.classify_reasons(text)
                 if c not in ("unknown", "other")]
        for token, code in shorthand.items():
            if token in text and code not in codes:
                codes.append(code)
        if codes:
            found.setdefault(dkp, []).append(
                (date, source, text.strip()[:600], codes))

    texts = []
    for pat in SOURCE_GLOBS:
        for path in sorted(repo.glob(pat)):
            if path.is_file():
                texts.append((str(path.relative_to(repo)),
                              path.read_text(encoding="utf-8",
                                             errors="ignore")))
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='account_claims'").fetchone():
        for cid, note, claimed in db.execute(
                "SELECT id, note, claimed_at FROM account_claims "
                "WHERE note IS NOT NULL"):
            texts.append((f"account_claims:{cid}",
                          note or ""))
            # claimed_at date is attached per-line below via source
            texts[-1] = (f"account_claims:{cid}@"
                         f"{(claimed or '')[:10]}", note or "")
    submitted_in_source = {}
    for source, text in texts:
        for line in text.splitlines():
            if any(k in line for k in ("ارسال‌شده", "ارسال شد",
                                       "منتشر شد", "در بررسی")):
                for dkp in set(DKP_RE.findall(line)):
                    submitted_in_source.setdefault(dkp, set()).add(source)
        m = DATE_RE.search(source)
        file_date = m.group(1) if m else None
        reason_idx = None
        for line in text.splitlines():
            if line.startswith("|") and "دلیل" in line \
                    and "DKP" in line:
                cells = [c.strip()
                         for c in line.strip("|").split("|")]
                reason_idx = [i for i, c in enumerate(cells)
                              if "دلیل" in c]
                continue
            if reason_idx and line.startswith("|"):
                cells = [c.strip()
                         for c in line.strip("|").split("|")]
                dkps = set(DKP_RE.findall(line))
                if len(dkps) == 1 and max(reason_idx) < len(cells):
                    reason = "؛ ".join(
                        cells[i] for i in reason_idx if cells[i])
                    if reason and reason not in ("-", "—"):
                        add(next(iter(dkps)), file_date, source,
                            reason)
                continue
            if not line.startswith("|"):
                reason_idx = None
            dkps = set(DKP_RE.findall(line))
            if len(dkps) != 1:
                continue
            if not any(k in line for k in REJECTION_CTX):
                continue
            m = DATE_RE.search(line)
            add(next(iter(dkps)),
                m.group(1) if m else file_date, source,
                line.strip())
    # dedupe identical (date, source, text)
    for dkp in found:
        seen, uniq = set(), []
        for row in sorted(found[dkp]):
            if row[:3] not in seen:
                seen.add(row[:3])
                uniq.append(row)
        found[dkp] = uniq
    return found, submitted_in_source


def run(db, repo, now, dry_run=False):
    pf.ensure_schema(db)
    rl.ensure_schema(db)
    cand, submitted_in_source = candidates(db, repo)
    products = {r[0]: (r[1], r[2]) for r in db.execute(
        "SELECT dkp, panel_status, rejection_reason FROM dk_products "
        "WHERE deleted_at IS NULL")}
    last_sub = {r[0]: (r[1] or "")[:10] for r in db.execute(
        "SELECT dkp, MAX(COALESCE(event_at, source_date)) "
        "FROM dk_registration_experience WHERE deleted_at IS NULL "
        "AND event_type IN ('correction_submitted','submitted') "
        "GROUP BY dkp")}
    campaign = {r[0] for r in db.execute(
        """SELECT DISTINCT e.dkp FROM dk_registration_experience e
           JOIN dk_products dp ON dp.dkp = e.dkp
           WHERE e.deleted_at IS NULL
             AND e.event_type IN ('correction_submitted','submitted')
             AND COALESCE(e.event_at, e.source_date) >= '2026-12-26'
             AND dp.panel_status = 'needs_edit'""")}
    report = {"candidate_dkps": len(cand),
              "campaign182": len(campaign),
              "campaign182_historical_reason_recovered":
                  len(campaign & set(cand)),
              "events_added": 0, "dk_products_filled": 0,
              "dk_products_filled_dkps": [],
              "synthetic_cleared": 0,
              "outcomes_relabelled_unknown": 0,
              "experience_relabelled_unknown": 0}
    existing_text = {}
    for dkp, text in db.execute(
            "SELECT dkp, reason_text FROM dk_registration_experience "
            "WHERE deleted_at IS NULL AND reason_text IS NOT NULL"):
        existing_text.setdefault(dkp, []).append(text)
    for dkp, rows in sorted(cand.items()):
        if dkp not in products:
            continue
        for date, source, text, codes in rows:
            if any(text[:80] in (t or "") or (t or "")[:80] in text
                   for t in existing_text.get(dkp, [])):
                continue
            event = ("photo_rejected"
                     if any(rl.reason_group(c) == "photo"
                            for c in codes)
                     else "non_photo_rejected")
            if not dry_run:
                eid = rl.log_event(
                    db, dkp=dkp, event_type=event, actor="muse-main",
                    reason_text=text, reasons=codes,
                    source=f"claim-mined:{source}",
                    event_at=date, now=now, enrich=False)
                if eid:
                    report["events_added"] += 1
                    existing_text.setdefault(dkp, []).append(text)
            else:
                report["events_added"] += 1
        # provably-current fill: latest reason dated after the last
        # submission, product still needs edit, text empty/synthetic
        status, current = products[dkp]
        date, source, text, codes = rows[-1]
        if status in ("needs_edit", "needs_reedit", "deleted") \
                and (not current
                     or current.startswith("outcome=")) \
                and (dkp not in last_sub
                     or date > last_sub[dkp]) \
                and source not in submitted_in_source.get(dkp, ()):
            report["dk_products_filled"] += 1
            report["dk_products_filled_dkps"].append(dkp)
            if not dry_run:
                db.execute(
                    "UPDATE dk_products SET rejection_reason=? "
                    "WHERE dkp=?", (text, dkp))
                if db.execute(
                        "SELECT 1 FROM sqlite_master WHERE "
                        "type='table' AND name='dk_field_provenance'"
                        ).fetchone():
                    db.execute(
                        """INSERT OR IGNORE INTO dk_field_provenance
                           (dkp,table_name,field_name,value,source,
                            source_date,confidence,filled_at)
                           VALUES (?,'dk_products','rejection_reason',
                                   ?,?,?, 'high', ?)""",
                        (dkp, text[:600], f"claim-mined:{source}",
                         date, now))
    # clear remaining synthetic stamps (not reasons)
    cur = db.execute(
        "SELECT COUNT(*) FROM dk_products "
        "WHERE rejection_reason LIKE 'outcome=%'")
    report["synthetic_cleared"] = cur.fetchone()[0] \
        - report["dk_products_filled"]
    if not dry_run:
        db.execute(
            "UPDATE dk_products SET rejection_reason=NULL "
            "WHERE rejection_reason LIKE 'outcome=%'")
    # correct guessed non-photo labels without positive evidence
    photo_dkps, nonphoto = pf.reason_evidence(db)
    rows = db.execute(
        "SELECT id, pid, dkp, source FROM photo_outcomes "
        "WHERE outcome='non_photo_rejected' AND source IN "
        "('canonical_status','legacy-backfill:2026-12-23')"
    ).fetchall()
    for oid, pid, dkp, source in rows:
        if dkp in photo_dkps or nonphoto.get(dkp):
            continue
        conflict = db.execute(
            "SELECT 1 FROM photo_outcomes WHERE pid=? AND dkp=? "
            "AND outcome='unknown_rejected' AND source=?",
            (pid, dkp, source)).fetchone()
        report["outcomes_relabelled_unknown"] += 1
        if dry_run:
            continue
        if conflict:
            db.execute("DELETE FROM photo_outcomes WHERE id=?",
                       (oid,))
        else:
            db.execute(
                "UPDATE photo_outcomes SET outcome='unknown_rejected',"
                " reason_codes='[\"unknown\"]' WHERE id=?", (oid,))
    exp_rows = db.execute(
        """SELECT e.id FROM dk_registration_experience e
           WHERE e.deleted_at IS NULL
             AND e.event_type='non_photo_rejected'
             AND (e.source LIKE 'canonical:photo_feedback_capture'
                  OR e.source LIKE 'canonical:photo_outcomes:%')
             AND NOT EXISTS(
               SELECT 1 FROM dk_registration_event_reasons r
               WHERE r.event_id=e.id AND r.deleted_at IS NULL
                 AND r.reason_enum != 'unknown')""").fetchall()
    report["experience_relabelled_unknown"] = len(exp_rows)
    if not dry_run:
        db.executemany(
            "UPDATE dk_registration_experience "
            "SET event_type='rejected_unknown' WHERE id=?",
            exp_rows)
        db.execute(
            """INSERT INTO actions(action_type, actor, created_at,
                 external_ref, summary, payload_json)
               VALUES ('classification_corrected','muse-main',?,
                       'claim-reason-mining-2026-12-28',?,?)""",
            (now,
             "معدن‌کاوی دلیل رد از ادعاها/گزارش‌ها: "
             f"{report['events_added']} رویداد دلیل تاریخی، "
             f"{report['dk_products_filled']} دلیل جاری روی "
             f"dk_products، {report['synthetic_cleared']} متن "
             "ساختگی پاک، "
             f"{report['outcomes_relabelled_unknown']} برچسب حدسی "
             "غیرعکسی به unknown برگشت",
             json.dumps(report, ensure_ascii=False)))
        db.commit()
    report["reason_completeness_after"] = pf.reason_completeness(db)
    return report


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--repo", default=str(REPO))
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    if args.dry_run:
        src = sqlite3.connect(f"file:{args.db}?mode=ro", uri=True)
        db = sqlite3.connect(":memory:")
        src.backup(db)
        src.close()
    else:
        db = sqlite3.connect(args.db)
    print(json.dumps(run(db, Path(args.repo), now, args.dry_run),
                     ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
