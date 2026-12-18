
-- Queryable pre-draft blockers, without inventing a Digikala identifier.
-- Loaded by digikala/build_catalog_issues.py after the shared enum schema.
PRAGMA foreign_keys=ON;
BEGIN;
CREATE TABLE IF NOT EXISTS catalog_intake_issues (
  actor TEXT NOT NULL CHECK(length(trim(actor))>0),
  batch INTEGER NOT NULL CHECK(batch>0),
  basalam_pid INTEGER NOT NULL CHECK(basalam_pid>0),
  code TEXT NOT NULL REFERENCES catalog_issue_codes(code)
    CHECK(code <> 'LEGACY_UNCLASSIFIED'),
  kind TEXT NOT NULL DEFAULT 'blocker' CHECK(kind='blocker'),
  observed_on TEXT NOT NULL CHECK(observed_on GLOB '????-??-??'),
  field_name TEXT NOT NULL CHECK(length(trim(field_name))>0),
  detail TEXT NOT NULL CHECK(length(trim(detail))>0),
  evidence_ref TEXT NOT NULL CHECK(length(trim(evidence_ref))>0),
  PRIMARY KEY (actor, batch, basalam_pid, code)
);
CREATE INDEX IF NOT EXISTS idx_catalog_intake_issues_code
ON catalog_intake_issues(code, observed_on);
INSERT INTO data_dictionary(table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('catalog_intake_issues','','TABLE','Pre-draft catalog blockers keyed by public Basalam PID until a Digikala listing or draft exists.',NULL,'Per-account intake issue logs','Independent of catalog_issues; no Digikala ID is fabricated.'),
('catalog_intake_issues','actor','TEXT','Registered account recording the blocker.',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','batch','INTEGER','Reserved repository claim number.',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','basalam_pid','INTEGER','Public Basalam product ID; seller record may not exist yet.',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','code','TEXT','Shared enum code in catalog_issue_codes; no arbitrary strings.','See catalog_issue_codes','Per-account intake issue logs',NULL),
('catalog_intake_issues','kind','TEXT','Pre-draft blocker, never a moderation rejection.','blocker','Per-account intake issue logs',NULL),
('catalog_intake_issues','observed_on','TEXT','Observation date in Tehran (YYYY-MM-DD).',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','field_name','TEXT','Affected catalog field or image.',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','detail','TEXT','Concrete reason the candidate was not submitted.',NULL,'Per-account intake issue logs',NULL),
('catalog_intake_issues','evidence_ref','TEXT','Non-sensitive public source or repository finding.',NULL,'Per-account intake issue logs',NULL)
ON CONFLICT DO NOTHING;
INSERT INTO catalog_intake_issues(actor,batch,basalam_pid,code,observed_on,field_name,detail,evidence_ref) VALUES
('dot-catalog',198,25480814,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','زنجیر زمرد در جعبه پنهان است؛ قفل و دو انتهای زنجیر کامل دیده نمی‌شوند.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,25480516,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','در هر دو عکس گردنبند یاقوت افقی، بالای زنجیر از قاب یا دید بیرون است.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,25480432,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','زنجیر آویز یاقوت عمودی در هر دو نمای بسته‌بندی کامل دیده نمی‌شود.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,25479259,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','نمای جعبه دو انتهای زنجیر را ندارد؛ در نمای روی دست نیز زنجیر از قاب خارج شده است.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,26894085,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','دو عکس تقریباً تکراری روی دست‌اند و عکس سوم همان نما با نوشته است؛ نمای دوم مستقل نیست.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,27341045,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','همهٔ عکس‌ها ریسه‌اند، در حالی که واحد فروش تک‌مهره است.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,16415364,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','همهٔ عکس‌ها ریسه یا چند مهره‌اند؛ دو نمای واقعی تک‌مهره موجود نیست.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,17365418,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','تصاویر قرقره یا چند رنگ را نشان می‌دهند، نه واحد فروش یک متر نخ آبی آسمانی.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,17365447,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','عکس کامل قرقره است و دو نمای نخ کرم جداشده به طول یک متر موجود نیست.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,17366167,'PHOTO_SOURCE_MISSING','2026-12-18','source_images','عکس‌های منفرد قرقرهٔ کامل‌اند، نه نخ قرمز جداشده به طول یک متر.','digikala/claims/phase3-batch198-dot-catalog.md'),
('dot-catalog',198,26894085,'ATTRIBUTE_DIMENSIONS','2026-12-18','dimensions','منبع فقط فری‌سایز ذکر می‌کند؛ ابعاد پنج دستبند دیگر به این مدل قابل‌تعمیم نیست.','digikala/claims/phase3-batch198-dot-catalog.md')
ON CONFLICT(actor,batch,basalam_pid,code) DO NOTHING;
COMMIT;
