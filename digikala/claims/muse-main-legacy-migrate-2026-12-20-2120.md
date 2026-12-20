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

## نتیجه (۲۱:۵۵ تهران)
- هر ۳۰ ثبت عصر به canonical منتقل شد: dk_products ‏۲٬۶۲۹←۲٬۶۵۹، matches
  ‏۱٬۸۷۱←۱٬۹۰۱ (یک‌به‌یک، همه javaheri_masih، بدون تعارض pid)، actions ‏+۲۳
  (شناسه‌های پچ ۱۳۲–۱۵۴ به ۲۱۷–۲۳۹ بازنگاشت شدند؛ action ۱۳۲ محلی دست نخورد)،
  action_products ‏+۴۴ (شامل ۱۴ pending بدون DKP)، model_codes ‏+۲۸،
  legacy_drafts هر ۱۲ پیش‌نویس completed شد، قیمت خرید هر ۳۰ کالا و ردیف
  pricing_ramp ‏no_variant ساخته شد. foreign_key_check خالی؛ بازیابی
  canonical.sql روی SQLite خالی با همان شمارش و FK سالم تأیید شد.
- تداخل کد مدل DB20204 (DKP-23596419 در برابر DKP-23590124) و DB20208
  (DKP-23596516 در برابر DKP-23590139) بازنویسی نشد؛ تصمیم کد با فروشنده/
  muse-thomas است. ۱۴ مورد pending تا راستی‌آزمایی DKP بدون تطبیق می‌ماند.
- خروجی canonical.sql و بذر ربات (basalam_map ‏۱٬۹۰۱، digikala_catalog ‏۲٬۹۳۴)
  در ریپو و درخت زنده ربات به‌روز شد؛ نقشه زنده ربات در تازه‌سازی ۱۵ دقیقه‌ای
  بعدی از canonical آشتی می‌گیرد. کار پنلی انجام نشد. ادعا بسته شد.
