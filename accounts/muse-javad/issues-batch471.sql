-- muse-javad batch 471 (2026-12-29) catalog_issues log; evidence: accounts/muse-javad/batch471-thomas-takeover-2026-12-29.md
PRAGMA foreign_keys=ON;
BEGIN;
INSERT INTO catalog_issues(issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('muse-javad-b471-23674972-TITLE_FORMAT','DKP-23674972','TITLE_FORMAT','rejection','muse-javad','2026-12-29','title_fa','خرجکار میخ گوشواره pid18787941؛ کارشناس: عنوان باید مدل، طرح یا کد داشته باشد؛ کد مدل GR در رجیستری برای این کالا صادر نشده و کد حدسی ساخته نمی‌شود؛ HOLD تا صدور کد، ارسال نشد','accounts/muse-javad/batch471-thomas-takeover-2026-12-29.md','muse-javad-b471-23674972') ON CONFLICT DO NOTHING;
COMMIT;
