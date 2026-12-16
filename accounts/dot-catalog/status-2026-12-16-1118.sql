PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,moderation_reason,evidence_ref,panel_status,note) VALUES
('daily-20261216-23254461','dot-catalog-b58-23254461',10,'2026-12-16','2026-12-16T07:52:14.297Z','status_check','عکس اصلی: تعداد با عنوان یا جدول مشخصات مغایرت دارد و اطراف کالا سایه دارد.','accounts/dot-catalog/status-2026-12-16-1118.md','نیاز به ویرایش','فقط بازبینی وضعیت، بدون تغییر یا ارسال.'),
('daily-20261216-23170517','dot-catalog-b83-23170517-20261216-0800',5,'2026-12-16','2026-12-16T07:52:18.618Z','status_check','عکس اصلی: لکه یا کثیفی زمینه و چیدمان نادرست؛ نمونهٔ تازه DKP-22633018.','accounts/dot-catalog/status-2026-12-16-1118.md','نیاز به ویرایش','فقط بازبینی وضعیت، بدون تغییر یا ارسال.');
COMMIT;
