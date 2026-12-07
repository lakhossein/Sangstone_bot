# Button designs — Sangstone bot v1.1.2 (16 Azar 1405 / 2026-12-07)

4-step plan (same as v1.1.1, user-confirmed 2026-12-07 19:03, reused for
buttons 2026-12-07 19:25): (1) several subagents review button designs,
(2) shortlist 3–5 designs, (3) subagents test them against the bot's
real features on Telegram + Bale, (4) implement only the single winner
as v1.1.2. Design B card sections from v1.1.1 stay the base — buttons
must fit the cards, not replace them.

## Step 1 — Research findings (per worker, with sources)

### Telegram button best practice
- Inline keyboards for everything; reply keyboards for nothing in this
  bot (inline edits in place, reply taps pollute history).
- `callback_data` 1–64 BYTES UTF-8, not chars — Persian = 2 bytes/char,
  emoji = 4 bytes. Short ASCII codes only (`m:orders`, `o:123456`,
  `pg:orders:2`), resolve server-side; unit-test every keyboard.
- Answer every callback FIRST, before any DB/API work (unanswered tap
  spins ~15–30 s); empty answer for navigation, short toast ≤ 200 chars
  for confirmations, modal `show_alert` only for errors.
- Edit in place, never a new message per navigation step; handle
  «Message is not modified» gracefully; throttle edits ~1/sec/chat.
- Max 2 buttons/row for Persian; 1/row for long labels; labels ≤ 20
  chars (ideally 12–15 Persian); detail lives in the message body.
- One leading emoji per button, fixed 1:1 mapping, never meaning by
  emoji alone (screen readers announce emoji names).
- One primary action per screen, first row, full width; secondaries
  paired below.
- Breadcrumb in text + Back on every screen + Home past 2 levels;
  Back = one level up, never generic «back to menu».
- No dead/no-op buttons ever; page indicator in text, not a button;
  stale buttons neutralised (edit keyboard away after a choice).
- Slow work → instant `⏳ در حال…` placeholder, then result.
- Destructive actions → confirm screen, safe option first, `danger`
  style; never confirm via modal.
- `style` (primary/success/danger) sparingly, never colour alone
  (older clients ignore it); commands ≤ 5 as backup only.
- Sources: core.telegram.org/api/bots/buttons, grammy.dev,
  gramio.dev/guides/ux-patterns, teleminute.com/blog/telegram-bot-ux-best-practices,
  docs.python-telegram-bot.org (InlineKeyboardButton).

### Bale button UX
- Official docs (docs.bale.ai): Bot API «based on the Telegram Bot
  API, with minor changes». Inline keyboards for navigation; reply
  keyboard persists until replaced/removed.
- One action per button — exactly one of `url`, `callback_data`,
  `web_app`, `copy_text`; two action fields = API error.
- `callback_data` 1–64 BYTES, short opaque codes, server-side lookup.
- Answer EVERY callback immediately, before slow work; old clients
  (callback_query_id starting with `1`, pre-Khordad 1404) do NOT
  support answerCallbackQuery — convey result by editing instead.
- `style` primary/success/danger on both button types; at most one
  primary per screen; old/beta clients ignore style — label must
  carry the meaning.
- Labels short, verb-first, ≤ ~20 Persian chars, one leading emoji
  max, plain text only in labels (no HTML/Markdown inside a label).
- Layout: max 2/row, 1/row for long Persian labels; max 5 items/page.
- Edit in place (`editMessageText` / `editMessageReplyMarkup`); no
  disabled button on Bale — simulate by editing the keyboard away.
- Bale Markdown only, no `parse_mode`, no HTML; bold `*متن*`
  single-star with surrounding spaces; `**bold**` does NOT work.
- Latin codes out of labels (DKP/order ids in the message body);
  pagination state in `callback_data`, page indicator in the body.
- Toasts ≤ 200 chars, confirmation only; `show_alert` sparingly.
- No delete-based cleanup (delete only single message, < 48 h);
  rate limits interaction-based, honour 429 + `retry_after`.
- Parity gaps vs Telegram: no custom emoji on buttons, no
  `resize/one_time/selective` reply-keyboard options, no bulk delete,
  `sendChatAction` reported non-functional, `setMyCommands` one
  global list, updates retained 24 h / latest 2,000.
- Sources: docs.bale.ai, gt-bot Bale skill, baleio/baleropy (PyPI),
  zharf.ai Bale tutorial.

