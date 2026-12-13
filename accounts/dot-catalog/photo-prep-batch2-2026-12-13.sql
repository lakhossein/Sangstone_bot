PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE IF NOT EXISTS photo_preparation_checks (
 check_id TEXT PRIMARY KEY,
 original_batch INTEGER NOT NULL,
 draft_id INTEGER NOT NULL REFERENCES products(draft_id),
 observed_on TEXT NOT NULL,
 stage TEXT NOT NULL,
 result TEXT NOT NULL,
 note TEXT NOT NULL,
 evidence_ref TEXT NOT NULL
);
INSERT OR IGNORE INTO photo_preparation_events (event_id,claim_batch,original_batch,draft_id,basalam_pid,image_role,observed_on,state,asset_width,asset_height,asset_size_bytes,asset_sha256,safe_basename,note,evidence_ref) VALUES
('photo-b34-8727844-1',34,2,8727844,24464258,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'فقط یک عکس فعلی ۲۶۹۰×۲۶۹۰، زنجیر بریده و روی زمینهٔ رگه‌دار؛ قفل کامل دیده نمی‌شود.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md'),
('photo-b34-8727855-1',34,2,8727855,17347763,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'سه نما از چند ردیف مهره روی دست؛ برای عکس اصلی نمای واضح یک مهرهٔ کامل منطبق با فروش عددی لازم است.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md'),
('photo-b34-8727886-1',34,2,8727886,19640506,'main_photo','2026-12-13','ready_pending_live_check',800,800,40529,'8d53e103a9d866622fb28747344ce6b59fc83044d644538db92c1037a2451d49','8727886-Opaline-main.jpg','فروش عددی: تنها یک نگین کامل مارکیز از عکس سوم اصلی ۲۷۳۲×۲۷۳۲ جدا شد، پس‌زمینه سفید و پیکسل واقعی نگین حفظ شد. خروجی ۸۰۰×۸۰۰؛ به‌علت شفافیت سنگ، رنگ و واحد فروش در پنل پیش از آپلود دوباره کنترل شود.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md'),
('photo-b34-8727899-1',34,2,8727899,16703920,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'چهار عکس فعلی؛ حداکثر ۶۰۸×۶۰۸ برای کل قاب، خود سنگ بسیار کوچک‌تر است؛ برش، اندازهٔ مؤثر را از حد استاندارد پایین می‌آورد.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md'),
('photo-b34-8727916-1',34,2,8727916,28030749,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'چهار عکس تودهٔ هم‌پوشان و روی دست؛ قطعهٔ منفرد با حاشیهٔ کامل و اندازهٔ ۸×۶ را نمی‌شود بدون حدس جدا کرد.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md');
INSERT OR IGNORE INTO photo_preparation_checks VALUES
('photo-draft-8727400-20261213-1',1,8727400,'2026-12-13','seller_draft_lookup','unverified','پیش‌نویس 8727400: جستجوی کد و نام انجام شد. نتیجهٔ هم‌نام لحظه‌ای دیده شد، اما ردیف پایدار همراه کد و صفحهٔ ویرایش را نتوانستم راستی‌آزمایی کنم. عکس آپلود نشد و فایل آماده محفوظ است.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md'),
('photo-draft-8727885-20261213-1',2,8727885,'2026-12-13','source_match','excluded_near_match','تطبیق نزدیک است و هویت دقیق کالا و واحد فروش احراز نشده؛ عکس آماده نشد.','accounts/dot-catalog/photo-prep-batch2-2026-12-13.md');
COMMIT;
