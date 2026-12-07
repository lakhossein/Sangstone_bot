# UI design variants — Sangstone bot v1.1.1 (16 Azar 1405 / 2026-12-07)

4-step plan (user-confirmed 2026-12-07 19:03): (1) several subagents review
designs, (2) shortlist 3–5 designs, (3) subagents test them against the bot's
real features on Telegram + Bale, (4) implement only the single winner as v1.1.1.

## Step 1 — Research findings (per worker, with sources)

### Telegram best practice
- Edit-in-place navigation (one living message per flow); new messages only for events.
- Breadcrumbs + Back + Home on every screen; no dead ends.
- Key number first; 3-zone hierarchy (bold title → context → italic meta); bold only the title.
- HTML over MarkdownV2 (only 3 chars to escape; MarkdownV2 needs 18). Escape all dynamic data at the boundary.
- No native tables: `<pre>` monospace only, design for 32–38 columns on a phone; prefer `label: value` lines; reserve tables for compact 2–3 column summaries.
- 4096-char limit; split at ~3800 chars before formatting; paginate lists instead of dumping.
- Reply keyboard = persistent main nav only; inline keyboards for everything else. `callback_data` ≤ 64 bytes (Persian chars are 2 bytes). Answer every callback instantly.
- RTL: never start a Persian line with a Latin word/number; IDs in `<code>` at line end; Persian ی/ک, ZWNJ.
- Sources: core.telegram.org/api/bots/buttons, core.telegram.org/api/entities, grammy.dev (parse mode), gramio.dev/guides/ux-patterns, telegram-bot-api.info (keyboards), picklog.cc (4096 limit).

