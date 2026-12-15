-- Public schema only. Populate and store actual amounts in the private price DB.
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS basalam_price_runs (
    run_id TEXT PRIMARY KEY,
    started_at_utc TEXT NOT NULL,
    finished_at_utc TEXT,
    shop_identifier TEXT NOT NULL CHECK(shop_identifier='javaheri_masih'),
    source_scope TEXT NOT NULL CHECK(source_scope='public_product_listing'),
    remote_reported_count INTEGER,
    fetched_unique INTEGER NOT NULL DEFAULT 0,
    run_status TEXT NOT NULL CHECK(run_status IN ('collecting','verified_public_snapshot','partial'))
);
CREATE TABLE IF NOT EXISTS basalam_catalog_price_observations (
    run_id TEXT NOT NULL REFERENCES basalam_price_runs(run_id),
    basalam_pid INTEGER NOT NULL,
    basalam_title TEXT NOT NULL,
    observed_at_utc TEXT,
    basalam_price_rial INTEGER,
    source_state TEXT NOT NULL CHECK(source_state IN ('live_price','listed_price_unavailable','historical_not_seen')),
    source_listing_status_id INTEGER,
    source_has_stock INTEGER CHECK(source_has_stock IN (0,1)),
    prior_catalog_price_toman INTEGER,
    purchase_cost_rial_tenths INTEGER GENERATED ALWAYS AS (
       CASE WHEN source_state='live_price' THEN basalam_price_rial*7 END
    ) STORED,
    candidate_sale_rial INTEGER GENERATED ALWAYS AS (
       CASE WHEN source_state='live_price' THEN ((basalam_price_rial*14+500)/1000)*100 END
    ) STORED,
    PRIMARY KEY(run_id,basalam_pid),
    CHECK((source_state='live_price' AND basalam_price_rial>0 AND observed_at_utc IS NOT NULL)
       OR (source_state<>'live_price' AND basalam_price_rial IS NULL))
);
CREATE VIEW IF NOT EXISTS v_basalam_catalog_prices AS
SELECT run_id,basalam_pid,basalam_title,observed_at_utc,source_state,
       basalam_price_rial,basalam_price_rial/10.0 AS basalam_price_toman,
       purchase_cost_rial_tenths,purchase_cost_rial_tenths/100.0 AS purchase_cost_toman,
       candidate_sale_rial,candidate_sale_rial/10.0 AS candidate_sale_toman,
       source_listing_status_id,source_has_stock,prior_catalog_price_toman
FROM basalam_catalog_price_observations;
CREATE TABLE IF NOT EXISTS pricing_snapshot_dictionary (
    object_name TEXT NOT NULL, field_name TEXT NOT NULL, meaning TEXT NOT NULL, unit TEXT,
    PRIMARY KEY(object_name,field_name)
);
INSERT OR IGNORE INTO pricing_snapshot_dictionary VALUES
('basalam_price_runs','run_id','Unique immutable snapshot identifier.',NULL),
('basalam_price_runs','started_at_utc','Actual UTC timestamp of first source observation.',NULL),
('basalam_price_runs','finished_at_utc','Actual source timestamp of last observation in this snapshot, not a planned time.',NULL),
('basalam_price_runs','shop_identifier','Allowed exact seller storefront identifier.',NULL),
('basalam_price_runs','source_scope','Public listing; unpublished inventory is outside verified coverage.',NULL),
('basalam_price_runs','remote_reported_count','Distinct public listings reported by vendor and listing metadata when verified.', 'products'),
('basalam_price_runs','fetched_unique','Distinct observed listing IDs, excluding retained historical IDs.','products'),
('basalam_price_runs','run_status','Public coverage verified only after counts and price freshness checks; otherwise collecting or partial.',NULL),
('basalam_catalog_price_observations','run_id','Parent snapshot identifier.',NULL),
('basalam_catalog_price_observations','basalam_pid','Canonical Basalam product identifier.',NULL),
('basalam_catalog_price_observations','basalam_title','Title visible on source listing, or historical title if no live record.',NULL),
('basalam_catalog_price_observations','observed_at_utc','Actual source response time; null for old IDs not observed in the current scan.',NULL),
('basalam_catalog_price_observations','basalam_price_rial','Current public listing price, raw API integer IRR. This is the displayed price, not conditional coupon or strikethrough price.','IRR'),
('basalam_catalog_price_observations','source_state','Live price, observed without reliable price, or historical record not observed.',NULL),
('basalam_catalog_price_observations','source_listing_status_id','Public item status code observed on the listing response.',NULL),
('basalam_catalog_price_observations','source_has_stock','Whether public source reported positive inventory; exact stock not stored here.',NULL),
('basalam_catalog_price_observations','prior_catalog_price_toman','Old public Basalam amount retained for comparison; never used for live writes.','toman'),
('basalam_catalog_price_observations','purchase_cost_rial_tenths','Exact purchase cost numerator: market amount × 7, expressed in tenths of IRR; no intermediate rounding.','0.1 IRR'),
('basalam_catalog_price_observations','candidate_sale_rial','Public market amount × 1.4, rounded half-up to nearest 100 IRR. Seller write only for exact active purchasable variant and never below current live cash price.','IRR');
