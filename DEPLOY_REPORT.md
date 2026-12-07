# Deploy report — Sangstone bot (@sangstonebot), cloud on this VM

Date: 2026-12-07 (Mon, Asia/Tehran). Bot code: `~/workspace/sangstonebot/`.
Service: `sangstonebot` (systemd system service, enabled, `WantedBy=default.target`).

## Status at deploy time

- Service: `active (running)`, Main PID 4943, enabled (symlink in
  `default.target.wants/`). Restarted once during deploy (config fix)
  and came back up cleanly both times.
- Journal (verified 2026-12-07 ~16:17 Tehran):
  `Sangstone telegram started (bot_id=8449990464 username=sangstonebot mock_mode=False live_digikala=True)`
  `Polling started for telegram`
  `Sangstone bale started (bot_id=2124372822 username=sangstonebot mock_mode=False live_digikala=True)`
  `Polling started for bale`
  Scheduler started with 5 jobs (shipping reminders, returns poll,
  settlements, weekly report Sat 09:00, daily goal check). The current
  process (PID 4943) has no errors in the journal. The only ERROR
  lines in the journal are from the previous process (PID 4879) while
  it was being stopped for the restart: its updater's final
  get_updates cleanup call timed out on shutdown (a PTB shutdown
  artifact, suppressed by PTB, not a runtime failure).
- Smoke test after the deploy changes: `SMOKE OK: handlers=19 mock_mode=True`.
- No test message was sent to any chat. The service started with
  `drop_pending_updates=True`, so the two old Bale `/start` updates were
  discarded without a reply.

## Orders update — 2026-12-07 ~16:24 Tehran (core order capabilities)

- Smoke test after the orders work: `SMOKE OK: handlers=23 mock_mode=True`.
- Service restarted with the orders code; scheduler now has 6 jobs
  (the new `orders_poll` every 30 minutes, plus the previous 5).
  Verified after restart: service `active (running)`,
  `live_digikala=True`, Telegram + Bale polling in the journal, no
  errors in the current process journal.
- Live `orders_poll` was run once manually before the restart: the
  existing 15 unique orders were seeded silently (no notifications
  on first run) with one status-history row each; a second poll
  changed nothing (idempotent, no alerts).

### Verified live order endpoints (read-only, 2026-12-07, /open-api/v1/)

| Endpoint | Status | Result |
|---|---|---|
| GET /orders | 200 | 2 rows, active order items |
| GET /orders/statistics | 200 | all_shipped_by_dk=1, shipped_by_seller_count=0 |
| GET /orders/history | 200 | 14 rows |
| GET /ship-by-seller-orders | 200 | 0 rows |
| GET /ship-by-seller-orders/statistics | 200 | shipments_per_day=[], latest_shipment_diff=0 |
| GET /packages | 200 | 4 rows, all status received |
| GET /packages/{package_id} | 200 | 1 row |
| GET /shipments/dk | 200 | 0 rows |

- Fields on /orders items: order_id, order_item_id, product_variant_id,
  product_variant_title, quantity, selling_price, total_price,
  order_created_at, commitment_date (ship deadline),
  warehouse_status_at, cancelable, supplier_code. No status field —
  an open item is awaiting shipment by definition.
- Fields on /orders/history items: order_status {key, title},
  shipment_id, serials, cancellation_info, payment_type, shipping_type,
  category, unit_price, total_price. Statuses seen: canceled 9,
  processed 4, returned 1. All 14 history rows are shipping_type
  digikala. History rows share order_id when an order has several
  items, so order-level storage collapses them to one row per order_id.
- SBS detail/customer/post-data endpoints exist in the spec but could
  not be tested live: there are no SBS shipments (0 rows), because
  all of Sangestoon's orders ship by Digikala.

### What order status changes are possible — report-only

- NOTHING is written back to Digikala for orders. The seller does not
  change order status himself, and the bot must not either (user
  instruction 2026-12-07). No status-change write endpoint is
  implemented, gated, or tested — not PUT /ship-by-seller-orders/
  update-status, not POST cancel-item / cancel-shipment, not POST
  tracking-code, not DELETE /orders/{order_item_id}. Those endpoints
  are documented in the spec, but the bot deliberately does not call
  them.
