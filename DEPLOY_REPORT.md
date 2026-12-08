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

## v1.1.0 — 2026-12-07 ~16:55 Tehran (login-code watcher + feature review)

- Smoke: `SMOKE OK: handlers=26 mock_mode=True`, DB-first refresh
  counts unchanged, plus `SMOKE OK (login-code watcher): dry-run +
  alert + dedup`.
- Service restarted with the watcher code; scheduler now has 6 jobs
  (`data_refresh` 15 min, `login_code_watch` 2 min, shipping
  reminders, settlements, weekly report, daily goal check). Verified
  after restart: `active (running)`, `live_digikala=True`, Telegram
  8449990464 + Bale 2124372822 polling, no errors in the current
  process journal.
- **Login-code watcher** (`login_code_watcher.py`, job
  `login_code_watch`): polls Gmail every 2 min for new Digikala
  seller-center code emails and alerts the bound admin chats
  (sender + time). Dry-run tested against the real mailbox
  (`--dry-run --since-days 30` found the 2026-11-16 code email,
  "WOULD ALERT", nothing sent, no state changed, no body read).
  Deduplication by Gmail message id in `data/login_code_seen.json`.
- **Known limitation:** the Gmail connector redacts the code digits
  to a `[credential:<uuid>]` placeholder in every output path
  (triage snippet, raw body, saved Markdown file — all verified on
  the 2026-11-16 email), so the bot can alert on arrival but cannot
  forward the digits. The watcher never reads a body and never
  stores/logs a code. Unblock: a Gmail read path that returns the raw
  code (not available from this machine today).
- **Feature review:** `FEATURE_REVIEW.md` (report only, nothing
  implemented). Suggested order: live price-change test on one
  variant, seller level via the unused `growth_coach` scope, Basalam
  stock sync for `/reorder`, search-ads/returns route discovery,
  token-refresh + recovery proof, voice transcription (needs a user
  decision on local model vs cloud key), discount codes / tickets /
  question answering only after their routes are found.
- Version bumped per the rule (feature +0.1): `VERSION` = 1.1.0,
  CHANGELOG entry added, snapshot at `releases/v1.1.0/`, rollback
  dry-run tested. No second announcement was sent (the only allowed
  message was the v1.0.0 announcement).
- No live order, price, product or panel data was changed.

## v1.1.0 — استقرار نهایی، ۲۰۲۶-۱۲-۰۷ ~۱۷:۴۷ تهران (رفع پررنگ بله + اعتبارسنجی پیش از شروع + بازیابی پس از تعویض ماشین)

- **رفع باگ پررنگ بله (گزارش کاربر ۱۷:۳۲):** متن‌های `<b>…</b>` در بله به‌صورت خام دیده می‌شدند. علت ریشه‌ای، تأییدشده از مستندات رسمی بله (docs.bale.ai، بخش sendMessage): بله پارامتر `parse_mode` ندارد — همه متن پیام‌ها Markdown است، پررنگ `*متن*`، ایتالیک `_متن_`، لینک `[متن](url)`. همچنین `DualNotifier.send_telegram`/`send_bale` هیچ `parse_mode` نمی‌فرستادند، پس اعلان‌ها در هر دو پلتفرم خام دیده می‌شدند. راه‌حل: `bale_bot.BaleBot` (زیرکلاس `telegram.Bot`) در همه ارسال/ویرایش، HTML ربات را با `utils.to_bale_markdown` به Markdown بله تبدیل می‌کند و `parse_mode` را حذف می‌کند؛ `notifier.send_telegram` حالا `parse_mode="HTML"` می‌فرستد و `send_bale` متن تبدیل‌شده بدون `parse_mode`. تلگرام بدون تغییر (HTML). `assert_no_html_leak` تضمین می‌کند هیچ تگی به بله نرسد. در همین اعتبارسنجی یک باگ دیگر هم پیدا و رفع شد: شماره پیش‌نویس‌ها با رقم لاتین نوشته می‌شد (`پیش‌نویس 1`) — حالا با `fa_num` رقم فارسی است.
- **اعتبارسنجی پیش از شروع (درخواست کاربر ۱۷:۳۲–۱۷:۳۳):** `smoke_test.py` ماتریس کامل دارد (همه هندلرها/دستورها، رندر هر دو پلتفرم، حذف‌شده‌ها، اثبات DB-first با خراب کردن کلاینت زنده، زمان‌بندی، توکن‌ها) و `preflight.py` همان تست‌ها را به‌صورت زنده، پیش از هر استارت سرویس، از طریق `ExecStartPre` در `sangstonebot.service` اجرا می‌کند — هر تستی خطا بدهد استارت متوقف می‌شود. چک‌های preflight (۸ مورد): ایمپورت‌ها؛ قالب‌بندی تلگرام+بله؛ شمسی ۲۰۲۶-۱۲-۰۷ = ۱۶ آذر ۱۴۰۵؛ فایل توکن‌های دیجی‌کالا (توکن تمدید معتبر تا ۱۴۰۶-۰۹-۱۱)؛ `getMe` تلگرام (۸۴۴۹۹۹۰۴۶۴) و بله (۲۱۲۴۳۷۲۸۲۲)؛ خوانایی دیتابیس (۱۴ ردیف `cache_meta`)؛ ساخت هر دو Application (هر کدام ۲۰ هندلر، اپ بله `BaleBot` است، بدون دستورهای حذف‌شده)؛ جاب‌های زمان‌بندی (۵ جاب، `data_refresh` هر ۱۵ دقیقه، بدون `login_code_watch`). نتیجه زنده در استارت نهایی: ۸/۸ PASS (در journal: `PREFLIGHT: 8/8 checks passed`، `ExecStartPre ... status=0/SUCCESS`).
- **پایداری (refresh isolation + retry روی ۵۰۲):** `cache.refresh_all` حالا هر دیتاست را جدا می‌گیرد؛ خطای یک دیتاست فقط هشدار می‌دهد و داده کش را نگه می‌دارد. `_get` علاوه بر retry روی timeout، روی ۵۰۲/۵۰۳/۵۰۴ موقت هم یک بار retry می‌کند.
- **تعویض ماشین در میانه انتشار (~۱۷:۳۹):** ماشین جایگزین شد؛ واحد `/etc/systemd/system/sangstonebot.service` از بین رفته بود (همان‌طور که مستند شده بود)، ولی `~/workspace/sangstonebot/` کامل سالم ماند (کد، `data/sangstone.db`، `secrets/`، `.venv`). بازیابی با همان دستورهای README انجام شد (`cp` واحد به `/etc`، `daemon-reload`، `enable`، `start`). این اولین اثبات عملی بازیابی پس از تعویض ماشین است.
- **استقرار نهایی:** سرویس `active (running)`، PID 4322، شروع ۱۴:۱۷:۵۴ UTC (۱۷:۴۷:۵۴ تهران)، `live_digikala=True`، تلگرام ۸۴۴۹۹۹۰۴۶۴ و بله ۲۱۲۴۳۷۲۸۲۲ در حال polling، ۵ جاب زمان‌بندی، بدون خطا در journal فرایند جاری (فقط هشدارهای timeout/read مربوط به کندی API دیجی‌کالا).
- **داده‌کشی کامل پس از استارت (refresh_all در ۱۴:۲۵:۲۶ UTC / ۱۷:۵۵:۲۶ تهران، ۸ دقیقه طول کشید — API دیجی‌کالا بسیار کند بود):** تازه شد — محصولات ۲۶، محصولات فروشنده ۱۳۵۰، سوال‌ها ۴، بسته‌ها ۴، محموله‌ها ۰، پروموشن‌ها ۲۵ تایم‌اسلات، مرجوعی ۰ (بدون مسیر API)، تبلیغات جستجو ۰ (بدون مسیر API). این دور نتوانست بگیرد و کش ۱۶:۴۶ را نگه داشت — سفارش‌ها ۱۵ (۲ باز / ۱۴ تاریخچه؛ `/orders/history` دو بار timeout ۴۵ ثانیه‌ای)، تسویه‌ها ۱ (`/invoices` دو بار timeout)، عملکرد ۱، تاریخچه فروش ۳۰ ردیف (وابسته به سفارش‌ها). `refresh_all done` ثبت شد؛ `data_refresh` هر ۱۵ دقیقه به‌صورت خودکار دوباره تلاش می‌کند. هیچ داده زنده‌ای تغییر نکرد.
- **اعلان نسخه ۱٫۱٫۰:** دو پیام جداگانه از خود ربات به هر دو چت ادمین متصل (تلگرام ۲۰۳۱۰۵۹۵۱۱، بله ۲۱۲۸۷۹۱۰۲۱) فرستاده شد — (۱) یادداشت انتشار، (۲) راهنمای استفاده. متن پیام اول درباره رونویسی صوتی و کد ورود صادقانه نوشته شد: رونویسی صوتی هنوز در دسترس نیست (Muse نمی‌تواند فایل صوتی را بشنود؛ سرویس رونویسی ابری لازم است) و کد ورود فقط به‌صورت هشدار فرستنده+زمان است، نه خود ارقام کد (ارقام توسط اتصال Gmail سانسور می‌شوند).
- نسخه‌بندی: `VERSION` = 1.1.0، ورودی CHANGELOG، اسنپ‌شات `releases/v1.1.0/` (بعد از آخرین تغییر همگام‌سازی شد)، `rollback.sh 1.1.0 --dry-run` موفق.

## v1.1.1 — پچ UI/UX (طرح B)، ۲۰۲۶-۱۲-۰۷ ~۱۹:۱۹ تهران

- فرایند ۴ مرحله‌ای کاربر: ۴ ساب‌ایجنت بررسی طراحی → کوتاه‌فهرست ۴ طرح →
  تست هر طرح روی قابلیت‌های واقعی ربات (سفارش‌ها، سوال‌ها/پیش‌نویس‌ها،
  پیشنهاد قیمت، تحلیل‌ها، هدف، تسویه، سفارش مجدد، به‌روزرسانی، کد ورود،
  صف صوتی، راهنمای /start) در تلگرام + بله → پیاده‌سازی فقط برنده (B،
  میانگین ~۴٫۵). رکورد: `UI_DESIGN_VARIANTS.md`.
