PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO catalog_issues (issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-r001-23486082-20261218-close-1:SOURCE_LOW_STOCK','DKP-23486082','SOURCE_LOW_STOCK','blocker','dot-catalog','2026-12-18','source_stock','در کنترل زنده باسلام، زمرد کد zb49 (21943955) آستانهٔ موجودی ارسال را پاس نکرد. عکس و کالا ارسال نشد. نگاشت دوم دیتابیس DKP-23256599 است و ردیف مرجع پیش از هر اقدام باید روشن باشد.','accounts/dot-catalog/remediation-001-closing-2026-12-18.md','dot-catalog-r001-23486082-20261218-close-1');
COMMIT;
