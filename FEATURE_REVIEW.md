# Deep review — what else can the Sangstone bot do? (report only, 2026-12-07)

Scope of this review: current bot code (`~/workspace/sangstonebot/`,
v1.0.0), the Digikala Open API as actually exercised live, the scopes on
the live dedicated token (22 scopes), the Basalam read-only connector
(`custom.basalam`, shop `javaheri_masih`), and the user's v1.1–v1.5
release notes. **Nothing in this document is implemented** — it is a
prioritised list for the user to choose from.

Live token scopes (verified from the token record, 2026-12-07):
`variant, product, order, inventory, profile, insight, growth_coach,
question, lightening_deal, package, shipment, sbs_setting, sbs_orders,
sbs_shipment, commission, promotion, voucher, invoice, search_ads,
sbs_order_change_status, seller_page, ticketing`.
Live reads already verified: `/variants` (26), `/orders` (2),
`/orders/history` (14), `/orders/statistics`, `/questions` (6 total,
4 unanswered), `/inventories` (26), `/packages` (4),
`/packages/{id}`, `/products/seller` (1,350 total), `/invoices` (1),
`/insight/sales-reports`, `/insight/trend-sales-reports`,
`/insight/overview`, `/profile/store`, `/profile/performance`,
`/lightening-deal/promotions` (25 timeslots), `/shipments/dk` (0),
`/ship-by-seller-orders` (0). Rate limit 221 calls/hour.

How to read the table: **Route** = does an API route exist and is it
verified? **Needs** = what is required before building. **Effort** is
in rough sizes (S < 1 day, M 1–3 days, L > 3 days of focused work).
**Risk** is the main thing that could go wrong.

## Priority 1 — finish what v1.1–v1.5 promised but is not live yet

### 1.1 Price change from the bot (v1.3, `/price` → apply)
- What it would do: the existing `/price` flow already collects the
  product, new price and confirmation; the final step would really
  change the price on Digikala instead of raising
  `DigikalaNotConfigured`.
- Route: **documented but unverified** — spec says
  `POST /open-api/v1/batch/variant/update` with
  `{deadline, items: [{variant_id, payload: {selling_price}}]}`.
  The `variant` scope is on the token. No write has ever been executed
  against it.
- Needs: one live test on a single low-risk variant, with the user's
  explicit approval, watching the panel to confirm the price actually
  changed; then a dry-run flag + per-change confirmation + a price
  sanity band (reject changes outside the reference-price range, which
  the panel enforces — cf. the Onakit duplicate, accepted ceiling
  between 400,000 and 425,000 تومان).
- Effort: S–M. Risk: **high if rushed** — a wrong price goes live on a
  real product; a failed call must not be reported as applied. The
  queue (`/queue`) already exists, so the safe shape is: queue first,
  apply one, verify in the panel, then apply the rest.

### 1.2 Discount-code creation from the bot (v1.4, `/discount`)
- What it would do: the existing `/discount` flow collects code +
  percent and confirms; the final step would really create the voucher.
- Route: **none found in the published Open API spec** — no
  voucher/discount-code creation endpoint, even though the `voucher`
  scope is on the token. `create_discount_code` raises
  `DigikalaNotConfigured` in live mode.
- Needs: find the real route (Digikala panel's own internal API, or a
  newer Open API version), or accept that this stays panel-only. Do not
  guess an endpoint.
- Effort: M (mostly research). Risk: medium — a guessed endpoint could
  create a live voucher with the wrong terms.

### 1.3 Returns, real data (v1.5, `/returns`)
- What it would do: list real returns with reason/amount/status and
  alert on new ones, instead of the current "no API route" message.
- Route: **none** — `GET /open-api/v1/returns` returns 404 (verified
  2026-12-07). The token has no returns scope either.
- Needs: a panel-side route (the seller panel shows returns, so an
  internal API exists), or a Digikala support request for a returns
  scope/endpoint. Until then the bot can only say "check the panel".
- Effort: M–L (panel session scraping is fragile). Risk: medium —
  panel scraping breaks on panel changes and needs a live session.

### 1.4 Search-ads stats / campaigns (v1.4, analytics page 8)
- What it would do: real campaign stats (impressions, clicks, spend)
  instead of the current "no API route" message.
- Route: **none** — `GET /open-api/v1/search_ads` and `/search-ads`
  both return 404 ("No route found", verified 2026-12-07), even though
  the `search_ads` scope is on the token. The scope existing without a
  route suggests the endpoint lives under a different path/version.
