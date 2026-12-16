PRAGMA foreign_keys=ON;
BEGIN;
INSERT INTO remediation_events(event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,before_value,after_value,evidence_ref,panel_status,note) VALUES
('dot-catalog-b94-23179373-20261216-approved-removal','dot-catalog-b94-23179373-20261216','21','2026-12-16','2026-12-16T17:10:48.988Z','field_change','album_photo','IMG_15538847','عکس پیشین مردود حذف شد؛ عکس دیگر و عکس اصلی تازه باقی ماندند.','accounts/dot-catalog/remediation-2026-12-16-batch94-progress.md',NULL,'پس از تأیید صریح مالک، فقط عکس مردود IMG_15538847 حذف شد. عکس اصلاح‌شده IMG_17924329 در نقش اصلی و عکس دیگر IMG_15538848 در آلبوم باقی ماندند. ارسال مجدد را در ۲۰:۴۰ تهران با وضعیت «در حال بررسی» تأیید کردم.'),
('dot-catalog-b94-23179373-20261216-verified-resubmission','dot-catalog-b94-23179373-20261216','22','2026-12-16','2026-12-16T17:10:48.988Z','submission',NULL,NULL,NULL,'accounts/dot-catalog/remediation-2026-12-16-batch94-progress.md','در حال بررسی','وضعیت ردیف دقیق DKP-23179373 پس از تأیید و خروج با جست‌وجوی مجدد بررسی شد.')
ON CONFLICT DO NOTHING;
COMMIT;
