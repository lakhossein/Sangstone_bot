#!/usr/bin/env python3
"""Complete rejection-reason taxonomy tests (seller 2026-12-28:
full photo + non-photo enum so 'other' is rarely used).

Real panel/audit texts, previously photo_other/other examples,
registry/seed/schema consistency, dk_products trigger parity, and
idempotent reclassification on a fixture DB.
"""
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import registration_log as rl
import reclassify_rejection_reasons as rr

CASES = [
    # batch438 panel audit texts
    ("Title/model do not match images; model in title is wrong",
     {"title_model_mismatch"}),
    ("Link dkp-19536581; main image low quality + jagged crop edges",
     {"photo_reference_link", "photo_halo_edge", "photo_crop_frame",
      "photo_quality"}),
    ("main image lighting changed product color + low quality",
     {"photo_lighting_color", "photo_quality"}),
    ("album image differs from main", {"photo_album_mismatch"}),
    ("attribute dimensions previous value 15×15×15 with incorrect "
     "unit (enter in mm)", {"package_dimensions"}),
    ("model field empty (previous title shown as model); model must "
     "not be color/nature/brand/size/volume", {"model_code"}),
    ("country-of-origin field only for branded products",
     {"brand_origin_country"}),
    ("suggested title «مهره دستبند مدل یاقوت سرخ کد RU10»; title "
     "incomplete/has error", {"title_format"}),
    # Persian panel texts
    ("دلیل کلی: لینک عکس اصلی digikala.com/product/dkp-19536581؛ "
     "دسته‌بندی انتخاب‌شده رد شده",
     {"photo_reference_link", "category"}),
    ("کشور مبدا برند، مقدار قبلی ایران، و مرحله عکس هم قرمز",
     {"brand_origin_country", "photo_other"}),
    ("مقدار قبلی «فروش کالای غیراصل» رد شده و روی کالا لوگو یا نام "
     "برند معروفی دیده نمی‌شود", {"authenticity_non_original"}),
    ("ابعاد قبلی 15×15×15 با واحد اشتباه؛ ابعاد را به میلیمتر "
     "وارد کنید", {"package_dimensions"}),
    ("نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است",
     {"photo_lighting_color"}),
    ("عکس اصلی باید بدون متن، پس‌زمینه سفید یکدست و بدون جسم "
     "خارجی باشد",
     {"photo_text_watermark", "photo_extra_object"}),
    ("تعداد قرار داده شده در عکس اصلی با تعداد دقیق آن در انتهای "
     "عنوان مغایرت دارد", {"photo_unit_count"}),
    ("عکس تکراری با کالای دیگر", {"photo_duplicate_image"}),
    ("کالای تکراری است", {"duplicate"}),
    ("فقط مرحلهٔ عکس علامت دارد؛ علت جزئی دیده نشد",
     {"photo_other"}),
    ("عنوان فارسی ناقص یا دارای خطا گزارش شد", {"title_format"}),
    ("توضیحات با عنوان و مشخصات مغایرت دارد",
     {"description_mismatch"}),
    ("قیمت مرجع رد شد", {"price_reference"}),
    ("کالای ممنوعه و نیازمند قیمت مصوب", 
     {"prohibited_approved_price"}),
    # last resorts
    ("دلیل پنل هنوز خوانده نشده", {"unknown"}),
    ("in_review → needs_edit", {"unknown"}),
    ("", {"unknown"}),
    (None, {"unknown"}),
    ("لطفا این مورد را اصلاح کنید", {"other"}),
    # generic mention without rejection context is not a reason
    ("keeper title carries model code", {"unknown"}),
]


def test_classifier():
    for text, expected in CASES:
        got = set(rl.classify_reasons(text))
        assert expected <= got, (text, expected, got)
        assert "other" not in got or expected == {"other"}, \
            (text, got)
    # exact sets for the clean cases
    assert rl.classify_reasons("کالای تکراری است") == ["duplicate"]
    assert rl.classify_reasons("عکس تکراری با کالای دیگر") == \
        ["photo_duplicate_image"]
    assert rl.classify_reasons("لطفا این مورد را اصلاح کنید") == \
        ["other"]
    # group mapping, not prefixes
    assert rl.reason_group("photo_other") == "photo"
    assert rl.reason_group("other") == "other"
    assert rl.reason_group("duplicate") == "duplicate"
    assert rl.reason_group("prohibited_approved_price") == \
        "moderation"
    assert rl.reason_group("photo") == "photo"  # legacy coarse
    assert "other" not in rl.NON_PHOTO_EVIDENCE
    assert "unknown" not in rl.NON_PHOTO_EVIDENCE
    print("classifier ok", len(CASES), "cases")