- What the bot does instead: `orders_poll` every 30 minutes reads
  /orders + /orders/history, upserts into `orders`, records every
  status change in `order_status_history`, and notifies the admin on
  Telegram AND Bale with order id, old status, new status and time.
  New orders are notified the same way. Shipping reminders (24h/6h)
  now read from the stored orders, so manual orders are reminded too.

### How /neworder works — local manual registration only

- Digikala has NO seller order-creation endpoint: the spec has no
  POST /orders, only GET list and DELETE cancel-item. So /neworder
  (product, quantity, amount, ship deadline, optional customer name)
  creates a LOCAL order in the bot DB only, id `LOCAL-YYYYMMDD-NNN`,
  status `registered_locally`, source `manual`. It is never sent to
  Digikala, but it appears in /orders lists, /order detail, the
  status timeline and shipping reminders.

### Still needs the user's approval

- Nothing in this update needs a live write approval: no status
  change was executed, tested or gated, and no live order, price,
  product or panel data was changed. If the user ever wants a
  status-change action from the bot (for example cancelling a named
  order item or setting a tracking code), that is a separate decision
  and must name the specific order first.

## How the bot runs

- One process, two python-telegram-bot Applications: Telegram
  (`api.telegram.org`) and Bale (`base_url=https://tapi.bale.ai/bot`),
  same handlers, shared live Digikala client and DualNotifier.
- Tokens: Telegram and Bale tokens live in the Secure Vault as
  connectors `custom.telegram` / `custom.bale`. The service sets
  `USE_VAULT_TOKENS=1`; `config.py` fetches a short-lived surrogate
  per token at startup via `dynamic_credential_entry()`. No real token
  is in `.env`, the unit file, or the code. A watchdog task calls
  `getMe` every 20 minutes on both bots and exits the process if a
  token stops working, so systemd restarts it with fresh surrogates.
- Egress: the service sets the plain proxy
  `http://hatch-egress-proxy:3128` (no credential in the unit) and the
  CA bundle at `/run/hatch/egress-tls/ca-bundle.pem`. PTB cannot reach
  Telegram/Bale without the proxy (direct connection fails with an SSL
  version error — verified). httpx/httpcore logging is silenced in the
  service so journal lines never carry surrogate URLs.
- Unit file: canonical copy at `~/workspace/sangstonebot/sangstonebot.service`,
  installed at `/etc/systemd/system/sangstonebot.service`. `Restart=on-failure`,
  `RestartSec=10`, `KillMode=control-group`, `TimeoutStopSec=30`.

## PTB / surrogate test results

- `Bot(token=surrogate).get_me()` works for both platforms (verified
  before deploy): Telegram id 8449990464, Bale id 2124372822.
  httpx keeps the surrogate colon unencoded in the URL path.
- `Bot.get_updates()` works for both platforms via PTB as well.
- Two gotchas found and fixed during deploy:
  1. PTB calls `post_init` only from `run_polling`, not from
     `initialize()`/`start()`. The first dry run therefore never ran
     DB init or the scheduler. `bot.py` now calls setup explicitly.
  2. `config.py` built the Digikala tokens path from `~`, which is
     `/root` under systemd, so `live_digikala` was False on the first
     service start. The path is now project-relative. After the fix,
     both apps log `live_digikala=True`.
  3. httpx crashes on bracketed-IPv6 `NO_PROXY` (`[::1]`). `config.py`,
     `digikala_client.py` and `notifier.py` all normalise it now.

## Digikala live — seller code finding

- The access-token JWT payload carries `seller_id: 1948836` (also the
  seller_code returned by `GET /open-api/v1/profile/store`, store
  «سنگستوون», type private). That is the seller code for the
  User-Agent: API calls need
  `User-Agent: DigikalaTrustedBot/SelfToken/1948836` plus
  `Authorization: Bearer <access_token>`. Without the User-Agent the
  API answers 401 "Invalid User-Agent!" (verified). With it, reads
  return 200.
- The live prefix is `/open-api/v1/`, not `/api/v3/`: the old prefix
  returns 400 saying the address changed to `/open-api/v1/`.
