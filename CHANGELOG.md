## 1.26.0 — 2026-12-31

- «🖼 عکس‌های مشکل‌دار» stock + reason filters (seller 2026-12-31):
  two combinable dimensions — Basalam stock (همه / زیر ۵ / دقیقاً ۵ /
  بالای ۵, literal split, NULL stock only under همه shown نامشخص)
  and problem reason (همه دلیل‌ها / بدون عکس / تک‌عکس / پس‌زمینه بد /
  دست/مدل / بریده/قاب‌بندی / چند کالا/شیء اضافه / کیفیت/نور /
  متن/کلاژ / عکس تازه لازم) from the best photo's reasons_json codes,
  overlapping counts shown live on every button within the other
  dimension's selection. Each item now shows Basalam stock, photo
  count, main problem and a «📷 عکس درست:» line naming the exact
  shot to retake (park instruction wins). Callback
  photoissues:<stock>:<reason>:<page>; old photoissues:<filter>:<page>
  buttons still resolve. Milad leak fix: the Digikala match
  code/status line is manager-only now, and the photo-issues guide
  text is Basalam-only. Preflight check 57 locks the split sums,
  bucket counts vs direct SQL, combined filters, old callbacks,
  Milad no-Digikala render, stranger denial and the 500ms gate.

## 1.25.7 — 2026-12-29

- Central shadow false alert fixed at the root (seller 2026-12-29
  «فقط هشدار رو رد نکن. کلا مشکل رو حل کن.»): claims registered
  directly in central had grown 115 ahead of live canonical, and
  the shadow compare applied a generic |delta| > 100 magnitude
  guard to claims too, so the expected central-ahead direction
  alerted and would have kept alerting. Thresholds are now
  direction-aware: claims central-ahead is note-only at any
  magnitude, live-ahead claims still alerts, catalog/matches
  central-ahead still alerts, and catalog/matches central-behind
  alerts only beyond the daily-lag threshold. The underlying
  divergence is fixed outside the bot: central account_claims was
  backfilled into live canonical and the daily central sync now
  pulls claims central -> live (claims are the one
  central-authoritative table in the parallel week) while other
  tables keep pushing live -> central row-delta only.
  Preflight check 56 locks the direction rules.

## 1.25.6 — 2026-12-26

- Classification fix (seller approved 2026-12-26): canonical_sync
  no longer preserves the previous panel_status when moderation is
  in_review. Mapping is direct: waiting_for_confirm = in_review,
  in_review = needs_edit. One-time flip of 716 in_review/in_review
  rows to needs_edit with dk_status_history (action 430), no bot
  digest events. Canonical now matches the panel filter:
  in_review 40, needs_edit 2,266.

## 1.25.5 — 2026-12-25

- Central-database shadow testing (seller 2026-12-25): every 3 hours
  (first run 2 min after start) the bot connects to central Turso
  over Hrana HTTPS in a worker thread, reads key counts + matches
  pairs hash, compares with live canonical, and logs latency and
  divergence to monitoring events. User-facing behavior still reads
  live canonical only (parallel week); no central writes. Alerts
  only on connection failure or unexpected divergence direction/
  magnitude, deduped 12h with recovery. Disable:
  CENTRAL_SHADOW_ENABLED=0; interval CENTRAL_SHADOW_INTERVAL_HOURS.
  Manual: python central_shadow.py --once.

## 1.25.3 — 2026-12-25

- monitoring export_stale now checks digikala/canonical.sql.gz (the
  gzip export replaced canonical.sql; the stale check never fired).
- dbconn.connect_sync closes the connection if PRAGMA setup raises.

## 1.25.2 — 2026-12-25
- Code-review patch (seller 2026-12-25): central SQLite connection
  helper (dbconn.py) for every bot connection — explicit
  busy_timeout (5s default, 30s on canonical-sync/event-log paths
  as before) and PRAGMA foreign_keys=ON. aiosqlite's default
  timeout already installed a busy handler; this makes the policy
  explicit and uniform instead of 123 scattered connects.
- except/pass audit: startup canonical-sync failure, refresh
  freshness-marker failure, jsonl export-mirror failure and
  event-log failures in write/sync paths now log (journal +
  monitoring event where applicable) instead of vanishing;
  sync_health only tolerates a missing sync_state table.
  Intentional passes kept: shutdown close, signal handler,
  stale-data display decoration, pre-v1.5.1 pending-flow table.
- README version corrected 1.15.1 -> 1.25.2.

## 1.25.1 — 2026-12-23
- Reliability patch: Basalam morning report for Milad claimed its
  once-per-day marker before sending and ignored the send result,
  so one failed Bale send would silently lose that day's report
  with no catch-up retry (first report 2026-12-23 arrived 09:33
  after downtime; weakness found in the first-report check). All
  Basalam once-per-day markers (morning, Saturday weekly, daily
  compute/alert bundle) are now claimed only after a successful
  send; a failed send leaves the marker unclaimed and the 15-min
  catch-up retries the same day, success claims exactly once
  (in-process lock serializes cron vs catch-up). Weekly report is
  attempted independently of the morning outcome. Scope unchanged:
  Milad Basalam-only analytics, alert caps unchanged, Milad
  non-manager, managers do not receive Milad's reports. Preflight
  check 51 simulates send failure -> unclaimed -> retry once ->
  third attempt sends nothing, for morning, weekly and bundle.

## 1.25.0 — 2026-12-22
- Basalam-only analytics for Milad (seller 2026-12-22: «کاربر میلاد
  باید فقط تحلیل‌های باسلام رو ببینه. نه چیز دیگه‌ای» + «با همین سقف
  هشدار اجرا کن»): new «📊 تحلیل باسلام» section for Milad +
  managers only (Milad stays non-manager, strangers denied) with
  overview, bestsellers, trending, stagnation/zero-sales, stale
  price 14/30/60/90d (baseline-labelled «از ۲۹ آذر بدون تغییر»),
  price changes, stock/days-of-cover, discounts, newest/removed,
  category/price-band, Basalam-only health score, data-quality
  panel and alert inbox (جدید/دیده‌شده/حل‌شده, «دیده شد» snoozes
  30d). No Digikala data is read or rendered for Milad anywhere in
  the section, reports or alerts. Daily per-product snapshot +
  first-seen + last-price-change tracking in canonical (schema v9;
  alerts/bundles operational, excluded from public export).
  Morning report ~09:00 Tehran to Milad on Bale (count + top 5 per
  section, bounded), Saturday weekly report (max 20 action items).
  ALERT CAP: at most one bundled immediate message per day, at
  most 5 priority items, overflow as count + inbox button; broad
  conditions (zero-sales, stale price, stock=1, stale discount)
  never alert individually; narrow thresholds only, dedupe,
  14d cooldown, auto-resolve. Stock-cover and discount-ending
  alerts stay disabled until those fields are verified live
  (data-quality panel shows why). Preflight check 50 includes the
  worst case: all 6,606 products trigger at once -> one bundle,
  5 items.

## 1.24.0 — 2026-12-22
- Registration park tags (batch 276 queue hygiene): the 18 parked
  top-of-queue products get active park tags in canonical
  (basalam_registration_park_tags: 11 needs-new-photo, 5 sale-unit/pack,
  1 duplicate, 1 size/gold-claim) and leave
  v_digikala_registration_queue (254 -> 236, top pid 23700914).
  Daily scoring soft-clears a park tag when a new photo arrives or
  the title/unit changes (history kept). «🖼 عکس‌های مشکل‌دار» gains
  the «عکس تازه لازم» filter: the 11 needs-new-photo parked products
  with the exact shot needed in Persian (list 4,122 -> 4,133);
  Milad + managers only, strangers denied, stock flow untouched.

## 1.23.1 — 2026-12-22
- Hotfix: bot down after VM replacement — preflight check 18
  expected basalam_map rows == seed file (2011) while init_db
  materializes canonical matches (2028 after batch 276), so the
  start was blocked. Expected count now derives from canonical
  matches at check time (read before/after init; seed fallback
  only when canonical is absent). Also serialize eventlog
  _write_batch with a lock: the async writer and a synchronous
  critical write racing on the same SQLite file could lose the
  critical event (flaked preflight check 41).

## 1.23.0 — 2026-12-22
- Basalam photo scoring + «🖼 عکس‌های مشکل‌دار» (seller 2026-12-22):
  every javaheri_masih photo scored 0..1 for Digikala main-photo
  suitability + fixability (photo-score-v1, threshold 0.65, bake-off
  vs weighted-only/logistic/ensemble on historical labels), best
  photo per product selected as main candidate, below-threshold and
  no-photo products tagged digikala_photo_unregistrable in canonical.
  Milad and managers get the problematic list (filters همه/بدون عکس/
  عکس کم‌امتیاز, worst first, reasons in Persian); other non-managers
  never see it; Milad stays non-manager, stock flow stays disabled.
  Registration queue view orders new registrations by best score
  descending; daily Basalam update scores new/changed photos;
  feedback loop records outcomes and recalibrates weekly (shadow,
  promotion only on measured improvement). Preflight check 49.

## 1.22.0 — 2026-12-22
- Shipment status filter (seller: «امکان اینکه روی محموله‌ها بشه
  فیلتر انجام داد رو اضافه کن. برحسب استاتوسش» + «اول تو
  دیجی‌کالا ببین چه وضعیت‌هایی برای محموله در نظر می‌گیره»):
  shipments list filters by the full Digikala status set with
  live counts, zero-count included — warehouse packages اماده
  ارسال/تحویل، دریافت شده، دریافت ناقص، دریافت نشده، خطا،
  حذف شده (panel package_statuses + Seller API spec enum) and
  customer parcels فروخته‌شده، لغوشده، مرجوعی (/orders/history
  enum). Pagination stays inside the filter. Merges parallel
  v1.21.0 (label PDF + counts-only report) on top of v1.20.1
  (auto-supply). Preflight check 48.

## 1.21.0 — 2026-12-22
- Daily 09:00 report counts-only (seller: «گزارش ساعت ۹ هم فقط
  تعدادشون باشه… یه گزارش ساده و خلاصه و چند خطی کفایت می‌کنه»):
  per-status counts with 24h delta, new registrations, variants
  created/blocked/queue, supplied/unsupplied, Saturday weekly
  sales line. No product titles or DKP lists.
- Order PDFs match the physical Digikala label (seller sample
  a.pdf): prominent «کد لیبل» PC-<product_variant_id> column with
  DKP secondary, brand سنگستوون + full title (model code at end,
  wider column), «سایز/رنگ» column from stored variant_attribute
  (new column on products_cache/order_items, filled by refresh
  from /variants + variant-title segment; «—» when unavailable,
  never guessed). All three PDFs + single-order share the builder.
  Preflight check 47.

## 1.20.1 — 2026-12-22
- Auto-supply delivered orders (seller: «یه دور کالاهای پردازش شده
  و تحویل انبار داده شده رو به تأمین شده تبدیل کن»): items of
  processed / warehouse_received orders are marked تأمین‌شده on
  every refresh (backfill + future transitions); existing manual
  marks keep actor/date, new marks attributed «خودکار (تحویل‌شده)»;
  cancelled/returned untouched. Preflight check 46.

## 1.20.0 — 2026-12-22
- Two-layer refresh / بررسی سبک پنل (seller approved optimal
  schedule «همه پیشنهادها را اعمال کن» + «یه بررسی سبک وجود داشته
  باشه و در مورد سفارش‌ها و استاتوس‌ها بررسی رو انجام بده»):
  light check every 5 min (orders, shipments, order statuses,
  buyer questions; new-order/cancellation alerts managers+Milad,
  deadline managers-only; never touches catalog visibility, no
  repo export/backup/photo archiving) and heavy layer every
  30 min (catalog status scan canonical-first, variants,
  settlements/promotions/performance, sync_health). Manual
  «تازه‌کردن» stays a full round. Named light_panel_check
  monitoring events + cache_meta with change counts, health-view
  line; monitoring stale thresholds updated. Preflight check 45.

## 1.19.0 — 2026-12-22
- Shipment model (محموله, seller approved «محموله را با همین پیشنهاد
  پیاده کن»): canonical dk_shipments/dk_shipment_items for both
  warehouse_delivery packages (variant-aggregated, allocation
  derived FIFO with method/confidence/ambiguous recorded, partial
  coverage explicit, unallocated remainder never guessed) and
  customer_parcel shipments (explicit shipment_id + serials from
  history). Refresh syncs packages+products and parcels every
  15 min, canonical first then bot materialization; sync_health
  content equality includes shipments. Bot: order-detail
  «محموله‌ها» section and shipments list in orders (managers +
  Milad), deadline alert at uncovered-item level (managers only),
  monitoring events shipment_created/received/status. Preflight
  check 44.

## 1.18.4 — 2026-12-22
- Monitoring order_status_stale timezone fix: bot cache_meta is
  Tehran wall time, canonical fetched_at is UTC; normalize before
  comparing so the new check does not false-alert.

## 1.18.3 — 2026-12-22
- Order delivery status (seller: delivered orders stayed
  awaiting_shipment in DB/bot): /orders keeps listing a delivered
  order until warehouse processing moves it to /orders/history;
  the panel delivery signal is a received package. Refresh now
  derives warehouse_received (تحویل انبار شده) when received
  packages (45d) cover every item unit, FIFO by commitment date,
  processed history consuming first, partial coverage never
  guessed. Deadline alert therefore clears on delivery.
  Monitoring: order_status_stale finding + deadline alert lists
  all order IDs. Preflight check 43.

## 1.18.2 — 2026-12-21
- Milad order alerts (seller: «هشدار ثبت سفارش و لغو رو به کاربر میلاد
  هم اضافه کن»): new-order and order-cancellation alerts route to
  managers + stock user Milad (Bale, from secrets config, deduped);
  cancellation text carries item/quantity/amount/deadline. All other
  manager alerts unchanged; Milad remains non-manager. Monitoring
  event bot/alert_sent logged (kind + recipient count, no chat IDs).
  Preflight check 42.

## 1.18.1 — 2026-12-21
- Monitoring architecture (seller approved «معماری تأیید است، اجرا کن»):
  bounded queue (1000) + batch writer thread (50/0.5s), critical
  synchronous, debug drop counter, schema_version + correlation_id,
  taxonomy registry, detail allowlist, RED metrics (rate/error/p50/p95)
  + saturation. Instrumented: panel API status/latency/429/425, sync
  canonical/catalog/manual-match completion, manual match, supply
  marking, refresh job, alerts/recovery. Extra checks: approved-no-
  variant queue, unmatched jump, event-log saturation. Preflight 41.

## 1.18.0 — 2026-12-21
- Monitoring subsystem with structured event logs (seller:
  «یه زیرسامانه مانیتورینگ داشته باشیم»): eventlog.py writes
  sanitized events (ts UTC+Tehran, level, subsystem, type, actor,
  entity, run_id, duration, outcome, detail) to canonical
  monitoring_events (local only, excluded from public export,
  90-day retention, indexed) + rotating JSONL data/logs/events.jsonl
  (10MB x10). Instrumented: bot updates (never message text),
  handler errors, refresh cycles, monitoring evaluations/alerts.
  Sanitizer drops secret keys + redacts secret-shaped values.
  Manager view «تحلیل‌ها ← ۱۲. رویدادهای سیستم»; CLI
  digikala/log_query.py. Preflight check 40.