- Needs: route discovery (try the documented Ads API paths, or ask
  Digikala support); the mock data must never be shown as live.
- Effort: S–M (research-led). Risk: low (read-only).

### 1.5 Seller level, real (v1.5, `/level`)
- What it would do: real current level, score and distance to the next
  level, with upgrade/penalty alerts.
- Route: **none** — no seller-level endpoint; `/level` currently shows
  the `/profile/performance` snapshot (satisfaction 100%, on-time
  100%) as a stand-in.
- Needs: the `growth_coach` scope **is** on the token and is unused —
  it is the most likely home of level/coaching data. Probe
  `/growth-coach/*` (or the spec's growth-coach section) read-only.
- Effort: S. Risk: low (read-only).

### 1.6 Voice messages — Persian transcription (v1.4, "coming soon")
- What it would do: transcribe a voice message in Persian and answer
  it like text.
- Route: no Digikala involvement; needs a speech-to-text engine.
- Needs: a Persian STT option that runs on this machine (e.g. a local
  Whisper model — needs GPU/CPU budget and model download — or a cloud
  STT API key from the user). The bot already accepts voice messages
  and replies with the "coming soon" text.
- Effort: M. Risk: low–medium (model quality on Persian, cost).

## Priority 2 — data the token already allows but the bot does not use

### 2.1 Basalam stock sync for `/reorder` (v1.5)
- What it would do: make `/reorder` use **live** Basalam stock instead
  of the Digikala stock fallback.
- Route: Basalam read-only MCP tools exist (`bs_vendor_products`,
  `bs_product` — live price, stock, sales count verified 2026-12-06
  on `javaheri_masih`, 6,548 products). The bot's `BasalamClient`
  is a stub: `get_stock` raises `NotImplementedError` in live mode,
  and the matching problem is real — Digikala products are keyed by
  DKP/variant id, Basalam by its own product id, so the bot needs a
  title-based match (the same exact/near title matching used in the
  draft batches) or a stored DKP↔Basalam id map.
- Needs: wire `basalam_client.py` to the MCP helper (subprocess, as the
  connector doc shows), plus the title-match step; cache Basalam stock
  in the DB like everything else.
- Effort: M. Risk: low (read-only); the match step can suggest the
  wrong product if titles are near-identical — show the matched
  Basalam title in the reply so the user can spot it.

### 2.2 Support tickets via the `ticketing` scope (new)
- What it would do: file and track Digikala support tickets from the
  bot. This matters because the 16 duplicate-status products can only
  be disputed via a support ticket, and the panel never names the kept
  original.
- Route: **unverified** — the `ticketing` scope is on the token but no
  ticketing endpoint has been called. Probe read-only first.
- Needs: route discovery + a careful write path (tickets are real
  messages to Digikala support; every ticket needs the user's explicit
  approval of the text).
- Effort: M. Risk: medium (outbound messages to Digikala).

### 2.3 Seller page (`seller_page` scope) and growth coach
- What it would do: show the public seller-page stats / coaching tips
  Digikala gives the store (the `growth_coach` and `seller_page`
  scopes are both unused).
- Route: unverified; probe read-only.
- Effort: S. Risk: low (read-only).

### 2.4 Order statistics + insight overview in `/analytics`
- What it would do: the bot already calls `/orders/statistics` and
  `/insight/overview` in the client, but the analytics pages use the
  DB sales history instead. Add pages (or a summary) for shipped-by-DK
  vs ship-by-seller split, on-time rate and the 7-day overview.
- Route: verified live already. Effort: S. Risk: low.

### 2.5 Package / shipment detail (tracking)
- What it would do: `/packages/{id}` detail (already in the client,
  verified 200 live) and SBS order detail as a "where is my package"
  view from the order detail screen.
- Route: verified live. Effort: S. Risk: low (read-only).

## Priority 3 — quality and safety improvements to what exists

### 3.1 Buyer-question drafts (v1.1) — quality, not sending
- Today: 3 fixed template drafts per question. The templates are
  generic; they do not use the question text, the product's price or
  stock, or the store's tone.
- Improvement: generate drafts from the cached question + product
  (price/stock from `products_cache`), with a short "check before
  sending" reminder. **Never auto-send a reply to a buyer** — the
  user's rule is explicit approval of each draft.
- Effort: S. Risk: low (drafts only).

### 3.2 Answering buyer questions from the bot (new, needs a route)
- Today the bot only drafts. If the Open API has a question-answer
  endpoint it would close the loop — but no such endpoint is in the
  client and none was verified. Probe the spec for a POST under
  `/questions`; if absent, this stays panel-only.
- Effort: S (probe) / M (if it exists). Risk: **high** — a wrong or
  rude auto-answer goes to a real buyer; keep the explicit-approval
  gate even if the route exists.

### 3.3 Price suggestion from live buy-box + sales speed (v1.3)
- Today `/suggest` uses cached `buybox_price` and `sales_per_day`.
  The suggestion quality depends on the cache being fresh (15-min
  refresh covers this) and on a real commission rate per product —
  today it uses a flat 0.25 default, while the `commission` scope is
  on the token. Probe a per-variant commission read to replace the
  flat rate.
- Effort: S. Risk: low (read-only; suggestions only, never applied).

### 3.4 Complementary-sales bundles (v1.3) — not built
- The release notes promise bundles; no bundle logic exists in the
  bot. It would need co-purchase data (Digikala does not expose it in
  the verified reads) or a manual rule set (e.g. ring + matching
  bracelet). Lowest value of the v1.3 items; consider dropping it
  unless the user defines the bundles.
- Effort: M. Risk: low.

### 3.5 Token refresh — prove it live
- The refresh flow is implemented (atomic 0600 rewrite, refresh ≤10
  min before expiry) but had **never executed live** at deploy time;
  the first real refresh was due ~18:04 on 2026-12-07. Worth one
  explicit check that the access token actually rotated and the bot
  kept polling, rather than discovering it at 3 a.m.
- Effort: S (verification only). Risk: low.

### 3.6 VM-replacement recovery — prove it
- The canonical unit file is persistent under `~/workspace/`, the
  `/etc` copy is not; recovery is documented in README but unverified.
  A dry-run reinstall on a fresh shell (or a checklist run) would
  close this gap.
- Effort: S. Risk: low.

## Priority 4 — ideas from the user's newer requests (already queued)

### 4.1 Digikala login-code forwarding (in progress, separate task)
- The code arrives **by email** (user clarified 2026-12-07 16:41):
  Gmail `ekhtesasiyek@gmail.com`, sender `Digikala Info
  <info@digikala.com>`, subject `مرکز فروشندگان دیجی‌کالا -
  اعتبارسنجی`, body "لطفا از این کد برای اعتبارسنجی ایمیل خود استفاده
  نمایید: …" — seen repeatedly (2026-08-24 … 2026-11-16).
- **Blocker found:** the Gmail connector replaces the code digits with
  a `[credential:<uuid>]` placeholder in *every* output path (triage
  snippet, raw message body, and the Markdown copy saved on disk —
  verified on the 2026-11-16 email). A watcher built on that connector
  can detect the arrival and alert, but cannot forward the digits.
  Full code forwarding needs a Gmail read path that returns the raw
  code, which is not available from this machine today.

### 4.2 Weekly report content
- The Saturday 09:00 report currently sends a one-line 7-day total.
  It could carry the top-3 sellers, the unanswered-question count and
  the settlement due that week — all from the DB, no new routes.
- Effort: S. Risk: low.

## Suggested order (if the user picks)

1. **1.1 price change, live test on one variant** — the biggest
   unfulfilled v1.3 promise; do it carefully, one variant, panel check.
2. **1.5 seller level via `growth_coach`** — small, read-only, likely
   a quick win.
3. **2.1 Basalam stock sync** — makes `/reorder` real.
4. **1.4 search-ads route discovery** + **1.3 returns route
   discovery** — research tasks; build only if a route is found.
5. **3.5 token-refresh proof** + **3.6 recovery proof** — cheap
   insurance.
6. **1.6 voice transcription** — needs a user decision on local model
   vs cloud key.
7. **1.2 discount codes, 2.2 tickets, 3.2 question answering** — only
   after their routes are found and the user approves the write path.

## What not to do

- Never show mock data as live (returns, search-ads, level stand-ins
  are already labelled as such — keep that discipline).
- Never auto-send buyer replies, auto-change order status (report
  only, per the user's 2026-12-07 instruction), or apply a price
  without the user's confirmation.
- Never guess an API endpoint and execute a write against it.