- Token exchange that worked: `POST /open-api/v1/auth/token`
  `{"authorization_code", "client_code"}`. Tokens are saved 0600 at
  `secrets/digikala_tokens.json`. Access token expires 2026-12-07
  18:04 Asia/Tehran; refresh token expires 2027-12-02. Scopes (22):
  variant, product, order, inventory, profile, insight, growth_coach,
  question, lightening_deal, package, shipment, sbs_setting,
  sbs_orders, sbs_shipment, commission, promotion, voucher, invoice,
  search_ads, sbs_order_change_status, seller_page, ticketing.
- Refresh: implemented per spec (`POST /open-api/v1/auth/refresh-token`
  with access + refresh tokens, atomic rewrite of the tokens file,
  0600). `_ensure_token()` refreshes when the access token is within
  10 minutes of expiry and retries once after a 401. The live refresh
  call itself has NOT been executed yet: the current access token is
  still valid, and the spec describes refresh for expired tokens, so
  the first real refresh is expected around 18:04 Tehran on 2026-12-07.
  Expiry parsing and atomic save/load were unit-tested offline.

## Digikala live read tests (2026-12-07, read-only, counts only)

All against `seller.digikala.com/open-api/v1/` with the correct
User-Agent. No live data was changed.

| Endpoint | Status | Result |
|---|---|---|
| GET /auth/scopes | 200 | 22 scopes |
| GET /profile/store | 200 | seller_code 1948836, store سنگستوون |
| GET /variants | 200 | 26 rows, 1 page |
| GET /orders | 200 | 2 rows |
| GET /questions | 200 | 6 rows, 4 unanswered |
| GET /profile/performance | 200 | satisfaction 100%, on-time 100% |
| GET /inventories | 200 | 26 rows |
| GET /packages | 200 | 4 rows |
| GET /products/seller | 200 | 1313 rows total |
| GET /orders/statistics | 200 | returned |
| GET /invoices | 200 | 1 row |
| GET /insight/sales-reports?range=last_30_days | 200 | 2 product rows |
| GET /insight/sales-reports?range=last_7_days | 200 | 1 product row |
| GET /insight/trend-sales-reports?range=last_30_days | 200 | returned |
| GET /insight/overview?range=last_7_days | 200 | returned |
| GET /orders/history | 200 | 14 rows |
| GET /lightening-deal/promotions | 200 | 6 rows |
| GET /returns | 404 | No route found |
| GET /search_ads, /search-ads | 404 | No route found |

Live client (`digikala_client.py`, mock_mode=False) verified end to
end with the same data: 26 products, 4 unanswered questions, 2 open
orders (earliest ship deadline 2026-12-09), 1 settlement, daily sales
history built from order history + open orders.

## Admin chat binding

- Bale: the owner had already sent `/start` twice to the Bale bot
  (seen in Bale `getUpdates` before deploy). That chat is seeded in
  `data/sangstone.db` as the Bale admin, so scheduler notifications
  (shipping reminders, settlements, weekly report) go to Bale.
- Telegram: `getUpdates` was empty on 2026-12-07 — no Telegram chat
  is bound yet. TODO for the owner: send `/start` to @sangstonebot
  on Telegram; `menu.start` then records the chat automatically and
  notifications will go to Telegram too.

## What is still NOT live

1. **Price change from the bot** — `change_price()` raises
   `DigikalaNotConfigured` in live mode. The spec documents
   `POST /open-api/v1/batch/variant/update` with
   `{deadline, items: [{variant_id, payload: {selling_price}}]}`, but
   no write has ever been executed against it. The queue records the
   request and reports failure; nothing is applied to the panel.
2. **Discount-code creation** — `create_discount_code()` raises
   `DigikalaNotConfigured` in live mode. The published spec has no
   voucher/discount-code creation endpoint.
3. **Returns in the bot** — the Open API has no returns endpoint
   (404 verified). `/returns` and the returns poll report no active
   returns. Returns are visible in the panel, not in the API.
4. **Search-ads stats** — the token has the `search_ads` scope, but
   the API has no search-ads route (404 verified). `/analytics`
   page 8 shows an empty list.
5. **Seller level** — the API has no seller-level endpoint.
   `/level` shows performance rates from `/profile/performance`
   (satisfaction, on-time delivery) instead of a level name.
6. **Voice transcription (Persian)** — still the "coming soon" stub
   from v1.4.0.
