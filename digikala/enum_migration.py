#!/usr/bin/env python3
"""Enum rule migration (seller order 2026-12-22): every finite
status/state/reason/type in canonical.db must be queryable as enum.

Architecture (chosen so existing writers, incl. other accounts and
external panel/Basalam feeds, never break):
- `enum_registry(domain, value, label_fa, description, sort_order, active)`
  is the single source of every enum domain and its values.
- `enum_columns(table_name, column_name, domain, kind, enum_column, notes)`
  registers every governed column.
- kind='converted': the column already holds clean codes; a BEFORE
  INSERT/UPDATE trigger validates the value against enum_registry
  (equivalent enforcement to CHECK/FK without rebuilding 40+ tables
  under live writers; a new legitimate value = insert registry row
  first, documented in PROTOCOL.md).
- kind='complementary': raw/free-text or externally-sourced column
  stays untouched; `<col>_enum` is added with an index and kept in
  sync by AFTER INSERT/UPDATE triggers using a deterministic mapping.
  Unmapped non-null values become 'unknown' (never guessed, counted
  in the audit report), null stays null.
- Boolean flag columns get 0/1 validation triggers (domain 'boolean').

Idempotent: safe to re-run; triggers are dropped/recreated, registry
rows upserted, enum columns added only if missing, backfill recomputed.
"""
from __future__ import annotations
import argparse, sqlite3, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import registration_log as rl  # single-source reason taxonomy

# ---------------------------------------------------------------- domains
# domain -> {value: label_fa}; values also seeded from live distincts.
FA = {
 "approved":"تأییدشده","in_review":"در حال بررسی","needs_edit":"نیاز به ویرایش",
 "needs_reedit":"نیاز به ویرایش مجدد","deleted":"حذف‌شده","duplicate":"تکراری",
 "removed":"حذف‌شدهٔ ممیزی","waiting_for_confirm":"در انتظار تأیید",
 "in_review_after_approved":"بررسی پس از تأیید","edit_after_approved":"ویرایش پس از تأیید",
 "marketable":"قابل فروش","unknown":"نامشخص","other":"سایر",
 "canceled":"لغوشده","processed":"پردازش‌شده","returned":"مرجوعی","received":"دریافت‌شده",
 "new":"جدید","warehouse_received":"تحویل انبار شده","pending_decision":"در انتظار تصمیم فروشنده",
 "awaiting_shipment":"در انتظار ارسال","awaited_drop_off":"در انتظار تحویل",
 "delayed_drop_off":"تاخیر در تحویل","pending":"در انتظار","processing":"در حال پردازش",
 "edited":"ویرایش‌شده","rejected":"ردشده","registered_locally":"ثبت محلی (دستی)",
 "deletion_requested":"درخواست حذف ثبت‌شده","no_action":"بدون اقدام","resolved":"تعیین تکلیف‌شده",
 "photo_rejected":"ردشده به دلیل عکس","non_photo_rejected":"ردشده غیرعکسی",
 "in_review_pending":"در حال بررسی (در انتظار نتیجه)","deleted_unknown":"حذف‌شدهٔ ممیزی (دلیل نامشخص)",
 "unknown_rejected":"ردشده (دلیل خوانده نشده)",
 "ramping":"در حال افزایش پلکانی","reached":"به هدف رسیده","above":"بالاتر از هدف",
 "blocked":"مسدود","inactive":"غیرفعال","excluded":"حذف‌شده از رمپ","no_variant":"بدون تنوع","no_price":"بدون قیمت",
 "needs_new_photo":"عکس تازه لازم","sale_unit_pack":"واحد فروش/پک ناهمخوان",
 "moderation_deleted":"حذف ممیزی","size_gold_claim":"سایز/ادعای طلا نامعلوم",
 "digikala_photo_unregistrable":"قابل ثبت در دیجی‌کالا نیست — عکس",
 "photo_borderline_review":"مرزی — بازبینی بصری","best_below_threshold":"بهترین عکس زیر حد",
 "no_photo":"بدون عکس","debug":"اشکال‌زدایی","info":"اطلاع","warning":"هشدار","error":"خطا",
 "ok":"سالم","complete":"کامل","incomplete":"ناقص","findings":"یافته‌ها","http_error":"خطای HTTP",
 "certain":"قطعی","derived":"مشتق‌شده","explicit":"صریح","fifo_commitment":"FIFO بر اساس مهلت تعهد",
 "fifo_partial":"FIFO جزئی","unallocated":"تخصیص‌نیافته",
 "partially_received":"دریافت ناقص",
 "customer_parcel":"مرسوله مشتری","warehouse_delivery":"تحویل به انبار",
 "available":"در دسترس","not_in_snapshot":"در اسنپ‌شات نیست",
 "prohibited_or_approved_price":"ممنوعه یا نیازمند قیمت مصوب",
 "keeper":"نگه‌دارنده","loser":"بازندهٔ تکراری","subject":"موضوع","matched":"تطبیق‌یافته",
 "registered":"ثبت‌شده","claimant":"مدعی","holder":"دارنده","duplicate_claimant":"مدعی تکراری",
 "pending_subject":"موضوع در انتظار","reference_price":"قیمت مرجع","buyer_question_answered":"پاسخ سؤال خریدار",
 "basalam_refresh":"به‌روزرسانی باسلام","done":"انجام‌شده","done_existing":"انجام‌شده (تنوع موجود)",
 "waiting_for_paid":"در انتظار پرداخت","product":"کالا","item":"قلم",
 "piece":"عددی","gram":"گرم","pair":"جفت","cm":"سانتی‌متر","slice":"تکه (اسلایس)",
 "kg":"کیلوگرم","meter":"متر","bracelet":"دستبند","necklace":"گردنبند","tasbih":"تسبیح","bead":"مهره",
 "earring":"گوشواره","pendant":"آویز","ring":"انگشتر","chain":"زنجیر","anklet":"پابند","set":"ست","accessory":"خرجکار/ملزومات",
 "photo":"عکس","highest_score":"بالاترین امتیاز","none":"هیچ‌کدام",
 "seller":"فروشنده","system":"سیستم","bot":"ربات","telegram":"تلگرام","bale":"بله","auto":"خودکار",
 "muse-main":"muse-main","muse-thomas":"muse-thomas",
 "price_jump":"جهش قیمت","stock_cover":"موجودی رو به اتمام",
 "discount_ending":"پایان تخفیف",
 "removed_with_sales":"حذف/ناموجود شدن کالای فروش‌دار",
 "seen":"دیده‌شده","price_history":"تاریخچه قیمت",
 "baseline_2026_12_20":"مبنای ۲۹ آذر","snapshot":"اسنپ‌شات روزانه",
 "live":"زنده",
 "stock_cap_intent":"قصد سقف موجودی","stock_cap_applied":"سقف موجودی اعمال شد",
}
FA.update({v: label_fa for v, (_g, label_fa, _o, _p)
           in rl.REASON_TAXONOMY.items()})