- نسخه‌بندی: `VERSION` = 1.1.1، ورودی CHANGELOG، اسنپ‌شات `releases/v1.1.1/`
  (کد + واحد + مستندات، بدون secrets/، توکن، .env، دیتابیس زنده)،
  `rollback.sh 1.1.1 --dry-run` موفق.
- پیش‌استارت: preflight حالا ۹ چک (چک جدید «UI design B») — در ژورنال
  `PREFLIGHT: 9/9 checks passed`. اسموک‌تست کامل پاس شد
  (`SMOKE OK: handlers=23 mock_mode=True`).
- استقرار: واحد systemd از نسخه کانونی دوباره نصب شد (ماشین تعویض شده بود و
  `/etc/systemd/system/sangstonebot.service` وجود نداشت؛ فرایند زنده‌ای هم
  نبود). سرویس `active (running)`، PID 2721، شروع ۱۹:۱۹:۲۴ تهران؛
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال polling،
  ۵ جاب اسکجولر، بدون خطا در ژورنال فرایند جاری.
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users تأیید شد)؛ نتیجه `{'telegram': True, 'bale': True}`.

## v1.1.2 — پچ دکمه‌ها (طرح B)، ۲۰۲۶-۱۲-۰۷ ~۱۹:۳۶ تهران

- فرایند ۴ مرحله‌ای کاربر (همان v1.1.1): ۴ ساب‌ایجنت بررسی دکمه‌ها →
  کوتاه‌فهرست ۵ طرح → تست هر طرح روی قابلیت‌های واقعی ربات در تلگرام +
  بله → پیاده‌سازی فقط برنده (B، میانگین ~۴٫۸). رکورد: `UI_BUTTON_DESIGNS.md`.
- نسخه‌بندی: `VERSION` = 1.1.2، ورودی CHANGELOG، اسنپ‌شات `releases/v1.1.2/`
  (کد + واحد + مستندات، بدون secrets/، توکن، .env، دیتابیس زنده)،
  `rollback.sh 1.1.2 --dry-run` موفق.
- پیش‌استارت: preflight حالا ۱۰ چک (چک جدید «buttons v1.1.2») — در ژورنال
  `PREFLIGHT: 10/10 checks passed`. اسموک‌تست کامل پاس شد
  (`SMOKE OK: handlers=24 mock_mode=True`).
- استقرار: سرویس `active (running)`، PID 5189، شروع ۱۹:۳۶:۰۸ تهران؛
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال polling،
  ۵ جاب اسکجولر، بدون خطا در ژورنال فرایند جاری.
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- مبنای زمان پاسخ (KPI کاربر ۱۹:۳۱: زیر ۵۰۰ میلی‌ثانیه): اسموک‌تست
  آفلاین هر هندلر DB-first را زمان گرفت — ۲ تا ۵ میلی‌ثانیه.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users تأیید شد)؛ نتیجه `{'telegram': True, 'bale': True}`.

## v1.1.3 — پچ عملکرد / ریفکتور (KPI ‏۵۰۰ میلی‌ثانیه)، ۲۰۲۶-۱۲-۰۷ ~۱۹:۵۳ تهران

- تصمیم (با اندازه‌گیری ۴ ساب‌ایجنت): ماندن در پایتون — بازنویسی
  Go/Rust فقط ۵ تا ۲۰ میلی‌ثانیه می‌داد و هیچ گلوگاهی را رفع نمی‌کرد.
  رکورد: `PERFORMANCE.md`.
- نسخه‌بندی: `VERSION` = 1.1.3، ورودی CHANGELOG، اسنپ‌شات `releases/v1.1.3/`
  (کد + واحد + مستندات، بدون secrets/، توکن، .env، دیتابیس زنده)،
  `rollback.sh 1.1.3 --dry-run` موفق.
- پیش‌استارت: preflight حالا ۱۱ چک (چک جدید «speed gate 500ms» — زمان
  هندلر ۳ تا ۷ میلی‌ثانیه؛ هندلرهای بدون حالت non-blocking؛ هندلر خطا
  ثبت شده) — در ژورنال `PREFLIGHT: 11/11 checks passed`. اسموک‌تست کامل
  پاس شد (`SMOKE OK: handlers=24 mock_mode=True`): ۱۰ هندلر ۳ تا ۷
  میلی‌ثانیه، حلقه هنگام چک ۵۰۰ میلی‌ثانیه‌ای جیمیل آزاد (سفارش‌ها در
  ۵ میلی‌ثانیه جواب داد)، صفحه سفارش در مقیاس ۱۰ هزار ردیف ۹ میلی‌ثانیه.
- استقرار: سرویس `active (running)`، PID 23395، شروع ۱۹:۵۳:۲۳ تهران؛
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال polling،
  ۵ جاب اسکجولر، بدون خطا در ژورنال فرایند جاری (۴ خط ERROR/Tracback در
  ژورنال مربوط به فرایند قبلی PID 5189 هنگام خاموش شدن است، بی‌خطر).
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- دور تازه‌کردن: **۱۲٫۱ ثانیه** (قبلاً ~۴۸ تا ۵۱ ثانیه). نمودارها پیش‌رندر
  شدند (sales ‏۳۱۴۱۳ بایت، forecast ‏۴۵۲۸۸ بایت). دیتابیس حالا WAL است.
- پروب زنده (ارسال → ویرایش → حذف، بعد حذف شد): تلگرام ارسال ۱۰۳۸ /
  ویرایش ۲۴۸ / حذف ۲۳۹ میلی‌ثانیه؛ بله ارسال ۸۵۵ / ویرایش ۲۵۲ / حذف
  ۲۶۲ میلی‌ثانیه. ارسال اول کند است (~۱ ثانیه، اتصال سرد از پروکسی)؛
  ویرایش/حذف گرم ~۲۵۰ میلی‌ثانیه. KPI ‏۵۰۰ میلی‌ثانیه سمت هندلر با حاشیه
  زیاد پاس می‌شود؛ رفت‌وبرگشت شبکه دست ربات نیست و متغیر است — جزئیات
  صادقانه در `PERFORMANCE.md`.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users تأیید شد)؛ نتیجه `{'telegram': True, 'bale': True}`.

## v1.1.4 — پچ زبان نمودارها (متن داخل نمودار انگلیسی)، ۲۰۲۶-۱۲-۰۷ ~۱۹:۵۷ تهران

- تغییر (فقط نمودارها): عنوان «Daily Sales — Last 14 Days» /
  «Sales Forecast — Next 30 Days»، محور «Amount (Toman)»، راهنما
  «Past» / «Forecast»، تاریخ‌ها «Dec 7» (میلادی کوتاه،
  `utils.fmt_chart_date`)؛ فونت DejaVu Sans به‌جای Noto Sans Arabic
  (هشدارهای Glyph 8212/108/112 رفع شد)؛ محافظ `_assert_english`
  رشته فارسی را پیش از رندر رد می‌کند. متن پیام‌ها/دکمه‌ها/تاریخ‌ها
  همچنان فارسی و شمسی است.
- نسخه‌بندی: `VERSION` = 1.1.4، ورودی CHANGELOG، اسنپ‌شات `releases/v1.1.4/`
  (کد + واحد + مستندات، بدون secrets/، توکن، .env، دیتابیس زنده)،
  `rollback.sh 1.1.4 --dry-run` موفق.
- پیش‌استارت: preflight حالا ۱۲ چک (چک جدید «chart language English» —
  رندر هر دو نمودار با warnings-as-errors، فونت DejaVu Sans، محافظ
  فارسی، صفحه‌های ۲ و ۵ تحلیل‌ها) — در ژورنال
  `PREFLIGHT: 12/12 checks passed`. اسموک‌تست کامل پاس شد
  (`SMOKE OK: handlers=24 mock_mode=True`): صفحه‌های نمودار ۵
  میلی‌ثانیه (KPI ‏۵۰۰ میلی‌ثانیه).
- استقرار: سرویس `active (running)`، PID 24420، شروع ۱۹:۵۷:۳۹ تهران؛
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال polling،
  ۵ جاب اسکجولر، بدون هشدار Glyph و بدون خطا در ژورنال فرایند جاری
  (خطاهای TimedOut در ژورنال مربوط به خاموش شدن فرایند قبلی PID 23395 است).
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- نمودارهای کش‌شده: دور تازه‌کردن هنگام استارت (۱۹:۵۷) هر دو نمودار را
  با کد جدید پیش‌رندر کرد (sales ‏۳۶۶۶۵ بایت، forecast ‏۴۵۲۸۸ بایت،
  مهر 2026-12-07 19:57)؛ رندر مجدد صریح همان بایت‌ها را داد و هر دو
  PNG به‌صورت چشمی بررسی شدند — انگلیسی تمیز، بدون متن فارسی.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users تأیید شد)؛ نتیجه `{'telegram': True, 'bale': True}`.

## v1.1.5 — پچ تاریخ نمودارها (شمسی-انگلیسی) + فونت SF Pro + رفع پولینگ بله، ۱۶ آذر ۱۴۰۵

- **تغییر (فقط نمودارها):** تاریخ‌ها شمسی-انگلیسی شدند — «16 Azar» به‌جای
  «Dec 7» میلادی در ۱٫۱٫۴ (`utils.fmt_chart_date` با `EN_JALALI_MONTHS`؛
  تأیید تبدیل: 2026-12-07 → «16 Azar»، 2026-03-21 → «1 Farvardin»،
  2026-11-16 → «25 Aban»، 2026-11-23 → «2 Azar»، 2026-05-08 →
  «18 Ordibehesht»)؛ فونت SF Pro Text (نسخه 22.3d1e4، © Apple Inc.)
  از DMG رسمی اپل (`SF-Pro.dmg` از devimages-cdn.apple.com ←
  SFProFonts.pkg ← SF-Pro-Text-{Regular,Medium,Semibold,Bold}.otf) در
  `fonts/` همراه ربات؛ محافظ `_assert_english` همچنان رشته فارسی را
  پیش از رندر رد می‌کند. متن پیام‌ها/دکمه‌ها/تاریخ‌ها همچنان فارسی و
  شمسی است.
