PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,evidence_ref,panel_status,note) VALUES ('daily-20261218-23277930','dot-catalog-b80-23277930-20261216-1500',12,'2026-12-18','2026-12-18T07:52:26.742Z','status_check','main_photo','accounts/dot-catalog/status-2026-12-18-1118.md','نیاز به ویرایش','رد عکس اصلی IMG_17966317 بدون تغییر: چیدمان مطابق نمونهٔ DKP-23511464 و سایه اطراف. سایر مراحل سبز. همان دو enum دیروز معتبرند؛ رویداد رد تکراری نیست. PID 26367964 در ادعای فعال ۱۰۸ muse-thomas نیز هست؛ هیچ تغییری در پنل انجام نشد.');
COMMIT;
