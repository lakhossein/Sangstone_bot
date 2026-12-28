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
  position INTEGER, url TEXT, original_url TEXT, file_hash TEXT, file_path TEXT, file_bytes INTEGER, archived_at TEXT, qc_status TEXT, qc_by TEXT, qc_at TEXT, deleted_at TEXT, deleted_reason TEXT, UNIQUE(pid, position, url));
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
         (SELECT COUNT(*) FROM basalam_photos ph WHERE ph.pid=p.pid
           AND ph.deleted_at IS NULL)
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
    AND NOT EXISTS (SELECT 1 FROM duplicate_cases dc
                    WHERE dc.basalam_pid = p.pid
                      AND dc.status IN ('pending_decision','deletion_requested'))
    -- batch276 hole (2026-12-22): no match row is not enough; a pid
    -- with a live match candidate may already have a Digikala
    -- counterpart. Gate check_basalam_pid.py is the authority
    -- (candidates + title overlap + pending patches).
    AND NOT EXISTS (SELECT 1 FROM match_candidates mc
                    JOIN dk_products dp ON dp.dkp = mc.dkp
                    WHERE mc.basalam_pid = p.pid
                      AND dp.not_in_panel = 0 AND dp.deleted_at IS NULL
                      AND dp.panel_status NOT IN ('deleted','duplicate'))
  ORDER BY m.score DESC, p.pid ASC;
CREATE TABLE IF NOT EXISTS photo_outcomes(
  id INTEGER PRIMARY KEY, pid INTEGER NOT NULL, dkp TEXT,
  photo_id INTEGER, score REAL, components_json TEXT,
  scorer_version TEXT, threshold REAL, submitted_at TEXT,
  outcome TEXT NOT NULL CHECK(outcome IN
    ('approved','photo_rejected','non_photo_rejected',
     'unknown_rejected','in_review_pending','photo_parked',
     'deleted_unknown')),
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

-- Enum rule v8 (seller order 2026-12-22): see digikala/ENUMS.md + enum_migration.py.
CREATE TABLE IF NOT EXISTS enum_registry(domain TEXT NOT NULL, value TEXT NOT NULL, label_fa TEXT NOT NULL, description TEXT, sort_order INTEGER NOT NULL DEFAULT 0, active INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(domain,value));
CREATE TABLE IF NOT EXISTS enum_columns(table_name TEXT NOT NULL, column_name TEXT NOT NULL, domain TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('converted','complementary','boolean')), enum_column TEXT, notes TEXT, PRIMARY KEY(table_name,column_name));
ALTER TABLE "basalam_attributes" ADD COLUMN "name_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_attributes_name_enum" ON "basalam_attributes"("name_enum");
ALTER TABLE "basalam_photo_labels" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_photo_labels_source_enum" ON "basalam_photo_labels"("source_enum");
ALTER TABLE "basalam_photo_scores" ADD COLUMN "reasons_json_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_photo_scores_reasons_json_enum" ON "basalam_photo_scores"("reasons_json_enum");
ALTER TABLE "basalam_photo_scores" ADD COLUMN "scorer_version_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_photo_scores_scorer_version_enum" ON "basalam_photo_scores"("scorer_version_enum");
ALTER TABLE "basalam_product_main_photo" ADD COLUMN "method_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_product_main_photo_method_enum" ON "basalam_product_main_photo"("method_enum");
ALTER TABLE "basalam_product_photo_tags" ADD COLUMN "scorer_version_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_product_photo_tags_scorer_version_enum" ON "basalam_product_photo_tags"("scorer_version_enum");
ALTER TABLE "basalam_products" ADD COLUMN "basalam_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_basalam_status_enum" ON "basalam_products"("basalam_status_enum");
ALTER TABLE "basalam_products" ADD COLUMN "category_path_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_category_path_enum" ON "basalam_products"("category_path_enum");
ALTER TABLE "basalam_products" ADD COLUMN "deleted_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_deleted_by_enum" ON "basalam_products"("deleted_by_enum");
ALTER TABLE "basalam_products" ADD COLUMN "deleted_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_deleted_reason_enum" ON "basalam_products"("deleted_reason_enum");
ALTER TABLE "basalam_products" ADD COLUMN "unit_type_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_unit_type_enum" ON "basalam_products"("unit_type_enum");
ALTER TABLE "basalam_products" ADD COLUMN "vendor_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_products_vendor_enum" ON "basalam_products"("vendor_enum");
ALTER TABLE "basalam_registration_park_tags" ADD COLUMN "clear_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_registration_park_tags_clear_reason_enum" ON "basalam_registration_park_tags"("clear_reason_enum");
ALTER TABLE "basalam_registration_park_tags" ADD COLUMN "reason_code_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_registration_park_tags_reason_code_enum" ON "basalam_registration_park_tags"("reason_code_enum");
ALTER TABLE "basalam_registration_park_tags" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_registration_park_tags_source_enum" ON "basalam_registration_park_tags"("source_enum");
ALTER TABLE "basalam_shop" ADD COLUMN "vendor_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_basalam_shop_vendor_enum" ON "basalam_shop"("vendor_enum");
ALTER TABLE "bot_stock_confirmations" ADD COLUMN "block_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_bot_stock_confirmations_block_reason_enum" ON "bot_stock_confirmations"("block_reason_enum");
ALTER TABLE "dk_attributes" ADD COLUMN "group_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_attributes_group_title_enum" ON "dk_attributes"("group_title_enum");
ALTER TABLE "dk_orders" ADD COLUMN "status_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_orders_status_title_enum" ON "dk_orders"("status_title_enum");
ALTER TABLE "dk_packages" ADD COLUMN "status_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_packages_status_title_enum" ON "dk_packages"("status_title_enum");
ALTER TABLE "dk_packages" ADD COLUMN "warehouse_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_packages_warehouse_title_enum" ON "dk_packages"("warehouse_title_enum");
ALTER TABLE "dk_photos" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_photos_source_enum" ON "dk_photos"("source_enum");
ALTER TABLE "dk_price_history" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_price_history_source_enum" ON "dk_price_history"("source_enum");
ALTER TABLE "dk_products" ADD COLUMN "brand_title_fa_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_brand_title_fa_enum" ON "dk_products"("brand_title_fa_enum");
ALTER TABLE "dk_products" ADD COLUMN "category_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_category_title_enum" ON "dk_products"("category_title_enum");
ALTER TABLE "dk_products" ADD COLUMN "deleted_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_deleted_by_enum" ON "dk_products"("deleted_by_enum");
ALTER TABLE "dk_products" ADD COLUMN "deleted_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_deleted_reason_enum" ON "dk_products"("deleted_reason_enum");
ALTER TABLE "dk_products" ADD COLUMN "dimension_level_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_dimension_level_enum" ON "dk_products"("dimension_level_enum");
ALTER TABLE "dk_products" ADD COLUMN "moderation_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_moderation_status_enum" ON "dk_products"("moderation_status_enum");
ALTER TABLE "dk_products" ADD COLUMN "panel_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_panel_status_enum" ON "dk_products"("panel_status_enum");
ALTER TABLE "dk_products" ADD COLUMN "rejection_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_rejection_reason_enum" ON "dk_products"("rejection_reason_enum");
ALTER TABLE "dk_products" ADD COLUMN "site_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_site_status_enum" ON "dk_products"("site_status_enum");
ALTER TABLE "dk_products" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_source_enum" ON "dk_products"("source_enum");
ALTER TABLE "dk_products" ADD COLUMN "tags_json_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_products_tags_json_enum" ON "dk_products"("tags_json_enum");
ALTER TABLE "dk_returns" ADD COLUMN "reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_returns_reason_enum" ON "dk_returns"("reason_enum");
ALTER TABLE "dk_returns" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_returns_source_enum" ON "dk_returns"("source_enum");
ALTER TABLE "dk_shipment_items" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_shipment_items_source_enum" ON "dk_shipment_items"("source_enum");
ALTER TABLE "dk_shipments" ADD COLUMN "delivery_type_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_shipments_delivery_type_enum" ON "dk_shipments"("delivery_type_enum");
ALTER TABLE "dk_shipments" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_shipments_source_enum" ON "dk_shipments"("source_enum");
ALTER TABLE "dk_shipments" ADD COLUMN "status_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_shipments_status_title_enum" ON "dk_shipments"("status_title_enum");
ALTER TABLE "dk_shipments" ADD COLUMN "warehouse_title_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_shipments_warehouse_title_enum" ON "dk_shipments"("warehouse_title_enum");
ALTER TABLE "dk_status_history" ADD COLUMN "new_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_status_history_new_status_enum" ON "dk_status_history"("new_status_enum");
ALTER TABLE "dk_status_history" ADD COLUMN "old_status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_status_history_old_status_enum" ON "dk_status_history"("old_status_enum");
ALTER TABLE "dk_status_history" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_status_history_source_enum" ON "dk_status_history"("source_enum");
ALTER TABLE "dk_tickets" ADD COLUMN "category_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_tickets_category_enum" ON "dk_tickets"("category_enum");
ALTER TABLE "dk_tickets" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_tickets_source_enum" ON "dk_tickets"("source_enum");
ALTER TABLE "dk_tickets" ADD COLUMN "status_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_tickets_status_enum" ON "dk_tickets"("status_enum");
ALTER TABLE "dk_variants" ADD COLUMN "deleted_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_variants_deleted_by_enum" ON "dk_variants"("deleted_by_enum");
ALTER TABLE "dk_variants" ADD COLUMN "deleted_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_variants_deleted_reason_enum" ON "dk_variants"("deleted_reason_enum");
ALTER TABLE "dk_variants" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_variants_source_enum" ON "dk_variants"("source_enum");
ALTER TABLE "dk_variants" ADD COLUMN "suppression_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_dk_variants_suppression_reason_enum" ON "dk_variants"("suppression_reason_enum");
ALTER TABLE "duplicate_cases" ADD COLUMN "decision_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_duplicate_cases_decision_enum" ON "duplicate_cases"("decision_enum");
ALTER TABLE "duplicate_cases" ADD COLUMN "recorded_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_duplicate_cases_recorded_by_enum" ON "duplicate_cases"("recorded_by_enum");
ALTER TABLE "manual_matches" ADD COLUMN "matched_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_manual_matches_matched_by_enum" ON "manual_matches"("matched_by_enum");
ALTER TABLE "match_candidates" ADD COLUMN "reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_match_candidates_reason_enum" ON "match_candidates"("reason_enum");
ALTER TABLE "matches" ADD COLUMN "deleted_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_matches_deleted_by_enum" ON "matches"("deleted_by_enum");
ALTER TABLE "matches" ADD COLUMN "deleted_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_matches_deleted_reason_enum" ON "matches"("deleted_reason_enum");
ALTER TABLE "matches" ADD COLUMN "match_method_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_matches_match_method_enum" ON "matches"("match_method_enum");
ALTER TABLE "matches" ADD COLUMN "matched_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_matches_matched_by_enum" ON "matches"("matched_by_enum");
ALTER TABLE "monitoring_events" ADD COLUMN "outcome_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_monitoring_events_outcome_enum" ON "monitoring_events"("outcome_enum");
ALTER TABLE "photo_outcome_feedback" ADD COLUMN "scorer_version_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_photo_outcome_feedback_scorer_version_enum" ON "photo_outcome_feedback"("scorer_version_enum");
ALTER TABLE "photo_outcomes" ADD COLUMN "reason_codes_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_photo_outcomes_reason_codes_enum" ON "photo_outcomes"("reason_codes_enum");
ALTER TABLE "photo_outcomes" ADD COLUMN "scorer_version_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_photo_outcomes_scorer_version_enum" ON "photo_outcomes"("scorer_version_enum");
ALTER TABLE "photo_outcomes" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_photo_outcomes_source_enum" ON "photo_outcomes"("source_enum");
ALTER TABLE "photo_scoring_config" ADD COLUMN "scorer_version_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_photo_scoring_config_scorer_version_enum" ON "photo_scoring_config"("scorer_version_enum");
ALTER TABLE "pricing_ramp" ADD COLUMN "blocked_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_pricing_ramp_blocked_reason_enum" ON "pricing_ramp"("blocked_reason_enum");
ALTER TABLE "pricing_ramp" ADD COLUMN "deleted_by_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_pricing_ramp_deleted_by_enum" ON "pricing_ramp"("deleted_by_enum");
ALTER TABLE "pricing_ramp" ADD COLUMN "deleted_reason_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_pricing_ramp_deleted_reason_enum" ON "pricing_ramp"("deleted_reason_enum");
ALTER TABLE "rejection_reasons" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_rejection_reasons_source_enum" ON "rejection_reasons"("source_enum");
ALTER TABLE "source_raw" ADD COLUMN "entity_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_source_raw_entity_enum" ON "source_raw"("entity_enum");
ALTER TABLE "source_raw" ADD COLUMN "source_enum" TEXT;
CREATE INDEX IF NOT EXISTS "idx_source_raw_source_enum" ON "source_raw"("source_enum");
CREATE TRIGGER "enum_bool_basalam_photo_scores_acceptable_insert" BEFORE INSERT ON "basalam_photo_scores"
                      WHEN NEW."acceptable" IS NOT NULL AND NEW."acceptable" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_scores.acceptable must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_photo_scores_acceptable_update" BEFORE UPDATE OF "acceptable" ON "basalam_photo_scores"
                      WHEN NEW."acceptable" IS NOT NULL AND NEW."acceptable" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_scores.acceptable must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_product_main_photo_acceptable_insert" BEFORE INSERT ON "basalam_product_main_photo"
                      WHEN NEW."acceptable" IS NOT NULL AND NEW."acceptable" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_main_photo.acceptable must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_product_main_photo_acceptable_update" BEFORE UPDATE OF "acceptable" ON "basalam_product_main_photo"
                      WHEN NEW."acceptable" IS NOT NULL AND NEW."acceptable" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_main_photo.acceptable must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_product_photo_tags_active_insert" BEFORE INSERT ON "basalam_product_photo_tags"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_product_photo_tags_active_update" BEFORE UPDATE OF "active" ON "basalam_product_photo_tags"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_free_shipping_insert" BEFORE INSERT ON "basalam_products"
                      WHEN NEW."free_shipping" IS NOT NULL AND NEW."free_shipping" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.free_shipping must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_free_shipping_update" BEFORE UPDATE OF "free_shipping" ON "basalam_products"
                      WHEN NEW."free_shipping" IS NOT NULL AND NEW."free_shipping" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.free_shipping must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_in_stock_insert" BEFORE INSERT ON "basalam_products"
                      WHEN NEW."in_stock" IS NOT NULL AND NEW."in_stock" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.in_stock must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_in_stock_update" BEFORE UPDATE OF "in_stock" ON "basalam_products"
                      WHEN NEW."in_stock" IS NOT NULL AND NEW."in_stock" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.in_stock must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_per_piece_wording_insert" BEFORE INSERT ON "basalam_products"
                      WHEN NEW."per_piece_wording" IS NOT NULL AND NEW."per_piece_wording" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.per_piece_wording must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_products_per_piece_wording_update" BEFORE UPDATE OF "per_piece_wording" ON "basalam_products"
                      WHEN NEW."per_piece_wording" IS NOT NULL AND NEW."per_piece_wording" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_products.per_piece_wording must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_registration_park_tags_active_insert" BEFORE INSERT ON "basalam_registration_park_tags"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_basalam_registration_park_tags_active_update" BEFORE UPDATE OF "active" ON "basalam_registration_park_tags"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_photos_is_main_insert" BEFORE INSERT ON "dk_photos"
                      WHEN NEW."is_main" IS NOT NULL AND NEW."is_main" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_photos.is_main must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_photos_is_main_update" BEFORE UPDATE OF "is_main" ON "dk_photos"
                      WHEN NEW."is_main" IS NOT NULL AND NEW."is_main" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_photos.is_main must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_price_history_active_insert" BEFORE INSERT ON "dk_price_history"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_price_history.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_price_history_active_update" BEFORE UPDATE OF "active" ON "dk_price_history"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_price_history.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_active_insert" BEFORE INSERT ON "dk_products"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_active_update" BEFORE UPDATE OF "active" ON "dk_products"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_fake_insert" BEFORE INSERT ON "dk_products"
                      WHEN NEW."fake" IS NOT NULL AND NEW."fake" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.fake must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_fake_update" BEFORE UPDATE OF "fake" ON "dk_products"
                      WHEN NEW."fake" IS NOT NULL AND NEW."fake" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.fake must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_is_owner_insert" BEFORE INSERT ON "dk_products"
                      WHEN NEW."is_owner" IS NOT NULL AND NEW."is_owner" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.is_owner must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_is_owner_update" BEFORE UPDATE OF "is_owner" ON "dk_products"
                      WHEN NEW."is_owner" IS NOT NULL AND NEW."is_owner" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.is_owner must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_not_in_panel_insert" BEFORE INSERT ON "dk_products"
                      WHEN NEW."not_in_panel" IS NOT NULL AND NEW."not_in_panel" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.not_in_panel must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_products_not_in_panel_update" BEFORE UPDATE OF "not_in_panel" ON "dk_products"
                      WHEN NEW."not_in_panel" IS NOT NULL AND NEW."not_in_panel" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_products.not_in_panel must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_shipment_items_ambiguous_insert" BEFORE INSERT ON "dk_shipment_items"
                      WHEN NEW."ambiguous" IS NOT NULL AND NEW."ambiguous" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.ambiguous must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_shipment_items_ambiguous_update" BEFORE UPDATE OF "ambiguous" ON "dk_shipment_items"
                      WHEN NEW."ambiguous" IS NOT NULL AND NEW."ambiguous" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.ambiguous must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_variants_active_insert" BEFORE INSERT ON "dk_variants"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_variants.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_variants_active_update" BEFORE UPDATE OF "active" ON "dk_variants"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_variants.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_variants_is_archived_insert" BEFORE INSERT ON "dk_variants"
                      WHEN NEW."is_archived" IS NOT NULL AND NEW."is_archived" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_variants.is_archived must be 0/1'); END;
