# Build report — Sangstone bot (@sangstonebot, «پیام‌های دیجی‌کالا»), up to v1.5.0

Date: 2026-12-07. Built from scratch in `~/workspace/sangstonebot/`.

## Deployment update (2026-12-07, later the same day)

The "not deployed" state below is superseded by `DEPLOY_REPORT.md`:
the bot is deployed as the systemd service `sangstonebot` on this VM,
Telegram + Bale, with live Digikala reads. What changed since the
original build:

- `config.py` fetches Telegram/Bale surrogates from the Secure Vault
  when `USE_VAULT_TOKENS=1` (no real token in `.env` or the unit file).
- `digikala_client.py` implements live reads against
  `seller.digikala.com/open-api/v1/` with the correct User-Agent
  (`DigikalaTrustedBot/SelfToken/1948836`) and automatic token refresh.
  Price change and discount-code creation stay `DigikalaNotConfigured`
  in live mode: no write has been verified.
- `bot.py` runs two PTB Applications (Telegram + Bale) in one process,
  with a 20-minute token watchdog. A bug found during deployment:
  PTB calls `post_init` only from `run_polling`, not from
  `initialize()`/`start()`, so setup is now called explicitly in `_run()`.
- `handlers/menu.py` records the platform per user; `scheduler.py`
  routes notifications by the user's platform.
- Bale interactive polling is DONE (second PTB Application), not a TODO.
- `secrets/` was added to `.gitignore` (it was missing).

Original build report follows unchanged.

## Files

- `bot.py` — entry point, registers 19 handlers, starts scheduler on post-init.
- `config.py` — env-only settings (`TELEGRAM_BOT_TOKEN`, `BALE_BOT_TOKEN`,
  `DIGIKALA_API_KEY`, `DIGIKALA_PANEL_SESSION`, `DIGIKALA_MOCK_MODE=true`
  by default, configurable commission rate). Also normalises bracketed-IPv6
  `NO_PROXY` values that crash httpx.
- `db.py` — SQLite (aiosqlite): users, goals, price_changes, returns_cache,
  settlements, feature_requests, sales_history, buyer_questions, orders,
  notifications_log.
- `digikala_client.py` — single panel adapter interface: `get_orders`,
  `get_buyer_questions`, `get_returns`, `get_seller_level`, `get_settlements`,
  `change_price`, `create_discount_code`, `get_sales_history`, `get_search_ads`,
  `get_products`. Mock mode returns deterministic Sangestoon-like sample data.
- `basalam_client.py` — reorder suggestions for shop `javaheri_masih`
  (mock stock; live path is a labelled TODO).
- `pricing.py` — profit after commission (rate configurable, not a universal
  constant) + smart price suggestion from buy-box + sales speed with a
  one-line Persian reason.
- `forecast.py` — moving-average + linear-trend forecast, 7/30 days.
- `charts.py` — matplotlib (Agg) sales + forecast PNG charts.
- `notifier.py` — dual Telegram + Bale delivery (`tapi.bale.ai/bot…/sendMessage`
  via httpx); missing token = that channel skipped, logged, not fatal.
- `scheduler.py` — APScheduler, Asia/Tehran: shipping reminders (24h/6h),
  returns poll, settlements (tomorrow/today + mismatch warning), weekly
  report Saturdays 09:00, daily goal check.
- `handlers/menu.py` — `/start`, main menu, 3-page «➕ بیشتر» menu.
- `handlers/price.py` — `/price` conversation (pick → new price → confirm),
  `/suggest`, `/queue` (price-change queue with status).
- `handlers/discount.py` — `/discount` conversation (code → percent → confirm).
- `handlers/goal.py` — `/goal` set/show monthly goal + progress.
- `handlers/returns.py` — `/returns`; `handlers/level.py` — `/level`;
  `handlers/settlement.py` — `/settlement`; `handlers/reorder.py` — `/reorder`.
- `handlers/analytics.py` — `/analytics`, 12 analysis pages (summary, daily
  sales, top sellers, 7d/30d forecast, profit, trends, search ads, stock,
  returns, settlements, goal) with charts on pages 2 and 5.
- `handlers/buyer_questions.py` — `/questions`, 3 ready draft replies per
  question (drafts only — nothing is ever sent to a buyer automatically).
- `handlers/qa.py` — free-text Q&A: «مرجوعی دارم؟» «سطحم چیه؟»
  «تسویه بعدی کیه؟» «چی رو دوباره سفارش بدم؟».
- `handlers/feature_request.py` — `/feature` conversation, stored in SQLite.
- `utils.py`, `requirements.txt`, `.env.example`, `.gitignore`, `README.md`
  (Persian), `smoke_test.py`, `.venv/` (test venv, 196 MB, not part of the code).

## Verification (offline, no tokens, no network)

- `python -m compileall` on all modules: **COMPILE_OK**.
- `.venv/bin/python smoke_test.py`: **SMOKE OK: handlers=19 mock_mode=True**.
  Covers: Persian number/price parsing, profit + smart price, forecast,
  PNG charts, DB goal + price-queue round-trip, mock Digikala client (all
  reads, price change, discount code), Basalam reorder suggestion,
  notifier with no tokens (returns False, no crash), menu keyboards
  (pages 1–3), `build_application()` raising `SystemExit` without a
  Telegram token and building 19 handlers with a dummy token (no polling).
- Two bugs found and fixed by the smoke test: forecast-chart x/y length
  mismatch; httpx crash on bracketed-IPv6 `NO_PROXY` (fixed in `config.py`).

## What works offline

Everything above in mock mode: menus, all commands, price/discount/goal/
feature conversations, price queue, smart suggestions, profit, forecast +
charts, analytics pagination, Q&A, buyer-question drafts, reorder
suggestions, scheduler job definitions, dual-notifier code paths.

## What is stubbed / TODO

1. **Live Digikala panel** — the honest boundary. No public documented
   Digikala seller API exists for these actions, so no fake API URL was
   invented. In live mode each `DigikalaClient` method raises
   `DigikalaNotConfigured` with a TODO. To go live: map each method to the
   real panel request (URL/method/auth) by inspecting the logged-in panel's
   own network calls, then fill in the `_live_*` paths.
2. **Bale incoming messages** — Bale *sending* is implemented; interactive
   Bale polling (a second PTB Application pointed at `tapi.bale.ai`) is TODO.
   Telegram is the interactive surface for now.
3. **Voice transcription (Persian)** — stubbed as "coming soon" per v1.4.0
   notes; voice messages get that reply.
4. **Returns status-change diffing** — scheduler polls and notifies; the
   persistent diff against `returns_cache` (to alert only on change) is
   partially wired (cache table exists, diff logic to be completed on live data).
5. **Goal behind/reached alerts** — daily check exists; per-user alert
   thresholds need live sales totals per user.

## Exactly what is still needed to go live

1. `TELEGRAM_BOT_TOKEN` — BotFather token for @sangstonebot.
2. `BALE_BOT_TOKEN` — separate Bale bot token.
3. `DIGIKALA_API_KEY` and/or `DIGIKALA_PANEL_SESSION` — Digikala key /
   logged-in panel session, plus the panel-request mapping in (1) above.
4. Optionally `BASALAM_API_KEY` for the live Basalam stock path.
5. Set `DIGIKALA_MOCK_MODE=false` in `.env`, run `smoke_test.py`, then
   `python bot.py` (or the systemd unit in README.md). Tokens must be
   supplied via the secure flow / `.env` only — never pasted in chat.
