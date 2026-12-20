-- Pre-claim screening observations; no fictitious batch number, draft or DKP.
PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE IF NOT EXISTS catalog_intake_screening_issues (
  actor TEXT NOT NULL CHECK(length(trim(actor))>0),
  basalam_pid INTEGER NOT NULL CHECK(basalam_pid>0),
  code TEXT NOT NULL REFERENCES catalog_issue_codes(code)
    CHECK(code <> 'LEGACY_UNCLASSIFIED'),
  observed_at TEXT NOT NULL,
  detail TEXT NOT NULL CHECK(length(trim(detail))>0),
  evidence_ref TEXT NOT NULL CHECK(length(trim(evidence_ref))>0),
  PRIMARY KEY(actor,basalam_pid,code,observed_at)
);
CREATE INDEX IF NOT EXISTS idx_catalog_intake_screening_issue_code
ON catalog_intake_screening_issues(code,observed_at);
INSERT INTO data_dictionary(table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('catalog_intake_screening_issues','','TABLE','Catalog blockers verified before an eligible claim is opened.',NULL,'Per-account pre-claim issue logs','No batch or Digikala listing is implied.'),
('catalog_intake_screening_issues','actor','TEXT','Account recording the observation.',NULL,'Pre-claim issue log',NULL),
('catalog_intake_screening_issues','basalam_pid','INTEGER','Public Basalam product identifier.',NULL,'Basalam',NULL),
('catalog_intake_screening_issues','code','TEXT','Shared catalog issue enum.','See catalog_issue_codes','Pre-claim issue log',NULL),
('catalog_intake_screening_issues','observed_at','TEXT','Observation slot including Tehran UTC offset.',NULL,'Pre-claim issue log',NULL),
('catalog_intake_screening_issues','detail','TEXT','Concrete blocker verified against the source.',NULL,'Pre-claim issue log',NULL),
('catalog_intake_screening_issues','evidence_ref','TEXT','Relative path to repository evidence.',NULL,'Pre-claim issue log',NULL)
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',17365548,'PHOTO_SOURCE_MISSING','2026-12-18T18:48:00+03:30','نخ صورتی پررنگ یک‌متری: عکس اصلی 170767147 قرقره است؛ 170764218، 170764210 و 170764168 گروهی‌اند و یک متر جدا مشخص نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',17365991,'PHOTO_SOURCE_MISSING','2026-12-18T18:48:00+03:30','نخ زرد یک‌متری: عکس اصلی 170771742 قرقره است؛ 170764218، 170764210 و 170764168 گروهی‌اند و یک متر جدا مشخص نیست.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',18363385,'PHOTO_SOURCE_MISSING','2026-12-18T19:48:00+03:30','مهره سودالیت عددی ۸ میلی‌متری: 179364535، 179364536، 179364538 و 179364539 ریسه روی دست‌اند و دو نمای تک‌مهره موجود نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',17366106,'PHOTO_SOURCE_MISSING','2026-12-18T19:48:00+03:30','نخ ارغوانی واحد یک متر: عکس 170772973 قرقره و 170764218، 170764210 و 170764168 نماهای گروهی‌اند؛ طول یک متر جدا مشخص نیست.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',22344051,'PHOTO_SOURCE_MISSING','2026-12-18T20:48:00+03:30','گردنبند رزکوارتز و کارنلین: فقط عکس 214815157؛ نمای دوم مستقل در منبع نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',25257833,'PHOTO_SOURCE_MISSING','2026-12-18T20:48:00+03:30','دستبند هفت‌سنگ: فقط عکس 247546633؛ نمای دوم مستقل در منبع نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',22342700,'PHOTO_SOURCE_MISSING','2026-12-18T20:48:00+03:30','دستبند سیترین: عکس‌های 214805554 و 214805603 بررسی شدند؛ نمای مستقل دوم برای واحد فروش احراز نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',24464810,'PHOTO_SOURCE_MISSING','2026-12-18T20:48:00+03:30','گردنبند عقیق خزه‌ای: در دو عکس 239536785 و 239536783 زنجیر از کادر بیرون یا زیر بسته‌بندی است؛ نمای کامل زنجیر وجود ندارد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',18767856,'PHOTO_COUNT','2026-12-18T21:48:00+03:30','بستهٔ دوعددی: عکس اصلی 182661164 چهار بست و تصاویر دیگر شش‌تایی یا گروهی‌اند.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',18767856,'PHOTO_COLOR','2026-12-18T21:48:00+03:30','فنر بست در عکس‌های 182661164، 182661167، 182661168 و 182661166 طلایی یا نقره‌ای دیده می‌شود؛ رنگ بستهٔ دوعددی از منبع احراز نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',19708452,'PHOTO_SOURCE_MISSING','2026-12-18T21:48:00+03:30','دستبند آمیتیست: از میان عکس‌های 190933686، 190933939 و 190933950 فقط یک نما کامل است و دو نمای دیگر بریده‌اند.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',22014360,'PHOTO_SOURCE_MISSING','2026-12-18T21:48:00+03:30','مهره عقیق سفید عددی: تصاویر 212243134، 212243244 و 212243296 ریسه‌اند؛ نمای قابل‌استفاده از واحد تک‌مهره وجود ندارد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',71567109,'PANEL_ACCESS','2026-12-18T23:48:00+03:30','گالری پیش‌نویس احتمالی 4069776 در مشاهده و یک بازخوانی نمایش داده نشد؛ تطبیق این PID با پیش‌نویس هنوز قطعی نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',71568709,'PANEL_ACCESS','2026-12-18T23:48:00+03:30','گالری پیش‌نویس احتمالی 4069776 در مشاهده و یک بازخوانی نمایش داده نشد؛ تطبیق این PID با پیش‌نویس هنوز قطعی نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',71570194,'PANEL_ACCESS','2026-12-18T23:48:00+03:30','گالری پیش‌نویس احتمالی 4069776 در مشاهده و یک بازخوانی نمایش داده نشد؛ تطبیق این PID با پیش‌نویس هنوز قطعی نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',71573491,'PANEL_ACCESS','2026-12-18T23:48:00+03:30','گالری پیش‌نویس احتمالی 4069776 در مشاهده و یک بازخوانی نمایش داده نشد؛ تطبیق این PID با پیش‌نویس هنوز قطعی نیست.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',71574708,'PANEL_ACCESS','2026-12-18T23:48:00+03:30','گالری پیش‌نویس احتمالی 4069776 در مشاهده و یک بازخوانی نمایش داده نشد؛ تطبیق این PID با پیش‌نویس هنوز قطعی نیست.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',35316995,'PHOTO_SOURCE_MISSING','2026-12-19T02:48:00+03:30','تنها نمای کامل تک‌تسبیح 296233801 است؛ آلبوم 296233088، 296233089 و 296233090 گروهی است و نمای مستقل دیگری برای همان تسبیح ندارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',61321526,'PANEL_ACCESS','2026-12-19T02:48:00+03:30','جست‌وجوی هلی پیچ در کالاهای تکمیل‌نشده و یک تلاش دوباره خطای جستجو انجام نشد داد؛ پیش‌نویس یا نبود آن به‌طور قطعی احراز نشد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',35316995,'PHOTO_CROP','2026-12-19T03:48:00+03:30','فایل اصلی 1321×1321 عکس 296233801 لبه یک آویز فلزی را در مرز چپ بریده نشان می‌دهد؛ حذف زمینه آن بخش را بازنمی‌گرداند.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',61321526,'PHOTO_BACKGROUND','2026-12-19T05:48:00+03:30','عکس اصلی 438966408 زمینه خاکستری و سایه دارد؛ سفیدسازی آزمایشی شکل حلقه‌های زنجیر و جزئیات نقش آویز را تغییر داد و برای آپلود تأیید نشد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',17257806,'DUPLICATE_PRODUCT','2026-12-19T06:48:00+03:30','تطبیق صریح PID، عنوان و بسته ۱۰عددی با DKP-23178851 در digikala/claims/muse-thomas-batch67-need-edit.md و تطبیق دوم در digikala/claims/muse-main-batch25.md؛ با وجود نبود شناسه در ردیف باسلام SQL، ثبت تازه تکراری است.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',23336571,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',15075768,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',66727942,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',66578477,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 2، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',56028498,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',50346844,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',50344428,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',25578012,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',25002092,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',24976687,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',19372952,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59644724,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 2، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',22926560,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',19267229,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',19196647,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',16008215,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',16008145,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',16008081,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',14365113,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',27746957,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',26838639,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',18545339,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',18545084,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',18532615,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',18532456,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',12446629,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',56790533,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',27747014,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',21405181,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',69646366,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 1، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',68250233,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',68248519,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',61319079,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59744770,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59740310,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59739096,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59668741,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',58864347,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',52114957,'SOURCE_LOW_STOCK','2026-12-19T12:48:00+03:30','موجودی اسنپ‌شات ۳؛ موجودی زنده جواهری مسیح 3، هنوز زیر حد ثبت. کاری در پنل انجام نشد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',15588537,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',16401947,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',16519263,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',19476369,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',23419642,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',23419667,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',30363461,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',47824502,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',52109858,'SOURCE_LOW_STOCK','2026-12-19T13:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',15365600,'PHOTO_BACKGROUND','2026-12-19T13:48:00+03:30','عکس اصلی 523950543 نزدیک سفید و دارای سایه است؛ سفیدسازی آزمایشی رشته‌های کرکوش و اتصال را بازسازی کرد و برای بارگذاری رد شد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',17767859,'SOURCE_LOW_STOCK','2026-12-19T14:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',21915297,'SOURCE_LOW_STOCK','2026-12-19T14:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59670354,'SOURCE_LOW_STOCK','2026-12-19T14:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59741512,'SOURCE_LOW_STOCK','2026-12-19T14:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',59743170,'SOURCE_LOW_STOCK','2026-12-19T14:48:00+03:30','موجودی زنده جواهری مسیح ۳؛ هنوز به حد ثبت نرسیده است.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',54838232,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',61323236,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',64337107,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',65176731,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',65454157,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',66577645,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',68584363,'SOURCE_LOW_STOCK','2026-12-19T18:48:00+03:30','عدد ۱ روی کارت با موجودی زنده ۱ در صفحهٔ خود کالا در جواهری مسیح تطبیق دارد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',71909040,'PHOTO_SOURCE_MISSING','2026-12-20T14:48:00+03:30','526774574 نمای مستقل کامل است؛ 526773640 همان زاویهٔ برچسب‌دار است و 155261085 گروهی است؛ نمای دوم مستقلِ واحد فروش احراز نشد.','accounts/dot-catalog/new-intake-2026-12-18.md'),
('dot-catalog',71909040,'ATTRIBUTE_OTHER','2026-12-20T14:48:00+03:30','متن باسلام ۲۰ مهرهٔ بدنه + دو مهرهٔ انتهایی می‌گوید؛ در عکس 526774574 فقط ۱۹ مهرهٔ بدنه قابل شمارش است. تعداد واحد فروش نیاز به تأیید دارد.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_screening_issues VALUES
('dot-catalog',71909040,'DUPLICATE_PRODUCT','2026-12-20T15:48:00+03:30','عکس مشترک 155261085 و ترتیب و رگهٔ مهره‌ها در 526774574 و 155260962 طرح موجود 22696942 / DKP-23517884 را نشان می‌دهند؛ صف ثبت تازه مسدود، نگاشت دست‌نخورده.','accounts/dot-catalog/new-intake-2026-12-18.md')
ON CONFLICT DO NOTHING;
COMMIT;
