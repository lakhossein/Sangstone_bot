# Performance — Sangstone bot v1.1.3 (16 Azar 1405 / 2026-12-07)

## The KPI (user-set 2026-12-07 19:31)

**Response time must NOT exceed 500 ms.** This is a hard release
gate, not a target: before any release, speed is checked in tests
(smoke test + preflight check 10), and if any core handler exceeds
500 ms the version is NOT updated / NOT deployed.

### What the KPI covers — honestly

A reply has two parts, and only one of them is the bot's:

| Part | Who owns it | Measured |
|---|---|---|
| Handler side: dispatch + DB read + format + chart-cache read | the bot | **3–7 ms** per handler (v1.1.3) |
| Network: Telegram/Bale API round-trip via the egress proxy | the proxy / Telegram / Bale | ~200–260 ms median, spikes to ~800–1100 ms |

The gate covers the handler side, because that is what the bot
controls. The network part is measured live after every deploy and
reported here — it is NOT gated, because a proxy spike would
otherwise block the service start for something the bot cannot fix.
A text command needs 1 send (~1 RTT); a button tap used to need
answer + edit in series (~2 RTTs) and now needs ~1 RTT (the answer
is fire-and-forget, the edit goes out in parallel).

## Decision: stay in Python (no language change)

Four subagents audited the bot with real measurements (latency,
caching/DB, language/runtime, concurrency/polling). The bot is
I/O- and network-bound, not CPU-bound: Python's per-reply overhead
(JSON, string formatting, jdatetime) is ~1–5 ms out of a 500 ms
budget. A Go/Rust rewrite would save ~5–20 ms per reply (within
measurement noise) and leave every real bottleneck untouched — and
neither Go nor Rust has an equivalent for the Persian chart shaping
(arabic-reshaper + python-bidi) that matplotlib uses. A rewrite was
estimated at 3–8 weeks for parity, vs 1–3 days for the fixes below.
The KPI is achievable in Python because the click path was already
DB-first; the defects were configuration/concurrency defects, not
language defects.

## Measured before → after (handler side, mock mode, real DB)

| Operation | Before (v1.1.2) | After (v1.1.3) | How |
|---|---|---|---|
| Orders list | 2–5 ms | 5 ms | unchanged (was already fast) |
| Order detail | 2–5 ms | 5 ms | unchanged |
| Questions / suggest / goal / settlement / reorder | 2–5 ms | 3–5 ms | unchanged |
| Analytics p1 | 4 ms | 7 ms | unchanged |
| Analytics p2 (daily sales chart) | **262 ms** pre-network | **7 ms** | cached PNG (pre-rendered at refresh) |
| Analytics p5 (30-day forecast chart) | **266 ms** pre-network | **7 ms** | cached PNG (pre-rendered at refresh) |
| Orders page at 10k rows | 15.2 ms (fetch-1000 + Python filter) | **9 ms** | SQL pagination + index |
| Sales upsert (30 rows/round) | 33.6 ms | **2.4 ms** | one connection + one commit |
| /logincode loop freeze | **~640 ms, worst case 60 s** (both platforms frozen) | **0 ms** (runs in a thread) | `asyncio.to_thread` |
| Orders answered during a 500 ms Gmail check | blocked (loop frozen) | **5 ms** | same fix, proven in smoke test |
| DB read (any accessor) | 0.7–1.1 ms | 0.7–1.1 ms | unchanged; DB is ~1% of budget |
| Refresh round | ~48–51 s (sequential + 1.5 s staggers) | see live note below | parallel gather, no staggers |

## Measured network (egress proxy, live)

| Call | Audit (2026-12-07 ~19:40) | Preflight (2026-12-07 ~19:57) |
|---|---|---|
| Telegram getMe (pooled) | 207 ms median, max 783 ms (n=5) | 740–1032 ms (single samples) |
| Bale getMe (pooled) | 263 ms median, max 898 ms (n=5) | 1000–1123 ms (single samples) |
| Telegram getMe (fresh client) | 776 ms | — (fresh clients removed) |
| Bale getMe (fresh client) | 1018 ms | — (fresh clients removed) |
| Digikala GET /orders (pooled) | 425 ms | — |
| Digikala GET /products/seller (pooled) | 1278 ms | — |
| Digikala GET /products/seller (fresh client) | 1780 ms | — (shared client now) |

The proxy was noticeably slower during the 19:57 preflight than
during the 19:40 audit — RTT varies by time of day / load. That is
why end-to-end reply latency cannot be guaranteed at 500 ms by any
code change: a single Telegram send already costs one RTT. The bot
owns the handler side (3–7 ms) and the number of round-trips per
reply (1 for a command, ~1 for a tap after the fire-and-forget
answer fix, 2 for a chart page: delete + photo).

## Live numbers after the v1.1.3 deploy

