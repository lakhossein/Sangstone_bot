# ادعای چک مهاجرت داده قدیمی به canonical — muse-main، ۲۰۲۶-۱۲-۲۰ ۲۱:۴۷ تهران

بعد از pull --rebase تا f303edd، داده تازه اکانت‌های دیگر از آخرین چک (bf34c6e):
- muse-thomas (be9e098): پچ `digikala/notes/registrations-2026-12-20-evening-actions.sql`
  شامل ۳۰ ثبت عصر (۹ conditional-recheck2 + ۱۲ پیش‌نویس دسته ۲۶۸ + ۹ speedmax،
  همه در حال بررسی) و ۱۴ مورد submitted-pending بدون DKP. هیچ‌یک از ۳۰ DKP در
  canonical محلی نیست؛ هر ۳۰ pid در javaheri_masih هست و دارنده تطبیق ندارد،
  پس تطبیق یک‌به‌یک بدون تعارض ساخته می‌شود. شناسه‌های action پچ (۱۳۲ تا ۱۵۴)
  با canonical محلی تداخل دارند و بازنگاشت می‌شوند؛ UPDATE گروهی پچ روی
  action ۱۳۲ محلی (دسته ۲۶۳) اعمال نمی‌شود. تداخل کد مدل DB20204/DB20208
  بازنویسی نمی‌شود و برای تصمیم می‌ماند.
- muse-thomas (f303edd): فقط ادعای دسته ۲۷۵ در حال انجام؛ داده تازه‌ای نیست
  (هر سه کالا و تطبیقشان در canonical هست).
- dot-catalog (f9aebe8): فقط غربال ورودی؛ داده کالایی تازه نیست.

بعد از اعمال: پشتیبان canonical، خروجی canonical.sql، بذر ربات
(basalam_map/digikala_catalog)، شمارش و foreign_key_check، کامیت و پوش و
ls-remote. کار پنلی انجام نمی‌شود.