CREATE TRIGGER "enum_bool_dk_variants_is_archived_update" BEFORE UPDATE OF "is_archived" ON "dk_variants"
                      WHEN NEW."is_archived" IS NOT NULL AND NEW."is_archived" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: dk_variants.is_archived must be 0/1'); END;
CREATE TRIGGER "enum_bool_enum_registry_active_insert" BEFORE INSERT ON "enum_registry"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: enum_registry.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_enum_registry_active_update" BEFORE UPDATE OF "active" ON "enum_registry"
                      WHEN NEW."active" IS NOT NULL AND NEW."active" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: enum_registry.active must be 0/1'); END;
CREATE TRIGGER "enum_bool_photo_recalibration_runs_promoted_insert" BEFORE INSERT ON "photo_recalibration_runs"
                      WHEN NEW."promoted" IS NOT NULL AND NEW."promoted" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: photo_recalibration_runs.promoted must be 0/1'); END;
CREATE TRIGGER "enum_bool_photo_recalibration_runs_promoted_update" BEFORE UPDATE OF "promoted" ON "photo_recalibration_runs"
                      WHEN NEW."promoted" IS NOT NULL AND NEW."promoted" NOT IN (0,1)
                      BEGIN SELECT RAISE(ABORT,'enum violation: photo_recalibration_runs.promoted must be 0/1'); END;
