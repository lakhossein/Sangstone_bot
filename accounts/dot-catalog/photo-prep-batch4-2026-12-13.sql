PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO photo_preparation_events (event_id,claim_batch,original_batch,draft_id,basalam_pid,image_role,observed_on,state,asset_width,asset_height,asset_size_bytes,asset_sha256,safe_basename,note,evidence_ref) VALUES
('photo-b36-8728206-1',36,4,8728206,25480029,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'یک نمای واقعی روی کارت بافت‌دار/دست؛ قفل کامل زنجیر قابل کنترل نیست و عنوان زبرجد با شرح ترکیب زبرجد و زمرد اختلاف دارد.','accounts/dot-catalog/photo-prep-batch4-2026-12-13.md'),
('photo-b36-8728219-1',36,4,8728219,28028382,'main_photo','2026-12-13','ready_pending_live_check',600,600,45780,'a41b47786c781c9d79ef52f6b5c1ba0c8aeb52b4299ef11a22921824454f0d07','8728219-G86-main.jpg','نگین سفید گونهٔ G86، مصنوعی، واحد یک عدد: یک نگین کامل از نمای واقعی سوم ۲۶۴۷×۲۶۴۷ جدا شد. تصویر ۶۰۰×۶۰۰ با پس‌زمینهٔ سفید و پیکسل‌های خود سنگ؛ پیش از آپلود، شکل و واحد زنده تأیید شوند.','accounts/dot-catalog/photo-prep-batch4-2026-12-13.md'),
('photo-b36-8728227-1',36,4,8728227,22630585,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'در فهرست عکس دیتابیس و بازیابی منبع فعلی برای این مورد عکس قابل استفاده پیدا نشد.','accounts/dot-catalog/photo-prep-batch4-2026-12-13.md'),
('photo-b36-8728347-1',36,4,8728347,14365009,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'محصول دوعددی است؛ دو عکس جداگانه روی استندند و پشت بند و اتصال‌ها دیده نمی‌شود. عکس واقعیِ هر دو قطعهٔ کامل در یک قاب لازم است.','accounts/dot-catalog/photo-prep-batch4-2026-12-13.md');
COMMIT;