def label(v): return FA.get(v, v)

# converted: (table, column, domain, extra_values)
CONVERTED = [
 ("actions","action_type","action_type",["reference_price_result",
   "stock_cap_intent","stock_cap_applied"]),
 ("actions","actor","actor_account",["redacted","seller","system"]),
 ("action_products","role","action_product_role",[]),
 ("answer_library","approved_by","actor_account",[]),
 ("basalam_photo_labels","label","photo_label",[]),
 ("basalam_photo_mask_checks","model","mask_model",[]),
 ("basalam_product_photo_tags","tag","photo_tag",[]),
 ("basalam_product_photo_tags","reason","photo_tag_reason",[]),
 ("basalam_registration_park_tags","tag","park_tag",[]),
 ("basalam_registration_park_tags","reason_category","park_reason_category",[]),
 ("bot_stock_confirmations","status","stock_confirmation_status",[]),
 ("bot_stock_confirmations","decided_by_platform","platform",["telegram","bale"]),
 ("bot_stock_confirmations","source","stock_confirmation_source",["manual"]),
 ("data_dictionary","data_type","data_type",[]),
 ("dk_order_item_procurement","procured_by_platform","platform",[]),
 ("dk_orders","status","order_status",["open","shipped","delivered",
   # bot order-status vocabulary (cache.ORDER_STATUS_FA); missing values
   # broke bot<->canonical sync 2026-12-23 (awaiting_shipment)
   "awaiting_shipment","awaited_drop_off","delayed_drop_off","pending",
   "processing","edited","rejected","registered_locally"]),
 ("dk_orders","shipping_type","shipping_type",["seller"]),
 ("dk_orders","payment_type","payment_type",[]),
 ("dk_packages","status_key","package_status",["in_transit",
   # full Seller API package enum (shipments.SHIPMENT_STATUS_FILTERS);
   # missing values broke shipments sync 2026-12-24 (new)
   "new","partially_received","rejected","error"]),
 ("dk_photos","qc_status","qc_status",["pending","passed","failed"]),
 ("basalam_photos","qc_status","qc_status",["pending","passed","failed"]),
 ("dk_promotions","status","promotion_status",["active","expired","scheduled"]),
 ("dk_returns","status","return_status",["returned","received","refunded"]),
 ("dk_settlements","status","settlement_status",["paid","canceled"]),
 ("dk_shipment_items","allocation_method","allocation_method",
   ["explicit","fifo_commitment","fifo_partial","unallocated"]),
 ("dk_shipment_items","confidence","allocation_confidence",
   ["certain","derived","unknown"]),
 ("dk_shipments","shipment_type","shipment_type",[]),
 ("dk_shipments","status_key","shipment_status",["in_transit","delivered",
   # full shipment vocabulary (shipments.SHIPMENT_STATUS_FILTERS +
   # awaiting_shipment); missing "new" broke sync 2026-12-24
   "new","partially_received","rejected","error","awaiting_shipment",
   "received","deleted","processed","canceled","returned"]),
 ("duplicate_cases","status","duplicate_case_status",[]),
 ("manual_matches","source","manual_match_source",[]),
 ("model_codes","category","model_category",["earring","pendant","ring","chain","anklet","set","accessory"]),
 ("monitoring_events","level","monitoring_level",["critical"]),
 ("monitoring_events","subsystem","monitoring_subsystem",
   # full eventlog.SUBSYSTEMS vocabulary
   ["bot","refresh","sync","match","variant","price","order","ticket",
    "job","deploy","backup","monitoring"]),
 ("monitoring_events","event_type","monitoring_event_type",
   # full eventlog.TAXONOMY vocabulary + legacy live values
   ["update","handler_error","start","polling","alert_sent","cycle",
    "source","source_error","canonical","catalog","health","divergence",
    "recovered","created","blocked","activated","deactivated","changed",
    "ramp_step","reference_request","status","supply_marked",
    "shipment_created","shipment_received","shipment_status","filed",
    "checked","reply","question_answered","started","finished","failed",
    "missed","deployed","restart","watchdog","restore_test","alert",
    "evaluate","recovery","dropped","heavy_cycle","light_panel_check",
    "manual_completed"]),
 ("monitoring_events","actor","monitoring_actor",[]),
 ("photo_outcomes","outcome","photo_outcome",[]),
 ("photo_outcome_feedback","outcome","photo_outcome",[]),
 ("pricing_ramp","status","pricing_ramp_status",["blocked","no_price"]),
 ("rejection_reasons","category","rejection_category",
   ["title","category","spec","duplicate","prohibited_or_approved_price"]
   + list(rl.REASON_TAXONOMY)),
 # v1.25.0 Basalam-only analytics for Milad (schema v9)
 ("basalam_alerts","alert_type","basalam_alert_type",["price_jump","stock_cover","discount_ending","removed_with_sales"]),
 ("basalam_alerts","status","basalam_alert_status",["new","seen","resolved"]),
 ("basalam_product_tracking","first_seen_source","basalam_tracking_source",["price_history","baseline_2026_12_20","snapshot"]),
 ("basalam_daily_snapshots","status","basalam_snapshot_status",["live","deleted"]),
]

