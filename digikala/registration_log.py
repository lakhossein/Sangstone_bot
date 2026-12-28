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

# Two-level rejection-reason taxonomy (seller 2026-12-28: «یه سری
# enum کامل تعریف کن که تمام حالت‌های رد در دیجی‌کالا رو شامل بشه
# که از سایر کمتر استفاده بشه، هم عکسی هم غیرعکسی»; muse-main owns
# reason recording before algorithm decisions).
#
# value -> (group, label_fa, observed, patterns)
#   group: photo | non_photo | moderation | duplicate | other |
#          unknown. photo_feedback evidence logic uses the group
#          mapping (reason_group), never string prefixes alone.
#   observed: True = seen in our captured panel reasons / claim
#          mining / batch audits; False = anticipated from panel
#          wizard steps (basic info, category, attributes, title
#          fa/en, description, photos, package, price, variant,
#          warranty, shipping, authenticity, prohibited/licence)
#          and public Digikala seller guidance, registered before
#          first sight so sync never breaks on a new value.
#   patterns: substrings matched on normalized text (Arabic ي/ك,
#          ZWNJ, case folded), specific values defined before the
#          generic value of their family; generic family values
#          (photo_main, title, ...) are suppressed when a specific
#          sibling matched, so 'other'/photo_other stay last
#          resorts. Existing values keep their meaning; new values
#          only split families that were previously lumped.
# 'unknown' = reason unread (never a classification); 'other' =
# exact text read but genuinely unclassifiable (kept verbatim and
# surfaced in the review list for taxonomy improvement).
REASON_TAXONOMY = {
    # ---- photo (specific first, generic last) ----
    "photo_reference_link": ("photo", "لینک/نمونهٔ عکس مرجع کارشناس", True,
        ["لینک عکس اصلی", "لینک تصویر اصلی", "لینک dkp", "link dkp",
         "لینک نمونه", "لینک برای عکس اصلی",
         "digikala.com/product/dkp-",
         "نمونه کارشناس", "arrangement sample", "sample linked",
         "reference image"]),
    "photo_duplicate_image": ("photo", "عکس تکراری بین کالاها", True,
        ["عکس تکراری", "تصویر تکراری", "duplicate photo",
         "duplicate image"]),
    "photo_wrong_product": ("photo", "عکس کالای دیگر/ناهمخوان با کالا", True,
        ["عکس کالای دیگر", "عکس اشتباه", "wrong product",
         "عکس مربوط به کالا نیست", "تصویر با کالا مطابقت ندارد",
         "این عکس به کالا مرتبط نیست", "عکس فرعی به کالای معرفی شده مربوط نیست",
         "عکس با کالا مغایرت", "image does not match"]),
    "photo_album_mismatch": ("photo", "ناهماهنگی آلبوم با عکس اصلی", True,
        ["آلبوم با عکس اصلی متفاوت", "تصاویر آلبوم متفاوت",
         "آلبوم متفاوت", "album differs", "album image differs",
         "طرح های متفاوت در آلبوم", "different designs",
         "مدل های متفاوت در آلبوم", "آلبوم با اصلی متفاوت"]),
    "photo_album_count": ("photo", "تعداد عکس آلبوم ناکافی", True,
        ["آلبوم تک عکس", "album=1", "album <2", "حداقل دو عکس",
         "تعداد عکس های آلبوم", "تعداد تصاویر آلبوم",
         "کمتر از دو عکس", "album count", "عکس همه جانبه",
         "زوایای مختلف کالا"]),
    "photo_unit_count": ("photo", "مغایرت تعداد در عکس با واحد فروش", True,
        ["تعداد با عنوان", "مغایرت تعداد", "عکس چندتایی",
         "عکس ریسه", "تعداد واحد", "تعداد در عکس",
         "تعداد قرار داده شده در عکس اصلی",
         "چند عددی فروخته می شود",
         "تعداد دقیق آن در انتهای عنوان", "count mismatch",
         "item count", "تعداد اشیا",
         "بیش از یک عدد از کالا", "فقط یک عدد از محصول",
         "تعداد کالا در عکس اصلی", "تعداد کالای در عکس اصلی"]),
    "photo_hand_model": ("photo", "دست/مدل/مانکن در عکس", True,
        ["دست در عکس", "روی دست", "انگشت", "روی مچ", "مدلینگ",
         "مانکن", "mannequin", "hand in photo", "on hand",
         "hand-held", "hand held"]),
    "photo_text_watermark": ("photo", "متن/لوگو/واترمارک در عکس", True,
        ["واترمارک", "متن روی عکس", "متن در عکس", "لوگو در عکس",
         "watermark", "text in image", "no text", "بدون متن",
         "infographic"]),
    "photo_extra_object": ("photo", "شیء اضافی/استند در عکس", True,
        ["شیء اضافی", "جسم خارجی", "اشیای اضافی", "استند",
         "به همراه جعبه", "جعبه را از عکس اصلی حذف",
         "المان‌های اضافه", "استیکر",
         "foreign object", "extra object", "اجزای جانبی",
         "قطعات جانبی"]),
    "photo_background_color": ("photo", "پس‌زمینهٔ رنگی/طرح‌دار (سفید لازم)", False,
        ["پس زمینه رنگی", "زمینه رنگی", "پس زمینه طرح دار",
         "colored background", "patterned background",
         "زمینه را به سفید"]),
    "photo_background": ("photo", "پس‌زمینهٔ کثیف/لکه/نایکدست", True,
        ["پس زمینه", "لکه", "background", "stains",
         "dirty background", "زمینه کثیف"]),
    "photo_shadow": ("photo", "سایه در عکس", True,
        ["سایه", "shadow"]),
    "photo_halo_edge": ("photo", "هاله/دوربری/لبهٔ دندانه‌دار", True,
        ["هاله", "دوربری نامنظم", "دوربری انجام شده", "jagged",
         "دندانه", "لبه های برش",
         "halo", "کادر باریک دور", "دارای حاشیه", "حاشیه را حذف"]),
    "photo_crop_frame": ("photo", "برش/خارج از کادر بودن کالا", True,
        ["بریده", "خارج از کادر", "برش خورده", "cropped",
         "out of frame", "کامل در قاب نیست", "قاب عکس", "crop"]),
    "photo_occupancy": ("photo", "اشغال قاب/چیدمان/وسط‌نبودن", True,
        ["درصد قاب", "وسط قاب", "چیدمان", "arrangement",
         "layout", "کوچک در قاب", "بزرگ در قاب", "occupancy",
         "off center", "خارج از مرکز", "فضای سفید اطراف کالا",
         "بزرگ تر و واضح تر دیده شود",
         "در مرکز تصویر نیست", "مرکز قاب تصویر"]),
    "photo_angle_view": ("photo", "زاویه/نمای نامناسب عکس", True,
        ["زاویه عکس", "زاویه نامناسب", "نمای تخت", "سه ربع",
         "three-quarter", "flat top", "angle wrong", "نمای بالا",
         "زاویه مستقیم", "سطح تصویر قرار نگرفته",
         "زاویه نمایش کالا"]),
    "photo_lighting_color": ("photo", "نورپردازی/تغییر رنگ کالا در عکس", True,
        ["نورپردازی", "تغییر رنگ", "نور عکس", "رنگ واقعی کالا",
         "lighting", "color changed", "تاریک بودن عکس",
         "رنگ و جزئیات دیداری کالا را تغییر",
         "روشنایی عکس"]),
    "photo_reflection_glare": ("photo", "بازتاب/انعکاس نور در عکس", True,
        ["بازتاب", "انعکاس", "reflection", "glare", "برق زدگی"]),
    "photo_quality": ("photo", "کیفیت/وضوح پایین عکس", True,
        ["کیفیت پایین", "کیفیت عکس", "وضوح پایین", "عکس تار",
         "تصویر تار", "low quality", "blur", "رزولوشن پایین",
         "low resolution"]),
    "photo_size_format": ("photo", "ابعاد/فرمت/حجم فایل عکس", False,
        ["ابعاد عکس", "سایز عکس", "فرمت عکس", "حجم فایل عکس",
         "image dimensions", "image format", "نسبت ابعاد عکس"]),
    "photo_missing": ("photo", "نبود عکس/آپلودنشدن", True,
        ["بدون عکس", "عکس ندارد", "تصویر ندارد", "no photo",
         "عکس آپلود نشده", "عکس کامل تازه"]),
    "photo_main": ("photo", "عکس اصلی (بدون ایراد مشخص)", True,
        ["عکس اصلی", "main photo", "main image"]),
    "photo_album": ("photo", "آلبوم عکس (بدون ایراد مشخص)", True,
        ["آلبوم", "album"]),
    "photo_other": ("photo", "عکس (مرحلهٔ عکس علامت‌دار، ایراد نامشخص)", True,
        ["مرحله عکس", "photo step", "ایراد عکس", "مشکل عکس",
         "علامت رد در عکس", "عکس هم قرمز", "عکس قرمز",
         "علامت رد در مرحله عکس"]),
    # ---- non-photo (specific first, generic last) ----
    "title_model_mismatch": ("non_photo", "مغایرت مدل/عنوان با عکس یا کالا", True,
        ["مدل با عکس", "مدل در عنوان اشتباه", "عنوان و مدل با",
         "مدل عنوان با تصاویر", "مغایرت مدل و عکس",
         "مدل با تصاویر", "title/model do not match",
         "model in title is wrong"]),
    "title_format": ("non_photo", "فرمت/ساختار/نقص عنوان فارسی", True,
        ["فرمت عنوان", "ساختار عنوان", "عنوان ناقص",
         "عنوان دارای خطا", "عنوان فارسی ناقص",
         "ماهیت + برند + مدل", "عنوان پیشنهادی",
         "suggested title", "عنوان اشتباه", "اصلاح عنوان",
         "عنوان کامل نیست", "عنوان رد",
         "عنوان فارسی کالا باید شامل",
         "عنوان فارسی کالا باید به صورت",
         "نوع کالا + نام برند + مدل"]),
    "title_en": ("non_photo", "عنوان انگلیسی", False,
        ["عنوان انگلیسی", "english title"]),
    "title_promotional": ("non_photo", "کلمات تبلیغاتی/تکرار در عنوان", False,
        ["کلمات تبلیغاتی در عنوان", "تکرار کلمه در عنوان",
         "keyword stuffing"]),
    "model_code": ("non_photo", "فیلد/کد مدل (خالی، اشتباه، غیر یکتا)", True,
        ["فیلد مدل", "مدل خالی", "model field", "مدل نباید",
         "کد مدل اشتباه", "مدل غیر یکتا", "مدل یکتا نیست",
         "model code wrong", "به عنوان مدل نمی توان"]),
    "title": ("non_photo", "عنوان (بدون ایراد مشخص)", True,
        ["عنوان", "title"]),
    "description_mismatch": ("non_photo", "مغایرت شرح با عنوان/مشخصات/ادعای نادرست", True,
        ["توضیحات با عنوان", "شرح با عنوان",
         "description mismatch", "مغایرت توضیحات",
         "توضیحات مغایرت", "ادعای درمانی", "ادعای انرژی",
         "calming-energy", "شرح کالا اشتباه", "توضیحات اشتباه"]),
    "description_promotional": ("non_photo", "متن تبلیغاتی/قیمت/گارانتی در شرح یا مشخصات", False,
        ["عبارات تبلیغاتی", "متن تبلیغاتی", "نام فروشگاه در شرح",
         "قیمت در شرح", "گارانتی در شرح", "promotional"]),
    "description": ("non_photo", "شرح/توضیحات (بدون ایراد مشخص)", True,
        ["توضیحات", "شرح کالا", "شرح محصول", "description",
         "مزایای کالا", "معایب کالا"]),
    "category": ("non_photo", "دسته‌بندی/ماهیت کالا اشتباه", True,
        ["دسته بندی", "دسته کالا", "ماهیت کالا اشتباه",
         "گروه کالایی انتخاب شده", "ماهیت کالا به اشتباه",
         "دسته اشتباه", "category rejected", "زیردسته اشتباه"]),
    "brand_origin_country": ("non_photo", "کشور مبدأ برند", True,
        ["کشور مبدا", "مبدا برند", "brand-origin",
         "origin previous", "country-of-origin",
         "country of origin"]),
    "authenticity_non_original": ("non_photo", "اصالت/نشان غیراصل/برند روی کالا", True,
        ["غیراصل", "غیر اصل", "اصالت کالا", "نشان غیر",
         "لوگو یا نام برند", "برند معروف", "authenticity"]),
    "brand": ("non_photo", "برند (بدون ایراد مشخص)", True,
        ["برند اشتباه", "برند ثبت نشده", "نام برند اشتباه",
         "برند کالا", "برند رد", "brand wrong",
         "برند انتخاب‌شده با اطلاعات کالا مطابقت ندارد"]),
    "attributes_missing": ("non_photo", "مشخصات/فیلد اجباری ناقص یا خالی", False,
        ["مشخصات ناقص", "فیلد اجباری", "ویژگی ثبت نشده",
         "مشخصات خالی", "مشخصه خالی", "attribute missing"]),
    "material_wrong": ("non_photo", "جنس/متریال اشتباه", False,
        ["جنس اشتباه", "جنس کالا اشتباه", "متریال اشتباه",
         "material wrong"]),
    "color_wrong": ("non_photo", "رنگ اشتباه در مشخصات/عنوان", False,
        ["رنگ اشتباه", "رنگ کالا مغایرت", "color wrong"]),
    "stone_identity": ("non_photo", "نوع/نام/هویت سنگ اشتباه یا نامشخص", True,
        ["نوع سنگ اشتباه", "نام سنگ اشتباه", "هویت سنگ",
         "سنگ نامشخص", "نام سنگ ها فقط در تصویر",
         "فهرست دقیق نام", "stone identity"]),
    "gender_suitable_for": ("non_photo", "مناسب برای/جنسیت اشتباه", False,
        ["مناسب برای اشتباه", "جنسیت اشتباه",
         "suitable for wrong"]),
    "size_wrong": ("non_photo", "سایز/اندازهٔ اشتباه", False,
        ["سایز اشتباه", "اندازه اشتباه", "size wrong"]),
    "ring_size": ("non_photo", "سایز انگشتر نامعلوم/اشتباه", True,
        ["سایز انگشتر", "سایز نامعلوم", "ring size"]),
    "attributes_specs": ("non_photo", "مشخصات/ویژگی‌ها (بدون ایراد مشخص)", True,
        ["مشخصات", "ویژگی ها", "specs", "attributes",
         "ویژگی های انتخاب شده", "موارد انتخاب شده در این بخش",
         "مقدار انتخاب‌شده در این بخش", "موارد انتخاب‌شده در این بخش",
         "ویژگی‌های انتخاب‌شده در این بخش"]),
    "package_dimensions": ("non_photo", "ابعاد/واحد ابعاد بسته‌بندی", True,
        ["ابعاد بسته", "واحد ابعاد", "ابعاد قبلی",
         "dimension unit", "package dimension", "15×15×15",
         "واحد پیش فرض", "مقدار وارد شده صحیح نیست",
         "غلط‌های املایی یا نگارشی"]),
    "package_weight": ("non_photo", "وزن بسته‌بندی", True,
        ["وزن بسته", "package weight"]),
    "product_dimensions": ("non_photo", "ابعاد کالا", True,
        ["ابعاد کالا", "ابعاد محصول", "product dimension"]),
    "dimensions_weight": ("non_photo", "ابعاد/وزن (بدون ایراد مشخص)", True,
        ["ابعاد", "وزن", "میلیمتر", "سانتیمتر", "dimensions",
         "weight"]),
    "sales_unit_pack": ("non_photo", "واحد فروش/پک/اقلام همراه", True,
        ["واحد فروش", "بسته بندی فروش", "بدون زنجیر",
         "همراه زنجیر", "sale unit", "پک فروش", "pack of"]),
    "price_reference": ("non_photo", "قیمت مرجع", True,
        ["قیمت مرجع", "reference price"]),
    "price_out_of_band": ("non_photo", "قیمت خارج از بازه/اشتباه", False,
        ["بازه قیمت", "خارج از بازه", "قیمت فروش اشتباه",
         "قیمت اشتباه", "price band"]),
    "stock": ("non_photo", "موجودی", True,
        ["موجودی", "stock"]),
    "variant": ("non_photo", "تنوع (رنگ/سایز) اشتباه یا ناقص", False,
        ["تنوع اشتباه", "تنوع ناقص", "رنگ تنوع", "سایز تنوع",
         "variant wrong"]),
    "warranty": ("non_photo", "گارانتی/ضمانت", False,
        ["گارانتی", "ضمانت کالا", "warranty"]),
    "shipping_lead_time": ("non_photo", "زمان آماده‌سازی/ارسال", False,
        ["زمان آماده سازی", "زمان ارسال", "هزینه ارسال اشتباه",
         "lead time", "shipping time"]),
    # ---- moderation / duplicate ----
    "prohibited_approved_price": ("moderation", "کالای ممنوعه/نیازمند قیمت مصوب", True,
        ["ممنوعه", "قیمت مصوب", "prohibited", "approved price"]),
    "license_permit": ("moderation", "مجوز/مدرک لازم فروش", False,
        ["نیاز به مجوز", "مجوز لازم", "مدرک لازم", "مجوز فروش",
         "license required"]),
    "moderation_policy": ("moderation", "نقض قوانین/محتوای نامناسب", False,
        ["نقض قوانین", "محتوای نامناسب", "محتوای ممنوع",
         "نماد اسلامی", "policy violation", "شئونات اسلامی"]),
    "moderation_deleted": ("moderation", "حذف ممیزی", True,
        ["حذف ممیزی", "حذف شده ممیزی", "moderation_deleted",
         "moderation_removed", "moderation"]),
    "duplicate": ("duplicate", "کالای تکراری", True,
        ["کالای تکراری", "محصول تکراری", "ثبت تکراری",
         "پرونده تکراری", "duplicate product", "duplicate_of",
         "تکراری"]),
    # ---- last resorts ----
    "other": ("other", "سایر (متن خوانده‌شده، طبقه‌بندی‌نشدنی)", True, []),
    "unknown": ("unknown", "نامشخص (دلیل خوانده نشده)", True, []),
}

