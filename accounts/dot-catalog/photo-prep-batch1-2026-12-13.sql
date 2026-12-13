PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE IF NOT EXISTS photo_preparation_events (
 event_id TEXT PRIMARY KEY,
 claim_batch INTEGER NOT NULL,
 original_batch INTEGER NOT NULL,
 draft_id INTEGER NOT NULL REFERENCES products(draft_id),
 basalam_pid INTEGER NOT NULL,
 image_role TEXT NOT NULL CHECK (image_role='main_photo'),
 observed_on TEXT NOT NULL,
 state TEXT NOT NULL CHECK (state IN ('ready_pending_live_check','source_unavailable','blocked_source_quality','uploaded','submitted')),
 asset_width INTEGER, asset_height INTEGER, asset_size_bytes INTEGER, asset_sha256 TEXT, safe_basename TEXT,
 note TEXT NOT NULL, evidence_ref TEXT NOT NULL,
 CHECK (state<>'ready_pending_live_check' OR (asset_width IS NOT NULL AND asset_height IS NOT NULL AND asset_size_bytes IS NOT NULL AND length(asset_sha256)=64 AND safe_basename IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_photo_preparation_draft ON photo_preparation_events(draft_id,observed_on);
INSERT OR IGNORE INTO data_dictionary (table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('photo_preparation_events','',NULL,'Event log for offline preparation of a Digikala draft main photo.',NULL,'Verified offline photo preparation log','Record readiness separately from upload and review. Media bytes and private paths are excluded.'),
('photo_preparation_events','event_id','TEXT','Stable event identifier for idempotent replay.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','claim_batch','INTEGER','Remediation claim batch number.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','original_batch','INTEGER','Original catalog processing batch number.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','draft_id','INTEGER','Exact Digikala draft identifier.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','basalam_pid','INTEGER','Verified exact Basalam product identifier.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','image_role','TEXT','Role of the prepared photo.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','observed_on','TEXT','Observation date in Tehran (ISO YYYY-MM-DD).',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','state','TEXT','Verified preparation or upload state.',NULL,'Verified offline photo preparation log','Readiness does not establish approval.'),
('photo_preparation_events','asset_width','INTEGER','Width in pixels of a verified output.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','asset_height','INTEGER','Height in pixels of a verified output.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','asset_size_bytes','INTEGER','Size in bytes of the verified output.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','asset_sha256','TEXT','SHA-256 checksum of verified output.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','safe_basename','TEXT','Non-sensitive filename, with no private path or storage identifier.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','note','TEXT','Observed blocker or QA outcome.',NULL,'Verified offline photo preparation log',NULL),
('photo_preparation_events','evidence_ref','TEXT','Public repository path to safe supporting report.',NULL,'Verified offline photo preparation log',NULL);
INSERT OR IGNORE INTO photo_preparation_events (event_id,claim_batch,original_batch,draft_id,basalam_pid,image_role,observed_on,state,asset_width,asset_height,asset_size_bytes,asset_sha256,safe_basename,note,evidence_ref) VALUES
('photo-b33-8724440-1',33,1,8724440,23233672,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی تکهٔ خاکستری داخل حلقه داشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8724447-1',33,1,8724447,23699859,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی روی مرمر تیره بود.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8724448-1',33,1,8724448,22329422,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی صفحهٔ تیره داخل حلقه داشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8725845-1',33,1,8725845,22792954,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ در عکس قبلی همهٔ دستبند دیده نمی‌شد.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8725852-1',33,1,8725852,19719952,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'دو عکس واقعی روی دست. پیش‌نمایش آزمایشی حذف دست به دلیل تغییر ظاهر و رنگ برخی مهره‌ها برای آپلود پذیرفته نشد؛ عکس بدون دست، یا دوربری وفادارانهٔ منبع لازم است.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8725857-1',33,1,8725857,21321058,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی کارت/پلاستیک داشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8725912-1',33,1,8725912,48400619,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'عکس‌های در دسترس ۳۶۱ و ۳۶۷ پیکسل و نمای جعبه/استند؛ بزرگ‌نمایی جزئیات واقعی را برنمی‌گرداند.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8725940-1',33,1,8725940,21857564,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی بخش‌هایی از دستبند را نداشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727398-1',33,1,8727398,11215485,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'یک نما روی استند با نگهدارنده و نمای دیگر انگشتر روی انگشت؛ نمای بی‌مانع از رکاب لازم است.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727400-1',33,1,8727400,19197572,'main_photo','2026-12-13','ready_pending_live_check',2000,2000,447542,'89f821685395941cbd522f5d4c93e44594e22b81c5f4ee0ef53be1455475bf1c','8727400-Faravahar-main.jpg','آمادهٔ بررسی پیش از آپلود. نمای واضح انگشتر سمت چپ از تصویر اول واقعی باسلام (۲۶۲۰×۲۶۲۰) جدا شد؛ فقط یک انگشتر با رکاب کامل، پس‌زمینهٔ سفید، حفظ طرح و رنگ منبع. خروجی JPG ۲۰۰۰×۲۰۰۰ و ۴۴۷٬۵۴۲ بایت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727604-1',33,1,8727604,15379807,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'نمای اصلی روی مانکن و قفل از پشت پیدا نیست؛ نمای دوم روی دست و زنجیر بریده است.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727613-1',33,1,8727613,25257615,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ نمای قبلی جفت منظم نداشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727630-1',33,1,8727630,22342591,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'تصویر فعلی متن و نمای بریدهٔ زنجیر دارد؛ عکس کامل آویز و زنجیر لازم است.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727716-1',33,1,8727716,27555753,'main_photo','2026-12-13','blocked_source_quality',NULL,NULL,NULL,NULL,NULL,'عکس فعلی چند تسبیح و متن دارد و سر ردیف‌ها بیرون قاب است؛ نمای تکی و کامل لازم است.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md'),
('photo-b33-8727816-1',33,1,8727816,21605410,'main_photo','2026-12-13','source_unavailable',NULL,NULL,NULL,NULL,NULL,'عکس منبع فعلی در دسترس نبود؛ عکس قبلی پنج گردنبند روی چوب داشت.','accounts/dot-catalog/photo-prep-batch1-2026-12-13.md');
COMMIT;