### Bale
- Official docs (docs.bale.ai): all text is Markdown, **no `parse_mode`**. Bold `*text*` (single asterisk, spaces around), italic `_text_`, links `[text](url)`. `**bold**` NOT supported.
- No HTML tags, no MarkdownV2, no documented inline code / fenced code blocks (triple backtick is Bale's inline-note syntax). No `<pre>` tables on Bale.
- Keyboards mirror Telegram shapes; `callback_data` 1–64 bytes; answerCallbackQuery within 10 s; old clients (id starting `1`) don't support it. Button `style` success/danger/primary is Bale-only, newer clients only.
- Message length 1–4096 chars. Charts as rendered images via sendPhoto. Editing exists; delete only within 48 h.
- Pitfalls: raw HTML leak (#1), `*`/`_` in data (e.g. `javaheri_masih`) triggering formatting, RTL reordering of `*...*` next to Latin tokens, stale parse_mode in shared code.
- Sources: docs.bale.ai, zharf.ai Bale tutorial, gt-bot Bale skill, baleio (PyPI), baleropy, n8n Bale nodes.

### Persian UX
- One digit rule: Persian digits `۰–۹` for everything read; Latin digits only for machine IDs (DKP, order ids) isolated in `<code>`/backticks. Never Arabic-Indic `٠–٩`. Thousands separator `٬`, decimal `٫`, percent `٪`, year never grouped (`۱۴۰۴`).
- Shamsi canonical: weekday + day + month + year, e.g. `دوشنبه ۱۶ آذر ۱۴۰۵` (16 Azar 1405 IS a Monday — the task example saying جمعه was wrong). Short form `۱۴۰۵/۰۹/۱۶`. Time 24 h Tehran, e.g. `۱۴:۳۰`.
- RTL: Latin IDs on their own line or in `<code>`; label first, value second; no monospace ASCII tables with Persian labels — use `label: value` lines.
- Money: Toman on screen, Rial in storage, never both.
- Wording: short, verb-first, informal singular «تو»; buttons ≤ 2 words, ≤ ~24 chars, max 2/row; messages under 5–6 lines; bold only the one thing that matters; one glossary term per concept (سفارش، کالا، قیمت، تسویه…); Persian ی/ک + ZWNJ.

### Current audit (v1.1.0, code-verified)
Already good: Shamsi + Persian digits everywhere, Bale bold fix, freshness lines, DB-first, removed features stay removed, voice honestly labelled unavailable.
Ranked gaps: H1 refresh doesn't re-render current view; H2 shipping reminders duplicate every 30 min; H3 choosing a draft destroys the draft text; H4 login-code sender `<info@digikala.com>` unescaped; H5 settlement mismatch can never fire live; H6 no /help, unknown commands silent; H7 suggest/analytics uncapped full lists; H8 analytics p.5 chart is 7-day under a 30-day page; H9 chart pages leave a dead stub message; H10 analytics p.9 returns stub (should be removed → 10 pages); H11 `<pre>` tables fragile on phones, broken on Bale; M1 dead noop page buttons; M2 dead timeline button; M3 order detail missing order date; M4 timeline arrow backwards in RTL; M5 refresh completion shows raw English dataset names; M6 scheduler alerts plain text, no buttons; M7 weekly report thin; M8 question detail no freshness/date; M9 inconsistent empty states; M10 «🏠 منوی اصلی» leaves a stub + repeats greeting; M11 voice row advertises a broken feature + false notification promise; M12 feature flow strands user; M13 reorder does live Basalam lookups before replying; M14 goal set shows no progress/keyboard; M15 logincode sends two messages; M16 Q&A fallback is a dead end.

## Step 2 — Shortlist (4 designs)

- **A — Compact Tables** (evolved current): bold title, key number, `<pre>` table Telegram / label:value Bale.
- **B — Card-Style Short Sections**: bold title, 1–3 line context, `• label: value` lines, key number first, italic freshness last, edit-in-place, breadcrumbs + Back/Home.
- **C — Minimal One-Line Summaries**: one line per item, max 5/page, `‹ n/m ›` pagination, drill-down detail cards, short /start hero.
- **D — Label:Value Lines Only**: no tables anywhere, one bold item per message, IDs isolated on own line.

## Step 3 — Test results (mock/offline renders, both platforms, per feature)

Criteria scored 1–5: phone readability, tap count, Persian RTL + Shamsi, table fit / no overflow, no HTML leak to Bale, consistency across handlers.

| Design | Readability | Tap count | RTL + Shamsi | Table fit | No HTML leak | Consistency | Mean / Overall |
|---|---|---|---|---|---|---|---|
| A Compact Tables | 4 | 4 | 3 | 3 | 4 | 3 | 3.5 |
| **B Card Sections** | **5** | **4** | **5** | **4** | **5** | **4** | **~4.5 — WINNER** |
| C Minimal Drill-down | 4 | 5 | 5 | 4 | 4 | 4 | 4.33 |
| D Label:Value Only | 4 | 3 | 5 | 5 | 5 | 3 | 4.0 |

Per-feature verdicts (fits / partial / fails), summary:
- **A**: fits /start, orders, suggest, goal, settlement, logincode, voice; partial on questions (draft preservation behavioural), analytics (page-jump, 3-col overflow), reorder (2-col max). `<pre>` is LTR — weakest RTL element.
- **B**: fits /start, orders, order detail, suggest, goal, settlement, logincode, empty states; partial on questions (draft preservation needs live tap test), analytics (11 pages, 1 tap/page — needs jump/cap), reorder (10-item lists need paging), refresh (re-render must be proven live), voice fallback button. Best readability and Bale parity.
- **C**: fits /start, orders, history, goal, settlement, reorder, refresh*, logincode, voice; partial on questions (no native one-tap copy), analytics (11-item menu = 10 taps), suggest (cap must be enforced in code). Lowest tap count, but one-line truncation loses product identity and deep pagination is tedious.
- **D**: fits /start, orders, order detail, questions, goal, settlement, refresh, logincode, voice, charts-as-photo; partial on suggest, analytics profit, top-sellers, reorder (comparison density lost: 10 rows become 30–40 lines). Safest on RTL/Bale, weakest on comparison.

## Step 4 — Winner: Design B (Card-Style Short Sections)

Implemented as v1.1.1, with the other designs' strengths borrowed as binding amendments:
- **B as base**: card sections, key number first, edit-in-place, breadcrumbs + Back/Home, bold title only.
- **From D**: no `<pre>` tables anywhere — all numbers are `• label: value` lines (Bale-safe, RTL-safe). `fmt_table` kept only as a deprecated helper, no handler uses it.
- **From C**: hard caps — max 5 items per page/list, top-5 for suggest/analytics/reorder, `‹ n/m ›` pagination, page indicator as plain text (never a noop button).
- **From A**: key number before any list; shared `card()` renderer in `handlers/format.py` used by every handler (no per-handler copy-paste drift).
- **Audit gaps fixed in this patch**: H1 refresh re-renders current view (view tracking + «👀 دیدن داده‌های تازه»); H2 reminder dedup via `notifications_log`; H3 draft choice sends the chosen draft as a separate message and keeps drafts visible; H4 sender email escaped; H5 dead settlement-mismatch line removed; H6 `/help` + unknown-command fallback; H7 caps on suggest/analytics; H8 30-day chart fixed; H9 chart pages delete the stub message, caption only; H10 analytics p.9 removed (10 pages); H11 tables removed (see D); M1 noop page buttons removed; M2 dead timeline button removed; M3 order date added; M4 timeline arrow → «از … به …»; M5 Persian dataset labels in refresh completion; M6 scheduler alerts get bold titles; M7 weekly report gets per-day totals + previous-week comparison; M8 question detail gets freshness + date; M9 uniform empty states; M10 home edits in place, short text, no re-greeting; M11 voice row removed from «➕ بیشتر», false notification promise removed; M12 feature confirmation/cancel get home keyboard; M13 reorder replies instantly from cached stock (source labelled); M14 goal set shows progress + keyboard, 1-decimal percent; M15 logincode edits its «در حال بررسی…» message in place; M16 Q&A fallback gets tappable buttons.
- **Not changed**: no removed feature re-added; no business logic / Digikala behaviour change; voice transcription stays ON HOLD (no STT); login-code check stays on-demand only; Shamsi display everywhere; DB-first replies.