# generic family value -> specific siblings that suppress it
GENERIC_SUPPRESSION = {
    "photo_main": [v for v, (g, *_r) in REASON_TAXONOMY.items()
                   if g == "photo" and v not in
                   ("photo_main", "photo_album", "photo_other")],
    "photo_album": ["photo_album_mismatch", "photo_album_count",
                    "photo_duplicate_image"],
    "title": ["title_model_mismatch", "title_format", "title_en",
              "title_promotional"],
    "description": ["description_mismatch",
                    "description_promotional"],
    "brand": ["brand_origin_country", "authenticity_non_original"],
    "attributes_specs": ["attributes_missing", "material_wrong",
                         "color_wrong", "stone_identity",
                         "gender_suitable_for", "size_wrong",
                         "ring_size"],
    "dimensions_weight": ["package_dimensions", "package_weight",
                          "product_dimensions"],
}

UNREAD_MARKERS = ("هنوز خوانده نشده", "دلیل خوانده نشده",
                  "reason not read", "not read yet",
                  "reason not shown", "per-item reason not",
                  "not yet read",
                  "منتظر خواندن دلیل", "دلیل جدید عکس از مرحله",
                  "دیده نشد", "خوانده نشد", "→", "کالا تایید نشده",
                  "آن را ویرایش کنید",
                  "returned needs-edit; submitted",
                  "status=deletion_requested",
                  "status=pending_decision", "status=resolved",
                  "matching round")

