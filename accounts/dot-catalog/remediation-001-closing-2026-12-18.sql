PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES ('dot-catalog-r001-23486082-20261218-close','DKP-23486082','8739818','21943955','digikala/claims/dot-catalog-remediation-001.md','dot-catalog','2026-12-18');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,event_type,field_name,evidence_ref,note) VALUES ('dot-catalog-r001-23486082-20261218-close-1','dot-catalog-r001-23486082-20261218-close','1','2026-12-18','blocker','source_stock','accounts/dot-catalog/remediation-001-closing-2026-12-18.md','در کنترل زنده باسلام، زمرد کد zb49 (21943955) آستانهٔ موجودی ارسال را پاس نکرد. عکس و کالا ارسال نشد. نگاشت دوم دیتابیس DKP-23256599 است و ردیف مرجع پیش از هر اقدام باید روشن باشد.');
COMMIT;