### Current audit (v1.1.1, code-verified)
Already good: no dead noop buttons; `home_row()` uniform on all main
flows; no `callback_data` over 64 bytes (max ~23 B); pagination
consistent; no removed feature leaks back through buttons; draft
preservation (H3) works; chart pages delete the stub; refresh
completion button exists.
Ranked gaps (fixed in this patch unless noted):
- **P0-1 `🏠 منوی اصلی` (inline) probably fails.** `more_callback`
  `more:home` (`menu.py:140-149`) calls `query.edit_message_text(…,
  reply_markup=main_menu_keyboard())` — a ReplyKeyboardMarkup passed
  to an edit call, where Telegram only accepts InlineKeyboardMarkup.
  The single most-tapped inline button in the bot.
- **P0-2 Analytics chart ↔ text navigation likely fails.**
  `analytics_callback` (`analytics.py:187-189`) uses
  `edit_message_text` for non-chart pages even when the current
  message is a chart photo (pp. 2, 5) — needs `edit_message_caption`
  or delete+resend. Same pattern in `refresh.py:94`.
- **P1-3 `➕ بیشتر` shortcuts leave a permanent stub.**
  `more_callback` edits to «در حال باز کردن…», then the section sends
  a NEW message — the stub stays forever.
- **P1-4 Error edits strip all buttons.** «سفارش پیدا نشد»
  (`orders.py:194`), «این سوال پیدا نشد»
  (`buyer_questions.py:139, 154`), `refresh.py:84, 108` edit with no
  `reply_markup` — keyboard vanishes mid-flow.
- **P1-5 Feature-request conversation traps the user:** no Cancel
  button, prompt has no keyboard, any main-menu tap while waiting is
  swallowed as feature text; cancel only via `/cancel`.
- **P1-6 No Back button anywhere.** `back_row()` exists but is unused;
  every flow is Home-or-nothing.
- **P1-7 Analytics has no jump:** 9 taps to reach p.10; p.10's
  cross-link to `/goal` is text-only.
- **P1-8 Logincode/feature 2–4 taps away**, logincode has no retry
  button; `/help` absent from the main menu.
- **P1-9 Refresh completion is a one-button message** (only
  «👀 دیدن داده‌های تازه», no Home); inline refresh does not
  re-render the current view.
- **P2-10 Duplicate labels, different targets:**
  `🔄 به‌روزرسانی` reply vs inline do different things;
  `🏠 منوی اصلی` reply vs inline (P0-1); 💡 shared by suggest and
  feature; `🎯 هدف` vs `🎯 هدف فروش ماهانه` same target, two labels.
- **P2-11 Inconsistent ordering** between main menu and `➕ بیشتر` p.1
  (questions 2nd vs 4th) — no stable spatial memory.
- **P2-12 Unclear labels:** «👀 دیدن داده‌های تازه» doesn't say it
  re-opens the last section; draft buttons don't say the text arrives
  as a separate copyable message; question-list buttons carry no
  answered/unanswered status and can be near-identical.
- **P2-13 Draft buttons give no state feedback** (repeat tap re-sends
  the same draft).
- **P2-14 Several replies have no inline keyboard at all:** `/goal`
  invalid amount, `/order` no-arg/not-found, feature prompt, QA
  reorder answer, refresh rate-limited reply, voice error paths.
- **P2-15 Scheduler alerts + weekly report have zero buttons** —
  shipping alert names an order but offers no «view order» button;
  weekly report names `/analytics` as text only.
- **P3-16 Dead code:** `noop` handler (`bot.py:93`), dead `back_row()`,
  dead `🔙 بازگشت` text branch, unreachable feature regex entry.

### Button accessibility & aesthetics (Persian mobile)
- No control over button size/font/fill on Telegram or Bale —
  hierarchy must come from position, row width, order, wording.
- One primary per screen (position, not colour); ≤ 6 choices on the
  main menu, ≤ 5 on any inline screen (Hick–Hyman, Cowan ~4 chunks).
- Label = verb + object for actions, noun for destinations; ≤ 2
  words, ≤ 24 chars; never «تایید/انصراف/بله/خیر» alone (in Persian
  «تایید/انصراف» are ambiguous on a cancel dialog).
- One verb per action, glossary-enforced; Persian convention is
  مصدر + مفعول («مشاهده»، «تازه‌کردن»، «بازگشت») — sidesteps تو/شما.
- Tap targets bought with layout: short single-line labels, max 2/row,
  full-width primary; inline screens ≤ 5 rows incl. nav/footer.
- RTL: mirror order and arrows, not numbers — Back points right,
  forward points left: «قبلی ▶» / «◀ بعدی». Current «◀️ قبلی» /
  «بعدی ▶️» is backwards for RTL. Numbers/prices/dates stay LTR in
  Persian digits; do not mirror 🔄.