# generic family values need rejection context in the text, else a
# mere mention (keeper title, main photo of the holder, a
# resubmission note) is not a rejection reason
REJECTION_CONTEXT = (" رد ", "رد شد", "ردشده", "ایراد", "مشکل",
                     "علامت", "قرمز", "نیاز به ویرایش", "برگشت",
                     "مسدود", "پارک", "flagged", "gated",
                     "rejected", "needs_edit", "needs-edit",
                     "needs edit", "panel:", "دلیل رد", "علت رد",
                     "مغایرت", "ناهمخوان", "اشتباه")
CONTEXT_GATED_GENERICS = ("photo_main", "photo_album", "title",
                          "description", "attributes_specs",
                          "dimensions_weight")


def _normalize(text):
    t = (text or "").lower()
    for a, b in (("ي", "ی"), ("ك", "ک"), ("ة", "ه"),
                 ("\u200c", " "), ("\u0640", ""),
                 ("\u0654", "")):
        t = t.replace(a, b)
    return re.sub(r"\s+", " ", t)


_NORM_PATTERNS = {
    value: [_normalize(p) for p in patterns]
    for value, (_g, _l, _o, patterns) in REASON_TAXONOMY.items()}


def reason_group(code):
    """Group of a taxonomy value; legacy coarse codes map too
    ('photo' -> photo, 'prohibited_or_approved_price' ->
    moderation). Unknown codes -> 'unknown', never guessed."""
    if code in REASON_TAXONOMY:
        return REASON_TAXONOMY[code][0]
    return {"photo": "photo",
            "prohibited_or_approved_price": "moderation",
            "spec": "non_photo", "title": "non_photo",
            "category": "non_photo"}.get(code, "unknown")