def code_map(col, values):
    vals = ",".join("'%s'" % v.replace("'","''") for v in values)
    return (f"CASE WHEN {col} IS NULL THEN NULL WHEN {col} IN ({vals}) THEN {col} "
            f"ELSE 'unknown' END")

def fa_map(col, pairs):
    whens = " ".join("WHEN %s='%s' THEN '%s'" % (col, k.replace("'","''"), v) for k,v in pairs)
    return f"CASE WHEN {col} IS NULL THEN NULL {whens} ELSE 'unknown' END"

def like_map(col, pairs, default="other"):
    whens = " ".join("WHEN %s LIKE '%%%s%%' THEN '%s'" % (col, k.replace("'","''"), v) for k,v in pairs)
    return f"CASE WHEN {col} IS NULL THEN NULL {whens} ELSE '{default}' END"

# complementary: (table, column, domain, mapping_sql_template, domain_values)
# mapping uses {c} for the column reference.
COMPLEMENTARY = []
def comp(t,c,domain,expr,values): COMPLEMENTARY.append((t,c,domain,expr,values))

PANEL = ["approved","in_review","needs_edit","needs_reedit","deleted","duplicate"]
comp("dk_products","panel_status","panel_status",code_map("{c}",PANEL),PANEL+["unknown"])
MOD = ["approved","in_review","removed","waiting_for_confirm","in_review_after_approved","edit_after_approved","duplicate"]
comp("dk_products","moderation_status","moderation_status",code_map("{c}",MOD),MOD+["unknown"])
comp("dk_products","site_status","site_status",code_map("{c}",["marketable","unmarketable"]),["marketable","unmarketable","unknown"])
comp("dk_products","dimension_level","dimension_level",code_map("{c}",["product","item"]),["product","item","unknown"])
# full rejection-reason taxonomy (seller 2026-12-28): trigger CASE
# generated from registration_log patterns, specific before generic,
# 'other' only for read-but-unclassifiable, unread -> 'unknown';
# legacy coarse 'photo' stays registered for old rows
comp("dk_products","rejection_reason","rejection_reason_code",
     rl._reason_case_sql("{c}"),
     list(rl.REASON_TAXONOMY) + ["photo"])
