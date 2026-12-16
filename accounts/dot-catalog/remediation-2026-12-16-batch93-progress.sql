PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,basalam_pid,claim_ref,actor,opened_on) VALUES ('dot-catalog-b93-23170242-20261216','DKP-23170242',NULL,'digikala/claims/dot-catalog-batch93.md','dot-catalog','2026-12-16');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,evidence_ref,panel_status,note) VALUES
('dot-catalog-b93-23170242-20261216-1','dot-catalog-b93-23170242-20261216',1,'2026-12-16','2026-12-16T14:00:20.637Z','rejection','category','داور آویز زنانه را به‌جای گردنبند زنانه پیشنهاد کرده است.','accounts/dot-catalog/remediation-2026-12-16-batch93-progress.md','نیاز به ویرایش',NULL),
('dot-catalog-b93-23170242-20261216-2','dot-catalog-b93-23170242-20261216',2,'2026-12-16','2026-12-16T14:00:20.637Z','rejection','main_photo','مرحله عکس علامت رد دارد؛ متن جزئی در مرحلهٔ فعلی خوانده نشد.','accounts/dot-catalog/remediation-2026-12-16-batch93-progress.md','نیاز به ویرایش',NULL),
('dot-catalog-b93-23170242-20261216-3','dot-catalog-b93-23170242-20261216',3,'2026-12-16','2026-12-16T14:00:20.637Z','blocker','main_photo',NULL,'accounts/dot-catalog/remediation-2026-12-16-batch93-progress.md','نیاز به ویرایش','نامزد باسلام 25512317 در مشخصات بدون زنجیر است؛ هر دو تصویر زنجیر نمایشی دارند و جداسازی ماندهٔ حلقه و مرز آویز شفاف تأیید نشد. عکس واقعی آویز بدون زنجیر لازم است.');
COMMIT;
