-- muse-javad batch 470 (2026-12-29) catalog_issues log; evidence: accounts/muse-javad/batch470-title-tickets-ys02-2026-12-29.md
PRAGMA foreign_keys=ON;
BEGIN;
INSERT INTO catalog_issues(issue_id,dkp,code,kind,actor,observed_on,field_name,detail,evidence_ref,source_event_id) VALUES ('muse-javad-b470-23530392-DUPLICATE_PRODUCT','DKP-23530392','DUPLICATE_PRODUCT','blocker','muse-javad','2026-12-29','basalam_pid','YS02 لیستینگ تکراری آویز یشم pid 14501094 است؛ نگه‌دارنده DKP-23278853 (YS01)؛ اصلاح/ارسال YS02 ممنوع، تیکت حذف تکراری S-6412759 ثبت شد و پرونده duplicate_cases با پچ muse-javad-470 برای muse-main رفت','accounts/muse-javad/batch470-title-tickets-ys02-2026-12-29.md','muse-javad-b470-23530392') ON CONFLICT DO NOTHING;
COMMIT;