Deploy: 2026-12-07 19:53:23 Tehran, service PID 23395,
preflight 11/11 PASS (speed gate 3–7 ms), 5 scheduler jobs,
0 errors in the new process journal, all 14 datasets fresh.

- **Refresh round: 12.1 s** (was ~48–51 s) — parallel gather, no
  staggers, shared client. Counts: orders 15 (2 open), history 14,
  products 26, seller products 1350, questions 4, packages 4,
  settlements 1, promotions 24, sales history 30 days.
- **Charts pre-rendered at refresh:** sales 31,413 bytes,
  forecast 45,288 bytes, stamp = sales_history meta 19:53.
- **Live probe (real send → edit → delete, then deleted):**
  Telegram send 1038 ms / edit 248 ms / delete 239 ms;
  Bale send 855 ms / edit 252 ms / delete 262 ms.
  First sends are slow (~1 s, cold connection through the proxy);
  warm edits/deletes are ~250 ms. The release-note announcement
  itself (parallel Telegram + Bale) completed in 1.76 s wall time
  including process startup.
- **Honest reading:** the handler side meets the 500 ms KPI with
  huge margin (3–7 ms) and the reply path is now minimal (1 RTT
  per reply). But a single live send can itself exceed 500 ms when
  the egress proxy is slow (first send ~1 s in this probe; getMe
  RTTs of 740–1123 ms were seen in preflight the same evening,
  vs 207–263 ms medians in the audit an hour earlier). No code
  change can fix that — it is the proxy/Telegram path, and it
  varies by time of day. What the patch guarantees is that the bot
  adds almost nothing on top of it.
- **DB:** journal_mode is now `wal` (verified live).

## What changed in v1.1.3 (summary)

1. **Concurrency:** `block=False` on every stateless handler
   (PTB default was strictly one update at a time); the stateful
   feature-request ConversationHandler stays blocking. Error
   handler registered; PTB rate limiter enabled.
2. **Callback answers fire-and-forget** (`answer_query()` in
   `handlers/format.py`): the edit goes out in parallel with the
   answer instead of behind it — saves ~1 RTT per tap.
3. **Charts pre-rendered** once per refresh round
   (`charts.render_and_cache_charts`, keyed by the sales_history
   cache_meta stamp, stored under `data/charts/`); handlers serve
   the cached PNG and only render in `asyncio.to_thread` on a miss.
4. **`/logincode` in a thread** (`asyncio.to_thread` around the
   sync Gmail subprocess).
5. **Shared httpx clients** (Digikala + Bale) with keep-alive;
   `notify_all` sends Telegram + Bale in parallel; Digikala
   pagination fetches pages 2..N in parallel.
6. **Refresh parallelised:** one `asyncio.gather` for the 11
   independent dataset fetches (per-dataset isolation kept via
   `return_exceptions` + `_need()`); 1.5 s staggers removed; round
   duration logged.
7. **DB:** WAL + `busy_timeout=5000`; index
   `orders(source, created_at)` + SQL-side orders pagination;
   batched sales upserts; atomic dedup (`ON CONFLICT DO NOTHING` +
   UNIQUE(kind, text)); stale-row pruning on refresh; freshness
   line warns when data is older than 60 minutes.
8. **Scheduler:** `data_refresh` has explicit `max_instances=1,
   coalesce=True, misfire_grace_time=60`.

## The speed gate (mandatory, in tests)

- **Smoke test** (`smoke_test.py`): times 10 handlers incl. chart
  pages p2/p5 and order detail (all must be < 500 ms); proves the
  event loop stays free during a slow (500 ms) Gmail check
  (orders answered in 5 ms); proves the orders page at 10k-row
  scale (9 ms, 5 rows, 2000 pages).
- **Preflight** (`preflight.py`, check 10, runs as systemd
  `ExecStartPre`): times analytics p1/p2/p5 + orders page against
  the live DB (all must be < 500 ms); asserts every stateless
  handler has `block=False` and an error handler is registered.
  A failure blocks the service start.
- **Live probe after deploy:** a real send → edit → delete via the
  live bot on both platforms, timed, plus the announcement send
  itself. Numbers go in the "Live numbers" section above.

## What was deliberately NOT done

- **No language rewrite** (see decision above).
- **No in-memory cache layer:** a DB read is ~0.8 ms; an in-memory
  layer would save < 1 ms per reply and add a second source of
  truth / invalidation risk.
- **No `edit_message_media` for chart pages:** `BaleBot` does not
  override it, so the caption would reach Bale as raw HTML. Chart
  pages keep delete + resend (Bale-safe).
- **No `concurrent_updates(N)` on the builder:** PTB warns against
  it with stateful handlers; `block=False` on stateless handlers
  achieves the same concurrency while the ConversationHandler
  stays sequential.
- **No change to:** removed features, business logic, Digikala
  behaviour, voice transcription (ON HOLD), on-demand-only
  login-code check, Shamsi display, DB-first replies, Design B
  cards, button design B.