- **رفع پولینگ بله (قطعی ۲۰:۲۶–۲۰:۲۸ روز ۱۶ آذر):** چهار ضربه کاربر
  («📦 سفارش‌ها»، «➕ بیشتر»، چت 2128791021) در getUpdates بله معلق
  ماند و پولینگ ربات هرگز مصرفشان نکرد — بدون هیچ خطای بله در ژورنال
  و با getMe سالم؛ پس از rollback به ۱٫۱٫۴ و ری‌استارت (PID 27914،
  ۲۰:۳۰) بله دوباره کار کرد و کاربر تأیید کرد. علت دقیق آن توقف خاص
  از شواهد باقی‌مانده **قابل اثبات نیست**: هیچ خطای پولینگ بله بین
  ۱۶:۳۵:۲۴ و ۱۶:۵۹:۲۸ UTC در ژورنال نیست؛ long-poll با read_timeout
  ۱۵ ثانیه‌ای نمی‌تواند برای همیشه گیر کند؛ ری‌استارتِ عاملِ
  تلاش اولِ ۱٫۱٫۵ حالت حافظه را از بین برد. فرضیه‌های بررسی‌شده:
  (الف) گیر کردن long-poll در پروکسی — با سقف ۱۵ ثانیه‌ای
  read_timeout سازگار نیست؛ (ب) دو پولر هم‌زمان — هیچ فرایند دومی
  نبود و پولر دوم به‌روزرسانی‌ها را مصرف (تأیید) می‌کرد نه معلق
  نگه می‌داشت؛ (ج) گیر کردن حلقه رویداد در کار همگام — هیچ کار
  همگام چنددقیقه‌ای در آن بازه در ژورنال نیست (data_refresh
  ۲۰:۲۷:۴۲ فقط ۱۲٫۹ ثانیه طول کشید)؛ (د) اشباع پول اتصال — در
  ژورنال دو بار اثبات شد (۱۶:۵۹:۲۸ پاک‌سازی خاموشی و ۱۷:۰۱:۱۹
  CallbackQuery.answer با «Pool timeout») اما تست زنده هم‌زمان
  (long-poll در حال اجرا + ۳ فراخوانی getMe) با pool=1 هم موفق بود،
  پس اشباع پول به‌تنهایی توقفِ مصرف به‌روزرسانی را توضیح نمی‌دهد.
  رفع‌شده (هر دو دفاعی و مستند): پول‌های جداگانه پولینگ/ارسال
  (۲/۸) و نگهبان کهنگی پولینگ (۱۸۰ ثانیه).
- **تست زنده پول (work/v115/pool_test*.py، فایل‌های موقت، استقرار
  نشد):** getUpdates بدون offset (فقط‌خواندنی، هرگز تأیید نمی‌کند)
  + getMe هم‌زمان: long-poll بله واقعا نگه داشته می‌شود
  (timeout=5 بعد از ~۶٫۵ ثانیه `()` برمی‌گرداند) و getMe هم‌زمان
  با pool=1 هم در ~۱ ثانیه موفق است — پس pool=1 به‌تنهایی جلوی
  ارسال هم‌زمان را نمی‌گیرد؛ اما ژورنال اثبات می‌کند در هم‌روندی
  واقعی (استارت/خاموشی + ضربه کاربر + رفرش) خطای «Pool timeout»
  رخ می‌دهد، پس جداسازی پول‌ها موجه است.
- **تست نگهبان (watchdog_test.py، موقت):** پول‌ها ۲/۸ و اشیای
  مجزا؛ مهر `last_poll_ok` حتی هنگام TimedOut پول هم جلو می‌رود
  (finally)؛ مهر تازه کهنه نیست، مهر ۲۰۰ ثانیه‌ای کهنه است. نکته
  مهم: پیچیدن مستقیم `bot.get_updates` ناممکن است — PTB با
  AttributeError جلوی set کردن متد را می‌گیرد (در تست کپی گرفته
  شد، پیش از استقرار رفع شد)؛ به‌جای آن `post()` آبجکت درخواست
  پولینگ پیچیده شد (PTB فقط getUpdates را از `_request[0]` می‌گذراند).
- **انضباط بازسازی:** همه کار در کپی جداگانه (`work/v115/`) انجام شد،
  هرگز در درخت زنده؛ SF Pro اول نصب شد؛ preflight آخر به‌روز شد؛
  استقرار فقط پس از preflight ‏۱۲/۱۲ در کپی. (تلاش اول ۱٫۱٫۵ درخت
  زنده را ویرایش کرده بود و چک preflightِ فونتِ هنوز نصب‌نشده باعث
  حلقه ری‌استارت شده بود تا rollback به ۱٫۱٫۴.)
- نسخه‌بندی: `VERSION` = 1.1.5، ورودی CHANGELOG، اسنپ‌شات
  `releases/v1.1.5/` (کد + واحد + مستندات + فونت‌ها، بدون secrets/،
  توکن، .env، دیتابیس زنده)، `rollback.sh 1.1.5 --dry-run` موفق.
- پیش‌استارت: preflight همچنان ۱۲ چک — چک نمودار حالا «chart dates
  Jalali-English (SF Pro Text)» و چک ساخت اپلیکیشن پول‌های ۲/۸ را
  بررسی می‌کند؛ در کپی `PREFLIGHT: 12/12 checks passed`.
  اسموک‌تست کامل در کپی پاس شد
  (`SMOKE OK: handlers=24 mock_mode=True`): صفحه‌های نمودار ۷ تا ۸
  میلی‌ثانیه (KPI ‏۵۰۰ میلی‌ثانیه).
- نکته جانبی (خارج از محدوده این پچ، رفع نشد): جاب
  `shipping_reminders` هر ۳۰ دقیقه با TypeError می‌میرد
  («can't subtract offset-naive and offset-aware datetimes» در
  `scheduler.py:105`) — یادآوری‌های ارسال هرگز فرستاده نمی‌شوند؛
  نیازمند پچ جداگانه است.

- استقرار: سرویس `active (running)`، PID 34406، شروع ۲۰:۵۰:۵۸ تهران
  (17:20:58 UTC)؛ `live_digikala=True`، تلگرام 8449990464 + بله
  2124372822 در حال polling، ۵ جاب اسکجولر، ۰ خطا در ژورنال فرایند
  جاری (تنها ERROR در پنجره مربوط به خاموش شدن فرایند قبلی PID 27914
  است — پاک‌سازی get_updates هنگام توقف، مصنوع PTB). در ژورنال زنده
  `PREFLIGHT: 12/12 checks passed`.
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۵، تاریخچه فروش ۳۰ روز؛
  رفرش ۱۳٫۲ ثانیه.
- نمودارهای کش‌شده: دور تازه‌کردن هنگام استارت (۲۰:۵۱) هر دو نمودار را
  با کد جدید پیش‌رندر کرد (sales ‏۳۸۳۳۷ بایت، forecast ‏۴۴۷۵۸ بایت)؛
  نمودار فروش زنده به‌صورت چشمی بررسی شد — برچسب‌های «3 Azar» تا
  «16 Azar»، فونت SF Pro، بدون متن فارسی. (داده‌ها کم‌پشت‌اند — دو
  روز فروش بزرگ — داده واقعی است، نه نقص نمودار.)
- بله: پس از استقرار `getupdates` خالی برگشت (`{"ok": true, "result": []}`)
  — هیچ به‌روزرسانی معلقی نیست؛ پولینگ زنده همه‌چیز را مصرف می‌کند.
  هیچ پیام آزمایشی به کاربر فرستاده نشد.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users با ستون user_id تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.

## v1.2.0 — پچ فیلتر سفارش‌ها (فیلتر بر اساس وضعیت + اطلاعات بیشتر سفارش)، ۱۶ آذر ۱۴۰۵

- **تغییر:** فهرست /orders با پنج چیپ وضعیت فیلتر می‌شود (`همه` /
  `🚚 برای ارسال` / `پردازش` / `لغوشده` / `مرجوع‌شده`) با شمارش
  زنده از یک aggregate در SQL (گروه‌ها: ship = awaiting_shipment +
  awaited_drop_off + delayed_drop_off؛ proc = pending + processing +
  processed + edited؛ cancel = canceled + rejected؛ return =
  returned). «برای ارسال» نمای اصلی است و بر اساس مهلت ارسال
  مرتب می‌شود (نزدیک‌ترین اول)؛ خط‌هایش مهلت را نشان می‌دهند.
  جزئیات سفارش: ثبت با روز هفته، مهلت ارسال با روز هفته + زمان
  باقی‌مانده (فقط سفارش باز و فقط وقتی دیجی‌کالا واقعا مهلت داده
  باشد — هرگز ساخته نمی‌شود)، و شناسه تنوع کالا. بازگشت از جزئیات
  فیلتر + صفحه را حفظ می‌کند؛ «دیدن داده‌های تازه» نمای فیلترشده
  را دوباره رندر می‌کند. فیلتر DB-first است — هیچ فراخوانی زنده
  دیجی‌کالا هنگام ضربه زدن.
- **رفع باگ یادآوری ارسال (یافته ممیزی مهلت):** جاب
  `shipping_reminders` هر ۳۰ دقیقه با TypeError می‌مرد («can't
  subtract offset-naive and offset-aware datetimes» در
  `scheduler.py:105`) — یادآوری‌های ۲۴/۶ ساعته احتمالا هرگز زنده
  فرستاده نشدند. تأیید شد: کد قدیمی روی مهلت واقعیِ تهران‌محور
  ذخیره‌شده TypeError می‌دهد؛ کد جدید (`now` تهران‌محور +
  `parse_gregorian`) روی دیتابیس آزمایشی با ۲ سفارش باز واقعی
  (مهلت ۹ و ۱۰ آذر) بدون خطا و بدون ارسال زنده اجرا شد (هیچ سفارشی
  در پنجره ۲۴/۶ ساعته نبود).
