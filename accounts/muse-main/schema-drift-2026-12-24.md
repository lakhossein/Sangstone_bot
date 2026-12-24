# آشتی drift اسکیما و دیتابیس زنده — اعمال شد ۲۴ دسامبر ۲۰۲۶

تأیید اختصاصی: «پچ drift اسکیما را اعمال کن». بکاپ پیش از تغییر: `data/backups/canonical-before-schema-drift-2026-12-24.db` (integrity سالم).

## اعمال‌شده

1. `digikala/schema_v4.sql`: نگاشت «حل شده»←`closed` در هر دو تریگر insert/update وضعیت تیکت؛ جدول `account_claims` + ایندکس یکتای جزئی `account_claims_active_key` + ۸ تریگر `enum_chk_*` (basalam_alerts ×۴، basalam_daily_snapshots ×۲، basalam_product_tracking ×۲)؛ فیلتر عکس حذف‌نرم در `v_basalam_product_photo_best`.
2. دو نمای زنده canonical با تعریف اسکیما جایگزین شدند: `v_digikala_registration_queue` (اصلاح حفره دسته ۲۷۶؛ صف ۲۱۳ ← ۱۲۹) و `v_low_stock` (فیلتر `deleted_at IS NULL`؛ ۷ ردیف ثابت).
3. `canonical.sql` بازتولید شد.

## راستی‌آزمایی رفت‌وبرگشت (بازوارد canonical.sql در دیتابیس تازه)

- تیکت «حل شده»: ۲۱، با `status_enum=closed`: ۲۱، `unknown`: ۰.
- صف ثبت: ۱۲۹؛ موجودی کم: ۷؛ تریگرها: ۲۷۲ (= زنده)؛ `account_claims` و ایندکسش حاضر.
- ادعای دوم روی یک کلید با خطای یکتایی رد شد.
- integrity سالم، نقض FK صفر.
- `check_data_freshness.py --full`: سالم (matches=2063).
- sync_health ربات: ok، هش‌های محتوا برابر؛ ربات فعال.

تصمیم باز گزارش: افزودن `account_claims` به فهرست خروجی عمومی `export_canonical.py` یا فقط اسکیمای خالی آن — فعلاً فقط اسکیما (جدول خالی است؛ ادعاها در فایل‌های ریپو هستند). همگام‌سازی مرکزی در اجرای روزانه بعدی.