PHOTO_REASONS = {k for k, (g, *_r) in REASON_TAXONOMY.items()
                 if g == "photo"}
NON_PHOTO_REASONS = {k for k, (g, *_r) in REASON_TAXONOMY.items()
                     if g == "non_photo"}
# codes that positively prove a non-photo rejection (evidence)
NON_PHOTO_EVIDENCE = NON_PHOTO_REASONS | {
    k for k, (g, *_r) in REASON_TAXONOMY.items()
    if g in ("moderation", "duplicate")}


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



def _reason_case_sql(col):
    """SQL CASE mirroring classify_reasons' primary (most specific)
    code for dk_products.rejection_reason_enum, generated from the
    same taxonomy patterns (single source). Text is normalized in
    SQL (ZWNJ/Arabic letters) like the Python classifier. Null
    stays null; unread/synthetic text -> 'unknown'; read but
    unclassifiable -> 'other'."""
    norm = (f"replace(replace(replace({col},'\u200c',' '),"
            f"'ي','ی'),'ك','ک')")
    whens = []
    ordered = [v for v in REASON_TAXONOMY
               if v not in CONTEXT_GATED_GENERICS] + \
        [v for v in REASON_TAXONOMY
         if v in CONTEXT_GATED_GENERICS]
    for value in ordered:
        if value in ("other", "unknown"):
            continue
        pats = _NORM_PATTERNS[value]
        if not pats:
            continue
        cond = " OR ".join(
            f"{norm} LIKE '%{p.replace(chr(39), chr(39)*2)}%'"
            for p in pats)
        if value in CONTEXT_GATED_GENERICS:
            ctx = " OR ".join(
                f"{norm} LIKE '%{k}%'" for k in REJECTION_CONTEXT)
            cond = f"({cond}) AND ({ctx})"
        whens.append(f"WHEN {cond} THEN '{value}'")
    unread = " OR ".join(
        [f"{norm} LIKE '%{m}%'" for m in
         ("هنوز خوانده نشده", "دلیل خوانده نشده", "خوانده نشد",
          "outcome=%", "status=deletion_requested",
          "status=pending_decision", "status=resolved",
          "کالا تایید نشده", "→")]
        + [f"{col} LIKE '|%'"])
    # specific evidence wins over unread markers, like the Python
    # classifier; unread/table-row notes only decide otherwise
    return (f"CASE WHEN {col} IS NULL OR {col}='' THEN NULL "
            f"WHEN {col} LIKE 'outcome=%' THEN 'unknown' "
            + " ".join(whens)
            + f" WHEN ({norm} LIKE '%عکس%' OR {norm} LIKE "
              f"'%photo%') AND ({norm} LIKE '%علامت%' OR "
              f"{norm} LIKE '%ایراد%' OR {norm} LIKE '%مشکل%' "
              f"OR {norm} LIKE '%قرمز%' OR {norm} LIKE "
              f"'%مسدود%') THEN 'photo_other'"
            + f" WHEN {unread} THEN 'unknown'"
            + " WHEN " + " OR ".join(
                f"{norm} LIKE '%{k}%'" for k in
                REJECTION_CONTEXT + ("لطفا", "باید", "please",
                                     "must "))
            + " THEN 'other' ELSE 'unknown' END")