- **انضباط بازسازی و ریبیس:** کار در کپی جداگانه
  (`work/orders-filter/`, پایه ۱٫۱٫۴) ساخته شد و روی درخت زنده
  ۱٫۱٫۵ ریبیس شد (`work/v120/`): فایل‌های `db.py`،
  `handlers/orders.py`، `handlers/refresh.py` و `scheduler.py`
  در ۱٫۱٫۵ دست‌نخورده بودند پس از کپی برداشته شدند؛ `utils.py`
  پایه ۱٫۱٫۵ ماند و فقط افزودنی‌های روز هفته/زمان باقی‌مانده روی
  آن اعمال شد (`fmt_chart_date` شمسی-انگلیسی «16 Azar» حفظ شد)؛
  چک ۱۱ preflight (نمودار، SF Pro) دست‌نخورده ماند و چک ۱۲
  فیلتر سفارش بعد از آن اضافه شد (مجموع ۱۳ چک)؛ تست‌های نمودار
  ۱٫۱٫۵ و تست‌های فیلتر هر دو حفظ شدند؛ `charts.py` و
  `handlers/analytics.py` نسخه ۱٫۱٫۵ دست‌نخورده ماندند. تست کپی:
  اسموک‌تست کامل در کپی پاس شد
  (`SMOKE OK: handlers=24 mock_mode=True`) و preflight در کپی
  ۱۳/۱۳؛ نکته محیط تست: symlink موقت `work/v120/secrets` اول به
  `../secrets` اشتباه اشاره می‌کرد (به `work/secrets` می‌رسید) و
  بخش logincode اسموک با FileNotFoundError شکست — با
  `../../secrets` اصلاح شد؛ و اجرای اسموک با `USE_VAULT_TOKENS=1`
  تست «SystemExit بدون توکن» را می‌شکند (توکن از والت می‌آید)، پس
  اسموک نهایی بدون آن متغیر اجرا شد. فقط ۹ فایل به درخت زنده
  منتقل شد و preflight از خود درخت زنده هم ۱۳/۱۳ شد.
- نسخه‌بندی: `VERSION` = 1.2.0، ورودی CHANGELOG بالای ورودی ۱٫۱٫۵،
  اسنپ‌شات `releases/v1.2.0/` (کد + واحد + مستندات، بدون secrets/،
  توکن، .env، دیتابیس زنده)، `rollback.sh 1.2.0 --dry-run` موفق.
- استقرار: سرویس `active (running)`، PID 36596، شروع ۲۰:۵۶:۱۴ تهران
  (17:26:14 UTC)؛ `live_digikala=True`، تلگرام 8449990464 + بله
  2124372822 در حال polling، ۵ جاب اسکجولر، در ژورنال فرایند جاری
  ۰ خطا به‌جز یک Conflict در ۱۷:۲۶:۵۹ که خودِ فراخوانی تشخیصی
  getUpdates من از بیرون باعث آن شد (پولینگ ربات پس از آن بی‌خطا
  ادامه داد؛ تنها ERROR پنجره مربوط به خاموش شدن فرایند قبلی PID
  34406 است). در ژورنال زنده `PREFLIGHT: 13/13 checks passed`.
- پول کامل زنده (فقط شمارش، بدون تغییر داده): سفارش‌ها ۱۵ (۲ باز)،
  سابقه سفارش‌ها ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۴، تسویه‌ها ۱، پروموشن‌ها ۲۵، تاریخچه فروش ۳۰ روز؛
  رفرش ۱۲٫۵ ثانیه.
- بله: پس از استقرار `getupdates` خالی برگشت (`{"ok": true, "result": []}`)
  — هیچ به‌روزرسانی معلقی نیست؛ پولینگ زنده همه‌چیز را مصرف می‌کند.
  هیچ پیام آزمایشی به کاربر فرستاده نشد (تأیید ضربه فیلتر در بله
  بر عهده کاربر است — با یک ضربه روی چیپ «برای ارسال» در بله
  آزمایش می‌شود).
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام 2031059511،
  بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.

## v1.2.1 — پچ قابلیت اطمینان (بازیابی خودکار)، ۱۷ آذر ۱۴۰۵

### سابقه خرابی (ممیزی ۴ ساب‌ایجنت، فقط از شواهد)

| # | علت | قدرت شواهد |
|---|---|---|
| 1 | تعویض ماشین واحد `/etc` را پاک می‌کند | اثبات‌شده — ۵ قطعی در ۲ روز؛ ۴ بار در ۱۷ آذر (۰۸:۲۳، ۰۹:۱۷، ۱۰:۱۷، ۱۰:۴۹)؛ مجموع ≥۸۲ دقیقه قطعی شناخته‌شده + یک بازه شبانه نامعلوم |
| 2 | حلقه ری‌استارت پری‌فلایت از ویرایش نیمه‌کاره در درخت زنده (فونت SF Pro نصب‌نشده) | اثبات‌شده — ۲۰۲۶-۱۲-۰۷ ۲۰:۲۹، بازگشت به ۱٫۱٫۴ در ۲۰:۳۰ |
| 3 | کرش TypeError در `shipping_reminders` (naive در برابر aware) | اثبات‌شده پیش از رفع؛ رفع در ۱٫۲٫۰؛ رفتار پس از رفع هنوز در ژورنال باقی‌مانده مشاهده نشده (۰ ردیف در `notifications_log`) |
| 4 | اتمام استخر اتصال (pool_size=1، «Pool timeout») | اثبات‌شده به‌عنوان نقص؛ رفع در ۱٫۱٫۵ (استخرهای ۲/۸) |
| 5 | توقف بی‌صدای پولینگ بله ۲۰:۲۶–۲۰:۲۸ | رویداد اثبات‌شده، علت اثبات‌نشده؛ استخر جداگانه + نگهبان ۱۸۰ ثانیه‌ای دفاع هستند |
| 6 | خطای شبکه تلگرام ۲۰:۰۵ | اثبات‌نشده — صفر مورد در همه منابع باقی‌مانده |
| 7 | خرابی رفرش توکن / قفل دیتابیس / OOM / حلقه کرش دیگر | هیچ مدرکی نیست؛ رفرش توکن هر بار موفق بوده است |

محدودیت مهم شواهد: ژورنال ۲۰۲۶-۱۲-۰۷ با تعویض ماشین پاک شد؛ فقط
یک بوت در `journalctl --list-boots` باقی مانده است. به همین دلیل
`data/poll_health.json` اضافه شد تا سن پولینگ بیرون از حافظه فرایند
و بیرون از ژورنال هم قابل مشاهده باشد.

### تغییرات

- **کرون نگهبان ۵ دقیقه‌ای** `sangstone-bot-watchdog-5min` (هدف
  `sangstone-bot-rebuild`، کرون ران‌تایم، هر ۵ دقیقه، تایم‌اوت ۶۰۰
  ثانیه): نگهبان ۰ (خانه آماده نیست → بی‌صدا خارج شو)، چک ۱ (واحد
  نیست → نصب از کپی کانونی)، چک ۲ (سرویس غیرفعال → `reset-failed`
  بعد start)، چک ۳ (دقیقاً یک فرایند)، چک ۴ (تازگی `cache_meta`
  بیش از ۳۰ دقیقه یا سن پولینگ بیش از ۱۸۰ ثانیه → فقط آن‌وقت
  پروب read-only `getUpdates` بدون offset؛ ۴۰۹ یعنی سالم است)،
  تأیید (فعال + پری‌فلایت ۱۴/۱۴ + هر دو polling + رفرش کامل +
  getMe هر دو پلتفرم)، پیام فارسی به کاربر فقط هنگام بازیابی/شکست،
  ثبت یک خط در `hidden_files/watchdog-run-log.md` هنگام اقدام.
  نگهبان ساعتی قدیمی به‌عنوان پشتیبان نگه داشته شد و بدنه‌اش هم
  `reset-failed` را یاد گرفت.
- **واحد:** `StartLimitIntervalSec=300` و `StartLimitBurst=5` از
  `[Service]` به `[Unit]` منتقل شدند (در `[Service]` ژورنال ثابت
  می‌کند نادیده گرفته می‌شدند: "Unknown key name
  'StartLimitIntervalSec' in section 'Service', ignoring" — مقدار
  مؤثر قبلی ۱۰ ثانیه/۵ بود)؛ `TimeoutStartSec=180`،
  `MemoryMax=512M`، `CPUQuota=50%`، `OOMScoreAdjust=-200`.
- **deploy.sh (جدید):** تنها مسیر استقرار — نسخه + `--from
  <copy-dir>`، رد کردن کپیِ دارای secrets/data/.env، رد کردن درخت
  زنده ناشناخته، اسنپ‌شات قبل از ارتقا، نصب واحد قبل از گیت‌ها،
  اسموک + پری‌فلایت در کپی، ارتقا، تأیید با حلقه انتظار (نه sleep
  ثابت)، بازگشت خودکار در صورت شکست تأیید.
- **rollback.sh:** `sleep 5` (که روی بازگشت موفق هم خطای کاذب
  می‌داد، چون پری‌فلایت به‌تنهایی ~۱۱ ثانیه طول می‌کشد) با حلقه
  انتظار تا ۱۲۰ ثانیه جایگزین شد؛ `reset-failed` قبل از start؛
  تأیید پری‌فلایت + هر دو polling؛ اسنپ‌شات درخت فعلی قبل از
  بازنویسی.
- **bot.py:** نگهبان هر ۶۰ ثانیه سن پولینگ هر پلتفرم را با INFO
  ثبت می‌کند و `data/poll_health.json` را می‌نویسد.
- **digikala_client.py:** `_refresh()` توکن رفرش قبلی را نگه
  می‌دارد اگر پاسخ آن را نداشته باشد و پس از ذخیره هر دو توکن را
  بررسی می‌کند.
- پری‌فلایت حالا ۱۴ چک (چک جدید «reliability v1.2.1»)؛ اسموک‌تست
  بخش قابلیت اطمینان دارد (واحد، حفظ توکن رفرش، deploy.sh،
  rollback.sh).
- نسخه‌بندی: `VERSION` = 1.2.1، ورودی CHANGELOG، اسنپ‌شات
  `releases/v1.2.1/` (کد + واحد + مستندات، بدون secrets/، توکن،
  .env، دیتابیس زنده)، `rollback.sh 1.2.1 --dry-run` موفق.

### استقرار و آزمون تزریق خطا

- استقرار با `deploy.sh` (خود اسکریپت جدید، dogfood): گیت‌ها در کپی
  پاس شدند (اسموک کامل + پری‌فلایت ۱۴/۱۴)؛ اسنپ‌شات
  `releases/v1.2.1/` ساخته شد؛ سرویس با PID 8418 در ۱۱:۰۳:۰۴ تهران
  بالا آمد (پری‌فلایت ۱۴/۱۴، هر دو polling، رفرش ۱۲٫۰ ثانیه، ۰ خطا).