CAT = [("دستبند زنانه و مردانه","bracelet_unisex"),("دستبند زنانه","bracelet_women"),
 ("دستبند مردانه","bracelet_men"),("دستبند","bracelet"),("ملزومات زیورآلات زنانه","accessory_women"),
 ("ملزومات زیورآلات","accessory"),("سنگ زینتی","gemstone"),("سنگ راف","rough_stone"),
 ("تسبیح","tasbih"),("آویز زنانه و مردانه","pendant_unisex"),("آویز زنانه","pendant_women"),
 ("آویز مردانه","pendant_men"),("گردنبند زنانه و مردانه","necklace_unisex"),
 ("گردنبند زنانه","necklace_women"),("گردنبند مردانه","necklace_men"),
 ("گوشواره زنانه","earring_women"),("انگشتر زنانه و مردانه","ring_unisex"),
 ("انگشتر زنانه","ring_women"),("انگشتر مردانه","ring_men"),("زنجیر زنانه","chain_women"),
 ("ست زیورآلات زنانه","set_women"),("ست دستبند زنانه و مردانه","bracelet_set_unisex"),
 ("پابند زنانه","anklet_women"),("سایر لوازم تزئینی","decorative_other"),("ماساژور دستی","massager"),("پیچ و مهره، رول پلاک، میخ و پرچ","hardware")]
comp("dk_products","category_title","dk_category",fa_map("{c}",CAT),[v for _,v in CAT]+["unknown"])
BRAND = [("متفرقه","misc"),("مهر و ماه","mehr_o_mah"),("استیل","steel"),
         ("مارک گلد","mark_gold"),("سلین کالا","selin_kala"),("سنگستوون","sangestoon")]
comp("dk_products","brand_title_fa","brand",fa_map("{c}",BRAND),[v for _,v in BRAND]+["unknown"])
comp("dk_products","tags_json","dk_product_tags",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c}='[]' THEN 'none' "
     "WHEN {c} LIKE '%high_selling%' AND {c} LIKE '%low_stock%' THEN 'high_selling_low_stock' "
     "WHEN {c} LIKE '%high_selling%' THEN 'high_selling' WHEN {c} LIKE '%low_stock%' THEN 'low_stock' ELSE 'other' END",
     ["none","high_selling","low_stock","high_selling_low_stock","other"])
SRC = ["seller-api","bot-catalog","digikala-seller-api","bot-panel-scan","seller_api","bot","canonical_status",
       "batch276_submission","legacy-drafts","panel-tooltip-2026-12-22","digikala-history","digikala-packages",
       "fifo-allocation","pricing-ramp-5pct","pricing-ramp-5pct-readback","digikala-public-api","basalam",
       "basalam-list","digikala-seller-api","batch276","batch276-feedback","manual","auto","repo","muse-main","muse-thomas"]
for t in ["dk_products","dk_variants","dk_photos","dk_price_history","dk_status_history","dk_tickets",
          "dk_shipments","dk_shipment_items","dk_returns","photo_outcomes","rejection_reasons",
          "basalam_registration_park_tags","source_raw"]:
    comp(t,"source","record_source",
         "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'legacy-report:%' THEN 'legacy_report' "
         "WHEN {c} LIKE 'muse-main%' THEN 'muse-main' WHEN {c} LIKE 'muse-thomas%' THEN 'muse-thomas' "
         "WHEN {c} IN (" + ",".join("'%s'"%s for s in SRC) + ") THEN {c} ELSE 'unknown' END",
         SRC+["legacy_report","unknown"])
comp("source_raw","entity","source_entity",
     code_map("{c}",["product_card","product","variant","product_public","product_detail","order_item",
                     "order_history","package","question","shop","performance","settlement","duplicate_inventory"]),
     ["product_card","product","variant","product_public","product_detail","order_item","order_history",
      "package","question","shop","performance","settlement","duplicate_inventory","unknown"])
HIST = PANEL+MOD
for cname in ["old_status","new_status"]:
    comp("dk_status_history",cname,"panel_status",code_map("{c}",sorted(set(HIST))),sorted(set(HIST))+["unknown"])
BCAT = [("سنگ های قیمتی","gemstones"),("زیورآلات زنانه","jewelry_women"),("زیورآلات مردانه","jewelry_men"),
 ("تسبیح و صلوات شمار","tasbih"),("زیورآلات دخترانه","jewelry_girls"),("اکسسوری زنانه","accessory_women"),
 ("اکسسوری مردانه","accessory_men"),("مکرومه بافی","macrame"),("محصولات برنزی","bronze"),
 ("ابزار بافتنی","knitting_tools"),("ابزار مینا کاری","enamel_tools"),("ابزار چرم دوزی","leather_tools"),("لوازم خیاطی","sewing"),("اکسسوری دخترانه","accessory_girls"),("اکسسوری و ساعت پسرانه","accessory_boys"),("لوازم جانبی موبایل","mobile_accessory"),("آیات و ادعیه کارتی","prayer_cards"),("محصولات شیشه گری","glass"),
 ("محصولات برنجی","brass"),("عینک مردانه","glasses_men"),("حکاکی و نقاشی روی سنگ","stone_engraving")]
