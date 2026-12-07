# Changelog — Sangstone bot («پیام‌های دیجی‌کالا»)

Versioning rule: format is `major.minor.patch` (X.Y.Z). Feature updates
bump by 0.1 (1.1.0, 1.2.0, …); patch versions bump by 0.01
(1.0.1, 1.0.2, …). Before every deploy: bump `VERSION`, add a
CHANGELOG entry, snapshot the release under `releases/vX.Y.Z/`
(code + unit + docs, no secrets/tokens/DB), then deploy. Roll back with
`./rollback.sh <version>`.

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