## 1.17.0 — 2026-12-21
- Proactive monitoring (seller order «مانیتورینگ رو توسعه بدی»):
  monitoring.py evaluates bot health, sync integrity (pair-set +
  counts + FK), sources, business queues, jobs, infra and data
  quality every 15-min refresh off-loop. Critical alerts immediate
  to all manager chats with dedupe/6h cooldown/24h escalation/
  recovery notice; warnings in the daily 09:00 digest. Manager
  health view «تحلیل‌ها ← ۱۱. سلامت سیستم» (green/yellow/red per
  domain from stored snapshot, no click-time scan). Thresholds in
  digikala/MONITORING.md. Preflight check 39 regression.

## 1.16.10 — 2026-12-21
- New variants are created directly at TARGET price (seller
  2026-12-21 «تنوع تازه مستقیم با قیمت هدف ساخته شود»),
  replacing Basalam undiscounted x1.7: purchase = 70% of exact
  javaheri_masih undiscounted price, target = max(2.43 x
  purchase, (purchase + 22,000 Toman)/0.448), ceil 100 Rial
  (stock_queue.proposed_price_rial via pricing.target_sale_rial,
  identical to digikala/pricing_ramp target). Reference-band
  rejection = blocked + reference-price request, never forced.
  Preflight check 38 regression (cheap fixed-term, expensive
  2.43x, rounding, units, ramp equality).

## 1.16.9 — 2026-12-21
- Manual match to a Basalam pid missing from canonical
  basalam_products (snapshot lag, pid 12866628) no longer silently
  skips completion: product is fetched live from Basalam, vendor
  verified javaheri_masih, inserted with photos/attributes and
  purchase price (70% undiscounted) in an FK-checked savepoint,
  then the match completes. Fetch/vendor failure surfaces as
  bidirectional_error -> sync_health manager alert. Preflight
  check 37 regression fixture (missing pid + wrong vendor).

## 1.16.6 — 2026-12-21
- Smoke catalog counts derived from seed+canonical union instead of
  hardcoded literals (2878 broke when catalog grew to 3069); all
  per-status/home/filter/announcement counts derived likewise.
- Read-only SQLite opens use escaped readonly_uri() + uri=True
  everywhere (canonical_sync ATTACH/sync_health, db pricing-ramp
  and canonical pairs); regression test with '?#% ' in the path.

## 1.16.5 — 2026-12-21
- Duplicate-case push is one row per claimant+pid; holder spelling no longer accumulates a row per refresh.

# Changelog — Sangstone bot («پیام‌های دیجی‌کالا»)

Versioning rule: format is `major.minor.patch` (X.Y.Z). Feature updates
bump by 0.1 (1.1.0, 1.2.0, …); patch versions bump by 0.01
(1.0.1, 1.0.2, …). Before every deploy: bump `VERSION`, add a
CHANGELOG entry, snapshot the release under `releases/vX.Y.Z/`
(code + unit + docs, no secrets/tokens/DB), then deploy. Roll back with
`./rollback.sh <version>`.

## v1.16.4 — 2026-12-21 (sync everything through canonical)

- Seller 02:13 Tehran: «همین الآن یکی کن. چرا باید جلوتر باشه؟!» +
  «همه رو با هم سینک کن… نباید دیگه این مشکل باشه.» The bot
  15-minute panel scan wrote digikala_catalog directly while
  canonical snapshotted 4x/day, so the bot catalog ran 146
  in-review products ahead of canonical (completed 2,786 vs 2,640
  visible; map equal 1,937).
- Root fix: the panel scan now writes THROUGH canonical
  (push_panel_catalog: upsert dk_products, absence in a complete
  scan only flags not_in_panel, status history recorded, matches
  untouched), then the bot catalog materializes from canonical.
  sync_canonical_to_bot hides bot completed rows canonical does
  not hold (soft flag, drafts exempt). Mock scans never touch
  canonical. Sync failure keeps the last complete materialization.
- sync_health() proves per-status catalog/unmatched/map/Basalam
  count equality canonical vs bot after every catalog sync;
  divergence logs loudly and alerts managers once per distinct
  problem set. Preflight check 35 covers panel->canonical->bot,
  bot-ahead hiding, draft_id collision, equality, idempotence.

## v1.16.1 — 2026-12-20 (bidirectional sync audit fixes)

- Manual-match push de-duplicates on the normalized DKP code and
  normalizes canonical manual rows to the DKP- prefix (the first
  v1.16.0 push duplicated all 29 rows in prefixed form).
- History order items without a Digikala order_item_id now land
  in canonical dk_order_items under a deterministic bot_item_key
  (34 items were skipped).

## v1.16.0 — 2026-12-20 (unprocured list: product name + purchase price)

- Seller 15:21 Tehran: «می‌خوام در (خانه › سفارش‌ها ›
  تأمین‌نشده‌ها)، نام محصول و قیمت خرید هم اضافه بشه.»
- Each order block in «⏳ تأمین‌نشده‌ها» now lists its
  unprocured item(s): full product name and purchase price in
  Rial (same convention as order detail/PDF; Basalam info stays
  Toman), quantity + line total when qty > 1, «— (نامشخص)» when
  unmatched — never guessed. At most 5 items inline per order
  (page shrinks the cap to fit the message limit), remainder
  counted with a pointer to the order detail. Layout, buttons,
  pagination (5 orders/page) unchanged; managers and Milad
  (non-manager orders access) alike. Preflight check 33 covers
  the grouped query + renderer.
- Same release, full bot↔database audit (seller: «تمام قابلیت‌ها
  رو تست که تعارضی با دیتابیس وجود نداشته باشه» + «جریان ورودی
  و خروجی به دیتابیس کار بکنه»): bidirectional sync in
  canonical_sync — bot-entered procurement marks, sales goals,
  match skips, stock-confirmation decisions, feature requests,
  orders/items, manual matches and duplicate cases push to
  canonical.db (new dk_order_item_procurement / sales_goals /
  bot_match_skips / bot_stock_confirmations /
  bot_feature_requests tables); canonical duplicate cases,
  procurement, goals, skips and buyer-question status pull back,
  so refresh/restart/DB-loss never loses either side. Purchase
  price now reads the canonical Basalam catalog original price
  (stale live-cache rows had priced 3 variants wrong). Preflight
  check 34 round-trips every data type incl. DB-loss recovery.
  Ephemeral UI state (pending link flows, login-code requests,
  notification log) stays bot-local by design.

## v1.15.2 — 2026-12-20 (canonical sync root fix: matches visible in bot)

- Seller 14:58 Tehran: «الآن همچنان در ربات آونتورین تطبیق نداره!»
  DKP-23578584 ↔ pid 17552721 was in canonical but the bot still
  showed it unmatched. Three compounding causes, all fixed:
  (1) canonical_sync compared/inserted 'DKP-'-prefixed codes while
  every bot table stores the bare number — map rows never joined,
  so order Basalam info/purchase price stayed empty;
  (2) reconcile_catalog_map treated the stale seed file (1,844)
  as authoritative and deleted canonical-only matches (1,870)
  every round, reverting the catalog;
  (3) regen_bot_basalam_map.py read legacy products.sql, and
  canonical sync only ran after a successful panel catalog scan
  (429 left it stale since 13:17).
- Now: bare-DKP normalization everywhere in canonical sync,
  canonical wins over stale seed/manual rows (a manual match
  survives only while its pid+dkp are free in canonical),
  canonical sync at startup and before/independent of the panel
  scan, purchase prices recomputed after sync, soft-delete
  de-duplicated, seeds regenerated from canonical (map 1,870,
  catalog 2,601). Preflight check 32 covers the transfer case.

## v1.15.1 — 2026-12-20 (price audit: purchase-based target + weekly 5% ramp)

- «💡 بررسی قیمت» now audits against the seller target rule
  (2026-12-20): target = max(2.43 x purchase,
  (purchase + 22,000 Toman) / 0.448), rounded up to 100 Rial,
  purchase = 70% of the exact Basalam undiscounted price
  (javaheri_masih only). The old floor (current Basalam x1.4)
  is gone. Groups: «زیر قیمت هدف» (gap% + weeks remaining at
  the weekly 5% step; within 0.5% of target counts as reached,
  matching pricing_ramp), «حاشیه کم نسبت به خرید»
  (< purchase x1.2), «خیلی بالاتر از قیمت هدف» (> target x1.25).
- Target/step/status are read from canonical pricing_ramp when
  available (pid-guarded, read-only); otherwise the same target
  is computed from cached Basalam prices. AV01 DKP-23188873 and
  onakit DKP-14052042 are excluded/guarded and never grouped.
  Old «زیر کف قیمت» buttons open «زیر قیمت هدف». No price is
  ever written by the bot. Preflight check 31 covers the rule.

## v1.15.0 — 2026-12-20 (canonical database)

- Bot catalog/mapping/Basalam/photos materialize from canonical.db
  (schema v4: full panel + Basalam + one-to-one matches + photo album
  archive + actions log + soft delete). Stale rows soft-deleted,
  never hard-deleted. Manual match/duplicate writes unchanged (outbox).

## v1.14.2 — 2026-12-20 (no match transfer; duplicates registry + mapping reconciliation)

- Seller rule 2026-12-20 11:57: a Basalam link already matched to
  another Digikala product is NEVER transferred (the move loop).
  The existing mapping stays; the pair is recorded in the new
  duplicate_cases table + data/duplicate_cases.jsonl for the
  seller's one-time decision, announced to managers, hook-synced
  to the repo, and the claimant shows «⏳ تکراری — در انتظار تصمیم
  فروشنده» in its detail + a home count. Legacy «جابه‌جایی» buttons
  record a duplicate case instead of moving.

- Root-cause fix: seeds only merged/upserted, so mapping rows removed
  in the repo (duplicate losers) stayed in basalam_map forever and
  digikala_catalog.basalam_pid came only from the stale catalog seed
  + manual matches — the bot showed matched products as unmatched
  and vice versa (72 + 272 rows disagreed; 9 stale duplicate pids).
- New reconcile_catalog_map runs at startup, every 15-minute refresh
  and after catalog sync: basalam_map rows absent from the seed and
  not a final manual match are deleted; every catalog DKP row gets
  basalam_pid from basalam_map (NULL when unmapped). Manual matches
  made in the bot survive until synced to the repo overlay.

## v1.14.1 — 2026-12-20 (suggestions in-product only, javaheri_masih only)

- User correction: «نباید بخش جدید مبهم‌ها اضافه کنی. باید
  پیشنهادها در دل هر وضعیت باشه… فقط باید دکمه مبهم رو حذف کنی.
  دوما در باسلام فقط باید در جواهری مسیح بگردی. نه هیچ جای
  دیگه‌ای!»
- «🔀 مبهم‌ها» section/button/queue/skip removed entirely; old
  buttons in chat history answer that it was removed and point
  at «💡 پیشنهادهای تطبیق» inside each unmatched product's detail
  within its status list (candidates by descending match
  probability, one tap into the existing confirmation flow).
- Basalam search scope is shop javaheri_masih ONLY (vendor
  363394): catalog seed rows carry the vendor tag, foreign-shop
  rows are excluded at seed/index/query, and the live vendor
  guard on pick/link stays. Rule recorded in PROTOCOL.md.
- Mapping/catalog seeds refreshed from the repository database
  after the 2026-12-20 matching round (71 new certain matches);
  seeds now merge into the live catalog instead of wiping it.
  Suggestions prefer digikala/matching_candidates.json
  probabilities/order when available.

## v1.14.0 — 2026-12-20 (guided ambiguous matching)

- User: «مورد مبهم داشتی در ربات، وقتی کاربر دستی تطبیق‌ها رو ثبت
  می‌کنه، موارد مبهمی که بینش موندی رو پیشنهاد بده تا کاربر
  راهنمایی بشه و راحت‌تر بتونه تطبیق‌ها رو انجام بده.»
- «🔀 مبهم‌ها» in Products: unmatched products that have Basalam
  candidates, one at a time (approved first), Digikala
  photo/title/status/link + top-3 candidates with photo, full
  title, Toman price, stock, Basalam link and why each is only a
  suggestion (held by another product / equally strong options /
  similar title). «⏭ رد کن / بعدی» persists per product;
  «↩️ بازگردانی ردشده‌ها» brings them back; progress X از Y.
  Queue and candidates are ordered by match probability
  descending (seller: «به ترتیب بیشترین احتمال تطبیق»), each
  candidate showing «احتمال تطبیق: N٪» from title similarity,
  capped at 95% — never presented as certain.
- «💡 پیشنهادهای تطبیق» on every unmatched product detail; no
  candidate says so plainly and keeps manual link entry.
- Picking a candidate enters the existing confirmation flow
  unchanged (live vendor guard, explicit-tap conflict move,
  announce, repo sync, variant creation). Nothing is registered
  by a suggestion itself.
- Candidates precomputed every 15-minute refresh from the shipped
  Basalam catalog snapshot (basalam_catalog.json, 6,518 products
  from the repository database); taps only read the DB.
  Managers only (access gate + handler check).

## v1.13.1 — 2026-12-20 (procurement colors + button priority)

- User: «در فایل pdf: عنوان سفارش‌های تامین نشده رو قرمز کن. تامین
  شده رو سبز» and orders buttons reordered: تأمین‌نشده‌ها + its
  PDF first, تأمین‌شده‌ها + its PDF second, برای ارسال + open
  PDF third; procurement state beside every order detail button.
- PDFs: «سفارش‌های تأمین‌نشده» titles red, «سفارش‌های تأمین‌شده»
  green — open-orders section dividers + summary/index headings,
  separate PDF titles, section totals; per-order headings tinted
  lighter red/green inside their section.
- New «✅ تأمین‌شده‌ها» list (ship scope, ≥1 procured item,
  progress shown, newest first) for managers + non-managers.
- Detail buttons: «جزئیات <شماره> — ⏳ تأمین‌نشده / ✅ تأمین‌شده /
  ◐ ناقص (X از Y)» in every order list.

## v1.13.0 — 2026-12-20 (readability overhaul)

- User: «نحوهٔ نمایش بخش سؤال‌های مشتری هم خیلی بده. کلا داده‌ها
  تو هم تو هم رفته و اصلا خوانایی نداره. می‌خوام کلا روی خوانایی
  در متون زیاد (سفارشات زیاد، محصولات زیاد و ...) کار کنی».
- Buyer questions redesigned: one block per question (number +
  status, full product title own line, question own line,
  Shamsi date), blank-line separators, unanswered/newest first,
  header counts over ALL questions, short buttons
  «❓ سوال ۱ — <محصول>», detail in headed sections
  (کالا/متن سوال/وضعیت و تاریخ/پیش‌نویس‌ها) with Digikala link
  when DKP known (new dkp/created_at cache columns).
- Shared readability rules (handlers/format.py): item blocks +
  blank separators, label:value per line, section headings +
  divider, word-boundary truncation only (no mid-word cuts),
  page counts with grand total, bidi isolates around Latin model
  codes/ids (survive Bale conversion), caption line-boundary trim,
  digest message-length guard (<3500 chars).
- Applied to orders list/detail, products home/low-stock/status/
  detail, analytics, settlements, goal, price audit, daily
  digest (+Saturday weekly section) and both help guides.
  Features/buttons/order/access unchanged.