comp("basalam_products","category_path","basalam_category",
     "CASE WHEN {c} IS NULL THEN NULL " + " ".join(
        "WHEN {c} LIKE '%%%s%%' THEN '%s'" % (k,v) for k,v in BCAT) + " ELSE 'unknown' END",
     [v for _,v in BCAT]+["unknown"])
UNIT = [("عددی","piece"),("گرم","gram"),("جفت","pair"),("سانتی‌متر","cm"),
        ("تکه (اسلایس)","slice"),("کیلوگرم","kg"),("کیلو\u200cگرم","kg"),("متر","meter")]
comp("basalam_products","unit_type","unit_type",fa_map("{c}",UNIT),[v for _,v in UNIT]+["unknown"])
comp("basalam_products","basalam_status","basalam_status",
     fa_map("{c}",[("در دسترس","available"),("not_in_snapshot","not_in_snapshot")]),
     ["available","not_in_snapshot","unknown"])
comp("basalam_products","vendor","basalam_vendor",code_map("{c}",["javaheri_masih"]),["javaheri_masih","unknown"])
comp("basalam_shop","vendor","basalam_vendor",code_map("{c}",["javaheri_masih"]),["javaheri_masih","unknown"])
ATTR = [("جنس","material"),("مناسب برای","suitable_for"),("سایر توضیحات","other_notes"),
 ("ابعاد","dimensions"),("رنگ","color"),("برند","brand"),("موارد استفاده","usage"),
 ("سایز","size"),("نحوه ی نگهداری و شستشو","care")]
comp("basalam_attributes","name","basalam_attribute_name",fa_map("{c}",ATTR),[v for _,v in ATTR]+["unknown"])
comp("dk_attributes","group_title","dk_attribute_group",
     fa_map("{c}",[("مشخصات","specs"),("گردنبند زنانه","necklace_women")]),
     ["specs","necklace_women","unknown"])
comp("basalam_product_main_photo","method","main_photo_method",
     like_map("{c}",[("highest","highest_score")]),["highest_score","other"])
comp("basalam_registration_park_tags","reason_code","park_reason_code",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'duplicate_of_%' THEN 'duplicate_of' "
     "WHEN {c} IN ('single_bead_no_single_photo','prohibited_or_approved_price_list','wholesale_pack100_single_photo',"
     "'wholesale_pack1000_single_photo','text_incomplete_layout','stand_and_cropped','set_no_complete_photo',"
     "'ring_size_unknown_gold_claim','pack10_photo6','pack100_single_photo','pack100_photo6','mannequin_pile_only',"
     "'extra_object_all_angles','chain_cropped') THEN {c} ELSE 'unknown' END",
     ["single_bead_no_single_photo","prohibited_or_approved_price_list","wholesale_pack100_single_photo",
      "wholesale_pack1000_single_photo","text_incomplete_layout","stand_and_cropped","set_no_complete_photo",
      "ring_size_unknown_gold_claim","pack10_photo6","pack100_single_photo","pack100_photo6",
      "mannequin_pile_only","extra_object_all_angles","chain_cropped","duplicate_of","unknown"])
comp("basalam_registration_park_tags","clear_reason","park_clear_reason",
     like_map("{c}",[("photo","new_photo"),("عکس","new_photo"),("title","title_changed"),("عنوان","title_changed"),
                      ("manual","manual"),("دستی","manual")]),
     ["new_photo","title_changed","manual","other"])
for t,c in [("basalam_photo_scores","scorer_version"),("basalam_product_photo_tags","scorer_version"),
            ("photo_outcomes","scorer_version"),("photo_scoring_config","scorer_version"),
            ("photo_outcome_feedback","scorer_version")]:
    comp(t,c,"scorer_version",code_map("{c}",["photo-score-v1"]),["photo-score-v1","unknown"])
comp("basalam_photo_labels","source","photo_label_source",
     fa_map("{c}",[("matches+dk_products approved","matches_approved"),
                   ("matches+dk_products needs_reedit","matches_needs_reedit")]),
     ["matches_approved","matches_needs_reedit","unknown"])
comp("photo_outcomes","reason_codes","photo_reason_code",
     "CASE WHEN {c} IS NULL OR {c}='[]' THEN 'none' WHEN {c} LIKE '%moderation_removed%' THEN 'moderation_removed' "
     "WHEN {c} LIKE '%\"photo\"%' THEN 'photo' ELSE 'other' END",
     ["none","moderation_removed","photo","other"])