- **دو باگ deploy.sh در حین استقرار پیدا و رفع شد** (هر دو باعث
  استقرار ناقص نشدند — گیت‌ها جلوی استقرار خراب را گرفتند):
  1. چک ۱۴ پری‌فلایت با `Path.home()` دنبال فایل تعریف کرون
     می‌گشت؛ زیر systemd مقدار HOME برابر `/root` است، نه
     `/home/hatch` — استارت اول با ۱۳/۱۴ شکست. رفع: مسیر مطلق.
  2. حلقه تأیید `journalctl | grep -q` زیر `set -o pipefail`
     همیشه شکست می‌خورد: `grep -q` با اولین تطابق خارج می‌شود،
     journalctl با SIGPIPE می‌میرد (خروج ۱۴۱) و pipefail آن را به
     شکست خط لوله تبدیل می‌کند — حتی وقتی خط‌ها در ژورنال بودند.
     همین باگ باعث شد استقرار سالم ۱٫۲٫۱ به‌صورت خودکار rollback
     شود (fail-safe درست کار کرد، اما چک اشتباه بود). رفع: یک‌بار
     capture کردن ژورنال + تطابق با الگوی bash، پنجره ۱۰ دقیقه
     (نه ۲ دقیقه — خط‌ها در حلقه ۱۲۰ ثانیه‌ای از پنجره خارج
     می‌شدند). همین رفع در `rollback.sh` هم اعمال شد.
- **آزمون تزریق خطا ۱ — توقف سرویس:** سرویس در ۱۱:۰۳:۳۴ متوقف شد؛
  اجرای دستی کرون نگهبان ۵ دقیقه‌ای آن را در ۱۱:۰۳:۵۶ برگرداند
  (PID 8707) — **زمان بازیابی ۲۲ ثانیه**؛ پری‌فلایت ۱۴/۱۴، هر دو
  polling، رفرش ۱۰٫۷ ثانیه، getMe هر دو پلتفرم، سن پولینگ ۱۰/۷٫۸
  ثانیه؛ کاربر به فارسی مطلع شد؛ خط در `watchdog-run-log.md`
  ثبت شد.
- **آزمون تزریق خطا ۲ — شبیه‌سازی تعویض ماشین:** واحد از `/etc`
  حذف و سرویس در ۱۱:۰۶:۵۰ متوقف شد؛ اجرای کرون واحد را از کپی
  کانونی دوباره نصب کرد و سرویس را در ۱۱:۰۷:۱۰ برگرداند (PID
  9170) — **زمان بازیابی ۲۰ ثانیه**؛ پری‌فلایت ۱۴/۱۴، هر دو
  polling، رفرش ۱۲٫۲ ثانیه، واحد با کپی کانونی یکسان،
  `poll_health.json` جاری (سن پولینگ ~۱۰/۸ ثانیه).
- وضعیت نهایی: سرویس `active (running)`، PID 9170، نسخه ۱٫۲٫۱،
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال
  polling، ۵ جاب اسکجولر، ۰ خطا در ژورنال فرایند جاری؛ پول کامل
  زنده (فقط شمارش): سفارش‌ها ۱۵ (۲ باز)، سابقه ۱۴، محصولات ۲۶،
  کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴، بسته‌ها ۴، تسویه‌ها ۱،
  پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- اعلام: یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.
- نکته برای ممیزی بعدی: اجرای ساعت ۱۰:۵۸ کرون نتیجه گرفت چک
  پری‌فلایت «ناپایدار» است چون استارت ۱۰:۵۶:۴۱ با ۱۳/۱۴ شکست
  خورده بود — این تفسیر اشتباه است؛ آن شکست همان باگ `Path.home()`
  بود که در همین پچ با مسیر مطلق رفع شد و از آن پس همه استارت‌ها
  ۱۴/۱۴ بوده‌اند.

## v1.2.2 — پچ تصویر محصول در سفارش‌ها، ۱۷ آذر ۱۴۰۵

- **یافته پروب زنده (۲۰۲۶-۱۲-۰۸):** هیچ عکسی در دیتابیس/نرمالایزرها
  نبود؛ پاسخ خام `/orders` فیلد `product_image_url` دارد،
  `/orders/history` و `/variants` فیلد `image_src` — همه
  dkstatics-public.digikala.com با پارامتر بندانگشتی ۱۱۵ پیکسل.
  `dkstatics-public.digikala.com` از این ماشین در دسترس است (تست
  curl: بندانگشت ۱۱۵ پیکسل ۲۰۰ با ۱۵۳۵ بایت؛ نسخه ۸۰۰ پیکسل ۲۰۰ با
  ۴۱۹۳۵ بایت، JPEG ‏۸۰۰×۸۰۰). `dkstatics.com` در دسترس نیست — هاست
  متفاوت است. سابقه: ۱۴ قلم، اولین قلم `image_src` دارد؛ سفارش‌های
  باز: ۲ قلم با `product_image_url`. هر ۱۵ سفارش ذخیره‌شده یک
  `product_variant_id` دارند (۷ تنوع متفاوت).
- **طرح:** جزئیات سفارش عکس + زیرنویس (کارت سفارش به‌عنوان زیرنویس،
  همان دکمه‌های بازگشت با حفظ فیلتر)؛ فهرست فقط متنی. عکس قلم اول
  (هر سفارش یک تنوع ذخیره می‌کند؛ گروه رسانه نمی‌تواند صفحه‌کلید
  داشته باشد). تبدیل متن↔عکس با حذف + ارسال دوباره؛ عکس→عکس ویرایش
  زیرنویس درجا. بازگشایی پس از تازه‌کردن و منوی «بیشتر» عکس‌آگاه‌اند.
  زیرنویس ~۹۰۰ کاراکتر (سقف ۱۰۲۴؛ خط زمانی از قدیمی‌ترین کوتاه
  می‌شود).
- **کش:** دانلود فقط در رفرش پس‌زمینه (`cache.refresh_all`، بعد از
  ذخیره سفارش‌ها و تنوع‌ها)، یک فایل ۸۰۰ پیکسلی برای هر تنوع در
  `data/order_images/{variant_id}.jpg`؛ اعتبارسنجی JPEG، `.tmp` +
  جایگزینی اتمی، هرس تنوع‌های رفته + سقف ۵۰ فایل / ۲۰ مگابایت؛
  هم‌روندی ۳، مهلت ۱۰ ثانیه برای هر فایل، خطای هر فایل رفرش را
  متوقف نمی‌کند. در حالت mock دانلود رد می‌شود (اسموک‌تست آفلاین
  است). هندلرها بایت‌های محلی را می‌فرستند؛ کش خالی → جزئیات متنی
  دقیقاً مثل ۱٫۲٫۱.
- **تست:** اسموک‌تست کامل پاس شد (`SMOKE OK: handlers=24`) با بخش
  جدید تصاویر (بالابردن URL، hit/miss کش، سقف زیرنویس، متن→عکس،
  ویرایش زیرنویس عکس→عکس، عکس `/order`، بازگشت به متن در miss،
  دانلود با سرور HTTP محلی)؛ گیت سرعت: `order_detail_photo` ۶
  میلی‌ثانیه. پری‌فلایت ۱۵/۱۵ (چک پانزدهم جدید «order images v1.2.2»).
- **تغییرات فایل:** `order_images.py` جدید؛ `digikala_client.py`
  (‏`image_url` در Product/‏`_norm_open_order`/`_norm_history_item` +
  mock)؛ `db.py` (ستون `image_url` در orders و products_cache +
  مهاجرت + `get_variant_image_url`)؛ `cache.py` (دانلود پس از ذخیره
  تنوع‌ها + `cache_meta` ‏`order_images`)؛ `handlers/orders.py`
  (زیرنویس با سقف، `_reply_order_detail`/`_edit_order_detail`،
  خطای عکس‌آگاه)؛ `handlers/format.py` (‏`edit_text_or_caption`،
  `is_photo_message`، `delete_message_quietly`)؛ `handlers/refresh.py`
  و `handlers/menu.py` (عکس‌آگاه)؛ `preflight.py` (چک ۱۴→۱۵)؛
  `smoke_test.py` (بخش تصاویر + گیت سرعت عکس)؛ `VERSION` ‏۱٫۲٫۲؛
  `CHANGELOG.md`؛ `README.md`؛ `DEPLOY_REPORT.md`.
- **استقرار و تأیید (۲۰۲۶-۱۲-۰۸ ۲۰:۱۰ UTC / ۲۳:۴۰ تهران):** استقرار با
  `deploy.sh 1.2.2 --from work/order-images`؛ گیت‌ها در کپی پاس شدند
  (اسموک کامل + پری‌فلایت ۱۵/۱۵)؛ اسنپ‌شات `releases/v1.2.2/` ساخته
  شد (بدون secrets/، دیتابیس زنده و بدون کش تصاویر)؛
  `rollback.sh 1.2.2 --dry-run` موفق. سرویس `active (running)`،
  Main PID 4731، شروع ۲۰:۱۰:۳۲ UTC، `live_digikala=True`، تلگرام
  8449990464 + بله 2124372822 در حال polling، ۵ جاب اسکجولر، ۰ خطا
  در ژورنال فرایند جاری (تنها تطابق «ERROR» خط پری‌فلایت «error
  handler set» است).
- **پول کامل زنده (فقط شمارش):** رفرش اول پس از استقرار ۲۶٫۸ ثانیه
  (رفرش‌های قبل ~۱۲ ثانیه؛ ~۱۴ ثانیه اضافه سهم دانلود ۷ عکس است —
  در رفرش پس‌زمینه، نه در مسیر پاسخ). سفارش‌ها ۱۵ (۲ باز)، سابقه
  ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴ (بی‌پاسخ ۴)،
  بسته‌ها ۵، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز.
- **عکس‌ها زنده تأیید شد:** رفرش اول `order images: {'downloaded': 7, 'kept': 0, 'failed': 0, 'pruned': 0}`؛
  هر ۷ تنوع در `data/order_images/` هست (‏۲۶–۵۱ کیلوبایت،
  ۸۰۰×۸۰۰)؛ هر ۱۵ سفارش `image_url` دارد — هیچ سفارشی بدون عکس
  نیست. `getUpdates` بله خالی است (پولینگ در حال مصرف است).