## v1.12.0 — 2026-12-20 (procurement-split PDFs)

- User: «از سفارش‌های تأمین‌نشده و تأمین‌شده هم بتونیم فایل pdf
  بگیریم. مثل سفارش‌های باز. با همون قالب و فونت و جزئیات» and
  the open-orders PDF split into unprocured / procured sections.
- New buttons «📄 PDF تأمین‌نشده‌ها» / «📄 PDF تأمین‌شده‌ها»
  after the open-orders PDF button (manager + non-manager, same
  access): only orders with items in that state, only those
  items, same Parastoo layout/photos/purchase+sale totals,
  newest first, empty state message instead of an empty file.
- Open-orders PDF: page 1 «فهرست تأمین‌شده و نشده» summary/index
  with per-group counts+totals, then section «سفارش‌های
  تأمین‌نشده» and section «سفارش‌های تأمین‌شده» with large
  divider headings; mixed orders appear in both with respective
  items and shown-item subtotals; grand totals kept.
- Per-order PDF unchanged (all items + status column).
  Filenames/captions name the report kind + counts + totals.

## v1.11.0 — 2026-12-20 (per-item procurement marking + newest-first orders)

- User need: after an order registers, items are procured from the
  supplier; after a procurement round new orders arrive and
  procured items must stay distinct from newly registered ones.
  Chosen: per item, managers + Milad can mark. Whole order also
  markable with one prominent button («✅ کل سفارش تأمین شد»).
- Marks live in `order_item_procurement` keyed by
  (order_id, item_key) with Tehran timestamp + who marked;
  refresh replace-all of order_items never wipes them; new items
  default «⏳ تأمین‌نشده».
- Order detail: per-item status (date + marker), whole-order
  button primary, per-item toggles (paginated pages included);
  other non-managers view-only.
- «برای ارسال» list: procurement progress «تأمین: X از Y قلم»
  + badge کامل/ناقص/تازه; new «⏳ تأمین‌نشده‌ها» filter after
  the PDF button (manager + non-manager).
- PDF (all-open + per-order): procurement column per item,
  procured/unprocured counts, unprocured purchase/sale totals.
- Orders lists + PDF sequence NEWEST → OLDEST everywhere
  (user: «الان برعکسه»); ship view no longer deadline-ascending.
- Daily digest: items procured in 24h + unprocured pending.
  No immediate announcement on marking.
- Preflight check 26: marks survive refresh, role guard,
  progress/filter/summary, PDF status/totals, newest-first.

## v1.10.2 — 2026-12-20 (orders-section button order by importance)

- User order: inside orders — 1 برای ارسال, 2 PDF سفارش‌های باز,
  3 همه, 4 پردازش, 5 مرجوع, 6 لغو.
- Manager orders home: row1 [🚚 برای ارسال] full width, row2
  [📄 گزارش PDF سفارش‌های باز] full width, row3 [همه, پردازش],
  row4 [مرجوع‌شده, لغوشده]; chips carry items + orders counts.
  Default landing view is now «برای ارسال» for managers too.
- Non-manager orders view: same order — ship chip first, PDF
  second, then detail buttons; content unchanged.
- Preflight asserts exact button order (manager + non-manager),
  counts on chips, callbacks resolve.

## v1.10.1 — 2026-12-20 (manager main-menu layout by importance)

- User order: buttons reordered by importance — 1 orders
  (most important), 2 products, 3 login code, 4 customer
  questions, 5 analytics.
- Manager reply keyboard AND inline home menu, identical:
  row1 [📦 سفارش‌ها] full width; row2 [🗂 محصولات,
  🔐 کد ورود دیجی‌کالا]; row3 [❓ سوال‌های مشتری, 📊 تحلیل‌ها];
  row4 [💡 بررسی قیمت, 💰 تسویه‌ها]; row5 [🎯 هدف فروش,
  🔄 تازه‌کردن]; row6 [➕ بیشتر].
- «➕ بیشتر» tidied to a single page with only what is not on
  the main menu (📝 درخواست فیچر, 📖 راهنما) — duplicated main
  buttons removed, all features still reachable.
- Manager guide reordered to match. Non-manager keyboard
  unchanged (🧾 سفارش‌ها + ❓ راهنما; Milad the same).
- Preflight asserts exact manager rows (reply + inline),
  more-menu has no main-menu duplicates, callbacks resolve.

## v1.10.0 — 2026-12-20 (extras cleanup: reorder deleted, price audit, weekly in Saturday digest)

- User approved: «سفارش مجدد حذف، پیشنهاد قیمت و گزارش هفتگی را
  طبق پیشنهاد اصلاح کن».
- «🛒 سفارش مجدد» deleted entirely: keyboards, /reorder,
  handlers/reorder.py, basalam_client.py, qa/refresh/text-menu
  wiring, help. Old buttons/labels/callbacks answer politely.
- «💡 پیشنهاد قیمت» → «💡 بررسی قیمت» (/priceaudit; /suggest
  alias): real audit of active mapped variants, problem items
  only, grouped below_floor (current < current Basalam x1.4),
  low_margin (current < purchase x1.2), too_high (current >
  Basalam undiscounted x2.2), paginated 5/page, counts per group,
  unmapped/mapped-uncached counted separately, margin vs
  purchase only (cached commission is a default, not real data).
  No price writes. Refresh prefetches active mapped Basalam
  prices bounded 30/round, stalest first.
- Weekly report: button + standalone Saturday 09:00 job removed;
  Saturday daily digest carries the weekly sales section (7-day
  total Rial, items, vs previous 7 days, top sellers when titled
  rows exist). Other days unchanged.
- Preflight check 25 added (25 checks).

## v1.9.7 — 2026-12-19 (daily digest instead of frequent messages)

- User: «آره حذفش کن. ولی نمی‌خواد تند به تند پیام بدی. یه بار در
  روز تمام تغییر وضعیت‌ها رو بگو. کالاهایی که جدیدا ثبت شدن. تایید
  شدن. رفتن توی بررسی و ...» — the «(مرحله اعلام موجودی فعلاً
  غیرفعال است)» parenthetical is removed everywhere.
- No immediate per-event manager messages for auto variant-queue
  enqueue, stock decisions, variant creation/blocked results or
  product status changes; all are recorded durably
  (product_status_events, stock_confirmations + new result_at
  column) and reported once in the daily 09:00 Tehran digest.
- The digest now lists, with title+DKP (first 20 per section):
  newly registered, approved, went to in-review, needs-edit/
  needs-reedit, deleted/duplicate/out-of-panel, per-status deltas
  + current counts, variants created (with Rial price), variants
  blocked grouped by reason, and the pending variant queue count.
  Zero-change day stays a short message.
- Immediate alerts unchanged: login-code, new order / order
  status, low-stock + recovery, manual-match announcement,
  release notes.

## v1.9.6 — 2026-12-19 (per-order PDF download)

- User: «برای تک تک سفارش ها علاوه بر اینکه گزارش های باز رو پی دی
  اف میده، بتونم براش فایل پی دی اف بگیرم. که داخلش تمام اقلام
  سفارش وجود داشته باشد».
- Order detail gains «📄 PDF این سفارش» below [Back, Refresh]:
  managers any status, non-managers awaiting-shipment only (same
  guard as detail; forged callback for another status gets no
  file). The PDF is that single order with EVERY item — photo,
  title + Digikala link, DKP/variant, qty, purchase (70% Basalam)
  + sale prices and line totals, order purchase/sale totals —
  same layout as its page-set in the all-open-orders PDF, large
  «سفارش <شماره>» heading opening page 1, no summary/index page.
  Filename carries the order number; caption has item count +
  sale/purchase totals. Tap acked instantly, generation in a
  thread; purchase prices filled/stored exactly like the
  all-orders PDF. reports.build_order_pdf reuses the one
  generator (single_order=True).

## v1.9.5 — 2026-12-19 (open-orders PDF: one order per page start)

- User: «هر سفارش باید شروعش در یک صفحه جدید باشه. عنوان "سفارش
  (شماره سفارش) ..." رو به صورت فونت بزرگ بنویس که مشخص باشه».
- PDF layout: page 1 is the summary (counts, grand sale/purchase
  totals) plus an order index; every order then starts on a NEW
  page under a large bold Parastoo heading «سفارش <شماره سفارش>»
  (18pt, body stays 9–10pt) with status/registered/ship-deadline/
  item-count meta line under it. A long order may flow onto
  further pages; the next order still starts fresh, so a heading
  is never orphaned at a page bottom. Item photos, purchase
  (70% Basalam) + sale prices/totals, per-order subtotals, grand
  totals at start and end, RTL and Digikala links unchanged.
  stats now carries the PDF page count; preflight asserts
  summary+orders pages on a 3-order fixture and heading size.

## v1.9.4 — 2026-12-19 (open-orders PDF: purchase price = 70% Basalam)

- User: «می‌خوام در فایل pdf، قیمت خرید هم اضافه کنی و جمعش هم در
  انتها بذاری» + «قیمت خرید که می‌شه در واقع ۷۰ درصد قیمت باسلام»
  + «این رو در دیتابیس اگه نیست، ستون جدید اضافه کن که بمونه».
- PDF: per item «قیمت خرید (۷۰٪ باسلام)» + «جمع خرید» beside
  «قیمت فروش»/«جمع فروش» (all Rial), per-order purchase/sale
  subtotals, grand purchase + grand sale totals at top and end.
  Unmapped items show «—», excluded from purchase total with a
  footer count. Parastoo font, item photos, RTL, links unchanged.
- DB: new `purchase_price_rial` column (INTEGER, Rial) on
  `products_cache` (canonical per-variant) and `order_items`
  (order snapshot the PDF reads); idempotent migration in init_db.
  Value = 70% of Basalam UNDISCOUNTED price (primary_price):
  primary_price_toman × 7, rounded to nearest 100 Rial. Recomputed
  every refresh round after the Basalam prefetch
  (db.update_purchase_prices); PDF handler fills+stores any NULL
  whose mapping resolves. Never derived from the sale price.

## v1.9.3 — 2026-12-19 (strict /variants fetch: sequential paced pages)

- Parallel page bursts reliably 429 on /variants; under v1.9.2
  strict mode that would keep products_cache stale (and the stock
  queue safely skipped) forever. Strict fetches now page
  sequentially with 0.8s pacing and 25s backoff retry on 429
  (max 3 attempts/page), still raising on any other failure.
  products_cache was healed live to the complete 353 variants;
  seq 67-73 also resolved done_existing, nothing duplicated.

## v1.9.2 — 2026-12-19 (auto-queue dedupe: never enqueue variant-having products)

- Root cause (2026-12-19 16:39): a 429 on /variants page 7 made
  _get_items return a partial list; products_cache was upserted
  with prune (341->303 rows), so the stock auto-queue saw 35
  approved products that already had variants as variant-less
  and enqueued them (seq 32-66, incl. AV01 and reference-price
  cases). All 35 were verified live and resolved with no
  duplicate created/activated (29 done_existing, 4
  blocked_existing_inactive, AV01 blocked_reference_price_pending,
  onakit blocked_reference_price_rejected).
- Fix: _get_items(strict=True) for /variants — any page failure
  (or pager beyond the 10-page cap) raises, keeping the previous
  complete products_cache; enqueue_stock_confirmations skips the
  whole round when the variants cache is missing, stale
  (>30 min), or its count disagrees with cache_meta. Candidate
  query already excluded variant DKPs and any prior decision row.
- Preflight check 24: approved+active-variant,
  approved+inactive-variant and prior-decision fixtures are never
  enqueued; stale cache skips enqueue; strict fetch raises.

## v1.9.1 — 2026-12-19 (Milad confirmation step disabled, auto variant queue)

- User: «اینکه کاربر میلاد بیاد تایید کنه رو فعلا در فلو غیرفعال
  کن. یعنی مثل قبل مستقیم تایید شد، تنوع ثبت کنه.»
- Reversible flag admins.STOCK_CONFIRMATION_ENABLED=False. Milad's
  keyboard is now «🧾 سفارش‌ها» + «❓ راهنما» (same as other
  non-managers), his help is the normal guide, stock callbacks are
  denied for everyone, and no new-item notices go to him. All
  stock code/tables stay intact; flip the flag + patch to restore.
- Auto path: catalog sync records an auto decision for approved +
  mapped + variant-less non-gem products (stock 10, beads 20,
  price Basalam undiscounted x1.7 Rial rounded 100, status
  pending_creation, decision_seq for the
  sangstone-stock-decision-sync hook -> variant creation pipeline).
  Basalam stock <=5 -> blocked_no_variant (PROTOCOL 2026-12-19; beads excluded entirely); clear title
  contradiction -> blocked_title_mismatch; both recorded only.
  Decided DKPs are never re-queued.
- Existing pending queue converted to auto decisions by
  stock_queue.convert_pending_to_auto (DKP-23170291 forced
  blocked_title_mismatch, awaiting Ekhtesasi's link confirmation).
- Preflight check 24: flag-off role/keyboard/help/gate, auto
  decision + dedupe + stock<=5 block + title-mismatch block,
  managers unchanged, admins exactly Ekhtesasi+Heydar; legacy
  Milad flow still tested with the flag monkeypatched on.

## v1.9.0 — 2026-12-19 (non-manager orders + help)

- User: «می‌خوام دکمه‌های زیر رو به میلاد و کلا کاربران جدید ربات
  اضافه کنی. یعنی غیر مدیرها بقیه این‌ها رو ببینن: از دکمه
  سفارش‌ها، برای ارسال و دانلود pdf. دکمه راهنما. البته راهنمای
  مدیر و عادی باید فرق کنه.»
- Access model: managers (Ekhtesasi TG+Bale, Heydar Bale — exactly
  two people) unchanged, full guide. Milad keeps «📦 اعلام موجودی»
  (stock-only, unchanged flow) and gains «🧾 سفارش‌ها» +
  «❓ راهنما». Every other non-manager user gets «🧾 سفارش‌ها» +
  «❓ راهنما» only.
- Non-manager orders = «برای ارسال» list only (item/order counts,
  pagination, no status chips), detail for awaiting-shipment
  orders only (all items, photos, Rial prices, Digikala links,
  one-tap back, NO Basalam button; a status change out of
  awaiting-shipment denies politely), «📄 دانلود PDF» = same
  open-orders PDF (photos, Parastoo), instant ack + thread build.
- handlers/access.py access_gate (group -1) replaces the stock
  gate: manager sections/alerts/login-code/products/matching/
  low-stock/daily-report stay managers-only; stock callbacks stay
  Milad-only; orders callbacks re-validated in the handler.
- Guides differ: manager GUIDE_TEXT unchanged; normal guide
  covers only orders-for-shipment + PDF + help (stock section
  added for Milad). /start and /help are role-aware.
- Preflight check 24 extended: keyboards per role, manager
  unchanged, stranger stock/manager callbacks denied, ship-only
  list/detail without Basalam, PDF for non-manager fixture,
  guides differ, admins exactly 2 people, Milad not admin.

## v1.8.3 — 2026-12-19 (open-orders PDF: item photos + Parastoo font)

- User: «در فایل pdf عکس اصلی هر قلم هم گذاشته بشه تا بررسی کردنش
  راحت‌تر بشه. همچنین از فونت پرستو در فایل pdf استفاده کنی. یا اگه
  نشد از وزیر متن.»
- Each item row now carries its main Digikala photo (~30 mm
  thumbnail, rightmost RTL column): cached
  `data/order_images/<variant>.jpg` first, then
  `data/digikala_images/<dkp>.jpg`, then a bounded download of the
  item's own `image_url` inside the generation thread (max 12,
  3 s each, 10 s total, saved back to the cache), else a «بدون عکس»
  placeholder — a photo problem never breaks the PDF. Stats gain
  `photos`.