- Emoji: max 1 per button, leading, never the meaning; one emoji =
  one meaning everywhere — fix 💡 (suggest + feature) and ❓
  (questions + help) collisions.
- Colour/style: never rely on colour (colour-blind, old clients);
  danger = isolation + wording + confirm step.
- Same footer on every detail screen, same order, same labels:
  «بازگشت» = one level up, «منوی اصلی» = home — never two words for
  one destination.
- Every tap visibly responds; loading = label edit to
  «⏳ در حال تازه‌کردن…» + ignore duplicate taps.
- Older eyes: short untruncated dissimilar labels, no «…»
  abbreviation (Persian has no abbreviation convention).
- Group by task, most-used first, progressive disclosure; max depth
  3 levels, way home on every level.
- Sources: Apple HIG / Material tap targets, WCAG 2.2, NN/g microcopy,
  seemerce.com + faragiri.com (Persian buttons), tg-staff.com
  (Telegram menus ≤ 3 levels, 4–6 buttons/layer), RTL guides
  (randeepskloset, ronasit), emoji/screen-reader sources.

## Step 2 — Shortlist (5 designs)

- **A — Compact 2-per-row inline** (evolved current): paired rows,
  `home_row()` footer [refresh, home], no Back.
- **B — Grouped task cards, one primary action**: primary full-width
  row 1, secondaries paired below, footer [▶ بازگشت][🔄 تازه‌کردن]
  + [🏠 منوی اصلی] full-width; Back on every screen.
- **C — Minimal one-primary + secondary row**: one primary row, one
  row of 2 secondary, footer home only; the rest behind «➕ بیشتر».
- **D — Icon-first single-column list**: 1 button/row, numbered,
  single column, Back + Home.
- **E — Paginated rows with jump menu**: like A plus a
  «📋 فهرست صفحه‌ها» jump row on list screens (analytics jump list).

## Step 3 — Test results (mock/offline renders, Telegram + Bale, per feature)

Method: `/tmp/button_design_test.py` builds each design for the real
screens (main menu 9 actions, orders list 5 items, detail, questions,
analytics, suggest/goal/settlement, logincode, refresh completion,
scheduler alerts) and measures rows, buttons, max label chars, max
`callback_data` bytes, Back/Home/Refresh presence and tap counts.
All designs: max label 16 chars, max callback 23 B (≤ 64 B by
construction — short ASCII codes only).

| Design | Main menu rows/btns | Orders list rows/btns | Back | Home | Refresh | Primary full-width | Taps: goal / logincode / analytics p.10 |
|---|---|---|---|---|---|---|---|
| A Compact 2-per-row | 5 / 9 | 7 / 9 | ✗ | ✓ | ✓ | ✗ | 1 / 3 / 1+9 |
| **B Grouped, one primary** | **6 / 9** | **5 / 7** | **✓** | **✓** | **✓** | **✓** | **1 / 3 / 1+1** |
| C Minimal | 3 / 4 | 3 / 4 | ✗ | ✓ | ✗ | ✓ | 2 / 4 / 2+9 |
| D Single-column | 9 / 9 | 8 / 9 | ✓ | ✓ | ✗ | ✓ | 1 / 3 / 1+9 |
| E Paginated + jump | 5 / 9 | 8 / 10 | ✗ | ✓ | ✓ | ✗ | 1 / 3 / 1+1 |

Scored 1–5 on aesthetics / accessibility / user-friendliness / tap
count / Bale parity:

| Design | Aesthetics | Accessibility | User-friendliness | Tap count | Bale parity | Mean / Overall |
|---|---|---|---|---|---|---|
| A Compact 2-per-row | 4 | 3 | 4 | 4 | 4 | 3.8 |
| **B Grouped, one primary** | **5** | **5** | **5** | **4** | **5** | **~4.8 — WINNER** |
| C Minimal | 4 | 4 | 3 | 2 | 4 | 3.4 |
| D Single-column | 3 | 5 | 3 | 4 | 5 | 4.0 |
| E Paginated + jump | 4 | 4 | 4 | 5 | 4 | 4.2 |

Per-feature verdicts (fits / partial / fails), summary:
- **A**: fits main menu, orders, suggest, goal, settlement, logincode;
  partial on questions (no status in labels), analytics (no jump,
  9 taps to p.10), refresh (no re-render); fails Back/Home (P0-1
  Home bug, no Back anywhere).