CREATE TRIGGER "enum_chk_action_products_role_insert" BEFORE INSERT ON "action_products"
                  WHEN NEW."role" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='action_product_role' AND value=NEW."role" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: action_products.role domain action_product_role (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_action_products_role_update" BEFORE UPDATE OF "role" ON "action_products"
                  WHEN NEW."role" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='action_product_role' AND value=NEW."role" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: action_products.role domain action_product_role (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_actions_action_type_insert" BEFORE INSERT ON "actions"
                  WHEN NEW."action_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='action_type' AND value=NEW."action_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: actions.action_type domain action_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_actions_action_type_update" BEFORE UPDATE OF "action_type" ON "actions"
                  WHEN NEW."action_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='action_type' AND value=NEW."action_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: actions.action_type domain action_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_actions_actor_insert" BEFORE INSERT ON "actions"
                  WHEN NEW."actor" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='actor_account' AND value=NEW."actor" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: actions.actor domain actor_account (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_actions_actor_update" BEFORE UPDATE OF "actor" ON "actions"
                  WHEN NEW."actor" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='actor_account' AND value=NEW."actor" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: actions.actor domain actor_account (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_answer_library_approved_by_insert" BEFORE INSERT ON "answer_library"
                  WHEN NEW."approved_by" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='actor_account' AND value=NEW."approved_by" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: answer_library.approved_by domain actor_account (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_answer_library_approved_by_update" BEFORE UPDATE OF "approved_by" ON "answer_library"
                  WHEN NEW."approved_by" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='actor_account' AND value=NEW."approved_by" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: answer_library.approved_by domain actor_account (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photo_labels_label_insert" BEFORE INSERT ON "basalam_photo_labels"
                  WHEN NEW."label" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_label' AND value=NEW."label" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_labels.label domain photo_label (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photo_labels_label_update" BEFORE UPDATE OF "label" ON "basalam_photo_labels"
                  WHEN NEW."label" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_label' AND value=NEW."label" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_labels.label domain photo_label (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photo_mask_checks_model_insert" BEFORE INSERT ON "basalam_photo_mask_checks"
                  WHEN NEW."model" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='mask_model' AND value=NEW."model" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_mask_checks.model domain mask_model (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photo_mask_checks_model_update" BEFORE UPDATE OF "model" ON "basalam_photo_mask_checks"
                  WHEN NEW."model" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='mask_model' AND value=NEW."model" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photo_mask_checks.model domain mask_model (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photos_qc_status_insert" BEFORE INSERT ON "basalam_photos"
                  WHEN NEW."qc_status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='qc_status' AND value=NEW."qc_status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photos.qc_status domain qc_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_photos_qc_status_update" BEFORE UPDATE OF "qc_status" ON "basalam_photos"
                  WHEN NEW."qc_status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='qc_status' AND value=NEW."qc_status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_photos.qc_status domain qc_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_product_photo_tags_reason_insert" BEFORE INSERT ON "basalam_product_photo_tags"
                  WHEN NEW."reason" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_tag_reason' AND value=NEW."reason" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.reason domain photo_tag_reason (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_product_photo_tags_reason_update" BEFORE UPDATE OF "reason" ON "basalam_product_photo_tags"
                  WHEN NEW."reason" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_tag_reason' AND value=NEW."reason" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.reason domain photo_tag_reason (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_product_photo_tags_tag_insert" BEFORE INSERT ON "basalam_product_photo_tags"
                  WHEN NEW."tag" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_tag' AND value=NEW."tag" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.tag domain photo_tag (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_product_photo_tags_tag_update" BEFORE UPDATE OF "tag" ON "basalam_product_photo_tags"
                  WHEN NEW."tag" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_tag' AND value=NEW."tag" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_photo_tags.tag domain photo_tag (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_registration_park_tags_reason_category_insert" BEFORE INSERT ON "basalam_registration_park_tags"
                  WHEN NEW."reason_category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='park_reason_category' AND value=NEW."reason_category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.reason_category domain park_reason_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_registration_park_tags_reason_category_update" BEFORE UPDATE OF "reason_category" ON "basalam_registration_park_tags"
                  WHEN NEW."reason_category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='park_reason_category' AND value=NEW."reason_category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.reason_category domain park_reason_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_registration_park_tags_tag_insert" BEFORE INSERT ON "basalam_registration_park_tags"
                  WHEN NEW."tag" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='park_tag' AND value=NEW."tag" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.tag domain park_tag (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_basalam_registration_park_tags_tag_update" BEFORE UPDATE OF "tag" ON "basalam_registration_park_tags"
                  WHEN NEW."tag" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='park_tag' AND value=NEW."tag" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_registration_park_tags.tag domain park_tag (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_decided_by_platform_insert" BEFORE INSERT ON "bot_stock_confirmations"
                  WHEN NEW."decided_by_platform" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='platform' AND value=NEW."decided_by_platform" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.decided_by_platform domain platform (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_decided_by_platform_update" BEFORE UPDATE OF "decided_by_platform" ON "bot_stock_confirmations"
                  WHEN NEW."decided_by_platform" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='platform' AND value=NEW."decided_by_platform" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.decided_by_platform domain platform (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_source_insert" BEFORE INSERT ON "bot_stock_confirmations"
                  WHEN NEW."source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='stock_confirmation_source' AND value=NEW."source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.source domain stock_confirmation_source (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_source_update" BEFORE UPDATE OF "source" ON "bot_stock_confirmations"
                  WHEN NEW."source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='stock_confirmation_source' AND value=NEW."source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.source domain stock_confirmation_source (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_status_insert" BEFORE INSERT ON "bot_stock_confirmations"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='stock_confirmation_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.status domain stock_confirmation_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_bot_stock_confirmations_status_update" BEFORE UPDATE OF "status" ON "bot_stock_confirmations"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='stock_confirmation_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: bot_stock_confirmations.status domain stock_confirmation_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_data_dictionary_data_type_insert" BEFORE INSERT ON "data_dictionary"
                  WHEN NEW."data_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='data_type' AND value=NEW."data_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: data_dictionary.data_type domain data_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_data_dictionary_data_type_update" BEFORE UPDATE OF "data_type" ON "data_dictionary"
                  WHEN NEW."data_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='data_type' AND value=NEW."data_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: data_dictionary.data_type domain data_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_order_item_procurement_procured_by_platform_insert" BEFORE INSERT ON "dk_order_item_procurement"
                  WHEN NEW."procured_by_platform" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='platform' AND value=NEW."procured_by_platform" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_order_item_procurement.procured_by_platform domain platform (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_order_item_procurement_procured_by_platform_update" BEFORE UPDATE OF "procured_by_platform" ON "dk_order_item_procurement"
                  WHEN NEW."procured_by_platform" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='platform' AND value=NEW."procured_by_platform" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_order_item_procurement.procured_by_platform domain platform (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_payment_type_insert" BEFORE INSERT ON "dk_orders"
                  WHEN NEW."payment_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='payment_type' AND value=NEW."payment_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.payment_type domain payment_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_payment_type_update" BEFORE UPDATE OF "payment_type" ON "dk_orders"
                  WHEN NEW."payment_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='payment_type' AND value=NEW."payment_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.payment_type domain payment_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_shipping_type_insert" BEFORE INSERT ON "dk_orders"
                  WHEN NEW."shipping_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipping_type' AND value=NEW."shipping_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.shipping_type domain shipping_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_shipping_type_update" BEFORE UPDATE OF "shipping_type" ON "dk_orders"
                  WHEN NEW."shipping_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipping_type' AND value=NEW."shipping_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.shipping_type domain shipping_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_status_insert" BEFORE INSERT ON "dk_orders"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='order_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.status domain order_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_orders_status_update" BEFORE UPDATE OF "status" ON "dk_orders"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='order_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_orders.status domain order_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_packages_status_key_insert" BEFORE INSERT ON "dk_packages"
                  WHEN NEW."status_key" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='package_status' AND value=NEW."status_key" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_packages.status_key domain package_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_packages_status_key_update" BEFORE UPDATE OF "status_key" ON "dk_packages"
                  WHEN NEW."status_key" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='package_status' AND value=NEW."status_key" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_packages.status_key domain package_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_photos_qc_status_insert" BEFORE INSERT ON "dk_photos"
                  WHEN NEW."qc_status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='qc_status' AND value=NEW."qc_status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_photos.qc_status domain qc_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_photos_qc_status_update" BEFORE UPDATE OF "qc_status" ON "dk_photos"
                  WHEN NEW."qc_status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='qc_status' AND value=NEW."qc_status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_photos.qc_status domain qc_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_promotions_status_insert" BEFORE INSERT ON "dk_promotions"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='promotion_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_promotions.status domain promotion_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_promotions_status_update" BEFORE UPDATE OF "status" ON "dk_promotions"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='promotion_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_promotions.status domain promotion_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_returns_status_insert" BEFORE INSERT ON "dk_returns"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='return_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_returns.status domain return_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_returns_status_update" BEFORE UPDATE OF "status" ON "dk_returns"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='return_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_returns.status domain return_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_settlements_status_insert" BEFORE INSERT ON "dk_settlements"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='settlement_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_settlements.status domain settlement_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_settlements_status_update" BEFORE UPDATE OF "status" ON "dk_settlements"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='settlement_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_settlements.status domain settlement_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipment_items_allocation_method_insert" BEFORE INSERT ON "dk_shipment_items"
                  WHEN NEW."allocation_method" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='allocation_method' AND value=NEW."allocation_method" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.allocation_method domain allocation_method (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipment_items_allocation_method_update" BEFORE UPDATE OF "allocation_method" ON "dk_shipment_items"
                  WHEN NEW."allocation_method" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='allocation_method' AND value=NEW."allocation_method" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.allocation_method domain allocation_method (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipment_items_confidence_insert" BEFORE INSERT ON "dk_shipment_items"
                  WHEN NEW."confidence" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='allocation_confidence' AND value=NEW."confidence" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.confidence domain allocation_confidence (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipment_items_confidence_update" BEFORE UPDATE OF "confidence" ON "dk_shipment_items"
                  WHEN NEW."confidence" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='allocation_confidence' AND value=NEW."confidence" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipment_items.confidence domain allocation_confidence (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipments_shipment_type_insert" BEFORE INSERT ON "dk_shipments"
                  WHEN NEW."shipment_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipment_type' AND value=NEW."shipment_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipments.shipment_type domain shipment_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipments_shipment_type_update" BEFORE UPDATE OF "shipment_type" ON "dk_shipments"
                  WHEN NEW."shipment_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipment_type' AND value=NEW."shipment_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipments.shipment_type domain shipment_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipments_status_key_insert" BEFORE INSERT ON "dk_shipments"
                  WHEN NEW."status_key" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipment_status' AND value=NEW."status_key" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipments.status_key domain shipment_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_dk_shipments_status_key_update" BEFORE UPDATE OF "status_key" ON "dk_shipments"
                  WHEN NEW."status_key" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='shipment_status' AND value=NEW."status_key" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: dk_shipments.status_key domain shipment_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_duplicate_cases_status_insert" BEFORE INSERT ON "duplicate_cases"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='duplicate_case_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: duplicate_cases.status domain duplicate_case_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_duplicate_cases_status_update" BEFORE UPDATE OF "status" ON "duplicate_cases"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='duplicate_case_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: duplicate_cases.status domain duplicate_case_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_manual_matches_source_insert" BEFORE INSERT ON "manual_matches"
                  WHEN NEW."source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='manual_match_source' AND value=NEW."source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: manual_matches.source domain manual_match_source (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_manual_matches_source_update" BEFORE UPDATE OF "source" ON "manual_matches"
                  WHEN NEW."source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='manual_match_source' AND value=NEW."source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: manual_matches.source domain manual_match_source (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_model_codes_category_insert" BEFORE INSERT ON "model_codes"
                  WHEN NEW."category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='model_category' AND value=NEW."category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: model_codes.category domain model_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_model_codes_category_update" BEFORE UPDATE OF "category" ON "model_codes"
                  WHEN NEW."category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='model_category' AND value=NEW."category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: model_codes.category domain model_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_actor_insert" BEFORE INSERT ON "monitoring_events"
                  WHEN NEW."actor" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_actor' AND value=NEW."actor" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.actor domain monitoring_actor (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_actor_update" BEFORE UPDATE OF "actor" ON "monitoring_events"
                  WHEN NEW."actor" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_actor' AND value=NEW."actor" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.actor domain monitoring_actor (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_event_type_insert" BEFORE INSERT ON "monitoring_events"
                  WHEN NEW."event_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_event_type' AND value=NEW."event_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.event_type domain monitoring_event_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_event_type_update" BEFORE UPDATE OF "event_type" ON "monitoring_events"
                  WHEN NEW."event_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_event_type' AND value=NEW."event_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.event_type domain monitoring_event_type (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_level_insert" BEFORE INSERT ON "monitoring_events"
                  WHEN NEW."level" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_level' AND value=NEW."level" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.level domain monitoring_level (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_level_update" BEFORE UPDATE OF "level" ON "monitoring_events"
                  WHEN NEW."level" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_level' AND value=NEW."level" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.level domain monitoring_level (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_subsystem_insert" BEFORE INSERT ON "monitoring_events"
                  WHEN NEW."subsystem" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_subsystem' AND value=NEW."subsystem" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.subsystem domain monitoring_subsystem (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_monitoring_events_subsystem_update" BEFORE UPDATE OF "subsystem" ON "monitoring_events"
                  WHEN NEW."subsystem" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='monitoring_subsystem' AND value=NEW."subsystem" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: monitoring_events.subsystem domain monitoring_subsystem (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_photo_outcome_feedback_outcome_insert" BEFORE INSERT ON "photo_outcome_feedback"
                  WHEN NEW."outcome" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_outcome' AND value=NEW."outcome" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: photo_outcome_feedback.outcome domain photo_outcome (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_photo_outcome_feedback_outcome_update" BEFORE UPDATE OF "outcome" ON "photo_outcome_feedback"
                  WHEN NEW."outcome" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_outcome' AND value=NEW."outcome" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: photo_outcome_feedback.outcome domain photo_outcome (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_photo_outcomes_outcome_insert" BEFORE INSERT ON "photo_outcomes"
                  WHEN NEW."outcome" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_outcome' AND value=NEW."outcome" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: photo_outcomes.outcome domain photo_outcome (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_photo_outcomes_outcome_update" BEFORE UPDATE OF "outcome" ON "photo_outcomes"
                  WHEN NEW."outcome" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='photo_outcome' AND value=NEW."outcome" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: photo_outcomes.outcome domain photo_outcome (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_pricing_ramp_status_insert" BEFORE INSERT ON "pricing_ramp"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='pricing_ramp_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: pricing_ramp.status domain pricing_ramp_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_pricing_ramp_status_update" BEFORE UPDATE OF "status" ON "pricing_ramp"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='pricing_ramp_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: pricing_ramp.status domain pricing_ramp_status (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_rejection_reasons_category_insert" BEFORE INSERT ON "rejection_reasons"
                  WHEN NEW."category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='rejection_category' AND value=NEW."category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: rejection_reasons.category domain rejection_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_chk_rejection_reasons_category_update" BEFORE UPDATE OF "category" ON "rejection_reasons"
                  WHEN NEW."category" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='rejection_category' AND value=NEW."category" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: rejection_reasons.category domain rejection_category (insert value into enum_registry first)'); END;
CREATE TRIGGER "enum_sync_basalam_attributes_name_insert" AFTER INSERT ON "basalam_attributes"
                  BEGIN UPDATE "basalam_attributes" SET "name_enum" = CASE WHEN NEW."name" IS NULL THEN NULL WHEN NEW."name"='جنس' THEN 'material' WHEN NEW."name"='مناسب برای' THEN 'suitable_for' WHEN NEW."name"='سایر توضیحات' THEN 'other_notes' WHEN NEW."name"='ابعاد' THEN 'dimensions' WHEN NEW."name"='رنگ' THEN 'color' WHEN NEW."name"='برند' THEN 'brand' WHEN NEW."name"='موارد استفاده' THEN 'usage' WHEN NEW."name"='سایز' THEN 'size' WHEN NEW."name"='نحوه ی نگهداری و شستشو' THEN 'care' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_attributes_name_update" AFTER UPDATE OF "name" ON "basalam_attributes"
                  BEGIN UPDATE "basalam_attributes" SET "name_enum" = CASE WHEN NEW."name" IS NULL THEN NULL WHEN NEW."name"='جنس' THEN 'material' WHEN NEW."name"='مناسب برای' THEN 'suitable_for' WHEN NEW."name"='سایر توضیحات' THEN 'other_notes' WHEN NEW."name"='ابعاد' THEN 'dimensions' WHEN NEW."name"='رنگ' THEN 'color' WHEN NEW."name"='برند' THEN 'brand' WHEN NEW."name"='موارد استفاده' THEN 'usage' WHEN NEW."name"='سایز' THEN 'size' WHEN NEW."name"='نحوه ی نگهداری و شستشو' THEN 'care' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_labels_source_insert" AFTER INSERT ON "basalam_photo_labels"
                  BEGIN UPDATE "basalam_photo_labels" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source"='matches+dk_products approved' THEN 'matches_approved' WHEN NEW."source"='matches+dk_products needs_reedit' THEN 'matches_needs_reedit' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_labels_source_update" AFTER UPDATE OF "source" ON "basalam_photo_labels"
                  BEGIN UPDATE "basalam_photo_labels" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source"='matches+dk_products approved' THEN 'matches_approved' WHEN NEW."source"='matches+dk_products needs_reedit' THEN 'matches_needs_reedit' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_scores_reasons_json_insert" AFTER INSERT ON "basalam_photo_scores"
                  BEGIN UPDATE "basalam_photo_scores" SET "reasons_json_enum" = CASE WHEN NEW."reasons_json" IS NULL OR NEW."reasons_json"='[]' THEN 'none' WHEN NEW."reasons_json" LIKE '%hand_or_model%' THEN 'hand_or_model' WHEN NEW."reasons_json" LIKE '%text%' THEN 'text_or_watermark' WHEN NEW."reasons_json" LIKE '%cropped%' THEN 'cropped' WHEN NEW."reasons_json" LIKE '%multiple_units%' THEN 'multiple_units' WHEN NEW."reasons_json" LIKE '%skin_tones%' THEN 'skin_tones' WHEN NEW."reasons_json" LIKE '%too_large_in_frame%' THEN 'too_large_in_frame' WHEN NEW."reasons_json" LIKE '%too_small_in_frame%' THEN 'too_small_in_frame' WHEN NEW."reasons_json" LIKE '%low_resolution%' THEN 'low_resolution' WHEN NEW."reasons_json" LIKE '%off_center%' THEN 'off_center' WHEN NEW."reasons_json" LIKE '%extra_objects%' THEN 'extra_objects' WHEN NEW."reasons_json" LIKE '%shadow%' THEN 'shadow' WHEN NEW."reasons_json" LIKE '%color_cast%' THEN 'color_cast' WHEN NEW."reasons_json" LIKE '%blur%' THEN 'blur' WHEN NEW."reasons_json" LIKE '%background%' THEN 'background' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_scores_reasons_json_update" AFTER UPDATE OF "reasons_json" ON "basalam_photo_scores"
                  BEGIN UPDATE "basalam_photo_scores" SET "reasons_json_enum" = CASE WHEN NEW."reasons_json" IS NULL OR NEW."reasons_json"='[]' THEN 'none' WHEN NEW."reasons_json" LIKE '%hand_or_model%' THEN 'hand_or_model' WHEN NEW."reasons_json" LIKE '%text%' THEN 'text_or_watermark' WHEN NEW."reasons_json" LIKE '%cropped%' THEN 'cropped' WHEN NEW."reasons_json" LIKE '%multiple_units%' THEN 'multiple_units' WHEN NEW."reasons_json" LIKE '%skin_tones%' THEN 'skin_tones' WHEN NEW."reasons_json" LIKE '%too_large_in_frame%' THEN 'too_large_in_frame' WHEN NEW."reasons_json" LIKE '%too_small_in_frame%' THEN 'too_small_in_frame' WHEN NEW."reasons_json" LIKE '%low_resolution%' THEN 'low_resolution' WHEN NEW."reasons_json" LIKE '%off_center%' THEN 'off_center' WHEN NEW."reasons_json" LIKE '%extra_objects%' THEN 'extra_objects' WHEN NEW."reasons_json" LIKE '%shadow%' THEN 'shadow' WHEN NEW."reasons_json" LIKE '%color_cast%' THEN 'color_cast' WHEN NEW."reasons_json" LIKE '%blur%' THEN 'blur' WHEN NEW."reasons_json" LIKE '%background%' THEN 'background' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_scores_scorer_version_insert" AFTER INSERT ON "basalam_photo_scores"
                  BEGIN UPDATE "basalam_photo_scores" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_photo_scores_scorer_version_update" AFTER UPDATE OF "scorer_version" ON "basalam_photo_scores"
                  BEGIN UPDATE "basalam_photo_scores" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_product_main_photo_method_insert" AFTER INSERT ON "basalam_product_main_photo"
                  BEGIN UPDATE "basalam_product_main_photo" SET "method_enum" = CASE WHEN NEW."method" IS NULL THEN NULL WHEN NEW."method" LIKE '%highest%' THEN 'highest_score' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_product_main_photo_method_update" AFTER UPDATE OF "method" ON "basalam_product_main_photo"
                  BEGIN UPDATE "basalam_product_main_photo" SET "method_enum" = CASE WHEN NEW."method" IS NULL THEN NULL WHEN NEW."method" LIKE '%highest%' THEN 'highest_score' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_product_photo_tags_scorer_version_insert" AFTER INSERT ON "basalam_product_photo_tags"
                  BEGIN UPDATE "basalam_product_photo_tags" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_product_photo_tags_scorer_version_update" AFTER UPDATE OF "scorer_version" ON "basalam_product_photo_tags"
                  BEGIN UPDATE "basalam_product_photo_tags" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_basalam_status_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "basalam_status_enum" = CASE WHEN NEW."basalam_status" IS NULL THEN NULL WHEN NEW."basalam_status"='در دسترس' THEN 'available' WHEN NEW."basalam_status"='not_in_snapshot' THEN 'not_in_snapshot' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_basalam_status_update" AFTER UPDATE OF "basalam_status" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "basalam_status_enum" = CASE WHEN NEW."basalam_status" IS NULL THEN NULL WHEN NEW."basalam_status"='در دسترس' THEN 'available' WHEN NEW."basalam_status"='not_in_snapshot' THEN 'not_in_snapshot' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_category_path_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "category_path_enum" = CASE WHEN NEW."category_path" IS NULL THEN NULL WHEN NEW."category_path" LIKE '%سنگ های قیمتی%' THEN 'gemstones' WHEN NEW."category_path" LIKE '%زیورآلات زنانه%' THEN 'jewelry_women' WHEN NEW."category_path" LIKE '%زیورآلات مردانه%' THEN 'jewelry_men' WHEN NEW."category_path" LIKE '%تسبیح و صلوات شمار%' THEN 'tasbih' WHEN NEW."category_path" LIKE '%زیورآلات دخترانه%' THEN 'jewelry_girls' WHEN NEW."category_path" LIKE '%اکسسوری زنانه%' THEN 'accessory_women' WHEN NEW."category_path" LIKE '%اکسسوری مردانه%' THEN 'accessory_men' WHEN NEW."category_path" LIKE '%مکرومه بافی%' THEN 'macrame' WHEN NEW."category_path" LIKE '%محصولات برنزی%' THEN 'bronze' WHEN NEW."category_path" LIKE '%ابزار بافتنی%' THEN 'knitting_tools' WHEN NEW."category_path" LIKE '%ابزار مینا کاری%' THEN 'enamel_tools' WHEN NEW."category_path" LIKE '%ابزار چرم دوزی%' THEN 'leather_tools' WHEN NEW."category_path" LIKE '%لوازم خیاطی%' THEN 'sewing' WHEN NEW."category_path" LIKE '%اکسسوری دخترانه%' THEN 'accessory_girls' WHEN NEW."category_path" LIKE '%اکسسوری و ساعت پسرانه%' THEN 'accessory_boys' WHEN NEW."category_path" LIKE '%لوازم جانبی موبایل%' THEN 'mobile_accessory' WHEN NEW."category_path" LIKE '%آیات و ادعیه کارتی%' THEN 'prayer_cards' WHEN NEW."category_path" LIKE '%محصولات شیشه گری%' THEN 'glass' WHEN NEW."category_path" LIKE '%محصولات برنجی%' THEN 'brass' WHEN NEW."category_path" LIKE '%عینک مردانه%' THEN 'glasses_men' WHEN NEW."category_path" LIKE '%حکاکی و نقاشی روی سنگ%' THEN 'stone_engraving' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_category_path_update" AFTER UPDATE OF "category_path" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "category_path_enum" = CASE WHEN NEW."category_path" IS NULL THEN NULL WHEN NEW."category_path" LIKE '%سنگ های قیمتی%' THEN 'gemstones' WHEN NEW."category_path" LIKE '%زیورآلات زنانه%' THEN 'jewelry_women' WHEN NEW."category_path" LIKE '%زیورآلات مردانه%' THEN 'jewelry_men' WHEN NEW."category_path" LIKE '%تسبیح و صلوات شمار%' THEN 'tasbih' WHEN NEW."category_path" LIKE '%زیورآلات دخترانه%' THEN 'jewelry_girls' WHEN NEW."category_path" LIKE '%اکسسوری زنانه%' THEN 'accessory_women' WHEN NEW."category_path" LIKE '%اکسسوری مردانه%' THEN 'accessory_men' WHEN NEW."category_path" LIKE '%مکرومه بافی%' THEN 'macrame' WHEN NEW."category_path" LIKE '%محصولات برنزی%' THEN 'bronze' WHEN NEW."category_path" LIKE '%ابزار بافتنی%' THEN 'knitting_tools' WHEN NEW."category_path" LIKE '%ابزار مینا کاری%' THEN 'enamel_tools' WHEN NEW."category_path" LIKE '%ابزار چرم دوزی%' THEN 'leather_tools' WHEN NEW."category_path" LIKE '%لوازم خیاطی%' THEN 'sewing' WHEN NEW."category_path" LIKE '%اکسسوری دخترانه%' THEN 'accessory_girls' WHEN NEW."category_path" LIKE '%اکسسوری و ساعت پسرانه%' THEN 'accessory_boys' WHEN NEW."category_path" LIKE '%لوازم جانبی موبایل%' THEN 'mobile_accessory' WHEN NEW."category_path" LIKE '%آیات و ادعیه کارتی%' THEN 'prayer_cards' WHEN NEW."category_path" LIKE '%محصولات شیشه گری%' THEN 'glass' WHEN NEW."category_path" LIKE '%محصولات برنجی%' THEN 'brass' WHEN NEW."category_path" LIKE '%عینک مردانه%' THEN 'glasses_men' WHEN NEW."category_path" LIKE '%حکاکی و نقاشی روی سنگ%' THEN 'stone_engraving' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_deleted_by_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_deleted_by_update" AFTER UPDATE OF "deleted_by" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_deleted_reason_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_deleted_reason_update" AFTER UPDATE OF "deleted_reason" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_unit_type_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "unit_type_enum" = CASE WHEN NEW."unit_type" IS NULL THEN NULL WHEN NEW."unit_type"='عددی' THEN 'piece' WHEN NEW."unit_type"='گرم' THEN 'gram' WHEN NEW."unit_type"='جفت' THEN 'pair' WHEN NEW."unit_type"='سانتی‌متر' THEN 'cm' WHEN NEW."unit_type"='تکه (اسلایس)' THEN 'slice' WHEN NEW."unit_type"='کیلوگرم' THEN 'kg' WHEN NEW."unit_type"='کیلو‌گرم' THEN 'kg' WHEN NEW."unit_type"='متر' THEN 'meter' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_unit_type_update" AFTER UPDATE OF "unit_type" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "unit_type_enum" = CASE WHEN NEW."unit_type" IS NULL THEN NULL WHEN NEW."unit_type"='عددی' THEN 'piece' WHEN NEW."unit_type"='گرم' THEN 'gram' WHEN NEW."unit_type"='جفت' THEN 'pair' WHEN NEW."unit_type"='سانتی‌متر' THEN 'cm' WHEN NEW."unit_type"='تکه (اسلایس)' THEN 'slice' WHEN NEW."unit_type"='کیلوگرم' THEN 'kg' WHEN NEW."unit_type"='کیلو‌گرم' THEN 'kg' WHEN NEW."unit_type"='متر' THEN 'meter' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_vendor_insert" AFTER INSERT ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "vendor_enum" = CASE WHEN NEW."vendor" IS NULL THEN NULL WHEN NEW."vendor" IN ('javaheri_masih') THEN NEW."vendor" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_products_vendor_update" AFTER UPDATE OF "vendor" ON "basalam_products"
                  BEGIN UPDATE "basalam_products" SET "vendor_enum" = CASE WHEN NEW."vendor" IS NULL THEN NULL WHEN NEW."vendor" IN ('javaheri_masih') THEN NEW."vendor" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_clear_reason_insert" AFTER INSERT ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "clear_reason_enum" = CASE WHEN NEW."clear_reason" IS NULL THEN NULL WHEN NEW."clear_reason" LIKE '%photo%' THEN 'new_photo' WHEN NEW."clear_reason" LIKE '%عکس%' THEN 'new_photo' WHEN NEW."clear_reason" LIKE '%title%' THEN 'title_changed' WHEN NEW."clear_reason" LIKE '%عنوان%' THEN 'title_changed' WHEN NEW."clear_reason" LIKE '%manual%' THEN 'manual' WHEN NEW."clear_reason" LIKE '%دستی%' THEN 'manual' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_clear_reason_update" AFTER UPDATE OF "clear_reason" ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "clear_reason_enum" = CASE WHEN NEW."clear_reason" IS NULL THEN NULL WHEN NEW."clear_reason" LIKE '%photo%' THEN 'new_photo' WHEN NEW."clear_reason" LIKE '%عکس%' THEN 'new_photo' WHEN NEW."clear_reason" LIKE '%title%' THEN 'title_changed' WHEN NEW."clear_reason" LIKE '%عنوان%' THEN 'title_changed' WHEN NEW."clear_reason" LIKE '%manual%' THEN 'manual' WHEN NEW."clear_reason" LIKE '%دستی%' THEN 'manual' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_reason_code_insert" AFTER INSERT ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "reason_code_enum" = CASE WHEN NEW."reason_code" IS NULL THEN NULL WHEN NEW."reason_code" LIKE 'duplicate_of_%' THEN 'duplicate_of' WHEN NEW."reason_code" IN ('single_bead_no_single_photo','prohibited_or_approved_price_list','wholesale_pack100_single_photo','wholesale_pack1000_single_photo','text_incomplete_layout','stand_and_cropped','set_no_complete_photo','ring_size_unknown_gold_claim','pack10_photo6','pack100_single_photo','pack100_photo6','mannequin_pile_only','extra_object_all_angles','chain_cropped','bead_chip_strand','bead_pile_no_single_photo','bead_strand','bead_tweezers','card_text_thin_chain','chain_inclusion_unclear','cord_clasp_closeup','cropped_frame','cross_symbol_synthetic_turquoise','dark_interior_labels','famous_design_glow','gate_blocked','gate_blocked_bead_strand','gate_blocked_hand_only','gate_blocked_jar','gate_blocked_pack','gate_blocked_pack100','gate_blocked_pack1000','gate_blocked_pile','gate_blocked_set','glow_letter_single_no_single_photo','glow_letters_unit_unclear','glow_pile_photo','hand_and_multiple_stand','hand_dark_only','hand_only','interior_not_white','jar_catalog_text_photo','multiple_on_stand_text','necklace_card_text','necklace_chain_cropped','necklace_chain_cropped_black_bg','necklace_chain_cropped_gram_unit','necklace_in_box_chain','necklace_stand','necklace_text_bg','necklace_text_plant','necklace_with_chain','pack_photo_mismatch','pack_pile_photo','pendant_pile_hand_chain','pendant_pile_photo','shadow_halo_interior','single_gem_multi_photo','single_gem_pile_photo','single_stone_pile_photo','stand_hidden_part','text_closeup_incomplete','tiny_stones_pile','unit1_box12_photo','hand_model_text','unit_gram_multi_stone','unit1_box_multi_item','collage_text','cutout_shadow_cord','counterpart_and_bust','counterpart_and_collage','unit_gram_scene','counterpart_possible') THEN NEW."reason_code" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_reason_code_update" AFTER UPDATE OF "reason_code" ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "reason_code_enum" = CASE WHEN NEW."reason_code" IS NULL THEN NULL WHEN NEW."reason_code" LIKE 'duplicate_of_%' THEN 'duplicate_of' WHEN NEW."reason_code" IN ('single_bead_no_single_photo','prohibited_or_approved_price_list','wholesale_pack100_single_photo','wholesale_pack1000_single_photo','text_incomplete_layout','stand_and_cropped','set_no_complete_photo','ring_size_unknown_gold_claim','pack10_photo6','pack100_single_photo','pack100_photo6','mannequin_pile_only','extra_object_all_angles','chain_cropped','bead_chip_strand','bead_pile_no_single_photo','bead_strand','bead_tweezers','card_text_thin_chain','chain_inclusion_unclear','cord_clasp_closeup','cropped_frame','cross_symbol_synthetic_turquoise','dark_interior_labels','famous_design_glow','gate_blocked','gate_blocked_bead_strand','gate_blocked_hand_only','gate_blocked_jar','gate_blocked_pack','gate_blocked_pack100','gate_blocked_pack1000','gate_blocked_pile','gate_blocked_set','glow_letter_single_no_single_photo','glow_letters_unit_unclear','glow_pile_photo','hand_and_multiple_stand','hand_dark_only','hand_only','interior_not_white','jar_catalog_text_photo','multiple_on_stand_text','necklace_card_text','necklace_chain_cropped','necklace_chain_cropped_black_bg','necklace_chain_cropped_gram_unit','necklace_in_box_chain','necklace_stand','necklace_text_bg','necklace_text_plant','necklace_with_chain','pack_photo_mismatch','pack_pile_photo','pendant_pile_hand_chain','pendant_pile_photo','shadow_halo_interior','single_gem_multi_photo','single_gem_pile_photo','single_stone_pile_photo','stand_hidden_part','text_closeup_incomplete','tiny_stones_pile','unit1_box12_photo','hand_model_text','unit_gram_multi_stone','unit1_box_multi_item','collage_text','cutout_shadow_cord','counterpart_and_bust','counterpart_and_collage','unit_gram_scene','counterpart_possible') THEN NEW."reason_code" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_source_insert" AFTER INSERT ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas','batch368','batch428') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_registration_park_tags_source_update" AFTER UPDATE OF "source" ON "basalam_registration_park_tags"
                  BEGIN UPDATE "basalam_registration_park_tags" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas','batch368','batch428') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_shop_vendor_insert" AFTER INSERT ON "basalam_shop"
                  BEGIN UPDATE "basalam_shop" SET "vendor_enum" = CASE WHEN NEW."vendor" IS NULL THEN NULL WHEN NEW."vendor" IN ('javaheri_masih') THEN NEW."vendor" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_basalam_shop_vendor_update" AFTER UPDATE OF "vendor" ON "basalam_shop"
                  BEGIN UPDATE "basalam_shop" SET "vendor_enum" = CASE WHEN NEW."vendor" IS NULL THEN NULL WHEN NEW."vendor" IN ('javaheri_masih') THEN NEW."vendor" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_bot_stock_confirmations_block_reason_insert" AFTER INSERT ON "bot_stock_confirmations"
                  BEGIN UPDATE "bot_stock_confirmations" SET "block_reason_enum" = CASE WHEN NEW."block_reason" IS NULL THEN NULL WHEN NEW."block_reason" LIKE '%created via API%' THEN 'variant_created' WHEN NEW."block_reason" LIKE '%reference-price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%reference price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%basalam stock%' THEN 'low_basalam_stock' WHEN NEW."block_reason" LIKE '%ring size unknown%' THEN 'ring_size_unknown' WHEN NEW."block_reason" LIKE '%existing inactive variant%' THEN 'existing_inactive_variant' WHEN NEW."block_reason" LIKE '%existing active variant%' THEN 'existing_active_variant' WHEN NEW."block_reason" LIKE '%pre-existing variant%' THEN 'existing_active_variant' WHEN NEW."block_reason" LIKE '%variant(s) created%' THEN 'variant_created' WHEN NEW."block_reason" LIKE '%title mismatch%' THEN 'title_mismatch' WHEN NEW."block_reason" LIKE '%reference price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%bead%' THEN 'bead_protocol' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_bot_stock_confirmations_block_reason_update" AFTER UPDATE OF "block_reason" ON "bot_stock_confirmations"
                  BEGIN UPDATE "bot_stock_confirmations" SET "block_reason_enum" = CASE WHEN NEW."block_reason" IS NULL THEN NULL WHEN NEW."block_reason" LIKE '%created via API%' THEN 'variant_created' WHEN NEW."block_reason" LIKE '%reference-price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%reference price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%basalam stock%' THEN 'low_basalam_stock' WHEN NEW."block_reason" LIKE '%ring size unknown%' THEN 'ring_size_unknown' WHEN NEW."block_reason" LIKE '%existing inactive variant%' THEN 'existing_inactive_variant' WHEN NEW."block_reason" LIKE '%existing active variant%' THEN 'existing_active_variant' WHEN NEW."block_reason" LIKE '%pre-existing variant%' THEN 'existing_active_variant' WHEN NEW."block_reason" LIKE '%variant(s) created%' THEN 'variant_created' WHEN NEW."block_reason" LIKE '%title mismatch%' THEN 'title_mismatch' WHEN NEW."block_reason" LIKE '%reference price%' THEN 'reference_price' WHEN NEW."block_reason" LIKE '%bead%' THEN 'bead_protocol' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_attributes_group_title_insert" AFTER INSERT ON "dk_attributes"
                  BEGIN UPDATE "dk_attributes" SET "group_title_enum" = CASE WHEN NEW."group_title" IS NULL THEN NULL WHEN NEW."group_title"='مشخصات' THEN 'specs' WHEN NEW."group_title"='گردنبند زنانه' THEN 'necklace_women' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_attributes_group_title_update" AFTER UPDATE OF "group_title" ON "dk_attributes"
                  BEGIN UPDATE "dk_attributes" SET "group_title_enum" = CASE WHEN NEW."group_title" IS NULL THEN NULL WHEN NEW."group_title"='مشخصات' THEN 'specs' WHEN NEW."group_title"='گردنبند زنانه' THEN 'necklace_women' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_orders_status_title_insert" AFTER INSERT ON "dk_orders"
                  BEGIN UPDATE "dk_orders" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_orders_status_title_update" AFTER UPDATE OF "status_title" ON "dk_orders"
                  BEGIN UPDATE "dk_orders" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_packages_status_title_insert" AFTER INSERT ON "dk_packages"
                  BEGIN UPDATE "dk_packages" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_packages_status_title_update" AFTER UPDATE OF "status_title" ON "dk_packages"
                  BEGIN UPDATE "dk_packages" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_packages_warehouse_title_insert" AFTER INSERT ON "dk_packages"
                  BEGIN UPDATE "dk_packages" SET "warehouse_title_enum" = CASE WHEN NEW."warehouse_title" IS NULL THEN NULL WHEN NEW."warehouse_title"='اسلام شهر' THEN 'eslamshahr' WHEN NEW."warehouse_title"='انبار دانش' THEN 'danesh_warehouse' WHEN NEW."warehouse_title"='' THEN 'unspecified' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_packages_warehouse_title_update" AFTER UPDATE OF "warehouse_title" ON "dk_packages"
                  BEGIN UPDATE "dk_packages" SET "warehouse_title_enum" = CASE WHEN NEW."warehouse_title" IS NULL THEN NULL WHEN NEW."warehouse_title"='اسلام شهر' THEN 'eslamshahr' WHEN NEW."warehouse_title"='انبار دانش' THEN 'danesh_warehouse' WHEN NEW."warehouse_title"='' THEN 'unspecified' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_photos_source_insert" AFTER INSERT ON "dk_photos"
                  BEGIN UPDATE "dk_photos" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_photos_source_update" AFTER UPDATE OF "source" ON "dk_photos"
                  BEGIN UPDATE "dk_photos" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_price_history_source_insert" AFTER INSERT ON "dk_price_history"
                  BEGIN UPDATE "dk_price_history" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_price_history_source_update" AFTER UPDATE OF "source" ON "dk_price_history"
                  BEGIN UPDATE "dk_price_history" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_brand_title_fa_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "brand_title_fa_enum" = CASE WHEN NEW."brand_title_fa" IS NULL THEN NULL WHEN NEW."brand_title_fa"='متفرقه' THEN 'misc' WHEN NEW."brand_title_fa"='مهر و ماه' THEN 'mehr_o_mah' WHEN NEW."brand_title_fa"='استیل' THEN 'steel' WHEN NEW."brand_title_fa"='مارک گلد' THEN 'mark_gold' WHEN NEW."brand_title_fa"='سلین کالا' THEN 'selin_kala' WHEN NEW."brand_title_fa"='سنگستوون' THEN 'sangestoon' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_brand_title_fa_update" AFTER UPDATE OF "brand_title_fa" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "brand_title_fa_enum" = CASE WHEN NEW."brand_title_fa" IS NULL THEN NULL WHEN NEW."brand_title_fa"='متفرقه' THEN 'misc' WHEN NEW."brand_title_fa"='مهر و ماه' THEN 'mehr_o_mah' WHEN NEW."brand_title_fa"='استیل' THEN 'steel' WHEN NEW."brand_title_fa"='مارک گلد' THEN 'mark_gold' WHEN NEW."brand_title_fa"='سلین کالا' THEN 'selin_kala' WHEN NEW."brand_title_fa"='سنگستوون' THEN 'sangestoon' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_category_title_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "category_title_enum" = CASE WHEN NEW."category_title" IS NULL THEN NULL WHEN NEW."category_title"='دستبند زنانه و مردانه' THEN 'bracelet_unisex' WHEN NEW."category_title"='دستبند زنانه' THEN 'bracelet_women' WHEN NEW."category_title"='دستبند مردانه' THEN 'bracelet_men' WHEN NEW."category_title"='دستبند' THEN 'bracelet' WHEN NEW."category_title"='ملزومات زیورآلات زنانه' THEN 'accessory_women' WHEN NEW."category_title"='ملزومات زیورآلات' THEN 'accessory' WHEN NEW."category_title"='سنگ زینتی' THEN 'gemstone' WHEN NEW."category_title"='سنگ راف' THEN 'rough_stone' WHEN NEW."category_title"='تسبیح' THEN 'tasbih' WHEN NEW."category_title"='آویز زنانه و مردانه' THEN 'pendant_unisex' WHEN NEW."category_title"='آویز زنانه' THEN 'pendant_women' WHEN NEW."category_title"='آویز مردانه' THEN 'pendant_men' WHEN NEW."category_title"='گردنبند زنانه و مردانه' THEN 'necklace_unisex' WHEN NEW."category_title"='گردنبند زنانه' THEN 'necklace_women' WHEN NEW."category_title"='گردنبند مردانه' THEN 'necklace_men' WHEN NEW."category_title"='گوشواره زنانه' THEN 'earring_women' WHEN NEW."category_title"='انگشتر زنانه و مردانه' THEN 'ring_unisex' WHEN NEW."category_title"='انگشتر زنانه' THEN 'ring_women' WHEN NEW."category_title"='انگشتر مردانه' THEN 'ring_men' WHEN NEW."category_title"='زنجیر زنانه' THEN 'chain_women' WHEN NEW."category_title"='ست زیورآلات زنانه' THEN 'set_women' WHEN NEW."category_title"='ست دستبند زنانه و مردانه' THEN 'bracelet_set_unisex' WHEN NEW."category_title"='پابند زنانه' THEN 'anklet_women' WHEN NEW."category_title"='سایر لوازم تزئینی' THEN 'decorative_other' WHEN NEW."category_title"='ماساژور دستی' THEN 'massager' WHEN NEW."category_title"='پیچ و مهره، رول پلاک، میخ و پرچ' THEN 'hardware' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_category_title_update" AFTER UPDATE OF "category_title" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "category_title_enum" = CASE WHEN NEW."category_title" IS NULL THEN NULL WHEN NEW."category_title"='دستبند زنانه و مردانه' THEN 'bracelet_unisex' WHEN NEW."category_title"='دستبند زنانه' THEN 'bracelet_women' WHEN NEW."category_title"='دستبند مردانه' THEN 'bracelet_men' WHEN NEW."category_title"='دستبند' THEN 'bracelet' WHEN NEW."category_title"='ملزومات زیورآلات زنانه' THEN 'accessory_women' WHEN NEW."category_title"='ملزومات زیورآلات' THEN 'accessory' WHEN NEW."category_title"='سنگ زینتی' THEN 'gemstone' WHEN NEW."category_title"='سنگ راف' THEN 'rough_stone' WHEN NEW."category_title"='تسبیح' THEN 'tasbih' WHEN NEW."category_title"='آویز زنانه و مردانه' THEN 'pendant_unisex' WHEN NEW."category_title"='آویز زنانه' THEN 'pendant_women' WHEN NEW."category_title"='آویز مردانه' THEN 'pendant_men' WHEN NEW."category_title"='گردنبند زنانه و مردانه' THEN 'necklace_unisex' WHEN NEW."category_title"='گردنبند زنانه' THEN 'necklace_women' WHEN NEW."category_title"='گردنبند مردانه' THEN 'necklace_men' WHEN NEW."category_title"='گوشواره زنانه' THEN 'earring_women' WHEN NEW."category_title"='انگشتر زنانه و مردانه' THEN 'ring_unisex' WHEN NEW."category_title"='انگشتر زنانه' THEN 'ring_women' WHEN NEW."category_title"='انگشتر مردانه' THEN 'ring_men' WHEN NEW."category_title"='زنجیر زنانه' THEN 'chain_women' WHEN NEW."category_title"='ست زیورآلات زنانه' THEN 'set_women' WHEN NEW."category_title"='ست دستبند زنانه و مردانه' THEN 'bracelet_set_unisex' WHEN NEW."category_title"='پابند زنانه' THEN 'anklet_women' WHEN NEW."category_title"='سایر لوازم تزئینی' THEN 'decorative_other' WHEN NEW."category_title"='ماساژور دستی' THEN 'massager' WHEN NEW."category_title"='پیچ و مهره، رول پلاک، میخ و پرچ' THEN 'hardware' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_deleted_by_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_deleted_by_update" AFTER UPDATE OF "deleted_by" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_deleted_reason_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_deleted_reason_update" AFTER UPDATE OF "deleted_reason" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_dimension_level_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "dimension_level_enum" = CASE WHEN NEW."dimension_level" IS NULL THEN NULL WHEN NEW."dimension_level" IN ('product','item') THEN NEW."dimension_level" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_dimension_level_update" AFTER UPDATE OF "dimension_level" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "dimension_level_enum" = CASE WHEN NEW."dimension_level" IS NULL THEN NULL WHEN NEW."dimension_level" IN ('product','item') THEN NEW."dimension_level" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_moderation_status_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "moderation_status_enum" = CASE WHEN NEW."moderation_status" IS NULL THEN NULL WHEN NEW."moderation_status" IN ('approved','in_review','removed','waiting_for_confirm','in_review_after_approved','edit_after_approved','duplicate') THEN NEW."moderation_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_moderation_status_update" AFTER UPDATE OF "moderation_status" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "moderation_status_enum" = CASE WHEN NEW."moderation_status" IS NULL THEN NULL WHEN NEW."moderation_status" IN ('approved','in_review','removed','waiting_for_confirm','in_review_after_approved','edit_after_approved','duplicate') THEN NEW."moderation_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_panel_status_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "panel_status_enum" = CASE WHEN NEW."panel_status" IS NULL THEN NULL WHEN NEW."panel_status" IN ('approved','in_review','needs_edit','needs_reedit','deleted','duplicate') THEN NEW."panel_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_panel_status_update" AFTER UPDATE OF "panel_status" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "panel_status_enum" = CASE WHEN NEW."panel_status" IS NULL THEN NULL WHEN NEW."panel_status" IN ('approved','in_review','needs_edit','needs_reedit','deleted','duplicate') THEN NEW."panel_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
-- rejection-reason taxonomy trigger (2026-12-28): generated from
-- registration_log.REASON_TAXONOMY patterns, specific before
-- generic; unread -> unknown, read unclassifiable -> other.
CREATE TRIGGER "enum_sync_dk_products_rejection_reason_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "rejection_reason_enum" = CASE WHEN NEW."rejection_reason" IS NULL OR NEW."rejection_reason"='' THEN NULL WHEN NEW."rejection_reason" LIKE 'outcome=%' THEN 'unknown' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک تصویر اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک dkp%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%link dkp%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک نمونه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک برای عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%digikala.com/product/dkp-%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمونه کارشناس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%arrangement sample%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%sample linked%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reference image%' THEN 'photo_reference_link' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate image%' THEN 'photo_duplicate_image' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس کالای دیگر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%wrong product%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس مربوط به کالا نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر با کالا مطابقت ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%این عکس به کالا مرتبط نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس فرعی به کالای معرفی شده مربوط نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس با کالا مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image does not match%' THEN 'photo_wrong_product' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم با عکس اصلی متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصاویر آلبوم متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album differs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album image differs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%طرح های متفاوت در آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%different designs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل های متفاوت در آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم با اصلی متفاوت%' THEN 'photo_album_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم تک عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album=1%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album <2%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حداقل دو عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد عکس های آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد تصاویر آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کمتر از دو عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album count%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس همه جانبه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زوایای مختلف کالا%' THEN 'photo_album_count' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت تعداد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس چندتایی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس ریسه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد واحد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد قرار داده شده در عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%چند عددی فروخته می شود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد دقیق آن در انتهای عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%count mismatch%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%item count%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد اشیا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بیش از یک عدد از کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فقط یک عدد از محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد کالا در عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد کالای در عکس اصلی%' THEN 'photo_unit_count' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دست در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روی دست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%انگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روی مچ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدلینگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مانکن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%mannequin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand in photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%on hand%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand-held%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand held%' THEN 'photo_hand_model' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واترمارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن روی عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لوگو در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%watermark%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%text in image%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%no text%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون متن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%infographic%' THEN 'photo_text_watermark' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شیء اضافی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جسم خارجی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشیای اضافی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%استند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%به همراه جعبه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جعبه را از عکس اصلی حذف%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%المان های اضافه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%استیکر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%foreign object%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%extra object%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اجزای جانبی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قطعات جانبی%' THEN 'photo_extra_object' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه رنگی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه رنگی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه طرح دار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%colored background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%patterned background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه را به سفید%' THEN 'photo_background_color' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لکه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stains%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dirty background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه کثیف%' THEN 'photo_background' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%shadow%' THEN 'photo_shadow' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هاله%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دوربری نامنظم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دوربری انجام شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%jagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دندانه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لبه های برش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%halo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کادر باریک دور%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دارای حاشیه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حاشیه را حذف%' THEN 'photo_halo_edge' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بریده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از کادر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برش خورده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%cropped%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%out of frame%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کامل در قاب نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قاب عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%crop%' THEN 'photo_crop_frame' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%درصد قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وسط قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%چیدمان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%arrangement%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%layout%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کوچک در قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بزرگ در قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%occupancy%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%off center%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از مرکز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فضای سفید اطراف کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بزرگ تر و واضح تر دیده شود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%در مرکز تصویر نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مرکز قاب تصویر%' THEN 'photo_occupancy' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه نامناسب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمای تخت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سه ربع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%three-quarter%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flat top%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%angle wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمای بالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه مستقیم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سطح تصویر قرار نگرفته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه نمایش کالا%' THEN 'photo_angle_view' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نورپردازی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تغییر رنگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نور عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ واقعی کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%lighting%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%color changed%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تاریک بودن عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ و جزئیات دیداری کالا را تغییر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روشنایی عکس%' THEN 'photo_lighting_color' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بازتاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%انعکاس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reflection%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%glare%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برق زدگی%' THEN 'photo_reflection_glare' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کیفیت پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کیفیت عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وضوح پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس تار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر تار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%low quality%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%blur%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رزولوشن پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%low resolution%' THEN 'photo_quality' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فرمت عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حجم فایل عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image dimensions%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image format%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نسبت ابعاد عکس%' THEN 'photo_size_format' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%no photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس آپلود نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس کامل تازه%' THEN 'photo_missing' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مرحله عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%photo step%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت رد در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس هم قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت رد در مرحله عکس%' THEN 'photo_other' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل با عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل در عنوان اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان و مدل با%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل عنوان با تصاویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت مدل و عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل با تصاویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%title/model do not match%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model in title is wrong%' THEN 'title_model_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فرمت عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ساختار عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان دارای خطا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت + برند + مدل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان پیشنهادی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%suggested title%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اصلاح عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان کامل نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی کالا باید شامل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی کالا باید به صورت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نوع کالا + نام برند + مدل%' THEN 'title_format' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان انگلیسی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%english title%' THEN 'title_en' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کلمات تبلیغاتی در عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تکرار کلمه در عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%keyword stuffing%' THEN 'title_promotional' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فیلد مدل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model field%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل نباید%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کد مدل اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل غیر یکتا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل یکتا نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model code wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%به عنوان مدل نمی توان%' THEN 'model_code' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%description mismatch%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت توضیحات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ادعای درمانی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ادعای انرژی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%calming-energy%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات اشتباه%' THEN 'description_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عبارات تبلیغاتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن تبلیغاتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام فروشگاه در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گارانتی در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%promotional%' THEN 'description_promotional' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته بندی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گروه کالایی انتخاب شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت کالا به اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%category rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زیردسته اشتباه%' THEN 'category' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کشور مبدا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مبدا برند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%brand-origin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%origin previous%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%country-of-origin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%country of origin%' THEN 'brand_origin_country' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غیراصل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غیر اصل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اصالت کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نشان غیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لوگو یا نام برند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند معروف%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%authenticity%' THEN 'authenticity_non_original' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند ثبت نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام برند اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%brand wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند انتخاب شده با اطلاعات کالا مطابقت ندارد%' THEN 'brand' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فیلد اجباری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی ثبت نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصه خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%attribute missing%' THEN 'attributes_missing' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنس اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنس کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متریال اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%material wrong%' THEN 'material_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ کالا مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%color wrong%' THEN 'color_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نوع سنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام سنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هویت سنگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سنگ نامشخص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام سنگ ها فقط در تصویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فهرست دقیق نام%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stone identity%' THEN 'stone_identity' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مناسب برای اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنسیت اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%suitable for wrong%' THEN 'gender_suitable_for' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اندازه اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%size wrong%' THEN 'size_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز انگشتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز نامعلوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ring size%' THEN 'ring_size' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد بسته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد ابعاد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد قبلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dimension unit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%package dimension%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%15×15×15%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد پیش فرض%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مقدار وارد شده صحیح نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غلط های املایی یا نگارشی%' THEN 'package_dimensions' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وزن بسته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%package weight%' THEN 'package_weight' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%product dimension%' THEN 'product_dimensions' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بسته بندی فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون زنجیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%همراه زنجیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%sale unit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پک فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%pack of%' THEN 'sales_unit_pack' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت مرجع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reference price%' THEN 'price_reference' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بازه قیمت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از بازه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت فروش اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%price band%' THEN 'price_out_of_band' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موجودی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stock%' THEN 'stock' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تنوع اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تنوع ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ تنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز تنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%variant wrong%' THEN 'variant' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گارانتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ضمانت کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%warranty%' THEN 'warranty' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمان آماده سازی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمان ارسال%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هزینه ارسال اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%lead time%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%shipping time%' THEN 'shipping_lead_time' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ممنوعه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت مصوب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%prohibited%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%approved price%' THEN 'prohibited_approved_price' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به مجوز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مجوز لازم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدرک لازم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مجوز فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%license required%' THEN 'license_permit' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نقض قوانین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محتوای نامناسب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محتوای ممنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نماد اسلامی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%policy violation%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شئونات اسلامی%' THEN 'moderation_policy' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حذف ممیزی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حذف شده ممیزی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation_deleted%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation_removed%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation%' THEN 'moderation_deleted' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کالای تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محصول تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ثبت تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پرونده تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate product%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate_of%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تکراری%' THEN 'duplicate' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%main photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%main image%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'photo_main' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'photo_album' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%title%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'title' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%description%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مزایای کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%معایب کالا%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'description' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی ها%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%specs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%attributes%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی های انتخاب شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موارد انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مقدار انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موارد انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی های انتخاب شده در این بخش%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'attributes_specs' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وزن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%میلیمتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سانتیمتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dimensions%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%weight%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'dimensions_weight' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%photo%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%') THEN 'photo_other' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هنوز خوانده نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل خوانده نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خوانده نشد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%outcome=%%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=deletion_requested%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=pending_decision%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=resolved%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کالا تایید نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%→%' OR NEW."rejection_reason" LIKE '|%' THEN 'unknown' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لطفا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%باید%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%please%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%must %' THEN 'other' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_rejection_reason_update" AFTER UPDATE OF "rejection_reason" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "rejection_reason_enum" = CASE WHEN NEW."rejection_reason" IS NULL OR NEW."rejection_reason"='' THEN NULL WHEN NEW."rejection_reason" LIKE 'outcome=%' THEN 'unknown' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک تصویر اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک dkp%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%link dkp%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک نمونه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لینک برای عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%digikala.com/product/dkp-%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمونه کارشناس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%arrangement sample%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%sample linked%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reference image%' THEN 'photo_reference_link' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate image%' THEN 'photo_duplicate_image' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس کالای دیگر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%wrong product%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس مربوط به کالا نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر با کالا مطابقت ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%این عکس به کالا مرتبط نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس فرعی به کالای معرفی شده مربوط نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس با کالا مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image does not match%' THEN 'photo_wrong_product' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم با عکس اصلی متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصاویر آلبوم متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم متفاوت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album differs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album image differs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%طرح های متفاوت در آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%different designs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل های متفاوت در آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم با اصلی متفاوت%' THEN 'photo_album_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم تک عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album=1%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album <2%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حداقل دو عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد عکس های آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد تصاویر آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کمتر از دو عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album count%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس همه جانبه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زوایای مختلف کالا%' THEN 'photo_album_count' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت تعداد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس چندتایی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس ریسه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد واحد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد قرار داده شده در عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%چند عددی فروخته می شود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد دقیق آن در انتهای عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%count mismatch%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%item count%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد اشیا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بیش از یک عدد از کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فقط یک عدد از محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد کالا در عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تعداد کالای در عکس اصلی%' THEN 'photo_unit_count' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دست در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روی دست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%انگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روی مچ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدلینگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مانکن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%mannequin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand in photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%on hand%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand-held%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%hand held%' THEN 'photo_hand_model' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واترمارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن روی عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لوگو در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%watermark%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%text in image%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%no text%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون متن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%infographic%' THEN 'photo_text_watermark' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شیء اضافی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جسم خارجی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشیای اضافی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%استند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%به همراه جعبه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جعبه را از عکس اصلی حذف%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%المان های اضافه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%استیکر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%foreign object%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%extra object%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اجزای جانبی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قطعات جانبی%' THEN 'photo_extra_object' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه رنگی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه رنگی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه طرح دار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%colored background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%patterned background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه را به سفید%' THEN 'photo_background_color' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پس زمینه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لکه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stains%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dirty background%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمینه کثیف%' THEN 'photo_background' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%shadow%' THEN 'photo_shadow' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هاله%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دوربری نامنظم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دوربری انجام شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%jagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دندانه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لبه های برش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%halo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کادر باریک دور%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دارای حاشیه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حاشیه را حذف%' THEN 'photo_halo_edge' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بریده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از کادر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برش خورده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%cropped%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%out of frame%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کامل در قاب نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قاب عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%crop%' THEN 'photo_crop_frame' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%درصد قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وسط قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%چیدمان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%arrangement%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%layout%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کوچک در قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بزرگ در قاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%occupancy%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%off center%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از مرکز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فضای سفید اطراف کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بزرگ تر و واضح تر دیده شود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%در مرکز تصویر نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مرکز قاب تصویر%' THEN 'photo_occupancy' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه نامناسب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمای تخت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سه ربع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%three-quarter%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flat top%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%angle wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نمای بالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه مستقیم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سطح تصویر قرار نگرفته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زاویه نمایش کالا%' THEN 'photo_angle_view' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نورپردازی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تغییر رنگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نور عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ واقعی کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%lighting%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%color changed%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تاریک بودن عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ و جزئیات دیداری کالا را تغییر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%روشنایی عکس%' THEN 'photo_lighting_color' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بازتاب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%انعکاس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reflection%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%glare%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برق زدگی%' THEN 'photo_reflection_glare' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کیفیت پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کیفیت عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وضوح پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس تار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر تار%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%low quality%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%blur%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رزولوشن پایین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%low resolution%' THEN 'photo_quality' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فرمت عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حجم فایل عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image dimensions%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%image format%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نسبت ابعاد عکس%' THEN 'photo_size_format' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تصویر ندارد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%no photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس آپلود نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس کامل تازه%' THEN 'photo_missing' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مرحله عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%photo step%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت رد در عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس هم قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت رد در مرحله عکس%' THEN 'photo_other' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل با عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل در عنوان اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان و مدل با%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل عنوان با تصاویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت مدل و عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل با تصاویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%title/model do not match%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model in title is wrong%' THEN 'title_model_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فرمت عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ساختار عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان دارای خطا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت + برند + مدل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان پیشنهادی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%suggested title%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اصلاح عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان کامل نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی کالا باید شامل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان فارسی کالا باید به صورت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نوع کالا + نام برند + مدل%' THEN 'title_format' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان انگلیسی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%english title%' THEN 'title_en' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کلمات تبلیغاتی در عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تکرار کلمه در عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%keyword stuffing%' THEN 'title_promotional' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فیلد مدل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model field%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل نباید%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کد مدل اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل غیر یکتا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدل یکتا نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%model code wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%به عنوان مدل نمی توان%' THEN 'model_code' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح با عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%description mismatch%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت توضیحات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ادعای درمانی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ادعای انرژی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%calming-energy%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات اشتباه%' THEN 'description_mismatch' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عبارات تبلیغاتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متن تبلیغاتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام فروشگاه در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گارانتی در شرح%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%promotional%' THEN 'description_promotional' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته بندی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گروه کالایی انتخاب شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ماهیت کالا به اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دسته اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%category rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زیردسته اشتباه%' THEN 'category' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کشور مبدا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مبدا برند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%brand-origin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%origin previous%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%country-of-origin%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%country of origin%' THEN 'brand_origin_country' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غیراصل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غیر اصل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اصالت کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نشان غیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لوگو یا نام برند%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند معروف%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%authenticity%' THEN 'authenticity_non_original' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند ثبت نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام برند اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%brand wrong%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برند انتخاب شده با اطلاعات کالا مطابقت ندارد%' THEN 'brand' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فیلد اجباری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی ثبت نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصه خالی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%attribute missing%' THEN 'attributes_missing' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنس اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنس کالا اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%متریال اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%material wrong%' THEN 'material_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ کالا مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%color wrong%' THEN 'color_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نوع سنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام سنگ اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هویت سنگ%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سنگ نامشخص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نام سنگ ها فقط در تصویر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%فهرست دقیق نام%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stone identity%' THEN 'stone_identity' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مناسب برای اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%جنسیت اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%suitable for wrong%' THEN 'gender_suitable_for' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اندازه اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%size wrong%' THEN 'size_wrong' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز انگشتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز نامعلوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ring size%' THEN 'ring_size' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد بسته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد ابعاد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد قبلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dimension unit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%package dimension%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%15×15×15%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد پیش فرض%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مقدار وارد شده صحیح نیست%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%غلط های املایی یا نگارشی%' THEN 'package_dimensions' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وزن بسته%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%package weight%' THEN 'package_weight' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%product dimension%' THEN 'product_dimensions' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%واحد فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بسته بندی فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بدون زنجیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%همراه زنجیر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%sale unit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پک فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%pack of%' THEN 'sales_unit_pack' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت مرجع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%reference price%' THEN 'price_reference' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%بازه قیمت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خارج از بازه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت فروش اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%price band%' THEN 'price_out_of_band' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موجودی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%stock%' THEN 'stock' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تنوع اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تنوع ناقص%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رنگ تنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سایز تنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%variant wrong%' THEN 'variant' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%گارانتی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ضمانت کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%warranty%' THEN 'warranty' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمان آماده سازی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%زمان ارسال%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هزینه ارسال اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%lead time%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%shipping time%' THEN 'shipping_lead_time' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ممنوعه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قیمت مصوب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%prohibited%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%approved price%' THEN 'prohibited_approved_price' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به مجوز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مجوز لازم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مدرک لازم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مجوز فروش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%license required%' THEN 'license_permit' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نقض قوانین%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محتوای نامناسب%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محتوای ممنوع%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نماد اسلامی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%policy violation%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شئونات اسلامی%' THEN 'moderation_policy' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حذف ممیزی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%حذف شده ممیزی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation_deleted%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation_removed%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%moderation%' THEN 'moderation_deleted' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کالای تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%محصول تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ثبت تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پرونده تکراری%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate product%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%duplicate_of%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%تکراری%' THEN 'duplicate' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس اصلی%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%main photo%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%main image%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'photo_main' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%آلبوم%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%album%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'photo_album' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عنوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%title%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'title' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%توضیحات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%شرح محصول%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%description%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مزایای کالا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%معایب کالا%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'description' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشخصات%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی ها%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%specs%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%attributes%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی های انتخاب شده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موارد انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مقدار انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%موارد انتخاب شده در این بخش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ویژگی های انتخاب شده در این بخش%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'attributes_specs' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ابعاد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%وزن%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%میلیمتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%سانتیمتر%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%dimensions%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%weight%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%') THEN 'dimensions_weight' WHEN (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%عکس%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%photo%') AND (replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%') THEN 'photo_other' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%هنوز خوانده نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل خوانده نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%خوانده نشد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%outcome=%%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=deletion_requested%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=pending_decision%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%status=resolved%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%کالا تایید نشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%→%' OR NEW."rejection_reason" LIKE '|%' THEN 'unknown' WHEN replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '% رد %' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%رد شد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ردشده%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ایراد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مشکل%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علامت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%قرمز%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%نیاز به ویرایش%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%برگشت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مسدود%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%پارک%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%flagged%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%gated%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%rejected%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs_edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs-edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%needs edit%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%panel:%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%دلیل رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%علت رد%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%مغایرت%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%ناهمخوان%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%اشتباه%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%لطفا%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%باید%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%please%' OR replace(replace(replace(NEW."rejection_reason",'‌',' '),'ي','ی'),'ك','ک') LIKE '%must %' THEN 'other' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_site_status_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "site_status_enum" = CASE WHEN NEW."site_status" IS NULL THEN NULL WHEN NEW."site_status" IN ('marketable','unmarketable') THEN NEW."site_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_site_status_update" AFTER UPDATE OF "site_status" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "site_status_enum" = CASE WHEN NEW."site_status" IS NULL THEN NULL WHEN NEW."site_status" IN ('marketable','unmarketable') THEN NEW."site_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_source_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_source_update" AFTER UPDATE OF "source" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_tags_json_insert" AFTER INSERT ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "tags_json_enum" = CASE WHEN NEW."tags_json" IS NULL THEN NULL WHEN NEW."tags_json"='[]' THEN 'none' WHEN NEW."tags_json" LIKE '%high_selling%' AND NEW."tags_json" LIKE '%low_stock%' THEN 'high_selling_low_stock' WHEN NEW."tags_json" LIKE '%high_selling%' THEN 'high_selling' WHEN NEW."tags_json" LIKE '%low_stock%' THEN 'low_stock' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_products_tags_json_update" AFTER UPDATE OF "tags_json" ON "dk_products"
                  BEGIN UPDATE "dk_products" SET "tags_json_enum" = CASE WHEN NEW."tags_json" IS NULL THEN NULL WHEN NEW."tags_json"='[]' THEN 'none' WHEN NEW."tags_json" LIKE '%high_selling%' AND NEW."tags_json" LIKE '%low_stock%' THEN 'high_selling_low_stock' WHEN NEW."tags_json" LIKE '%high_selling%' THEN 'high_selling' WHEN NEW."tags_json" LIKE '%low_stock%' THEN 'low_stock' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_returns_reason_insert" AFTER INSERT ON "dk_returns"
                  BEGIN UPDATE "dk_returns" SET "reason_enum" = CASE WHEN NEW."reason" IS NULL THEN NULL WHEN NEW."reason" LIKE '%{}%' THEN 'unspecified' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_returns_reason_update" AFTER UPDATE OF "reason" ON "dk_returns"
                  BEGIN UPDATE "dk_returns" SET "reason_enum" = CASE WHEN NEW."reason" IS NULL THEN NULL WHEN NEW."reason" LIKE '%{}%' THEN 'unspecified' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_returns_source_insert" AFTER INSERT ON "dk_returns"
                  BEGIN UPDATE "dk_returns" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_returns_source_update" AFTER UPDATE OF "source" ON "dk_returns"
                  BEGIN UPDATE "dk_returns" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipment_items_source_insert" AFTER INSERT ON "dk_shipment_items"
                  BEGIN UPDATE "dk_shipment_items" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipment_items_source_update" AFTER UPDATE OF "source" ON "dk_shipment_items"
                  BEGIN UPDATE "dk_shipment_items" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_delivery_type_insert" AFTER INSERT ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "delivery_type_enum" = CASE WHEN NEW."delivery_type" IS NULL THEN NULL WHEN NEW."delivery_type"='digikala' THEN 'digikala' WHEN NEW."delivery_type"='تحویل به انبار سیار' THEN 'mobile_warehouse' WHEN NEW."delivery_type"='توسط فروشنده' THEN 'seller' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_delivery_type_update" AFTER UPDATE OF "delivery_type" ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "delivery_type_enum" = CASE WHEN NEW."delivery_type" IS NULL THEN NULL WHEN NEW."delivery_type"='digikala' THEN 'digikala' WHEN NEW."delivery_type"='تحویل به انبار سیار' THEN 'mobile_warehouse' WHEN NEW."delivery_type"='توسط فروشنده' THEN 'seller' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_source_insert" AFTER INSERT ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_source_update" AFTER UPDATE OF "source" ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_status_title_insert" AFTER INSERT ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_status_title_update" AFTER UPDATE OF "status_title" ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "status_title_enum" = CASE WHEN NEW."status_title" IS NULL THEN NULL WHEN NEW."status_title"='لغوشده' THEN 'canceled' WHEN NEW."status_title"='فروخته‌شده' THEN 'processed' WHEN NEW."status_title"='مرجوعی' THEN 'returned' WHEN NEW."status_title"='حذف شده' THEN 'deleted' WHEN NEW."status_title"='دریافت شده' THEN 'received' WHEN NEW."status_title"='اماده ارسال/تحویل' THEN 'ready_to_ship' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_warehouse_title_insert" AFTER INSERT ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "warehouse_title_enum" = CASE WHEN NEW."warehouse_title" IS NULL THEN NULL WHEN NEW."warehouse_title"='اسلام شهر' THEN 'eslamshahr' WHEN NEW."warehouse_title"='انبار دانش' THEN 'danesh_warehouse' WHEN NEW."warehouse_title"='' THEN 'unspecified' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_shipments_warehouse_title_update" AFTER UPDATE OF "warehouse_title" ON "dk_shipments"
                  BEGIN UPDATE "dk_shipments" SET "warehouse_title_enum" = CASE WHEN NEW."warehouse_title" IS NULL THEN NULL WHEN NEW."warehouse_title"='اسلام شهر' THEN 'eslamshahr' WHEN NEW."warehouse_title"='انبار دانش' THEN 'danesh_warehouse' WHEN NEW."warehouse_title"='' THEN 'unspecified' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_new_status_insert" AFTER INSERT ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "new_status_enum" = CASE WHEN NEW."new_status" IS NULL THEN NULL WHEN NEW."new_status" IN ('approved','deleted','duplicate','edit_after_approved','in_review','in_review_after_approved','needs_edit','needs_reedit','removed','waiting_for_confirm') THEN NEW."new_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_new_status_update" AFTER UPDATE OF "new_status" ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "new_status_enum" = CASE WHEN NEW."new_status" IS NULL THEN NULL WHEN NEW."new_status" IN ('approved','deleted','duplicate','edit_after_approved','in_review','in_review_after_approved','needs_edit','needs_reedit','removed','waiting_for_confirm') THEN NEW."new_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_old_status_insert" AFTER INSERT ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "old_status_enum" = CASE WHEN NEW."old_status" IS NULL THEN NULL WHEN NEW."old_status" IN ('approved','deleted','duplicate','edit_after_approved','in_review','in_review_after_approved','needs_edit','needs_reedit','removed','waiting_for_confirm') THEN NEW."old_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_old_status_update" AFTER UPDATE OF "old_status" ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "old_status_enum" = CASE WHEN NEW."old_status" IS NULL THEN NULL WHEN NEW."old_status" IN ('approved','deleted','duplicate','edit_after_approved','in_review','in_review_after_approved','needs_edit','needs_reedit','removed','waiting_for_confirm') THEN NEW."old_status" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_source_insert" AFTER INSERT ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_status_history_source_update" AFTER UPDATE OF "source" ON "dk_status_history"
                  BEGIN UPDATE "dk_status_history" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_category_insert" AFTER INSERT ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "category_enum" = CASE WHEN NEW."category" IS NULL THEN NULL WHEN NEW."category" LIKE '%قیمت مرجع%' THEN 'reference_price' WHEN NEW."category" LIKE '%اصلاح مشخصات%' THEN 'spec_correction' WHEN NEW."category" LIKE '%درج و ویرایش کالا%' THEN 'product_edit' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_category_update" AFTER UPDATE OF "category" ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "category_enum" = CASE WHEN NEW."category" IS NULL THEN NULL WHEN NEW."category" LIKE '%قیمت مرجع%' THEN 'reference_price' WHEN NEW."category" LIKE '%اصلاح مشخصات%' THEN 'spec_correction' WHEN NEW."category" LIKE '%درج و ویرایش کالا%' THEN 'product_edit' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_source_insert" AFTER INSERT ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_source_update" AFTER UPDATE OF "source" ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_status_insert" AFTER INSERT ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "status_enum" = CASE WHEN NEW."status" IS NULL THEN NULL WHEN NEW."status"='جدید' THEN 'new' WHEN NEW."status"='در حال بررسی' THEN 'in_review' WHEN NEW."status"='بسته شده' THEN 'closed' WHEN NEW."status"='حل شده' THEN 'closed' WHEN NEW."status"='پاسخ داده شده' THEN 'answered' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_tickets_status_update" AFTER UPDATE OF "status" ON "dk_tickets"
                  BEGIN UPDATE "dk_tickets" SET "status_enum" = CASE WHEN NEW."status" IS NULL THEN NULL WHEN NEW."status"='جدید' THEN 'new' WHEN NEW."status"='در حال بررسی' THEN 'in_review' WHEN NEW."status"='بسته شده' THEN 'closed' WHEN NEW."status"='حل شده' THEN 'closed' WHEN NEW."status"='پاسخ داده شده' THEN 'answered' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_deleted_by_insert" AFTER INSERT ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_deleted_by_update" AFTER UPDATE OF "deleted_by" ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_deleted_reason_insert" AFTER INSERT ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_deleted_reason_update" AFTER UPDATE OF "deleted_reason" ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_source_insert" AFTER INSERT ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_source_update" AFTER UPDATE OF "source" ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_suppression_reason_insert" AFTER INSERT ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "suppression_reason_enum" = CASE WHEN NEW."suppression_reason" IS NULL THEN NULL WHEN NEW."suppression_reason" LIKE '%price%' THEN 'price' WHEN NEW."suppression_reason" LIKE '%stock%' THEN 'stock' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_dk_variants_suppression_reason_update" AFTER UPDATE OF "suppression_reason" ON "dk_variants"
                  BEGIN UPDATE "dk_variants" SET "suppression_reason_enum" = CASE WHEN NEW."suppression_reason" IS NULL THEN NULL WHEN NEW."suppression_reason" LIKE '%price%' THEN 'price' WHEN NEW."suppression_reason" LIKE '%stock%' THEN 'stock' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_duplicate_cases_decision_insert" AFTER INSERT ON "duplicate_cases"
                  BEGIN UPDATE "duplicate_cases" SET "decision_enum" = CASE WHEN NEW."decision" IS NULL THEN NULL WHEN NEW."decision"='keeper=None loser=None' THEN 'undecided' WHEN NEW."decision" LIKE '%keeper-swap%' OR NEW."decision" LIKE '%keeper swap%' THEN 'keeper_swap' WHEN NEW."decision" LIKE 'keeper=%' THEN 'keeper_loser_named' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_duplicate_cases_decision_update" AFTER UPDATE OF "decision" ON "duplicate_cases"
                  BEGIN UPDATE "duplicate_cases" SET "decision_enum" = CASE WHEN NEW."decision" IS NULL THEN NULL WHEN NEW."decision"='keeper=None loser=None' THEN 'undecided' WHEN NEW."decision" LIKE '%keeper-swap%' OR NEW."decision" LIKE '%keeper swap%' THEN 'keeper_swap' WHEN NEW."decision" LIKE 'keeper=%' THEN 'keeper_loser_named' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_duplicate_cases_recorded_by_insert" AFTER INSERT ON "duplicate_cases"
                  BEGIN UPDATE "duplicate_cases" SET "recorded_by_enum" = CASE WHEN NEW."recorded_by" IS NULL THEN NULL WHEN NEW."recorded_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."recorded_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."recorded_by" LIKE 'bale%' THEN 'bale' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_duplicate_cases_recorded_by_update" AFTER UPDATE OF "recorded_by" ON "duplicate_cases"
                  BEGIN UPDATE "duplicate_cases" SET "recorded_by_enum" = CASE WHEN NEW."recorded_by" IS NULL THEN NULL WHEN NEW."recorded_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."recorded_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."recorded_by" LIKE 'bale%' THEN 'bale' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_manual_matches_matched_by_insert" AFTER INSERT ON "manual_matches"
                  BEGIN UPDATE "manual_matches" SET "matched_by_enum" = CASE WHEN NEW."matched_by" IS NULL THEN NULL WHEN NEW."matched_by" LIKE 'bale%' THEN 'bale' WHEN NEW."matched_by" LIKE 'telegram%' THEN 'telegram' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_manual_matches_matched_by_update" AFTER UPDATE OF "matched_by" ON "manual_matches"
                  BEGIN UPDATE "manual_matches" SET "matched_by_enum" = CASE WHEN NEW."matched_by" IS NULL THEN NULL WHEN NEW."matched_by" LIKE 'bale%' THEN 'bale' WHEN NEW."matched_by" LIKE 'telegram%' THEN 'telegram' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_match_candidates_reason_insert" AFTER INSERT ON "match_candidates"
                  BEGIN UPDATE "match_candidates" SET "reason_enum" = CASE WHEN NEW."reason" IS NULL THEN NULL WHEN NEW."reason" LIKE 'pid_held_by_other_identity%' THEN 'pid_held_by_other_identity' WHEN NEW."reason" LIKE 'equally_strong_candidates%' THEN 'equally_strong_candidates' WHEN NEW."reason" LIKE 'duplicate_claimant_deletion_requested%' THEN 'duplicate_claimant_deletion_requested' WHEN NEW."reason" LIKE 'duplicate_claimant_pending_decision%' THEN 'duplicate_claimant_pending_decision' WHEN NEW."reason" LIKE 'deleted_or_duplicate_status%' THEN 'deleted_or_duplicate_status' WHEN NEW."reason" LIKE 'strong_but_not_certain%' THEN 'strong_but_not_certain' WHEN NEW."reason" LIKE 'weak_generic_title%' THEN 'weak_generic_title' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_match_candidates_reason_update" AFTER UPDATE OF "reason" ON "match_candidates"
                  BEGIN UPDATE "match_candidates" SET "reason_enum" = CASE WHEN NEW."reason" IS NULL THEN NULL WHEN NEW."reason" LIKE 'pid_held_by_other_identity%' THEN 'pid_held_by_other_identity' WHEN NEW."reason" LIKE 'equally_strong_candidates%' THEN 'equally_strong_candidates' WHEN NEW."reason" LIKE 'duplicate_claimant_deletion_requested%' THEN 'duplicate_claimant_deletion_requested' WHEN NEW."reason" LIKE 'duplicate_claimant_pending_decision%' THEN 'duplicate_claimant_pending_decision' WHEN NEW."reason" LIKE 'deleted_or_duplicate_status%' THEN 'deleted_or_duplicate_status' WHEN NEW."reason" LIKE 'strong_but_not_certain%' THEN 'strong_but_not_certain' WHEN NEW."reason" LIKE 'weak_generic_title%' THEN 'weak_generic_title' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_deleted_by_insert" AFTER INSERT ON "matches"
                  BEGIN UPDATE "matches" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_deleted_by_update" AFTER UPDATE OF "deleted_by" ON "matches"
                  BEGIN UPDATE "matches" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_deleted_reason_insert" AFTER INSERT ON "matches"
                  BEGIN UPDATE "matches" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_deleted_reason_update" AFTER UPDATE OF "deleted_reason" ON "matches"
                  BEGIN UPDATE "matches" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_match_method_insert" AFTER INSERT ON "matches"
                  BEGIN UPDATE "matches" SET "match_method_enum" = CASE WHEN NEW."match_method" IS NULL THEN NULL WHEN NEW."match_method" LIKE 'registration_batch%' THEN 'registration_batch' WHEN NEW."match_method" LIKE 'matching-round%' THEN 'matching_round' WHEN NEW."match_method" IN ('recorded','title_exact','title_near','source_evidence','seller_rule_match_before_deletion','photo_title','title_strong','recorded_claim_or_price_title','manual_bot_link','photo_exact','model_code','title_series','title_fuzzy','photo_title_unique','title_numeric_exact','title_core','title_unique','legacy_registration_report','title_tokens','title_exact_elimination','seller_decision_duplicate_keeper','seller_approved_keeper_swap','price_title_keeper','photo_exact_title','photo_exact_live','model_code_numeric','duplicate_keeper_after_holder_deleted','description_stones','new_registration') THEN NEW."match_method" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_match_method_update" AFTER UPDATE OF "match_method" ON "matches"
                  BEGIN UPDATE "matches" SET "match_method_enum" = CASE WHEN NEW."match_method" IS NULL THEN NULL WHEN NEW."match_method" LIKE 'registration_batch%' THEN 'registration_batch' WHEN NEW."match_method" LIKE 'matching-round%' THEN 'matching_round' WHEN NEW."match_method" IN ('recorded','title_exact','title_near','source_evidence','seller_rule_match_before_deletion','photo_title','title_strong','recorded_claim_or_price_title','manual_bot_link','photo_exact','model_code','title_series','title_fuzzy','photo_title_unique','title_numeric_exact','title_core','title_unique','legacy_registration_report','title_tokens','title_exact_elimination','seller_decision_duplicate_keeper','seller_approved_keeper_swap','price_title_keeper','photo_exact_title','photo_exact_live','model_code_numeric','duplicate_keeper_after_holder_deleted','description_stones','new_registration') THEN NEW."match_method" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_matched_by_insert" AFTER INSERT ON "matches"
                  BEGIN UPDATE "matches" SET "matched_by_enum" = CASE WHEN NEW."matched_by" IS NULL THEN NULL WHEN NEW."matched_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."matched_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."matched_by" LIKE 'pickle-hossein40%' THEN 'pickle-hossein40' WHEN NEW."matched_by" LIKE 'bale%' THEN 'bale' WHEN NEW."matched_by" LIKE 'telegram%' THEN 'telegram' WHEN NEW."matched_by" LIKE 'seller%' THEN 'seller' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_matches_matched_by_update" AFTER UPDATE OF "matched_by" ON "matches"
                  BEGIN UPDATE "matches" SET "matched_by_enum" = CASE WHEN NEW."matched_by" IS NULL THEN NULL WHEN NEW."matched_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."matched_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."matched_by" LIKE 'pickle-hossein40%' THEN 'pickle-hossein40' WHEN NEW."matched_by" LIKE 'bale%' THEN 'bale' WHEN NEW."matched_by" LIKE 'telegram%' THEN 'telegram' WHEN NEW."matched_by" LIKE 'seller%' THEN 'seller' ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_monitoring_events_outcome_insert" AFTER INSERT ON "monitoring_events"
                  BEGIN UPDATE "monitoring_events" SET "outcome_enum" = CASE WHEN NEW."outcome" IS NULL THEN NULL WHEN NEW."outcome" LIKE '% findings' THEN 'findings' WHEN NEW."outcome" LIKE 'http_%' THEN 'http_error' WHEN NEW."outcome" IN ('ok','incomplete','complete','canceled','processed','sent','received','deleted','supplied','auto_delivered','returned') THEN NEW."outcome" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_monitoring_events_outcome_update" AFTER UPDATE OF "outcome" ON "monitoring_events"
                  BEGIN UPDATE "monitoring_events" SET "outcome_enum" = CASE WHEN NEW."outcome" IS NULL THEN NULL WHEN NEW."outcome" LIKE '% findings' THEN 'findings' WHEN NEW."outcome" LIKE 'http_%' THEN 'http_error' WHEN NEW."outcome" IN ('ok','incomplete','complete','canceled','processed','sent','received','deleted','supplied','auto_delivered','returned') THEN NEW."outcome" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcome_feedback_scorer_version_insert" AFTER INSERT ON "photo_outcome_feedback"
                  BEGIN UPDATE "photo_outcome_feedback" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcome_feedback_scorer_version_update" AFTER UPDATE OF "scorer_version" ON "photo_outcome_feedback"
                  BEGIN UPDATE "photo_outcome_feedback" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_reason_codes_insert" AFTER INSERT ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "reason_codes_enum" = CASE WHEN NEW."reason_codes" IS NULL OR NEW."reason_codes"='[]' THEN 'none' WHEN NEW."reason_codes" LIKE '%moderation_removed%' THEN 'moderation_removed' WHEN NEW."reason_codes" LIKE '%"photo"%' THEN 'photo' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_reason_codes_update" AFTER UPDATE OF "reason_codes" ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "reason_codes_enum" = CASE WHEN NEW."reason_codes" IS NULL OR NEW."reason_codes"='[]' THEN 'none' WHEN NEW."reason_codes" LIKE '%moderation_removed%' THEN 'moderation_removed' WHEN NEW."reason_codes" LIKE '%"photo"%' THEN 'photo' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_scorer_version_insert" AFTER INSERT ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_scorer_version_update" AFTER UPDATE OF "scorer_version" ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_source_insert" AFTER INSERT ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas','batch368_submission') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_outcomes_source_update" AFTER UPDATE OF "source" ON "photo_outcomes"
                  BEGIN UPDATE "photo_outcomes" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas','batch368_submission') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_scoring_config_scorer_version_insert" AFTER INSERT ON "photo_scoring_config"
                  BEGIN UPDATE "photo_scoring_config" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_photo_scoring_config_scorer_version_update" AFTER UPDATE OF "scorer_version" ON "photo_scoring_config"
                  BEGIN UPDATE "photo_scoring_config" SET "scorer_version_enum" = CASE WHEN NEW."scorer_version" IS NULL THEN NULL WHEN NEW."scorer_version" IN ('photo-score-v1') THEN NEW."scorer_version" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_blocked_reason_insert" AFTER INSERT ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "blocked_reason_enum" = CASE WHEN NEW."blocked_reason" IS NULL THEN NULL WHEN NEW."blocked_reason" LIKE '%read-back%' THEN 'readback_mismatch' WHEN NEW."blocked_reason" LIKE '%reference%' THEN 'reference_price' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_blocked_reason_update" AFTER UPDATE OF "blocked_reason" ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "blocked_reason_enum" = CASE WHEN NEW."blocked_reason" IS NULL THEN NULL WHEN NEW."blocked_reason" LIKE '%read-back%' THEN 'readback_mismatch' WHEN NEW."blocked_reason" LIKE '%reference%' THEN 'reference_price' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_deleted_by_insert" AFTER INSERT ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_deleted_by_update" AFTER UPDATE OF "deleted_by" ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "deleted_by_enum" = CASE WHEN NEW."deleted_by" IS NULL THEN NULL WHEN NEW."deleted_by" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."deleted_by" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."deleted_by" IN ('seller','system','bot') THEN NEW."deleted_by" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_deleted_reason_insert" AFTER INSERT ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_pricing_ramp_deleted_reason_update" AFTER UPDATE OF "deleted_reason" ON "pricing_ramp"
                  BEGIN UPDATE "pricing_ramp" SET "deleted_reason_enum" = CASE WHEN NEW."deleted_reason" IS NULL THEN NULL WHEN NEW."deleted_reason" LIKE '%not in javaheri_masih list scan%' THEN 'not_in_list_scan' WHEN NEW."deleted_reason" LIKE '%duplicate%' THEN 'duplicate' WHEN NEW."deleted_reason" LIKE '%variant no longer present%' THEN 'variant_gone' WHEN NEW."deleted_reason" LIKE '%keeper swap%' THEN 'duplicate_loser_keeper_swap' WHEN NEW."deleted_reason" LIKE '%moderation%' THEN 'moderation_deleted' ELSE 'other' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_rejection_reasons_source_insert" AFTER INSERT ON "rejection_reasons"
                  BEGIN UPDATE "rejection_reasons" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_rejection_reasons_source_update" AFTER UPDATE OF "source" ON "rejection_reasons"
                  BEGIN UPDATE "rejection_reasons" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_source_raw_entity_insert" AFTER INSERT ON "source_raw"
                  BEGIN UPDATE "source_raw" SET "entity_enum" = CASE WHEN NEW."entity" IS NULL THEN NULL WHEN NEW."entity" IN ('product_card','product','variant','product_public','product_detail','order_item','order_history','package','question','shop','performance','settlement','duplicate_inventory') THEN NEW."entity" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_source_raw_entity_update" AFTER UPDATE OF "entity" ON "source_raw"
                  BEGIN UPDATE "source_raw" SET "entity_enum" = CASE WHEN NEW."entity" IS NULL THEN NULL WHEN NEW."entity" IN ('product_card','product','variant','product_public','product_detail','order_item','order_history','package','question','shop','performance','settlement','duplicate_inventory') THEN NEW."entity" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_source_raw_source_insert" AFTER INSERT ON "source_raw"
                  BEGIN UPDATE "source_raw" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;
CREATE TRIGGER "enum_sync_source_raw_source_update" AFTER UPDATE OF "source" ON "source_raw"
                  BEGIN UPDATE "source_raw" SET "source_enum" = CASE WHEN NEW."source" IS NULL THEN NULL WHEN NEW."source" LIKE 'legacy-report:%' THEN 'legacy_report' WHEN NEW."source" LIKE 'muse-main%' THEN 'muse-main' WHEN NEW."source" LIKE 'muse-thomas%' THEN 'muse-thomas' WHEN NEW."source" IN ('seller-api','bot-catalog','digikala-seller-api','bot-panel-scan','seller_api','bot','canonical_status','batch276_submission','legacy-drafts','panel-tooltip-2026-12-22','digikala-history','digikala-packages','fifo-allocation','pricing-ramp-5pct','pricing-ramp-5pct-readback','digikala-public-api','basalam','basalam-list','digikala-seller-api','batch276','batch276-feedback','manual','auto','repo','muse-main','muse-thomas') THEN NEW."source" ELSE 'unknown' END WHERE rowid=NEW.rowid; END;

-- v9 (2026-12-22) Basalam-only analytics for Milad (bot v1.25.0)
CREATE TABLE IF NOT EXISTS basalam_daily_snapshots(
  pid INTEGER NOT NULL,
  snapshot_date TEXT NOT NULL,
  price_toman INTEGER,
  original_price_toman INTEGER,
  stock INTEGER,
  sales_count INTEGER,
  discount_pct REAL,
  discount_ends TEXT,
  status TEXT NOT NULL DEFAULT 'live'
    CHECK(status IN ('live','deleted')),
  captured_at TEXT NOT NULL,
  PRIMARY KEY(pid, snapshot_date));
CREATE INDEX IF NOT EXISTS idx_basalam_snap_date
  ON basalam_daily_snapshots(snapshot_date, pid);
CREATE TABLE IF NOT EXISTS basalam_product_tracking(
  pid INTEGER PRIMARY KEY,
  first_seen_at TEXT NOT NULL,
  first_seen_source TEXT NOT NULL
    CHECK(first_seen_source IN
      ('price_history','baseline_2026_12_20','snapshot')),
  last_seen_at TEXT,
  last_price_toman INTEGER,
  last_price_change_at TEXT,
  price_baseline_at TEXT NOT NULL DEFAULT '2026-12-20',
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE TABLE IF NOT EXISTS basalam_alerts(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL,
  alert_type TEXT NOT NULL
    CHECK(alert_type IN ('price_jump','stock_cover',
                         'discount_ending','removed_with_sales')),
  status TEXT NOT NULL DEFAULT 'new'
    CHECK(status IN ('new','seen','resolved')),
  priority_score REAL NOT NULL DEFAULT 0,
  reason_fa TEXT NOT NULL,
  evidence_json TEXT,
  first_detected_at TEXT NOT NULL,
  last_detected_at TEXT NOT NULL,
  acked_at TEXT, acked_by TEXT, snooze_until TEXT,
  resolved_at TEXT, sent_bundle_date TEXT,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_basalam_alerts_status
  ON basalam_alerts(status, priority_score DESC, id);
CREATE INDEX IF NOT EXISTS idx_basalam_alerts_pid_type
  ON basalam_alerts(pid, alert_type, status);
CREATE TABLE IF NOT EXISTS basalam_alert_bundles(
  bundle_date TEXT PRIMARY KEY,
  sent_at TEXT NOT NULL,
  item_count INTEGER NOT NULL DEFAULT 0,
  overflow_count INTEGER NOT NULL DEFAULT 0);

-- Legacy registration experience backfill (seller 2026-12-23):
-- dk_registration_coverage + dk_registration_experience,
-- see digikala/backfill_legacy_experience.py.
CREATE TABLE IF NOT EXISTS dk_registration_coverage(
  dkp TEXT PRIMARY KEY,
  pid INTEGER,
  photo_id INTEGER, score REAL, scorer_version TEXT, threshold REAL,
  score_status TEXT NOT NULL CHECK(score_status IN
    ('scored','unscored_no_match','unscored_no_basalam_photo')),
  panel_status TEXT,
  outcome_rows INTEGER NOT NULL DEFAULT 0,
  experience_rows INTEGER NOT NULL DEFAULT 0,
  source TEXT NOT NULL, updated_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_reg_coverage_status
  ON dk_registration_coverage(score_status);
CREATE TABLE IF NOT EXISTS dk_registration_experience(
  id INTEGER PRIMARY KEY,
  dkp TEXT NOT NULL, pid INTEGER,
  event_type TEXT NOT NULL CHECK(event_type IN
    ('submitted','correction_submitted','approved','photo_rejected',
     'non_photo_rejected','rejected_unknown','in_review',
     'photo_parked','parked','blocked','duplicate',
     'deletion_requested','deleted','score_recorded')),
  reason_text TEXT, reason_codes TEXT,
  photo_id INTEGER, score REAL, scorer_version TEXT, threshold REAL,
  event_at TEXT, source TEXT NOT NULL, source_date TEXT,
  confidence TEXT NOT NULL CHECK(confidence IN
    ('high','medium','low')),
  dedupe_key TEXT NOT NULL UNIQUE,
  captured_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT);
CREATE INDEX IF NOT EXISTS idx_dk_reg_exp_dkp
  ON dk_registration_experience(dkp, event_type);
CREATE INDEX IF NOT EXISTS idx_dk_reg_exp_event
  ON dk_registration_experience(event_type, event_at);
CREATE VIEW IF NOT EXISTS v_dk_registration_coverage AS
  SELECT c.*, dk.title_fa
  FROM dk_registration_coverage c
  JOIN dk_products dk ON dk.dkp = c.dkp
  WHERE c.deleted_at IS NULL AND dk.deleted_at IS NULL;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_experience_event_type_insert" BEFORE INSERT ON "dk_registration_experience" WHEN NEW."event_type" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_event' AND value=NEW."event_type" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_experience.event_type domain registration_event (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_experience_event_type_update" BEFORE UPDATE OF "event_type" ON "dk_registration_experience" WHEN NEW."event_type" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_event' AND value=NEW."event_type" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_experience.event_type domain registration_event (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_experience_confidence_insert" BEFORE INSERT ON "dk_registration_experience" WHEN NEW."confidence" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='experience_confidence' AND value=NEW."confidence" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_experience.confidence domain experience_confidence (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_experience_confidence_update" BEFORE UPDATE OF "confidence" ON "dk_registration_experience" WHEN NEW."confidence" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='experience_confidence' AND value=NEW."confidence" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_experience.confidence domain experience_confidence (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_coverage_score_status_insert" BEFORE INSERT ON "dk_registration_coverage" WHEN NEW."score_status" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_score_status' AND value=NEW."score_status" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_coverage.score_status domain registration_score_status (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_coverage_score_status_update" BEFORE UPDATE OF "score_status" ON "dk_registration_coverage" WHEN NEW."score_status" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_score_status' AND value=NEW."score_status" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_coverage.score_status domain registration_score_status (insert value into enum_registry first)'); END;

-- Clean forward registration/correction log (seller 2026-12-23 02:27):
-- reason taxonomy + analysis views, see digikala/registration_log.py
-- and digikala/REGISTRATION-LOG.md.
ALTER TABLE dk_registration_experience ADD COLUMN batch_no INTEGER;
ALTER TABLE dk_registration_experience ADD COLUMN actor TEXT;
ALTER TABLE dk_registration_experience ADD COLUMN status_before TEXT;
ALTER TABLE dk_registration_experience ADD COLUMN status_after TEXT;
CREATE TABLE IF NOT EXISTS dk_registration_event_reasons(
  id INTEGER PRIMARY KEY,
  event_id INTEGER NOT NULL
    REFERENCES dk_registration_experience(id),
  dkp TEXT NOT NULL,
  reason_enum TEXT NOT NULL,
  reason_text TEXT,
  source TEXT NOT NULL,
  created_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT,
  UNIQUE(event_id, reason_enum));
CREATE INDEX IF NOT EXISTS idx_dk_reg_reasons_enum
  ON dk_registration_event_reasons(reason_enum, dkp);
CREATE VIEW IF NOT EXISTS v_registration_rejections_by_reason AS
  SELECT substr(e.event_at,1,7) AS month, r.reason_enum,
         COUNT(DISTINCT e.id) AS events,
         COUNT(DISTINCT e.dkp) AS products
  FROM dk_registration_experience e
  JOIN dk_registration_event_reasons r ON r.event_id = e.id
  WHERE e.deleted_at IS NULL AND r.deleted_at IS NULL
    AND e.event_type IN ('photo_rejected','non_photo_rejected',
                         'rejected_unknown','blocked','photo_parked',
                         'parked','deleted','duplicate')
  GROUP BY month, r.reason_enum;
CREATE VIEW IF NOT EXISTS v_registration_events_by_batch_actor AS
  SELECT batch_no, actor, event_type, COUNT(*) AS events,
         COUNT(DISTINCT dkp) AS products
  FROM dk_registration_experience
  WHERE deleted_at IS NULL
  GROUP BY batch_no, actor, event_type;
CREATE VIEW IF NOT EXISTS v_registration_score_by_outcome AS
  SELECT event_type, COUNT(*) AS events,
         COUNT(score) AS scored,
         ROUND(AVG(score),4) AS avg_score,
         ROUND(MIN(score),4) AS min_score,
         ROUND(MAX(score),4) AS max_score,
         SUM(CASE WHEN score >= threshold THEN 1 ELSE 0 END)
           AS above_threshold
  FROM dk_registration_experience
  WHERE deleted_at IS NULL
  GROUP BY event_type;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_event_reasons_reason_enum_insert" BEFORE INSERT ON "dk_registration_event_reasons" WHEN NEW."reason_enum" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_reason' AND value=NEW."reason_enum" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_event_reasons.reason_enum domain registration_reason (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_dk_registration_event_reasons_reason_enum_update" BEFORE UPDATE OF "reason_enum" ON "dk_registration_event_reasons" WHEN NEW."reason_enum" IS NOT NULL AND NOT EXISTS(SELECT 1 FROM enum_registry WHERE domain='registration_reason' AND value=NEW."reason_enum" AND active=1) BEGIN SELECT RAISE(ABORT,'enum violation: dk_registration_event_reasons.reason_enum domain registration_reason (insert value into enum_registry first)'); END;

-- Log enrichment provenance (seller 2026-12-23 02:29):
-- see digikala/enrich_canonical_from_logs.py.
CREATE TABLE IF NOT EXISTS dk_field_provenance(
  id INTEGER PRIMARY KEY,
  dkp TEXT, table_name TEXT NOT NULL, field_name TEXT NOT NULL,
  value TEXT, source TEXT NOT NULL, source_date TEXT,
  confidence TEXT NOT NULL DEFAULT 'high'
    CHECK(confidence IN ('high','medium','low')),
  filled_at TEXT NOT NULL,
  deleted_at TEXT, deleted_reason TEXT, deleted_by TEXT,
  deleted_ref TEXT,
  UNIQUE(table_name, field_name, dkp, source));
CREATE INDEX IF NOT EXISTS idx_dk_field_prov_dkp
  ON dk_field_provenance(dkp, table_name, field_name);

-- 2026-12-24 drift reconciliation: objects live in canonical but missing from schema
CREATE TABLE IF NOT EXISTS account_claims(id INTEGER PRIMARY KEY, actor TEXT NOT NULL, claim_kind TEXT NOT NULL, claim_key TEXT NOT NULL, batch_no INTEGER, claimed_at TEXT NOT NULL DEFAULT (datetime('now')), lease_expires_at TEXT, released_at TEXT, note TEXT);
CREATE UNIQUE INDEX IF NOT EXISTS account_claims_active_key ON account_claims(claim_kind, claim_key) WHERE released_at IS NULL;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_alerts_alert_type_insert" BEFORE INSERT ON "basalam_alerts"
                  WHEN NEW."alert_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_alert_type' AND value=NEW."alert_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_alerts.alert_type domain basalam_alert_type (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_alerts_alert_type_update" BEFORE UPDATE OF "alert_type" ON "basalam_alerts"
                  WHEN NEW."alert_type" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_alert_type' AND value=NEW."alert_type" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_alerts.alert_type domain basalam_alert_type (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_alerts_status_insert" BEFORE INSERT ON "basalam_alerts"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_alert_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_alerts.status domain basalam_alert_status (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_alerts_status_update" BEFORE UPDATE OF "status" ON "basalam_alerts"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_alert_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_alerts.status domain basalam_alert_status (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_daily_snapshots_status_insert" BEFORE INSERT ON "basalam_daily_snapshots"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_snapshot_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_daily_snapshots.status domain basalam_snapshot_status (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_daily_snapshots_status_update" BEFORE UPDATE OF "status" ON "basalam_daily_snapshots"
                  WHEN NEW."status" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_snapshot_status' AND value=NEW."status" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_daily_snapshots.status domain basalam_snapshot_status (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_product_tracking_first_seen_source_insert" BEFORE INSERT ON "basalam_product_tracking"
                  WHEN NEW."first_seen_source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_tracking_source' AND value=NEW."first_seen_source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_tracking.first_seen_source domain basalam_tracking_source (insert value into enum_registry first)'); END;
CREATE TRIGGER IF NOT EXISTS "enum_chk_basalam_product_tracking_first_seen_source_update" BEFORE UPDATE OF "first_seen_source" ON "basalam_product_tracking"
                  WHEN NEW."first_seen_source" IS NOT NULL AND NOT EXISTS(
                    SELECT 1 FROM enum_registry WHERE domain='basalam_tracking_source' AND value=NEW."first_seen_source" AND active=1)
                  BEGIN SELECT RAISE(ABORT,'enum violation: basalam_product_tracking.first_seen_source domain basalam_tracking_source (insert value into enum_registry first)'); END;

-- Photo checks v1 + A/B scores (seller finding 2026-12-25, batch 371):
-- duplicate_photo / object_count / album_consistency per photo and
-- product, fail cap 0.50, uncertain cap 0.64; score_a (old visual
-- algorithm) and score_b (A capped by checks) stored side by side,
-- A never overwritten by B. Tool: digikala/score_basalam_photos.py.

CREATE TABLE IF NOT EXISTS basalam_photo_checks(
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  check_code TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN
    ('pass','fail','uncertain','not_applicable')),
  reason_code TEXT NOT NULL,
  declared_qty REAL,
  visible_count REAL,
  count_confidence REAL CHECK(count_confidence>=0 AND count_confidence<=1),
  duplicate_pid INTEGER,
  duplicate_photo_id INTEGER,
  duplicate_dkp TEXT,
  hamming INTEGER,
  cap_score REAL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  checker_version TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  PRIMARY KEY(photo_id, check_code));
CREATE INDEX IF NOT EXISTS idx_photo_checks_status
  ON basalam_photo_checks(check_code, status, pid);
CREATE TABLE IF NOT EXISTS basalam_product_photo_checks(
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  check_code TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN
    ('pass','fail','uncertain','not_applicable')),
  reason_code TEXT NOT NULL,
  main_photo_id INTEGER,
  offending_photo_id INTEGER,
  cap_score REAL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  checker_version TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  PRIMARY KEY(pid, check_code));
CREATE INDEX IF NOT EXISTS idx_product_photo_checks_status
  ON basalam_product_photo_checks(check_code, status);
CREATE TABLE IF NOT EXISTS basalam_photo_fingerprints(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  file_hash TEXT,
  gray32 BLOB,
  fg_rgb_json TEXT,
  computed_at TEXT NOT NULL);
CREATE VIEW IF NOT EXISTS v_photo_check_summary AS
  SELECT check_code, status, reason_code, COUNT(*) AS n
  FROM basalam_photo_checks GROUP BY check_code, status, reason_code;
CREATE TABLE IF NOT EXISTS photo_ab_experiments(
  experiment_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  frozen_at TEXT,
  score_a_version TEXT NOT NULL,
  score_b_version TEXT NOT NULL,
  arm_size INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'frozen',
  metrics_json TEXT NOT NULL DEFAULT '{}',
  note TEXT);
CREATE TABLE IF NOT EXISTS photo_ab_assignments(
  experiment_id TEXT NOT NULL
    REFERENCES photo_ab_experiments(experiment_id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  arm TEXT NOT NULL CHECK(arm IN ('A','B')),
  rank_in_arm INTEGER NOT NULL,
  score_a REAL, score_b REAL,
  category TEXT, stock INTEGER,
  assigned_account TEXT,
  batch_no INTEGER,
  gate_result TEXT,
  outcome TEXT NOT NULL DEFAULT 'pending',
  dkp TEXT,
  submitted_at TEXT, outcome_at TEXT,
  effort_minutes REAL, edits_count INTEGER, reuploads_count INTEGER,
  parked INTEGER NOT NULL DEFAULT 0,
  detail_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY(experiment_id, pid),
  UNIQUE(experiment_id, arm, rank_in_arm));
CREATE INDEX IF NOT EXISTS idx_ab_assignments_arm
  ON photo_ab_assignments(experiment_id, arm, outcome);
CREATE VIEW IF NOT EXISTS v_product_photo_check_summary AS
  SELECT check_code, status, reason_code, COUNT(*) AS n
  FROM basalam_product_photo_checks
  GROUP BY check_code, status, reason_code;

ALTER TABLE basalam_photo_scores ADD COLUMN score_a REAL;
ALTER TABLE basalam_photo_scores ADD COLUMN score_a_version TEXT;
ALTER TABLE basalam_photo_scores ADD COLUMN score_a_computed_at TEXT;
ALTER TABLE basalam_photo_scores ADD COLUMN score_b REAL;
ALTER TABLE basalam_photo_scores ADD COLUMN score_b_version TEXT;
ALTER TABLE basalam_photo_scores ADD COLUMN score_b_computed_at TEXT;
ALTER TABLE basalam_photo_scores ADD COLUMN score_b_caps_json TEXT;
ALTER TABLE basalam_photo_scores ADD COLUMN score_b_reasons_json TEXT;
ALTER TABLE basalam_product_main_photo ADD COLUMN base_score REAL;
ALTER TABLE basalam_product_main_photo ADD COLUMN check_cap REAL;
ALTER TABLE basalam_product_main_photo ADD COLUMN check_status TEXT;
ALTER TABLE basalam_product_main_photo ADD COLUMN score_a REAL;
ALTER TABLE basalam_product_main_photo ADD COLUMN score_b REAL;
ALTER TABLE basalam_product_main_photo ADD COLUMN score_a_version TEXT;
ALTER TABLE basalam_product_main_photo ADD COLUMN score_b_version TEXT;
DROP VIEW IF EXISTS v_digikala_registration_queue;
CREATE VIEW IF NOT EXISTS v_digikala_registration_queue AS
  SELECT p.pid, p.title, p.url, p.stock, p.price_toman,
         p.original_price_toman, m.photo_id AS main_photo_id,
         m.score AS best_score, m.score_a, m.score_b,
         RANK() OVER (ORDER BY m.score_a DESC, p.pid ASC) AS rank_a,
         RANK() OVER (ORDER BY m.score_b DESC, p.pid ASC) AS rank_b,
         (SELECT a.arm FROM photo_ab_assignments a
          JOIN photo_ab_experiments e
            ON e.experiment_id = a.experiment_id
          WHERE a.pid = p.pid AND e.status IN ('frozen','running')
          ORDER BY e.created_at DESC LIMIT 1) AS ab_arm,
         (SELECT a.experiment_id FROM photo_ab_assignments a
          JOIN photo_ab_experiments e
            ON e.experiment_id = a.experiment_id
          WHERE a.pid = p.pid AND e.status IN ('frozen','running')
          ORDER BY e.created_at DESC LIMIT 1) AS ab_experiment_id
  FROM basalam_products p
  JOIN basalam_product_main_photo m ON m.pid = p.pid
  WHERE p.deleted_at IS NULL AND m.acceptable = 1
    AND COALESCE(p.stock, 0) > 5
    AND NOT EXISTS (SELECT 1 FROM matches mt
                    WHERE mt.basalam_pid = p.pid
                      AND mt.deleted_at IS NULL)
    AND NOT EXISTS (SELECT 1 FROM basalam_registration_park_tags pk
                    WHERE pk.pid = p.pid AND pk.active = 1)
    AND NOT EXISTS (SELECT 1 FROM duplicate_cases dc
                    WHERE dc.basalam_pid = p.pid
                      AND dc.status IN ('pending_decision','deletion_requested'))
    AND NOT EXISTS (SELECT 1 FROM match_candidates mc
                    JOIN dk_products dp ON dp.dkp = mc.dkp
                    WHERE mc.basalam_pid = p.pid
                      AND dp.not_in_panel = 0 AND dp.deleted_at IS NULL
                      AND dp.panel_status NOT IN ('deleted','duplicate'))
  ORDER BY m.score DESC, p.pid ASC;

-- batch449 (2026-12-29): counterpart resolutions; gate suppresses
-- false_counterpart pairs, exact pairs are also matches rows.
CREATE TABLE IF NOT EXISTS counterpart_resolutions(
  basalam_pid INTEGER NOT NULL, dkp TEXT NOT NULL,
  resolution TEXT NOT NULL CHECK(resolution IN ('false_counterpart','exact_counterpart')),
  evidence TEXT, resolved_by TEXT, resolved_at TEXT, batch_no INTEGER,
  PRIMARY KEY(basalam_pid,dkp));