- PDF font is Parastoo Print (Regular+Bold) from `fonts/`; fallback
  chain Parastoo -> Vazirmatn -> system Noto -> DejaVu, so a missing
  font file degrades the look, never the start. Parastoo carries
  Latin, so model codes render in the same face. Font files are
  never committed to GitHub (README documents the source).
- Preflight check 23 extended: fixture cached photo embedded
  (`/Subtype /Image`, stats photos=1, placeholder for the uncached
  item), embedded font label Parastoo/Vazirmatn, warm build <500 ms.

## v1.8.2 — 2026-12-19 (PDF cold-start warm-up)

- The open-orders PDF stack (reportlab + reshaper/bidi imports, 4 TTF
  font parses) costs ~660 ms cold vs ~18 ms warm. On 2026-12-19 a
  post-VM-replacement start failed preflight at 506 ms on the 500 ms
  PDF gate and only came up on systemd's auto-restart; the first user
  PDF click after every restart paid the same cold cost.
- `reports.warm_up_pdf()` now runs once in `bot._post_init` (off-loop,
  before polling, warn-only on failure), and preflight warms first,
  reports the cold cost separately, and keeps the <500 ms assert on
  the warm, user-facing build. No feature or access change.

## v1.8.1 — 2026-12-19 (stock queue mock guard)

- `enqueue_stock_confirmations` refuses to run in mock mode with
  the default fetcher: `fetch_product` returns a sample listing
  there, and a manual seed run without `DIGIKALA_MOCK_MODE=false`
  queued 36 products at the mock price (caught and re-seeded with
  live Basalam prices before activation; mock cache rows removed).

## v1.8.0 — 2026-12-19 (restricted stock-confirmation role)

- **User (2026-12-19):** a new user who, after a product is
  approved on Digikala and before its variant is created, confirms
  stock one product at a time (default 10, +/- buttons and typed
  Persian/English digits), may correct the price, sees photo /
  title / Digikala link / sale price, and whose access is ONLY
  that one button. The user is Milad (Bale @milad_adrapana,
  chat <chat-id>) — NOT an admin; managers stay exactly two
  people (Ekhtesasi + Heydar, 3 chats), asserted in preflight.
- **Role:** `admins.STOCK_USERS = (("bale", <chat-id>),)`, disjoint
  from `ADMIN_CHATS`. `handlers/stock.py` + a group -1 gate in
  bot.py stop every other update from a stock chat (commands,
  menus, callbacks, voice, text) with the one-button keyboard;
  /start and /help are a minimal welcome. Managers keep every
  feature; strangers unchanged. To change the stock user: they
  /start once, edit one `STOCK_USERS` line, ship a patch release.
- **Queue:** `stock_confirmations` filled every 15-min refresh
  after the catalog sync (`stock_queue.py`): approved + in-panel +
  Basalam-mapped + no variant + not a single gem/decorative stone
  (نگین / سنگ زینتی title heuristic); proposed price = Basalam
  undiscounted x1.7 Rial rounded to 100; unreadable Basalam price
  or wrong vendor = not queued, retried next round (bounded
  fetches). New queue entries notify the stock user once per
  round, batched.
- **One-by-one card:** photo (Digikala cache), title, DKP,
  clickable Digikala + Basalam links, price Rial + Toman,
  progress «محصول N از M», stock default 10 with ➖/➕ (±1, ±5),
  typed stock (Persian/Arabic/English digits, separators stripped;
  0 = no-stock decision), «✏️ اصلاح قیمت» typed Rial price with
  validation, «✅ تایید موجودی» / «❌ موجودی ندارم» / «⏭ بعدی»
  (skip requeues to the end); next product immediately, empty
  queue = «🎉 همه محصولات اعلام موجودی شدند». Flow state in
  `stock_flow_state` (restart-safe).
- **Decisions:** recorded with monotonic `decision_seq`, appended
  to `data/stock_decisions.jsonl`, announced to the 3 managers;
  hook `sangstone-stock-decision-sync` (60s, script in `hooks/`)
  hands each decision to the main agent to create the variant with
  the confirmed stock/price under the confirmed rules — the bot
  itself never writes to Digikala. Queue counts show on the
  managers' Products home.
- Preflight check 24 (role isolation incl. Milad-not-admin,
  seeding criteria, card/buttons/typed input/price edit, skip,
  persistence, announce recipients, Bale rendering, speed) +
  smoke assertions.

## v1.7.0 — 2026-12-19 (daily status report + open-orders PDF)

- **User (2026-12-19):** «می‌خوام دو تا فیچر به ربات اضافه کنی: ۱ در
  ساعت ۹ صبح هر روز تغییرات استاتوس محصول رو گزارش کنه. مثلا ۵ تا
  به تایید شده ها اضافه شد. ۱۰ تا محصول جدید ثبت شد و .... ۲ بشه
  از ربات یه گزارش از تمام سفارش‌های باز (تمام اقلام به تفکیک
  سفارش) رو گرفت. مثلا در قالب فایل pdf.»
- **Daily 09:00 Tehran product-status report** to all 3 managers:
  new products registered, per-status deltas vs yesterday's
  snapshot («تایید شده: ۵ تا بیشتر شد»), main status transitions,
  current counts per status; zero-change days still report.
  `product_status_events` is written by every 15-min catalog sync
  (first-seen = old NULL; absent-from-panel = not_in_panel);
  `product_status_snapshots` is taken at report time and seeded
  once at first startup as the baseline, so the first report
  (tomorrow 09:00) already has real deltas — deploy day itself
  sends nothing. Once per Tehran day via the notifications_log
  marker; a 15-min catch-up tick sends it same-day if the bot was
  down at 09:00.
- **Open-orders PDF:** «📄 گزارش PDF سفارش‌های باز» button in the
  orders list (both platforms, managers only) sends a Persian RTL
  PDF (`reports.py`, reportlab + arabic-reshaper + python-bidi,
  system Noto Sans Arabic + DejaVu for Latin model codes/DKP) of
  ALL open orders (OPEN_STATUSES) grouped by order with EVERY
  item: linked title, DKP/variant, quantity, unit price and line
  total in Rial, ship deadline, order total, grand total and
  orders+items counts. Tap acks instantly; PDF builds in a thread.
  No open orders -> «سفارش بازی نیست» message, no empty file.
  BaleBot converts the document caption to Bale Markdown.
- **Tests:** preflight check 23 (report text deltas/new/
  transitions/zero-change/first-run, sync events, baseline seed,
  once-per-day to exactly the 3 manager chats, baseline-day
  silence, PDF %PDF + stats + Digikala link + <500ms, button,
  Bale caption) + smoke v1.7.0 block. reportlab added to
  requirements.txt (installed in the shared venv; fonts are system
  fonts, never committed).

## v1.6.4 — 2026-12-18 (fix Digikala link on Bale)

- **User (2026-12-18 23:38, Bale screenshot DKP-786457):**
  «مشاهده در دیجی‌کالا رو ببین. اصلا لینک نیست.»
- **Root cause:** the detail link line was built with `kv()`,
  which HTML-escapes its value — the `<a href>` tag became
  `&lt;a href=&quot;…`, Telegram showed it literally and Bale
  stripped it to plain untappable text. Order-item links and
  raw Basalam URLs were unaffected (not built via `kv()`).
- **Fix:** new `handlers.format.kv_html()` for trusted handler-
  built HTML; the Digikala link is a real anchor again (HTML on
  Telegram, `[text](url)` Markdown on Bale via the existing
  converter), plus a «🌐 مشاهده در دیجی‌کالا» URL button under
  the detail so it is tappable on both platforms regardless of
  caption-link rendering. Ghost/draft products still get no link.
- **Tests:** smoke + preflight assert the unescaped anchor, the
  Bale Markdown form, the URL button and the caption cap.

## v1.6.3 — 2026-12-18 (hide not-in-panel products, everything syncs every 15 min)

- **User (2026-12-18 23:23-23:28):** «دکمه ثبت لینک رو چرا
  برداشتی؟؟؟؟؟» then «مگه اطلاعات رو به‌روز نمی‌خونی؟ خب اگه تو
  پنل نیست اصلا نباید نمایش داده بشه» and «همین ۱۵ دقیقه یکبار که
  به‌روز می‌کنی، همه چی رو به‌روز کن» (no separate daily job).
- **Ghost products hidden entirely:** the 18 verified not-in-panel
  rows no longer display anywhere (lists, filters, counts —
  approved 201→183, approved unmatched 39→21 on the snapshot);
  `digikala_catalog.not_in_panel` flag, rows kept in DB. Every
  displayed unmatched product has «🔗 ثبت لینک باسلام».
- **Catalog freshness sync** (`catalog_sync.py`): EVERY 15-minute
  data_refresh round, from GET /products/seller (paced pages;
  partial/429 scans hide nothing) — fresh titles/statuses
  (moderation_status mapped, verified vs snapshot), new products
  added, rows absent from a complete scan hidden, drafts exempt,
  manual matches never overwritten. Products home shows «آخرین
  همگام‌سازی با پنل: <Shamsi datetime>».
- **Everything every 15 minutes:** the existing data_refresh
  round now also does seed re-checks + catalog sync + image URLs
  alongside orders/history, variants, Basalam prefetch, questions,
  settlements, etc. No 03:00 job.

## v1.6.2 — 2026-12-18 (ghost products marked, wrong link removed)

- **Verified live in the seller panel** (2026-12-18 22:22-22:31
  Tehran, read-only): the 18 imageless approved-unmatched DKPs
  (22055559..22056093) do not exist in the Sangestoon panel —
  code search in completed products 0 for each (control
  DKP-22057282 found), edit pages redirect not_owner, variant
  search 0. Stale catalog rows; their public DKP now belongs to
  other sellers, so the v1.6.1 Digikala link pointed to the
  wrong product and no photo exists to show.
- **Bot:** `ghost_products.json` seed (18 DKPs + source note).
  Ghost detail: NO Digikala link, no photo fetch attempt, no
  register-link button, note «این کالا در پنل فروشنده پیدا نشد؛
  احتمالاً رکورد قدیمی است». Unmatched list rows marked «در پنل
  نیست»; Products home summary notes the 18 old records inside
  the approved count. Catalog counts/rows unchanged in the bot —
  the shared repo database owns the status correction
  (accounts/muse-main/ghost-products-2026-12-18.md).

## v1.6.1 — 2026-12-18 (photo fallback + Digikala link in detail)

- **Root cause (18 imageless approved):** DKP-22055559..22056093
  are approved in the panel snapshot but have no variant, so
  GET /products/seller omits them; and their public DKP now belongs
  to unrelated products (phone covers, socks, posters; 3 inactive)
  — verified live via api.digikala.com/product/v1/products/<dkp>/
  (working public route, needs Referer). A DKP photo fetch would
  show a WRONG product, so it is refused.
- **Fix:** public-API fallback for catalog products missing a
  seller image URL, accepted only when the public title matches
  the catalog title (`titles_match`); bounded fill (≤25) inside
  the 6h URL sync + on-demand in detail. All 18 fail verification
  and keep «عکس کالا در دسترس نیست» — their real photo exists
  only in the seller panel UI.
- **Detail link:** user: «لینک محصول در دیجی‌کالا هم اضافه کن
  بهش.» Products detail shows the Digikala product link for every
  DKP product (matched + unmatched); drafts get none.

## v1.6.0 — 2026-12-18 (Digikala photo in product detail)

- **Feature:** user: «برای تطبیق نشده‌ها عکسش کالای ثبت شده در
  دیجی‌کالا هم بذار تا بشه تطبیق داد.» The Products detail screen
  now shows the Digikala product photo (all products; unmatched is
  the priority use case) so admins can match visually.
- **Image source (verified live 2026-12-18):** public routes fail
  from this VM (api.digikala.com/v1/product/<dkp>/ 404, /v2 403,
  www page is a JS shell, no og:image). Seller Open API
  GET /products/seller `image_src` (dkstatics-public) covers 2,126
  rows — needs_edit 1642/1642, in_review 120/120, duplicate/deleted
  100%, approved 183/201 (21 of 39 approved-unmatched; the 18
  missing are old approved catalog-join rows and honestly show
  «عکس کالا در دسترس نیست»). Thumb upsizes to 800x800/q85 like
  order images (DKP-22056166 verified: 200 JPEG, 47,941 bytes).
- **Design:** `digikala_images.py` + `digikala_image_urls` table
  (survives catalog reseed). URL sync (43 paced pages) at most
  every 6h inside data_refresh; bounded prefetch of unmatched
  photos (approved → in-review → needs-edit, ≤10 downloads/round,
  stop after 3 consecutive failures, 800-file/80MB LRU cap) into
  data/digikala_images/<dkp>.jpg. Detail tap: cached photo instant
  with the detail text as caption (≤900 chars) + existing buttons;
  cache miss with a known URL acks «در حال دریافت عکس کالا…» and
  fetches async, replacing the ack; failure/no-URL/draft show the
  text detail + honest note. Handler never blocks on a download.
- Smoke + preflight check 21: cached photo, ack+async replace,
  failure/no-URL/draft notes, prefetch priority+bound, URL-sync
  staleness guard, guide updated.

## v1.5.2 — 2026-12-18 (order items pagination)

- **Bug:** user: «بعضی از سفارش‌ها، اقلام زیادی دارن. اون‌ها در
  یک پیام جا نمی‌شن. این رو مدیریت کن.» Many-item order detail
  dropped item lines/links from the <900-char caption and photos
  beyond the 10-photo album cap.
- **Fix:** order-detail items paginate 5 per page
  (`ITEM_PAGE_SIZE`, Design C cap). Each page: album of that
  page's cached photos (single-photo/text fallbacks unchanged),
  caption with order header + item range («قلم‌های ۶ تا ۱۰ از
  ۲۳», page indicator) + per-item title/qty/price/Digikala link
  for that page only — caption trimming now only drops timeline
  then shortens titles, never item lines. Buttons message:
  item-page nav (RTL «قلم‌های قبلی ▶» / «◀ قلم‌های بعدی», hidden
  at ends, callback `orders:items:<id>:<page>`), per-item Basalam
  buttons with global indices, Back/Refresh/Home unchanged;
  one-tap Back (album cleanup) preserved from any item page.
  Refresh-reopen keeps the current item page (remembered view
  page); out-of-range pages clamp. Basalam-info Back returns to
  the item's page. Single-page orders unchanged, no nav buttons.
- Smoke: 23-item order → 5 pages (5/5/5/5/3), every item
  reachable with photo+link, nav ends, refresh keeps page,
  clamp, one-tap Back from page 3, Bale Markdown links,
  single-page unchanged. Preflight check 14 extended.

## v1.5.1 — 2026-12-18 (link matching survives restarts)

