PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO catalog_issues (issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-b30-0948-set-23270893-1:CATEGORY_MISMATCH','DKP-23270893','CATEGORY_MISMATCH','rejection','dot-catalog','2026-12-18','category','داور گردنبند زنانه را رد کرد و آویز زنانه و مردانه پیشنهاد داد.','accounts/dot-catalog/remediation-2026-12-18-0948-set.md','dot-catalog-b30-0948-set-23270893-1');
INSERT OR IGNORE INTO catalog_issues (issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-b30-0948-set-23270893-2:TITLE_FORMAT','DKP-23270893','TITLE_FORMAT','rejection','dot-catalog','2026-12-18','title','پیام کلی داور: ماهیت، طرح، مدل و تعداد بسته در عنوان مشخص شود.','accounts/dot-catalog/remediation-2026-12-18-0948-set.md','dot-catalog-b30-0948-set-23270893-2');
COMMIT;