- **اعلام:** یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.

## v1.2.3 — پچ ارسال کد ورود از داخل ربات، ۱۷ آذر ۱۴۰۵

- **درخواست کاربر ۲۰۲۶-۱۲-۰۸ ۲۳:۳۲:** وقتی کد ورود دیجی‌کالا می‌آید،
  کاربر کد را در خود ربات وارد کند و کد به درخواست‌کننده برسد. ربات
  از ایمیل نمی‌تواند بفهمد چه کسی کد را خواسته (ایمیل فقط شناسه،
  تاریخ، موضوع و فرستنده دارد)؛ درخواست‌کننده همان کاربر ربات است که
  روی درخواست کد در ربات می‌زند (آپدیت، شناسه چت او را دارد).
- **جریان:** هر کاربر ربات `/logincode` (یا دکمه «🔐 کد ورود
  دیجی‌کالا») را می‌زند → درخواست معلق ثبت می‌شود (شناسه چت +
  پلتفرم + زمان + مهلت ۱۰ دقیقه؛ هیچ کدی ذخیره نمی‌شود) و به هر دو
  چت مدیر خبر می‌رسد که چه کسی و کی درخواست کرده. مدیر روی
  «📤 ارسال کد» می‌زند، مقصد را تأیید می‌کند، کد را از جیمیل
  برمی‌دارد و همان‌جا می‌فرستد؛ ربات کد را فقط یک بار به همان
  درخواست‌کننده می‌رساند. اگر درخواست‌کننده خود مدیر باشد، ربات
  صریح می‌گوید نیازی به ارسال نیست. اگر درخواستی نباشد یا منقضی شده
  باشد، کد رد می‌شود.
- **جایگزین (دستور کاربر ۲۳:۳۸):** اگر درخواست‌کننده مشخصی نباشد،
  با تأیید صریح مدیر کد به هر دو چت مدیر (تلگرام 2031059511، بله
  2128791021) فرستاده می‌شود — «همه کاربران» فقط همین دو چت‌اند، نه
  کل جدول users (بله 1549620209 حیدر و هر کاربر ناشناخته آینده شامل
  نمی‌شوند) و نه غریبه‌ها. درخواست منقضی‌شده هرگز بی‌صدا به جایگزین
  تبدیل نمی‌شود.
- **امنیت:** کد فقط در یک متغیر محلی هندلر می‌ماند — نه `user_data`/
  `bot_data`، نه دیتابیس (جدول جدید `login_code_requests` عمداً هیچ
  ستون کدی ندارد و نباید هیچ‌وقت اضافه شود)، نه لاگ (حتی ماسک‌شده یا
  طول آن)، نه اسنپ‌شات. یک‌بارمصرف با claim اتمی SQL؛ مهلت درخواست
  ۱۰ دقیقه؛ مهلت ورود کد ۵ دقیقه؛ ۳ خطای قالب پایان مکالمه؛ پنجره
  ۴ تا ۸ رقم (طول کد دیجی‌کالا در مخزن ذکر نشده — ۶ رقم فرض نشده).
  شکست قطعی ارسال، claim را آزاد می‌کند (مدیر دوباره تایپ می‌کند —
  ربات هرگز نسخه ذخیره‌شده را دوباره نمی‌فرستد)؛ نتیجه نامعلوم هرگز
  با همان کد تکرار نمی‌شود. پیام تایپ‌شده کد پس از ارسال حذف می‌شود
  (بهترین تلاش). رسید بدون کد (`logincode_delivery`، فقط شناسه
  درخواست/کلید جایگزین) نوشته می‌شود تا ایجنت چت اصلی بداند کدی
  فرستاده شده — نه اینکه کد چه بود.
- **دسترسی:** فقط کاربرهای شناخته‌شده/متصل می‌توانند درخواست بدهند؛
  جریان ارسال در ورودی و هر مرحله فقط برای مدیر است (callback جعلی
  از غیرمدیر رد می‌شود)؛ زدن مدیر هرگز درخواست معلق را ثبت نمی‌کند
  (بررسی جیمیل مدیر نباید درخواست دیگری را پاک کند).
- **تغییرات فایل:** `handlers/logincode.py` (بازنویسی کامل — جریان
  ارسال + ConversationHandler)؛ `db.py` (جدول `login_code_requests`
  + ۷ تابع)؛ `bot.py` (ثبت ConversationHandler پیش از هندلر عمومی
  `logincode:`)؛ `handlers/menu.py` (یک خط راهنما)؛ `preflight.py`
  (چک ۱۵ جدید — چک ۱۴ تصاویر ۱٫۲٫۲ حفظ شد)؛ `smoke_test.py` (بخش
  جدید)؛ `VERSION` ‏۱٫۲٫۳؛ `CHANGELOG.md`؛ `README.md`؛
  `REBASE_NOTES.md` (در کپی `work/logincode-forward-122/`)؛
  `DEPLOY_REPORT.md`.
- **ری‌بیس روی ۱٫۲٫۲:** این پچ روی ۱٫۲٫۱ ساخته شده بود؛ وقتی ۱٫۲٫۲
  زنده شد، کپی تازه از درخت زنده ۱٫۲٫۲ ساخته شد و تغییرات ۱٫۲٫۳
  دوباره اعمال شدند (ستون‌های `image_url`، چک ۱۴ تصاویر، بخش
  اسموک تصاویر و `order_images.py` حفظ شدند). دو باگ در تست کپی
  پیدا و رفع شد: (۱) `user.first_name` روی double تست AttributeError
  می‌داد و try/except ثبت، درخواست را بی‌صدا حذف می‌کرد — رفع با
  `_display_name` امن؛ (۲) `_owner_gate` به `update.callback_query`
  مستقیم دسترسی داشت و روی آپدیت پیامی AttributeError می‌داد —
  رفع با getattr. هر دو رفع در کپی نهایی هستند.
- **استقرار و تأیید (۲۰۲۶-۱۲-۰۸ ۲۰:۱۸ UTC / ۲۳:۴۸ تهران):** استقرار با
  `deploy.sh 1.2.3 --from work/logincode-forward-122`؛ گیت‌ها در کپی
  پاس شدند (اسموک کامل + پری‌فلایت ۱۶/۱۶)؛ اسنپ‌شات `releases/v1.2.3/`
  ساخته شد (بدون secrets/، دیتابیس زنده و بدون کش تصاویر)؛
  `rollback.sh 1.2.3 --dry-run` موفق. سرویس `active (running)`،
  Main PID 10471، شروع ۲۰:۱۸:۴۷ UTC، `live_digikala=True`، تلگرام
  8449990464 + بله 2124372822 در حال polling، ۵ جاب اسکجولر، ۰ خطا
  در ژورنال فرایند جاری (خطاهای ERROR/Traceback دیده‌شده فقط از
  فرایندهای قدیمی 2043/4731 هنگام خاموشی graceful هستند).
- **پول کامل زنده (فقط شمارش):** سفارش‌ها ۱۵ (۲ باز)، سابقه ۱۴،
  محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴، بسته‌ها ۵،
  تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز، عکس سفارش ۷.
  جدول `login_code_requests` در دیتابیس زنده ساخته شد، ۰ ردیف
  (درخواستی ثبت نشده — درست است). جدول users دو چت مدیر را تأیید
  می‌کند (تلگرام 2031059511، بله 2128791021، هر دو Hosssein_lak)
  و بله 1549620209 حیدر (از جایگزین کنار گذاشته شده).
- **نکته جانبی:** در تست دستی کپی، `rm -rf data/charts` از طریق
  سیم‌لینک `data/` محتوای کش نمودار زنده را پاک کرد؛ رفرش اول پس از
  استقرار نمودارها را دوباره ساخت (`charts pre-rendered` در ژورنال،
  هر ۴ فایل در `data/charts/` برگشتند) — آسیبی به ربات نرسید.
- **اعلام:** یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.

## v1.2.5 — پچ ارسال کد ورود به حیدر (بله)، ۱۷ آذر ۱۴۰۵

- **تصمیم کاربر ۲۰۲۶-۱۲-۰۸ ۲۳:۵۴:** در حالت جایگزین (بدون درخواست
  مشخص)، کد ورود باید به حیدر هم برسد — هم تلگرام، هم بله. بررسی جدول
  users: حیدر فقط در بله است (1549620209، ‏mjavadmasoumi)؛ ردیف
  تلگرامی برای او نیست، چون ربات را در تلگرام شروع نکرده و تلگرام به
  کاربری که ربات را شروع نکرده پیام نمی‌دهد. پس نسخه تلگرامی به او
  ممکن نیست تا وقتی خودش /start بزند — ربات این را صریح می‌گوید و
  هرگز ادعای ارسال تلگرامی به او نمی‌کند.
- **تغییر (فقط مجموعه گیرندگان جایگزین):** ثابت جدید
  `FALLBACK_RECIPIENTS` در `handlers/logincode.py` — (تلگرام،
  2031059511)، (بله، 2128791021)، (بله، 1549620209). `OWNER_CHATS`
  دست نخورده و هنوز تعیین می‌کند چه کسی می‌تواند کد وارد/تأیید کند؛
  حیدر فقط گیرنده جایگزین است، هرگز مدیر نیست. مجموعه به‌صورت
  هاردکد است — جدول users یک رجیستری باز است (هر /start ردیف اضافه
  می‌کند)، پس کوئری جدول کد را به هر غریبه آینده هم می‌رساند. ارسال
  جایگزین حالا `notify_all` (دو چت مدیر) + یک `send_bale` جداگانه
  به حیدر است؛ تحویل = رسیدن به هر یک از سه مقصد. اگر نسخه حیدر
  نرسد و کد تحویل داده شده باشد، مدیر «⚠️ به بله حیدر نرسید» را
  می‌بیند. صفحه تأیید هر سه مقصد و محدودیت تلگرام را نام می‌برد؛
  رسید تحویل هم همین‌طور. مسیر درخواست مشخص، مهلت‌ها، claim اتمی،
  تک‌مصرفی و عدم ذخیره/لاگ کد دست نخورده‌اند.
