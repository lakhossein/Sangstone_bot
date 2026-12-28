# لاگ تمیز ثبت و اصلاح کالا (فروشنده، ۲۳ دسامبر ۲۰۲۶)

دستور فروشنده: «خب حداقل برای اصلاحات جدید این کار رو انجام بده تا امتیازها تکمیل بشه. دلیل ردها معلوم بشه. دلایل غیرعکسی هم اهمیت داره. یعنی می‌خوام به غیر از عکس رو هم دلیل براش ثبت کنی که بعدا روی اون‌ها هم تحلیل انجام بدیم. خلاصه می‌خوام یه سری لاگ تر و تمیز اضافه کنی که بعدا ازش استفاده کنیم.» و پیش از آن: «ولی در کل می‌خوام بردی کالاهای قبلی ثبت شده هم امتیاز ثبت بشه از لاگ‌های قدیمی‌ای که براش وجود داره. نمی‌خوام تجربه کسب شده در وارد کردن محصولات قبلی از دست بره.»

## جدول‌ها (canonical، منبع واحد)

- `dk_registration_coverage` — یک ردیف برای هر کالای زنده دیجی‌کالا: pid تطبیق قطعی، بهترین عکس باسلام و امتیازش، یا دلیل صریح بی‌امتیازی (`unscored_no_match` / `unscored_no_basalam_photo`). برای بدون‌تطبیق pid حدس زده نمی‌شود.
- `dk_registration_experience` — لاگ رویداد append-only: `dkp`، `pid`، `batch_no`، `actor` (اکانت)، `event_type`، `status_before`/`status_after`، `photo_id` + `score` + `scorer_version` + `threshold`، `event_at`، `source` (منشأ)، `confidence` و متن عین دلیل پنل در `reason_text`. تجربه استخراج‌شده از لاگ‌های قدیمی (منبع `legacy-report:<فایل>` و `canonical:<لاگ>`) و رویدادهای تازه در همین یک جدول‌اند؛ وضعیت فعلی هیچ رویداد قبلی را پاک نمی‌کند.
- `dk_registration_event_reasons` — یک ردیف برای هر دلیل هر رویداد با `reason_enum` قابل کوئری و متن عین دلیل. چند دلیل یک رویداد همه نگه داشته می‌شوند. دلایل غیرعکسی هم‌سنگ دلایل عکسی‌اند.

## طبقه‌بندی دلیل (`registration_reason` در enum_registry)

طبقه‌بندی دولایهٔ کامل دلایل رد دیجی‌کالا (فروشنده ۲۸ دسامبر ۲۰۲۶: «یه سری enum کامل تعریف کن که تمام حالت‌های رد در دیجی‌کالا رو شامل بشه که از سایر کمتر استفاده بشه، هم عکسی هم غیرعکسی»). منبع واحد: `REASON_TAXONOMY` در `digikala/registration_log.py` (گروه، برچسب فارسی، مشاهده‌شده/پیش‌بینی‌شده از مراحل ویزارد پنل، الگوهای متنی)؛ همان طبقه‌بند در `photo_feedback.py`، `mine_claim_reasons.py`، `enrich_canonical_from_logs.py` و تریگر `dk_products.rejection_reason_enum` (دامنهٔ `rejection_reason_code`، CASE تولیدشده از همان الگوها) استفاده می‌شود. گروه با `reason_group()` خوانده می‌شود، نه پیشوند رشته. مقادیر قدیمی معنایشان را حفظ کرده‌اند؛ مقادیر تازه خانواده‌های کلی را می‌شکنند و مقدار کلی خانواده وقتی هم‌خانوادهٔ مشخصی هست حذف می‌شود. `unknown` یعنی دلیل خوانده نشده (هرگز طبقه‌بندی نیست)؛ `other` یعنی متن دقیق خوانده شده ولی هنوز طبقه‌بندی‌نشدنی است، متن عیناً می‌ماند و در فهرست بازبینی `reason_completeness` (`other_review`/`other_event_texts`) می‌آید تا طبقه‌بندی بهتر شود. چند دلیل یک کالا چند ردیف می‌ماند.

عکسی: `photo_reference_link` (لینک/نمونهٔ عکس مرجع کارشناس), `photo_duplicate_image` (عکس تکراری بین کالاها), `photo_wrong_product` (عکس کالای دیگر/ناهمخوان با کالا), `photo_album_mismatch` (ناهماهنگی آلبوم با عکس اصلی), `photo_album_count` (تعداد عکس آلبوم ناکافی), `photo_unit_count` (مغایرت تعداد در عکس با واحد فروش), `photo_hand_model` (دست/مدل/مانکن در عکس), `photo_text_watermark` (متن/لوگو/واترمارک در عکس), `photo_extra_object` (شیء اضافی/استند در عکس), `photo_background_color` (پس‌زمینهٔ رنگی/طرح‌دار (سفید لازم)، پیش‌بینی‌شده), `photo_background` (پس‌زمینهٔ کثیف/لکه/نایکدست), `photo_shadow` (سایه در عکس), `photo_halo_edge` (هاله/دوربری/لبهٔ دندانه‌دار), `photo_crop_frame` (برش/خارج از کادر بودن کالا), `photo_occupancy` (اشغال قاب/چیدمان/وسط‌نبودن), `photo_angle_view` (زاویه/نمای نامناسب عکس), `photo_lighting_color` (نورپردازی/تغییر رنگ کالا در عکس), `photo_reflection_glare` (بازتاب/انعکاس نور در عکس), `photo_quality` (کیفیت/وضوح پایین عکس), `photo_size_format` (ابعاد/فرمت/حجم فایل عکس، پیش‌بینی‌شده), `photo_missing` (نبود عکس/آپلودنشدن), `photo_main` (عکس اصلی (بدون ایراد مشخص)), `photo_album` (آلبوم عکس (بدون ایراد مشخص)), `photo_other` (عکس (مرحلهٔ عکس علامت‌دار، ایراد نامشخص)).

