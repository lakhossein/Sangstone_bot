-- Additive source evidence; apply after digikala/products.sql.
PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE IF NOT EXISTS basalam_source_evidence (
    evidence_id TEXT PRIMARY KEY,
    basalam_pid INTEGER NOT NULL REFERENCES basalam_products(pid),
    dkp TEXT,
    field_name TEXT NOT NULL,
    observed_value TEXT,
    evidence_state TEXT NOT NULL CHECK (evidence_state IN ('verified','unavailable','ambiguous')),
    unit_label TEXT,
    source_url TEXT NOT NULL,
    observed_on TEXT NOT NULL,
    note TEXT,
    CHECK (evidence_state <> 'verified' OR observed_value IS NOT NULL)
);
CREATE INDEX IF NOT EXISTS ix_basalam_source_evidence_pid ON basalam_source_evidence(basalam_pid,field_name,observed_on);
INSERT OR IGNORE INTO data_dictionary (table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('basalam_source_evidence','',NULL,'Append-only public source observations, separate from the catalog snapshot.',NULL,'Live named Basalam shop','No commercially sensitive records or private media.'),
('basalam_source_evidence','evidence_id','TEXT','Stable identity of an observation.',NULL,'Observation audit','Reapplying the delta must not duplicate observations.'),
('basalam_source_evidence','basalam_pid','INTEGER','Exact Basalam product ID.',NULL,'Public Basalam listing','Foreign key to the base catalog.'),
('basalam_source_evidence','dkp','TEXT','Digikala product code, when a candidate or match is known.',NULL,'Digikala listing','Use evidence_state to distinguish proven from ambiguous matches.'),
('basalam_source_evidence','field_name','TEXT','Field or evidence aspect examined.',NULL,'Public Basalam listing','Examples: match_identity, sale_unit, photo_role, color, size, model, material.'),
('basalam_source_evidence','observed_value','TEXT','Public value actually observed, never a guessed value.',NULL,'Public Basalam listing','Leave NULL for a missing observation. Do not publish private offer amounts.'),
('basalam_source_evidence','evidence_state','TEXT','Quality of this specific observation.','verified, unavailable, ambiguous','Source verification','An ambiguous match cannot authorize a seller write.'),
('basalam_source_evidence','unit_label','TEXT','Explicit unit attached to the observed value.',NULL,'Public Basalam listing','Do not infer unit from similarly named products.'),
('basalam_source_evidence','source_url','TEXT','Public permalink to the evidence.',NULL,'Public Basalam listing','No signed links, credentials, or private record IDs.'),
('basalam_source_evidence','observed_on','TEXT','Date of direct source verification (Tehran).','YYYY-MM-DD','Observation audit','Historical snapshots are not current observations.'),
('basalam_source_evidence','note','TEXT','Brief public match or gap rationale.',NULL,'Observation audit','Exclude private data and exact shop amounts.');
INSERT OR IGNORE INTO basalam_source_evidence VALUES
('20261215-17320455-23167379-match',17320455,'DKP-23167379','match_identity','دستبند کشی آبسیدین دانه‌برفی مشکی','verified',NULL,'https://basalam.com/javaheri_masih/product/17320455','2026-12-15','عنوان و ساختار کشی مطابق است؛ دو نمای یکسان از همان مهره‌ها و ترتیب رگه‌ها در هر دو صفحه مشاهده شد. نمای بند کشویی در آلبوم باسلام مبنا نیست.'),
('20261215-17320455-23167379-unit',17320455,'DKP-23167379','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/17320455','2026-12-15','عنوان و نمای اصلی یک دستبند کشی را نشان می‌دهد؛ فروش ست در این ردیف ذکر نشده است.');
INSERT OR IGNORE INTO basalam_source_evidence VALUES
('20261215-33740003-23175154-match',33740003,'DKP-23175154','match_identity','دستبند چشم‌ببر، حدید و لاوا دوردیفه بند مشکی','verified',NULL,'https://basalam.com/javaheri_masih/product/33740003','2026-12-15','نمای همسان مهره‌ها و بند مشکی در دو صفحه؛ واحد فروش یک دستبند است، نه ست. قیمت جاری و قابل خرید بودن در غرفه خوانده شد. تایید فقط برای همتای تصویری همین رنگ.'),
('20261215-33740003-23175154-unit',33740003,'DKP-23175154','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/33740003','2026-12-15','یک دستبند در واحد فروش؛ تنوع‌های رنگ دیگر از این شاهد نتیجه‌گیری نشوند.'),
('20261215-21918664-23181923-match',21918664,'DKP-23181923','match_identity','دستبند فیروزه‌کوب و هماتیت با بند مشکی','verified',NULL,'https://basalam.com/javaheri_masih/product/21918664','2026-12-15','نمای همسان مهره‌ها و بند مشکی در دو صفحه؛ واحد فروش یک دستبند است، نه ست. قیمت جاری و قابل خرید بودن در غرفه خوانده شد. تایید فقط برای همتای تصویری همین رنگ.'),
('20261215-21918664-23181923-unit',21918664,'DKP-23181923','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/21918664','2026-12-15','یک دستبند در واحد فروش؛ تنوع‌های رنگ دیگر از این شاهد نتیجه‌گیری نشوند.'),
('20261215-21919960-23176629-match',21919960,'DKP-23176629','match_identity','دستبند چرمی هفت گوهر پایهٔ حدید بند مشکی','verified',NULL,'https://basalam.com/javaheri_masih/product/21919960','2026-12-15','نمای همسان مهره‌ها و بند مشکی در دو صفحه؛ واحد فروش یک دستبند است، نه ست. قیمت جاری و قابل خرید بودن در غرفه خوانده شد. تایید فقط برای همتای تصویری همین رنگ.'),
('20261215-21919960-23176629-unit',21919960,'DKP-23176629','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/21919960','2026-12-15','یک دستبند در واحد فروش؛ تنوع‌های رنگ دیگر از این شاهد نتیجه‌گیری نشوند.'),
('20261215-22330348-23181165-match',22330348,'DKP-23181165','match_identity','دستبند بافت مشکی چشم‌ببر و لاوا','verified',NULL,'https://basalam.com/javaheri_masih/product/22330348','2026-12-15','نمای همسان مهره‌ها و بند مشکی در دو صفحه؛ واحد فروش یک دستبند است، نه ست. قیمت جاری و قابل خرید بودن در غرفه خوانده شد. تایید فقط برای همتای تصویری همین رنگ.'),
('20261215-22330348-23181165-unit',22330348,'DKP-23181165','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/22330348','2026-12-15','یک دستبند در واحد فروش؛ تنوع‌های رنگ دیگر از این شاهد نتیجه‌گیری نشوند.'),
('20261215-23633419-23171014-match',23633419,'DKP-23171014','match_identity','دستبند مشکی چشم‌ببر و هماتیت','verified',NULL,'https://basalam.com/javaheri_masih/product/23633419','2026-12-15','نمای همسان مهره‌ها و بند مشکی در دو صفحه؛ واحد فروش یک دستبند است، نه ست. قیمت جاری و قابل خرید بودن در غرفه خوانده شد. تایید فقط برای همتای تصویری همین رنگ.'),
('20261215-23633419-23171014-unit',23633419,'DKP-23171014','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/23633419','2026-12-15','یک دستبند در واحد فروش؛ تنوع‌های رنگ دیگر از این شاهد نتیجه‌گیری نشوند.');
INSERT OR IGNORE INTO basalam_source_evidence VALUES
('20261215-55142813-23181583-match',55142813,'DKP-23181583','match_identity','دستبند تک‌عددی مدل شکوفه با بند بافت قهوه‌ای','verified',NULL,'https://basalam.com/javaheri_masih/product/55142813','2026-12-15','کد مدل پنل همان شناسهٔ باسلام است و نمای مهره‌های نامنظم سبز و زرد و بند قهوه‌ای در دو صفحه یکسان است؛ از متن ناسازگار شرح برای استنباط نوع سنگ استفاده نشد.'),
('20261215-55142813-23181583-unit',55142813,'DKP-23181583','sale_unit','1','verified','دستبند','https://basalam.com/javaheri_masih/product/55142813','2026-12-15','یک دستبند تصویر شده است؛ فروش ست یا رنگ دیگری تأیید نشده است.');
COMMIT;
