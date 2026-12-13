BEGIN;
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
('b17-23277053-5','dot-catalog-b17-23277053',5,'2026-12-13','2026-12-13T08:34:44.348Z','status_check','panel_status',NULL,'در حال بررسی','در حال بررسی','accounts/dot-catalog/status-2026-12-13-1205.md','در حال بررسی','وضعیت همان ردیف و عنوان تأیید شد؛ نتیجه تازه یا علت رد دیده نشد.'),
('b17-23276627-5','dot-catalog-b17-23276627',5,'2026-12-13','2026-12-13T08:34:45.505Z','status_check','panel_status',NULL,'در حال بررسی','در حال بررسی','accounts/dot-catalog/status-2026-12-13-1205.md','در حال بررسی','وضعیت همان ردیف و عنوان تأیید شد؛ نتیجه تازه یا علت رد دیده نشد.');
COMMIT;
