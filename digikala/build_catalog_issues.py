"""Build a searchable SQLite catalog with approved per-account issue logs."""
import argparse
import re
from pathlib import Path
import sqlite3
from migrate_catalog_issues import migrate as migrate_reported_issues

ROOT = Path(__file__).resolve().parent.parent


fields={
 'title':'TITLE_FORMAT','persian_title':'TITLE_FORMAT','description':'DESCRIPTION_CONTENT',
 'category':'CATEGORY_MISMATCH','main_photo':'PHOTO_SOURCE_MISSING','photo':'PHOTO_SOURCE_MISSING',
 'album_photo':'PHOTO_ALBUM','generic_id':'ATTRIBUTE_IDENTIFIER','general_mefa_id':'ATTRIBUTE_IDENTIFIER',
 'brand_origin':'ATTRIBUTE_ORIGIN','origin':'ATTRIBUTE_ORIGIN','material':'ATTRIBUTE_MATERIAL',
 'dimensions':'ATTRIBUTE_DIMENSIONS','attribute:dimensions':'ATTRIBUTE_DIMENSIONS',
 'attribute:general_mefa_id':'ATTRIBUTE_IDENTIFIER','model':'TITLE_FORMAT',
 'specifications':'ATTRIBUTE_OTHER','attributes':'ATTRIBUTE_OTHER','source_match':'SOURCE_NO_MATCH'
}
patterns=[
 ('PHOTO_BACKGROUND',r'پس.زمینه.*(?:لکه|یکدست|کثیف)|لکه.*(?:عکس|زمینه)|زمینه.*یکدست'),
 ('PHOTO_SHADOW',r'سایه(?:.روشن|[ٔ‌ ]+(?:تماس|چسبیده|شدید))|نور یکنواخت لازم'),
 ('PHOTO_COLOR',r'نورپردازی.*تغییر رنگ|تغییر رنگ.*نور|رنگ سوخته'),
 ('PHOTO_CROP',r'بریده|خارج(?: از)? کادر'),
 ('PHOTO_MASK',r'دوربری.*دندانه|دندانه|ناصافی لبه'),
 ('PHOTO_LAYOUT',r'چیدمان.*(?:نادرست|ایراد)|شی[ءئ] اضافی'),
 ('PHOTO_COUNT',r'تعداد.*(?:مغایر|نامشخص|ابهام)|ابهام تعداد'),
 ('SOURCE_LOW_STOCK',r'حداقل موجودی.*(?:نمی.رسد|نرسید)|موجودی (?:ناکافی|پایین|کمتر از)|لغو.*موجودی'),
 ('SOURCE_NO_MATCH',r'همتای دقیق.*لازم|تطبیق.*احراز نشد|رد تناظر|منبع.*هم.?هویت.*نیست'),
 ('ATTRIBUTE_DIMENSIONS',r'ابعاد قبلی|واحد پیش.فرض|ابعاد ندارد|اندازه.ٔ? دقیق'),
 ('ATTRIBUTE_ORIGIN',r'مبدأ برند|مبدا برند|کشور سازنده'),
 ('ATTRIBUTE_IDENTIFIER',r'شناسه[ٔ ]+عمومی|شناسه[ٔ ]+دقیق'),
 ('ATTRIBUTE_MATERIAL',r'جنس واقعی|جنس.*تأیید نشد'),
 ('DUPLICATE_PRODUCT',r'کالای تکراری|ثبت تکراری'),
]
def import_legacy(db, root):
    # Preserve prior append-only records without modifying any source log.
    schemas = sorted((root / "accounts").glob("*/remediation-history.sql"))
    if not schemas:
        return
    for path in schemas:
        db.executescript(path.read_text(encoding="utf-8"))
        logs = [p for p in path.parent.glob("*.sql")
                if p.name.startswith(("remediation-baseline", "remediation-batch", "remediation-2026", "status-", "photo-prep-batch"))]
        logs.sort(key=lambda p: (1 if "baseline" in p.name else 2 if "batch-001" in p.name else 4 if "status-" in p.name else 3, p.name))
        for log in logs:
            try:
                db.executescript(log.read_text(encoding="utf-8"))
            except sqlite3.Error as exc:
                raise RuntimeError(f"{log.relative_to(root)}: {exc}") from exc
    records = db.execute("""
        SELECT e.event_id,a.dkp,a.draft_id,a.actor,e.observed_on,e.observed_at,
               e.event_type,e.field_name,e.moderation_reason,e.note,
               COALESCE(e.evidence_ref,a.claim_ref)
        FROM remediation_events e JOIN remediation_attempts a USING(attempt_id)
        WHERE e.event_type IN ('rejection','blocker') AND NOT EXISTS (
            SELECT 1 FROM catalog_issues i
            WHERE i.actor=a.actor AND i.source_event_id=e.event_id
              AND i.kind=e.event_type AND i.legacy=0)
        ORDER BY e.event_id
    """).fetchall()
    for ev,dkp,draft,actor,day,ts,kind,field,reason,note,ref in records:
        detail = "؛ ".join(x.strip() for x in (reason,note) if x and x.strip())
        detected = {code for code,pattern in patterns if re.search(pattern,detail)}
        f = fields.get(field)
        if f and (f != "PHOTO_SOURCE_MISSING" or (
                kind == "blocker" and not detected & {"SOURCE_NO_MATCH","SOURCE_LOW_STOCK"})):
            detected.add(f)
        if not detected:
            detected = ({'PHOTO_REVIEW_UNSPECIFIED'} if kind=='rejection' and field in {'main_photo','photo'}
                        else {'LEGACY_UNCLASSIFIED'})
        evidence = ref or "Historical remediation event: " + ev
        if evidence.startswith("http") and ("?" in evidence or "@" in evidence):
            evidence = "Historical remediation event: " + ev
        for code in sorted(detected):
            db.execute("""INSERT INTO catalog_issues(
                  issue_id,dkp,draft_id,code,kind,actor,observed_on,observed_at,
                  field_name,detail,evidence_ref,source_event_id,legacy)
                VALUES(?,?,?,?,?,?,?,?,?,?,?,?,1) ON CONFLICT DO NOTHING""",
                (ev + ":" + code,dkp,draft,code,kind,actor,day,ts,field,
                 detail or "Historical event recorded without a detailed reason.",
                 evidence,ev))
    db.execute("""DELETE FROM catalog_issues AS placeholder
        WHERE placeholder.legacy=1 AND placeholder.code='LEGACY_UNCLASSIFIED'
          AND EXISTS (SELECT 1 FROM catalog_issues c
                      WHERE c.actor=placeholder.actor AND c.kind=placeholder.kind
                        AND c.source_event_id=placeholder.source_event_id
                        AND c.code<>'LEGACY_UNCLASSIFIED')""")
    db.commit()


def load_direct_issue_logs(db, root):
    for log in sorted((root / "accounts").glob("*/issues-*.sql")):
        try:
            db.executescript(log.read_text(encoding="utf-8"))
        except sqlite3.Error as exc:
            raise RuntimeError(f"{log.relative_to(root)}: {exc}") from exc


def assemble(root=ROOT):
    db = sqlite3.connect(":memory:")
    for base in ("digikala/products.sql", "digikala/catalog-issues-schema.sql"):
        db.executescript((root / base).read_text(encoding="utf-8"))
    load_direct_issue_logs(db, root)
    import_legacy(db, root)
    with db:
        migrate_reported_issues(db, root)
    if db.execute("PRAGMA foreign_key_check").fetchall():
        raise RuntimeError("Invalid SQLite foreign key in catalog database")
    if db.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise RuntimeError("SQLite catalog failed integrity check")
    return db


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New SQLite file; refuses to overwrite")
    args = parser.parse_args()
    db = assemble()
    with args.output.open("xb"):
        pass
    try:
        with sqlite3.connect(args.output) as target:
            db.backup(target)
    except BaseException:
        args.output.unlink(missing_ok=True)
        raise
    finally:
        db.close()


if __name__ == "__main__":
    main()