غیرعکسی: `title_model_mismatch` (مغایرت مدل/عنوان با عکس یا کالا), `title_format` (فرمت/ساختار/نقص عنوان فارسی), `title_en` (عنوان انگلیسی، پیش‌بینی‌شده), `title_promotional` (کلمات تبلیغاتی/تکرار در عنوان، پیش‌بینی‌شده), `model_code` (فیلد/کد مدل (خالی، اشتباه، غیر یکتا)), `title` (عنوان (بدون ایراد مشخص)), `description_mismatch` (مغایرت شرح با عنوان/مشخصات/ادعای نادرست), `description_promotional` (متن تبلیغاتی/قیمت/گارانتی در شرح یا مشخصات، پیش‌بینی‌شده), `description` (شرح/توضیحات (بدون ایراد مشخص)), `category` (دسته‌بندی/ماهیت کالا اشتباه), `brand_origin_country` (کشور مبدأ برند), `authenticity_non_original` (اصالت/نشان غیراصل/برند روی کالا), `brand` (برند (بدون ایراد مشخص)), `attributes_missing` (مشخصات/فیلد اجباری ناقص یا خالی، پیش‌بینی‌شده), `material_wrong` (جنس/متریال اشتباه، پیش‌بینی‌شده), `color_wrong` (رنگ اشتباه در مشخصات/عنوان، پیش‌بینی‌شده), `stone_identity` (نوع/نام/هویت سنگ اشتباه یا نامشخص), `gender_suitable_for` (مناسب برای/جنسیت اشتباه، پیش‌بینی‌شده), `size_wrong` (سایز/اندازهٔ اشتباه، پیش‌بینی‌شده), `ring_size` (سایز انگشتر نامعلوم/اشتباه), `attributes_specs` (مشخصات/ویژگی‌ها (بدون ایراد مشخص)), `package_dimensions` (ابعاد/واحد ابعاد بسته‌بندی), `package_weight` (وزن بسته‌بندی), `product_dimensions` (ابعاد کالا), `dimensions_weight` (ابعاد/وزن (بدون ایراد مشخص)), `sales_unit_pack` (واحد فروش/پک/اقلام همراه), `price_reference` (قیمت مرجع), `price_out_of_band` (قیمت خارج از بازه/اشتباه، پیش‌بینی‌شده), `stock` (موجودی), `variant` (تنوع (رنگ/سایز) اشتباه یا ناقص، پیش‌بینی‌شده), `warranty` (گارانتی/ضمانت، پیش‌بینی‌شده), `shipping_lead_time` (زمان آماده‌سازی/ارسال، پیش‌بینی‌شده).

ممیزی/ممنوعه: `prohibited_approved_price` (کالای ممنوعه/نیازمند قیمت مصوب), `license_permit` (مجوز/مدرک لازم فروش، پیش‌بینی‌شده), `moderation_policy` (نقض قوانین/محتوای نامناسب، پیش‌بینی‌شده), `moderation_deleted` (حذف ممیزی).

تکراری: `duplicate` (کالای تکراری).

سایر: `other` (سایر (متن خوانده‌شده، طبقه‌بندی‌نشدنی)).

نامشخص: `unknown` (نامشخص (دلیل خوانده نشده)).

## ثبت خودکار و دستی

- اسنپ‌شات‌های ۰۴:۰۰ و ۲۱:۰۰ (`digikala/photo_feedback.py --capture`) هر نتیجه تازه را خودکار در لاگ می‌نویسند؛ رد نیازمند ویرایش با سابقه رد عکسی در لاگ، غیرعکسی طبقه‌بندی نمی‌شود.
- حسابداری هر دسته (هر دو اکانت) برای هر ارسال/اصلاح/ارسال مجدد همان نوبت صدا می‌زند:

```python
import registration_log as rl
rl.log_event(db, dkp="DKP-...", event_type="correction_submitted",
             actor="muse-main",            # یا muse-thomas
             batch_no=302,
             status_before="needs_edit", status_after="in_review",
             reason_text="متن عین دلیل پنل که اصلاح شد",
             source="registration-log:batch302")
```

امتیاز و عکس از تطبیق قطعی و بهترین عکس باسلام خودکار پر می‌شود. ثبت تکراری همان رویداد بی‌اثر است (idempotent).

- اولویت امتیاز فقط صف ثبت کالای تازه است؛ دسته‌های نیاز به ویرایش با امتیاز بازچینی نمی‌شوند، ولی رویداد و دلیلشان مثل بقیه در لاگ ثبت می‌شود.

## نماهای تحلیلی

- `v_registration_rejections_by_reason` — شمار رویداد و کالا به تفکیک ماه و `reason_enum`.
- `v_registration_events_by_batch_actor` — رویدادها به تفکیک دسته و اکانت.
- `v_registration_score_by_outcome` — توزیع امتیاز به تفکیک نوع رویداد، شامل ردهای غیرعکسی.

```sql
SELECT * FROM v_registration_rejections_by_reason
ORDER BY month DESC, events DESC;
SELECT * FROM v_registration_score_by_outcome;
SELECT reason_enum, COUNT(DISTINCT dkp) FROM
  dk_registration_event_reasons WHERE reason_enum='unknown'
  GROUP BY 1;  -- دلیل‌های هنوز خوانده‌نشده
```

ابزار: `digikala/registration_log.py` (لاگ و طبقه‌بندی)، `digikala/backfill_legacy_experience.py` (استخراج تجربه قدیمی)، تست: `digikala/test_backfill_legacy_experience.py`.
