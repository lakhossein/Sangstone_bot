-- Historical observations that were actually recorded; exact time is unknown.
PRAGMA foreign_keys = ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts
(attempt_id,dkp,draft_id,basalam_pid,actor,opened_on) VALUES
('dot-catalog-20261212-23504930-01','DKP-23504930',8754564,19373064,'dot-catalog','2026-12-12'),
('dot-catalog-20261212-23504959-01','DKP-23504959',8752965,40348381,'dot-catalog','2026-12-12');
INSERT OR IGNORE INTO remediation_events
(event_id,attempt_id,event_seq,observed_on,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
('23504930-20261212-a1-e1','dot-catalog-20261212-23504930-01',1,'2026-12-12','rejection','main_photo','چیدمان عکس اصلی نادرست بود.',NULL,NULL,'https://www.digikala.com/product/dkp-23394237','نیاز به ویرایش',NULL),
('23504930-20261212-a1-e2','dot-catalog-20261212-23504930-01',2,'2026-12-12','field_change','main_photo',NULL,'آویز مایل، حلقه کنار تصویر','حلقه در بالا؛ کادر سفید مربعی ۷۳۶×۷۳۶ و آویز در مرکز','digikala/notes/main-photo-review-2026-12-12.md',NULL,NULL),
('23504930-20261212-a1-e3','dot-catalog-20261212-23504930-01',3,'2026-12-12','submission',NULL,NULL,NULL,NULL,'digikala/notes/main-photo-review-2026-12-12.md','در حال بررسی',NULL),
('23504959-20261212-a1-e1','dot-catalog-20261212-23504959-01',1,'2026-12-12','rejection','main_photo','کالا در کادر کوچک بود و پس‌زمینه نیاز به تمیزکاری داشت.',NULL,NULL,'digikala/notes/main-photo-review-2026-12-12.md','نیاز به ویرایش',NULL),
('23504959-20261212-a1-e2','dot-catalog-20261212-23504959-01',2,'2026-12-12','field_change','main_photo',NULL,NULL,'کادر عکس اصلی برش خورد.','digikala/notes/main-photo-review-2026-12-12.md',NULL,NULL),
('23504959-20261212-a1-e3','dot-catalog-20261212-23504959-01',3,'2026-12-12','submission',NULL,NULL,NULL,NULL,'digikala/notes/main-photo-review-2026-12-12.md','در حال بررسی',NULL),
('23504959-20261212-a1-e4','dot-catalog-20261212-23504959-01',4,'2026-12-12','rejection','title','عنوان فارسی ناقص یا دارای خطا گزارش شد.',NULL,NULL,'digikala/notes/main-photo-review-2026-12-12.md','نیاز به ویرایش','عنوان تغییر نکرد. دلیل جدید عکس از مرحلهٔ عنوان دیده نشد.');
COMMIT;