- **B**: fits main menu, orders list/detail, questions, suggest, goal,
  settlement, logincode, refresh completion, scheduler alerts (action
  buttons on alerts); partial on analytics (jump list covers it — 1+1
  taps), reorder (single-card, no per-product action — correct, none
  exists), voice (no action exists — queue is invisible by design).
  Best readability, Bale parity (same rows work on both — no
  HTML/`**bold**` in labels, no ReplyKeyboard in edits).
- **C**: fits /start, orders detail, goal; fails tap count (core
  features demoted behind «➕ بیشتر»: goal 2 taps, logincode 4 taps)
  and refresh (no refresh button on lists); lowest tap count is a
  mirage — it hides the features instead of reaching them.
- **D**: fits questions, orders detail; partial on main menu (9 rows —
  scrolls off a phone screen, iOS sheet scrolls past ~5 rows) and
  analytics (no jump); safest on RTL/Bale, weakest on density.
- **E**: fits analytics (jump list — 1+1 taps) and orders; partial on
  main menu (no Back, no primary) and questions; the jump row is
  worth borrowing, the rest is A.

## Step 4 — Winner: Design B (Grouped task cards, one primary action)

Implemented as v1.1.2, with the other designs' strengths borrowed as
binding amendments:
- **B as base**: primary full-width row 1, secondaries paired, footer
  [▶ بازگشت][🔄 تازه‌کردن] + [🏠 منوی اصلی] full-width, Back on
  every screen, shared `footer_rows()`/`home_inline_keyboard()` in
  `handlers/format.py` + `handlers/menu.py` used by every handler.
  (Detail screens backed by a list keep a destination-labelled back
  instead of the generic one: [📦 فهرست سفارش‌ها] on order detail,
  [📋 فهرست سوال‌ها] on question detail — same one-level-up meaning,
  clearer label.)
- **From E**: analytics jump list («📋 فهرست تحلیل‌ها», 10 pages,
  5 per page) — analytics p.10 is now 1+1 taps, not 1+9.
- **From D**: single-column item rows (orders, questions) — labels
  stay one line, one item per row.
- **From C**: no extra buttons on single-card screens — suggest, goal,
  settlement, reorder keep one primary + footer only.
- **From A**: 2-per-row pairing kept for short nav labels on the
  main menu and `➕ بیشتر`.
- **Label glossary (one verb per action)**: «تازه‌کردن» replaces
  «به‌روزرسانی» everywhere; «🎯 هدف فروش» (was bare «هدف»);
  «📝 درخواست فیچر» (💡 now belongs to suggest only);
  «📖 راهنما» (❓ now belongs to questions only);
  «💰 تسویه بعدی» / «🛒 سفارش مجدد» (question-form labels dropped);
  «✍️ پیش‌نویس ۱/۲/۳» (shorter draft buttons);
  pagination arrows swapped for RTL: «قبلی ▶» / «◀ بعدی».
- **Audit gaps fixed in this patch**: P0-1 Home now edits in place
  with an INLINE home keyboard (no ReplyKeyboardMarkup in any edit);
  P0-2 chart→text navigation edits the caption on photo messages;
  P1-3 `➕ بیشتر` stub deleted after the section opens; P1-4 error
  edits keep a Home button; P1-5 feature prompt has a «❌ لغو» button
  (and the unreachable regex entry is fixed); P1-6 Back on every
  screen via `back_row()`; P1-7 analytics jump list + p.10 goal
  button; P1-8 logincode retry button («🔄 بررسی دوباره»);
  P1-9 refresh completion has Home + re-opens the last view;
  P2-10 duplicate labels/emoji collisions removed, menu order
  unified (main menu = `➕ بیشتر` p.1 order); P2-12 question-list
  buttons show ❓/✅ status, draft buttons say the text arrives as a
  separate message; P2-13 draft tap answers a toast
  («پیش‌نویس ۱ انتخاب شد»); P2-14 keyboards added to `/goal` invalid
  amount, `/order` no-arg/not-found, QA reorder answer, refresh
  rate-limited reply, voice error paths; P2-15 scheduler alerts
  carry action buttons (shipping → «📦 دیدن سفارش», settlement →
  «💰 تسویه‌ها», weekly report → «📊 تحلیل‌ها», goal → «🎯 هدف فروش»);
  P3-16 dead `noop` handler, dead `🔙 بازگشت` branch removed.
- **Not changed**: no removed feature re-added; no business logic /
  Digikala behaviour changed; voice transcription stays ON HOLD (no
  STT); login-code check stays on-demand only; Shamsi display
  everywhere; DB-first replies; Design B cards unchanged.