- **گارد رگرسیون:** پری‌فلایت چک ۱۵ حالا `FALLBACK_RECIPIENTS` را
  دقیق assert می‌کند، جایگزین را می‌راند (تلگرام [2031059511]، بله
  {2128791021, 1549620209})، ثابت می‌کند جایگزین جدول users را
  نمی‌خواند (ردیف غریبه + ردیف تلگرام جعلی حیدر درج شد، مقصدها عوض
  نشدند)، متن تأیید را بررسی می‌کند (نام حیدر + «در تلگرام فرستاده
  نمی‌شود»، بدون ادعای تلگرام به حیدر)، و assert می‌کند حیدر مدیر
  نیست (ورود به جریان ارسال رد می‌شود). اسموک هم همین‌ها را دارد +
  کارت /logincode حیدر دکمه «📤 ارسال کد» ندارد. پری‌فلایت همچنان
  ۱۷ چک.
- **نکته تست در کپی (درس):** اولین اجرای مستقل پری‌فلایت در کپی با
  ۶ چک «no such table» رد شد — چون اجرای قبلی اسموک در کپی
  `data/` ساخته بود و `ln -sfn ../../data data` به‌جای جایگزینی،
  سیم‌لینک را داخل آن پوشه ساخت؛ پری‌فلایت یک دیتابیس خالی جدید باز
  کرد. رفع: پوشه `data/` کپی حذف و سیم‌لینک درست ساخته شد؛ بعد
  `deploy.sh --dry-run` هر دو گیت را پاس کرد. درخت زنده دیگر چنین
  پوشه‌ای ندارد.
- **استقرار و تأیید (۲۰۲۶-۱۲-۰۸ ۲۰:۲۹ UTC / ۲۳:۵۹ تهران):** استقرار
  با `deploy.sh 1.2.5 --from work/logincode-heydar`؛ گیت‌ها در کپی
  پاس شدند (اسموک کامل، handlers=25 + پری‌فلایت ۱۷/۱۷)؛ اسنپ‌شات
  `releases/v1.2.5/` ساخته شد (بدون secrets/، دیتابیس زنده و بدون
  کش تصاویر)؛ `rollback.sh 1.2.5 --dry-run` موفق. سرویس `active
  (running)`، Main PID 16470، شروع ۲۰:۲۹:۵۵ UTC،
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال
  polling، پری‌فلایت ۱۷/۱۷ در ژورنال فرایند جاری، ۵ جاب اسکجولر،
  ۰ خطا در ژورنال فرایند جاری. توکن دیجی‌کالا در راه‌اندازی تازه شد
  (انقضای جدید ۲۰۲۶-۱۲-۰۹ ۰۲:۰۰ تهران).
- **پول کامل زنده (فقط شمارش):** رفرش ۱۲٫۷ ثانیه: سفارش‌ها ۱۵ (۲
  باز)، سابقه ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۵، تسویه‌ها ۱، پروموشن‌ها ۲۵، تاریخچه فروش ۳۰ روز، عکس
  سفارش ۷ (نگه‌داشته‌شده). جدول `login_code_requests`: ۰ درخواست
  معلق.
- **اعلام:** یک یادداشت پچ در خود ربات فقط به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`. به حیدر اعلامی فرستاده نشد و
  هیچ پیام آزمایشی با کد واقعی به کسی فرستاده نشد.
- **خارج از محدوده، ثبت‌شده:** `login_code_watcher.py` هشدار رسیدن
  ایمیل کد را به «اولین کاربر بله از جدول» می‌فرستد — چون ردیف حیدر
  اول ذخیره شده، هشدار جیمیل فعلاً به حیدر می‌رسد نه به مدیر. این
  رفتار از قبل بود و در این پچ تغییر نکرد؛ تصمیم درباره آن با کاربر
  است.

## v1.2.4 — پچ واحد قیمت‌ها (ریال، نه تومان)، ۱۷ آذر ۱۴۰۵

- **گزارش کاربر ۲۰۲۶-۱۲-۰۸ ۲۳:۴۴:** واحد قیمت‌ها درست نیست — دیجی‌کالا
  ریال است، ربات تومان گذاشته بود.
- **حسابرسی (سه کارگزار موازی، فقط خواندنی):** `fmt_toman` در
  `utils.py:302` تنها نقطه مرکزی بود — ۳۹ جای فراخوانی در ۹ فایل + ۴
  ایمپورت؛ هیچ‌جا تقسیم بر ۱۰ نبود (تنها `/1000` در `pricing.py`
  گردکردن است، نه تبدیل واحد). همه مبلغ‌های دیجی‌کالا ریالی‌اند:
  سفارش‌ها (`total_price`/`unit_price`)، تسویه‌ها
  (`invoice_total_amount`)، جمع فروش، قیمت تنوع‌ها
  (`price_sale`/`cash_selling_price`)، سود و پیش‌بینی محاسباتی.
  قیمت‌های بسالام هرگز نمایش داده نمی‌شوند؛ مبلغ‌های مرجوعی، تبلیغات
  و هزینه ارسال هرگز به برچسب نمی‌رسند — چیزی برای اصلاح نداشتند.
- **رفع:** `fmt_toman` به `fmt_rial` تغییر نام داد و «ریال» می‌نویسد
  (۴۳ مورد)؛ محور نمودارها `Amount (Toman)` به `Amount (Rial)`؛
  مثال‌های `/goal` حالا «ریال» می‌گویند؛ `parse_price` «ریال» را
  می‌پذیرد و «تومان» را به‌عنوان ورودی قدیمی با همان مقدار (ریال)
  قبول می‌کند. هیچ مبلغی تقسیم بر ۱۰ نمی‌شود. قانون پول در
  `UI_DESIGN_VARIANTS.md` به «ریال روی صفحه، ریال در ذخیره» شد.
  رکوردهای تاریخی CHANGELOG/README/DEPLOY_REPORT دست نخورده‌اند.
- **مورد مبهم — هدف ماهانه:** `/goal` تنها ورودی قیمت کاربر است و
  مثال‌هایش واحد نداشتند، پس هدف‌های ذخیره‌شده بدون واحدند و واحد
  موردنظرشان معلوم نیست. بدون تبدیل پنهانی: اگر هدفی با ذهنیت تومان
  وارد شده، باید دوباره وارد شود — این موضوع در CHANGELOG ثبت شد،
  نه اینکه بی‌صدا تفسیر شود.
- **استقرار اول ناموفق + بازگشت (۲۰۲۶-۱۲-۰۸ ۲۰:۲۱ UTC):** گیت‌ها در
  کپی پاس شدند (اسموک + پری‌فلایت ۱۷/۱۷) اما `ExecStartPre` در درخت
  زنده رد شد: چک ۱۶، اسکن درختی `rglob("*.py")`، اسنپ‌شات‌های قدیمی
  در `releases/.pre-deploy-*` را هم اسکن می‌کرد که هنوز تومان دارند.
  سرویس در حلقه راه‌اندازی‌مجدد افتاد؛ بلافاصله `./rollback.sh
  1.2.3` اجرا شد — سرویس ۱٫۲٫۳ با PID 12336 در ۲۰:۲۱:۲۷ UTC بالا
  آمد. علت ریشه‌ای رفع شد: اسکن حالا `releases/` و `work/` را کنار
  می‌گذارد (فقط کد زنده)؛ منطق اسکن پیش از استقرار دوباره با درخت
  زنده آزموده شد (دقیقاً یک برخورد: خط برچسب در `utils.py` زنده).
- **استقرار و تأیید (۲۰۲۶-۱۲-۰۸ ۲۰:۲۲ UTC / ۲۳:۵۲ تهران):** استقرار با
  `deploy.sh 1.2.4 --from work/price-unit`؛ گیت‌ها در کپی پاس شدند
  (اسموک کامل، handlers=25 + پری‌فلایت ۱۷/۱۷)؛ اسنپ‌شات
  `releases/v1.2.4/` ساخته شد (بدون secrets/، دیتابیس زنده و بدون
  کش تصاویر)؛ `rollback.sh 1.2.4 --dry-run` موفق. سرویس `active
  (running)`، Main PID 13795، شروع ۲۰:۲۲:۳۱ UTC،
  `live_digikala=True`، تلگرام 8449990464 + بله 2124372822 در حال
  polling، پری‌فلایت ۱۷/۱۷ در ژورنال فرایند جاری، ۵ جاب اسکجولر،
  ۰ خطا در ژورنال فرایند جاری (هشدار PTBUserWarning در
  `handlers/logincode.py:544` از قبل وجود دارد و خطا نیست).
- **پول کامل زنده (فقط شمارش):** رفرش ۱۲٫۰ ثانیه: سفارش‌ها ۱۵ (۲
  باز)، سابقه ۱۴، محصولات ۲۶، کل کالاهای فروشنده ۱۳۵۰، سوال‌ها ۴،
  بسته‌ها ۵، تسویه‌ها ۱، پروموشن‌ها ۲۴، تاریخچه فروش ۳۰ روز، عکس
  سفارش ۷ (نگه‌داشته‌شده). نمودارها با محور جدید دوباره ساخته شدند.
- **راستی‌آزمایی برچسب با داده زنده:** مبلغ واقعی یک سفارش
  ۵٬۰۱۲٬۴۰۰ حالا «۵,۰۱۲,۴۰۰ ریال» رندر می‌شود (قبلاً «تومان»).
- **اعلام:** یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`.

## v1.2.6 — 2026-12-08 20:33 UTC / 24:03 Tehran (Login-code automatic send + one-tap button)

- **درخواست کاربر ۲۰۲۶-۱۲-۰۸ ۲۳:۵۶:** (۱) وقتی کسی در ربات درخواست
  کد ورود می‌زند، خودِ Muse مرورگر را باز کند، کد را بخواند و برای
  همه کاربرهای ربات بفرستد — بدون اینکه مدیر کد را بفرستد؛ (۲) دکمه
  دریافت کد در دسترس‌تر شود.