7. **Token refresh** — implemented, not yet executed live (see above).
8. **Recovery after a VM replacement is NOT verified.** The unit file
   in `/etc/systemd/system/` does not survive a replacement; the
   canonical copy is `~/workspace/sangstonebot/sangstonebot.service`
   and the DB/tokens persist under `~/workspace/`. After a
   replacement, reinstall with the commands in README.md and restart.

## Files changed in this deploy

- `bot.py` — two PTB apps, explicit setup call, 20-minute watchdog,
  quiet httpx logging.
- `config.py` — vault surrogates, project-relative Digikala tokens path.
- `digikala_client.py` — live Open API reads, token refresh, documented
  write gaps. Mock mode unchanged (smoke test still passes).
- `notifier.py` — NO_PROXY normalisation.
- `handlers/menu.py` — platform-aware user recording.
- `scheduler.py` — notifications routed by user platform.
- `seed_admin.py` — one-off Bale admin seed from observed getUpdates.
- `sangstonebot.service` — systemd unit (canonical copy).
- `.gitignore` — added `secrets/` (it was missing).
- `.env.example`, `README.md`, `BUILD_REPORT.md` — updated for deploy.

## v1.0.0 — 2026-12-07 ~16:43 Tehran (DB-first + UI redesign + versioning)

- Smoke: `SMOKE OK: handlers=26 mock_mode=True` + `SMOKE OK (db-first):
  refresh counts={orders: 4, orders_open: 2, orders_history: 2,
  sales_history: 30, products: 4, products_seller: 1313, questions: 2,
  packages: 1, shipments: 0, settlements: 1, performance: 1,
  promotions: 1, returns: 1, search_ads: 1} handlers reply from DB`
  (mock). Second identical mock refresh creates no duplicate rows.
- Service restarted twice during this release (PID 7178, then 8138 after
  two live-data fixes — see below); verified after final restart:
  `active (running)`, `live_digikala=True`, Telegram bot 8449990464 and
  Bale bot 2124372822 polling, scheduler 5 jobs including `data_refresh`
  (every 15 min), no errors in the current process journal (only the
  known PTB shutdown `TimedOut` lines from the stopped previous
  process).
- **Full live data pull** (startup `refresh_all`, completed 16:43
  Tehran, `refresh_all done` in journal): orders 15 total (2 open /
  14 history), variants/products 26, products/seller total 1350,
  questions 4 unanswered (6 total on the panel), packages 4,
  settlements 1, promotions 25 timeslots, sales_history 30 daily rows,
  performance 1, returns 0 (no API route), search_ads 0 (no API
  route), shipments 0. All 14 datasets in `cache_meta` with
  `last_updated_at 2026-12-07 16:43` Tehran, source live.
- **Live-data bugs found and fixed in this release:**
  1. `delivery_type` in `/packages` is a dict, not a string — the
     first startup refresh failed at `upsert_packages_cache` with
     `sqlite3.ProgrammingError: Error binding parameter 5`. Fixed in
     `digikala_client.get_packages` (dict → title) and hardened in
     `db._cache_str`.
  2. `/lightening-deal/promotions` returns calendar days with a
     `timeslots` dict, not promotion records — the first pull cached
     6 rows in `cache_meta` but 0 in `promotions_cache`. Fixed in
     `digikala_client.get_promotions` (one row per timeslot); second
     pull stored 25 timeslot rows.
  3. Questions cache holds the 4 *unanswered* questions only (the
     client filters `answer_count > 0`); the panel total is 6.
  4. `products_seller` is 1350 now vs 1313 at deploy time — the live
     count itself moved; the bot reports the live count.
- **Versioning (rule from the user):** version format is X.Y.Z;
  this release is **1.0.0**; feature updates bump by 0.1 (1.1.0,
  1.2.0, …), patches by 0.01 (1.0.1, 1.0.2, …). `VERSION` = 1.0.0,
  `CHANGELOG.md` has the v1.0.0 entry, `/version` shows it, release
  snapshot at `releases/v1.0.0/` (code + unit + docs; no secrets/,
  .env, live DB or tokens), rollback via `./rollback.sh 1.0.0`
  (dry-run tested; a non-existent version is rejected).
- **Announcement:** v1.0.0 announced by the bot itself to both bound
  admin chats (Telegram 2031059511, Bale 2128791021) after the final
  restart and full pull.
- No live order, price, product or panel data was changed in this
  release; read/architecture change only. No test message was sent
  except the v1.0.0 announcement above.