- **Bug:** a VM replacement restarted the bot at ~21:38 Tehran
  while the owner was registering a Basalam link in Products;
  the in-memory ConversationHandler state died with the process,
  manual_matches stayed empty and the approved unmatched count
  stayed 39 — the registration silently never saved.
- **Fix:** flow state persists in `pending_link_flows`
  (chat_key/platform/chat_id/dkp/draft_id/basalam_pid/stage/
  created_at/expires_at; awaiting_link / awaiting_confirm, 5-min
  expiry refreshed per transition). Handlers read state from the
  DB, and DB-backed fallback handlers claim the link text and
  confirm/move/cancel callbacks (plus /cancel) when no live
  conversation exists, so both stages resume after a restart on
  Telegram and Bale. Expired/orphan confirm or cancel answers
  «این درخواست منقضی شده؛ از بخش محصولات دوباره لینک را ثبت کن»
  instead of silence. Successful confirm deletes the pending row;
  manual_matches/catalog/basalam_map/jsonl writes unchanged.
- **Announcement:** every registered match (incl. move/re-match)
  is announced to all admin chats except the matcher's own:
  «✅ تطبیق ثبت شد» / «✅ تطبیق جابه‌جا شد» + Digikala title +
  DKP/draft id + Basalam title/link + who registered it
  (name/platform) + remaining unmatched in that status, Persian
  digits. Notify failure is logged and never rolls back the match.
- Smoke: restart simulation at both stages (fresh context, empty
  user_data), move + announcement, expired link/confirm, orphan
  confirm, orphan cancel, notify-failure keeps match. Preflight
  products check extended (still 21 checks).
- **Orders Back fix (same version, user report 21:49):** «وقتی
  سفارش‌ها هستی باید دو بار بازگشت رو بزنی تا برگرده». Root
  cause: the list callback always `edit_message_text`, which is
  rejected on a single-photo detail message (tap looked dead),
  and from an album detail it only turned the buttons message
  into the list while the album stayed above it. `_show_orders_list`
  is now photo-aware (delete photo → send list) and album message
  ids are tracked in user_data so Back/Home delete the album in
  the same tap. Regression tests: album Back → filtered list in
  one tap, list → Home one tap, single-photo Back → list.
- **Order item Digikala links (same version, user report 21:54):**
  «وقتی اقلام یه سفارش رو می‌خوام ببینم لینک دیجی‌کالاش وجود
  نداره». Every item line in the detail card/caption now carries
  `https://www.digikala.com/product/dkp-<DKP>/` (DKP joined from
  `products_cache` by variant id in `list_order_items`; single-item
  orders fall back to the aggregate variant; unknown DKP → link
  omitted, never guessed). Caption budget <900 chars: timeline
  dropped first, then titles trimmed so links survive, then item
  lines dropped with a remainder note. Bale renders the HTML
  anchor as a Markdown link via the existing conversion.

## v1.5.0 — 2026-12-18 (low-stock alert below 3)

- **Feature:** user asked «وقتی تعداد موجودی‌های دیجی‌کالا کمتر از
  ۳ تا شد، هشدار ثبت کنه و در ربات پیام ارسال کنه». Each refresh
  round now evaluates active variants against threshold 3
  (2/1/0 alerts; exactly 3 does not; inactive never alerts —
  `active` parsed from /variants into a new products_cache column).
- **State:** `low_stock_alerts` records one row per variant;
  crossing below 3 opens it and sends ONE batched
  «⚠️ هشدار موجودی کم» message to all three admin chats (title,
  DKP, current stock, Rial price, cached Basalam stock when the
  counterpart is mapped). Staying low never repeats; stock back
  at >=3 (or deactivation) resolves the row, re-arms the alert
  and sends a batched «✅ موجودی برگشت». Variants absent from a
  partial fetch are untouched. Pre-existing low stock alerts once
  on the first round after deploy.
- **Surface:** Products home shows «⚠️ موجودی کم (کمتر از ۳) • N»
  when N>0, opening a worst-first list that links into each
  product's detail. /start guide mentions the alert.
- Smoke: threshold crossing 5→2 alerts once, still-2 no repeat,
  exactly-3 no alert, inactive low no alert, batching, resolve +
  re-arm, home/list views. Preflight check 21 added.

## v1.4.3 — 2026-12-18 (order detail shows all item photos)

- **Bug:** user reported «عکس فقط یک قلم کالا رو نمایش می‌ده. تمام
  قلم‌ها رو باید نمایش بده.» Multi-item order detail showed only
  the aggregate row's first-item photo (v1.2.2 single-photo path).