comp("basalam_photo_scores","reasons_json","photo_score_reason",
     "CASE WHEN {c} IS NULL OR {c}='[]' THEN 'none' WHEN {c} LIKE '%hand_or_model%' THEN 'hand_or_model' "
     "WHEN {c} LIKE '%text%' THEN 'text_or_watermark' WHEN {c} LIKE '%cropped%' THEN 'cropped' "
     "WHEN {c} LIKE '%multiple_units%' THEN 'multiple_units' WHEN {c} LIKE '%skin_tones%' THEN 'skin_tones' "
     "WHEN {c} LIKE '%too_large_in_frame%' THEN 'too_large_in_frame' WHEN {c} LIKE '%too_small_in_frame%' THEN 'too_small_in_frame' "
     "WHEN {c} LIKE '%low_resolution%' THEN 'low_resolution' WHEN {c} LIKE '%off_center%' THEN 'off_center' "
     "WHEN {c} LIKE '%extra_objects%' THEN 'extra_objects' WHEN {c} LIKE '%shadow%' THEN 'shadow' "
     "WHEN {c} LIKE '%color_cast%' THEN 'color_cast' WHEN {c} LIKE '%blur%' THEN 'blur' WHEN {c} LIKE '%background%' THEN 'background' "
     "ELSE 'other' END",
     ["none","hand_or_model","text_or_watermark","cropped","multiple_units","skin_tones","too_large_in_frame",
      "too_small_in_frame","low_resolution","off_center","extra_objects","shadow","color_cast","blur","background","other"])
MM = ["recorded","title_exact","title_near","source_evidence","seller_rule_match_before_deletion","photo_title",
 "title_strong","recorded_claim_or_price_title","manual_bot_link","photo_exact","model_code","title_series",
 "title_fuzzy","photo_title_unique","title_numeric_exact","title_core","title_unique","legacy_registration_report",
 "title_tokens","title_exact_elimination","seller_decision_duplicate_keeper","seller_approved_keeper_swap",
 "price_title_keeper","photo_exact_title","photo_exact_live","model_code_numeric",
 "duplicate_keeper_after_holder_deleted","description_stones"]
comp("matches","match_method","match_method",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'registration_batch%' THEN 'registration_batch' "
     "WHEN {c} LIKE 'matching-round%' THEN 'matching_round' WHEN {c} IN (" + ",".join("'%s'"%s for s in MM) + ") THEN {c} ELSE 'unknown' END", MM+["registration_batch","matching_round","unknown"])
comp("matches","matched_by","actor_account",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'muse-main%' THEN 'muse-main' "
     "WHEN {c} LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN {c} LIKE 'bale%' THEN 'bale' "
     "WHEN {c} LIKE 'telegram%' THEN 'telegram' WHEN {c} LIKE 'seller%' THEN 'seller' ELSE 'unknown' END",
     ["muse-main","muse-thomas","bale","telegram","seller","unknown"])
comp("duplicate_cases","recorded_by","actor_account",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'muse-main%' THEN 'muse-main' "
     "WHEN {c} LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN {c} LIKE 'bale%' THEN 'bale' ELSE 'unknown' END",
     ["muse-main","muse-thomas","bale","unknown"])
comp("duplicate_cases","decision","duplicate_decision",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c}='keeper=None loser=None' THEN 'undecided' "
     "WHEN {c} LIKE '%keeper-swap%' OR {c} LIKE '%keeper swap%' THEN 'keeper_swap' "
     "WHEN {c} LIKE 'keeper=%' THEN 'keeper_loser_named' ELSE 'other' END",
     ["undecided","keeper_swap","keeper_loser_named","other"])
comp("manual_matches","matched_by","platform",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'bale%' THEN 'bale' "
     "WHEN {c} LIKE 'telegram%' THEN 'telegram' ELSE 'unknown' END",
     ["bale","telegram","unknown"])
CAND = ["pid_held_by_other_identity","equally_strong_candidates","duplicate_claimant_deletion_requested",
 "duplicate_claimant_pending_decision","deleted_or_duplicate_status","strong_but_not_certain","weak_generic_title"]
comp("match_candidates","reason","match_candidate_reason",
     "CASE WHEN {c} IS NULL THEN NULL " + " ".join(
        "WHEN {c} LIKE '%s%%' THEN '%s'" % (v,v) for v in CAND) + " ELSE 'unknown' END",
     CAND+["unknown"])
STITLE = [("لغوشده","canceled"),("فروخته‌شده","processed"),("مرجوعی","returned"),
          ("حذف شده","deleted"),("دریافت شده","received"),("اماده ارسال/تحویل","ready_to_ship")]
for t in ["dk_orders","dk_packages","dk_shipments"]:
    comp(t,"status_title","status_title",fa_map("{c}",STITLE),[v for _,v in STITLE]+["unknown"])
WH = [("اسلام شهر","eslamshahr"),("انبار دانش","danesh_warehouse"),("","unspecified")]
for t in ["dk_packages","dk_shipments"]:
    comp(t,"warehouse_title","warehouse",fa_map("{c}",WH),[v for _,v in WH]+["unknown"])
comp("dk_shipments","delivery_type","delivery_type",
     fa_map("{c}",[("digikala","digikala"),("تحویل به انبار سیار","mobile_warehouse"),("توسط فروشنده","seller")]),
     ["digikala","mobile_warehouse","seller","unknown"])
