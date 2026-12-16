-- Shared SQLite issue taxonomy. Apply after products.sql.
PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE IF NOT EXISTS catalog_issue_codes (
    code TEXT PRIMARY KEY NOT NULL CHECK(code <> '' AND code NOT GLOB '*[^A-Z0-9_]*'),
    definition TEXT NOT NULL CHECK(length(trim(definition)) > 0)
);
CREATE TABLE IF NOT EXISTS catalog_issues (
    issue_id TEXT PRIMARY KEY NOT NULL,
    dkp TEXT CHECK(dkp IS NULL OR (substr(dkp,1,4)='DKP-' AND length(dkp)>4 AND substr(dkp,5) NOT GLOB '*[^0-9]*')),
    draft_id INTEGER CHECK(draft_id IS NULL OR draft_id > 0),
    code TEXT NOT NULL REFERENCES catalog_issue_codes(code),
    kind TEXT NOT NULL CHECK(kind IN ('rejection','blocker')),
    actor TEXT NOT NULL CHECK(length(trim(actor))>0),
    observed_on TEXT NOT NULL CHECK(observed_on GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'),
    observed_at TEXT,
    field_name TEXT,
    detail TEXT NOT NULL CHECK(length(trim(detail))>0),
    evidence_ref TEXT NOT NULL CHECK(length(trim(evidence_ref))>0),
    source_event_id TEXT,
    legacy INTEGER NOT NULL DEFAULT 0 CHECK(legacy IN (0,1)),
    CHECK (dkp IS NOT NULL OR draft_id IS NOT NULL),
    CHECK (code <> 'LEGACY_UNCLASSIFIED' OR legacy=1)
);
CREATE UNIQUE INDEX IF NOT EXISTS uq_catalog_issue_source ON catalog_issues(actor,source_event_id,kind,code) WHERE source_event_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_catalog_issue_code_date ON catalog_issues(code,observed_on);
CREATE INDEX IF NOT EXISTS idx_catalog_issue_dkp ON catalog_issues(dkp,observed_on);
CREATE INDEX IF NOT EXISTS idx_catalog_issue_draft ON catalog_issues(draft_id,observed_on);
INSERT INTO catalog_issue_codes(code,definition) VALUES
('PHOTO_BACKGROUND','Nonuniform background, dirt or stains'),
('PHOTO_SHADOW','Contact shadow or uneven lighting'),
('PHOTO_COLOR','Lighting or processing altered the product color'),
('PHOTO_CROP','Product clipped, out of frame or incomplete'),
('PHOTO_MASK','Jagged cutout, halo or inaccurate edges'),
('PHOTO_LAYOUT','Unacceptable arrangement or props'),
('PHOTO_COUNT','Photo shows wrong or unclear number of units'),
('PHOTO_ALBUM','Rejected secondary or album image'),
('PHOTO_REVIEW_UNSPECIFIED','Main photo was flagged but the exact historical reason was not recorded'),
('PHOTO_SOURCE_MISSING','A complete genuine source image is missing or unusable'),
('TITLE_FORMAT','Incorrect or incomplete title structure or model'),
('DESCRIPTION_CONTENT','Incorrect, insufficient or unsupported description'),
('CATEGORY_MISMATCH','Wrong catalog category'),
('ATTRIBUTE_DIMENSIONS','Missing, invalid or inconsistent dimensions, weight or unit'),
('ATTRIBUTE_ORIGIN','Unverified or incorrect country of origin'),
('ATTRIBUTE_IDENTIFIER','Missing, invalid or unverified product identifier'),
('ATTRIBUTE_MATERIAL','Missing, invalid or unverified material or composition'),
('ATTRIBUTE_OTHER','Other factual attribute issue'),
('SOURCE_NO_MATCH','No independently verified exact source match'),
('SOURCE_LOW_STOCK','Source availability falls below the operational threshold'),
('DUPLICATE_PRODUCT','Duplicate listing or duplicate product identity'),
('PANEL_ACCESS','Account, session or interface access prevents work'),
('PANEL_LIMIT','A verified panel limit prevents the action'),
('OTHER_REVIEW','Other issue with details and evidence, pending enum review'),
('LEGACY_UNCLASSIFIED','Historical evidence cannot support a more specific classification')
ON CONFLICT(code) DO NOTHING;
INSERT OR IGNORE INTO data_dictionary(table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('catalog_issue_codes','',NULL,'Shared reviewed issue-code registry, equivalent to an enum.',NULL,'Shared catalog audit',NULL),
('catalog_issue_codes','code','TEXT','Stable uppercase key. Add new values only in the shared migration after coordination.','See catalog_issue_codes','Shared catalog audit',NULL),
('catalog_issue_codes','definition','TEXT','Meaning of the stable issue code.',NULL,'Shared catalog audit',NULL),
('catalog_issues','',NULL,'One coded issue per observed reason, listing and attempt. Multiple codes can share the same source event.',NULL,'Shared catalog audit',NULL),
('catalog_issues','issue_id','TEXT','Stable idempotency key for this issue occurrence.',NULL,'Shared catalog audit',NULL),
('catalog_issues','dkp','TEXT','Exact Digikala catalog identifier, when known.',NULL,'Shared catalog audit',NULL),
('catalog_issues','draft_id','INTEGER','Exact draft identifier, when known.',NULL,'Shared catalog audit',NULL),
('catalog_issues','code','TEXT','Validated issue enum key referencing catalog_issue_codes.code.','See catalog_issue_codes','Shared catalog audit',NULL),
('catalog_issues','kind','TEXT','Distinguishes a moderation rejection from a work blocker.','rejection, blocker','Shared catalog audit',NULL),
('catalog_issues','actor','TEXT','Registered repository account that recorded the issue.',NULL,'Shared catalog audit',NULL),
('catalog_issues','observed_on','TEXT','Observation date in Tehran (YYYY-MM-DD).',NULL,'Shared catalog audit',NULL),
('catalog_issues','observed_at','TEXT','Exact timestamp with UTC offset when verified; otherwise NULL.',NULL,'Shared catalog audit',NULL),
('catalog_issues','field_name','TEXT','Affected field or image role when verified.',NULL,'Shared catalog audit',NULL),
('catalog_issues','detail','TEXT','Exact sanitized reason or observed supporting facts.',NULL,'Shared catalog audit',NULL),
('catalog_issues','evidence_ref','TEXT','Safe public URL or repository report path; no secrets or personal data.',NULL,'Shared catalog audit',NULL),
('catalog_issues','source_event_id','TEXT','Stable original event reference, scoped by actor; may be NULL.',NULL,'Shared catalog audit',NULL),
('catalog_issues','legacy','INTEGER','1 only for retrospective imports; default 0 for current issues.','0, 1','Shared catalog audit',NULL);
COMMIT;
