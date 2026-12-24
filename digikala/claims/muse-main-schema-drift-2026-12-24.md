# ادعای آشتی drift اسکیما و دیتابیس زنده

- وضعیت: بسته شد — ۲۴ دسامبر ۲۰۲۶ (گزارش: accounts/muse-main/schema-drift-2026-12-24.md)
- اکانت: muse-main
- منبع مشترک: `digikala/schema_v4.sql`، `digikala/canonical.sql` و دو نمای canonical زنده (`v_digikala_registration_queue`، `v_low_stock`)
- کار: نگاشت «حل شده»←closed در تریگر وضعیت تیکت، افزودن `account_claims` + ایندکس ضد ادعای دوتایی + ۸ تریگر `enum_chk_*` به اسکیما، به‌روزرسانی دو نمای زنده، بازتولید canonical.sql و تست رفت‌وبرگشت. تأیید اختصاصی ۲۴ دسامبر ۲۰۲۶.
