-- Additive SQLite migration. Apply after digikala/products.sql.
PRAGMA foreign_keys = ON;
BEGIN;
CREATE TABLE IF NOT EXISTS remediation_attempts (
    attempt_id TEXT PRIMARY KEY NOT NULL,
    dkp TEXT NOT NULL,
    draft_id INTEGER,
    basalam_pid INTEGER,
    claim_ref TEXT,
    actor TEXT NOT NULL,
    opened_on TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_remediation_attempts_dkp ON remediation_attempts(dkp);
CREATE TABLE IF NOT EXISTS remediation_events (
    event_id TEXT PRIMARY KEY NOT NULL,
    attempt_id TEXT NOT NULL REFERENCES remediation_attempts(attempt_id),
    event_seq INTEGER NOT NULL CHECK (event_seq > 0),
    observed_on TEXT NOT NULL,
    observed_at TEXT,
    event_type TEXT NOT NULL CHECK (event_type IN ('rejection','field_change','blocker','submission','status_check')),
    field_name TEXT,
    moderation_reason TEXT,
    before_value TEXT,
    after_value TEXT,
    evidence_ref TEXT,
    panel_status TEXT,
    note TEXT,
    UNIQUE(attempt_id, event_seq),
    CHECK (event_type NOT IN ('rejection','field_change') OR field_name IS NOT NULL)
);
INSERT OR IGNORE INTO data_dictionary (table_name,column_name,data_type,description,allowed_values,source,notes) VALUES
('remediation_attempts','',NULL,'One correction attempt for one Digikala product.',NULL,'Verified seller-panel workflow','Older attempts are retained.'),
('remediation_attempts','attempt_id','TEXT','Stable identifier for an attempt, shared by its events.',NULL,'Correction log','Reuse this ID on resume instead of duplicating the attempt.'),
('remediation_attempts','dkp','TEXT','Digikala product identifier.',NULL,'Seller panel','Canonical catalog reference; may not yet occur in the import-batch snapshot.'),
('remediation_attempts','draft_id','INTEGER','Original Digikala draft ID when verified.',NULL,'Catalog mapping','NULL if not confirmed.'),
('remediation_attempts','basalam_pid','INTEGER','Matching Basalam product ID when verified.',NULL,'Catalog mapping','NULL if not confirmed.'),
('remediation_attempts','claim_ref','TEXT','Repository path of the work claim.',NULL,'Claims registry','NULL for historical attempts with no recorded claim.'),
('remediation_attempts','actor','TEXT','Registered account that performed the work.',NULL,'Account registry','Use its repository name, not a personal identifier.'),
('remediation_attempts','opened_on','TEXT','Date when this correction attempt began.','YYYY-MM-DD','Correction log','Use Tehran date.'),
('remediation_events','',NULL,'Append-only field changes and observed outcomes for a correction attempt.',NULL,'Verified seller-panel workflow','A submission is not an approval.'),
('remediation_events','event_id','TEXT','Stable identifier for one event.',NULL,'Correction log','Reuse the identifier when importing the same event.'),
('remediation_events','attempt_id','TEXT','Attempt containing this event.',NULL,'remediation_attempts','Foreign key.'),
('remediation_events','event_seq','INTEGER','Event order within the attempt.',NULL,'Correction log','Positive and unique within the attempt.'),
('remediation_events','observed_on','TEXT','Tehran date of observation.','YYYY-MM-DD','Seller panel or dated report','Required even when exact time was not recorded.'),
('remediation_events','observed_at','TEXT','Timestamp with an explicit UTC offset when known.','ISO 8601','Seller panel or contemporaneous log','NULL when only the date is known. Never fabricate the time.'),
('remediation_events','event_type','TEXT','Kind of event.','rejection, field_change, blocker, submission, status_check','Correction log','Use status_check for later moderation decisions.'),
('remediation_events','field_name','TEXT','Affected seller-panel field or image role.',NULL,'Seller panel','For example title, description, category, attribute:name, main_photo.'),
('remediation_events','moderation_reason','TEXT','Observed moderation reason or verified summary.',NULL,'Seller panel','Redact sensitive text. NULL if not visible.'),
('remediation_events','before_value','TEXT','Verified prior field value or safe summary.',NULL,'Seller panel','NULL if unknown. Do not put media bytes or sensitive values in this field.'),
('remediation_events','after_value','TEXT','Verified changed field value or safe summary.',NULL,'Seller panel','NULL if not changed or not verified.'),
('remediation_events','evidence_ref','TEXT','Safe public reference or repository report location.',NULL,'Public reference or correction report','Do not place signed URLs, screenshots, or credentials here.'),
('remediation_events','panel_status','TEXT','Panel status actually observed at this event.',NULL,'Seller panel','Use the displayed label; NULL if not observed.'),
('remediation_events','note','TEXT','Safe extra context or detail about the blocker.',NULL,'Correction log','Do not record customer or sensitive commercial data.');
COMMIT;