comp("dk_tickets","status","ticket_status",
     fa_map("{c}",[("جدید","new"),("در حال بررسی","in_review"),("بسته شده","closed"),("حل شده","closed"),("پاسخ داده شده","answered")]),
     ["new","in_review","closed","answered","unknown"])
comp("dk_tickets","category","ticket_category",
     like_map("{c}",[("قیمت مرجع","reference_price"),("اصلاح مشخصات","spec_correction"),("درج و ویرایش کالا","product_edit")]),
     ["reference_price","spec_correction","product_edit","other"])
comp("monitoring_events","outcome","monitoring_outcome",
     "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE '% findings' THEN 'findings' "
     "WHEN {c} LIKE 'http_%' THEN 'http_error' WHEN {c} IN ('ok','incomplete','complete','canceled','processed',"
     "'sent','received','deleted','supplied','auto_delivered','returned') THEN {c} ELSE 'unknown' END",
     ["ok","incomplete","complete","findings","http_error","canceled","processed","sent","received",
      "deleted","supplied","auto_delivered","returned","unknown"])
comp("bot_stock_confirmations","block_reason","stock_block_reason",
     like_map("{c}",[("created via API","variant_created"),("reference-price","reference_price"),("reference price","reference_price"),("basalam stock","low_basalam_stock"),("ring size unknown","ring_size_unknown"),
      ("existing inactive variant","existing_inactive_variant"),("existing active variant","existing_active_variant"),
      ("pre-existing variant","existing_active_variant"),("variant(s) created","variant_created"),
      ("title mismatch","title_mismatch"),("reference price","reference_price"),("bead","bead_protocol")]),
     ["low_basalam_stock","ring_size_unknown","existing_inactive_variant","existing_active_variant",
      "variant_created","title_mismatch","reference_price","bead_protocol","other"])
comp("pricing_ramp","blocked_reason","pricing_blocked_reason",
     like_map("{c}",[("read-back","readback_mismatch"),("reference","reference_price")]),
     ["readback_mismatch","reference_price","other"])
comp("dk_variants","suppression_reason","suppression_reason",
     like_map("{c}",[("price","price"),("stock","stock")]),["price","stock","other"])
comp("dk_returns","reason","return_reason",like_map("{c}",[("{}","unspecified")]),["unspecified","other"])
# soft-delete reason/by on every table that has them
DEL_REASON = like_map("{c}",[("not in javaheri_masih list scan","not_in_list_scan"),
  ("duplicate","duplicate"),("variant no longer present","variant_gone"),
  ("keeper swap","duplicate_loser_keeper_swap"),("moderation","moderation_deleted")])
DEL_VALUES = ["not_in_list_scan","duplicate","variant_gone","duplicate_loser_keeper_swap","moderation_deleted","other"]
for t in ["dk_products","dk_variants","basalam_products","matches","pricing_ramp"]:
    comp(t,"deleted_reason","deleted_reason_code",DEL_REASON,DEL_VALUES)
    comp(t,"deleted_by","actor_account",
         "CASE WHEN {c} IS NULL THEN NULL WHEN {c} LIKE 'muse-main%' THEN 'muse-main' "
         "WHEN {c} LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN {c} IN ('seller','system','bot') THEN {c} "
         "ELSE 'unknown' END",
         ["muse-main","muse-thomas","seller","system","bot","unknown"])

