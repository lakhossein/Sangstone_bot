-- Import after remediation-history.sql. Read-only observations; no resubmissions.
PRAGMA foreign_keys = ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts
(attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES
('dot-catalog-r001-23504959','DKP-23504959',8752965,40348381,'digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-12'),
('dot-catalog-r001-23491957','DKP-23491957',8739815,25874931,'digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-12'),
('dot-catalog-r001-23504942','DKP-23504942',8754091,24766667,'digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-12'),
('dot-catalog-r001-23491996','DKP-23491996',8738360,20443047,'digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-12');
INSERT OR IGNORE INTO remediation_events
(event_id,attempt_id,event_seq,observed_on,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
('r001-23504959-1','dot-catalog-r001-23504959',1,'2026-12-12','rejection','title','عنوان فارسی ناقص یا دارای خطاست؛ تعداد دانه باید پیش از مدل بیاید.','تسبیح مولتی استون سایز 10 مدل MS02 33 دانه',NULL,NULL,'نیاز به ویرایش','عنوان آماده‌شده: تسبیح مولتی استون ۳۳ دانه مدل MS02. در بازکردن دوباره مقدار جدید دیده نشد؛ ثبت نهایی نشد.'),
('r001-23504959-2','dot-catalog-r001-23504959',2,'2026-12-12','rejection','main_photo','پس‌زمینه عکس اصلی دارای لکه و سایه است.',NULL,NULL,NULL,NULL,'برش مجدد سایه و بافت داخل حلقه را حل نمی‌کند. ویرایشگر این کالا فقط برش و چرخش دارد. بدون عکس واقعی تمیز ارسال نشد.'),
('r001-23491957-1','dot-catalog-r001-23491957',1,'2026-12-12','rejection','category','کارشناس دستهٔ انگشتر زنانه و مردانه را پیشنهاد کرده.','سنگ زینتی',NULL,NULL,'نیاز به ویرایش','انتخاب در ویزارد آزموده شد، اما پس از بازکردن دوباره باقی نماند.'),
('r001-23491957-2','dot-catalog-r001-23491957',2,'2026-12-12','blocker','basic_info',NULL,NULL,NULL,NULL,NULL,'دستهٔ پیشنهادی برای ادامه فیلدهای اجباری از جمله نوع کالا و شناسهٔ عمومی می‌خواهد. موارد نامطمئن حدس زده نشدند؛ مرحله‌های عنوان و عکس هم علامت بررسی دارند.'),
('r001-23504942-1','dot-catalog-r001-23504942',1,'2026-12-12','rejection','category','کارشناس دستهٔ آویز زنانه را پیشنهاد کرده.','گردنبند زنانه',NULL,NULL,'نیاز به ویرایش',NULL),
('r001-23504942-2','dot-catalog-r001-23504942',2,'2026-12-12','rejection','main_photo',NULL,NULL,NULL,'https://www.digikala.com/product/dkp-7490601',NULL,'عکس علامت رد و نمونهٔ موردنظر دارد؛ متن جزئی ایراد هنوز در مرحلهٔ عکس مشاهده نشده. ارسال یا تغییر ثبت‌شده انجام نشد.'),
('r001-23491996-1','dot-catalog-r001-23491996',1,'2026-12-12','rejection','main_photo','چیدمان با نمونهٔ کارشناس نمی‌خواند و اطراف کالا سایه دارد.',NULL,NULL,'https://www.digikala.com/product/dkp-22704718','نیاز به ویرایش','سایر مرحله‌ها تیک داشتند. بدون هر دو اصلاح ارسال نشد.');
COMMIT;
