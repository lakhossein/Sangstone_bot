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
COMMIT;