def _install_dk_products_reason_trigger(db):
    """Replace the coarse 4-value dk_products rejection_reason
    trigger (photo/title/other) with the full taxonomy classifier
    (seller 2026-12-28: 'other' must become rare)."""
    if not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' "
            "AND name='dk_products'").fetchone():
        return
    cols = {r[1] for r in db.execute("PRAGMA table_info(dk_products)")}
    if not {"rejection_reason", "rejection_reason_enum"} <= cols:
        return
    case = _reason_case_sql('NEW."rejection_reason"')
    for ev in ("INSERT", 'UPDATE OF "rejection_reason"'):
        trg = ("enum_sync_dk_products_rejection_reason_"
               + ev.split()[0].lower())
        db.execute(f'DROP TRIGGER IF EXISTS "{trg}"')
        db.execute(
            f'CREATE TRIGGER "{trg}" AFTER {ev} ON "dk_products" '
            f'BEGIN UPDATE "dk_products" SET '
            f'"rejection_reason_enum" = {case} '
            f'WHERE rowid=NEW.rowid; END')


def primary_reason(text):
    """Most specific single code for a reason text (first in
    taxonomy order), for one-value columns."""
    return classify_reasons(text)[0]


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
    for i, (value, (group, label, observed, _pats)) in enumerate(
            REASON_TAXONOMY.items()):
        desc = (f"group={group}; "
                f"{'observed' if observed else 'anticipated'}; "
                "rejection-reason taxonomy 2026-12-28")
        for domain in ("registration_reason",
                       "rejection_reason_code",
                       "rejection_category"):
            db.execute(
                "INSERT INTO enum_registry"
                "(domain,value,label_fa,description,sort_order,"
                "active) VALUES (?,?,?,?,?,1) "
                "ON CONFLICT(domain,value) DO UPDATE SET "
                "label_fa=excluded.label_fa, "
                "description=excluded.description, "
                "sort_order=excluded.sort_order, active=1",
                (domain, value, label, desc, i))
    # legacy coarse dk_products code, kept registered so old rows
    # stay valid; new writes classify specifically (trigger below)
    for domain, value, label in (
            ("rejection_reason_code", "photo", "عکس (قدیمی)"),
            ("rejection_category", "category", "دسته‌بندی (قدیمی)"),
            ("rejection_category", "spec", "مشخصات (قدیمی)")):
        db.execute(
            "INSERT OR IGNORE INTO enum_registry"
            "(domain,value,label_fa,description,sort_order,active) "
            "VALUES (?,?,?,'legacy coarse code, superseded "
            "2026-12-28',900,1)", (domain, value, label))
    _install_dk_products_reason_trigger(db)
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
    preserved, specific before generic). Empty/unread/synthetic
    text -> ['unknown'] (reason unread, never a classification);
    read text with no taxonomy match -> ['other'] (exact text kept
    by caller, surfaced in the review list). Never a guess."""
    t = _normalize(text)
    if not t.strip() or t.strip().startswith("outcome="):
        return ["unknown"]
    found = [value for value in REASON_TAXONOMY
             if value not in ("other", "unknown")
             and any(p in t for p in _NORM_PATTERNS[value])]
    # generic photo mention with rejection context but no specific
    # photo sub-reason
    if not any(v in PHOTO_REASONS for v in found) \
            and ("عکس" in t or "photo" in t) \
            and any(k in t for k in (" رد ", "رد شد", "ردشده",
                                      "ایراد", "مشکل", "مسدود",
                                      "نیاز به ویرایش", "علامت",
                                      "قرمز")):
        found.append("photo_other")
    if "photo_other" in found and any(
            v in PHOTO_REASONS and v != "photo_other"
            for v in found):
        found.remove("photo_other")
    # duplicate-image evidence alone is not a duplicate product
    if "photo_duplicate_image" in found and "duplicate" in found \
            and not any(p in t for p in
                        ("کالای تکراری", "محصول تکراری",
                         "ثبت تکراری", "پرونده تکراری",
                         "duplicate product", "duplicate_of")):
        found.remove("duplicate")
    if not any(k in t for k in REJECTION_CONTEXT):
        found = [v for v in found
                 if v not in CONTEXT_GATED_GENERICS]
    for generic, specifics in GENERIC_SUPPRESSION.items():
        if generic in found and any(s in found for s in specifics):
            found.remove(generic)
    # a specific code anywhere makes generic family mentions
    # (title/photo-main/specs named as reference) noise
    if any(v not in CONTEXT_GATED_GENERICS for v in found):
        found = [v for v in found
                 if v not in CONTEXT_GATED_GENERICS]
    if found:
        order = {v: i for i, v in enumerate(REASON_TAXONOMY)}
        return sorted(found, key=lambda v: (
            v in CONTEXT_GATED_GENERICS, order[v]))
    if any(m in t for m in UNREAD_MARKERS) \
            or t.strip().startswith("|"):
        # unread placeholder, or a mined table row whose reason
        # cell (if any) did not classify: not a read reason
        return ["unknown"]
    # 'other' is a read rejection reason we cannot classify yet;
    # a note without rejection/imperative context is not a read
    # reason at all -> unknown, not other
    if any(k in t for k in REJECTION_CONTEXT) or any(
            k in t for k in ("لطفا", "باید", "please", "must ")):
        return ["other"]
    return ["unknown"]



def classify_event_reasons(event_type, text):
    """Reason codes for one experience event: text classification
    plus event-type evidence (a duplicate event is duplicate, a
    photo_rejected event has at least photo_other). Submission /
    approval events carry only specific codes mentioned, never
    unknown/other placeholders."""
    codes = classify_reasons(text)
    if event_type in ("submitted", "correction_submitted",
                      "approved", "in_review", "score_recorded"):
        return [c for c in codes if c not in ("unknown", "other")]
    if event_type == "photo_rejected" and not any(
            c in PHOTO_REASONS for c in codes):
        codes = ["photo_other"] + [
            c for c in codes if c not in ("unknown", "other")]
    if event_type == "duplicate" and "duplicate" not in codes:
        codes = [c for c in codes
                 if c not in ("unknown", "other")] + ["duplicate"]
    order = {v: i for i, v in enumerate(REASON_TAXONOMY)}
    return sorted(codes, key=lambda v: (
        v in CONTEXT_GATED_GENERICS, order[v]))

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
        reasons = classify_event_reasons(event, reason)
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
