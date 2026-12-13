PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
 ('r001-23475494-7','dot-catalog-r001-23475494',7,'2026-12-13','2026-12-13T03:05:17.946Z','status_check',NULL,NULL,NULL,NULL,'accounts/dot-catalog/status-2026-12-13-0633.md','نیاز به ویرایش','پیگیری هفت‌ساعته؛ علت‌های پیشین در رویدادهای ۵ و ۶ بدون تغییر: وضوح پایین و سایهٔ عکس اصلی. هیچ ویرایش یا ارسال انجام نشد.');
COMMIT;
