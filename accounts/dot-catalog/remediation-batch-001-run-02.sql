PRAGMA foreign_keys = ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES
 ('dot-catalog-r001-23504951','DKP-23504951',8753037,19718283,'digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-12');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
 ('r001-23504951-1','dot-catalog-r001-23504951',1,'2026-12-12',NULL,'rejection','main_photo','لکه و کثیفی در پس‌زمینهٔ عکس اصلی.','IMG_17523521',NULL,'accounts/dot-catalog/remediation-batch-001-run-02.md','نیاز به ویرایش','مراحل دیگر علامت تأیید داشتند؛ وضعیت تأیید نهایی کالا نیست.'),
 ('r001-23504951-2','dot-catalog-r001-23504951',2,'2026-12-12',NULL,'rejection','main_photo','کالا کوچک دیده می‌شود؛ کارشناس درخواست کرده حدود ۸۰ درصد کادر را بپوشاند.','IMG_17523521',NULL,'accounts/dot-catalog/remediation-batch-001-run-02.md','نیاز به ویرایش',NULL),
 ('r001-23491957-3','dot-catalog-r001-23491957',3,'2026-12-12',NULL,'blocker','attribute:general_mefa_id',NULL,NULL,NULL,'accounts/dot-catalog/remediation-batch-001-run-02.md',NULL,'تولید داخل به تأیید مالک رسید. گزینهٔ رسمی منطبق 2720000044832 است؛ اعمال یا ذخیره نشده. سایر فیلدها و مراحل رد باید تکمیل شوند.');
COMMIT;
