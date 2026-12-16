"""Add legacy issue records to an existing SQLite catalog, without changing source tables."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
import sqlite3

ROOT = Path(__file__).resolve().parent.parent
FROZEN_DATE = "2026-12-16"
DKP = re.compile(r"(?i)\bDKP-\d+\b")
DATE = re.compile(r"\b20\d\d-\d\d-\d\d\b")
DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")

PARK = {
    "bulk_pile": "PHOTO_SOURCE_MISSING", "contact_shadow": "PHOTO_SHADOW",
    "count_mismatch": "PHOTO_COUNT", "cropped": "PHOTO_CROP",
    "hand": "PHOTO_LAYOUT", "no_photo": "PHOTO_SOURCE_MISSING",
    "pale_collapse": "PHOTO_MASK", "single_bead_no_angle": "PHOTO_SOURCE_MISSING",
    "stand_box_text": "PHOTO_LAYOUT", "too_small_source": "PHOTO_SOURCE_MISSING",
    "unmatched": "SOURCE_NO_MATCH",
}
RULES = {
    "PHOTO_BACKGROUND": r"پس زمینه.{0,30}(?:لکه|کثیف|نا ?یکدست|طرح)|لکه|کثیفی",
    "PHOTO_SHADOW": r"سایه|نورپردازی|نور نامناسب",
    "PHOTO_COLOR": r"تغییر رنگ|رنگ سوخته",
    "PHOTO_CROP": r"بریده ?شدن|بریده شده|خارج(?: از)? کادر|بخش.{0,18}بریده",
    "PHOTO_MASK": r"دوربری|دندانه|هاله|محو شدن لبه",
    "PHOTO_LAYOUT": r"چیدمان|دست عکاس|شی[ءئ] اضافی|روی دست|روی مچ",
    "PHOTO_COUNT": r"تعداد.{0,26}(?:مغایرت|متفاوت|ناسازگار)|عکس چندتایی",
    "PHOTO_ALBUM": r"ناهماهنگی آلبوم|مغایرت آلبوم|تصاویر آلبوم.{0,40}متفاوت",
    "PHOTO_SOURCE_MISSING": r"پارک عکسی|نداشتن عکس|بدون عکس|عکس باسلام.{0,20}(?:نیست|ندارد)|بدون زاویه|عکس (?:جدید|اصلی).{0,14}لازم|فقط عکس روی دست",
    "TITLE_FORMAT": r"^عنوان[ :：]|عنوان فارسی.{0,35}(?:ناقص|خطا|اشتباه|نادرست)|قالب عنوان",
    "DESCRIPTION_CONTENT": r"توضیحات.{0,35}(?:ناقص|خطا|رد شد|نادرست)|شرح.{0,20}(?:ناقص|غلط|گمراه)",
    "CATEGORY_MISMATCH": r"^دسته ?بندی[ :(：]|دسته ?بندی.{0,30}(?:رد|اشتباه|نادرست|صحیح نیست)|دسته(?: بندی)? پیشنهادی",
    "ATTRIBUTE_DIMENSIONS": r"ابعاد|ضخامت|واحد پیش فرض",
    "ATTRIBUTE_ORIGIN": r"(?:مبدا|مبدأ) برند|کشور سازنده",
    "ATTRIBUTE_IDENTIFIER": r"شناسه عمومی|شناسه اختصاصی",
    "ATTRIBUTE_MATERIAL": r"جنس.{0,20}(?:مشخص نیست|مغایرت|نادرست)",
    "ATTRIBUTE_OTHER": r"^مشخصات[ :：]|(?:کالای|نشان) غیراصل|اصالت کالا|موارد انتخاب شده نادرست",
    "SOURCE_NO_MATCH": r"بی ?تطبیق|(?:بدون|فاقد) رکورد همتا|(?:بدون|فاقد) همتای",
    "SOURCE_LOW_STOCK": r"لغو موجودی|موجودی.{0,20}(?:ناکافی|کمتر از|۳ یا کمتر|3 یا کمتر)",
    "DUPLICATE_PRODUCT": r"ثبت تکراری|کالای تکراری",
}


def codes_for(text):
    text = text.translate(DIGITS).replace("\u200c", " ")
    # A red stage alone does not establish a separate reason.
    codes = {code for code, expr in RULES.items() if re.search(expr, text)}
    if "ATTRIBUTE_DIMENSIONS" in codes and re.match(r"^مشخصات", text):
        codes.discard("ATTRIBUTE_OTHER")
        if "موارد انتخاب شده نادرست" in text:
            codes.add("ATTRIBUTE_OTHER")
    if "PHOTO_COLOR" in codes and re.search(r"نورپردازی.{0,20}تغییر رنگ", text):
        if not re.search(r"سایه|نور نامناسب", text):
            codes.discard("PHOTO_SHADOW")
    return codes


def clean(text):
    # Existing public reports are retained as evidence, not copied with link query strings.
    text = re.sub(r"(https?://[^\s?<>]+)\?[^\s<>]+", r"\1", text)
    return " ".join(text.split()).strip(" |")


def date_for(name):
    match = DATE.search(name)
    return match.group() if match else None


def migrate(db, root=ROOT):
    if not db.execute("PRAGMA foreign_keys").fetchone()[0]:
        raise RuntimeError("Enable SQLite foreign keys before migration")
    stats = Counter()
    seen = set()

    def add(source, actor, kind, day, dkp, draft, detail, codes=(), suffix=""):
        if not detail or not (dkp or draft):
            return
        detail = clean(detail)
        key = (source, None if source=="digikala/products.sql" and draft else dkp, draft, kind, suffix or detail)
        if key in seen:
            return
        seen.add(key)
        if not day:
            day = FROZEN_DATE
            detail += " [تاریخ مشاهده نامشخص؛ تاریخ آرشیو ثبت شده است.]"
        event = "legacy:" + hashlib.sha256(json.dumps(key, ensure_ascii=False).encode()).hexdigest()[:32]
        for code in sorted(set(codes) or codes_for(detail) or {"LEGACY_UNCLASSIFIED"}):
            result = db.execute("""INSERT INTO catalog_issues
              (issue_id,dkp,draft_id,code,kind,actor,observed_on,detail,evidence_ref,source_event_id,legacy)
              VALUES (?,?,?,?,?,?,?,?,?,?,1) ON CONFLICT DO NOTHING""",
              (event+":"+code,dkp,draft,code,kind,actor,day,detail,source,event))
            stats["added"] += result.rowcount
            stats["already present"] += 1-result.rowcount
            stats["observations:"+source.split("/")[0]] += 1

    daily_reasons = set()
    for path in sorted((root/"accounts").glob("*/daily-status-*.md")):
        actor=path.parent.name; day=date_for(path.name)
        if not day or day>FROZEN_DATE: continue
        rel=str(path.relative_to(root))
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("|"): continue
            cells=[v.strip() for v in line.strip("|").split("|")]
            if len(cells)<3 or not DKP.fullmatch(cells[0]): continue
            reason=cells[2]
            if not reason or reason.startswith(("خوانده‌نشد","خوانده نشد","—","-")): continue
            # This report header is the source of the reason column, not status tables.
            if not re.search(r"عکس|عنوان|توضیحات|مشخصات|اطلاعات کلی|دسته|ابعاد|دلیل|غیراصل|آلبوم",reason): continue
            daily_reasons.add((cells[0],day,clean(reason)))
            add(rel,actor,"rejection",day,cells[0],None,reason)
    source = "digikala/products.sql"
    rows = db.execute("""SELECT p.draft_id,p.dkp,p.status,p.park_reason,p.park_detail,
        p.photo_note,p.rejection_reason,p.review_checked_at,b.closed_at
        FROM products p LEFT JOIN batches b ON b.batch_no=p.batch_no
        ORDER BY p.draft_id""").fetchall()
    # Prefer the stable draft identity for migrations from the base snapshot.
    # An eventual DKP is informational and does not change the idempotency key.
    for draft, dkp, status, reason, detail, photo, reject, checked, closed in rows:
        dkp = dkp if dkp and DKP.fullmatch(dkp) else None
        if reason and (status in {"parked","unmatched"} or (status=="completed" and (detail or photo))):
            text = "; ".join(dict.fromkeys(x for x in (detail,photo) if x)) or reason
            codes = ({PARK[reason]} if reason in PARK else codes_for(text))
            if not codes and re.search(r"تک.?مهره|عکس (?:ندارد|منبع)|ندارد.{0,6}—|زاویه",text):
                codes={"PHOTO_SOURCE_MISSING"}
            add(source,"legacy-repository","blocker",date_for(closed or ""),dkp,draft,text,codes,suffix="park:"+reason)
        if reject and reject.strip() and (dkp, date_for(checked or ""), clean(reject)) not in daily_reasons:
            # Prefer the original daily report when the export copied the same observation.
            add(source,"legacy-repository","rejection",date_for(checked or ""),dkp,draft,reject,
                suffix="review:"+(checked or "")+":"+reject)
    overrides=root/"digikala/panel_review_updates.json"
    if overrides.exists():
        for dkp, entry in sorted(json.loads(overrides.read_text(encoding="utf-8")).items()):
            reason=entry.get("rejection_reason")
            if DKP.fullmatch(dkp) and reason and not any(r[1]==dkp and r[6]==reason for r in rows):
                add(str(overrides.relative_to(root)),"legacy-repository","rejection",
                    date_for(entry.get("review_checked_at","")),dkp,None,reason)
    for path in sorted((root/"accounts").glob("*/phase2-batch*-report.md")):
        rel=str(path.relative_to(root))
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("|"): continue
            cells=[v.strip() for v in line.strip("|").split("|")]
            if len(cells)<3 or not DKP.fullmatch(cells[0]): continue
            reason=cells[-1]
            if re.match(r"پارک|منتظر|مسدود|لغو",reason):
                selected={"ATTRIBUTE_DIMENSIONS"} if reason.startswith("منتظر ضخامت") else ()
                # This known historical report series is dated 13 December.
                add(rel,path.parent.name,"blocker","2026-12-13",cells[0],None,reason,selected)
    for path in sorted((root/"accounts").glob("*/batch*-submission-*.md")):
        day=date_for(path.name)
        if not day or day>FROZEN_DATE: continue
        rel=str(path.relative_to(root))
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith(("- لغو موجودی","- مسدود")): continue
            segments=re.split(r"\)\s+و\s+(?=DKP-)",line)
            for segment in segments:
                for dkp in DKP.findall(segment):
                    codes={"SOURCE_LOW_STOCK"} if line.startswith("- لغو موجودی") else codes_for(segment)
                    # Product-specific exceptions override the group summary above.
                    if "بدون عکس" in segment and "بدون رکورد" not in segment:
                        codes={"PHOTO_SOURCE_MISSING"}
                    text=re.sub(r"\s{2,}"," ",DKP.sub("",segment)).strip(" -،.:()")
                    add(rel,path.parent.name,"blocker",day,dkp,None,text,codes)
    path=root/"digikala/notes/batch9-rejection-reasons-2026-12-07.md"
    if path.exists():
        raw=path.read_text(encoding="utf-8")
        for dkp, text in re.findall(r"^### \S+ (DKP-\d+) [^\n]*\n(.*?)(?=^#{2,3} |\Z)",raw,re.M|re.S):
            parts=[line for line in text.splitlines() if (
                line.startswith(("بنر","بدون بنر","یعنی دسته","یادداشت اضافی"))
                or re.match(r"^[۱-۹][.)]",line)
            )]
            if parts:
                add(str(path.relative_to(root)),"legacy-repository","rejection","2026-12-07",
                    dkp,None,"؛ ".join(parts))
    return dict(stats)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("database", type=Path, help="Existing catalog SQLite file")
    args=parser.parse_args()
    if not args.database.is_file():
        parser.error("Expected an existing SQLite catalog")
    from build_catalog_issues import import_legacy, load_direct_issue_logs
    # Stage and verify all changes before writing back to the offline catalog.
    with sqlite3.connect(args.database) as target, sqlite3.connect(":memory:") as db:
        target.backup(db)
        db.executescript((ROOT/"digikala/catalog-issues-schema.sql").read_text(encoding="utf-8"))
        before=db.execute("SELECT COUNT(*) FROM catalog_issues").fetchone()[0]
        load_direct_issue_logs(db,ROOT)
        import_legacy(db,ROOT)
        with db:
            stats=migrate(db)
            if db.execute("PRAGMA foreign_key_check").fetchall() or db.execute("PRAGMA integrity_check").fetchone()!=("ok",):
                raise RuntimeError("Catalog integrity check failed")
        stats["total"]=db.execute("SELECT COUNT(*) FROM catalog_issues").fetchone()[0]
        stats["net changes"]=stats["total"]-before
        db.backup(target)
        print(json.dumps(stats,ensure_ascii=False,sort_keys=True))



if __name__=="__main__":
    main()
