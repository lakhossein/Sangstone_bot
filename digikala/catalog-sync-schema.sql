-- Common evidence schema. Persist populated instances privately.
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS source_sync_run (
  run_id TEXT PRIMARY KEY,
  source_identifier TEXT NOT NULL CHECK(source_identifier='javaheri_masih'),
  observed_first_utc TEXT NOT NULL,
  observed_last_utc TEXT NOT NULL,
  reported_total INTEGER NOT NULL,
  unique_listings INTEGER NOT NULL,
  verified_complete INTEGER NOT NULL CHECK(verified_complete IN (0,1))
);
CREATE TABLE IF NOT EXISTS source_listing_snapshot (
  run_id TEXT NOT NULL REFERENCES source_sync_run(run_id),
  basalam_pid INTEGER NOT NULL,
  title TEXT NOT NULL,
  listed_price_irr INTEGER CHECK(listed_price_irr>0),
  original_price_irr INTEGER,
  stock_reported INTEGER CHECK(stock_reported>=0),
  available INTEGER CHECK(available IN (0,1)),
  sellable INTEGER CHECK(sellable IN (0,1)),
  has_variation INTEGER CHECK(has_variation IN (0,1)),
  category_id INTEGER,
  category_title TEXT,
  preparation_days INTEGER,
  lead_photo_url TEXT,
  observed_utc TEXT NOT NULL,
  candidate_price_irr INTEGER GENERATED ALWAYS AS (((listed_price_irr*14+500)/1000)*100) STORED,
  exact_cost_irr_tenths INTEGER GENERATED ALWAYS AS (listed_price_irr*7) STORED,
  PRIMARY KEY(run_id,basalam_pid)
);
CREATE TABLE IF NOT EXISTS source_listing_diff (
  run_id TEXT NOT NULL REFERENCES source_sync_run(run_id),
  basalam_pid INTEGER NOT NULL,
  source_field TEXT NOT NULL,
  prior_value TEXT,
  observed_value TEXT,
  evidence_status TEXT NOT NULL CHECK(evidence_status IN ('changed','not_seen','new','not_comparable')),
  prior_basis TEXT NOT NULL,
  PRIMARY KEY(run_id,basalam_pid,source_field)
);
CREATE VIEW IF NOT EXISTS v_source_catalog_sync AS
SELECT *,listed_price_irr/10.0 AS basalam_price_toman,
       exact_cost_irr_tenths/100.0 AS purchase_candidate_toman,
       candidate_price_irr/10.0 AS sale_candidate_toman
FROM source_listing_snapshot;
CREATE TABLE IF NOT EXISTS sync_dictionary(table_name TEXT NOT NULL, field_name TEXT NOT NULL, definition TEXT NOT NULL, PRIMARY KEY(table_name,field_name));
INSERT OR IGNORE INTO sync_dictionary VALUES
('source_listing_snapshot','stock_reported','Nonnegative integer stock reported by the public marketplace response; NULL means unknown. Not an authorization to set channel inventory.'),
('source_listing_snapshot','available','Public availability flag; not a stock count.'),
('source_listing_snapshot','sellable','Public sale eligibility flag; not a stock count.'),
('source_listing_snapshot','has_variation','Market card advertises variations; confirm individual options with exact source detail and match before seller writes.'),
('source_listing_snapshot','listed_price_irr','Public listed price in integer IRR, not automatically the option price.'),
('source_listing_snapshot','original_price_irr','Undiscounted strike-through value when the source provides one, not the normal formula input.'),
('source_listing_snapshot','candidate_price_irr','Basalam amount x1.4, rounded half-up to 100 IRR. The live seller floor and any verified explicit per-variant cap are applied later.'),
('source_listing_snapshot','exact_cost_irr_tenths','Exact purchase cost x0.7 in tenths of IRR, without independent rounding.'),
('source_listing_diff','prior_basis','Which baseline was compared: same-day complete price scan or retained older catalog metadata.'),
('source_listing_diff','evidence_status','Not_seen is absence from comparable listing view, not removal or zero stock. Not_comparable includes missing data.');
CREATE TABLE IF NOT EXISTS source_option_snapshot (
  run_id TEXT NOT NULL,
  basalam_pid INTEGER NOT NULL,
  basalam_option_id INTEGER NOT NULL,
  properties_json TEXT NOT NULL,
  option_price_irr INTEGER CHECK(option_price_irr>0),
  option_stock_reported INTEGER CHECK(option_stock_reported>=0),
  observed_utc TEXT NOT NULL,
  candidate_sale_irr INTEGER GENERATED ALWAYS AS (((option_price_irr*14+500)/1000)*100) STORED,
  PRIMARY KEY(run_id,basalam_pid,basalam_option_id),
  FOREIGN KEY(run_id,basalam_pid) REFERENCES source_listing_snapshot(run_id,basalam_pid)
);
INSERT OR IGNORE INTO sync_dictionary VALUES
('source_option_snapshot','basalam_option_id','Exact Basalam option ID, not a product, DKP or DKPC.'),
('source_option_snapshot','properties_json','Option properties and labels from the product detail.'),
('source_option_snapshot','option_price_irr','Direct option price; NULL if not positively known. Never substitutes a base price.'),
('source_option_snapshot','option_stock_reported','Public quantity for this option; NULL if not reported.'),
('source_option_snapshot','candidate_sale_irr','Rounded 1.4× option price before the verified Digikala bounds.');

CREATE TABLE IF NOT EXISTS source_variation_coverage (
  run_id TEXT PRIMARY KEY REFERENCES source_sync_run(run_id),
  publicly_advertised_product_count INTEGER NOT NULL,
  detail_checked_product_count INTEGER NOT NULL
);
INSERT OR IGNORE INTO sync_dictionary VALUES
('source_listing_diff','lead_photo_identifier','Public search-card images and older detail-album main images may have different roles and filenames; a difference across these surfaces is not proof of an actual photo change.');
