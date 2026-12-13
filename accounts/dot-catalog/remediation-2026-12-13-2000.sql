PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES
('dot-catalog-b31-23275429','DKP-23275429',NULL,19241911,'digikala/claims/dot-catalog-batch31.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23273128','DKP-23273128',NULL,22849602,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b31-23275858','DKP-23275858',NULL,11017471,'digikala/claims/dot-catalog-batch31.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23272641','DKP-23272641',NULL,27766236,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23272483','DKP-23272483',NULL,22041296,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b31-23275836','DKP-23275836',NULL,22041339,'digikala/claims/dot-catalog-batch31.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23271155','DKP-23271155',NULL,21814661,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23272026','DKP-23272026',NULL,21813917,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23270175','DKP-23270175',NULL,22853744,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23273421','DKP-23273421',NULL,19243858,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13'),
('dot-catalog-b30-23273071','DKP-23273071',NULL,15366043,'digikala/claims/dot-catalog-batch30.md','dot-catalog','2026-12-13');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
('b31-23275429-2000-2001','dot-catalog-b31-23275429',2001,'2026-12-13','2026-12-13T16:34:08.098Z','blocker','main_photo','داور پس‌زمینهٔ عکس اصلی را رد کرده؛ سایهٔ فشرده کنار رکاب با برش عادی حذف نمی‌شود. پیش‌نمایش لغو شد؛ هیچ تغییر اعمال نشد.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23273128-2000-2001','dot-catalog-b30-23273128',2001,'2026-12-13','2026-12-13T16:34:54.446Z','blocker','title','عنوان به طرح/کد نیاز دارد؛ مرحلهٔ عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b31-23275858-2000-2001','dot-catalog-b31-23275858',2001,'2026-12-13','2026-12-13T16:34:57.572Z','blocker','title','ساختار عنوان رد شد؛ مرحلهٔ عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23272641-2000-2001','dot-catalog-b30-23272641',2001,'2026-12-13','2026-12-13T16:35:00.721Z','blocker','title','عنوان رد شد؛ شرح باید جملهٔ کامل باشد و عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23272483-2000-2001','dot-catalog-b30-23272483',2001,'2026-12-13','2026-12-13T16:35:07.221Z','blocker','title','ساختار عنوان رد شد؛ عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b31-23275836-2000-2001','dot-catalog-b31-23275836',2001,'2026-12-13','2026-12-13T16:35:14.074Z','blocker','title','ساختار عنوان رد شد؛ عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23271155-2000-2001','dot-catalog-b30-23271155',2001,'2026-12-13','2026-12-13T16:35:17.015Z','blocker','category','دسته رد شد و دستهٔ پیشنهادی نمایش داده شد؛ عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23272026-2000-2001','dot-catalog-b30-23272026',2001,'2026-12-13','2026-12-13T16:35:20.232Z','blocker','category','دسته رد شد؛ الگوی عنوان زنانه خواسته شده است و عکس هم علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23270175-2000-2001','dot-catalog-b30-23270175',2001,'2026-12-13','2026-12-13T16:35:23.573Z','blocker','title','عنوان نیازمند ساختار محصول و طرح است؛ عکس نیز علامت‌دار است.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23273421-2000-2001','dot-catalog-b30-23273421',2001,'2026-12-13','2026-12-13T16:32:56.548Z','rejection','main_photo','در پس‌زمینهٔ عکس اصلی لکه و کثیفی دیده می‌شود.','IMG_17602116: حاشیهٔ اضافه داشت.',NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23273421-2000-2002','dot-catalog-b30-23273421',2002,'2026-12-13','2026-12-13T16:33:34.702Z','field_change','main_photo',NULL,'عکس اصلی IMG_17602116 پیش از برش','برش مربعی ۱۶۰۰×۱۶۰۰ از همان عکس اصلی؛ رکاب و عقیق کامل؛ عکس‌های آلبوم بدون تغییر.','accounts/dot-catalog/remediation-2026-12-13-2000.md',NULL,'تنها ابزار رایگان برش؛ توکن ۹۰۰ قبل و بعد در فرم مشاهده شد. دلیل روی عکس بعد از اعمال برش پاک شد.'),
('b30-23273421-2000-2003','dot-catalog-b30-23273421',2003,'2026-12-13','2026-12-13T16:33:48.423Z','submission',NULL,NULL,NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','در حال بررسی','ردیف دقیق DKP در 2026-12-13T16:33:57.944Z در حال بررسی بود.'),
('b30-23273071-2000-2001','dot-catalog-b30-23273071',2001,'2026-12-13','2026-12-13T16:34:25.027Z','rejection','title','عنوان ناقص و نیازمند ماهیت و طرح/مدل؛ شرح با کالا تطابق ندارد.',NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','نیاز به ویرایش',NULL),
('b30-23273071-2000-2002','dot-catalog-b30-23273071',2002,'2026-12-13',NULL,'field_change','title',NULL,'تسبیح حدید طلایی 33 عددی سنگ حدید اصل','تسبیح حدید طرح مهره طلایی ۳۳ دانه','accounts/dot-catalog/remediation-2026-12-13-2000.md',NULL,NULL),
('b30-23273071-2000-2003','dot-catalog-b30-23273071',2003,'2026-12-13',NULL,'field_change','description',NULL,'شرح مبهم دربارهٔ رنگ تیره و خواص غیرمستند.','این تسبیح از ۳۳ دانه حدید با رنگ طلایی تشکیل شده است. رنگ مهره‌ها ظاهر یکدستی به تسبیح می‌دهد. این مدل برای استفاده به عنوان تسبیح ۳۳ دانه طراحی شده است.','accounts/dot-catalog/remediation-2026-12-13-2000.md',NULL,NULL),
('b30-23273071-2000-2004','dot-catalog-b30-23273071',2004,'2026-12-13','2026-12-13T16:34:41.949Z','submission',NULL,NULL,NULL,NULL,'accounts/dot-catalog/remediation-2026-12-13-2000.md','در حال بررسی','ردیف دقیق با عنوان تازه در 2026-12-13T16:34:46.033Z در حال بررسی بود.');
COMMIT;