def test_registry_schema_consistency():
    db = sqlite3.connect(":memory:")
    db.executescript("""
    CREATE TABLE dk_registration_experience(
      id INTEGER PRIMARY KEY, dkp TEXT, pid INTEGER,
      event_type TEXT, reason_text TEXT, reason_codes TEXT,
      photo_id INTEGER, score REAL, scorer_version TEXT,
      threshold REAL, event_at TEXT, source TEXT, source_date TEXT,
      confidence TEXT, dedupe_key TEXT UNIQUE, captured_at TEXT,
      deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
      deleted_ref TEXT);
    CREATE TABLE dk_products(dkp TEXT PRIMARY KEY,
      rejection_reason TEXT, rejection_reason_enum TEXT,
      deleted_at TEXT, panel_status TEXT);
    CREATE TABLE photo_outcomes(id INTEGER PRIMARY KEY, pid INTEGER,
      dkp TEXT, outcome TEXT, reason_codes TEXT);
    CREATE TABLE actions(action_id INTEGER PRIMARY KEY,
      action_type TEXT, actor TEXT, created_at TEXT,
      external_ref TEXT, summary TEXT, payload_json TEXT);
    """)
    rl.ensure_schema(db)
    for domain in ("registration_reason", "rejection_reason_code"):
        values = {r[0] for r in db.execute(
            "SELECT value FROM enum_registry WHERE domain=? "
            "AND active=1", (domain,))}
        assert set(rl.REASON_TAXONOMY) <= values, domain
    # schema_v4 carries the same generated trigger
    schema = (HERE / "schema_v4.sql").read_text(encoding="utf-8")
    assert rl._reason_case_sql('NEW."rejection_reason"') in schema
    enums = (HERE / "ENUMS.md").read_text(encoding="utf-8")
    for value in rl.REASON_TAXONOMY:
        assert f"`{value}`" in enums, value
    # trigger parity with Python primary on real texts
    for i, (text, _e) in enumerate(CASES):
        if not text:
            continue
        db.execute("INSERT INTO dk_products(dkp,rejection_reason) "
                   "VALUES (?,?)", (f"DKP-{i}", text))
        enum = db.execute(
            "SELECT rejection_reason_enum FROM dk_products "
            "WHERE dkp=?", (f"DKP-{i}",)).fetchone()[0]
        assert enum == rl.primary_reason(text), (text, enum)
    print("registry/schema/trigger ok")
    return db


def test_reclassify_idempotent(db):
    db.execute(
        "INSERT INTO dk_registration_experience(id,dkp,event_type,"
        "reason_text,source,event_at,captured_at) VALUES "
        "(1,'DKP-1','photo_rejected',"
        "'main image low quality + jagged crop edges','test',"
        "'2026-12-28','2026-12-28')")
    db.execute(
        "INSERT INTO dk_registration_event_reasons(event_id,dkp,"
        "reason_enum,reason_text,source,created_at) VALUES "
        "(1,'DKP-1','photo_other','x','test','2026-12-28')")
    db.commit()
    r1 = rr.run(db, "2026-12-28T00:00:00+00:00")
    codes = {r[0] for r in db.execute(
        "SELECT reason_enum FROM dk_registration_event_reasons "
        "WHERE event_id=1")}
    assert codes == {"photo_quality", "photo_halo_edge",
                     "photo_crop_frame"}, codes
    r2 = rr.run(db, "2026-12-28T00:00:00+00:00")
    assert r2["events_changed"] == 0, r2
    assert r2["dk_products_enum_changed"] == 0, r2
    print("reclassify idempotent ok", r1["events_changed"])


if __name__ == "__main__":
    test_classifier()
    db = test_registry_schema_consistency()
    test_reclassify_idempotent(db)
    print("ALL PASS")
