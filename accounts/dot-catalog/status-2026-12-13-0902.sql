BEGIN;
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
 ('b17-23276779-5','dot-catalog-b17-23276779',5,'2026-12-13','2026-12-13T05:32:35.006Z','status_check','panel_status',NULL,'در حال بررسی','تایید شده','accounts/dot-catalog/status-2026-12-13-0902.md','تایید شده','عنوان مشاهده‌شده: سنگ زینتی زمرد طرح تراش جواهری؛ بررسی بدون ویرایش.'),
 ('b17-23276386-5','dot-catalog-b17-23276386',5,'2026-12-13','2026-12-13T05:32:36.093Z','status_check','panel_status',NULL,'در حال بررسی','تایید شده','accounts/dot-catalog/status-2026-12-13-0902.md','تایید شده','عنوان مشاهده‌شده: سنگ زینتی زمرد مدل ZB46؛ بررسی بدون ویرایش.');
COMMIT;
