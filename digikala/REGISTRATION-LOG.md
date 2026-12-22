# لاگ تمیز ثبت و اصلاح کالا (فروشنده، ۲۳ دسامبر ۲۰۲۶)

دستور فروشنده: «خب حداقل برای اصلاحات جدید این کار رو انجام بده تا امتیازها تکمیل بشه. دلیل ردها معلوم بشه. دلایل غیرعکسی هم اهمیت داره. یعنی می‌خوام به غیر از عکس رو هم دلیل براش ثبت کنی که بعدا روی اون‌ها هم تحلیل انجام بدیم. خلاصه می‌خوام یه سری لاگ تر و تمیز اضافه کنی که بعدا ازش استفاده کنیم.» و پیش از آن: «ولی در کل می‌خوام بردی کالاهای قبلی ثبت شده هم امتیاز ثبت بشه از لاگ‌های قدیمی‌ای که براش وجود داره. نمی‌خوام تجربه کسب شده در وارد کردن محصولات قبلی از دست بره.»

## جدول‌ها (canonical، منبع واحد)

- `dk_registration_coverage` — یک ردیف برای هر کالای زنده دیجی‌کالا: pid تطبیق قطعی، بهترین عکس باسلام و امتیازش، یا دلیل صریح بی‌امتیازی (`unscored_no_match` / `unscored_no_basalam_photo`). برای بدون‌تطبیق pid حدس زده نمی‌شود.
- `dk_registration_experience` — لاگ رویداد append-only: `dkp`، `pid`، `batch_no`، `actor` (اکانت)، `event_type`، `status_before`/`status_after`، `photo_id` + `score` + `scorer_version` + `threshold`، `event_at`، `source` (منشأ)، `confidence` و متن عین دلیل پنل در `reason_text`. تجربه استخراج‌شده از لاگ‌های قدیمی (منبع `legacy-report:<فایل>` و `canonical:<لاگ>`) و رویدادهای تازه در همین یک جدول‌اند؛ وضعیت فعلی هیچ رویداد قبلی را پاک نمی‌کند.
- `dk_registration_event_reasons` — یک ردیف برای هر دلیل هر رویداد با `reason_enum` قابل کوئری و متن عین دلیل. چند دلیل یک رویداد همه نگه داشته می‌شوند. دلایل غیرعکسی هم‌سنگ دلایل عکسی‌اند.

## طبقه‌بندی دلیل (`registration_reason` در enum_registry)

عکسی: `photo_main`، `photo_album`، `photo_background`، `photo_shadow`، `photo_crop_frame`، `photo_unit_count`، `photo_hand_model`، `photo_text_watermark`، `photo_quality`، `photo_other`.
غیرعکسی: `title`، `description`، `category`، `brand`، `attributes_specs`، `dimensions_weight`، `prohibited_approved_price`، `duplicate`، `price_reference`، `stock`، `sales_unit_pack`، `ring_size`، `moderation_deleted`.
نامشخص: `unknown` — صریح و قابل شمارش، هرگز خالی و بی‌صدا نیست.

دلیل حدس زده نمی‌شود: رد/حذف/تکراری بدون دلیل خوانده‌شده با `unknown` و یادداشت «منتظر خواندن دلیل از ویزارد ویرایش» ثبت می‌شود تا وقتی دلیل واقعی خوانده و رویداد تازه با دلیلش ثبت شود. حذف خوانده‌نشده هرگز رد عکسی شمرده نمی‌شود.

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
