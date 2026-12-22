-- Canonical schema v4 — Sangestoon Digikala<->Basalam. See DATABASE.md.
PRAGMA journal_mode=WAL;
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, applied_at TEXT NOT NULL, note TEXT);
CREATE TABLE IF NOT EXISTS meta_kv(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS source_raw(
  id INTEGER PRIMARY KEY, source TEXT NOT NULL, entity TEXT NOT NULL,
  external_id TEXT NOT NULL, payload_json TEXT NOT NULL,
  payload_hash TEXT NOT NULL, fetched_at TEXT NOT NULL,
  UNIQUE(source, entity, external_id, payload_hash));
CREATE INDEX IF NOT EXISTS idx_raw_entity ON source_raw(source, entity, external_id);

CREATE TABLE IF NOT EXISTS dk_products(
  dkp TEXT PRIMARY KEY, draft_id INTEGER UNIQUE, title_fa TEXT, title_en TEXT,
  description TEXT, panel_status TEXT, moderation_status TEXT, site_status TEXT,
  category_id INTEGER, category_title TEXT, brand_id INTEGER, brand_title_fa TEXT,
  brand_title_en TEXT, is_owner INTEGER, active INTEGER, fake INTEGER,
  variants_count INTEGER, demand_count INTEGER, weight_g INTEGER,
  width_cm REAL, length_cm REAL, height_cm REAL, dimension_level TEXT,
  rejection_reason TEXT, tags_json TEXT, digikala_url TEXT, main_image_url TEXT,
  purchase_price_rial INTEGER, not_in_panel INTEGER NOT NULL DEFAULT 0,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT, keeper_dkp TEXT,
  source TEXT, fetched_at TEXT, updated_at TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_products_status ON dk_products(panel_status);
CREATE INDEX IF NOT EXISTS idx_dk_products_draft ON dk_products(draft_id);

CREATE TABLE IF NOT EXISTS dk_variants(
  variant_id INTEGER PRIMARY KEY, dkp TEXT NOT NULL REFERENCES dk_products(dkp),
  title TEXT, supplier_code TEXT, active INTEGER, is_archived INTEGER,
  price_sale_rial INTEGER, price_list_rial INTEGER, cash_price_rial INTEGER,
  credit_price_rial INTEGER, reference_price_rial INTEGER, buy_box_price_rial INTEGER,
  promotion_price_rial INTEGER, marketplace_stock INTEGER, warehouse_stock INTEGER,
  on_the_way_stock INTEGER, reservation INTEGER, maximum_per_order INTEGER,
  lead_time_days INTEGER, seller_shipping_lead_time INTEGER, rating REAL,
  category_id INTEGER, created_at TEXT, market_price_last_update TEXT,
  suppression_reason TEXT, image_url TEXT, source TEXT, fetched_at TEXT,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_variants_dkp ON dk_variants(dkp);
CREATE INDEX IF NOT EXISTS idx_dk_variants_active ON dk_variants(active, marketplace_stock);

CREATE TABLE IF NOT EXISTS dk_photos(
  id INTEGER PRIMARY KEY, dkp TEXT NOT NULL REFERENCES dk_products(dkp),
  position INTEGER NOT NULL, is_main INTEGER NOT NULL DEFAULT 0,
  url TEXT NOT NULL, webp_url TEXT, file_hash TEXT, file_path TEXT, file_bytes INTEGER, archived_at TEXT, qc_status TEXT, qc_by TEXT, qc_at TEXT, source TEXT, fetched_at TEXT,
  UNIQUE(dkp, url));
CREATE INDEX IF NOT EXISTS idx_dk_photos_dkp ON dk_photos(dkp, position);

CREATE TABLE IF NOT EXISTS dk_attributes(
  id INTEGER PRIMARY KEY, dkp TEXT NOT NULL REFERENCES dk_products(dkp),
  group_title TEXT, name TEXT, value TEXT, UNIQUE(dkp, group_title, name, value));
CREATE TABLE IF NOT EXISTS dk_status_history(
  id INTEGER PRIMARY KEY, dkp TEXT NOT NULL, old_status TEXT, new_status TEXT,
  changed_at TEXT, source TEXT, UNIQUE(dkp, old_status, new_status, changed_at));
CREATE TABLE IF NOT EXISTS dk_price_history(
  id INTEGER PRIMARY KEY, variant_id INTEGER NOT NULL, price_sale_rial INTEGER,
  stock INTEGER, active INTEGER, observed_at TEXT NOT NULL, source TEXT,
  UNIQUE(variant_id, price_sale_rial, stock, active, observed_at));
CREATE TABLE IF NOT EXISTS dk_buyer_questions(
  question_id INTEGER PRIMARY KEY, dkp TEXT, product_title TEXT, body TEXT,
  answer_count INTEGER, answers_json TEXT, asked_on TEXT, asker_hash TEXT,
  fetched_at TEXT);
CREATE TABLE IF NOT EXISTS dk_tickets(
  ticket_code TEXT PRIMARY KEY, title TEXT, category TEXT, status TEXT,
  related_dkps_json TEXT, created_at TEXT, updated_at TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS dk_orders(
  order_id INTEGER PRIMARY KEY, order_created_at TEXT, status TEXT,
  status_title TEXT, total_price_rial INTEGER, quantity INTEGER,
  commitment_date TEXT, shipping_type TEXT, payment_type TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS dk_order_items(
  order_item_id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES dk_orders(order_id),
  variant_id INTEGER, product_title TEXT, quantity INTEGER,
  selling_price_rial INTEGER, total_price_rial INTEGER, image_url TEXT,
  supplier_code TEXT, fetched_at TEXT, bot_item_key TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_order_items_order ON dk_order_items(order_id);
-- Conditional unique index (review P0 restore): ON CONFLICT(bot_item_key)
-- in the bot sync requires it even after a SQL restore.
CREATE UNIQUE INDEX IF NOT EXISTS idx_dk_order_items_bot_key
  ON dk_order_items(bot_item_key) WHERE bot_item_key IS NOT NULL;
CREATE TABLE IF NOT EXISTS dk_packages(
  package_id INTEGER PRIMARY KEY, package_number TEXT, status_key TEXT,
  status_title TEXT, warehouse_title TEXT, created_at TEXT, received_at TEXT,
  fetched_at TEXT);
-- v1.19.0 shipment model (محموله, seller approved 2026-12-22):
-- warehouse_delivery packages aggregate by variant with no
-- order_id (allocation derived FIFO, confidence recorded);
-- customer_parcel groups one order's items (explicit shipment_id).
CREATE TABLE IF NOT EXISTS dk_shipments(
  shipment_id TEXT PRIMARY KEY,
  shipment_type TEXT NOT NULL,
  external_number TEXT,
  status_key TEXT, status_title TEXT,
  warehouse_title TEXT, delivery_type TEXT,
  order_id INTEGER REFERENCES dk_orders(order_id),
  created_at TEXT, delivered_at TEXT, received_at TEXT,
  shipped_at TEXT, tracking_code TEXT, serials_json TEXT,
  source TEXT, raw_hash TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_shipments_type_status
  ON dk_shipments(shipment_type, status_key);
CREATE INDEX IF NOT EXISTS idx_dk_shipments_order
  ON dk_shipments(order_id);
CREATE TABLE IF NOT EXISTS dk_shipment_items(
  id INTEGER PRIMARY KEY,
  shipment_id TEXT NOT NULL REFERENCES dk_shipments(shipment_id),
  order_id INTEGER, order_item_id TEXT,
  variant_id TEXT, dkp TEXT, product_title TEXT,
  quantity INTEGER NOT NULL DEFAULT 0,
  allocated_quantity INTEGER NOT NULL DEFAULT 0,
  allocation_method TEXT NOT NULL,
  confidence TEXT NOT NULL DEFAULT 'derived',
  ambiguous INTEGER NOT NULL DEFAULT 0,
  serials_json TEXT, source TEXT, fetched_at TEXT, deleted_at TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_shipment_items_shipment
  ON dk_shipment_items(shipment_id);
CREATE INDEX IF NOT EXISTS idx_dk_shipment_items_order
  ON dk_shipment_items(order_id);
CREATE UNIQUE INDEX IF NOT EXISTS idx_dk_shipment_items_unique
  ON dk_shipment_items(shipment_id, COALESCE(order_id,-1),
     COALESCE(order_item_id,''), COALESCE(variant_id,''),
     allocation_method) WHERE deleted_at IS NULL;
CREATE TABLE IF NOT EXISTS dk_settlements(
  settlement_id INTEGER PRIMARY KEY, start_date TEXT, end_date TEXT,
  cash_sale_date TEXT, credit_sale_date TEXT, total_amount_rial INTEGER,
  cash_amount_rial INTEGER, credit_amount_rial INTEGER, status TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS dk_promotions(
  promotion_id TEXT PRIMARY KEY, title TEXT, status TEXT, start_at TEXT,
  end_at TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS dk_seller_performance(
  id INTEGER PRIMARY KEY, observed_at TEXT NOT NULL, payload_json TEXT NOT NULL);

CREATE TABLE IF NOT EXISTS basalam_shop(
  vendor TEXT PRIMARY KEY, title TEXT, payload_json TEXT, fetched_at TEXT);
CREATE TABLE IF NOT EXISTS basalam_products(
  pid INTEGER PRIMARY KEY, vendor TEXT NOT NULL DEFAULT 'javaheri_masih'
    CHECK(vendor='javaheri_masih'),
  title TEXT, price_toman INTEGER, original_price_toman INTEGER,
  purchase_price_rial INTEGER, discount_pct REAL, discount_ends TEXT,
  in_stock INTEGER, stock INTEGER, prep_days INTEGER, weight_g INTEGER,
  sales_count INTEGER, free_shipping INTEGER, free_shipping_over_toman INTEGER,
  rating REAL, review_count INTEGER, category_path TEXT, category_id INTEGER,
  description TEXT, url TEXT, packaged_weight_g INTEGER,
  packaging_dimensions_json TEXT, unit_type TEXT, unit_quantity REAL,
  per_piece_wording INTEGER, basalam_status TEXT, fetched_at TEXT,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT, keeper_dkp TEXT);
CREATE INDEX IF NOT EXISTS idx_basalam_status ON basalam_products(basalam_status);
CREATE TABLE IF NOT EXISTS basalam_photos(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  position INTEGER, url TEXT, original_url TEXT, file_hash TEXT, file_path TEXT, file_bytes INTEGER, archived_at TEXT, qc_status TEXT, qc_by TEXT, qc_at TEXT, UNIQUE(pid, position, url));
CREATE TABLE IF NOT EXISTS basalam_attributes(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  name TEXT, value TEXT, UNIQUE(pid, name, value));
CREATE TABLE IF NOT EXISTS basalam_options(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  position INTEGER, option_id INTEGER, name TEXT, value TEXT, price_toman INTEGER, stock INTEGER, raw_json TEXT,
  UNIQUE(pid, option_id, name));
CREATE TABLE IF NOT EXISTS basalam_price_history(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL, price_toman INTEGER,
  original_price_toman INTEGER, stock INTEGER, observed_at TEXT NOT NULL,
  UNIQUE(pid, price_toman, original_price_toman, stock, observed_at));

CREATE TABLE IF NOT EXISTS matches(
  dkp TEXT PRIMARY KEY REFERENCES dk_products(dkp),
  basalam_pid INTEGER NOT NULL UNIQUE REFERENCES basalam_products(pid),
  basalam_url TEXT NOT NULL, digikala_url TEXT NOT NULL,
  match_method TEXT, evidence TEXT, matched_on TEXT, matched_by TEXT,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT, keeper_dkp TEXT);
CREATE INDEX IF NOT EXISTS idx_matches_pid ON matches(basalam_pid);
CREATE TABLE IF NOT EXISTS duplicate_cases(
  id INTEGER PRIMARY KEY, claimant_dkp TEXT, holder_dkp TEXT, basalam_pid INTEGER,
  status TEXT NOT NULL DEFAULT 'pending_decision', decision TEXT,
  ticket_code TEXT, evidence TEXT, recorded_by TEXT, recorded_at TEXT,
  UNIQUE(claimant_dkp, holder_dkp, basalam_pid));
CREATE TABLE IF NOT EXISTS match_candidates(
  id INTEGER PRIMARY KEY, dkp TEXT NOT NULL, basalam_pid INTEGER NOT NULL,
  probability REAL, reason TEXT, computed_at TEXT, UNIQUE(dkp, basalam_pid));
CREATE TABLE IF NOT EXISTS manual_matches(
  id INTEGER PRIMARY KEY, dkp TEXT, draft_id INTEGER, basalam_pid INTEGER,
  matched_at TEXT, matched_by TEXT, source TEXT, synced_at TEXT);
CREATE TABLE IF NOT EXISTS batches(batch_no INTEGER PRIMARY KEY, payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS legacy_drafts(payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS catalog_joins(payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS approved_titles(payload_json TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS data_dictionary(table_name TEXT, column_name TEXT, data_type TEXT, description TEXT, allowed_values TEXT, source TEXT, notes TEXT, PRIMARY KEY(table_name, column_name));

DROP VIEW IF EXISTS v_unmatched;
CREATE VIEW v_unmatched AS
  SELECT p.* FROM dk_products p
  WHERE p.not_in_panel=0 AND p.deleted_at IS NULL
  AND NOT EXISTS (SELECT 1 FROM matches m
                  WHERE m.dkp=p.dkp AND m.deleted_at IS NULL);
CREATE VIEW IF NOT EXISTS v_duplicates_pending AS
  SELECT * FROM duplicate_cases WHERE status='pending_decision';
DROP VIEW IF EXISTS v_approved_no_variant;
CREATE VIEW v_approved_no_variant AS
  SELECT p.* FROM dk_products p WHERE p.panel_status='approved'
  AND p.deleted_at IS NULL AND p.not_in_panel=0
  AND NOT EXISTS (SELECT 1 FROM dk_variants v
                  WHERE v.dkp=p.dkp AND v.deleted_at IS NULL);
CREATE VIEW IF NOT EXISTS v_low_stock AS
  SELECT * FROM dk_variants WHERE active=1 AND marketplace_stock<3 AND deleted_at IS NULL;
CREATE VIEW IF NOT EXISTS v_product_detail AS
  SELECT p.dkp, p.title_fa, p.panel_status, p.digikala_url, p.main_image_url,
    m.basalam_pid, m.basalam_url, b.title AS basalam_title,
    b.original_price_toman, b.stock AS basalam_stock,
    (SELECT count(*) FROM dk_variants v WHERE v.dkp=p.dkp) AS variants_count,
    (SELECT count(*) FROM dk_photos ph WHERE ph.dkp=p.dkp) AS photos_count
  FROM dk_products p LEFT JOIN matches m ON m.dkp=p.dkp
  LEFT JOIN basalam_products b ON b.pid=m.basalam_pid;

CREATE TABLE IF NOT EXISTS actions(
  action_id INTEGER PRIMARY KEY, action_type TEXT NOT NULL, actor TEXT,
  created_at TEXT NOT NULL, external_ref TEXT, external_url TEXT,
  summary TEXT, payload_json TEXT, UNIQUE(action_type, external_ref, created_at));
CREATE INDEX IF NOT EXISTS idx_actions_type ON actions(action_type, created_at);
CREATE TABLE IF NOT EXISTS action_products(
  action_id INTEGER NOT NULL REFERENCES actions(action_id),
  dkp TEXT, basalam_pid INTEGER, role TEXT,
  UNIQUE(action_id, dkp, basalam_pid, role));
CREATE INDEX IF NOT EXISTS idx_action_products_dkp ON action_products(dkp);
CREATE VIEW IF NOT EXISTS v_product_history AS
  SELECT ap.dkp, ap.basalam_pid, ap.role, a.action_type, a.actor,
    a.created_at, a.external_ref, a.external_url, a.summary
  FROM action_products ap JOIN actions a ON a.action_id=ap.action_id;

CREATE TABLE IF NOT EXISTS model_codes(
  code TEXT PRIMARY KEY, prefix TEXT NOT NULL, sequence INTEGER NOT NULL,
  category TEXT, issued_to_account TEXT, dkp TEXT, draft_id INTEGER,
  basalam_pid INTEGER, issued_at TEXT, UNIQUE(prefix, sequence));
CREATE TABLE IF NOT EXISTS rejection_reasons(
  id INTEGER PRIMARY KEY, dkp TEXT, draft_id INTEGER, category TEXT,
  raw_text TEXT, observed_at TEXT, source TEXT,
  UNIQUE(dkp, draft_id, category, raw_text, observed_at));
CREATE TABLE IF NOT EXISTS answer_library(
  id INTEGER PRIMARY KEY, question_id INTEGER, dkp TEXT, question_text TEXT,
  approved_answer TEXT, approved_by TEXT, approved_at TEXT, sent_at TEXT);
CREATE TABLE IF NOT EXISTS dk_returns(
  id INTEGER PRIMARY KEY, order_id INTEGER, dkp TEXT, variant_id INTEGER,
  status TEXT, reason TEXT, observed_at TEXT, source TEXT,
  UNIQUE(order_id, dkp, status, observed_at));
CREATE VIRTUAL TABLE IF NOT EXISTS search_fts USING fts5(
  source, external_id, title, description, tokenize='unicode61');
CREATE VIEW IF NOT EXISTS v_profitability AS
  SELECT p.dkp, p.title_fa, m.basalam_pid, p.purchase_price_rial,
    v.variant_id, v.price_sale_rial AS sale_price_rial,
    CASE WHEN p.purchase_price_rial>0 AND v.price_sale_rial IS NOT NULL
      THEN v.price_sale_rial - p.purchase_price_rial END AS margin_rial,
    CASE WHEN p.purchase_price_rial>0 AND v.price_sale_rial IS NOT NULL
      THEN round(100.0*(v.price_sale_rial-p.purchase_price_rial)/p.purchase_price_rial,1) END AS margin_pct,
    (SELECT COALESCE(sum(quantity),0) FROM dk_order_items oi WHERE oi.variant_id=v.variant_id) AS units_sold,
    (SELECT COALESCE(sum(total_price_rial),0) FROM dk_order_items oi WHERE oi.variant_id=v.variant_id) AS revenue_rial
  FROM dk_products p LEFT JOIN matches m ON m.dkp=p.dkp AND m.deleted_at IS NULL
  LEFT JOIN dk_variants v ON v.dkp=p.dkp AND v.deleted_at IS NULL
  WHERE p.deleted_at IS NULL;
CREATE VIEW IF NOT EXISTS v_data_health AS
  SELECT 'dk_products_live' metric, count(*) value FROM dk_products WHERE deleted_at IS NULL
  UNION ALL SELECT 'dk_products_soft_deleted', count(*) FROM dk_products WHERE deleted_at IS NOT NULL
  UNION ALL SELECT 'unmatched_live', count(*) FROM v_unmatched
  UNION ALL SELECT 'matches_live', count(*) FROM matches WHERE deleted_at IS NULL
  UNION ALL SELECT 'duplicates_pending', count(*) FROM v_duplicates_pending
  UNION ALL SELECT 'approved_no_variant', count(*) FROM v_approved_no_variant
  UNION ALL SELECT 'dk_photos', count(*) FROM dk_photos
  UNION ALL SELECT 'dk_photos_archived', count(*) FROM dk_photos WHERE file_path IS NOT NULL
  UNION ALL SELECT 'basalam_photos', count(*) FROM basalam_photos
  UNION ALL SELECT 'basalam_photos_archived', count(*) FROM basalam_photos WHERE file_path IS NOT NULL
  UNION ALL SELECT 'actions', count(*) FROM actions;

-- v5 (2026-12-20): weekly 5% pricing ramp, purchase-price based target
CREATE TABLE IF NOT EXISTS pricing_ramp(
  id INTEGER PRIMARY KEY,
  dkp TEXT NOT NULL REFERENCES dk_products(dkp),
  variant_id INTEGER UNIQUE REFERENCES dk_variants(variant_id),
  basalam_pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  basalam_price_toman INTEGER,
  basalam_original_price_toman INTEGER,
  purchase_price_rial INTEGER,
  target_sale_rial INTEGER,
  current_sale_rial INTEGER,
  current_k REAL,
  target_k REAL,
  gap_pct REAL,
  weeks_remaining INTEGER,
  step_pct REAL NOT NULL DEFAULT 5.0,
  next_step_sale_rial INTEGER,
  status TEXT NOT NULL,
  blocked_reason TEXT,
  blocked_count INTEGER NOT NULL DEFAULT 0,
  last_raised_at TEXT,
  last_intent_at TEXT,
  updated_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT, deleted_ref TEXT,
  UNIQUE(dkp, variant_id));
CREATE INDEX IF NOT EXISTS idx_pricing_ramp_status ON pricing_ramp(status);
CREATE INDEX IF NOT EXISTS idx_pricing_ramp_dkp ON pricing_ramp(dkp);
CREATE UNIQUE INDEX IF NOT EXISTS idx_pricing_ramp_no_variant
  ON pricing_ramp(dkp) WHERE variant_id IS NULL;

-- v6 (2026-12-20): bot <-> canonical bidirectional operational flow
-- (seller: «داده‌هایی که در ربات اضافه می‌شه، به دیتابیس ریخته بشه
-- و آپدیت بشه. یعنی کلا جریان ورودی و خروجی به دیتابیس کار بکنه»).
-- Bot-entered data lands here via canonical_sync._bidirectional;
-- canonical rows pull back into the bot. See UPDATE-FLOWS.md.
CREATE TABLE IF NOT EXISTS dk_order_item_procurement(
  order_id TEXT NOT NULL, item_key TEXT NOT NULL,
  order_item_id TEXT, variant_id TEXT, product_title TEXT,
  procured_at TEXT, procured_by_platform TEXT,
  procured_by_chat_id INTEGER, procured_by_name TEXT,
  updated_at TEXT, PRIMARY KEY(order_id, item_key));
CREATE TABLE IF NOT EXISTS sales_goals(
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL, month TEXT NOT NULL,
  target_amount INTEGER NOT NULL, created_at TEXT,
  UNIQUE(user_id, month));
CREATE TABLE IF NOT EXISTS bot_match_skips(
  product_key TEXT PRIMARY KEY, skipped_at TEXT, skipped_by TEXT);
CREATE TABLE IF NOT EXISTS bot_stock_confirmations(
  id INTEGER PRIMARY KEY, dkp TEXT, title TEXT, basalam_pid INTEGER,
  basalam_title TEXT, proposed_price_rial INTEGER,
  basalam_primary_toman INTEGER, status TEXT, confirmed_stock INTEGER,
  confirmed_price_rial INTEGER, decided_by_platform TEXT,
  decided_by_chat_id INTEGER, decided_at TEXT, decision_seq INTEGER,
  queue_order REAL, created_at TEXT, source TEXT, block_reason TEXT,
  variant_id TEXT, result_at TEXT);
CREATE TABLE IF NOT EXISTS bot_feature_requests(
  id INTEGER PRIMARY KEY, user_id INTEGER, text TEXT, created_at TEXT);
-- history order items without a Digikala order_item_id keep a
-- deterministic bot_item_key (column in dk_order_items DDL above;
-- restore bug reported by dot-catalog 2026-12-20, fixed same day)

-- v1.18.0 monitoring event log (local only; excluded from public export)
CREATE TABLE IF NOT EXISTS monitoring_events(
  id INTEGER PRIMARY KEY, schema_version INTEGER DEFAULT 1,
  ts_utc TEXT, ts_tehran TEXT, level TEXT, subsystem TEXT,
  event_type TEXT, actor TEXT, entity TEXT, correlation_id TEXT,
  run_id TEXT, duration_ms INTEGER, outcome TEXT, detail TEXT);
CREATE INDEX IF NOT EXISTS idx_mevents_ts ON monitoring_events(ts_utc);
CREATE INDEX IF NOT EXISTS idx_mevents_entity ON monitoring_events(entity, ts_utc);
CREATE INDEX IF NOT EXISTS idx_mevents_sub ON monitoring_events(subsystem, level, ts_utc);
CREATE INDEX IF NOT EXISTS idx_mevents_corr ON monitoring_events(correlation_id);

-- v7 (2026-12-22): Basalam photo scoring for Digikala main-photo
-- suitability (seller instruction). Score = closeness to becoming the
-- Digikala main photo under the allowed local pipeline (background/
-- shadow removal + square framing), 0..1; acceptable = score >= 0.65.
-- One selected main-photo candidate per product with photos (highest
-- score; tie: earlier position, higher resolution). Tool:
-- digikala/score_basalam_photos.py. Bot «🖼 عکس‌های مشکل‌دار» (v1.23.0)
-- lists products with no acceptable photo (incl. no-photo) to Milad
-- and managers. Selection is a DB candidate only; no panel change.
CREATE TABLE IF NOT EXISTS basalam_photo_scores(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  scorer_version TEXT NOT NULL,
  score REAL NOT NULL CHECK(score>=0 AND score<=1),
  score_percent REAL NOT NULL CHECK(score_percent>=0 AND score_percent<=100),
  acceptable INTEGER NOT NULL CHECK(acceptable IN (0,1)),
  threshold REAL NOT NULL,
  components_json TEXT NOT NULL,
  reasons_json TEXT NOT NULL,
  file_hash TEXT,
  width INTEGER, height INTEGER,
  confidence REAL CHECK(confidence>=0 AND confidence<=1),
  phash TEXT,
  scored_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_photo_scores_pid_score
  ON basalam_photo_scores(pid, score DESC);
CREATE INDEX IF NOT EXISTS idx_photo_scores_acceptable
  ON basalam_photo_scores(acceptable, score);
CREATE TABLE IF NOT EXISTS basalam_product_main_photo(
  pid INTEGER PRIMARY KEY REFERENCES basalam_products(pid),
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  score REAL NOT NULL CHECK(score>=0 AND score<=1),
  acceptable INTEGER NOT NULL CHECK(acceptable IN (0,1)),
  selected_at TEXT NOT NULL,
  method TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_main_photo_acceptable
  ON basalam_product_main_photo(acceptable, score);
CREATE VIEW IF NOT EXISTS v_basalam_product_photo_best AS
  SELECT p.pid, p.title, p.url,
         (SELECT COUNT(*) FROM basalam_photos ph WHERE ph.pid=p.pid)
           AS photo_count,
         m.photo_id AS main_photo_id, m.score AS best_score,
         m.acceptable AS has_acceptable_photo
  FROM basalam_products p
  LEFT JOIN basalam_product_main_photo m ON m.pid=p.pid
  WHERE p.deleted_at IS NULL;
CREATE VIEW IF NOT EXISTS v_basalam_problematic_photos AS
  SELECT * FROM v_basalam_product_photo_best b
  WHERE b.photo_count=0 OR b.has_acceptable_photo=0
     OR EXISTS (SELECT 1 FROM basalam_registration_park_tags pk
                WHERE pk.pid=b.pid AND pk.active=1
                  AND pk.reason_category='needs_new_photo');
CREATE TABLE IF NOT EXISTS photo_scoring_config(
  id INTEGER PRIMARY KEY CHECK(id=1),
  scorer_version TEXT NOT NULL,
  threshold REAL NOT NULL CHECK(threshold>0 AND threshold<1),
  weights_json TEXT NOT NULL,
  derivation TEXT,
  updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS basalam_product_photo_tags(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  tag TEXT NOT NULL,
  label_fa TEXT NOT NULL,
  reason TEXT NOT NULL CHECK(reason IN ('no_photo','best_below_threshold')),
  best_score REAL,
  threshold REAL NOT NULL,
  scorer_version TEXT NOT NULL,
  tagged_at TEXT NOT NULL,
  cleared_at TEXT,
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
CREATE UNIQUE INDEX IF NOT EXISTS idx_photo_tags_one_active
  ON basalam_product_photo_tags(pid, tag) WHERE active=1;
CREATE INDEX IF NOT EXISTS idx_photo_tags_milad_list
  ON basalam_product_photo_tags(tag, active, best_score, pid);
CREATE TABLE IF NOT EXISTS basalam_photo_labels(
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL, label TEXT NOT NULL, source TEXT NOT NULL,
  labeled_at TEXT NOT NULL,
  PRIMARY KEY(photo_id, label, source));
CREATE TABLE IF NOT EXISTS photo_outcome_feedback(
  id INTEGER PRIMARY KEY, dkp TEXT, pid INTEGER, photo_id INTEGER,
  scorer_version TEXT, outcome TEXT NOT NULL, detail TEXT,
  observed_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_photo_feedback_pid
  ON photo_outcome_feedback(pid, observed_at);
CREATE TABLE IF NOT EXISTS basalam_photo_mask_checks(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  model TEXT NOT NULL, mask_frac REAL, fragmentation REAL,
  mask_quality REAL, checked_at TEXT NOT NULL);
-- Registration park tags (2026-12-22, batch 276): products reviewed at
-- the top of the queue and deliberately NOT registered (wrong sales
-- unit/pack, no usable photo angle, duplicate, unknown size/gold
-- claim). Active park excludes the product from the registration
-- queue so the next piece does not restart from known-parked items.
-- Soft-cleared (history kept) by the daily scoring run when a new
-- photo arrives or the title/unit changes materially vs the baseline
-- snapshot taken at park time.
CREATE TABLE IF NOT EXISTS basalam_registration_park_tags(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  tag TEXT NOT NULL DEFAULT 'digikala_registration_parked',
  label_fa TEXT NOT NULL DEFAULT 'پارک ثبت دیجی‌کالا',
  reason_category TEXT NOT NULL CHECK(reason_category IN
    ('needs_new_photo','sale_unit_pack','duplicate',
     'size_gold_claim','moderation_deleted','other')),
  reason_code TEXT NOT NULL,
  detail_fa TEXT NOT NULL,
  needed_fa TEXT,
  best_score REAL,
  source TEXT NOT NULL,
  baseline_title TEXT,
  baseline_photos_json TEXT NOT NULL DEFAULT '[]',
  tagged_at TEXT NOT NULL,
  cleared_at TEXT,
  clear_reason TEXT,
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
CREATE UNIQUE INDEX IF NOT EXISTS idx_park_tags_one_active
  ON basalam_registration_park_tags(pid) WHERE active=1;
CREATE INDEX IF NOT EXISTS idx_park_tags_active_reason
  ON basalam_registration_park_tags(active, reason_category, pid);
CREATE VIEW IF NOT EXISTS v_digikala_registration_queue AS
  SELECT p.pid, p.title, p.url, p.stock, p.price_toman,
         p.original_price_toman, m.photo_id AS main_photo_id,
         m.score AS best_score
  FROM basalam_products p
  JOIN basalam_product_main_photo m ON m.pid = p.pid
  WHERE p.deleted_at IS NULL AND m.acceptable = 1
    AND COALESCE(p.stock, 0) > 5
    AND NOT EXISTS (SELECT 1 FROM matches mt
                    WHERE mt.basalam_pid = p.pid
                      AND mt.deleted_at IS NULL)
    AND NOT EXISTS (SELECT 1 FROM basalam_registration_park_tags pk
                    WHERE pk.pid = p.pid AND pk.active = 1)
  ORDER BY m.score DESC, p.pid ASC;
CREATE TABLE IF NOT EXISTS photo_outcomes(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL, dkp TEXT,
  photo_id INTEGER, score REAL, components_json TEXT,
  scorer_version TEXT, threshold REAL, submitted_at TEXT,
  outcome TEXT NOT NULL CHECK(outcome IN
    ('approved','photo_rejected','non_photo_rejected',
     'in_review_pending','photo_parked','deleted_unknown')),
  reason_codes TEXT, outcome_at TEXT, source TEXT NOT NULL,
  captured_at TEXT NOT NULL, UNIQUE(pid, dkp, outcome, source));
CREATE INDEX IF NOT EXISTS idx_photo_outcomes_outcome
  ON photo_outcomes(outcome, outcome_at);
CREATE TABLE IF NOT EXISTS photo_recalibration_runs(
  id INTEGER PRIMARY KEY, run_at TEXT NOT NULL,
  current_version TEXT, candidate_version TEXT,
  labeled_count INTEGER, new_labels INTEGER,
  current_auc REAL, candidate_auc REAL,
  current_false_reg REAL, candidate_false_reg REAL,
  promoted INTEGER NOT NULL DEFAULT 0, note TEXT);