- **بررسی‌های موازی (سه عامل، فقط خواندنی):** (۱) خواندن جیمیل در
  مرورگر — API جیمیل ارقام را در همه مسیرها به `[credential]` تبدیل
  می‌کند (روی ایمیل ۲۰۲۶-۱۱-۱۶ دوباره تأیید شد)؛ فقط مرورگر زنده در
  mail.google.com ارقام را می‌بیند؛ وضعیت ورود به جیمیل در پروفایل
  مرورگر نامشخص است و فقط تست زنده مشخص می‌کند. (۲) زنجیره راه‌انداز
  — ربات نمی‌تواند مستقیم مرورگر را صدا بزند؛ هوک روی دیتابیس محلی
  تنها گزینه شد (پایش ۳۰ ثانیه، تأخیر سرتاسری معمولاً ۱–۲ دقیقه،
  داخل مهلت ۱۰ دقیقه‌ای درخواست). (۳) دکمه — ۴ ضربه از شروع
  (بیشتر → بعدی → بعدی → کد)؛ جابه‌جایی به ردیف ۲ منوی اصلی.
- **ارسال خودکار:** هوک `sangstone-logincode-auto` (پایش ۳۰ ثانیه،
  اسکریپت `hooks/sangstone-logincode-watch.sh`) فقط جدول
  `login_code_requests` در دیتابیس محلی را نگاه می‌کند — هرگز جیمیل،
  بدون هیچ fetch. با درخواست تازه، عامل را بیدار می‌کند؛ عامل درخواست
  را به‌صورت اتمی claim می‌کند، کد را از جیمیلِ وب در مرورگر زنده
  می‌خواند و با `tools/send_bot_message.py --text` یک بار به
  درخواست‌کننده می‌فرستد. کد فقط در حافظه عامل و یک آرگومان دستور
  می‌ماند؛ هرگز در دیتابیس، لاگ، فایل، اسنپ‌شات یا گزارش نوشته
  نمی‌شود. تک‌مصرف با claim اتمی؛ نتیجه نامشخص هرگز با همان کد
  دوباره تلاش نمی‌شود. در هر خطایی، عامل به درخواست‌کننده + مدیر خبر
  می‌دهد و جریان دستی ۱٫۲٫۳ (مدیر کد را می‌فرستد) جایگزین می‌شود.
  دستورالعمل عامل در `hooks/LOGINCODE_AUTO_WORKER.md` است.
- **دکمه یک‌ضربه‌ای:** «🔐 کد ورود دیجی‌کالا» حالا ردیف ۲ تمام‌عرض
  منوی اصلی (reply) و منوی inline خانه است — ۱ ضربه از `/start` در
  تلگرام و بله. سفارش‌ها همچنان ردیف ۱ است. ورودی «➕ بیشتر» صفحه ۳
  به‌عنوان مسیر دوم می‌ماند. بدون تغییر dispatch (برچسب از قبل در
  `handlers/text_menu.py:35` وصل بود). تست‌های شمارش ۹ به ۱۰ اقدام
  به‌روز شدند (پری‌فلایت چک ۹، اسموک).
- **هوک — آزمایش:** اسکریپت در `~/hooks/scripts/` نصب شد
  (`bash -n` سالم، با درخت انتشار یکسان). dry-run بدون درخواست:
  `silent` («no pending login-code request»). dry-run با ردیف آزمایشی
  درخواست (ساختگی، چت 999999999): تصمیم `wake` با payload درست
  (request_id، پلتفرم، چت، نام، مهلت)؛ ردیف آزمایشی بعد حذف شد و
  هیچ stateای در dry-run نوشته نشد. هوک فعال شد
  (`sangstone-logincode-auto`، هر ۳۰ ثانیه).
- **ریبیس روی ۱٫۲٫۵:** پچ روی ۱٫۲٫۴ ساخته شد؛ ۱٫۲٫۵ (حیدر در
  fallback) همان شب زنده شد، پس کپی از درخت زنده ۱٫۲٫۵ تازه ساخته و
  تغییرات دوباره اعمال شد (فایل‌های متفاوت با زنده: دقیقاً ۹ فایل +
  hooks/ جدید؛ `FALLBACK_RECIPIENTS` و تست‌های ۱٫۲٫۵ حفظ شدند).
- **استقرار و تأیید (۲۰۲۶-۱۲-۰۸ ۲۰:۳۳ UTC / ۲۴:۰۳ تهران):** استقرار با
  `deploy.sh 1.2.6 --from work/logincode-auto126`؛ گیت‌ها در کپی پاس
  شدند (اسموک کامل، handlers=25 + پری‌فلایت ۱۸/۱۸، چک ۱۷ جدید)؛
  اسنپ‌شات `releases/v1.2.6/` ساخته شد (بدون secrets/، دیتابیس زنده)؛
  `rollback.sh 1.2.6 --dry-run` موفق. سرویس `active (running)`،
  Main PID 19419، شروع ۲۰:۳۳:۱۰ UTC، `live_digikala=True`، تلگرام
  8449990464 + بله 2124372822 در حال polling، پری‌فلایت ۱۸/۱۸ در
  ژورنال فرایند جاری، ۵ جاب اسکجولر، ۰ خطا در ژورنال فرایند جاری
  (خطاهای ERROR/Traceback در پنجره، مربوط به PIDهای قدیمی 13795 و
  16470 هنگام خاموشی مرتب هستند). داده زنده: سفارش‌ها ۱۵، محصولات
  ۲۶، عکس سفارش ۱۵، درخواست معلق کد ۰.
- **اعلام:** یک یادداشت پچ در خود ربات به هر دو چت ادمین (تلگرام
  2031059511، بله 2128791021 — از جدول users تأیید شد)؛ نتیجه
  `{'telegram': True, 'bale': True}`. به حیدر فرستاده نشد.
- **تست زنده سرتاسری — هنوز انجام نشده (الزامی، بعد از استقرار):**
  خواندن کد در مرورگر در پری‌فلایت قابل تست نیست (مرورگری نیست).
  تست باید توسط عامل اصلی با مرورگر زنده انجام شود: ورود واقعی به
  پنل فروشندگان از مرورگر (باعث ایمیل کد می‌شود) → درخواست کد در
  ربات → هوک عامل را بیدار می‌کند → عامل کد را از جیمیل وب می‌خواند
  → کد در ربات به درخواست‌کننده می‌رسد → همان کد برای تکمیل ورود به
  پنل استفاده می‌شود و پنل واردشده بارگذاری می‌شود. نتیجه دقیق
  (رسید/نرسید، زمان درخواست تا تحویل، موفقیت ورود) باید گزارش شود.
  تا وقتی این تست نگذرد، جریان خودکار را نباید کارکرده دانست. کد در
  هیچ مرحله‌ای از تست در دیسک/دیتابیس/لاگ/گزارش نوشته نمی‌شود.

## v1.2.7 — 2026-12-08 20:41 UTC / 2026-12-09 00:11 Tehran (Login-code arrival alert to all)

- **User decision 2026-12-09 00:05 («هشدار رو به همه ارسال کن»):** the
  "code arrived" alert now goes to all bot users — owner Telegram
  2031059511, owner Bale 2128791021, Heydar Bale 1549620209.
- **Bug fixed (two layers):** (1) recipients — `check_and_alert`
  picked the first user per platform from the users table; by
  numeric-id order the first Bale row was Heydar, so the owner Bale
  chat got nothing; (2) wiring — the whole `check_and_alert` path was
  dead code (nothing called it; the /logincode handler replied only
  in the triggering chat), so nobody reliably got a broadcast alert.
- **Implementation (in `work/logincode-alert-all/`, rebased on live
  v1.2.6):** new `login_code_watcher.send_arrival_alert` broadcasts
  sender + Shamsi time only (never code digits) to the SAME hardcoded
  `FALLBACK_RECIPIENTS` as the v1.2.3/v1.2.5 code-forwarding fallback
  (lazy import — handlers.logincode imports the watcher at top level,
  so a top-level import would be circular); the users table is never
  read. The handler calls it best-effort after its in-chat reply;
  `check_and_alert` uses it too. The watcher also applies the
  `_safe_sender` fix (bare escaped email, no raw «Name <addr>» —
  v1.1.1 audit H4+M15). Stale docstrings claiming the handler calls
  `login_code_watch` were corrected (scheduler.py + watcher). The
  seen-marking-on-failure wart is deliberately unchanged (a failed
  alert is lost, not retried — pre-existing behaviour, flagged not
  silently changed).
- **Deploy gotcha hit and fixed:** the first standalone preflight run
  in the copy failed 6 checks ("no such table") — an early smoke run
  had created a real `data/` dir in the copy, so `ln -sfn ../../data
  data` put the symlink inside it and preflight opened a fresh empty
  DB (same as v1.2.5). Removed the stray dir, re-created the symlink
  properly, preflight 18/18. Same lesson: never let a test run create
  `data/` inside a work copy before linking.
- **Deploy and verification (2026-12-08 20:41 UTC / 00:11 Tehran):**
  deployed with `./deploy.sh 1.2.7 --from work/logincode-alert-all`
  (dry-run OK first); gates in copy passed (smoke OK, handlers=25 +
  preflight 18/18, check 15 extended with sub-test (k) "arrival
  alert"); snapshot `releases/v1.2.7/` created (no secrets/, live DB);
  `rollback.sh 1.2.7 --dry-run` OK. Service `active (running)`, Main
  PID 22492, started 20:41:38 UTC, `live_digikala=True`, Telegram
  8449990464 + Bale 2124372822 polling, preflight 18/18 in the
  journal, 5 scheduler jobs, 0 errors in the new process journal
  (ERROR/Traceback lines in the window belong to old PID 19419
  shutting down). Live data (cache_meta, fresh 00:11 Tehran): orders
  15 (2 open), history 14, products 26, seller products 1,350,
  questions 4, packages 5, settlements 1, promotions 25, sales
  history 30 days, order images 7. Hook `sangstone-logincode-auto`
  still enabled; no pending/delivering login-code requests at deploy
  time (the v1.2.6 live-test request id 2 had already resolved to
  status 'failed' — the parent's live test, untouched by this patch).
- **Announcement (new style rule, user instruction 2026-12-09 00:09):**
  release notes in the bot are short product announcements — one or
  two lines of what is new, Shamsi dated — never a work report, never
  a reply to the user's message; no preflight counts, no PIDs, no
  report tone. The v1.2.7 note was sent in that style to both admin
  chats (Telegram 2031059511, Bale 2128791021 — verified from the
  users table first); result `{'telegram': True, 'bale': True}`. Not
  sent to Heydar. Rule recorded in README ("نسخه‌بندی و بازگشت") and
  CHANGELOG v1.2.7 so future patches keep it.