BOOLEAN_CANDIDATES = ["acceptable","active","is_main","is_owner","fake","not_in_panel","in_stock",
 "free_shipping","per_piece_wording","is_archived","ambiguous","promoted"]

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--db", default=str(Path.home()/"workspace/sangstonebot/data/canonical.db"))
    a = ap.parse_args()
    db = sqlite3.connect(a.db, timeout=60)
    db.execute("PRAGMA busy_timeout=60000")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    def cols(t): return [r[1] for r in db.execute(f"PRAGMA table_info({t})")]
    with db:
        db.execute("""CREATE TABLE IF NOT EXISTS enum_registry(
          domain TEXT NOT NULL, value TEXT NOT NULL, label_fa TEXT NOT NULL,
          description TEXT, sort_order INTEGER NOT NULL DEFAULT 0,
          active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(domain,value))""")
        db.execute("""CREATE TABLE IF NOT EXISTS enum_columns(
          table_name TEXT NOT NULL, column_name TEXT NOT NULL, domain TEXT NOT NULL,
          kind TEXT NOT NULL CHECK(kind IN ('converted','complementary','boolean')),
          enum_column TEXT, notes TEXT, PRIMARY KEY(table_name,column_name))""")
        def reg(domain, values):
            for i,v in enumerate(values):
                db.execute("INSERT INTO enum_registry(domain,value,label_fa,sort_order) VALUES(?,?,?,?) "
                           "ON CONFLICT(domain,value) DO UPDATE SET label_fa=excluded.label_fa",
                           (domain, v, label(v), i))
        # converted
        for t,c,domain,extra in CONVERTED:
            if t not in tables or c not in cols(t): continue
            live = [r[0] for r in db.execute(
                f'SELECT DISTINCT "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL ORDER BY 1')]
            reg(domain, sorted(set(live+extra)))
            db.execute("INSERT OR REPLACE INTO enum_columns VALUES(?,?,?,'converted',NULL,?)",
                       (t,c,domain,"clean codes; trigger-validated against enum_registry"))
            for ev in ("INSERT","UPDATE OF \"%s\""%c):
                trg = f"enum_chk_{t}_{c}_{ev.split()[0].lower()}"
                db.execute(f'DROP TRIGGER IF EXISTS "{trg}"')
                db.execute(f"""CREATE TRIGGER "{trg}" BEFORE {ev} ON "{t}"
                  WHEN NEW."{c}" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='{domain}' AND value=NEW."{c}" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: {t}.{c} domain {domain} (insert value into enum_registry first)'); END""")
        # complementary
        for t,c,domain,expr,values in COMPLEMENTARY:
            if t not in tables or c not in cols(t): continue
            reg(domain, values)
            ec = c + "_enum"
            if ec not in cols(t):
                db.execute(f'ALTER TABLE "{t}" ADD COLUMN "{ec}" TEXT')
            db.execute(f'CREATE INDEX IF NOT EXISTS "idx_{t}_{ec}" ON "{t}"("{ec}")')
            sql = expr.replace("{c}", f'"{c}"')
            db.execute(f'UPDATE "{t}" SET "{ec}" = {sql}')
            db.execute("INSERT OR REPLACE INTO enum_columns VALUES(?,?,?,'complementary',?,?)",
                       (t,c,domain,ec,"raw text kept; enum column trigger-synced, unmapped=unknown/other"))
            newsql = expr.replace("{c}", f'NEW."{c}"')
            for ev in ("INSERT","UPDATE OF \"%s\""%c):
                trg = f"enum_sync_{t}_{c}_{ev.split()[0].lower()}"
                db.execute(f'DROP TRIGGER IF EXISTS "{trg}"')
                db.execute(f"""CREATE TRIGGER "{trg}" AFTER {ev} ON "{t}"
                  BEGIN UPDATE "{t}" SET "{ec}" = {newsql} WHERE rowid=NEW.rowid; END""")
        # booleans
        reg("boolean", ["0","1"])
        for t in sorted(tables):
            if t.startswith("search_fts"): continue
            for c in cols(t):
                if c not in BOOLEAN_CANDIDATES: continue
                vals = {r[0] for r in db.execute(f'SELECT DISTINCT "{c}" FROM "{t}" WHERE "{c}" IS NOT NULL')}
                if not vals <= {0,1}: continue
                db.execute("INSERT OR REPLACE INTO enum_columns VALUES(?,?,'boolean','boolean',NULL,?)",
                           (t,c,"0/1 flag; trigger-validated"))
                for ev in ("INSERT","UPDATE OF \"%s\""%c):
                    trg = f"enum_bool_{t}_{c}_{ev.split()[0].lower()}"
                    db.execute(f'DROP TRIGGER IF EXISTS "{trg}"')
                    db.execute(f"""CREATE TRIGGER "{trg}" BEFORE {ev} ON "{t}"
                      WHEN NEW."{c}" IS NOT NULL AND NEW."{c}" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: {t}.{c} must be 0/1'); END""")
        db.execute("INSERT OR IGNORE INTO schema_migrations(version,applied_at,note) VALUES(8,datetime('now'),?)",
                   ("enum rule: enum_registry/enum_columns, converted trigger-validated columns, complementary _enum columns (seller order 2026-12-22)",))
    # coverage report
    print("domains", db.execute("SELECT count(DISTINCT domain) FROM enum_registry").fetchone()[0],
          "values", db.execute("SELECT count(*) FROM enum_registry").fetchone()[0])
    for kind,n in db.execute("SELECT kind,count(*) FROM enum_columns GROUP BY kind"):
        print(kind,n)
    for t,c,domain,kind,ec in db.execute(
            "SELECT table_name,column_name,domain,kind,enum_column FROM enum_columns WHERE kind='complementary' ORDER BY 1,2"):
        unk = db.execute(f'SELECT count(*) FROM "{t}" WHERE "{ec}" IN (\'unknown\',\'other\')').fetchone()[0]
        nul = db.execute(f'SELECT count(*) FROM "{t}" WHERE "{ec}" IS NULL').fetchone()[0]
        tot = db.execute(f'SELECT count(*) FROM "{t}"').fetchone()[0]
        print(f"{t}.{c} -> {ec} [{domain}] rows={tot} null={nul} unknown/other={unk}")
if __name__ == "__main__":
    main()
