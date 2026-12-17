PRAGMA foreign_keys=ON;
BEGIN;
INSERT INTO catalog_issues(issue_id,dkp,code,kind,actor,observed_on,observed_at,field_name,detail,evidence_ref,source_event_id) VALUES ('dot-catalog-b41-23254353-20261217-1600-1:PHOTO_COLOR','DKP-23254353','PHOTO_COLOR','rejection','dot-catalog','2026-12-17','2026-12-17T12:54:27+00:00','main_photo','پنل برای IMG_17645558 می‌گوید نورپردازی رنگ بخشی از کالا را تغییر داده است. عکس از همان نمای باسلام با بازتاب طلایی روی لبه است.','accounts/dot-catalog/remediation-2026-12-17-1600.md','dot-catalog-b41-23254353-20261217-1600-1') ON CONFLICT DO NOTHING;
COMMIT;
