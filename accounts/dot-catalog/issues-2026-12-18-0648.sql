PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO catalog_issues (issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-b18-0648-23278167-1:PHOTO_BACKGROUND','DKP-23278167','PHOTO_BACKGROUND','rejection','dot-catalog','2026-12-18','main_photo','IMG_17545201: لکه و کثیفی پس‌زمینه.','accounts/dot-catalog/remediation-2026-12-18-0648.md','dot-catalog-b18-0648-23278167-1');
INSERT OR IGNORE INTO catalog_issues (issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-b18-0648-23278167-2:PHOTO_LAYOUT','DKP-23278167','PHOTO_LAYOUT','rejection','dot-catalog','2026-12-18','main_photo','IMG_17545201: چیدمان باید مطابق نمونهٔ DKP-21741170 باشد.','accounts/dot-catalog/remediation-2026-12-18-0648.md','dot-catalog-b18-0648-23278167-2');
COMMIT;