- **Fix:** detail resolves one cached photo per order item and
  sends them as an album (`sendMediaGroup`, 2–10 media — supported
  by Telegram and by Bale's tapi.bale.ai) with the full detail card
  as the first photo's caption (≤900 chars, trimmed as before);
  inline buttons ride on a short follow-up text message because
  media groups cannot carry a keyboard. Album-send failure falls
  back to sequential photos. Exactly one cached photo keeps the
  v1.2.2 single-photo detail; zero keeps the text detail. Items
  whose photo is not cached yet are counted in a caption note
  («عکس N قلم در حال آماده‌سازی است») and photos beyond the
  10-album cap are noted too. Single-item orders unchanged.
- **Prefetch:** the background image pass now downloads one photo
  per distinct item variant across `order_items` (item image_url →
  order row → products_cache fallback), not only each order's
  first variant; cache caps raised to 120 files / 40 MB.
- **Bale:** `BaleBot.send_media_group` converts album captions
  HTML → Bale Markdown and drops parse_mode (items rebuilt —
  PTB InputMedia is immutable).
- Smoke: 2-item album + keyboard follow-up, /order album,
  missing-photo note, album cap, Bale caption conversion.
  Preflight check 14 extended with the album transitions.

## v1.4.2 — 2026-12-18 (orders count fix: Digikala counts items)

- **Bug:** user reported «تعداد سفارش‌ها در دیجی‌کالا حدود ۱۰ تاست اما
  در ربات ۴ تا نشون می‌ده». Root cause verified live: `/orders` and
  `/orders/history` return ITEMS, not orders — 10 open items across
  4 orders (order 396147327 alone has 7 items), 33 history items
  across 18 orders. The refresh deduped by `order_id`, keeping one
  item per order: chip showed «برای ارسال • ۴», multi-item order
  detail showed a single item and a single-item amount.
- **Fix:** refresh groups items per order. `orders` keeps one
  aggregate row (amount/quantity summed, new `item_count` column);
  new `order_items` table stores every item. Filter chips and key
  lines count items like the panel («۱۰ قلم در ۴ سفارش برای ارسال»);
  pagination still counts orders. List rows mark multi-item orders
  («۷ قلم»); detail lists all items with per-item Basalam buttons;
  new-order alert includes the extra-item count and total amount.
- Mock open set is now 3 items across 2 orders so grouping is
  exercised in smoke/preflight.

## v1.4.1 — 2026-12-18 (Heydar co-manager: full access to all features)

- **Access:** Ekhtesasi ruled «هر دو مدیر هستیم» — Heydar is
  co-manager. A single hardcoded admin allowlist (`admins.py`:
  owner Telegram <chat-id>, owner Bale <chat-id>, Heydar Bale
  <chat-id>; never read from the users table) now gates every
  restricted flow: the «🗂 محصولات» section (browse/filters/
  detail/Basalam-link matching incl. change-link and the order
  not-found entry point) and the login-code send flow (request,
  manual send, confirm destination, fallback confirm). Anyone
  else still gets the polite refusal. Heydar's access is on Bale
  only — he has no Telegram chat with the bot, and a future
  Telegram id is not auto-added.
- **Login-code routing:** a tap notifies the other admin chats
  (never the requester's own chat; a stranger's tap notifies all
  three). Recipient/fallback set unchanged (the three admin
  chats); single-use, expiry and no-code-storage rules unchanged.
  Matches in Products record who made them
  (`manual_matches.matched_by_platform/chat_id`).
- **Alerts:** order alerts, scheduled alerts and the code-arrival
  alert go to the three admin chats (previously order/scheduled
  alerts went to every registered user). Release announcements
  now go to all three admin chats, Heydar included.

## v1.4.0 — 2026-12-18 (Products section + manual Basalam-link matching)

- **Feature:** new «🗂 محصولات» section (main reply keyboard, inline
  home menu, /products), owner-only. It browses all 2,394 registered
  Digikala products by their exact panel status (تایید شده / در حال
  بررسی / نیاز به ویرایش / نیاز به ویرایش مجدد / تکمیل‌نشده / کالای
  تکراری / حذف شده) with per-status unmatched counts, and lists only
  the products with no Digikala↔Basalam match (443 at ship time),
  5 per page.
- **Manual matching:** from a product (or the order-detail
  not-found message) the owner sends the Basalam link (or bare pid;
  Persian digits normalized). The bot fetches the listing live,
  blocks non-javaheri_masih shops, shows a confirm card
  (photo/title/Toman price/stock/shop), and on confirm writes the
  match to `manual_matches` + `digikala_catalog` + `basalam_map` at
  once — the order-detail Basalam button resolves immediately — and
  appends one JSON line to `data/manual_matches.jsonl` for sync into
  the repo matching overlay. A pid already matched elsewhere is a
  conflict card with an explicit move button; nothing is stolen
  silently. «کالای بعدی» continues sequential matching.
- **Catalog seed:** `digikala_catalog.json` (2,394 rows) seeded
  idempotently by file hash; manual matches are re-applied over both
  seeds on startup, so reseeds never wipe them.

## v1.3.2 — 2026-12-18 (Basalam mapping seed refresh, final matching)

- **Data refresh:** regenerated `basalam_map.json` from the shared
  product-import database after matching completed for all 2,394
  registered products (1,951 mapped). The seed now carries 1678
  DKP rows (was 1643), so the order-detail «🛍 اطلاعات در باسلام»
  button resolves more products. No handler or lookup logic changed.

## v1.3.1 — 2026-12-18 (Basalam mapping seed refresh)

- **Data refresh:** regenerated `basalam_map.json` from the shared
  product-import database after matching batches 3–9. The seed now
  carries 1643 DKP rows (was 1015), so the order-detail
  «🛍 اطلاعات در باسلام» button resolves substantially more
  products. No handler or lookup logic changed.

## v1.3.0 — 2026-12-18 (Basalam info button in order detail)

- **Feature:** order detail now carries «🛍 اطلاعات در باسلام» in its
  own row below [Back, Refresh] and above [Home]. It sends a new
  message with the Basalam listing photo, title, Toman price
  (pre-discount price when discounted), stock and product link,
  with Back-to-order + Home buttons.
- **Mapping:** variant -> Digikala DKP (`/variants` `product_id`,
  now stored in `products_cache.dkp`) -> Basalam pid via the shipped
  `basalam_map.json` seed (1015 DKP rows generated from the shared
  product-import database, seeded idempotently by file hash).
  Exact normalized-title match is the only fallback and only when it
  yields one distinct pid; unmapped products plainly show
  «معادل این کالا در باسلام پیدا نشد.» — never a guess.
- **Live read:** public Basalam product endpoint (no auth, read-only);
  Rial prices are shown in Toman as Basalam displays them, while
  Digikala amounts stay Rial. Listing + photo are cached in
  `basalam_cache` / `data/basalam_images/` and prefetched in the
  background refresh for distinct open-order variants, so taps
  answer instantly; stale/missing entries fetch on demand.
- **Tests:** smoke section + preflight check «basalam info v1.3.0»
  (button placement, resolver chain + title fallback + unmapped,
  payload parsing, caption/discount, mocked handler photo path);
  500 ms speed gate still passes.

## v1.2.8 — 2026-12-09 (Owner's own login-code tap registers a request)

- **Bug fixed:** the owner's own tap on «🔐 کد ورود دیجی‌کالا» never
  registered a pending request (v1.2.3 rule), so when the owner
  tapped it to get a code for his own Digikala login, no DB row was
  created, the hook saw nothing, and no code ever arrived (reported
  by the user 2026-12-09 00:55). An owner tap now registers the
  owner as the requester — but only when no LIVE pending request
  from a non-owner exists, so an owner checking Gmail can never wipe
  someone else's pending request; with one live, the owner tap
  registers nothing and the owner just sees the manual-send UI.
- **Implementation:** `handlers/logincode.py` (`logincode_command`
  only) — the live-other check (`get_pending_login_code_request` +
  expiry + `is_owner`) runs before the same
  `add_login_code_request` path (metadata only, 10-minute expiry);
  no owner notification is sent for a self-request (the owner is the
  requester). The in-chat reply tells the owner plainly the code is
  on its way. Fallback recipients, the manual send flow, claim /
  resolve, and the 10-minute expiry are unchanged; email only, no
  SMS path. Module doc comment updated (forwarding + automatic-send
  sections, incl. the 2026-12-09 00:50 arrangement that the main
  agent does the Gmail read on every request).
- **Tests:** smoke test (v1.2.3 section) gains (h) owner tap
  registers the owner + reply promises the code + no self
  notification, and (i) owner tap with a live non-owner request
  registers nothing and leaves the other request untouched; the
  stale "(a) owner tap never registers" comment is corrected.

## v1.2.7 — 2026-12-09 (Login-code arrival alert to all bot users)

- **User decision 2026-12-09 00:05 («هشدار رو به همه ارسال کن»):
  the "code arrived" alert now goes to ALL bot users** — owner
  Telegram <chat-id>, owner Bale <chat-id>, Heydar Bale <chat-id>.
- **Bug fixed (two layers):** (1) recipients — `check_and_alert`
  picked the first user per platform from the users table, and by
  numeric-id order the first Bale row was Heydar, so the owner Bale
  chat got nothing; (2) wiring — the whole `check_and_alert` path
  was dead code (nothing called it; the /logincode handler replied
  only in the triggering chat), so nobody reliably got a broadcast
  alert at all.
- **Implementation:** new `login_code_watcher.send_arrival_alert`
  broadcasts sender + Shamsi time only (never code digits) to the
  SAME hardcoded `FALLBACK_RECIPIENTS` as the v1.2.3/v1.2.5
  code-forwarding fallback (lazy import — handlers.logincode
  imports the watcher at top level, so a top-level import would be
  circular); the users table is never read (open registry — a query
  would alert any future stranger). The handler calls it
  best-effort after its in-chat reply; `check_and_alert` uses it
  too. The watcher also applies the `_safe_sender` fix (bare
  escaped email, no raw «Name <addr>» — v1.1.1 audit H4+M15).
  Stale docstrings claiming the handler calls `login_code_watch`
  were corrected. Seen-marking on send failure is deliberately
  unchanged (a failed alert is lost, not retried — pre-existing
  behaviour, flagged not silently changed).
- **Announcement style rule (user instruction 2026-12-09 00:09):**
  release notes in the bot are short product announcements — one
  or two lines of what is new, Shamsi dated — never a work report
  ("I did X / verified Y"), never a reply to the user's message;
  no preflight counts, no PIDs, no report tone. Recorded in README
  ("نسخه‌بندی و بازگشت") and applied to the v1.2.7 announcement.
- Preflight still 18 checks — check 15 extended with sub-test (k)
  "arrival alert recipients" (all 3 recipients, exact alert text,
  stranger rows change nothing, dry-run, dedup, constant identity).
  Smoke watcher section extended the same way. Speed KPI 500 ms
  still holds.

## v1.2.6 — 2026-12-08 (Login-code automatic send + one-tap button)

- **User request 2026-12-08 23:56: (1) when someone requests a login
  code in the bot, Muse itself opens the browser, reads the code, and
  sends it to all bot users — without the owner typing it; (2) make
  the get-code button more accessible.**
- **Automatic send:** a hook (`hooks/sangstone-logincode-watch.sh`,
  poll 30 s) watches ONLY the bot's local DB table
  `login_code_requests` for a fresh pending request — it never touches
  Gmail (the 2026-12-07 no-automatic-Gmail-polling decision still
  stands; the trigger is the in-bot tap only). On a new request it
  wakes a worker agent (instruction in
  `hooks/LOGINCODE_AUTO_WORKER.md`), which atomically claims the
  request, reads the code from the Gmail WEB UI in the live browser
  (mail.google.com — the Gmail API connector redacts the digits, so
  only the browser can see them), and sends it once to the requester
  with `tools/send_bot_message.py`. The code lives only in the
  worker's memory and in the single `--text` argument of the send
  call — never in the DB, logs, files, snapshots, or reports.
  Single-use via the atomic claim; unknown send outcome is never
  retried with the same code. On any failure the worker notifies the
  requester + owner plainly and the v1.2.3 manual flow (owner types
  the code) remains the fallback.
- **One-tap button:** «🔐 کد ورود دیجی‌کالا» is now row 2, full width,
  of the main reply keyboard and of the inline home menu (was 4 taps:
  بیشتر → بعدی → بعدی → logincode; now 1 tap from /start, on both
  Telegram and Bale). Orders stays row 1. The «➕ بیشتر» p.3 entry
  stays as a secondary route. No dispatch change — the label was
  already wired in `handlers/text_menu.py:35`.
- **Not verified in preflight:** the browser read itself (no browser
  in preflight) — it is verified by the REQUIRED live end-to-end test
  after deploy: a real panel sign-in from the browser task, code
  delivered in the bot, login completed with that code. Until that
  test passes, the automatic flow must not be claimed as working.
- **Unchanged:** on-demand only, voice ON HOLD, no removed feature
  re-added, Shamsi everywhere, DB-first replies, design B, charts
  v1.1.5, orders filter v1.2.0, images v1.2.2, price units Rial v1.2.4,
  500 ms handler KPI.

## v1.2.5 — 2026-12-08 (Login-code fallback: add Heydar on Bale)

- **User decision 2026-12-08 23:54: the login-code fallback must reach
  Heydar too, on both Telegram and Bale.** Verified from the users
  table: Heydar exists ONLY on Bale (<chat-id>, username
  mjavadmasoumi) — there is NO Telegram row for him, because he never
  sent /start to @sangstonebot on Telegram, and Telegram forbids
  messaging a user who never started the bot. So the honest scope is:
  fallback now reaches Heydar on Bale; a Telegram copy to him is
  impossible until he starts the bot there, and the bot says so
  plainly instead of claiming it was sent.
- **Change is recipient-set only:** new hardcoded constant
  `FALLBACK_RECIPIENTS` in `handlers/logincode.py` — (telegram,
  <chat-id>), (bale, <chat-id>), (bale, <chat-id>). The owner set
  `OWNER_CHATS` is unchanged and still gates who may enter/confirm a
  code; Heydar is a fallback recipient only, never an owner. The set
  is hardcoded on purpose — the users table is an open registry
  (every /start adds a row), so a table query would leak login codes
  to any future stranger who starts the bot. If Heydar later starts
  the Telegram bot, his new chat id is NOT auto-added; adding it is
  a deliberate one-line patch.
- **Delivery:** fallback now sends via `notify_all` (owner chats) +
  a separate `send_bale` to Heydar; delivered = ANY of the three
  landed. If Heydar's Bale copy fails while the code was delivered,
  the owner sees «⚠️ به بله حیدر نرسید؛ کد به دو چت مدیر رسید.» in
  the confirmation. The confirm screen now lists the three
  destinations and the Telegram limitation; the delivery receipt
  names them too. Specific-requester path, TTLs, atomic claim,
  single-use, and the no-storage/no-logging of codes are unchanged.
- **Regression guard:** preflight check 15 now asserts
  `FALLBACK_RECIPIENTS` exactly, drives the fallback (Telegram
  [<chat-id>], Bale {<chat-id>, <chat-id>}), proves the fallback
  ignores the users table (stranger + fake-Heydar-Telegram rows
  inserted, destinations unchanged), asserts the confirm text names
  Heydar and the Telegram limitation, and asserts Heydar is not
  owner-gated (send entry refused). Smoke test mirrors the same.
  Preflight still 17 checks.

## v1.2.4 — 2026-12-08 (Price units: Rial, not Toman)

- **User report 2026-12-08 23:44: price units are wrong — Digikala
  amounts are Rial, but the bot labelled them Toman.** Root cause:
  `utils.py:302 fmt_toman()` rendered every amount as
  `f"{fa_num(amount)} تومان"` with no /10 conversion anywhere, so raw
  Rial amounts were displayed with a Toman label — a uniform 10x
  overstatement on every price in the bot. The design doc even recorded
  the intent ("Money: Toman on screen, Rial in storage") but the
  conversion was never implemented.
- **Fix is label-only, no numeric change:** `fmt_toman` renamed to
  `fmt_rial`, now emitting `«ریال»` (43 occurrences renamed across 10
  files: orders, settlements/invoices, sales analysis, forecast,
  suggestions, goal, scheduler alerts/weekly report, voice Q&A).
  Every Digikala-sourced amount (orders `total_price`/`unit_price`,
  settlements `invoice_total_amount`, sales-history sums, variant
  `price_sale`/`cash_selling_price`, computed profit/forecast) is Rial
  and is now labelled ریال. Charts: y-axis `Amount (Toman)` →
  `Amount (Rial)` in both `sales_chart` and `forecast_chart` (English,
  per the chart-language rule). No amount is divided by 10 anywhere.
- **Goal target — the one ambiguous amount:** `/goal` is the only
  place the user types a price, and its prompts stated no unit at all,
  so stored goals are unit-less and their intended unit is unknowable.
  No silent conversion was applied (no guessing): the prompts now say
  ریال explicitly (`مثال: /goal 50000000 ریال`), `parse_price` strips
  «ریال» (and keeps stripping «تومان» as a backward-compatible alias,
  taken at face value as Rial, documented in the docstring), and stored
  goals are relabelled as Rial. If a goal was entered thinking Toman,
  it should be re-entered — flagged here, not silently reinterpreted.
- **Not displayed, not changed:** Basalam prices are never shown by
  the bot; returns/search-ads/shipping-cost amounts never reach a
  label. Historical CHANGELOG/README/DEPLOY_REPORT entries keep
  «Toman» as history; only live user-facing strings changed.
  `UI_DESIGN_VARIANTS.md` money rule updated to "Rial on screen,
  Rial in storage".
- **Regression guard:** preflight check 16 «price units Rial» —
  `fmt_rial` emits ریال, `parse_price` accepts ریال + legacy تومان,
  and a source scan fails if any live code file carries a Toman label
  (pattern ` تومان["'<`). Smoke test asserts the same plus the legacy
  alias. Preflight now 17 checks.

## v1.2.3 — 2026-12-08 (Login-code forwarding: enter the code in the bot, it reaches the requester)

- **User request 2026-12-08 23:32: when a Digikala login code arrives,
  the user enters the code IN THE BOT and it is sent to the person who
  requested the code.** The bot CANNOT tell who requested a code from
  the email — the email carries only metadata (id, date, subject,
  sender), no requester identity. The requester is therefore the bot
  user who tapped the login-code request IN THE BOT (the update carries
  their chat id). Flow: any bot user taps `/logincode` (or the «🔐 کد
  ورود دیجی‌کالا» button) → the bot records a pending request
  (requester chat id + platform + time + 10-minute expiry) AND
  forwards a notification to the owner chats (Telegram <chat-id>,
  Bale <chat-id>) saying who requested and when. The owner taps
  «📤 ارسال کد» on the result card, confirms the destination, types
  the code, and the bot delivers it ONCE to the recorded requester's
  chat. If the requester is the owner themself, the bot says so
  plainly instead of sending a redundant copy. If no pending request
  exists or it expired, the code is rejected with a clear reply.
- **Fallback (user instruction 2026-12-08 23:38):** if no specific
  pending requester can be identified, the code goes to ALL bot users
  — and "all" means ONLY the two owner chats (Telegram <chat-id>,
  Bale <chat-id>), never the whole users table (Bale <chat-id> حیدر
  and any future unknown user are NOT included) and never strangers.
  The fallback is used only when no specific requester exists, only
  after the owner explicitly confirms it on the confirm screen, and
  the bot's reply says so. An expired specific request is NEVER
  silently switched to the fallback at confirm time — the owner must
  start again and confirm the fallback explicitly.
- **Security (the code never persists):** the code lives ONLY in a
  handler-local variable while it is being forwarded — never in
  `user_data`/`bot_data`, never in the DB (the new `login_code_requests`
  table has deliberately NO code column and none may ever be added),
  never in logs (not even masked, not even its length), never in
  snapshots. Single-use via an atomic SQL claim (second claim loses);
  pending requests expire after 10 minutes; the code-entry wait
  expires after 5 minutes; 3 format failures end the conversation;
  4–8 digit window (Digikala's code length is not stated anywhere in
  the repo — do not hard-code 6). A delivery failure that proves
  non-delivery releases the claim (the owner retypes — the bot never
  re-sends a stored copy); an unknown outcome is never retried with
  the same code. The typed code message is deleted best-effort after
  delivery. A code-free receipt row (`logincode_delivery`, request id
  or fallback key only) is written so the main-chat agent can learn
  THAT a code was forwarded and when — never WHAT it was.
- **Only bound/known bot users may request:** the send-code flow is
  owner-gated at entry and at every step (a crafted callback from a
  non-owner is refused); owner taps never register a pending request
  (an owner checking Gmail must not wipe someone else's request).
- **Unchanged:** login-code check stays on-demand only (no automatic
  Gmail polling); voice transcription stays ON HOLD; no removed
  feature re-added; Shamsi everywhere; DB-first replies; design B
  cards + button design B; charts v1.1.5; orders filter v1.2.0;
  images v1.2.2; 500 ms handler KPI (speed gate still passes).
- **Tests:** preflight check 15 + smoke section drive the whole flow
  with FAKE codes only (specific requester + atomic claim + single
  use; fallback = 2 owner chats only; expired/non-owner rejected;
  owner-self → fallback; fake code nowhere in DB rows or files).
  Rebased onto v1.2.2 (kept v1.2.2's check 14 order images, db.py
  image columns, smoke order-images section).

## v1.2.2 — 2026-12-08 (Order product images)

- **User request 2026-12-08 23:31: show the product image on orders.**
  Image source found by live raw-payload probe (2026-12-08): open
  orders `GET /orders` carry `product_image_url`, history
  `GET /orders/history` and variants `GET /variants` carry `image_src`
  — all dkstatics-public.digikala.com URLs (115px thumb params).
  The host IS reachable from this VM (dkstatics.com itself is not —
  different host). Downloads request the same file at 800x800/q85
  (verified: 200, 800x800 JPEG, ~42 KB).
- **Order detail is now a photo + caption** (the order card as the
  caption, same filter-preserving Back/Home buttons); the list stays
  text-only. First (only stored) item's image — orders store one
  variant per row, and a media group cannot carry a keyboard. Text↔
  photo transitions delete + resend (in-place conversion is
  impossible on either platform); photo→photo edits the caption in
  place. Refresh-reopen and «🏠 منوی اصلی» / «➕ بیشتر» are
  photo-aware. Caption capped at ~900 chars (Telegram limit 1024;
  timeline trimmed oldest-first).
- **Caching (mirrors charts):** downloads happen ONLY in the
  background refresh round, one 800px file per distinct variant
  under `data/order_images/{variant_id}.jpg` (JPEG validated,
  .tmp + atomic replace, prune + 50 files / 20 MB cap). Handlers
  serve local bytes (~1–2 ms); a cache miss falls back to the exact
  text detail — never a live download on a tap, never a broken
  image, never a guessed URL. No image exists for an order → text
  detail exactly as v1.2.1.
- **Speed:** handler-side photo detail measured in the smoke gate
  (cache-hit, fake reply_photo) under the 500 ms KPI; the photo
  upload itself is network-bound and reported separately, as with
  chart pages. Preflight check 14 + smoke section cover URL
  upsizing, DB round-trip, cache hit/miss, caption cap, and all
  three transitions.
- **Not changed:** filters (v1.2.0), charts (Jalali-English + SF
  Pro), buttons, Shamsi dates, DB-first replies, voice ON HOLD,
  login-code on-demand only, no removed feature re-added.

## v1.2.1 — 2026-12-08 (Reliability patch: the bot now recovers itself)

- **User decision 2026-12-08 10:49: solve the bot keeps stopping.** Root
  causes, ranked by evidence (full audit in DEPLOY_REPORT.md): (1) VM
  replacement wipes the /etc unit — PROVEN, 5 outages in 2 days, 4 on
  2026-12-08 alone (08:23, 09:17, 10:17, 10:49), ≥82 min known-down;
  the hourly watchdog reacted up to 60 min late. (2) Preflight-fail
  restart loop from a half-finished live-tree edit — PROVEN
  (2026-12-07 20:29, SF Pro font). (3) `shipping_reminders` TypeError
  — PROVEN pre-fix, fixed in v1.2.0 (post-fix run not yet observed in
  a surviving journal). (4) Connection-pool exhaustion — PROVEN
  defect, fixed in v1.1.5. (5) Bale polling silent stall 20:26–20:28
  — PROVEN event, UNPROVEN cause; pool split + 180s watchdog are the
  defences. (6) Telegram NetworkError 20:05 — UNPROVEN, zero hits in
  any surviving source. No DB lock / OOM / token-refresh failure was
  ever found; token refresh has succeeded every time.
- **THE KEY FIX: 5-minute self-healing watchdog cron**
  (`sangstone-bot-watchdog-5min`, goal `sangstone-bot-rebuild`,
  runtime cron — survives VM replacement because it lives outside
  the VM). Every 5 min it checks: unit file present (reinstall from
  the canonical copy + daemon-reload + enable + start if missing);
  service active (`reset-failed` first — see below); exactly one bot
  process; DB freshness (`cache_meta` older than 30 min while
  `active` = wedged event loop → restart); only if the DB is stale,
  a read-only `getUpdates` probe with NO offset (409 Conflict =
  healthy polling, never a failure — proven 2026-12-07). Silent when
  healthy; messages the user in Persian on recovery/failure. The
  hourly watchdog is kept as a backup.
- **Unit hardened:** `StartLimitIntervalSec`/`StartLimitBurst` moved
  from `[Service]` to `[Unit]` — systemd silently ignored them in
  `[Service]` (journal-proven: "Unknown key name
  'StartLimitIntervalSec' in section 'Service', ignoring"), so the
  intended 5-in-300s limit never existed; `TimeoutStartSec=180`
  (preflight alone is ~11s, getMe can add 40s on a slow-proxy day);
  `MemoryMax=512M` (bot uses ~135 MB RSS; host had only ~1 GB free);
  `CPUQuota=50%`; `OOMScoreAdjust=-200`.
- **Deploy guard (`deploy.sh`, new):** the only supported deploy
  path. Refuses unless run with `--from <copy-dir>` whose VERSION
  matches, the copy carries no secrets/data/.env, and the live tree
  is a known release; snapshots live first; runs smoke + preflight
  in the copy; promotes only on pass; verifies preflight + both
  pollings in the journal (poll loop, never a fixed sleep); auto
  rollbacks on verification failure. `rollback.sh` fixed the same
  way (`sleep 5` falsely reported ERROR on successful rollbacks —
  preflight alone takes ~11s; now polls up to 120s, runs
  `reset-failed`, verifies, snapshots the current tree first).
- **Poll-health observability:** the in-process watchdog now logs
  per-platform poll age every 60s and writes
  `data/poll_health.json` (persistent home — survives VM
  replacement, unlike the journal), so an external check can tell
  live polling from a silently-stuck poller without the disruptive
  getUpdates probe.
- **Token-refresh hardening:** `_refresh()` now preserves the old
  `refresh_token` when the server response omits it and asserts both
  tokens survive the save — previously a rotation response without
  `refresh_token` would silently lose it and preflight would block
  startup forever (manual RSA re-auth the only way back).
- Preflight now has 14 checks (new: reliability — unit installed +
  matches canonical, StartLimit in [Unit], MemoryMax, poll-health
  present, deploy.sh + fixed rollback.sh, 5-min cron registered).
  Speed gate still passing (500 ms KPI).

## v1.2.0 — 2026-12-07 (Orders filter patch: filter by status + richer order info)

- **User decision 2026-12-07 20:33: orders are now filterable by
  status** — five chips on the /orders list, counts from one SQL
  aggregate: `همه` (all), `🚚 برای ارسال` (must ship — the primary
  view, full-width row 1), `پردازش`, `لغوشده`, `مرجوع‌شده`. Grouping:
  ship = awaiting_shipment + awaited_drop_off + delayed_drop_off;
  proc = pending + processing + processed + edited; cancel = canceled
  + rejected; return = returned. Default stays `همه` (stable); ship
  is 1 tap away. All five chips always show, including • ۰.
- **«برای ارسال» sorts by ship deadline, soonest first** (nulls
  last); other views keep newest-first. Ship list lines show the
  deadline («مهلت ۱۸ آذر»); other filtered lines show the
  registration date («ثبت ۱۴ آذر»); «همه» lines are unchanged.
- **Order detail shows more real info:** registration with weekday
  («شنبه ۱۴ آذر ۱۴۰۵، ساعت ۰۷:۱۱»), ship deadline with weekday
  («چهارشنبه ۱۸ آذر ۱۴۰۵») + time remaining («۱ روز و ۳ ساعت مانده»,
  overdue wording «… از مهلت گذشته»), and the variant id. The
  deadline is Digikala's real `commitment_date` (copied verbatim
  into `ship_deadline`) — never computed, never invented. Open
  orders without a deadline say so honestly («مهلت ارسال در
  دیجی‌کالا ثبت نشده است»); closed orders (processed / canceled /
  returned) show no deadline lines at all.
- **Detail Back preserves the filter + page** the user came from
  (`orders:f:<filter>:<page>`); refresh «دیدن داده‌های تازه»
  re-renders the filtered view instead of dropping the filter.
- **Scheduler fix (found by the deadline audit):** the 24h/6h
  shipping-reminder job used a timezone-naive `now` against a
  tz-aware deadline, so `deadline - now` raised TypeError and the
  job died on the first open order — the reminders likely never
  fired live. Both sides are Tehran-aware now.
- **Not available from the Digikala API (not invented):** buyer
  name/address/phone, a delivery date separate from the ship
  deadline, tracking/shipment state for DK orders, cancellation
  reason (returned by /orders/history but dropped before storage).
  Known data quirk: one history row shares an `order_id` with an
  open order, so the DB shows 3 processed vs the API's 4 — the
  `orders.order_id` primary key collapses multi-item orders; not
  changed in this patch (schema change, out of scope).
- **Speed gate still passing:** filter taps are one aggregate + one
  5-row page query, DB-first, no live Digikala call; preflight 13/13
  incl. the new orders-filter check, smoke OK with the new filter
  section.

## v1.1.5 — 2026-12-07 (Chart dates Jalali-English + SF Pro Text + Bale polling fix)

- **User correction 2026-12-07 20:25: chart dates are NOT Gregorian.**
  v1.1.4 had made them Gregorian («Dec 7»); the user corrected it —
  chart dates stay Jalali, only the script is Latin: day +
  transliterated English month name, e.g. «16 Azar»,
  «1 Farvardin», «18 Ordibehesht» (`utils.fmt_chart_date` now uses
  `EN_JALALI_MONTHS` + the existing Jalali converter; verified:
  2026-12-07 → «16 Azar», 2026-03-21 → «1 Farvardin»,
  2026-11-16 → «25 Aban», 2026-11-23 → «2 Azar»,
  2026-05-08 → «18 Ordibehesht»). No Gregorian month name appears
  in any chart (asserted in preflight + smoke).
- **Chart font is SF Pro Text** (user decision 2026-12-07 20:25),
  Apple's small-size UI font v22.3d1e4, shipped in `fonts/` from the
  official Apple SF-Pro.dmg (devimages-cdn.apple.com →
  SFProFonts.pkg → SF-Pro-Text-{Regular,Medium,Semibold,Bold}.otf;
  family name verified inside the OTFs, © 2015-2026 Apple Inc.).
  Registered via `font_manager.addfont`; preflight asserts the
  resolved font file is an SF-Pro-Text OTF, so a deploy can never
  silently serve DejaVu charts. Both charts render with zero
  missing-glyph warnings and were read back visually (clean English,
  «2 Azar / 9 Azar / 16 Azar» ticks, em dash renders).
- **Bale polling fix (outage 2026-12-07 20:26–20:28):** 4 user taps
  sat pending in Bale getUpdates, never consumed, with no Bale error
  in the journal and getMe OK. Root cause for the specific stall
  could NOT be proven from surviving evidence (no Bale polling
  error was logged; the restart destroyed in-memory state) — see
  DEPLOY_REPORT.md for the full evidence timeline. Two PROVEN
  defects in the same failure class were fixed: (1) PTB's default
  HTTPXRequest has `connection_pool_size=1`, so one long-poll
  getUpdates holds the only connection and concurrent sends/answers
  can fail with «Pool timeout» (journal 2026-12-07 16:59:28 UTC
  shutdown cleanup + 17:01:19 UTC CallbackQuery.answer). Fix:
  polling now uses its OWN request pool (`get_updates_request`,
  pool 2) and sends use a pool of 8 — PTB's own documented remedy.
  (2) NEW polling-staleness watchdog: `_run()` stamps
  `last_poll_ok` on every completed poll attempt (success or
  timeout — either proves the loop is alive) by wrapping the
  polling request's `post()` (wrapping `bot.get_updates` directly
  is impossible — PTB's TelegramObject forbids it; caught by test
  before deploy); the watchdog checks every 60s and exits for a
  systemd restart if either platform's polling has not completed
  an attempt for 180s. Healthy polling completes an attempt at
  least every ~15s, so this cannot false-positive in normal
  operation, including slow-proxy episodes.
- **Redo discipline (learned from the failed first v1.1.5
  attempt):** all work was done in a separate copy
  (`work/v115/`), never in the live tree; SF Pro installed FIRST;
  preflight updated LAST; deploy only after preflight 12/12 in
  the copy. The first attempt had edited the live tree and added a
  preflight check asserting a not-yet-installed font — preflight
  failed and the service went into a restart loop until rolled
  back to v1.1.4.
- Not changed: no removed feature re-added, no business logic /
  Digikala behaviour changed, voice transcription untouched
  (ON HOLD), login-code check stays on-demand only, Shamsi
  everywhere in bot text, DB-first replies, design B cards +
  button design B unchanged, performance work from v1.1.3
  untouched (charts stay pre-rendered/cached; speed gate still
  passing, chart pages 7 ms vs the 500 ms KPI).

## v1.1.4 — 2026-12-07 (Chart language patch: English text inside charts)

- **User decision 2026-12-07 19:33: chart text is ENGLISH, charts
  only** — Persian renders garbled inside matplotlib images. Every
  string inside a rendered chart is now Latin script: titles
  «Daily Sales — Last 14 Days» / «Sales Forecast — Next 30 Days»
  (were «فروش روزانه — ۱۴ روز گذشته» / «پیش‌بینی فروش — ۳۰ روز
  آینده»), y-axis «Amount (Toman)» (was «مبلغ (تومان)»), legend
  «Past» / «Forecast» (were «گذشته» / «پیش‌بینی»), date ticks
  Gregorian month abbreviations «Dec 7» / «Nov 23» via the new
  `utils.fmt_chart_date` (were Shamsi «۱۶ آذر» via
  `fmt_jalali_short`). Exact choice recorded: Gregorian «Mon DD»
  (e.g. «Dec 7»), NOT transliterated Jalali month names — the
  underlying sales_history days are Gregorian ISO dates, so the
  Gregorian label is the honest one.
- **Font fix:** charts now use DejaVu Sans (matplotlib's default
  Latin font, covers A–Z, digits and the em dash) instead of Noto
  Sans Arabic. The journal showed «Glyph 8212 (EM DASH) / 108 (l)
  / 112 (p) missing from font(s) Noto Sans Arabic» on every render
  under v1.1.3. The arabic_reshaper / python-bidi shaping is gone
  with the Persian labels. Verified: both charts render with
  missing-glyph warnings as errors (zero warnings) and were read
  back visually — clean English, em dash renders.
- **Fail-fast guard:** `charts._assert_english` rejects any string
  containing Persian/Arabic Unicode ranges before it reaches
  matplotlib; both chart functions and both call sites (pre-render
  in `render_and_cache_charts` + the on-cache-miss fallbacks in
  `handlers/analytics.py` pp. 2/5) use English strings only.
- **Tests:** smoke test renders both charts with warnings-as-errors
  + asserts the guard rejects Persian input + asserts
  `fmt_chart_date` («Dec 7», «Nov 23», «Mar 21»); preflight has a
  new check 11 «chart language English» (12/12 PASS — renders both
  charts, asserts DejaVu Sans, asserts the guard, asserts analytics
  pp. 2/5 still render through the cache path). Speed gate
  unchanged and still passing: chart pages 8 ms handler-side
  (KPI 500 ms), charts stay pre-rendered/cached per refresh round.
- **Not changed:** all bot TEXT (messages, captions, buttons,
  menus, Shamsi dates) stays Persian/Shamsi exactly as before;
  no removed feature re-added, no business logic / Digikala
  behaviour changed, voice transcription untouched (ON HOLD),
  login-code check stays on-demand only, DB-first replies,
  Design B cards + button design B + v1.1.3 performance work
  untouched.

## v1.1.3 — 2026-12-07 (Performance / refactor patch, 500 ms KPI)

- **Decision: STAY IN PYTHON (no language change).** 4 subagents audited
  the bot (latency, caching/DB, language/runtime, concurrency/polling)
  with real measurements. The bot is I/O- and network-bound, not
  CPU-bound: handler dispatch + DB + format is 1–4 ms, the DB is ~1%
  of the 500 ms budget, and Python's per-reply overhead is ~1–5 ms.
  A Go/Rust rewrite would save ~5–20 ms per reply (within measurement
  noise) and leave every real bottleneck untouched — and Go/Rust have
  no equivalent for the Persian chart shaping (reshaper/bidi). Full
  record: `PERFORMANCE.md`.
- **KPI (user-set 2026-12-07 19:31): replies must NOT exceed 500 ms.**
  The release gate is handler-side time (what the bot owns): every
  core handler is timed in the smoke test and in preflight check 10,
  and the deploy is BLOCKED if any exceeds 500 ms. Measured after
  this patch (mock mode, real DB): 3–7 ms per handler, chart pages
  4–7 ms (were 262–266 ms pre-network). The network round-trip
  (Telegram/Bale via the egress proxy, ~200–260 ms median, spikes to
  ~800–1100 ms) is outside the bot's control and is measured live
  after deploy, not gated — see PERFORMANCE.md for the honest split.
- **Concurrency (the core fix):** every stateless handler now runs
  with `block=False`, so the dispatcher no longer awaits one update's
  network round-trip before starting the next (PTB default was
  strictly one-by-one). The stateful feature-request ConversationHandler
  stays blocking (PTB warns against concurrent stateful handlers).
  An error handler is registered (a failed send used to kill the
  update silently — e.g. the Telegram 500 in the journal 15:54) and
  the PTB rate limiter is enabled (BaleBot gets it via its
  constructor; the builder rejects `.rate_limiter()` with `.bot()`).
- **Callback answers are fire-and-forget:** `answer_query()` in
  `handlers/format.py` schedules `query.answer()` as a task instead
  of awaiting it — a tap used to pay TWO serial round-trips (answer,
  then edit, ~410–530 ms median); the edit now goes out in parallel
  with the answer, ~1 round-trip to the visible update.
- **Charts off the event loop:** matplotlib rendering (measured
  168–386 ms of sync CPU, freezing BOTH platforms) is pre-rendered
  once per refresh round (`render_and_cache_charts`, keyed by the
  sales_history cache_meta stamp) and served from `data/charts/`;
  handlers fall back to `asyncio.to_thread` on a cache miss.
- **`/logincode` off the loop:** the sync Gmail subprocess (measured
  ~640 ms, worst case 60 s timeout) now runs in `asyncio.to_thread`
  — it used to freeze both platforms for the whole check. Smoke test
  proves the loop stays free: orders answered in 5 ms while a 500 ms
  Gmail check ran in a thread.
- **Shared connections:** one keep-alive `httpx.AsyncClient` in
  `DigikalaClient` (was a fresh client per call: +~500 ms per call,
  ~7.5 s per refresh round) and one in `DualNotifier` for Bale (was
  +~750 ms per send); `notify_all` now sends Telegram + Bale in
  parallel. Digikala pagination fetches pages 2..N in parallel.
- **Refresh round parallelised:** the 11 independent dataset fetches
  run in one `asyncio.gather` (per-dataset isolation preserved via
  `return_exceptions` + `_need()`); the 1.5 s stagger between calls
  is gone (~20 s of deliberate sleep per round removed). Round
  duration is now logged. Orders fetch (2 calls) is gathered too.
- **DB:** WAL + `busy_timeout=5000` (readers no longer block on
  refresh writes); index `orders(source, created_at)` + SQL-side
  pagination for the orders page (was fetch-1000 + Python filter:
  15 ms at 10k rows, linear growth — now 9 ms at 10k rows, 5 rows,
  2000 pages); batched sales upserts (33.6 → 2.4 ms); atomic
  dedup via `INSERT ... ON CONFLICT DO NOTHING` + UNIQUE(kind, text)
  (closes the double-send race); stale-row pruning on refresh
  (answered questions no longer linger as "unanswered", removed
  products/promotions/packages pruned); freshness line now warns
  when data is older than 60 minutes («داده‌ها قدیمی است»).
- **Scheduler hardening:** `data_refresh` now has explicit
  `max_instances=1, coalesce=True, misfire_grace_time=60`.
- **Speed gate (new, mandatory):** smoke test times 10 handlers
  incl. chart pages p2/p5 and order detail, proves the loop stays
  free during a slow Gmail check, and proves the orders page at
  10k-row scale; preflight check 10 times the same handlers against
  the live DB and asserts non-blocking handlers + error handler.
  A failing gate blocks the deploy.
- **No behaviour change:** no removed feature re-added, no business
  logic / Digikala behaviour changed, voice transcription untouched
  (ON HOLD), login-code check stays on-demand only, Shamsi display
  everywhere, DB-first replies unchanged, Design B cards + button
  design B unchanged.

## v1.1.2 — 2026-12-07 (Button UX patch, Design B)

- **Design process (user-confirmed 4 steps, same as v1.1.1):** 4 subagents
  reviewed button designs (Telegram best practice, Bale API, current-bot
  button audit, Persian accessibility/aesthetics); 5 designs shortlisted
  (A compact 2-per-row, B grouped task cards with one primary, C minimal
  one-primary + secondary, D icon-first single-column, E paginated + jump);
  mock renders scored them per feature per platform (B 4.8, E 4.2, D 4.0,
  A 3.8, C 3.4); winner **B — Grouped task cards, one primary action**,
  borrowing E's analytics jump list, D's single-column item rows, C's
  minimal single-card screens and A's 2-per-row pairing. Full record:
  `UI_BUTTON_DESIGNS.md`.
- **New button look:** one primary action per screen (full-width row 1),
  secondaries paired below, standard footer [▶ بازگشت][🔄 تازه‌کردن] +
  [🏠 منوی اصلی] full-width; Back on every screen; shared
  `footer_rows()` / `home_inline_keyboard()` helpers; item rows
  single-column (orders, questions).
- **Label glossary (one verb per action):** «تازه‌کردن» replaces
  «به‌روزرسانی» everywhere; «🎯 هدف فروش» (was bare «هدف»);
  «📝 درخواست فیچر» (💡 now belongs to suggest only);
  «📖 راهنما» (❓ now belongs to questions only);
  «💰 تسویه بعدی» / «🛒 سفارش مجدد» (question-form labels dropped);
  «✍️ پیش‌نویس ۱/۲/۳»; pagination arrows swapped for RTL
  («قبلی ▶» / «◀ بعدی»); main menu and «➕ بیشتر» p.1 now share one order.
- **Fixed button bugs:** inline «🏠 منوی اصلی» now edits in place with an
  INLINE home keyboard (P0 — the old code passed a ReplyKeyboardMarkup
  to edit_message_text and Telegram rejected the edit); chart→text
  navigation edits the caption on photo messages (P0); «➕ بیشتر» stub
  deleted after the section opens (alerts are never deleted);
  error edits keep a Home button; feature prompt has a «❌ لغو» button;
  analytics jump list («📋 فهرست تحلیل‌ها», p.10 in 1+1 taps, not 1+9)
  + goal button on p.10; logincode retry button («🔄 بررسی دوباره»);
  refresh completion has Home; question-list buttons show ❓/✅ status;
  draft tap answers a toast naming the separate message; keyboards
  added to /goal invalid amount, /order no-arg/not-found, QA reorder
  answer, refresh rate-limited reply, voice error paths; scheduler
  alerts carry action buttons (shipping → دیدن سفارش, settlement →
  تسویه‌ها, weekly → تحلیل‌ها, goal → هدف فروش); dead `noop` handler
  and dead `🔙 بازگشت` branch removed.
- **Response-time baseline (user KPI 2026-12-07 19:31: replies < 500 ms):**
  smoke test now times every DB-first handler in mock mode — 2–5 ms
  each on this run. The performance/refactor patch follows v1.1.2 and
  gates releases on this KPI.
- **No behaviour change:** no removed feature re-added, no business
  logic / Digikala behaviour changed, voice transcription untouched
  (ON HOLD), login-code check stays on-demand only, Shamsi display
  everywhere, DB-first replies unchanged, Design B cards unchanged.

## v1.1.1 — 2026-12-07 (UI/UX patch, Design B)

- **Design process (user-confirmed 4 steps):** 4 subagents reviewed designs
  (Telegram best practice, Bale API, current-bot audit, Persian UX); 4 designs
  shortlisted (A compact tables, B card sections, C minimal drill-down,
  D label:value only); 4 test workers rendered each variant for Telegram
  (HTML) + Bale (Markdown) against the bot's real features and scored them
  (B 4.5, C 4.33, D 4.0, A 3.5); winner **B — Card-Style Short Sections**
  implemented, borrowing C's 5-item caps and D's label:value lines (no
  `<pre>` tables anywhere). Full record: `UI_DESIGN_VARIANTS.md`.
- **New look:** every screen is a card — bold title, key number first,
  `• label: value` lines, italic freshness line last, breadcrumb
  («خانه › سفارش‌ها»), Back/Home on every screen, edit-in-place
  navigation; shared `card()`/`kv()` renderer in `handlers/format.py`.
- **Fixed display gaps:** refresh re-renders the current view («👀 دیدن
  داده‌های تازه»); shipping reminders deduped (one alert per deadline);
  choosing a question draft sends it as a separate message and keeps all
  3 drafts visible; login-code sender escaped (no raw `<…>`); dead
  settlement-mismatch warning removed; `/help` + unknown-command replies;
  suggest/analytics/reorder capped at 5; analytics 30-day chart fixed
  (was 7-day series), chart pages delete the stub message, returns stub
  page removed (analytics now 10 pages); order detail shows order date,
  timeline reads «از … به …»; refresh completion uses Persian dataset
  names; weekly report has per-day totals + previous-week comparison;
  goal set shows progress; logincode edits in place (one message);
  Q&A fallback offers tappable buttons; voice row removed from «➕ بیشتر»
  and the false «خبر می‌دهم» promise removed (transcription stays ON HOLD).
- **No behaviour change:** no removed feature re-added, no business
  logic / Digikala behaviour changed, voice transcription untouched,
  login-code check stays on-demand only, Shamsi display everywhere,
  DB-first replies unchanged.
- **Validation:** preflight now 8 checks (incl. UI design B assertions);
  smoke test updated to the new design (10 analytics pages, draft
  preservation, no `<pre>`, /help + unknown-command replies).

## v1.1.0 — 2026-12-07

- **Removals (user instruction):** manual order registration
  (`/neworder`, its button and all manual-order views — 0 manual
  orders existed in the DB at removal); `/version` and every in-bot
  version/rollback path (version changes only from the main chat);
  the `/price` change flow + `/queue` (live write never verified);
  `/discount` (no creation endpoint in the spec); `/returns` (Open
  API 404); the search-ads analytics page (404) — analytics is now
  11 pages; `/level` (no endpoint; the performance snapshot was a
  misleading stand-in). No bundle logic existed to remove. `/suggest`
  stays, suggestion-only, with no apply button and an explicit
  "price does not change" label.
- **Persian voice transcription — BLOCKED, not shipped as working:**
  the bot downloads a voice message and queues it
  (`data/voice_queue/`, `handlers/voice.py`) and replies honestly that
  transcription is not yet available. Tested 2026-12-07: a Muse agent
  given a real Persian voice file, told to listen directly with no STT
  software of any kind, answered plainly "I cannot hear audio files"
  — a Muse agent cannot listen to audio files. The only transcription
  route on this machine is local faster-whisper (transcribe-recordings
  skill), which the user forbade, and no cloud STT service is
  connected and no API key exists. NO voice worker cron was created
  (nothing for it to do) and the bot promises no transcription. No
  local Whisper / faster-whisper model is installed, downloaded or
  run, per the user's instruction. Proposed design: connect a cloud
  STT API (e.g. an OpenAI API key for the Whisper API, Persian
  supported) and a 2-min worker sends each queued file to it, delivers
  the transcription + the bot's Q&A answer, marks the item done and
  deletes the audio. Queued voice files are preserved for that.
- **All dates Shamsi (user decision 2026-12-07 17:09, ۱۶ آذر ۱۴۰۵):**
  every date the user sees is Jalali with Persian month names and
  Persian digits (e.g. ۱۶ آذر ۱۴۰۵), times in Tehran 24h — order
  deadlines and status timelines, settlement due dates, sales-history
  and analytics dates, goal month, weekly report, freshness lines,
  login-code alert times, charts (Persian labels via Noto Sans Arabic
  + arabic_reshaper + python-bidi, verified by rendering). Internal
  storage and the Digikala API stay ISO Gregorian. Shared helper
  `utils.fmt_jalali*` (jdatetime with a tested pure-Python fallback —
  3000 random dates cross-checked; known dates 2026-12-07 = 1405-09-16,
  2026-03-21 = 1405-01-01, 2026-11-16 = 1405-08-25). No `strftime`
  left in handlers/scheduler; no Gregorian date remains in any
  user-facing bot text.
- **/start welcome + capability guide (user request 2026-12-07 17:15):**
  every /start sends a welcome plus the full guide to the bot's
  v1.1.0 capabilities (orders, questions + drafts, price suggestion
  only, analytics, goal, settlements, reorder, refresh, feature
  request, weekly report, on-demand login-code check), bold titles,
  1 line each, no removed
  feature mentioned. The same `GUIDE_TEXT` is reused by «❓ راهنما»
  (more:help), so the two never drift.
- **Login-code check — ON-DEMAND ONLY, alert-only (user decision
  2026-12-07 17:07, «هر وقت خودم در ربات گفتم»):** trigger
  `/logincode` or the «🔐 کد ورود دیجی‌کالا» button in «➕ بیشتر»
  (`handlers/logincode.py`, `login_code_watcher.py`) — Gmail
  (`ekhtesasiyek@gmail.com`), sender `info@digikala.com`, subject
  `مرکز فروشندگان دیجی‌کالا - اعتبارسنجی`, alert with sender + time
  only, telling the user to open Gmail for the code itself.
  Deduplicated by Gmail message id. NO automatic Gmail polling at
  any interval: the 2-min poll was rejected (17:05) and the 15-min
  check was cancelled too (17:07). Runs under the user's one-time
  Gmail authorization (17:00) with ZERO per-check approvals; the
  Gmail CLI runs with hatch_permission=allow and never asked for
  approval in any test run.
- **Known limitation (honest):** the Gmail connector replaces the
  code digits with a `[credential:<uuid>]` placeholder in every
  output path (triage, raw body, saved file — verified on the
  2026-11-16 email), so even when deployed the bot can only alert
  on arrival, never forward the digits. The watcher never reads an
  email body and never stores or logs a code.
- **UI/UX:** shared formatting helper (`handlers/format.py`) used
  by all handlers — bold titles, monospace aligned tables in
  `<pre>` (Telegram and Bale), key numbers first, freshness line,
  «🔄 به‌روزرسانی» / «🏠 منوی اصلی» on every submenu, inline
  next-action buttons. New main reply keyboard: orders, questions,
  price suggestion, analytics, goal, settlement, reorder, refresh,
  more.
- **Deep feature review:** `FEATURE_REVIEW.md` — prioritised
  feature-gap report. Report only; nothing from it is implemented.
- **Reliability:** Digikala API reads now use a 45s timeout with
  one retry (the API was observed slow on 2026-12-07: orders
  >20s, variants 16s, while curl answered in ~1.5s), plus one retry
  on transient 502/503/504. `cache.refresh_all` is per-dataset
  isolated: one failing endpoint logs a warning and keeps cached
  data instead of aborting the whole round (verified 2026-12-07:
  a startup refresh with `/orders/history` timing out twice still
  refreshed products, products/seller, questions and packages).
- **Bale bold fix (user bug report 2026-12-07 17:32):** bold text
  showed literally as `<b>…</b>` on Bale. Root cause, verified from
  the official Bale docs (docs.bale.ai, sendMessage): Bale has NO
  `parse_mode` — ALL Bale message text is Markdown, bold is
  `*text*`. New `bale_bot.BaleBot` (a PTB `Bot` subclass) converts
  the bot's HTML subset to Bale Markdown on every send/edit and
  drops `parse_mode`; `utils.to_bale_markdown` + `assert_no_html_leak`
  guard it. The notifier now sends Telegram with
  `parse_mode="HTML"` and Bale as converted Markdown with no
  `parse_mode`. Telegram rendering is unchanged (HTML). Also fixed
  by the same validation: draft-selection text and draft buttons
  used Latin digits (`پیش‌نویس 1`) — now Persian digits via
  `fa_num`.
- **Pre-start validation (user requirement 2026-12-07 17:32–17:33):**
  `smoke_test.py` now runs a full preflight matrix in mock mode
  (every handler/command, both platform renderings, removals,
  DB-first proof with the live client broken, scheduler, tokens)
  and `preflight.py` runs the same checks live before every
  service start via `ExecStartPre` in `sangstonebot.service` — a
  failed check exits non-zero and blocks the start. Preflight
  checks: imports; Telegram `<b>`/`<pre>` vs Bale Markdown with no
  HTML leak and `*bold*`; Shamsi 2026-12-07 = ۱۶ آذر ۱۴۰۵;
  Digikala tokens file (refresh token unexpired); Telegram + Bale
  getMe (ids 8449990464 / 2124372822, username sangstonebot);
  DB readable with `cache_meta` rows; both PTB applications build
  (20 handlers each, Bale app uses `BaleBot`, no removed commands);
  scheduler jobs exactly the 5 expected, `data_refresh` 15 min, no
  `login_code_watch`. Live preflight at deploy: 8/8 PASS.
- **VM-replacement recovery (2026-12-07 ~17:39):** the VM was
  replaced during this release; the `/etc` systemd unit was gone
  (it never survives a replacement) but `~/workspace/sangstonebot/`
  (code, `data/sangstone.db`, `secrets/`, `.venv`) survived intact.
  Recovery: `cp sangstonebot.service /etc/systemd/system/`,
  `daemon-reload`, `enable`, `start` — the canonical unit in the
  workspace is the source of truth, now including `ExecStartPre`.

## v1.0.0 — 2026-12-07

- **DB-first instant answers:** every poll round stores data in SQLite
  (`cache.py`, background `data_refresh` every 15 min); all handlers
  reply from the DB with a freshness line «آخرین به‌روزرسانی: HH:MM»
  and never await a live Digikala call before replying. `/refresh` and
  a «🔄 به‌روزرسانی» button trigger a background refresh (max once
  per 2 minutes). New cache tables: `cache_meta`, `products_cache`,
  `packages_cache`, `shipments_cache`, `promotions_cache`,
  `search_ads_cache`, `seller_performance`; questions/returns/
  settlements/sales-history cached via existing tables.
- **Full data pull:** one complete Digikala read round stored in the DB
  after deploy (orders, history, variants/products, questions,
  packages, shipments, invoices, sales history, performance,
  promotions).
- **UI redesign:** main menu is a persistent reply keyboard with the
  most-used features on the first screen (orders, questions, price,
  analytics, goal, returns, level, settlement, reorder, refresh);
  consistent bold titles, key numbers first, freshness line, and
  «🔄 به‌روزرسانی» / «🏠 منوی اصلی» on every submenu; inline next-action
  buttons instead of retyping commands.
- **Orders (already live before v1.0.0):** `/orders` list + detail,
  `/order <id>`, search, new-order/status-change alerts every 30 min
  (report-only, no writes), `/neworder` local manual registration,
  shipping reminders. Status changes are reported only, never performed.
- **Versioning:** `/version` command, `VERSION` file, `releases/`
  snapshots and `rollback.sh`.
