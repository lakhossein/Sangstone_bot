#!/usr/bin/env python
"""Pre-start validation for the Sangstone bot (v1.1.1).

Runs BEFORE the bot comes up — as systemd ExecStartPre and manually
before deploys. Exits 0 only if EVERY check passes; any failure blocks
the service start (fail fast, never start a half-broken bot).

Checks (each prints PASS/FAIL; no message is ever sent, no updates
are consumed — getMe only):
 1. imports: bot, handlers, utils, bale_bot, notifier, scheduler, cache
 2. formatting (both platforms): Telegram card has <b>, NO <pre>
    (Design B v1.1.1 — tables removed); Bale conversion of the same
    text has NO HTML leak and has *bold* markers; Shamsi date
    2026-12-07 == ۱۶ آذر ۱۴۰۵
 8. UI design B (v1.1.1): analytics has 10 pages (returns page
    removed), no page contains <pre> or «مرجوعی», page 5 chart is the
    30-day forecast, /help + unknown-command handlers reply
 3. Digikala tokens file: present, valid JSON, access+refresh tokens,
    refresh token not expired (access may be expired — the client
    auto-refreshes it; that is INFO, not a failure)
 4. Telegram getMe + Bale getMe (resolved vault tokens): expect bot
    id 8449990464 / 2124372822, username sangstonebot
 5. DB readable: SQLite opens, cache_meta table exists (warn if empty)
 6. Both PTB applications build (no network): handler counts, Bale app
    uses BaleBot, no removed commands, feature conversation present
 7. Scheduler jobs: light_panel_check 5 min + heavy_refresh 30 min,
    NO login_code_watch (on-demand only)
10. Speed gate (v1.1.3, 500 ms KPI): handler-side time of the core
    handlers (incl. chart pages p2/p5) under 500 ms, every stateless
    handler block=False, error handler registered. Any failure here
    blocks the start — a slow version can never deploy.
11. Chart language (v1.1.5, user correction 2026-12-07 20:25): every
    string inside a chart image is English only (Latin script) —
    Persian renders garbled in matplotlib. Chart DATES are Jalali in
    English («16 Azar», NOT Gregorian «Dec 7» as in v1.1.4) and the
    chart font is SF Pro Text (fonts/, from the official Apple
    SF-Pro.dmg). Renders both charts with missing-glyph warnings as
    ERRORS (the Noto Sans Arabic font dropped Latin/em-dash glyphs),
    asserts the Persian guard rejects Persian input, and asserts the
    resolved chart font is SF Pro Text. A garbled chart blocks the
    start like any other failure.
18. Basalam info (v1.3.0): detail button placement, seed map,
    variant->DKP->pid resolver + exact-title fallback, Rial->Toman
    parsing, discount caption, fresh-cache photo handler path.
19. Products + manual matching (v1.4.0/v1.4.1): catalog seed
    2,394 rows by exact Digikala status, all/unmatched/matched
    filters, matched detail counterpart + change-link, allowlist
    (owner Telegram/Bale + Heydar Bale; stranger refused), link
    parsing,
    vendor guard, confirm writes manual_matches+catalog+basalam_map,
    conflict move, reseed preserves manual matches.
12. Polling pools (v1.1.5, folded into check 6 "applications
    build"): polling and sends use distinct HTTPX pools (2/8) —
    see check 6.

32. Canonical sync (v1.15.2): bare-DKP normalization, canonical
    wins over stale seed/manual, transfer visible in map+catalog,
    idempotent, no duplicate pid, soft-delete de-duplicated.
33. Unprocured list items (v1.16.0): «تأمین‌نشده‌ها» order blocks
    carry each unprocured item's full product name + purchase
    price (Rial, qty/line total, «—» unmatched, cap + remainder).
35. Sync-everything (v1.16.4): panel scan writes through
    canonical, bot catalog materializes from canonical, bot-ahead
    rows hidden, draft_id collision soft-retired, per-status count
    equality (sync_health) after refresh, idempotent.
34. Bidirectional flow (v1.16.0): bot-entered procurement marks,
    goals, skips, stock decisions, orders/items, manual matches,
    duplicate cases push to canonical; canonical duplicate cases,
    procurement, goals, buyer-question status pull back; round
    trip survives bot-DB loss; purchase price from canonical
    Basalam catalog, not stale live cache.
31. Price-audit target rule (v1.15.1): target on purchase only
    (max(2.43x, (purchase+22,000 Toman)/0.448), ceil 100 Rial),
    below-target gap/weeks at weekly 5%, AV01/onakit excluded,
    pricing_ramp read with pid guard, old below_floor alias.
25. Extras cleanup (v1.10.0): reorder deleted everywhere (no
    button/command/handler, old callbacks polite), «بررسی قیمت»
    audit groups/pagination/empty from cache, no weekly_report
    job, Saturday digest carries weekly sales, other days not.
24. Roles (v1.8.0 stock + v1.9.0 non-manager + v1.9.1 auto):
    Milad confirmation step DISABLED by flag (keyboard/help =
    normal non-manager, stock callbacks denied for everyone),
    auto decision + dedupe + stock<=3/title-mismatch blocks;
    legacy one-by-one flow still tested with flag monkeypatched
    on; managers unchanged, admins exactly Ekhtesasi+Heydar.

Usage: .venv/bin/python preflight.py   (needs the service env:
USE_VAULT_TOKENS=1 and the egress proxy vars; ExecStartPre inherits
them from the unit file).
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    RESULTS.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" — {detail}" if detail else ""))


async def main() -> int:
    # 1. imports
    try:
        import bale_bot  # noqa: F401
        import bot as bot_module
        import cache  # noqa: F401
        import notifier  # noqa: F401
        import scheduler as scheduler_mod
        from config import settings
        from handlers.format import card, kv, title
        from utils import assert_no_html_leak, fmt_jalali, to_bale_markdown
        # Migrate DB schema first (ExecStartPre runs before bot
        # startup init; new columns must exist for later checks).
        from db import init_db as _init_main
        await _init_main(settings.database_path)
        check("imports", True)
    except Exception as exc:
        check("imports", False, str(exc))
        return 1

    # 2. formatting, both platforms
    try:
        tg = card("📦", "سفارش‌ها", key="سفارش‌های باز: <b>۲</b>",
                  lines=[kv("مبلغ", "۱٬۰۰۰ ریال")], fresh="آخرین به‌روزرسانی: ۱۶ آذر ۱۴۰۵")
        assert "<b>" in tg, "telegram HTML missing"
        assert "<pre>" not in tg, "v1.1.1: no <pre> tables in cards"
        bale = to_bale_markdown(tg)
        assert_no_html_leak(bale)
        assert "*📦 سفارش‌ها*" in bale, "bale bold marker missing"
        assert "<b>" not in bale and "<pre>" not in bale, "HTML leaked to Bale"
        assert fmt_jalali("2026-12-07") == "۱۶ آذر ۱۴۰۵", "shamsi conversion wrong"
        check("formatting telegram+bale", True, "HTML on Telegram, Markdown on Bale, Shamsi OK")
    except Exception as exc:
        check("formatting telegram+bale", False, str(exc))

    # 3. Digikala tokens file
    try:
        tok_path = HERE / "secrets" / "digikala_tokens.json"
        tok = json.loads(tok_path.read_text(encoding="utf-8"))
        data = tok.get("data") or {}
        assert data.get("access_token") and data.get("refresh_token"), "tokens missing"
        def _parse_dt(exp: dict) -> datetime | None:
            raw = (exp or {}).get("date", "")
            if not raw:
                return None
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                # PHP DateTime JSON: naive date + named timezone.
                try:
                    from zoneinfo import ZoneInfo
                    dt = dt.replace(tzinfo=ZoneInfo((exp or {}).get("timezone") or "Asia/Tehran"))
                except Exception:
                    dt = dt.replace(tzinfo=timezone.utc)
            return dt

        ref_dt = _parse_dt(data.get("refresh_token_expires_at"))
        assert ref_dt is not None and ref_dt > datetime.now(timezone.utc), "refresh token expired"
        acc_dt = _parse_dt(data.get("access_token_expires_at"))
        ref_exp = data.get("refresh_token_expires_at", {}).get("date", "")
        acc_note = "access token valid" if (acc_dt and acc_dt > datetime.now(timezone.utc)) else "access token expired (auto-refresh on first call)"
        check("digikala tokens file", True, f"refresh valid to {ref_exp[:10]}; {acc_note}")
    except Exception as exc:
        check("digikala tokens file", False, str(exc))

    # 4. Telegram + Bale getMe (resolved vault tokens, no sends).
    # v1.1.3: the round-trip is TIMED and reported — it is the
    # dominant cost of a reply (~200–260 ms median through the
    # egress proxy, spikes higher). It is INFO only, not a failure:
    # a proxy spike must not block the service start; the 500 ms
    # gate (check 10) covers the handler side, which the bot owns.
    import time as _time
    import httpx
    for platform, base, expect_id in (
        ("telegram", "https://api.telegram.org/bot", 8449990464),
        ("bale", "https://tapi.bale.ai/bot", 2124372822),
    ):
        token = settings.telegram_token if platform == "telegram" else settings.bale_token
        if not token:
            check(f"getMe {platform}", False, "no token resolved")
            continue
        try:
            _t0 = _time.perf_counter()
            async with httpx.AsyncClient(timeout=20) as client:
                resp = await client.get(f"{base}{token}/getMe")
                body = resp.json()
            _rtt = round((_time.perf_counter() - _t0) * 1000)
            ok = body.get("ok") and body.get("result", {}).get("id") == expect_id
            name = body.get("result", {}).get("username", "?")
            check(f"getMe {platform}", bool(ok), f"id={body.get('result', {}).get('id')} username={name} rtt={_rtt}ms")
        except Exception as exc:
            check(f"getMe {platform}", False, str(exc)[:120])

    # 5. DB readable
    try:
        import aiosqlite
        async with aiosqlite.connect(settings.database_path) as db:
            async with db.execute("SELECT COUNT(*) FROM cache_meta") as cur:
                n = (await cur.fetchone())[0]
        check("db readable", True, f"cache_meta rows={n}" + (" (empty — first refresh will fill it)" if n == 0 else ""))
    except Exception as exc:
        check("db readable", False, str(exc)[:120])

    # 6. Both applications build (no network)
    try:
        tg_app = bot_module.build_application("telegram")
        bale_app = bot_module.build_application("bale")
        from bale_bot import BaleBot
        assert isinstance(bale_app.bot, BaleBot), "bale app is not BaleBot"
        assert not isinstance(tg_app.bot, BaleBot), "telegram app wrongly uses BaleBot"

        def _cmds(app):
            out = set()
            for h in app.handlers.get(0, []):
                cmds = getattr(h, "commands", None)
                if cmds:
                    out.update(cmds)
                entry = getattr(h, "entry_points", None)
                if entry:
                    for e in entry:
                        c = getattr(e, "commands", None)
                        if c:
                            out.update(c)
            return out

        tg_cmds = _cmds(tg_app)
        assert tg_cmds == _cmds(bale_app), "command sets differ between platforms"
        for bad in ("neworder", "version", "price", "queue", "discount", "returns", "level", "reorder"):
            assert bad not in tg_cmds, f"removed command present: {bad}"
        assert "feature" in tg_cmds, "feature command missing"
        n_tg = len(tg_app.handlers.get(0, []))
        n_bale = len(bale_app.handlers.get(0, []))
        assert n_tg >= 15 and n_bale >= 15, f"handler counts tg={n_tg} bale={n_bale}"
        # v1.1.5 (Bale outage 2026-12-07 20:26): polling must use its
        # OWN request pool, never the pool shared with replies —
        # PTB default pool_size=1 produced "Pool timeout" failures in
        # the journal (16:59:28 + 17:01:19 UTC). Bot._request is
        # (get_updates_request, request): assert they are distinct
        # objects with pools 2 (polling) and 8 (sends).
        for _app, _name in ((tg_app, "telegram"), (bale_app, "bale")):
            _poll_req, _send_req = _app.bot._request
            assert _poll_req is not _send_req, f"{_name}: polling shares the send pool"
            _poll_pool = _poll_req._client._transport._pool._max_connections
            _send_pool = _send_req._client._transport._pool._max_connections
            assert _poll_pool == 2 and _send_pool == 8, \
                f"{_name}: pools poll={_poll_pool} send={_send_pool} (want 2/8)"
        check("applications build", True, f"handlers tg={n_tg} bale={n_bale}, commands={sorted(tg_cmds)}, pools poll=2/send=8")
    except Exception as exc:
        check("applications build", False, str(exc)[:200])

    # 7. Scheduler jobs
    try:
        from digikala_client import DigikalaClient
        client = DigikalaClient(mock_mode=True)
        sched = scheduler_mod.build_scheduler(client, notifier.DualNotifier("", ""))
        ids = {j.id for j in sched.get_jobs()}
        assert ids == {"light_panel_check", "heavy_refresh", "shipping_reminders", "settlements", "daily_goal", "daily_status_report", "daily_status_catchup", "basalam_daily_compute", "basalam_daily_catchup", "basalam_morning_report", "basalam_morning_catchup", "central_shadow"}, str(ids)
        from datetime import timedelta
        assert sched.get_job("light_panel_check").trigger.interval == timedelta(minutes=5)
        assert sched.get_job("heavy_refresh").trigger.interval == timedelta(minutes=30)
        check("scheduler jobs", True, "11 jobs, light_panel_check 5min, heavy_refresh 30min, daily status 09:00+catchup, basalam analytics 08:30 compute + 09:00 Milad report + catchups, no weekly_report/login_code_watch")
    except Exception as exc:
        check("scheduler jobs", False, str(exc)[:200])

    # 8. UI design B (v1.1.1)
    try:
        from types import SimpleNamespace
        from handlers import analytics as _an
        from handlers import menu as _menu
        assert _an.N_PAGES == 12, f"analytics pages={_an.N_PAGES} (v1.18.0 events page)"
        for _p in range(1, _an.N_PAGES + 1):
            _t, _c = await _an._page_text(_p, SimpleNamespace(bot_data={}))
            assert "<pre>" not in _t, f"analytics page {_p} still has a table"
            assert "مرجوعی" not in _t, f"analytics page {_p} still mentions returns"
            assert "آخرین به‌روزرسانی" in _t, f"analytics page {_p} missing freshness"
        _t5, _c5 = await _an._page_text(5, SimpleNamespace(bot_data={}))
        assert _c5 and len(_c5) > 1000, "page 5 (30-day forecast) chart missing"
        assert "۳۰ روز" in _t5, "page 5 is not the 30-day forecast"
        check("UI design B", True, "analytics 12 pages, no tables, no returns stub, 30-day chart")
    except Exception as exc:
        check("UI design B", False, str(exc)[:200])

    # 9. Button design B (v1.1.2) — every keyboard, both platforms.
    try:
        from telegram import InlineKeyboardMarkup as _IKM, ReplyKeyboardMarkup as _RKM
        from handlers import analytics as _an
        from handlers import buyer_questions as _bq
        from handlers import menu as _menu
        from handlers import orders as _ord
        from handlers.format import footer_rows, home_row

        def _audit_kb(kb, name: str) -> None:
            rows = kb.inline_keyboard if isinstance(kb, _IKM) else kb.keyboard
            for row in rows:
                for btn in row:
                    label = btn.text
                    cb = getattr(btn, "callback_data", None)
                    assert len(label) <= 48, f"{name}: label too long: {label!r}"
                    if cb is not None:
                        raw = cb.encode("utf-8")
                        assert len(raw) <= 64, f"{name}: callback_data >64B: {cb!r}"
                        assert raw.isascii(), f"{name}: non-ASCII callback_data: {cb!r}"

        _main = _menu.main_menu_keyboard()
        assert isinstance(_main, _RKM)
        _main_labels = [b.text for row in _main.keyboard for b in row]
        assert "🎯 هدف فروش" in _main_labels, "main menu still has bare «هدف»"
        assert "🔄 تازه‌کردن" in _main_labels, "main menu still has «به‌روزرسانی»"
        assert not any("به‌روزرسانی" in t for t in _main_labels), "old refresh label left"
        # v1.10.1: manager layout by importance — exact rows,
        # reply keyboard AND inline home identical.
        _expected_rows = [
            ["📦 سفارش‌ها"],
            ["🗂 محصولات", "🔐 کد ورود دیجی‌کالا"],
            ["❓ سوال‌های مشتری", "📊 تحلیل‌ها"],
            ["💡 بررسی قیمت", "💰 تسویه‌ها"],
            ["🎯 هدف فروش", "🔄 تازه‌کردن"],
            ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
            ["➕ بیشتر"],
        ]
        assert [[b.text for b in r] for r in _main.keyboard] == _expected_rows, \
            [[b.text for b in r] for r in _main.keyboard]
        _home_inline = _menu.home_inline_keyboard()
        assert isinstance(_home_inline, _IKM), "home inline keyboard is not inline"
        _audit_kb(_home_inline, "home_inline")
        assert [[b.text for b in r] for r in _home_inline.inline_keyboard] == _expected_rows
        # Every home/more callback resolves to a known handler.
        _known_cbs = {"more:orders", "more:products", "more:logincode",
                      "more:questions", "more:analytics", "more:suggest",
                      "more:settlement", "more:goal", "more:feature",
                      "more:help", "more:home", "more:page:1",
                      "refresh:now", "photoissues:all:all:0",
                      "basalamanalytics:menu:-:0"}
        _all_cbs = [b.callback_data for r in _home_inline.inline_keyboard for b in r]
        _all_cbs += [cb for page in _menu.MORE_PAGES for _lbl, cb in page]
        assert set(_all_cbs) <= _known_cbs, set(_all_cbs) - _known_cbs
        # «بیشتر»: single page, only extras, no main-menu duplicates.
        assert len(_menu.MORE_PAGES) == 1, _menu.MORE_PAGES
        _audit_kb(_menu.more_menu_keyboard(1), "more p1")
        _more_labels = [lbl for page in _menu.MORE_PAGES for lbl, _cb in page]
        assert _more_labels == ["📝 درخواست فیچر", "📖 راهنما"], _more_labels
        assert not (set(_more_labels) & set(_main_labels)), _more_labels
        for _p in range(1, _an.N_PAGES + 1):
            _audit_kb(_an._keyboard(_p), f"analytics p{_p}")
            assert any("فهرست تحلیل‌ها" in b.text for r in _an._keyboard(_p).inline_keyboard for b in r), \
                f"analytics p{_p} missing jump button"
        for _p in (1, 2):
            _audit_kb(_an._list_keyboard(_p), f"analytics jump p{_p}")
        _sample_orders = [{"order_id": "393606467"}, {"order_id": "393606468"}]
        _audit_kb(_ord._list_keyboard(_sample_orders, 0, True, 2), "orders list")
        # v1.2.0: filter chips — all five present, ASCII callbacks,
        # active chip marked ✓, primary ship chip full-width row 1.
        _counts = {"all": (15, 10), "ship": (2, 1), "proc": (3, 2),
                   "cancel": (9, 6), "return": (1, 1),
                   "unproc": (4, 3), "procdone": (5, 2)}
        _fkb = _ord._list_keyboard(_sample_orders, 0, True, 2, "ship", _counts)
        _audit_kb(_fkb, "orders filter list")
        _flabels = [b.text for r in _fkb.inline_keyboard for b in r]
        assert any("✓ 🚚 برای ارسال • ۲ قلم / ۱ سفارش" in t for t in _flabels), f"active ship chip missing: {_flabels}"
        assert any("همه • ۱۵ قلم / ۱۰ سفارش" in t for t in _flabels), "all chip missing"
        # v1.13.1 exact importance order (user): تأمین‌نشده‌ها +
        # its PDF, تأمین‌شده‌ها + its PDF, برای ارسال + open PDF,
        # then همه/پردازش, مرجوع/لغو (manager).
        _fcbs = [[b.callback_data for b in r]
                 for r in _fkb.inline_keyboard[:6]]
        assert _fcbs == [["orders:f:unproc:0", "orders:pdf:unproc"],
                         ["orders:f:procdone:0", "orders:pdf:proc"],
                         ["orders:f:ship:0", "orders:pdf"],
                         ["orders:shipments:0"],
                         ["orders:f:all:0", "orders:f:proc:0"],
                         ["orders:f:return:0", "orders:f:cancel:0"]], _fcbs
        _flabels5 = [[b.text for b in r]
                     for r in _fkb.inline_keyboard[:3]]
        assert "⏳ تأمین‌نشده‌ها" in _flabels5[0][0]
        assert _flabels5[0][1] == "📄 PDF تأمین‌نشده‌ها"
        assert "✅ تأمین‌شده‌ها" in _flabels5[1][0]
        assert _flabels5[1][1] == "📄 PDF تأمین‌شده‌ها"
        assert "🚚 برای ارسال" in _flabels5[2][0]
        assert _flabels5[2][1] == "📄 PDF سفارش‌های باز"
        # Non-manager: same first three rows, no status chips.
        _rkb = _ord._list_keyboard(_sample_orders, 0, True, 2, "ship",
                                   _counts, restricted=True)
        _rcbs = [[b.callback_data for b in r]
                 for r in _rkb.inline_keyboard[:3]]
        assert _rcbs == [["orders:f:unproc:0", "orders:pdf:unproc"],
                         ["orders:f:procdone:0", "orders:pdf:proc"],
                         ["orders:f:ship:0", "orders:pdf"]], _rcbs
        assert _ord.FILTER_ORDER == ["unproc", "procdone", "ship",
                                     "all", "proc", "return",
                                     "cancel"]
        _sample_qs = [{"question_id": "1", "product_title": "دستبند عقیق مدل X",
                       "question": "اصل است؟", "status": "unanswered"},
                      {"question_id": "2", "product_title": "گردنبند یشم",
                       "question": "موجود است؟", "status": "answered"}]
        _audit_kb(_bq._list_keyboard(_sample_qs, 0, False), "questions list")
        _audit_kb(_bq._detail_keyboard(_sample_qs[0]), "question detail")
        assert any("✍️ پیش‌نویس" in b.text for r in _bq._detail_keyboard(_sample_qs[0]).inline_keyboard for b in r)
        assert any("❓" in b.text for r in _bq._list_keyboard(_sample_qs, 0, False).inline_keyboard for b in r), \
            "question list missing unanswered status marker"
        assert any("✅" in b.text for r in _bq._list_keyboard(_sample_qs, 0, False).inline_keyboard for b in r), \
            "question list missing answered status marker"
        _foot = footer_rows("orders:page:0")
        assert len(_foot) == 2 and len(_foot[0]) == 2 and len(_foot[1]) == 1, "footer shape wrong"
        assert "بازگشت" in _foot[0][0].text and "تازه‌کردن" in _foot[0][1].text
        assert "منوی اصلی" in _foot[1][0].text

        # P0-1 live-path check: more:home must edit with an INLINE
        # keyboard (the old code passed a ReplyKeyboardMarkup and
        # Telegram rejected the edit).
        class _FakeMsg:
            def __init__(self):
                self.text = "➕ بیشتر"
                self.photo = None
                self.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            async def delete(self):
                return None

        class _FakeQuery:
            def __init__(self, data, msg):
                self.data = data
                self.message = msg
                self.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
                self.kwargs = {}
                self.caption = None
            async def answer(self, *a, **k):
                return None
            async def edit_message_text(self, text, **kwargs):
                self.kwargs = kwargs
                return None
            async def edit_message_caption(self, caption=None, **kwargs):
                self.caption = caption
                self.kwargs = kwargs
                return None

        _fm = _FakeMsg()
        _fq = _FakeQuery("more:home", _fm)
        _upd = SimpleNamespace(callback_query=_fq, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                               effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        _ctx = SimpleNamespace(bot_data={}, args=[])
        await _menu.more_callback(_upd, _ctx)
        assert isinstance(_fq.kwargs.get("reply_markup"), _IKM), \
            "more:home edit does not use an inline keyboard (P0-1)"
        assert not isinstance(_fq.kwargs.get("reply_markup"), _RKM)

        # P0-2 live-path check: chart photo → text page edits the caption.
        _fm2 = _FakeMsg()
        _fm2.photo = [object()]
        _fq2 = _FakeQuery("analytics:1", _fm2)
        _upd2 = SimpleNamespace(callback_query=_fq2, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
        await _an.analytics_callback(_upd2, _ctx)
        assert _fq2.caption is not None, "chart→text navigation did not edit the caption (P0-2)"

        # No dead noop handler left in the built app.
        _app = bot_module.build_application("telegram")
        for _h in _app.handlers.get(0, []):
            _pat = getattr(_h, "pattern", None)
            assert not (_pat and "noop" in str(_pat)), "dead noop handler still registered"
        check("buttons v1.1.2", True,
              "all keyboards audited (labels ≤48, callbacks ASCII ≤64B), "
              "more:home inline, chart→text edits caption, no noop")
    except Exception as exc:
        check("buttons v1.1.2", False, str(exc)[:200])

    # 10. SPEED GATE (v1.1.3, user KPI 2026-12-07 19:31: replies must
    # stay under 500 ms). Handler-side time only (dispatch + DB +
    # format + chart-cache read, real DB, no network send) — that is
    # the part the bot owns; the egress RTT is reported in check 4.
    # Any core handler over 500 ms FAILS the start, so a slow version
    # can never deploy. Chart pages p2/p5 are timed: they were the
    # slowest pages before the chart cache. Also asserts the
    # concurrency fix: every stateless handler has block=False (the
    # ConversationHandler stays blocking) and an error handler is
    # registered (a failed send must not silently drop an update).
    try:
        import time as _time
        from types import SimpleNamespace as _SN
        from telegram.ext import ConversationHandler as _CH
        from handlers import analytics as _an3
        from handlers import orders as _ord3
        _ctx = _SN(bot_data={})
        _speed: dict[str, int] = {}

        async def _timeit(name: str, coro):
            _t0 = _time.perf_counter()
            await coro
            _speed[name] = round((_time.perf_counter() - _t0) * 1000)

        # Retry on SQLITE_BUSY ("database is locked"): preflight can
        # run while the OLD bot is still alive (manual runs), and its
        # refresh round briefly holds the write lock in
        # rollback-journal mode — that is contention with the running
        # bot, not slowness in this code. At real deploy time systemd
        # stops the old bot before ExecStartPre runs, so there is no
        # contention at all. (After this deploy init_db sets WAL,
        # which lets readers proceed during writes.)
        for _attempt in range(3):
            try:
                await _timeit("analytics_p1", _an3._page_text(1, _ctx))
                await _timeit("analytics_p2_chart", _an3._page_text(2, _ctx))
                await _timeit("analytics_p5_chart", _an3._page_text(5, _ctx))
                await _timeit("orders_page", _ord3._orders_page_text(0))
                await _timeit("orders_filter_ship", _ord3._orders_page_text(0, "ship"))
                break
            except Exception as _busy:
                if "locked" in str(_busy) and _attempt < 2:
                    await asyncio.sleep(2)
                    continue
                raise
        for _n, _ms in _speed.items():
            assert _ms < 500, f"{_n} took {_ms} ms (>500ms KPI)"
        _app10 = bot_module.build_application("telegram")
        for _h in _app10.handlers.get(0, []):
            if isinstance(_h, _CH):
                assert _h.block is not False, "ConversationHandler must stay blocking"
            else:
                assert getattr(_h, "block", None) is False, \
                    f"{type(_h).__name__} is still blocking (v1.1.3)"
        assert len(_app10.error_handlers) >= 1, "no error handler registered"
        check("speed gate 500ms", True,
              f"handler-side timings {_speed} ms — all < 500ms; "
              "stateless handlers non-blocking; error handler set")
    except Exception as exc:
        check("speed gate 500ms", False, str(exc)[:200])

    # 11. CHART LANGUAGE (v1.1.5): Jalali-English dates + SF Pro Text.
    try:
        import warnings as _warnings
        from charts import _assert_english, chart_font_file, forecast_chart, sales_chart
        from utils import fmt_chart_date as _fcd
        assert _fcd("2026-12-07") == "16 Azar", f"chart date not Jalali-English: {_fcd('2026-12-07')}"
        assert _fcd("2026-11-23") == "2 Azar", "chart date not Jalali-English"
        assert _fcd("2026-03-21") == "1 Farvardin", "chart date not Jalali-English"
        for _greg in ("Dec", "Nov", "Mar", "Jan", "Feb"):
            assert _greg not in _fcd("2026-12-07"), "Gregorian month leaked into chart date"
        for _bad in ("۱۰ آذر", "فروش روزانه", "پیش‌بینی", "مبلغ (ریال)"):
            try:
                _assert_english(_bad)
                raise AssertionError(f"chart guard accepted Persian: {_bad!r}")
            except ValueError:
                pass
        _font_file = chart_font_file()
        assert "SF-Pro-Text" in _font_file, f"chart font is not SF Pro Text: {_font_file}"
        with _warnings.catch_warnings():
            _warnings.simplefilter("error")  # missing-glyph warning = FAIL
            _png_s = sales_chart(["24 Aban", "25 Aban", "16 Azar"], [3.0, 5.0, 4.0],
                                 "Daily Sales — Last 14 Days")
            _png_f = forecast_chart([1.0, 2.0, 3.0], [3.0, 3.5, 4.0],
                                    "Sales Forecast — Next 30 Days")
        assert len(_png_s) > 1000 and len(_png_f) > 1000, "chart PNG too small"
        # The analytics chart pages (p2/p5) must still render through
        # the cache path with the Jalali-English strings.
        _t2, _c2 = await _an._page_text(2, SimpleNamespace(bot_data={}))
        _t5, _c5 = await _an._page_text(5, SimpleNamespace(bot_data={}))
        assert _c2 and len(_c2) > 1000 and _c5 and len(_c5) > 1000, "analytics chart pages missing"
        check("chart dates Jalali-English (SF Pro Text)", True,
              "16 Azar ticks, SF Pro Text, no glyph warnings, Persian guard rejects, p2/p5 render")
    except Exception as exc:
        check("chart dates Jalali-English (SF Pro Text)", False, str(exc)[:200])

    # 12. ORDERS FILTER (v1.2.0): status filters from one aggregate,
    # ship view sorted by deadline, richer detail (weekday + remaining),
    # filter-preserving Back. Runs against the LIVE DB (read-only).
    # NOTE for the v1.1.5 rebase: v1.1.5 rewrites check 11 (chart
    # language/font); this check stays the last one and must be kept.
    try:
        from db import orders_summary as _osum
        from handlers import orders as _ord12
        from utils import fmt_time_remaining as _ftr
        _sum = await _osum(settings.database_path, "digikala")
        _g = _sum["groups"]
        # v1.4.2: groups count ITEMS (panel semantics), group_orders
        # count orders; both must sum consistently.
        assert _g["all"] == _sum["total_items"] and _g["all"] >= _sum["total"]
        assert _g["ship"] + _g["proc"] + _g["cancel"] + _g["return"] == _g["all"], \
            f"filter item groups do not sum to total items: {_g}"
        _go = _sum["group_orders"]
        assert _go["all"] == _sum["total"]
        assert _go["ship"] + _go["proc"] + _go["cancel"] + _go["return"] == _go["all"], \
            f"filter order groups do not sum to total orders: {_go}"
        # Ship view: only must-ship statuses, newest first (v1.11.0).
        _t_s, _r_s, _n_s, _p_s, _c_s = await _ord12._orders_page_text(0, "ship")
        assert all(r["status"] in ("awaiting_shipment", "awaited_drop_off", "delayed_drop_off") for r in _r_s), \
            "ship filter leaked a non-ship order"
        _created = [str(r.get("created_at") or "") for r in _r_s]
        assert _created == sorted(_created, reverse=True), \
            "ship view is not newest-first"
        assert "برای ارسال" in _t_s, "ship view missing its breadcrumb/key line"
        # Cancel view: only canceled/rejected.
        _t_c, _r_c, _n_c, _p_c, _c_c = await _ord12._orders_page_text(0, "cancel")
        assert all(r["status"] in ("canceled", "rejected") for r in _r_c), "cancel filter leaked"
        # Bogus filter falls back to «همه».
        _t_b, _r_b, _n_b, _p_b, _c_b = await _ord12._orders_page_text(0, "zzz")
        assert _r_b == (await _ord12._orders_page_text(0, "all"))[1], "bogus filter did not fall back to all"
        # Detail: open order shows weekday registration + deadline +
        # remaining; closed order shows NO deadline lines.
        _open_rows = [r for r in _r_s] or [r for r in (await _ord12._orders_page_text(0, "all"))[1]
                                            if r["status"] in _ord12.OPEN_STATUSES]
        if _open_rows:
            from db import get_order as _go, list_status_history as _lsh
            _o = await _go(settings.database_path, _open_rows[0]["order_id"])
            _tl = await _lsh(settings.database_path, _o["order_id"])
            _dt = _ord12._detail_text(_o, _tl)
            assert "ثبت" in _dt and any(w in _dt for w in ("شنبه", "یکشنبه", "دوشنبه", "سه‌شنبه", "چهارشنبه", "پنجشنبه", "جمعه")), \
                "detail registration missing weekday"
            if _o.get("ship_deadline"):
                assert "مهلت ارسال" in _dt and "زمان باقی‌مانده" in _dt, "open detail missing deadline/remaining"
                assert "مانده" in _dt or "گذشته" in _dt, "remaining text missing"
        _closed = [r for r in _r_c[:1]]
        if _closed:
            from db import get_order as _go2, list_status_history as _lsh2
            _o2 = await _go2(settings.database_path, _closed[0]["order_id"])
            _dt2 = _ord12._detail_text(_o2, await _lsh2(settings.database_path, _o2["order_id"]))
            assert "مهلت ارسال" not in _dt2 and "زمان باقی‌مانده" not in _dt2, \
                "closed order must not show deadline lines"
        # Remaining-time helper sanity (fixed reference time).
        from datetime import datetime as _dtm
        from zoneinfo import ZoneInfo as _ZI
        _ref = _dtm(2026, 12, 7, 20, 34, tzinfo=_ZI("Asia/Tehran"))
        assert _ftr("2026-12-09T00:00:00+03:30", _ref) == "۱ روز و ۳ ساعت مانده", _ftr("2026-12-09T00:00:00+03:30", _ref)
        assert "گذشته" in (_ftr("2026-12-05T00:00:00+03:30", _ref) or ""), "overdue wording missing"
        assert _ftr("not-a-date", _ref) is None, "unparseable deadline must return None"
        # Filter-preserving Back: detail keyboard points at the
        # filtered list, not hard-wired page 0 of «همه».
        _dkb = _ord12._detail_keyboard("ship", 2)
        assert _dkb.inline_keyboard[0][0].callback_data == "orders:f:ship:2", \
            f"detail Back does not preserve filter: {_dkb.inline_keyboard[0][0].callback_data}"
        check("orders filter v1.2.0", True,
              f"item groups sum to total_items={_g['all']} (ship={_g['ship']}, proc={_g['proc']}, "
              f"cancel={_g['cancel']}, return={_g['return']}); ship newest-first; "
              "detail weekday+remaining; closed orders omit deadline; Back preserves filter")
    except Exception as exc:
        check("orders filter v1.2.0", False, str(exc)[:200])

    # 13. RELIABILITY (v1.2.1): the bot must survive VM replacement and
    # a bad deploy must be impossible, not just detectable. Checks: the
    # systemd unit exists in /etc and matches the canonical copy in
    # persistent home (a VM replacement wipes /etc — 5 outages in
    # 2 days, 4 on 2026-12-08 alone); StartLimit* lives in [Unit]
    # (systemd silently ignores it in [Service] — journal-proven);
    # resource bounds are set; the poll-health observability from
    # bot.py is present; deploy.sh exists and is executable; the
    # 5-minute self-healing watchdog cron is registered (its
    # definition file lives under the goal's crons/ dir).
    try:
        import configparser as _cp
        import glob as _glob
        _root = Path(__file__).resolve().parent
        _canon = _root / "sangstonebot.service"
        _installed = Path("/etc/systemd/system/sangstonebot.service")
        assert _canon.exists(), "canonical unit missing from persistent home"
        assert _installed.exists(), "installed unit missing from /etc (VM replacement?)"
        assert _installed.read_bytes() == _canon.read_bytes(), "installed unit differs from canonical copy"
        _cfg = _cp.ConfigParser(strict=False)  # unit repeats Environment= lines
        _cfg.read(_canon)
        assert _cfg.has_option("Unit", "StartLimitIntervalSec"), "StartLimitIntervalSec not in [Unit]"
        assert _cfg.has_option("Unit", "StartLimitBurst"), "StartLimitBurst not in [Unit]"
        assert not _cfg.has_option("Service", "StartLimitIntervalSec"), "StartLimitIntervalSec still in [Service]"
        assert _cfg.get("Service", "MemoryMax", fallback="") == "512M", "MemoryMax not 512M"
        assert _cfg.get("Service", "TimeoutStartSec", fallback="") == "180", "TimeoutStartSec not 180"
        _bot_src = (_root / "bot.py").read_text()
        assert "poll_health.json" in _bot_src and "Watchdog poll age" in _bot_src, \
            "poll-health observability missing from bot.py"
        _deploy = _root / "deploy.sh"
        assert _deploy.exists() and os.access(_deploy, os.X_OK), "deploy.sh missing or not executable"
        _rb_src = (_root / "rollback.sh").read_text()
        assert "reset-failed" in _rb_src and "seq 1 24" in _rb_src, "rollback.sh not fixed (no reset-failed / poll loop)"
        # NOTE: do NOT use Path.home() here — under systemd HOME is
        # /root, not /home/hatch, and the glob would miss the file
        # (this exact bug blocked the first v1.2.1 start). The cron
        # definition lives in persistent home; use the absolute path.
        # (Deriving it from _root fails in a dev copy under work/.)
        # v1.20.0: watchdog is a lightweight 5-min hook (seller
        # approved optimal schedule), no longer an agent cron.
        _hook_files = _glob.glob("/home/hatch/hooks/scripts/sangstone-bot-watchdog.sh")
        assert _hook_files, "5-minute watchdog hook script not found"
        check("reliability v1.2.1", True,
              "unit installed + matches canonical; StartLimit in [Unit]; MemoryMax 512M; "
              "poll-health logging present; deploy.sh + fixed rollback.sh; 5-min watchdog hook registered")
    except Exception as exc:
        check("reliability v1.2.1", False, str(exc)[:200])

    # 14. ORDER IMAGES (v1.2.2): product photo on order detail.
    # The live DB rows only gain image_url once the NEW refresh runs,
    # so this check gates the PIPELINE (URL upsizing, DB round-trip,
    # cache resolver, caption cap, photo/text transitions), not
    # pre-existing cached files — a missing cache must degrade to
    # text detail, never block startup.
    try:
        import tempfile as _tf
        from types import SimpleNamespace as _SN14
        from db import get_order as _go14, init_db as _init14, upsert_order as _up14
        from order_images import (
            cached_image_path as _cip14, display_image_url as _diu14,
            resolve_order_image_path as _roip14)
        from handlers import orders as _ord14
        # (a) URL upsizing: 115px thumb params → 800x800/q85; other
        # URLs untouched; empty stays empty (never reconstructed).
        _thumb = ("https://dkstatics-public.digikala.com/digikala-products/abc.jpg"
                  "?x-oss-process=image/resize,m_lfit,h_115,w_115/quality,q_60")
        assert _diu14(_thumb) == ("https://dkstatics-public.digikala.com/digikala-products/abc.jpg"
                                  "?x-oss-process=image/resize,m_lfit,h_800,w_800/quality,q_85"), _diu14(_thumb)
        assert _diu14("https://example.com/x.jpg") == "https://example.com/x.jpg"
        assert _diu14("") == "" and _diu14(None) == ""
        # (b) DB round-trip: image_url survives upsert/get.
        with _tf.TemporaryDirectory() as _td14:
            _db14 = os.path.join(_td14, "img.db")
            await _init14(_db14)
            await _up14(_db14, {"order_id": "393606467", "product_variant_id": "80529320",
                                "product_title": "دستبند چرمی مدل حدید", "quantity": 1,
                                "unit_price": 1000, "amount": 1000, "status": "awaiting_shipment",
                                "source": "digikala",
                                "image_url": "https://dkstatics-public.digikala.com/x.jpg"})
            _o14 = await _go14(_db14, "393606467")
            assert _o14 and _o14.get("image_url", "").endswith("/x.jpg"), "image_url lost in upsert"
            # (c) Cache resolver: valid JPEG found, missing/invalid → None.
            _dd14 = os.path.join(_td14, "data")
            _jpg = b"\xff\xd8\xff" + b"\x00" * 2000
            _p14 = _cip14(_dd14, "80529320")
            assert _p14 is None, "resolver must miss before download"
            from order_images import image_path_for as _ipf14
            _f14 = _ipf14(_dd14, "80529320")
            _f14.parent.mkdir(parents=True, exist_ok=True)
            _f14.write_bytes(_jpg)
            assert _cip14(_dd14, "80529320") == _f14, "resolver missed a valid cached JPEG"
            assert await _roip14(_db14, _dd14, _o14) == _f14, "order resolver missed the cached file"
            _f14.unlink()
            assert await _roip14(_db14, _dd14, _o14) is None, "resolver must miss after delete"
            # (d) Caption cap: a 30-entry timeline must fit ≤1024 chars.
            _tl14 = [{"old_status": "pending", "new_status": "processed",
                      "changed_at": "2026-12-05T07:11:24+03:30"}] * 30
            _cap14 = _ord14._detail_caption(_o14, _tl14, "آخرین به‌روزرسانی: ۱۷ آذر ۱۴۰۵")
            assert len(_cap14) <= 1024, f"caption over budget: {len(_cap14)}"
            assert "393606467" in _cap14 and "دستبند" in _cap14, "caption lost the order"
            # (e) Photo/text transitions with fakes (photo send on a
            # cache hit, caption edit when already a photo, text
            # fallback on a miss) — no network, no live DB writes.
            from config import settings as _s14
            _orig_dd = _s14.data_dir
            _s14.data_dir = lambda: Path(_dd14)
            try:
                _f14.write_bytes(_jpg)

                class _FakeMsg14:
                    _next_id = 5000
                    def __init__(self, photo=None):
                        _FakeMsg14._next_id += 1
                        self.message_id = _FakeMsg14._next_id
                        self.chat = _SN14(id=1)
                        self.photo = photo
                        self.photos = []
                        self.media_groups = []
                        self.texts = []
                        self.edits = []
                        self.deleted = False
                    def _sent14(self):
                        _FakeMsg14._next_id += 1
                        return _SN14(message_id=_FakeMsg14._next_id,
                                     chat=_SN14(id=1))
                    async def reply_photo(self, photo, caption=None, **kw):
                        self.photos.append(caption or "")
                        return self._sent14()
                    async def reply_media_group(self, media=None, **kw):
                        self.media_groups.append(list(media or []))
                        return [self._sent14() for _ in (media or [])]
                    async def reply_text(self, text, **kw):
                        self.texts.append(text)
                        return self._sent14()
                    async def delete(self):
                        self.deleted = True

                class _FakeQuery14:
                    def __init__(self, msg, data=""):
                        self.message = msg
                        self.data = data
                        self.from_user = _SN14(id=1)
                        self.caption_edits = []
                        self.edits = []
                    async def answer(self, *a, **k):
                        pass
                    async def edit_message_caption(self, caption=None, **kw):
                        self.caption_edits.append(caption or "")
                    async def edit_message_text(self, text, **kw):
                        self.edits.append(text)

                _m14 = _FakeMsg14(photo=None)
                _q14 = _FakeQuery14(_m14)
                await _ord14._edit_order_detail(_q14, _o14, [], "آخرین به‌روزرسانی", "all", 0)
                assert _m14.deleted and len(_m14.photos) == 1 and "393606467" in _m14.photos[0], \
                    "text→photo transition failed"
                _m14b = _FakeMsg14(photo=[object()])
                _q14b = _FakeQuery14(_m14b)
                await _ord14._edit_order_detail(_q14b, _o14, [], "آخرین به‌روزرسانی", "all", 0)
                assert len(_q14b.caption_edits) == 1 and "393606467" in _q14b.caption_edits[0], \
                    "photo→photo caption edit failed"
                _f14.unlink()
                _m14c = _FakeMsg14(photo=None)
                _q14c = _FakeQuery14(_m14c)
                await _ord14._edit_order_detail(_q14c, _o14, [], "آخرین به‌روزرسانی", "all", 0)
                assert len(_q14c.edits) == 1 and "393606467" in _q14c.edits[0], \
                    "cache-miss text fallback failed"
                # (f) v1.4.3 all item photos: a 2-item order with both
                # photos cached sends ONE album of 2 (caption on the
                # first) + keyboard follow-up text; one photo missing
                # → single photo with the preparing note.
                _f14.write_bytes(_jpg)
                _f14b = _ipf14(_dd14, "80529321")
                _f14b.write_bytes(_jpg)
                _items14 = [
                    {"product_variant_id": "80529320", "product_title": "دستبند چرمی",
                     "quantity": 1, "amount": 1000},
                    {"product_variant_id": "80529321", "product_title": "مهره فلوریت",
                     "quantity": 2, "amount": 2000},
                ]
                _kb14 = _ord14._detail_keyboard("all", 0, "393606467", _items14)
                _deleted14 = []
                class _FakeBot14:
                    async def delete_message(self, chat_id=None, message_id=None):
                        _deleted14.append(message_id)
                        return True
                _ctx14 = _SN14(bot_data={}, args=[], user_data={},
                               bot=_FakeBot14())
                _m14d = _FakeMsg14(photo=None)
                assert await _ord14._send_detail_photos(
                    _m14d, _o14, [], "آخرین به‌روزرسانی", _items14, _kb14,
                    _ctx14)
                assert len(_m14d.media_groups) == 1 and \
                    len(_m14d.media_groups[0]) == 2, \
                    f"album must carry every item photo: {_m14d.media_groups}"
                assert "393606467" in (_m14d.media_groups[0][0].caption or "")
                assert _m14d.texts and "آلبوم" in _m14d.texts[-1], _m14d.texts
                # (g) Back in ONE tap (v1.5.1): album detail deletes
                # the tracked album and the buttons message becomes
                # the list; single-photo detail deletes the photo and
                # sends the list (edit_message_text on a photo is
                # rejected — the tap used to look dead).
                _state14 = _ctx14.user_data.get("order_detail_album") or {}
                assert len(_state14.get("message_ids") or []) == 2, _state14
                _buttons14 = _FakeMsg14(photo=None)
                _buttons14.message_id = _state14["buttons_message_id"]
                _q14d = _FakeQuery14(_buttons14, data="orders:f:all:0")
                _u14 = _SN14(callback_query=_q14d,
                             effective_user=_SN14(id=1),
                             effective_chat=_SN14(id=1))
                await _ord14.orders_callback(_u14, _ctx14)
                assert _deleted14 == _state14["message_ids"], \
                    (_deleted14, _state14)
                assert _q14d.edits and "سفارش‌ها" in _q14d.edits[0], _q14d.edits
                _photo14 = _FakeMsg14(photo=[object()])
                _q14e = _FakeQuery14(_photo14, data="orders:f:all:0")
                _u14b = _SN14(callback_query=_q14e,
                              effective_user=_SN14(id=1),
                              effective_chat=_SN14(id=1))
                await _ord14.orders_callback(_u14b, _ctx14)
                assert _photo14.deleted and _photo14.texts \
                    and "سفارش‌ها" in _photo14.texts[-1], \
                    (_photo14.deleted, _photo14.texts)
                assert not _q14e.edits, _q14e.edits
                # (h) Per-item Digikala links (v1.5.1): known DKP →
                # product link on the item line; unknown → none;
                # caption stays under 900 chars.
                _link_items14 = [
                    {"product_title": "دستبند چرمی", "quantity": 1,
                     "amount": 1000, "dkp": "23519843"},
                    {"product_title": "مهره فلوریت", "quantity": 2,
                     "amount": 2000, "dkp": None},
                ]
                _cap14l = _ord14._detail_caption(
                    _o14, [], "آخرین به‌روزرسانی", _link_items14)
                assert len(_cap14l) < 900, len(_cap14l)
                assert "https://www.digikala.com/product/dkp-23519843/" in _cap14l
                assert _cap14l.count("digikala.com/product/dkp-") == 1, _cap14l
                # (i) Item pagination (v1.5.2): 23 items → 5 pages of
                # 5/5/5/5/3, caption range + links per page, nav ends.
                _big14 = [{"product_title": f"قلم {i + 1}", "quantity": 1,
                           "amount": 1000, "dkp": str(23600000 + i)}
                          for i in range(23)]
                _sizes14 = []
                for _pg14 in range(5):
                    _slice14, _cp14, _pages14, _start14 = \
                        _ord14._item_pagination(_big14, _pg14)
                    assert _pages14 == 5 and _cp14 == _pg14
                    _sizes14.append(len(_slice14))
                    _cap14p = _ord14._detail_caption(
                        _o14, [], "آخرین به‌روزرسانی", _slice14,
                        items_total=23, item_page=_cp14,
                        item_pages=_pages14, item_start=_start14)
                    assert len(_cap14p) < 900 and "قلم دیگر" not in _cap14p
                    for _it14 in _slice14:
                        assert f"dkp-{_it14['dkp']}/" in _cap14p, _cap14p
                assert _sizes14 == [5, 5, 5, 5, 3], _sizes14
                _slice14, _cp14, _pages14, _start14 = \
                    _ord14._item_pagination(_big14, 99)
                assert _cp14 == 4 and _start14 == 20, (_cp14, _start14)
                _kb14p = _ord14._detail_keyboard(
                    "all", 0, "999000777", _slice14, item_page=4,
                    item_pages=5, item_start=20)
                _cbs14 = [b.callback_data for r in _kb14p.inline_keyboard for b in r]
                assert "orders:items:999000777:3" in _cbs14, _cbs14
                assert "orders:items:999000777:5" not in _cbs14, _cbs14
                assert [c for c in _cbs14 if c.startswith("orders:basalam:")] == \
                    [f"orders:basalam:999000777:{i}" for i in range(20, 23)], _cbs14
                _f14b.unlink()
                _m14e = _FakeMsg14(photo=None)
                assert await _ord14._send_detail_photos(
                    _m14e, _o14, [], "آخرین به‌روزرسانی", _items14, _kb14)
                assert len(_m14e.photos) == 1 and not _m14e.media_groups
                assert "در حال آماده‌سازی" in _m14e.photos[0], _m14e.photos[0]
            finally:
                _s14.data_dir = _orig_dd
        check("order images v1.2.2 + all item photos v1.4.3 + back/links v1.5.1 + item pagination v1.5.2", True,
              "dkstatics URL upsized 115→800px; image_url survives upsert; cache resolver "
              "hit/miss; caption ≤1024 with long timeline; text→photo, photo→photo, "
              "miss→text transitions; multi-item album of every item photo + keyboard "
              "follow-up; missing-photo note; per-item Digikala links "
              "(unknown DKP omitted, caption <900); one-tap Back from album "
              "(album deleted → list) and single photo (photo deleted → list); "
              "23 items paginate 5/page with range+links, nav ends, clamp")
    except Exception as exc:
        check("order images v1.2.2", False, str(exc)[:200])

    # 15. LOGIN-CODE FORWARDING (v1.2.3): a bot user taps the
    # login-code request → pending request (metadata only) + other
    # admins notified; an admin confirms the destination, types the code,
    # and the bot delivers it ONCE to the recorded requester. The
    # code itself is never stored, logged or echoed: this check drives
    # the whole flow with a FAKE code and a fake notifier, then sweeps
    # the test DB + temp dir for the fake code string (must be absent
    # everywhere). The fallback goes ONLY to FALLBACK_RECIPIENTS —
    # the two owner chats (Telegram __import__('admins').ADMIN_CHATS[0][1], Bale __import__('admins').ADMIN_CHATS[1][1]) PLUS
    # Heydar on Bale (__import__('admins').ADMIN_CHATS[2][1], v1.2.5) — never the whole users
    # table, never strangers. Heydar has no Telegram chat (he never
    # /start-ed the Telegram bot), so no Telegram copy to him exists
    # or is claimed. Rebased onto v1.2.2: v1.2.2's check 14 (order
    # images) runs just above; both must be kept. v1.2.7: the
    # code-arrival alert (login_code_watcher.send_arrival_alert /
    # check_and_alert) goes to the SAME three recipients — sub-test
    # (k) below — because the watcher path was dead code until then
    # and the handler now broadcasts the alert after its inline
    # Gmail check.
    try:
        import aiosqlite as _aiosqlite14
        import sqlite3 as _sq3
        import tempfile as _tf
        from telegram.ext import ConversationHandler as _CH14
        from db import (
            add_login_code_request as _add_req,
            claim_login_code_request as _claim_req,
            get_login_code_request as _get_req14,
            get_pending_login_code_request as _pend_req,
            init_db as _init_db14,
        )
        from handlers import logincode as _lc14

        class _FakeN14:
            """Fake notifier: records what it WOULD send, in memory
            only; discarded at the end of the check."""
            def __init__(self):
                self.tg = []   # (chat_id, text)
                self.bale = []
            async def send_telegram(self, chat_id, text, reply_markup=None):
                self.tg.append((chat_id, text))
                return True
            async def send_bale(self, chat_id, text, reply_markup=None):
                self.bale.append((chat_id, text))
                return True
            async def notify_all(self, tg, bale, text, reply_markup=None):
                if tg:
                    self.tg.append((tg, text))
                if bale:
                    self.bale.append((bale, text))
                return {"telegram": bool(tg), "bale": bool(bale)}

        class _FakeMsg14:
            def __init__(self, text=""):
                self.text = text
                self.texts = []
                self.edits = []
                self.deleted = False
                self.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            async def reply_text(self, text, **kwargs):
                self.texts.append(text)
                return None
            async def edit_text(self, text, **kwargs):
                self.edits.append(text)
                return None
            async def delete(self):
                self.deleted = True
                return None

        class _FakeQuery14:
            def __init__(self, data, msg):
                self.data = data
                self.message = msg
                self.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            async def answer(self, *a, **k):
                return None
            async def edit_message_text(self, text, **kwargs):
                self.message.edits.append(text)
                return None

        FAKE_CODE = "123456"  # FAKE — test constant only, never a real code
        # v1.4.1: one hardcoded admin allowlist (admins.py) — owner
        # Telegram/Bale + Heydar Bale (co-manager); the fallback set
        # is the same three chats, never read from the users table.
        from admins import ADMIN_CHATS as _ADMIN14
        assert _ADMIN14 == (
            ("telegram", __import__('admins').ADMIN_CHATS[0][1]), ("bale", __import__('admins').ADMIN_CHATS[1][1]), ("bale", __import__('admins').ADMIN_CHATS[2][1])), \
            "admin allowlist is not exactly owner chats + Heydar Bale"
        assert _lc14.FALLBACK_RECIPIENTS == _ADMIN14, \
            "fallback recipient set is not the admin allowlist"
        assert _lc14._normalize_code("۱۲۳۴۵۶") == FAKE_CODE, "Persian digits not normalised"
        assert _lc14._valid_code(FAKE_CODE) and not _lc14._valid_code("12a") \
            and not _lc14._valid_code("123") and not _lc14._valid_code("123456789"), \
            "code validation window wrong"
        # No code column may ever exist in the request table.
        _schema_src = HERE.joinpath("db.py").read_text()
        _lc_table = _schema_src.split("login_code_requests")[1].split(");")[0]
        assert "code" not in _lc_table.lower(), "login_code_requests has a code column"

        async def _drive_flow(db_path, fake_notifier, requester, code_text):
            """Drive send → confirm → type-code for one scenario.
            Returns (notifier, ctx, owner_msg)."""
            ctx = SimpleNamespace(bot_data={"notifier": fake_notifier}, user_data={},
                                  application=SimpleNamespace(bot_data={"platform": "telegram"}))
            msg = _FakeMsg14()
            msg.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            q = _FakeQuery14("logincode:send", msg)
            upd = SimpleNamespace(callback_query=q, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                  effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            state = await _lc14.send_code_start(upd, ctx)
            assert state == _lc14.CONFIRM, f"send_code_start did not enter CONFIRM: {state}"
            q2 = _FakeQuery14("logincode:confirm", msg)
            upd2 = SimpleNamespace(callback_query=q2, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                   effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            state = await _lc14.send_code_confirm(upd2, ctx)
            assert state == _lc14.ASK_CODE, f"confirm did not enter ASK_CODE: {state}"
            m2 = _FakeMsg14(code_text)
            m2.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
            upd3 = SimpleNamespace(message=m2, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                   effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
            state = await _lc14.code_received(upd3, ctx)
            assert state == _CH14.END, f"code_received did not end: {state}"
            return fake_notifier, ctx, m2

        def _sweep(db_path, tmpdir, needle):
            """The fake code must appear NOWHERE persistent: no DB
            table/column (incl. notifications_log, WAL) and no file."""
            con = _sq3.connect(db_path)
            tables = [r[0] for r in con.execute(
                "SELECT name FROM sqlite_master WHERE type='table'")]
            for t in tables:
                cols = [c[1] for c in con.execute(f"PRAGMA table_info({t})")]
                for row in con.execute(f"SELECT * FROM {t}"):
                    for v in row:
                        assert needle not in str(v), f"fake code leaked into {t}: {v!r}"
            con.close()
            for _p in Path(tmpdir).rglob("*"):
                if _p.is_file() and _p.suffix in (".db", ".json", ".log", ".txt", ".md"):
                    assert needle not in _p.read_text(errors="ignore"), \
                        f"fake code leaked into file {_p}"

        with _tf.TemporaryDirectory() as _td14:
            _db14 = os.path.join(_td14, "lc.db")
            await _init_db14(_db14)
            _old_db_path = settings.database_path
            settings.database_path = _db14
            try:
                # (a) Registration + atomic claim.
                _rid = await _add_req(_db14, "bale", 111, 111, "تست", ttl_seconds=600)
                _req = await _pend_req(_db14)
                assert _req and _req["id"] == _rid and _req["expires_at"] > int(__import__("time").time())
                assert await _claim_req(_db14, _rid) is True, "first claim must win"
                assert await _claim_req(_db14, _rid) is False, "second claim must lose"
                # (b) Happy path, specific requester.
                _rid2 = await _add_req(_db14, "bale", 111, 111, "تست", ttl_seconds=600)
                _fn = _FakeN14()
                _fn2, _ctx2, _m2 = await _drive_flow(_db14, _fn, None, FAKE_CODE)
                assert len(_fn.bale) == 1 and _fn.bale[0][0] == 111, f"code not sent to requester: {_fn.bale}"
                assert FAKE_CODE in _fn.bale[0][1], "delivery text missing the code"
                assert not _fn.tg, "specific delivery must not go to Telegram too"
                _after = await _pend_req(_db14)
                assert _after is None, "delivered request must not stay pending"
                _row2 = await _get_req14(_db14, _rid2)
                assert _row2["status"] == "delivered", f"request not delivered: {_row2['status']}"
                assert _m2.deleted, "typed code message was not deleted"
                assert any("✅ کد ارسال شد" in t for t in _m2.texts), "no delivery confirmation"
                assert not any(FAKE_CODE in t for t in _m2.texts), "confirmation echoed the code"
                _sweep(_db14, _td14, FAKE_CODE)
                # (c) Second use of the same request is refused.
                _ctx3 = SimpleNamespace(bot_data={"notifier": _fn}, user_data={},
                                        application=SimpleNamespace(bot_data={"platform": "telegram"}))
                _ctx3.user_data.update({"logincode_mode": "specific", "logincode_req_id": _rid2,
                                        "logincode_prompted_at": __import__("time").monotonic(),
                                        "logincode_attempts": 0})
                _m3 = _FakeMsg14(FAKE_CODE)
                _m3.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
                _upd3 = SimpleNamespace(message=_m3, effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                        effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
                await _lc14.code_received(_upd3, _ctx3)
                assert len(_fn.bale) == 1, "second use re-sent the code"
                # (d) Fallback: no pending request → owner chats +
                # Heydar on Bale only (v1.2.5); no Telegram copy to
                # Heydar — he has no Telegram chat.
                _fn4 = _FakeN14()
                await _drive_flow(_db14, _fn4, None, "654321")
                assert [c for c, _ in _fn4.tg] == [__import__('admins').ADMIN_CHATS[0][1]], f"fallback Telegram wrong: {_fn4.tg}"
                assert {c for c, _ in _fn4.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
                    f"fallback Bale wrong: {_fn4.bale}"
                assert len(_fn4.bale) == 2, f"fallback Bale must be exactly 2 sends: {_fn4.bale}"
                assert "654321" in _fn4.tg[0][1] and all("654321" in t for _, t in _fn4.bale)
                _sweep(_db14, _td14, "654321")
                # (h) Users-table independence (v1.2.5): the fallback
                # ignores the users table entirely — a stranger row and
                # a fake "Heydar on Telegram" row change nothing.
                _con_h = _sq3.connect(_db14)
                _con_h.execute("INSERT INTO users (user_id, platform, username, first_name)"
                               " VALUES (999999, 'telegram', 'stranger', 'غریبه')")
                _con_h.execute("INSERT INTO users (user_id, platform, username, first_name)"
                               " VALUES (555555, 'telegram', 'mjavadmasoumi', 'حیدر')")
                _con_h.commit()
                _con_h.close()
                _fn_h = _FakeN14()
                await _drive_flow(_db14, _fn_h, None, "112233")
                assert [c for c, _ in _fn_h.tg] == [__import__('admins').ADMIN_CHATS[0][1]], \
                    f"stranger rows changed fallback Telegram: {_fn_h.tg}"
                assert {c for c, _ in _fn_h.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
                    f"stranger rows changed fallback Bale: {_fn_h.bale}"
                _sweep(_db14, _td14, "112233")
                # (i) Confirm text (v1.2.5): names all three fallback
                # destinations incl. Heydar, and says plainly that no
                # Telegram copy to him exists — never claims one.
                _msg_i = _FakeMsg14()
                _msg_i.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1])
                _q_i = _FakeQuery14("logincode:send", _msg_i)
                _upd_i = SimpleNamespace(callback_query=_q_i,
                                         effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]),
                                         effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[0][1]))
                _ctx_i = SimpleNamespace(bot_data={"notifier": _FakeN14()}, user_data={},
                                         application=SimpleNamespace(bot_data={"platform": "telegram"}))
                _st_i = await _lc14.send_code_start(_upd_i, _ctx_i)
                assert _st_i == _lc14.CONFIRM, f"confirm screen did not open: {_st_i}"
                _text_i = " ".join(_msg_i.edits)
                assert "حیدر" in _text_i and "بله حیدر" in _text_i, \
                    f"confirm text does not name Heydar: {_text_i!r}"
                assert "تلگرام مدیر" in _text_i and "بله مدیر" in _text_i, \
                    f"confirm text does not list owner chats: {_text_i!r}"
                assert "در تلگرام فرستاده نمی‌شود" in _text_i, \
                    f"confirm text hides the Telegram limitation: {_text_i!r}"
                assert "تلگرام حیدر" not in _text_i, \
                    "confirm text claims a Telegram copy to Heydar"
                # (e) Expired request cannot be claimed; admin-self resolves to fallback.
                _rid5 = await _add_req(_db14, "telegram", 222, 222, "منقضی", ttl_seconds=600)
                async with _aiosqlite14.connect(_db14) as _c:
                    await _c.execute("UPDATE login_code_requests SET expires_at=? WHERE id=?",
                                     (int(__import__("time").time()) - 1, _rid5))
                    await _c.commit()
                assert await _claim_req(_db14, _rid5) is False, "expired request was claimable"
                _rid6 = await _add_req(_db14, "bale", __import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[1][1], "خودم", ttl_seconds=600)
                _mode6, _req6, _reason6 = await _lc14._resolve_destination(_db14)
                assert _mode6 == "fallback" and _reason6 == "admin-self", \
                    f"admin-self did not resolve to fallback: {_mode6}/{_reason6}"
                # (f) A stranger is refused at the send entry.
                _msg6 = _FakeMsg14()
                _msg6.chat = SimpleNamespace(id=999)
                _q6 = _FakeQuery14("logincode:send", _msg6)
                _q6.from_user = SimpleNamespace(id=999)
                _upd6 = SimpleNamespace(callback_query=_q6, effective_user=SimpleNamespace(id=999),
                                       effective_chat=SimpleNamespace(id=999))
                _ctx6 = SimpleNamespace(bot_data={"notifier": _FakeN14()}, user_data={},
                                        application=SimpleNamespace(bot_data={"platform": "telegram"}))
                _st6 = await _lc14.send_code_start(_upd6, _ctx6)
                assert _st6 == _CH14.END and any("فقط برای مدیر" in t for t in _msg6.edits), \
                    "stranger was not refused at send entry"
                # (g) ConversationHandler wiring: entry + states + cancel fallback.
                _conv = _lc14.logincode_conversation()
                assert isinstance(_conv, _CH14), "logincode_conversation is not a ConversationHandler"
                _entry_pats = [str(getattr(e, "pattern", "")) for e in _conv.entry_points]
                assert any("logincode:send" in p for p in _entry_pats), "send entry missing"
                assert set(_conv.states) == {0, 1}, f"conversation states wrong: {set(_conv.states)}"
                # (j) Heydar is co-manager (v1.4.1): is_admin is True
                # for his Bale chat (False on Telegram — he has no
                # Telegram chat), and he drives the whole manual
                # send flow himself (admin-self pending → fallback
                # to all three admin chats).
                assert _lc14.is_admin("bale", __import__('admins').ADMIN_CHATS[2][1], __import__('admins').ADMIN_CHATS[2][1]) is True, \
                    "Heydar must be an admin on Bale"
                assert _lc14.is_admin("telegram", __import__('admins').ADMIN_CHATS[2][1], __import__('admins').ADMIN_CHATS[2][1]) is False, \
                    "Heydar must not be an admin on Telegram"
                assert _lc14.is_admin("telegram", 999999, 999999) is False, \
                    "stranger must not be an admin"
                _fn_j = _FakeN14()
                _msg_j = _FakeMsg14()
                _msg_j.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
                _q_j = _FakeQuery14("logincode:send", _msg_j)
                _q_j.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
                _upd_j = SimpleNamespace(callback_query=_q_j,
                                         effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                                         effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]))
                _ctx_j = SimpleNamespace(bot_data={"notifier": _fn_j}, user_data={},
                                         application=SimpleNamespace(bot_data={"platform": "bale"}))
                _st_j = await _lc14.send_code_start(_upd_j, _ctx_j)
                assert _st_j == _lc14.CONFIRM, \
                    f"Heydar was refused at send entry: {_st_j}"
                _q_j2 = _FakeQuery14("logincode:confirm", _msg_j)
                _q_j2.from_user = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
                _upd_j2 = SimpleNamespace(callback_query=_q_j2,
                                          effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                                          effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]))
                _st_j2 = await _lc14.send_code_confirm(_upd_j2, _ctx_j)
                assert _st_j2 == _lc14.ASK_CODE, f"Heydar confirm failed: {_st_j2}"
                _m_j3 = _FakeMsg14("445566")  # FAKE code
                _m_j3.chat = SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1])
                _upd_j3 = SimpleNamespace(message=_m_j3,
                                          effective_user=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]),
                                          effective_chat=SimpleNamespace(id=__import__('admins').ADMIN_CHATS[2][1]))
                _st_j3 = await _lc14.code_received(_upd_j3, _ctx_j)
                assert _st_j3 == _CH14.END, f"Heydar code entry failed: {_st_j3}"
                assert [c for c, _ in _fn_j.tg] == [__import__('admins').ADMIN_CHATS[0][1]], _fn_j.tg
                assert {c for c, _ in _fn_j.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, _fn_j.bale
                assert _m_j3.deleted, "Heydar typed code message not deleted"
                _sweep(_db14, _td14, "445566")
                # (k) Arrival alert recipients (v1.2.7): the
                # code-arrival alert goes to ALL recipients — the same
                # hardcoded FALLBACK_RECIPIENTS as the fallback, never
                # the users table. The watcher path was dead code
                # until v1.2.7 (nothing called check_and_alert); the
                # handler now broadcasts via send_arrival_alert.
                import login_code_watcher as _lcw14
                from handlers.format import fmt_jalali_dt as _fmt_j14
                _old_state14 = _lcw14.STATE_FILE
                _lcw14.STATE_FILE = Path(_td14) / "seen-k.json"
                _lcw14._save_seen({"msg-k-seen"})
                _lcw14._search_code_emails = lambda since_days=2: [
                    {"id": "msg-k-new", "date": "2026-12-07T16:00:00+03:30",
                     "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
                     "from": "Digikala Info <info@digikala.com>"},
                    {"id": "msg-k-seen", "date": "2026-11-16T11:29:25+03:30",
                     "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
                     "from": "Digikala Info <info@digikala.com>"},
                ]
                try:
                    _fn_k = _FakeN14()
                    _new_k = await _lcw14.check_and_alert(_fn_k, dry_run=False)
                    assert len(_new_k) == 1 and _new_k[0]["id"] == "msg-k-new", \
                        f"arrival alert found wrong emails: {_new_k}"
                    assert [c for c, _ in _fn_k.tg] == [__import__('admins').ADMIN_CHATS[0][1]], \
                        f"arrival alert Telegram wrong: {_fn_k.tg}"
                    assert {c for c, _ in _fn_k.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
                        f"arrival alert Bale wrong: {_fn_k.bale}"
                    assert len(_fn_k.bale) == 2, \
                        f"arrival alert Bale must be exactly 2 sends: {_fn_k.bale}"
                    _exp_k = (
                        "🔐 <b>کد ورود دیجی‌کالا رسید</b>\n"
                        "فرستنده: info@digikala.com\n"
                        f"زمان: {_fmt_j14('2026-12-07T16:00:00+03:30')}\n\n"
                        "کد در ایمیل است؛ لطفاً جیمیل را باز کن و کد را از آنجا بردار.\n"
                        "(ربات به متن کد دسترسی ندارد — جیمیل کد را نشان نمی‌دهد.)"
                    )
                    for _c, _t in _fn_k.tg + _fn_k.bale:
                        assert _t == _exp_k, f"arrival alert text wrong: {_t!r}"
                    assert "Digikala Info <" not in _exp_k, "raw sender leaked angle brackets"
                    # Stranger rows (inserted in (h) above) change
                    # nothing: the watcher never reads the users table.
                    _lcw14._search_code_emails = lambda since_days=2: [
                        {"id": "msg-k-new2", "date": "2026-12-07T16:05:00+03:30",
                         "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
                         "from": "Digikala Info <info@digikala.com>"},
                    ]
                    _fn_k2 = _FakeN14()
                    _new_k2 = await _lcw14.check_and_alert(_fn_k2, dry_run=False)
                    assert len(_new_k2) == 1, f"second alert run found wrong emails: {_new_k2}"
                    assert [c for c, _ in _fn_k2.tg] == [__import__('admins').ADMIN_CHATS[0][1]], \
                        f"stranger rows changed alert Telegram: {_fn_k2.tg}"
                    assert {c for c, _ in _fn_k2.bale} == {__import__('admins').ADMIN_CHATS[1][1], __import__('admins').ADMIN_CHATS[2][1]}, \
                        f"stranger rows changed alert Bale: {_fn_k2.bale}"
                    assert not any(c in (999999, 555555)
                                   for c, _ in _fn_k2.tg + _fn_k2.bale), \
                        "stranger/fake-Heydar-Telegram got the arrival alert"
                    # Dry-run sends nothing; dedup sends nothing twice.
                    _lcw14._search_code_emails = lambda since_days=2: [
                        {"id": "msg-k-dry", "date": "2026-12-07T16:10:00+03:30",
                         "subject": "مرکز فروشندگان دیجی‌کالا - اعتبارسنجی",
                         "from": "Digikala Info <info@digikala.com>"},
                    ]
                    _fn_k3 = _FakeN14()
                    _new_k3 = await _lcw14.check_and_alert(_fn_k3, dry_run=True)
                    assert len(_new_k3) == 1 and not _fn_k3.tg and not _fn_k3.bale, \
                        "dry run sent the arrival alert"
                    assert "msg-k-dry" not in _lcw14._load_seen(), "dry run marked seen"
                    _new_k4 = await _lcw14.check_and_alert(_FakeN14(), dry_run=False)
                    assert len(_new_k4) == 1, f"dry-run email not alerted live: {_new_k4}"
                    _new_k5 = await _lcw14.check_and_alert(_FakeN14(), dry_run=False)
                    assert _new_k5 == [], "arrival alert sent twice (dedup broken)"
                    # Constant identity: the watcher must use the same
                    # hardcoded set as the fallback — one place to
                    # change, never the users table.
                    _lcw_src = HERE.joinpath("login_code_watcher.py").read_text()
                    assert "ADMIN_CHATS" in _lcw_src, \
                        "watcher does not reuse the admin allowlist"
                    assert "list_users" not in _lcw_src, \
                        "watcher still reads the users table"
                finally:
                    _lcw14.STATE_FILE = _old_state14
            finally:
                settings.database_path = _old_db_path
        check("logincode forward v1.4.1", True,
              "specific requester + atomic claim + single use; fallback = 3 admin chats; "
              "fallback ignores users table; confirm text names Heydar + Telegram limit; "
              "Heydar co-manager drives send flow; expired/stranger rejected; admin-self → fallback; "
              "arrival alert = same 3 admin chats, users-table-independent; "
              "fake code nowhere persistent")
    except Exception as exc:
        check("logincode forward v1.4.1", False, str(exc)[:200])


    # 16. PRICE UNITS (price-unit patch): Digikala amounts are Rial.
    # The bot used to label them تومان (10x overstatement). Regression guard:
    # fmt_rial must emit ریال, parse_price must accept ریال (and the legacy
    # تومان alias at face value), and no live code file may carry a تومان
    # label (the documented legacy strip in utils.py parse_price is not
    # a label and is excluded by the pattern).
    try:
        from utils import fmt_rial, fmt_toman, parse_price as _pp
        assert fmt_rial(1_000_000) == "۱,۰۰۰,۰۰۰ ریال", f"fmt_rial wrong: {fmt_rial(1_000_000)!r}"
        # v1.3.0: Basalam prices are Toman (its display unit) via the
        # ONE isolated fmt_toman helper; Digikala stays Rial.
        assert fmt_toman(450_000) == "۴۵۰,۰۰۰ تومان", f"fmt_toman wrong: {fmt_toman(450_000)!r}"
        assert "تومان" not in fmt_rial(1_000_000), "Toman label leaked into fmt_rial"
        assert _pp("۴۵۰٬۰۰۰ ریال") == 450000, "parse_price must accept ریال"
        assert _pp("۴۵۰٬۰۰۰ تومان") == 4_500_000, "parse_price تومان must convert x10 to Rial"
        # A live Toman label looks like `... تومان"` or `... تومان<`
        # (space + word + quote/tag). The documented legacy strip in
        # utils.py (`.replace("تومان", "")`) has no leading space and
        # docstring mentions are followed by a space, so neither matches.
        import pathlib as _pl
        import re as _re
        _label_re = _re.compile(r" تومان[\"'<]")
        # releases/ holds old version snapshots (and work/ holds dev
        # copies) — both legitimately still contain تومان, so they are
        # out of scope: only the LIVE code may not carry a Toman label.
        _scan = [f for f in sorted(_pl.Path(".").rglob("*.py"))
                 if ".venv" not in f.parts and "__pycache__" not in f.parts
                 and "releases" not in f.parts and "work" not in f.parts
                 and f.name not in ("preflight.py", "smoke_test.py")]
        for _f in _scan:
            _hits = [ln.strip() for ln in _f.read_text().splitlines()
                     if _label_re.search(ln)
                     and "fa_num(amount)" not in ln]  # fmt_toman, Basalam only
            assert not _hits, f"Toman label in {_f}: {_hits[0]!r}"
        check("price units Rial", True,
              "fmt_rial emits ریال; parse_price accepts ریال + legacy تومان; "
              "no تومان label in live code (releases/work excluded) outside the legacy strip + Basalam fmt_toman")
    except Exception as exc:
        check("price units Rial", False, str(exc)[:200])


    # 17. LOGIN-CODE AUTO SEND (v1.2.6): the get-code button is one tap
    # away (main keyboard row 2, full width — re-checked here, not
    # only in check 9), the hook script polls ONLY the local DB (no
    # Gmail, no network in the script), and the bot's reply text tells
    # the requester the code comes automatically. The browser read
    # itself cannot be tested in preflight (no browser here) — it is
    # verified by the live end-to-end test after deploy.
    try:
        import pathlib as _pl17
        import subprocess as _sp17
        _hook = _pl17.Path("hooks/sangstone-logincode-watch.sh")
        assert _hook.is_file(), "hook script missing from the release tree"
        _r17 = _sp17.run(["bash", "-n", str(_hook)], capture_output=True, text=True)
        assert _r17.returncode == 0, f"hook script syntax error: {_r17.stderr[:200]}"
        _hook_src = _hook.read_text()
        assert "login_code_requests" in _hook_src, "hook does not watch login_code_requests"
        # The script documents (in comments) that it never touches
        # Gmail — so check for actual access, not the word: no Gmail
        # host, no fetch, no Gmail CLI.
        assert "mail.google" not in _hook_src, "hook script must never touch Gmail"
        assert "curl" not in _hook_src, "hook script must not fetch anything"
        assert "hatch_gws" not in _hook_src, "hook script must not call the Gmail CLI"
        _worker = _pl17.Path("hooks/LOGINCODE_AUTO_WORKER.md")
        assert _worker.is_file(), "hook worker instruction missing"
        _worker_src = _worker.read_text()
        assert "claim_login_code_request" in _worker_src, "worker doc lacks the atomic claim"
        assert "send_bot_message.py" in _worker_src, "worker doc lacks the send path"
        _lc_src17 = _pl17.Path("handlers/logincode.py").read_text()
        assert "به‌صورت خودکار" in _lc_src17, "logincode reply does not mention automatic send"
        check("logincode auto v1.2.6", True,
              "button row 2 one-tap; hook script syntax OK, DB-only (no Gmail/network); "
              "worker doc has claim + send path; bot text promises automatic send")
    except Exception as exc:
        check("logincode auto v1.2.6", False, str(exc)[:200])

    # 18. BASALAM INFO (v1.3.0): button below [Back, Refresh], seed
    # map present, resolver chain, Rial->Toman parsing, caption, and
    # the fresh-cache photo handler path (temp DB, no network).
    try:
        import tempfile as _tf18
        from types import SimpleNamespace as _SN18
        from basalam_live import parse_product_payload as _parse18
        from db import (
            count_basalam_map as _count18, init_db as _init18,
            resolve_basalam_pid as _resolve18,
            upsert_basalam_cache as _upsert_b18,
            upsert_order as _upsert_o18,
            upsert_products_cache as _upsert_p18,
        )
        from handlers import menu as _menu18
        from handlers import orders as _ord18
        assert "اطلاعات در باسلام" in _menu18.GUIDE_TEXT, "guide missing Basalam info"
        _seed18 = HERE / "basalam_map.json"
        assert _seed18.is_file(), "basalam_map.json seed missing"
        _seed_rows18 = len(json.loads(_seed18.read_text(encoding="utf-8")))
        # v1.23.1: init_db materializes canonical matches over the
        # seed, so the expected map size derives from canonical
        # (the source of truth) at check time, never from the seed
        # file alone — a seed-only expectation blocked the start
        # when matches grew 2011 -> 2028 (batch 276) ahead of the
        # seed. Read before AND after init so a matching round
        # landing mid-check cannot false-fail the start.
        def _canon_matches18():
            try:
                import sqlite3 as _sq18
                from canonical_sync import canonical_path as _cp18
                from canonical_sync import readonly_uri as _ro18
                _can18 = _cp18()
                if not _can18.exists():
                    return None
                _con18 = _sq18.connect(_ro18(_can18), uri=True)
                try:
                    return _con18.execute(
                        "SELECT count(*) FROM matches "
                        "WHERE deleted_at IS NULL").fetchone()[0]
                finally:
                    _con18.close()
            except Exception:
                return None
        _canon_before18 = _canon_matches18()
        _dkb18 = _ord18._detail_keyboard("ship", 2, "393606467")
        _rows18 = [[b.text for b in r] for r in _dkb18.inline_keyboard]
        assert _rows18[0] == ["▶ بازگشت", "🔄 تازه‌کردن"], _rows18
        # v1.9.6: per-order PDF row below [Back, Refresh].
        assert _rows18[1] == ["📄 PDF این سفارش"], _rows18
        assert _dkb18.inline_keyboard[1][0].callback_data == "orders:orderpdf:393606467"
        assert _rows18[2] == ["🛍 اطلاعات در باسلام"], _rows18
        assert _rows18[3] == ["🏠 منوی اصلی"], _rows18
        assert _dkb18.inline_keyboard[2][0].callback_data == "orders:basalam:393606467"
        _parsed18 = _parse18({
            "title": "گردنی حرز طلا روس مدل HR01", "price": 4_500_000,
            "primary_price": 5_000_000, "inventory": 7, "is_available": True,
            "photos": [{"large": "https://example.com/x.jpg"}]}, 19269183)
        assert _parsed18["price_toman"] == 450_000
        assert _parsed18["primary_price_toman"] == 500_000
        _cap18 = _ord18._basalam_caption(_parsed18, 19269183)
        assert "۴۵۰,۰۰۰ تومان" in _cap18 and "قیمت بدون تخفیف" in _cap18
        assert len(_cap18) <= 900
        assert_no_html_leak(to_bale_markdown(_cap18))
        with _tf18.TemporaryDirectory() as _td18:
            _db18 = os.path.join(_td18, "basalam.db")
            await _init18(_db18)
            _map_rows18 = await _count18(_db18)
            _canon_after18 = _canon_matches18()
            _expected18 = {n for n in (_canon_before18, _canon_after18)
                           if n is not None}
            if _expected18:
                assert min(_expected18) <= _map_rows18 <= max(_expected18), (
                    f"basalam_map {_map_rows18} != canonical matches "
                    f"{sorted(_expected18)} (seed {_seed_rows18})")
            else:
                assert _map_rows18 == _seed_rows18, _map_rows18
            await _upsert_p18(_db18, [{
                "product_id": "5443121", "dkp": "23519843", "title": "x",
                "price": 1, "stock": 1}])
            assert await _resolve18(_db18, "5443121", "ناموجود | مشکی") == 19269183
            assert await _resolve18(
                _db18, "999999", "گردنی حرز طلا روس مدل HR01 | مشکی") == 19269183
            assert await _resolve18(_db18, "999999", "کالای ناموجود | مشکی") is None
            await _upsert_o18(_db18, {
                "order_id": "393606467", "product_variant_id": "5443121",
                "product_title": "گردنی حرز طلا روس مدل HR01 | مشکی",
                "quantity": 1, "unit_price": 1000, "amount": 1000,
                "status": "awaiting_shipment", "source": "digikala"})
            await _upsert_b18(_db18, _parsed18)
            _img18 = Path(_td18) / "basalam_images"
            _img18.mkdir(parents=True, exist_ok=True)
            (_img18 / "19269183.jpg").write_bytes(b"\xff\xd8\xff" + b"\x00" * 2000)

            class _Msg18:
                def __init__(self):
                    self.texts = []
                    self.photos = []
                    self.photo = None
                async def reply_text(self, text, **kwargs):
                    self.texts.append(text)
                async def reply_photo(self, photo, caption=None, **kwargs):
                    self.photos.append(caption or "")

            class _Query18:
                def __init__(self, msg):
                    self.data = "orders:basalam:393606467"
                    self.message = msg
                    self.from_user = _SN18(id=__import__('admins').ADMIN_CHATS[0][1])
                    self.kwargs = {}
                async def answer(self, *a, **k):
                    return None

            _old_db18 = settings.database_path
            settings.database_path = _db18
            try:
                _msg18 = _Msg18()
                _upd18 = _SN18(callback_query=_Query18(_msg18),
                               effective_user=_SN18(id=__import__('admins').ADMIN_CHATS[0][1]),
                               effective_chat=_SN18(id=__import__('admins').ADMIN_CHATS[0][1]))
                _ctx18 = _SN18(bot_data={}, args=[], user_data={})
                await _ord18.orders_callback(_upd18, _ctx18)
            finally:
                settings.database_path = _old_db18
            assert not _msg18.texts, f"fresh cache must not show loading: {_msg18.texts}"
            assert len(_msg18.photos) == 1 and "۴۵۰,۰۰۰ تومان" in _msg18.photos[0], _msg18.photos
        check("basalam info v1.3.0", True,
              "button below back/refresh; map rows match canonical matches (seed fallback); variant->dkp->pid + "
              "title fallback + unmapped; Rial->Toman + discount caption; "
              "fresh-cache photo handler; guide updated")
    except Exception as exc:
        check("basalam info v1.3.0", False, str(exc)[:200])


    # 19. PRODUCTS + MANUAL MATCHING (v1.4.0, access v1.4.1):
    # catalog by exact Digikala status (ALL products; unmatched is
    # a filter), allowlist (owner + Heydar) link matching
    # end-to-end on a temp DB (mock fetch).
    try:
        import tempfile as _tf19
        from types import SimpleNamespace as _SN19
        from db import (
            apply_manual_matches as _apply19,
            catalog_status_counts as _counts19,
            count_digikala_catalog as _count_cat19,
            get_catalog_product as _get_cat19,
            init_db as _init19,
            list_catalog as _list_cat19,
            seed_basalam_map as _seed_bmap19,
            seed_digikala_catalog as _seed_cat19,
        )
        from handlers import menu as _menu19
        from handlers import products as _prod19
        assert "محصولات" in _menu19.GUIDE_TEXT and "/products" in _menu19.GUIDE_TEXT
        _seed19 = HERE / "digikala_catalog.json"
        assert _seed19.is_file(), "digikala_catalog.json seed missing"
        _seed_list19 = json.loads(_seed19.read_text(encoding="utf-8"))
        # Derived, catalog grows (v1.16.3). A submitted draft is in
        # the seed twice (draft-only row + DKP row, same draft_id);
        # seeding keeps the DKP row only, so expect that many fewer.
        _dkp_drafts19 = {int(r["draft_id"]) for r in _seed_list19
                         if r.get("dkp") and r.get("draft_id")}
        _seed_rows19 = sum(
            1 for r in _seed_list19
            if r.get("dkp") or not r.get("draft_id")
            or int(r["draft_id"]) not in _dkp_drafts19)
        assert _seed_rows19 > 0, _seed_rows19
        assert _prod19.parse_basalam_pid("https://basalam.com/p/18048336") == 18048336
        assert _prod19.parse_basalam_pid(
            "https://basalam.com/javaheri_masih/product/12345") == 12345
        assert _prod19.parse_basalam_pid("۱۸۰۴۸۳۳۶") == 18048336
        assert _prod19.parse_basalam_pid("https://example.com/p/123") is None
        _old_db19 = settings.database_path
        with _tf19.TemporaryDirectory() as _td19:
            _db19 = os.path.join(_td19, "products.db")
            settings.database_path = _db19
            try:
                await _init19(_db19)
                _fa19 = lambda n: f"{n:,}".translate(str.maketrans("0123456789,", "۰۱۲۳۴۵۶۷۸۹٬"))
                _c19 = {c["panel_status"]: c for c in await _counts19(_db19)}
                assert await _count_cat19(_db19) >= _seed_rows19
                assert _c19["approved"]["total"] > 0
                _unmatched19 = sum(c["unmatched"] for c in _c19.values())
                _home19, _home_kb19 = await _prod19._home_view()
                assert _fa19(_unmatched19) in _home19, _home19
                _all19, _ = await _prod19._status_view("approved", 0, "all")
                assert f"{_fa19(_c19['approved']['total'])} کالا" in _all19, _all19
                _un19, _ = await _prod19._status_view("approved", 0, "unmatched")
                assert f"{_fa19(_c19['approved']['unmatched'])} کالا" in _un19 and "⚠️" in _un19, _un19
                _ma19, _ = await _prod19._status_view("approved", 0, "matched")
                assert f"{_fa19(_c19['approved']['total']-_c19['approved']['unmatched'])} کالا" in _ma19 and "🔗" in _ma19, _ma19
                _matched19 = await _list_cat19(_db19, "approved", "matched", 1, 0)
                _md19, _mkb19 = await _prod19._detail_view(
                    _matched19[0], "approved", 0, "matched")
                assert f"https://basalam.com/p/{_matched19[0]['basalam_pid']}" in _md19
                _mcbs19 = [b.callback_data or "" for r in _mkb19.inline_keyboard for b in r]
                assert any(c.startswith("products:link:approved:matched:0:")
                           for c in _mcbs19), _mcbs19

                class _Msg19:
                    def __init__(self):
                        self.texts = []
                        self.edits = []
                        self.photos = []
                        self.photo = None
                        self.text = ""
                        self.last_kwargs = {}
                    async def reply_text(self, text, **kwargs):
                        self.last_kwargs = kwargs
                        self.texts.append(text)
                    async def reply_photo(self, photo, caption=None, **kwargs):
                        self.last_kwargs = kwargs
                        self.photos.append(caption or "")
                    async def edit_message_text(self, text, **kwargs):
                        self.last_kwargs = kwargs
                        self.edits.append(text)
                    async def delete(self):
                        return None

                class _Query19:
                    def __init__(self, data, msg, uid=__import__('admins').ADMIN_CHATS[0][1]):
                        self.data = data
                        self.message = msg
                        self.from_user = _SN19(id=uid)
                        self.last_kwargs = {}
                    async def answer(self, *a, **k):
                        return None
                    async def edit_message_text(self, text, **kwargs):
                        self.last_kwargs = kwargs
                        self.message.edits.append(text)
                    async def edit_message_caption(self, caption=None, **kwargs):
                        self.last_kwargs = kwargs
                        self.message.edits.append(caption or "")

                def _upd19(msg=None, query=None, uid=__import__('admins').ADMIN_CHATS[0][1]):
                    return _SN19(message=msg, callback_query=query,
                                 effective_user=_SN19(id=uid),
                                 effective_chat=_SN19(id=uid))

                _ctx19 = _SN19(bot_data={"platform": "telegram"},
                               args=[], user_data={})
                # Allowlist (v1.4.1): owner Telegram/Bale + Heydar
                # Bale. A stranger is refused; Heydar is allowed
                # on Bale (not Telegram).
                from admins import ADMIN_CHATS as _ADMIN19
                assert _prod19.PRODUCTS_ALLOWED_CHATS == set(_ADMIN19), \
                    _prod19.PRODUCTS_ALLOWED_CHATS
                _m19 = _Msg19()
                await _prod19.products_command(_upd19(msg=_m19, uid=999999), _ctx19)
                assert _m19.texts and "برای شما فعال نیست" in _m19.texts[0], _m19.texts
                _bale_ctx19 = _SN19(bot_data={"platform": "bale"},
                                    args=[], user_data={})
                _m19 = _Msg19()
                await _prod19.products_command(
                    _upd19(msg=_m19, uid=__import__('admins').ADMIN_CHATS[2][1]), _bale_ctx19)
                assert _m19.texts and "محصولات" in _m19.texts[0], _m19.texts
                _m19 = _Msg19()
                await _prod19.products_command(
                    _upd19(msg=_m19, uid=__import__('admins').ADMIN_CHATS[2][1]), _ctx19)
                assert _m19.texts and "برای شما فعال نیست" in _m19.texts[0], _m19.texts
                # Owner: link flow with vendor guard, then confirm.
                _target19 = (await _list_cat19(_db19, "approved", "unmatched", 1, 0))[0]
                _m19 = _Msg19()
                _q19 = _Query19(
                    f"products:link:approved:unmatched:0:{_target19['product_key']}", _m19)
                _ret19 = await _prod19.products_link_entry(_upd19(query=_q19), _ctx19)
                assert _ret19 == _prod19.WAIT_LINK, _ret19
                _orig_fetch19 = _prod19.fetch_product
                async def _other19(pid):
                    return {"basalam_pid": pid, "title": "کالای دیگر",
                            "vendor_id": "someone_else", "vendor_name": "دیگر",
                            "price_toman": 1000, "primary_price_toman": 1000,
                            "stock": 1, "is_available": 1, "photo_url": ""}
                _prod19.fetch_product = _other19
                try:
                    _m19 = _Msg19()
                    _m19.text = "https://basalam.com/p/999000111"
                    _ret19 = await _prod19.products_link_received(
                        _upd19(msg=_m19), _ctx19)
                finally:
                    _prod19.fetch_product = _orig_fetch19
                assert _ret19 == _prod19.WAIT_LINK
                assert any("نه جواهری مسیح" in t for t in _m19.texts), _m19.texts
                # Live preflight is NOT mock mode: stub the fetch so
                # the fake pid never hits the real Basalam API.
                async def _good19(pid):
                    return {"basalam_pid": pid, "title": "کالای نمونه جواهری مسیح",
                            "vendor_id": "javaheri_masih",
                            "vendor_name": "جواهری مسیح",
                            "price_toman": 100000, "primary_price_toman": 100000,
                            "stock": 5, "is_available": 1, "photo_url": ""}
                _prod19.fetch_product = _good19
                try:
                    _m19 = _Msg19()
                    _m19.text = "https://basalam.com/p/999000111"
                    _ret19 = await _prod19.products_link_received(_upd19(msg=_m19), _ctx19)
                finally:
                    _prod19.fetch_product = _orig_fetch19
                assert _ret19 == _prod19.WAIT_CONFIRM, _m19.texts
                _m19 = _Msg19()
                _q19 = _Query19("products:confirm:999000111", _m19)
                _ret19 = await _prod19.products_confirm(_upd19(query=_q19), _ctx19)
                assert _ret19 == _prod19.ConversationHandler.END
                assert (await _get_cat19(
                    _db19, _target19["product_key"]))["basalam_pid"] == 999000111
                # Reseed preserves the manual match.
                import aiosqlite as _aio19
                async with _aio19.connect(_db19) as _c19db:
                    await _c19db.execute(
                        "DELETE FROM cache_meta WHERE dataset IN"
                        " ('digikala_catalog','basalam_map')")
                    await _c19db.commit()
                await _seed_bmap19(_db19)
                await _seed_cat19(_db19)
                assert await _apply19(_db19) == 1
                assert (await _get_cat19(
                    _db19, _target19["product_key"]))["basalam_pid"] == 999000111
                # v1.5.1 restart-safety: flow state in
                # pending_link_flows; fresh contexts (empty
                # user_data) resume link + confirm; the match is
                # announced to the other admin chats only.
                from db import get_pending_link_flow as _get_pending19
                _ann19 = []
                _orig_notify19 = _prod19.notify_admins
                async def _capture19(notifier, text, reply_markup=None,
                                     exclude=None):
                    _ann19.append({"text": text, "exclude": exclude})
                    return {}
                def _fresh19():
                    return _SN19(
                        bot_data={"platform": "telegram",
                                  "notifier": object()},
                        args=[], user_data={})
                _target19b = (await _list_cat19(
                    _db19, "approved", "unmatched", 1, 0))[0]
                _m19 = _Msg19()
                _q19 = _Query19(
                    f"products:link:approved:unmatched:0:{_target19b['product_key']}",
                    _m19)
                _ret19 = await _prod19.products_link_entry(
                    _upd19(query=_q19), _ctx19)
                assert _ret19 == _prod19.WAIT_LINK, _ret19
                _flow19 = await _get_pending19(_db19, "telegram", __import__('admins').ADMIN_CHATS[0][1])
                assert _flow19 and _flow19["stage"] == "awaiting_link", _flow19
                _prod19.fetch_product = _good19
                try:
                    _m19 = _Msg19()
                    _m19.text = "https://basalam.com/p/999000222"
                    await _prod19.products_pending_text(
                        _upd19(msg=_m19), _fresh19())
                finally:
                    _prod19.fetch_product = _orig_fetch19
                assert any("تأیید تطبیق" in t for t in _m19.texts), _m19.texts
                _flow19 = await _get_pending19(_db19, "telegram", __import__('admins').ADMIN_CHATS[0][1])
                assert _flow19["stage"] == "awaiting_confirm" \
                    and _flow19["basalam_pid"] == 999000222, _flow19
                _prod19.notify_admins = _capture19
                try:
                    _m19 = _Msg19()
                    _q19 = _Query19("products:confirm:999000222", _m19)
                    _ret19 = await _prod19.products_orphan_callback(
                        _upd19(query=_q19), _fresh19())
                finally:
                    _prod19.notify_admins = _orig_notify19
                assert _ret19 == _prod19.ConversationHandler.END
                assert (await _get_cat19(
                    _db19, _target19b["product_key"]))["basalam_pid"] == 999000222
                assert await _get_pending19(_db19, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
                assert len(_ann19) == 1 \
                    and _ann19[0]["exclude"] == ("telegram", __import__('admins').ADMIN_CHATS[0][1]) \
                    and "تطبیق ثبت شد" in _ann19[0]["text"] \
                    and "https://basalam.com/p/999000222" in _ann19[0]["text"], _ann19
                # Orphan confirm with no flow: helpful expired reply.
                _m19 = _Msg19()
                _q19 = _Query19("products:confirm:999000222", _m19)
                await _prod19.products_orphan_callback(
                    _upd19(query=_q19), _fresh19())
                assert _m19.texts and "منقضی شده" in _m19.texts[-1], _m19.texts
                # Expired awaiting_link: link text expires cleanly.
                _target19c = (await _list_cat19(
                    _db19, "approved", "unmatched", 1, 0))[0]
                _m19 = _Msg19()
                _q19 = _Query19(
                    f"products:link:approved:unmatched:0:{_target19c['product_key']}",
                    _m19)
                await _prod19.products_link_entry(_upd19(query=_q19), _ctx19)
                async with _aio19.connect(_db19) as _c19db:
                    await _c19db.execute(
                        "UPDATE pending_link_flows"
                        " SET expires_at='2000-01-01T00:00:00+00:00'")
                    await _c19db.commit()
                _m19 = _Msg19()
                _m19.text = "999000333"
                await _prod19.products_pending_text(_upd19(msg=_m19), _fresh19())
                assert _m19.texts and "منقضی شده" in _m19.texts[-1], _m19.texts
                assert await _get_pending19(_db19, "telegram", __import__('admins').ADMIN_CHATS[0][1]) is None
            finally:
                settings.database_path = _old_db19
        check("products matching v1.5.1", True,
              "catalog by exact status (derived counts); all/unmatched/matched filters; "
              "matched detail + change-link; allowlist owner+Heydar, "
              "stranger refused; link parse; vendor "
              "guard; confirm writes manual+catalog+map; reseed preserves; "
              "restart-safe pending flow + orphan/expired replies; "
              "match announced to other admins only")
    except Exception as exc:
        import traceback as _tb19
        check("products matching v1.5.1", False,
              (str(exc) + " | " + _tb19.format_exc().splitlines()[-3])[:300])


    # 20. LOW-STOCK ALERT (v1.5.0): crossing below 3 records +
    # batched message; still-low no repeat; exactly-3 and
    # inactive-low silent; resolve re-arms. Temp DB only.
    try:
        import tempfile as _tf20
        from cache import format_low_stock_alert as _fmt_low20
        from cache import format_low_stock_resolved as _fmt_res20
        from db import (
            count_low_stock_variants as _count_low20,
            evaluate_low_stock_alerts as _eval20,
            init_db as _init20,
            list_low_stock_variants as _list_low20,
            upsert_products_cache as _upsert_pc20,
        )
        from handlers import menu as _menu20
        assert "موجودی" in _menu20.GUIDE_TEXT and "کمتر از ۳" in _menu20.GUIDE_TEXT
        with _tf20.TemporaryDirectory() as _td20:
            _db20 = os.path.join(_td20, "low.db")
            await _init20(_db20)
            def _v20(vid, stock, active=True):
                return {"product_id": vid, "dkp": "99999999",
                        "title": f"کالای {vid}", "price": 1_000_000,
                        "stock": stock, "active": active}
            _r = await _eval20(_db20, [_v20("1", 5), _v20("2", 3),
                                       _v20("3", 0, active=False)])
            assert _r["new"] == [] and _r["open_count"] == 0, _r
            _r = await _eval20(_db20, [_v20("1", 2), _v20("2", 3),
                                       _v20("3", 0, active=False),
                                       _v20("4", 1)])
            assert [i["variant_id"] for i in _r["new"]] == ["1", "4"], _r
            assert _r["open_count"] == 2, _r
            _msg20 = _fmt_low20(_r["new"])
            assert "هشدار موجودی کم" in _msg20 and "DKP-99999999" in _msg20
            _r = await _eval20(_db20, [_v20("1", 2), _v20("4", 1)])
            assert _r["new"] == [] and _r["resolved"] == [], _r
            await _upsert_pc20(_db20, [_v20("1", 2), _v20("4", 1),
                                       _v20("3", 0, active=False)])
            assert await _count_low20(_db20) == 2
            assert [v["variant_id"] for v in await _list_low20(_db20)] == ["4", "1"]
            _r = await _eval20(_db20, [_v20("1", 5), _v20("4", 1)])
            assert [i["variant_id"] for i in _r["resolved"]] == ["1"], _r
            assert "موجودی برگشت" in _fmt_res20(_r["resolved"])
            _r = await _eval20(_db20, [_v20("1", 2), _v20("4", 1)])
            assert [i["variant_id"] for i in _r["new"]] == ["1"], _r
        check("low-stock alert v1.5.0", True,
              "crossing <3 records + batched alert; still-low no repeat; "
              "exactly-3/inactive silent; resolve re-arms; guide updated")
    except Exception as exc:
        check("low-stock alert v1.5.0", False, str(exc)[:200])


    # 21. DIGIKALA PHOTO IN DETAIL (v1.6.0): seller-list image_src
    # cached file on the detail screen; cache-miss ack + async
    # fetch; failure/draft/no-URL notes; prefetch bound; URL-sync
    # staleness guard. Temp DB only, mock download.
    try:
        import tempfile as _tf21
        from types import SimpleNamespace as _SN21
        import digikala_images as _dimg21
        from db import (
            get_catalog_product as _get_cat21,
            get_digikala_image_url as _get_url21,
            init_db as _init21,
            list_catalog as _list_cat21,
            list_image_prefetch_targets as _targets21,
            upsert_digikala_image_urls as _upsert_url21,
        )
        from handlers import menu as _menu21
        from handlers import products as _prod21
        assert "عکسش در دیجی‌کالا" in _menu21.GUIDE_TEXT
        _old_db21 = settings.database_path
        with _tf21.TemporaryDirectory() as _td21:
            _db21 = os.path.join(_td21, "photo.db")
            settings.database_path = _db21
            try:
                await _init21(_db21)
                _jpeg21 = b"\xff\xd8\xff" + b"0" * 2000
                _data21 = settings.data_dir()

                class _Msg21:
                    def __init__(self):
                        self.texts = []
                        self.edits = []
                        self.photos = []
                        self.photo = None
                        self.deleted = False
                    async def reply_text(self, text, **kwargs):
                        self.texts.append(text)
                        return self
                    async def reply_photo(self, photo, caption=None, **kwargs):
                        self.photos.append(caption or "")
                        return self
                    async def edit_text(self, text, **kwargs):
                        self.edits.append(text)
                        return self
                    async def delete(self):
                        self.deleted = True

                class _Query21:
                    def __init__(self, data, msg):
                        self.data = data
                        self.message = msg
                        self.from_user = _SN21(id=__import__('admins').ADMIN_CHATS[0][1])
                    async def answer(self, *a, **k):
                        pass
                    async def edit_message_text(self, text, **kwargs):
                        self.message.edits.append(text)

                def _upd21(query):
                    return _SN21(
                        callback_query=query,
                        effective_user=_SN21(id=__import__('admins').ADMIN_CHATS[0][1]),
                        effective_chat=_SN21(id=__import__('admins').ADMIN_CHATS[0][1]))

                _ctx21 = _SN21(bot_data={"platform": "telegram"},
                               args=[], user_data={})
                # v1.6.2: photo targets are real products, not
                # ghosts (ghosts never show a photo by design).
                _rows21 = [r for r in await _list_cat21(
                    _db21, "approved", "unmatched", 39, 0)
                    if not _dimg21.is_ghost_dkp(r.get("dkp"))]
                # Cached photo: instant photo detail, caption capped.
                _p21 = _dimg21.image_path_for(_data21, _rows21[0]["dkp"])
                _p21.parent.mkdir(parents=True, exist_ok=True)
                _p21.write_bytes(_jpeg21)
                _m21 = _Msg21()
                await _prod21.products_callback(_upd21(_Query21(
                    f"products:detail:approved:unmatched:0:{_rows21[0]['product_key']}",
                    _m21)), _ctx21)
                assert len(_m21.photos) == 1 \
                    and "جزئیات کالا" in _m21.photos[0] \
                    and len(_m21.photos[0]) <= 900, _m21.photos
                # Cache miss + known URL: ack, then async photo.
                await _upsert_url21(_db21, [{
                    "dkp": _rows21[1]["dkp"],
                    "image_url": "https://dkstatics-public.digikala.com/x.jpg"}])
                assert await _get_url21(_db21, _rows21[1]["dkp"])
                _orig_fetch21 = _prod21.fetch_digikala_image
                async def _fake_fetch21(db_path, data_dir, dkp):
                    _f = _dimg21.image_path_for(data_dir, dkp)
                    _f.parent.mkdir(parents=True, exist_ok=True)
                    _f.write_bytes(_jpeg21)
                    return _f
                _prod21.fetch_digikala_image = _fake_fetch21
                try:
                    _m21 = _Msg21()
                    await _prod21.products_callback(_upd21(_Query21(
                        f"products:detail:approved:unmatched:0:{_rows21[1]['product_key']}",
                        _m21)), _ctx21)
                    assert _m21.texts and "در حال دریافت عکس کالا" in _m21.texts[-1]
                    await asyncio.sleep(0.2)
                finally:
                    _prod21.fetch_digikala_image = _orig_fetch21
                assert len(_m21.photos) == 1, _m21.photos
                # No URL (v1.6.1): ack + async title-verified public
                # fallback; mocked failure -> honest note. Detail
                # carries the Digikala link; reused-DKP titles reject.
                async def _fail_fetch21(db_path, data_dir, dkp):
                    return None
                _prod21.fetch_digikala_image = _fail_fetch21
                try:
                    _m21 = _Msg21()
                    await _prod21.products_callback(_upd21(_Query21(
                        f"products:detail:approved:unmatched:0:{_rows21[2]['product_key']}",
                        _m21)), _ctx21)
                    assert _m21.texts and "در حال دریافت عکس کالا" in _m21.texts[-1]
                    await asyncio.sleep(0.2)
                finally:
                    _prod21.fetch_digikala_image = _orig_fetch21
                assert not _m21.photos and any(
                    "عکس کالا در دسترس نیست" in t
                    for t in _m21.edits + _m21.texts), _m21.edits
                assert any(
                    f"digikala.com/product/dkp-{_rows21[2]['dkp']}/" in t
                    for t in _m21.edits + _m21.texts), _m21.texts
                # v1.6.4: detail anchor must be real HTML (kv()
                # escaped it; Bale showed plain untappable text),
                # Bale conversion a Markdown link, URL button set.
                _lt21, _lkb21 = await _prod21._detail_view(
                    _rows21[2], "approved", 0, "unmatched")
                _url21 = ("https://www.digikala.com/product/"
                          f"dkp-{_rows21[2]['dkp']}/")
                assert (f'<a href="{_url21}">مشاهده در دیجی‌کالا</a>'
                        in _lt21), _lt21
                assert "&lt;a" not in _lt21, _lt21
                from utils import to_bale_markdown as _tbm21
                assert (f"[مشاهده در دیجی‌کالا]({_url21})"
                        in _tbm21(_lt21)), _tbm21(_lt21)
                assert any(
                    b.text == "🌐 مشاهده در دیجی‌کالا" and b.url == _url21
                    for r in _lkb21.inline_keyboard for b in r), \
                    "Digikala URL button missing"
                assert _dimg21.titles_match(
                    "دستبند چرمی مدل آکوامارین",
                    "دستبند چرمی، مهره‌ای مدل آکوامارین")
                assert not _dimg21.titles_match(
                    "دستبند چرمی مدل آکوامارین",
                    "کاور قاب گارد طرح خرگوش مدل CHN15PP")
                _draft21 = (await _list_cat21(
                    _db21, "incomplete_draft", "all", 1, 0))[0]
                _m21 = _Msg21()
                await _prod21.products_callback(_upd21(_Query21(
                    f"products:detail:incomplete_draft:all:0:{_draft21['product_key']}",
                    _m21)), _ctx21)
                assert not _m21.photos and any(
                    "عکس برای پیش‌نویس در دسترس نیست" in t
                    for t in _m21.edits), _m21.edits
                # v1.6.3 ghost: hidden entirely from lists/counts;
                # old-callback detail explains, no Digikala link or
                # photo attempt, register-link button present.
                assert len(_dimg21.GHOST_DKPS) == 18
                assert _dimg21.is_ghost_dkp("22055559")
                _ghost21 = await _get_cat21(_db21, "d22055559")
                assert _ghost21, "ghost row missing from catalog seed"
                assert _ghost21.get("not_in_panel") == 1, _ghost21
                _sv21, _skb21 = await _prod21._status_view(
                    "approved", 0, "unmatched")
                assert "در پنل نیست" not in _sv21, _sv21
                assert not any(
                    "d22055559" in (b.callback_data or "")
                    for r in _skb21.inline_keyboard for b in r)
                _gu21 = dict(_ghost21, basalam_pid=None)
                _gt21, _gkb21 = await _prod21._detail_view(
                    _gu21, "approved", 0, "unmatched")
                assert any(
                    b.text == "🔗 ثبت لینک باسلام" and
                    b.callback_data ==
                    "products:link:approved:unmatched:0:d22055559"
                    for r in _gkb21.inline_keyboard for b in r), \
                    "ghost register-link button missing"
                _m21 = _Msg21()
                await _prod21.products_callback(_upd21(_Query21(
                    "products:detail:approved:unmatched:0:d22055559",
                    _m21)), _ctx21)
                assert not _m21.photos and any(
                    "این کالا در پنل فروشنده پیدا نشد" in t
                    for t in _m21.edits + _m21.texts), _m21.edits
                assert all("digikala.com/product/dkp-" not in t
                           for t in _m21.edits + _m21.texts)
                assert all("در حال دریافت عکس کالا" not in t
                           for t in _m21.edits + _m21.texts)
                assert await _dimg21.fetch_digikala_image(
                    _db21, _data21, "22055559") is None
                # Prefetch priority + bound; URL-sync staleness.
                _t21 = await _targets21(_db21)
                assert _t21 and _t21[0]["panel_status"] == "approved"
                _calls21 = []
                _orig_dl21 = _dimg21.download_digikala_image
                async def _count_dl21(data_dir, dkp, url, timeout=10.0):
                    _calls21.append(str(dkp))
                    _f = _dimg21.image_path_for(data_dir, dkp)
                    _f.parent.mkdir(parents=True, exist_ok=True)
                    _f.write_bytes(_jpeg21)
                    return _f
                _dimg21.download_digikala_image = _count_dl21
                try:
                    _pre21 = await _dimg21.prefetch_unmatched_images(
                        _db21, _data21, limit=1)
                finally:
                    _dimg21.download_digikala_image = _orig_dl21
                assert _pre21["downloaded"] <= 1 and len(_calls21) <= 1, _pre21
                from digikala_client import DigikalaClient as _Client21
                _mock21 = _Client21(mock_mode=True)
                assert await _dimg21.sync_image_urls_if_stale(
                    _mock21, _db21) >= 2
                assert await _dimg21.sync_image_urls_if_stale(
                    _mock21, _db21) == -1
            finally:
                settings.database_path = _old_db21
        check("digikala photo detail v1.6.2", True,
              "cached photo detail; cache-miss ack+async replace; "
              "failure/no-URL/draft notes; prefetch priority+bound; "
              "URL sync staleness guard; guide updated")
    except Exception as exc:
        check("digikala photo detail v1.6.2", False,
              " | ".join(__import__("traceback").format_exc().strip().splitlines()[-3:])[:300])

    # 23. Daily status report + open-orders PDF (v1.7.0)
    try:
        import tempfile as _tf23
        import time as _time23
        from datetime import datetime as _dt23, timedelta as _td23
        from pathlib import Path as _Path23
        import db as _db23
        import reports as _rep23
        import scheduler as _sched23
        from handlers import orders as _orders23
        from handlers import products as _prod23
        from handlers.menu import GUIDE_TEXT as _guide23
        from utils import TEHRAN_TZ as _tz23
        assert _rep23.STATUS_FA == {**_prod23.STATUS_FA,
                                    "not_in_panel": "خارج از پنل"}
        assert _rep23.STATUS_ORDER == _prod23.STATUS_ORDER
        assert "گزارش روزانه محصولات" in _guide23
        assert "گزارش PDF سفارش‌های باز" in _guide23
        _now23 = _dt23.now(_tz23).replace(hour=10, minute=0)
        # Pure text: deltas + new + transitions, zero-change, first run.
        # v1.9.7 daily digest: new/approved/in-review/needs-edit/
        # deleted sections with titles+DKP, variant created/blocked
        # grouped, pending queue; no frequent per-event messages.
        _ev23 = ([{"dkp": str(1000 + _i), "title": f"کالای تازه {_i}",
                   "old_status": None, "new_status": "in_review"}
                  for _i in range(10)]
                 + [{"dkp": str(2000 + _i), "title": f"کالای بررسی {_i}",
                     "old_status": "needs_edit",
                     "new_status": "in_review"} for _i in range(12)]
                 + [{"dkp": "3001", "title": "دستبند تاییدشده",
                     "old_status": "in_review",
                     "new_status": "approved"},
                    {"dkp": "3002", "title": "دستبند ویرایشی",
                     "old_status": "in_review",
                     "new_status": "needs_edit"},
                    {"dkp": "3003", "title": "دستبند حذف‌شده",
                     "old_status": "needs_edit",
                     "new_status": "deleted"}])
        _txt23 = _rep23.daily_report_text(
            counts={"approved": 221, "in_review": 266},
            baseline={"approved": 216, "in_review": 270},
            events=_ev23, now=_now23,
            variant_created=[{"dkp": "3001",
                              "title": "دستبند تاییدشده",
                              "confirmed_price_rial": 1700000}],
            variant_blocked=[
                {"dkp": "3004", "title": "دستبند کم‌موجودی",
                 "status": "blocked_no_variant"},
                {"dkp": "3005", "title": "انگشتر بی‌سایز",
                 "status": "blocked_ring_size"}],
            pending_queue=2)
        # v1.21.0 counts-only: no titles, no DKP lists.
        assert "ثبت تازه در ۲۴ ساعت گذشته: ۱۰" in _txt23, _txt23
        assert "کالای تازه" not in _txt23 and "DKP-" not in _txt23, _txt23
        assert "دستبند" not in _txt23, _txt23
        assert "تایید شده: ۲۲۱ (+۵)" in _txt23, _txt23
        assert "در حال بررسی: ۲۶۶ (-۴)" in _txt23, _txt23
        assert "تنوع ثبت‌شده: ۱" in _txt23 and "مسدود: ۲" in _txt23, _txt23
        assert "در صف: ۲" in _txt23, _txt23
        assert len(_txt23.splitlines()) <= 12, _txt23
        assert "مرحله اعلام موجودی فعلاً غیرفعال است" not in _txt23
        # Wording removed everywhere + no immediate enqueue/decision
        # manager message; immediate alerts still present in source.
        import pathlib as _pl23
        _sq_src23 = _pl23.Path("stock_queue.py").read_text(
            encoding="utf-8")
        assert "مرحله اعلام موجودی فعلاً غیرفعال است" not in _sq_src23
        assert "ثبت مستقیم تنوع" not in _sq_src23
        assert "notify_admins" not in _sq_src23
        _stock_src23 = _pl23.Path(
            "handlers/stock.py").read_text(encoding="utf-8")
        assert "notify_admins" not in _stock_src23
        _cache_src23 = _pl23.Path("cache.py").read_text(encoding="utf-8")
        assert "سفارش جدید" in _cache_src23
        assert "format_low_stock_alert" in _cache_src23
        _prod_src23 = _pl23.Path(
            "handlers/products.py").read_text(encoding="utf-8")
        assert "تطبیق ثبت شد" in _prod_src23
        _zero23 = _rep23.daily_report_text(
            counts={"approved": 221}, baseline={"approved": 221},
            events=[], now=_now23)
        assert "تایید شده: ۲۲۱" in _zero23 and "DKP-" not in _zero23, _zero23
        _first23 = _rep23.daily_report_text(
            counts={"approved": 221}, baseline=None, events=[],
            now=_now23)
        assert "اولین گزارش است" in _first23, _first23
        # DB: baseline seed, sync events, once-per-day send.
        _tmp23 = _Path23(_tf23.mkdtemp()) / "t.db"
        _dbp23 = str(_tmp23)
        await _db23.init_db(_dbp23)
        assert await _db23.latest_status_snapshot(_dbp23), "no baseline seed"
        import aiosqlite as _aio23
        async with _aio23.connect(_dbp23) as _c23:
            await _c23.execute(
                "INSERT INTO digikala_catalog(product_key, dkp, title,"
                " panel_status, not_in_panel) VALUES"
                "('d999000001','999000001','x','needs_edit',0)")
            await _c23.commit()
        _res23 = await _db23.apply_catalog_sync(_dbp23, [
            {"dkp": "999000001", "title": "x", "panel_status": "approved"},
            {"dkp": "999000002", "title": "y", "panel_status": "in_review"},
        ], complete=False)
        assert _res23["events"] == 2, _res23
        _ev23 = await _db23.status_events_since(
            _dbp23, (_now23 - _td23(hours=24)).isoformat())
        assert {(e["old_status"], e["new_status"]) for e in _ev23} == {
            ("needs_edit", "approved"), (None, "in_review")}, _ev23
        # Yesterday baseline with known counts -> report has deltas.
        _counts23 = await _db23.catalog_counts_dict(_dbp23)
        _base23 = dict(_counts23)
        _base23["approved"] = _base23.get("approved", 0) - 5
        await _db23.record_status_snapshot(
            _dbp23, _base23,
            taken_at=(_now23 - _td23(days=1)).isoformat())
        _sent23 = []

        class _FakeNotifier23:
            async def send_telegram(self, chat_id, text, reply_markup=None):
                _sent23.append(("telegram", chat_id, text)); return True
            async def send_bale(self, chat_id, text, reply_markup=None):
                _sent23.append(("bale", chat_id, text)); return True
        _old_db23 = settings.database_path
        settings.database_path = _dbp23
        try:
            assert not await _sched23.maybe_send_daily_status_report(
                _FakeNotifier23(), _now23.replace(hour=8))
            assert await _sched23.maybe_send_daily_status_report(
                _FakeNotifier23(), _now23)
            assert not await _sched23.maybe_send_daily_status_report(
                _FakeNotifier23(), _now23), "sent twice in one day"
        finally:
            settings.database_path = _old_db23
        assert {(p, c) for p, c, _ in _sent23} == {
            ("telegram", __import__('admins').ADMIN_CHATS[0][1]), ("bale", __import__('admins').ADMIN_CHATS[1][1]),
            ("bale", __import__('admins').ADMIN_CHATS[2][1])}, _sent23
        assert "(+۵)" in _sent23[0][2], _sent23[0][2]
        assert "ثبت تازه در ۲۴ ساعت گذشته: ۱" in _sent23[0][2], _sent23[0][2]
        assert "DKP-" not in _sent23[0][2], _sent23[0][2]
        # Baseline day: seeded today only -> no send, day claimed.
        _tmp23b = _Path23(_tf23.mkdtemp()) / "t.db"
        await _db23.init_db(str(_tmp23b))
        settings.database_path = str(_tmp23b)
        try:
            assert not await _sched23.maybe_send_daily_status_report(
                _FakeNotifier23(), _now23)
        finally:
            settings.database_path = _old_db23
        assert len(_sent23) == 3, "baseline day must not send"
        # PDF: fixture orders, bytes, stats, Digikala link, speed.
        # v1.8.3: item 1 has a cached photo (fixture JPEG in a temp
        # data dir), item 2 has none -> placeholder, never a break.
        from PIL import Image as _PILImage23
        _data23 = _Path23(_tf23.mkdtemp())
        (_data23 / "order_images").mkdir()
        _PILImage23.new("RGB", (240, 240), (30, 120, 90)).save(
            _data23 / "order_images" / "93409762.jpg", quality=90)
        _orders_fix23 = [{
            "order_id": "393606467", "status": "awaiting_shipment",
            "created_at": "2026-12-18T10:00:00+03:30",
            "ship_deadline": "2026-12-20T00:00:00+03:30",
            "amount": 12500000,
            "items": [
                {"product_title": "دستبند آونتورین مدل AV01",
                 "dkp": "23188873", "product_variant_id": "93409762",
                 "quantity": 2, "unit_price": 5000000,
                 "amount": 10000000,
                 # v1.9.4: stored purchase price (70% Basalam
                 # undiscounted 500,000 Toman -> 3,500,000 Rial).
                 "purchase_price_rial": 3500000},
                {"product_title": "مهره چشم ببر مدل TE32", "dkp": None,
                 "product_variant_id": "93709339", "quantity": 1,
                 "unit_price": 2500000, "amount": 2500000}]}]
        # v1.8.2: the 500 ms gate measures the user-facing build, and
        # bot startup warms the PDF stack first (bot._post_init) — so
        # warm here too and report the cold cost separately instead of
        # letting a fresh-VM cold font parse (506 ms on 2026-12-19)
        # block the start. The warm build must still be < 500 ms.
        _cold_ms23 = _rep23.warm_up_pdf()
        import inspect as _insp_warm
        import bot as _bot_warm
        assert "warm_up_pdf" in _insp_warm.getsource(_bot_warm._post_init), \
            "bot startup must warm the PDF stack"
        _t0 = _time23.perf_counter()
        _pdf23, _stats23 = _rep23.build_open_orders_pdf(
            _orders_fix23, _now23, _data23)
        _pdf_ms = (_time23.perf_counter() - _t0) * 1000
        assert _pdf23[:5] == b"%PDF-" and len(_pdf23) > 5000
        assert _stats23 == {"orders": 1, "items": 2,
                            "grand_total": 12500000, "photos": 1,
                            "grand_purchase_total": 7000000,
                            "purchase_missing": 1,
                            "procured_items": 0, "unprocured_items": 2,
                            "procured_orders": 0, "unprocured_orders": 1,
                            "procured_purchase_total": 0,
                            "procured_sale_total": 0,
                            "unprocured_purchase_total": 7000000,
                            "unprocured_sale_total": 12500000,
                            # v1.12.0: summary + unprocured divider
                            # + order + procured divider (empty).
                            "pages": 4}, _stats23
        # v1.9.5: every order starts on a NEW page under a large
        # «سفارش <شماره>» heading (user 2026-12-19). 3 small orders
        # -> summary page + 3 order pages exactly.
        assert _rep23.ORDER_HEADING_FONT_SIZE >= 16, \
            _rep23.ORDER_HEADING_FONT_SIZE
        _orders3_23 = [{
            "order_id": str(393606500 + _i), "status": "pending",
            "created_at": "2026-12-18T10:00:00+03:30",
            "ship_deadline": None, "amount": 1000000,
            "items": [{"product_title": "دستبند مدل AV01",
                       "dkp": "23188873",
                       "product_variant_id": "93409762",
                       "quantity": 1, "unit_price": 1000000,
                       "amount": 1000000,
                       "purchase_price_rial": 700000}]}
            for _i in range(3)]
        _pdf3_23, _stats3_23 = _rep23.build_open_orders_pdf(
            _orders3_23, _now23, _data23)
        assert _stats3_23["pages"] == 6, _stats3_23  # summary+divider+3 orders+divider
        assert _stats3_23["orders"] == 3 and _stats3_23["items"] == 3
        # v1.9.6: per-order PDF — same fixture order, no summary
        # page (1 page), every item, totals arithmetic, photo.
        _t0 = _time23.perf_counter()
        _pdf1_23, _stats1_23 = _rep23.build_order_pdf(
            _orders_fix23[0], _now23, _data23)
        _pdf1_ms = (_time23.perf_counter() - _t0) * 1000
        assert _pdf1_23[:5] == b"%PDF-" and len(_pdf1_23) > 5000
        assert _stats1_23 == {"orders": 1, "items": 2,
                              "grand_total": 12500000, "photos": 1,
                              "grand_purchase_total": 7000000,
                              "purchase_missing": 1,
                              "procured_items": 0,
                              "unprocured_items": 2,
                              "procured_orders": 0,
                              "unprocured_orders": 1,
                              "procured_purchase_total": 0,
                              "procured_sale_total": 0,
                              "unprocured_purchase_total": 7000000,
                              "unprocured_sale_total": 12500000,
                              "pages": 1}, _stats1_23
        assert b"/Subtype /Image" in _pdf1_23
        assert b"digikala.com/product/dkp-23188873" in _pdf1_23
        assert _pdf1_ms < 500, f"single-order PDF {_pdf1_ms:.0f}ms"
        # v1.9.4: purchase formula + DB columns + backfill.
        assert _rep23.purchase_price_rial(500000) == 3500000
        assert _rep23.purchase_price_rial(632900) == 4430300
        assert _rep23.purchase_price_rial(0) is None
        assert _rep23.purchase_price_rial(None) is None
        _tmp23c = _Path23(_tf23.mkdtemp()) / "t.db"
        await _db23.init_db(str(_tmp23c))
        import aiosqlite as _aiosqlite23
        async with _aiosqlite23.connect(str(_tmp23c)) as _c23:
            for _tbl23 in ("order_items", "products_cache"):
                async with _c23.execute(
                        f"PRAGMA table_info({_tbl23})") as _cur23:
                    _cols23 = {r[1] for r in await _cur23.fetchall()}
                assert "purchase_price_rial" in _cols23, (_tbl23, _cols23)
            await _c23.execute(
                "INSERT OR REPLACE INTO basalam_map(dkp, basalam_pid, title)"
                " VALUES('23188873', 17552721, 'x')")
            await _c23.execute(
                "INSERT OR REPLACE INTO basalam_cache(basalam_pid, title,"
                " price_toman, primary_price_toman, stock,"
                " is_available, photo_url, fetched_at) VALUES"
                " (17552721, 'x', 575939, 632900, 5, 1, '',"
                " '2026-12-19 10:00')")
            await _c23.execute(
                "INSERT OR REPLACE INTO products_cache(product_id, dkp, title)"
                " VALUES('93409762', '23188873', 'x')")
            await _c23.execute(
                "INSERT INTO order_items(order_id,"
                " product_variant_id, product_title, quantity,"
                " unit_price, amount) VALUES('1', '93409762',"
                " 'x', 2, 5000000, 10000000)")
            await _c23.commit()
        await _db23.update_purchase_prices(str(_tmp23c))
        async with _aiosqlite23.connect(str(_tmp23c)) as _c23:
            async with _c23.execute(
                    "SELECT purchase_price_rial FROM order_items") as _cur23:
                assert (await _cur23.fetchone())[0] == 4430300
            async with _c23.execute(
                    "SELECT purchase_price_rial FROM products_cache"
                    " WHERE product_id='93409762'") as _cur23:
                assert (await _cur23.fetchone())[0] == 4430300
        assert b"digikala.com/product/dkp-23188873" in _pdf23
        assert b"/Subtype /Image" in _pdf23, "item photo not embedded"
        # v1.8.3: Parastoo (user first choice) or Vazirmatn embedded.
        _font23 = _rep23.pdf_font_label()
        assert _font23 in ("Parastoo", "Vazirmatn"), _font23
        assert _font23.encode() in _pdf23, "font not embedded in PDF"
        assert _pdf_ms < 500, f"PDF generation {_pdf_ms:.0f}ms"
        # Button in orders list (same keyboard both platforms) +
        # callback branch + Bale document caption conversion.
        _kb23 = _orders23._list_keyboard([], 0, False, 1, "all", {})
        assert any(b.text == "📄 PDF سفارش‌های باز"
                   and b.callback_data == "orders:pdf"
                   for r in _kb23.inline_keyboard for b in r)
        import inspect as _insp23
        assert "orders:pdf" in _insp23.getsource(_orders23.orders_callback)
        assert "reply_document" in _insp23.getsource(
            _orders23._send_open_orders_pdf)
        assert "سفارش بازی نیست" in _insp23.getsource(
            _orders23._send_open_orders_pdf)
        # v1.9.6: per-order PDF button in detail (manager +
        # restricted keyboards) + callback branch.
        for _restr23 in (False, True):
            _dkb23 = _orders23._detail_keyboard(
                "ship" if _restr23 else "all", 0, "393606467",
                _orders_fix23[0]["items"], restricted=_restr23)
            assert any(b.text == "📄 PDF این سفارش"
                       and b.callback_data
                       == "orders:orderpdf:393606467"
                       for r in _dkb23.inline_keyboard for b in r), \
                (_restr23, _dkb23.inline_keyboard)
        assert "orders:orderpdf:" in _insp23.getsource(
            _orders23.orders_callback)
        assert "reply_document" in _insp23.getsource(
            _orders23._send_order_pdf)
        from bale_bot import BaleBot as _BaleBot23
        _a23, _k23 = _BaleBot23._convert(
            (), {"caption": "<b>گزارش</b>", "parse_mode": "HTML"},
            "caption")
        assert _k23["caption"] == "*گزارش*" and "parse_mode" not in _k23
        check("daily status report + open-orders PDF v1.7.0", True,
              f"deltas/new/transitions/zero/first-run text, sync "
              f"events, baseline seed, once-per-day to 3 managers, "
              f"PDF %PDF stats+purchase(70% Basalam, DB column+backfill)+page-per-order(large heading)+per-order PDF(1 page, button manager+restricted)+link+photo+{_font23} font warm {_pdf_ms:.0f}ms (cold warm-up {_cold_ms23:.0f}ms), button both "
              f"platforms, Bale caption conversion")
    except Exception as exc:
        import traceback as _tb23
        check("daily status report + open-orders PDF v1.7.0", False,
              " | ".join(_tb23.format_exc().strip().splitlines()[-3:])[:300])


    # 24. Roles: stock-confirmation (v1.8.0) + non-manager (v1.9.0)
    try:
        import tempfile as _tf24
        import time as _time24
        from types import SimpleNamespace as _SN24
        import aiosqlite as _aio24
        import db as _db24
        import stock_queue as _sq24
        from admins import STOCK_USERS as _STOCK24
        from handlers import menu as _menu24
        from handlers import stock as _stock24
        from telegram.ext import ApplicationHandlerStop as _Stop24
        assert _STOCK24 == (("bale", __import__('admins').STOCK_USERS[0][1]),), _STOCK24  # Milad
        # Managers are exactly TWO people (Ekhtesasi + Heydar,
        # 3 chats); Milad is NOT and must never become admin, and
        # the stock role is disjoint from admins.
        from admins import ADMIN_CHATS as _ADMIN24
        from admins import is_admin_chat as _is_admin24
        assert _ADMIN24 == (("telegram", __import__('admins').ADMIN_CHATS[0][1]),
                            ("bale", __import__('admins').ADMIN_CHATS[1][1]),
                            ("bale", __import__('admins').ADMIN_CHATS[2][1])), _ADMIN24
        assert not _is_admin24("bale", __import__('admins').STOCK_USERS[0][1]), "Milad is admin!"
        assert not (set(_STOCK24) & set(_ADMIN24)), "stock/admin overlap"
        assert _sq24.is_single_gem_title("نگین مرجان مدل PA003")
        assert _sq24.is_single_gem_title("سنگ زینتی زمرد مدل ZB5")
        assert _sq24.is_single_gem_title("سنگ عقیق زینتی مدل تراش جواهری")
        assert not _sq24.is_single_gem_title("دستبند زینتی آمیتیست و هماتیت")
        assert not _sq24.is_single_gem_title("آویز گردنبند زنانه سنگ زینتی طرح قلبی مدل CB91")
        assert not _sq24.is_single_gem_title("مهره سنگ زینتی چشم ببر")
        assert _sq24.proposed_price_rial(100000) == 2053600  # target
        # v1.9.1: flag OFF by default; title guard conservative.
        import admins as _admins24
        assert _admins24.STOCK_CONFIRMATION_ENABLED is False
        assert _sq24.title_mismatch(
            "دستبند عقیق مدل A", "دستبند فیروزه مدل B")
        assert not _sq24.title_mismatch(
            "آویز قلبی مدل CB91", "آویز چشم ببر")
        assert not _sq24.title_mismatch(
            "دستبند هفت سنگ مدل H", "دستبند عقیق")
        assert _sq24.default_stock_for_title("مهره عقیق") == 20
        assert _sq24.default_stock_for_title("دستبند عقیق") == 10
        assert _sq24.default_stock_for_title("دستبند مهره‌ای سنگی") == 10
        assert _stock24.parse_typed_number("۱۲") == 12
        assert _stock24.parse_typed_number("٧") == 7
        assert _stock24.parse_typed_number("1,234") == 1234
        assert _stock24.parse_typed_number("۲٬۰۰۰٬۰۰۰") == 2000000
        assert _stock24.parse_typed_number("abc") is None
        _kb24 = _stock24.stock_keyboard()
        assert [[b.text for b in r] for r in _kb24.keyboard] == \
            [["📦 اعلام موجودی"],
             ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
             ["🧾 سفارش‌ها", "❓ راهنما"]], _kb24.keyboard
        from handlers.access import user_keyboard as _user_kb24
        assert [[b.text for b in r] for r in _user_kb24().keyboard] == \
            [["🧾 سفارش‌ها", "❓ راهنما"]]
        # Manager keyboard: v1.10.1 importance layout, orders first.
        assert [[b.text for b in r] for r in
                _menu24.main_menu_keyboard().keyboard] == [
            ["📦 سفارش‌ها"],
            ["🗂 محصولات", "🔐 کد ورود دیجی‌کالا"],
            ["❓ سوال‌های مشتری", "📊 تحلیل‌ها"],
            ["💡 بررسی قیمت", "💰 تسویه‌ها"],
            ["🎯 هدف فروش", "🔄 تازه‌کردن"],
            ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
            ["➕ بیشتر"]]
        assert "🗂 <b>محصولات</b>" in _menu24.GUIDE_TEXT
        assert "کد ورود دیجی‌کالا" in _menu24.GUIDE_TEXT

        class _Msg24:
            def __init__(self, text=""):
                self.text = text
                self.texts = []
                self.edits = []
                self.photos = []
                self.documents = []
                self.photo = None
                self.last_kwargs = {}
            async def reply_text(self, text, **kwargs):
                self.last_kwargs = kwargs
                self.texts.append(text)
                return self
            async def reply_photo(self, photo, caption=None, **kwargs):
                self.last_kwargs = kwargs
                self.photos.append(caption or "")
                return self
            async def delete(self):
                return None
            async def reply_document(self, document=None, caption=None,
                                     **kwargs):
                self.last_kwargs = kwargs
                self.last_document = document
                self.documents.append(caption or "")
                return self

        class _Query24:
            def __init__(self, data, msg, uid=__import__('admins').STOCK_USERS[0][1]):
                self.data = data
                self.message = msg
                self.from_user = _SN24(id=uid)
            async def answer(self, *a, **k):
                return None
            async def edit_message_text(self, text, **kwargs):
                self.message.last_kwargs = kwargs
                self.message.edits.append(text)
            async def edit_message_caption(self, caption=None, **kwargs):
                self.message.last_kwargs = kwargs
                self.message.edits.append(caption or "")

        def _upd24(msg=None, query=None, uid=__import__('admins').STOCK_USERS[0][1]):
            return _SN24(message=msg, callback_query=query,
                         effective_message=msg,
                         effective_user=_SN24(id=uid, username="milad_adrapana",
                                              first_name="Milad"),
                         effective_chat=_SN24(id=uid))

        _sent24 = []

        class _FakeNotifier24:
            async def send_telegram(self, chat_id, text, reply_markup=None):
                _sent24.append(("telegram", chat_id, text)); return True
            async def send_bale(self, chat_id, text, reply_markup=None):
                _sent24.append(("bale", chat_id, text)); return True

        _ctx24 = _SN24(bot_data={"platform": "bale",
                                 "notifier": _FakeNotifier24()},
                       args=[], user_data={})
        _ctx24.application = _SN24(bot_data={"platform": "bale"})
        _mgr_ctx24 = _SN24(bot_data={"platform": "bale",
                                     "notifier": _FakeNotifier24()},
                           args=[], user_data={})

        _old_db24 = settings.database_path
        with _tf24.TemporaryDirectory() as _td24:
            _dbp24 = os.path.join(_td24, "stock.db")
            settings.database_path = _dbp24
            try:
                await _db24.init_db(_dbp24)
                # v1.9.1 flag OFF: Milad = normal non-manager.
                _m24 = _Msg24("/start")
                await _menu24.start(_upd24(msg=_m24), _ctx24)
                assert "📦 <b>اعلام موجودی</b>" not in _m24.texts[0]
                assert "🖼 <b>عکس‌های مشکل‌دار</b>" in _m24.texts[0]
                assert [[b.text for b in r] for r in
                        _m24.last_kwargs["reply_markup"].keyboard] == \
                    [["🧾 سفارش‌ها", "❓ راهنما"],
                     ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"]]
                for _txt24 in ("📦 اعلام موجودی", "/cancel"):
                    _m24 = _Msg24(_txt24)
                    try:
                        await _stock24.stock_gate(_upd24(msg=_m24), _ctx24)
                        raise AssertionError(f"flag-off gate {_txt24}")
                    except _Stop24:
                        pass
                _m24 = _Msg24()
                try:
                    await _stock24.stock_gate(
                        _upd24(query=_Query24("stock:confirm", _m24)),
                        _ctx24)
                    raise AssertionError("flag-off Milad stock cb")
                except _Stop24:
                    pass
                # Even a manager's stock callback is denied flag-off.
                _m24 = _Msg24()
                try:
                    await _stock24.stock_gate(
                        _upd24(query=_Query24("stock:confirm", _m24,
                                              uid=__import__('admins').ADMIN_CHATS[2][1]),
                               uid=__import__('admins').ADMIN_CHATS[2][1]), _mgr_ctx24)
                    raise AssertionError("flag-off manager stock cb")
                except _Stop24:
                    pass
                _m24 = _Msg24("📦 اعلام موجودی")
                await _stock24.stock_command(_upd24(msg=_m24), _ctx24)
                assert "برای شما فعال نیست" in _m24.texts[0]
                # Legacy flow tests below run with the flag ON
                # (code/tables intact for re-enable).
                _admins24.STOCK_CONFIRMATION_ENABLED = True
                # Stock /start: normal guide + stock section, his
                # three buttons, no manager guide/menu.
                _m24 = _Msg24("/start")
                await _menu24.start(_upd24(msg=_m24), _ctx24)
                assert "اعلام موجودی" in _m24.texts[0]
                assert "دانلود PDF" in _m24.texts[0]
                assert "🗂 <b>محصولات</b>" not in _m24.texts[0]
                assert "کد ورود" not in _m24.texts[0]
                assert [[b.text for b in r] for r in
                        _m24.last_kwargs["reply_markup"].keyboard] == \
                    [["📦 اعلام موجودی"],
                     ["🖼 عکس‌های مشکل‌دار", "📊 تحلیل باسلام"],
                     ["🧾 سفارش‌ها", "❓ راهنما"]]
                # Stranger /start + /help: orders+help only, normal
                # guide without the stock section; manager /help
                # keeps the full guide. Guides must differ.
                _m24 = _Msg24("/start")
                await _menu24.start(_upd24(msg=_m24, uid=999999), _mgr_ctx24)
                assert "برای ارسال" in _m24.texts[0]
                assert "📦 <b>اعلام موجودی</b>" not in _m24.texts[0]
                assert "🖼 <b>عکس‌های مشکل‌دار</b>" not in _m24.texts[0]
                assert "تحلیل باسلام" not in _m24.texts[0]
                assert [[b.text for b in r] for r in
                        _m24.last_kwargs["reply_markup"].keyboard] == \
                    [["🧾 سفارش‌ها", "❓ راهنما"]]
                _m24 = _Msg24("/help")
                await _menu24.help_command(
                    _upd24(msg=_m24, uid=999999), _mgr_ctx24)
                _user_guide24 = _m24.texts[0]
                _m24 = _Msg24("/help")
                await _menu24.help_command(
                    _upd24(msg=_m24, uid=__import__('admins').ADMIN_CHATS[2][1]), _mgr_ctx24)
                assert _m24.texts[0] == _menu24.GUIDE_TEXT
                assert _user_guide24 != _m24.texts[0]
                # Gate: non-managers stopped outside orders/help
                # (+ stock flow for Milad); managers pass untouched.
                for _txt24 in ("📦 سفارش‌ها", "/logincode", "/products",
                               "🗂 محصولات", "سلام"):
                    _m24 = _Msg24(_txt24)
                    try:
                        await _stock24.stock_gate(_upd24(msg=_m24), _ctx24)
                        raise AssertionError(f"gate let through {_txt24}")
                    except _Stop24:
                        pass
                    assert "این بخش برای شما فعال نیست" in _m24.texts[0]
                for _cb24 in ("products:list:0", "more:products",
                              "logincode:retry", "refresh:now"):
                    _m24 = _Msg24()
                    try:
                        await _stock24.stock_gate(
                            _upd24(query=_Query24(_cb24, _m24)), _ctx24)
                        raise AssertionError(f"gate let {_cb24} through")
                    except _Stop24:
                        pass
                await _stock24.stock_gate(_upd24(msg=_Msg24("📦 اعلام موجودی")), _ctx24)
                await _stock24.stock_gate(_upd24(msg=_Msg24("🧾 سفارش‌ها")), _ctx24)
                await _stock24.stock_gate(_upd24(msg=_Msg24("❓ راهنما")), _ctx24)
                await _stock24.stock_gate(_upd24(msg=_Msg24("/orders")), _ctx24)
                await _stock24.stock_gate(
                    _upd24(query=_Query24("stock:confirm", _Msg24())), _ctx24)
                await _stock24.stock_gate(
                    _upd24(query=_Query24("orders:pdf", _Msg24())), _ctx24)
                await _stock24.stock_gate(
                    _upd24(msg=_Msg24("/products"), uid=__import__('admins').ADMIN_CHATS[2][1]), _mgr_ctx24)
                # Stranger: orders/help pass, stock + manager denied.
                await _stock24.stock_gate(
                    _upd24(msg=_Msg24("/orders"), uid=999999), _mgr_ctx24)
                await _stock24.stock_gate(
                    _upd24(msg=_Msg24("🧾 سفارش‌ها"), uid=999999), _mgr_ctx24)
                for _txt24 in ("📦 اعلام موجودی", "/products", "/logincode"):
                    _m24 = _Msg24(_txt24)
                    try:
                        await _stock24.stock_gate(
                            _upd24(msg=_m24, uid=999999), _mgr_ctx24)
                        raise AssertionError(f"stranger gate {_txt24}")
                    except _Stop24:
                        pass
                _m24 = _Msg24()
                try:
                    await _stock24.stock_gate(
                        _upd24(query=_Query24("stock:confirm", _m24,
                                              uid=999999), uid=999999),
                        _mgr_ctx24)
                    raise AssertionError("stranger stock callback through")
                except _Stop24:
                    pass
                # v1.9.0 non-manager orders: «برای ارسال» only, PDF,
                # detail without Basalam, other statuses denied.
                from handlers import orders as _orders24
                async with _aio24.connect(_dbp24) as _c24:
                    await _c24.execute("DELETE FROM order_items")
                    await _c24.execute("DELETE FROM orders")
                    await _c24.executemany(
                        "INSERT INTO orders(order_id, product_variant_id,"
                        " product_title, quantity, unit_price, amount,"
                        " ship_deadline, created_at, status, source,"
                        " item_count) VALUES (?,?,?,?,?,?,?,?,?,'digikala',?)",
                        [("7001", "9101", "دستبند نمونه مدل A1", 2,
                          5000000, 10000000, "2026-12-21T00:00:00+03:30",
                          "2026-12-19T10:00:00+03:30",
                          "awaiting_shipment", 1),
                         ("7002", "9102", "سفارش پردازش‌شده", 1,
                          1000000, 1000000, None,
                          "2026-12-18T10:00:00+03:30", "processed", 1),
                         ("7003", "9103", "سفارش لغوشده", 1,
                          2000000, 2000000, None,
                          "2026-12-18T11:00:00+03:30", "canceled", 1)])
                    await _c24.execute(
                        "INSERT INTO order_items(order_id, order_item_id,"
                        " product_variant_id, product_title, quantity,"
                        " unit_price, amount, status) VALUES"
                        " ('7001','i1','9101','دستبند نمونه مدل A1',2,"
                        " 5000000,10000000,'awaiting_shipment')")
                    await _c24.commit()
                _str_ctx24 = _SN24(bot_data={"platform": "bale",
                                             "notifier": _FakeNotifier24()},
                                   args=[], user_data={})
                _str_ctx24.application = _SN24(bot_data={"platform": "bale"})
                # Stranger list: ship order only, PDF button, no chips.
                _m24 = _Msg24("🧾 سفارش‌ها")
                await _orders24.orders_command(
                    _upd24(msg=_m24, uid=999999), _str_ctx24)
                assert "7001" in _m24.texts[0], _m24.texts
                assert "7002" not in _m24.texts[0]
                assert "7003" not in _m24.texts[0]
                assert "برای ارسال" in _m24.texts[0]
                _cbs24 = [b.callback_data for r in
                          _m24.last_kwargs["reply_markup"].inline_keyboard
                          for b in r]
                _labels24 = [b.text for r in
                             _m24.last_kwargs["reply_markup"].inline_keyboard
                             for b in r]
                assert "orders:pdf" in _cbs24 and "📄 PDF سفارش‌های باز" in _labels24
                assert not any(c.startswith("orders:f:all") or
                               c.startswith("orders:f:proc:") or
                               c.startswith("orders:f:cancel")
                               for c in _cbs24), _cbs24
                # Forged filter callback is forced back to ship.
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:f:all:0", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                assert "7001" in _m24.edits[-1] and "7002" not in _m24.edits[-1]
                # Detail: items/prices, NO Basalam button.
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:detail:7001", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                _detail24 = _m24.edits[-1] if _m24.edits else _m24.texts[-1]
                assert "دستبند نمونه" in _detail24, _detail24
                assert "۱۰,۰۰۰,۰۰۰ ریال" in _detail24
                _cbs24 = [b.callback_data for r in
                          _m24.last_kwargs["reply_markup"].inline_keyboard
                          for b in r]
                assert not any("basalam" in c for c in _cbs24), _cbs24
                assert "orders:f:ship:0" in _cbs24
                # Basalam callback + non-ship detail denied politely.
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:basalam:7001", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                assert "فعال نیست" in _m24.texts[-1]
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:detail:7002", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                assert "برای ارسال" in _m24.edits[-1], _m24.edits
                # PDF download works for the non-manager fixture.
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:pdf", _m24, uid=999999),
                           uid=999999), _str_ctx24)
                assert _m24.documents and "گزارش سفارش‌های باز" in \
                    _m24.documents[-1], _m24.documents
                # v1.9.6 per-order PDF: button in the restricted
                # detail, file for the ship order (filename carries
                # the order number), denied for a processed order.
                assert "orders:orderpdf:7001" in _cbs24, _cbs24
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:orderpdf:7001", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                assert _m24.documents and "سفارش 7001" in \
                    _m24.documents[-1], _m24.documents
                assert "7001" in _m24.last_document.filename
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:orderpdf:7002", _m24,
                                          uid=999999), uid=999999),
                    _str_ctx24)
                assert not _m24.documents, _m24.documents
                assert "برای ارسال" in _m24.texts[-1], _m24.texts
                # Manager: per-order PDF for ANY status (7002
                # processed) + button in the manager detail.
                _mkb24 = _orders24._detail_keyboard(
                    "all", 0, "7002", [{"product_title": "x"}])
                assert any(b.callback_data == "orders:orderpdf:7002"
                           for r in _mkb24.inline_keyboard for b in r)
                _m24 = _Msg24()
                await _orders24.orders_callback(
                    _upd24(query=_Query24("orders:orderpdf:7002", _m24,
                                          uid=__import__('admins').ADMIN_CHATS[2][1]),
                           uid=__import__('admins').ADMIN_CHATS[2][1]), _mgr_ctx24)
                assert _m24.documents and "سفارش 7002" in \
                    _m24.documents[-1], _m24.documents
                # Milad gets the same restricted orders view.
                _m24 = _Msg24("🧾 سفارش‌ها")
                await _orders24.orders_command(_upd24(msg=_m24), _ctx24)
                assert "7001" in _m24.texts[0] and "7002" not in _m24.texts[0]
                # Queue seeding criteria.
                async with _aio24.connect(_dbp24) as _c24:
                    # init_db seeds the real catalog; isolate fixture.
                    await _c24.execute("DELETE FROM digikala_catalog")
                    await _c24.execute("DELETE FROM products_cache")
                    await _c24.executemany(
                        "INSERT INTO digikala_catalog(product_key, dkp,"
                        " title, panel_status, basalam_pid, not_in_panel)"
                        " VALUES (?, ?, ?, ?, ?, 0)",
                        [("d101", "101", "دستبند نمونه مدل A1", "approved", 5001),
                         ("d102", "102", "نگین مرجان مدل PA003", "approved", 5002),
                         ("d103", "103", "سنگ زینتی زمرد مدل ZB5", "approved", 5003),
                         ("d104", "104", "دستبند بدون تطبیق", "approved", None),
                         ("d105", "105", "دستبند دارای تنوع", "approved", 5005),
                         ("d106", "106", "دستبند نیازمند ویرایش", "needs_edit", 5006),
                         ("d107", "107", "آویز فروشگاه دیگر", "approved", 5007),
                         ("d108", "108", "آویز بدون قیمت", "approved", 5008)])
                    await _c24.execute(
                        "INSERT OR REPLACE INTO products_cache(product_id, dkp, title)"
                        " VALUES ('9001', '105', 'دستبند دارای تنوع')")
                    await _c24.commit()
                # v1.9.2: enqueue trusts only a fresh, complete
                # variants cache (cache_meta row_count == cache).
                await _db24.set_cache_meta(_dbp24, "products", 1, "live")

                async def _fetch24(pid):
                    if pid == 5007:
                        return {"basalam_pid": pid, "title": "دیگر",
                                "vendor_id": "someone_else",
                                "price_toman": 1000,
                                "primary_price_toman": 1000, "stock": 1,
                                "is_available": 1, "photo_url": ""}
                    if pid == 5008:
                        return None
                    return {"basalam_pid": pid, "title": "کالای باسلام نمونه",
                            "vendor_id": "javaheri_masih",
                            "price_toman": 90000,
                            "primary_price_toman": 100000, "stock": 5,
                            "is_available": 1, "photo_url": ""}

                _seed24 = await _sq24.enqueue_stock_confirmations(
                    _dbp24, fetcher=_fetch24)
                assert _seed24["enqueued"] == 1, _seed24
                assert _seed24["gems_excluded"] == 2, _seed24
                assert _seed24["vendor_rejected"] == 1, _seed24
                assert _seed24["no_price"] == 1, _seed24
                _row24 = await _db24.get_stock_confirmation(_dbp24, "101")
                assert _row24["proposed_price_rial"] == 2053600, _row24
                assert await _db24.get_stock_confirmation(_dbp24, "102") is None
                # Two more pending rows for the one-by-one flow.
                await _db24.enqueue_stock_confirmation(
                    _dbp24, "201", "دستبند دوم مدل B2", 6001,
                    "دستبند دوم باسلام", 2000000, 117647)
                await _db24.enqueue_stock_confirmation(
                    _dbp24, "202", "دستبند سوم مدل C3", 6002,
                    "دستبند سوم باسلام", 3000000, 176471)
                # Card: one product, default 10, Rial+Toman, links.
                _t0 = _time24.perf_counter()
                _m24 = _Msg24("📦 اعلام موجودی")
                await _stock24.stock_command(_upd24(msg=_m24), _ctx24)
                _ms24 = (_time24.perf_counter() - _t0) * 1000
                assert _ms24 < 500, f"stock card {_ms24:.0f}ms"
                _card24 = _m24.texts[-1]
                assert "محصول ۱ از ۳" in _card24, _card24
                assert "موجودی انتخاب‌شده: <b>۱۰ تا</b>" in _card24
                assert "۲,۰۵۳,۶۰۰ ریال" in _card24
                assert "۲۰۵,۳۶۰ تومان" in _card24
                assert "digikala.com/product/dkp-101" in _card24
                assert "basalam.com/p/5001" in _card24
                from utils import assert_no_html_leak as _leak24
                from utils import to_bale_markdown as _bale24
                _leak24(_bale24(_card24))
                assert "[مشاهده در دیجی‌کالا]" in _bale24(_card24)
                # Typed number now passes the gate (card open).
                await _stock24.stock_gate(_upd24(msg=_Msg24("۱۲")), _ctx24)
                # +/- buttons incl. ±5, edited in place.
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:adj:5", _m24)), _ctx24)
                assert "۱۵ تا" in _m24.edits[-1], _m24.edits
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:adj:-1", _m24)), _ctx24)
                assert "۱۴ تا" in _m24.edits[-1], _m24.edits
                # Typed stock: Persian, Arabic, English digits.
                for _typed24, _expect24 in (("۱۲", "۱۲ تا"), ("٧", "۷ تا"),
                                            ("20", "۲۰ تا")):
                    _m24 = _Msg24(_typed24)
                    await _stock24.stock_text(_upd24(msg=_m24), _ctx24)
                    assert _expect24 in _m24.texts[-1], _m24.texts
                # Restart persistence: state is in the DB.
                _flow24 = await _db24.get_stock_flow_state(
                    _dbp24, "bale", __import__('admins').STOCK_USERS[0][1])
                assert _flow24["dkp"] == "101" and _flow24["selected_stock"] == 20
                _m24 = _Msg24("📦 اعلام موجودی")
                await _stock24.stock_command(_upd24(msg=_m24), _ctx24)
                assert "موجودی انتخاب‌شده: <b>۲۰ تا</b>" in _m24.texts[-1]
                # Price edit: prompt, invalid hint, typed price, cancel.
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:price", _m24)), _ctx24)
                assert "به <b>ریال</b>" in _m24.texts[-1], _m24.texts
                _m24 = _Msg24("abc")
                await _stock24.stock_text(_upd24(msg=_m24), _ctx24)
                assert "فقط با عدد" in _m24.texts[-1], _m24.texts
                _m24 = _Msg24("۲٬۰۰۰٬۰۰۰")
                await _stock24.stock_text(_upd24(msg=_m24), _ctx24)
                assert "قیمت شد ۲,۰۰۰,۰۰۰ ریال" in _m24.texts[-1], _m24.texts
                assert "۲۰۰,۰۰۰ تومان" in _m24.texts[-1]
                # Confirm: decision recorded, NO immediate manager
                # announce (v1.9.7 daily digest) + next product.
                _sent24.clear()
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:confirm", _m24)), _ctx24)
                _dec24 = await _db24.get_stock_confirmation(_dbp24, "101")
                assert _dec24["status"] == "confirmed"
                assert _dec24["confirmed_stock"] == 20
                assert _dec24["confirmed_price_rial"] == 2000000
                assert _dec24["decision_seq"] == 1
                assert _sent24 == [], _sent24
                assert "محصول ۱ از ۲" in _m24.texts[-1], _m24.texts
                assert "دستبند دوم" in _m24.texts[-1]
                _jsonl24 = Path(_td24) / "stock_decisions.jsonl"
                assert _jsonl24.is_file() and '"dkp": "101"' in \
                    _jsonl24.read_text(encoding="utf-8")
                # Skip requeues to the end; the other product shows.
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:skip", _m24)), _ctx24)
                assert "دستبند سوم" in _m24.texts[-1], _m24.texts
                assert "محصول ۱ از ۲" in _m24.texts[-1]
                # No-stock button, then typed 0 for the last one.
                _sent24.clear()
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:nostock", _m24)), _ctx24)
                assert (await _db24.get_stock_confirmation(
                    _dbp24, "202"))["status"] == "no_stock"
                assert "دستبند دوم" in _m24.texts[-1], _m24.texts
                _m24 = _Msg24("۰")
                await _stock24.stock_text(_upd24(msg=_m24), _ctx24)
                assert (await _db24.get_stock_confirmation(
                    _dbp24, "201"))["status"] == "no_stock"
                assert "همه محصولات اعلام موجودی شدند" in _m24.texts[-1]
                # Managers/strangers cannot use the stock flow.
                _m24 = _Msg24("📦 اعلام موجودی")
                await _stock24.stock_command(
                    _upd24(msg=_m24, uid=__import__('admins').ADMIN_CHATS[2][1]), _mgr_ctx24)
                assert "برای شما فعال نیست" in _m24.texts[0]
                _m24 = _Msg24()
                await _stock24.stock_callback(
                    _upd24(query=_Query24("stock:confirm", _m24, uid=999999),
                           uid=999999), _mgr_ctx24)
                assert "برای شما فعال نیست" in _m24.texts[0]
                # v1.9.1 auto path: flag OFF again.
                _admins24.STOCK_CONFIRMATION_ENABLED = False
                async with _aio24.connect(_dbp24) as _c24:
                    await _c24.execute("DELETE FROM digikala_catalog")
                    await _c24.execute("DELETE FROM products_cache")
                    await _c24.executemany(
                        "INSERT INTO digikala_catalog(product_key, dkp,"
                        " title, panel_status, basalam_pid, not_in_panel)"
                        " VALUES (?, ?, ?, 'approved', ?, 0)",
                        [("a301", "301", "دستبند عقیق مدل A301", 7001),
                         ("a302", "302", "دستبند عقیق مدل A302", 7002),
                         ("a303", "303", "دستبند عقیق مدل A303", 7003),
                         ("a304", "304", "دستبند عقیق مدل A304", 7004),
                         ("a305", "305", "دستبند عقیق مدل A305", 7005),
                         ("a306", "306", "مهره عقیق مدل A306", 7006),
                         # v1.9.2 dedupe: approved WITH a variant
                         # (active 307 / inactive 308) and approved
                         # with a prior decision row (309) must
                         # never be enqueued.
                         ("a307", "307", "دستبند عقیق مدل A307", 7007),
                         ("a308", "308", "دستبند عقیق مدل A308", 7008),
                         ("a309", "309", "دستبند عقیق مدل A309", 7009)])
                    await _c24.executemany(
                        "INSERT INTO products_cache(product_id, dkp,"
                        " title, active) VALUES (?, ?, ?, ?)",
                        [("9307", "307", "دستبند عقیق مدل A307", 1),
                         ("9308", "308", "دستبند عقیق مدل A308", 0)])
                    await _c24.commit()
                await _db24.set_cache_meta(_dbp24, "products", 2, "live")
                await _db24.enqueue_stock_confirmation(
                    _dbp24, "309", "دستبند عقیق مدل A309", 7009,
                    "دستبند عقیق باسلام", 1700000, 100000)
                async with _aio24.connect(_dbp24) as _c24:
                    await _c24.execute(
                        "UPDATE stock_confirmations SET status='done',"
                        " variant_id='9309' WHERE dkp='309'")
                    await _c24.commit()
                _auto_stock24 = {7001: 9, 7002: 50, 7003: 5,
                                 7004: 9, 7005: 9, 7006: 50}
                _auto_title24 = {7004: "دستبند فیروزه باسلام"}
                async def _fetch_auto24(pid):
                    return {"basalam_pid": pid,
                            "title": _auto_title24.get(
                                pid, "دستبند عقیق باسلام"),
                            "vendor_id": "javaheri_masih",
                            "price_toman": 90000,
                            "primary_price_toman": 100000,
                            "stock": _auto_stock24[pid],
                            "is_available": 1, "photo_url": ""}
                _sent24.clear()
                _auto24 = await _sq24.enqueue_stock_confirmations(
                    _dbp24, notifier=_FakeNotifier24(),
                    fetcher=_fetch_auto24)
                assert _auto24["auto_queued"] == 3, _auto24
                assert _auto24["blocked_no_variant"] == 1, _auto24
                assert _auto24["blocked_title_mismatch"] == 1, _auto24
                assert _auto24["gems_excluded"] == 1, _auto24  # bead
                assert await _db24.get_stock_confirmation(
                    _dbp24, "306") is None
                # v1.9.2: variant-having (active/inactive) and
                # prior-decision DKPs were never enqueued.
                assert await _db24.get_stock_confirmation(
                    _dbp24, "307") is None
                assert await _db24.get_stock_confirmation(
                    _dbp24, "308") is None
                assert (await _db24.get_stock_confirmation(
                    _dbp24, "309"))["status"] == "done"
                _r301 = await _db24.get_stock_confirmation(_dbp24, "301")
                assert _r301["status"] == "pending_creation"
                assert _r301["source"] == "auto"
                assert _r301["confirmed_stock"] == 10
                assert _r301["confirmed_price_rial"] == 2053600  # target
                assert _r301["decision_seq"] is not None
                _r302 = await _db24.get_stock_confirmation(_dbp24, "302")
                assert _r302["confirmed_stock"] == 10
                _r303 = await _db24.get_stock_confirmation(_dbp24, "303")
                assert _r303["status"] == "blocked_no_variant"
                assert _r303["decision_seq"] is None
                _r304 = await _db24.get_stock_confirmation(_dbp24, "304")
                assert _r304["status"] == "blocked_title_mismatch"
                # v1.9.7: auto-enqueue sends NO immediate message
                # (daily digest only); Milad not notified either.
                assert _sent24 == [], _sent24
                # Dedupe: second round queues nothing again.
                _auto24 = await _sq24.enqueue_stock_confirmations(
                    _dbp24, fetcher=_fetch_auto24)
                assert _auto24["candidates"] == 1, _auto24  # bead only, excluded
                assert _auto24["auto_queued"] == 0, _auto24
                # v1.9.2: stale/inconsistent variants cache -> the
                # whole enqueue round is skipped, nothing queued.
                async with _aio24.connect(_dbp24) as _c24:
                    await _c24.execute(
                        "UPDATE cache_meta SET"
                        " last_updated_at='2026-12-19 00:00'"
                        " WHERE dataset='products'")
                    await _c24.commit()
                _auto24 = await _sq24.enqueue_stock_confirmations(
                    _dbp24, fetcher=_fetch_auto24)
                assert _auto24["skipped_stale_cache"] == 1, _auto24
                assert _auto24["enqueued"] == 0, _auto24
                await _db24.set_cache_meta(_dbp24, "products", 2, "live")
                # v1.9.2: strict paged fetch raises on a failed page
                # (partial /variants must never prune the cache).
                from digikala_client import DigikalaClient as _DC24
                _dc24 = _DC24(mock_mode=True)
                async def _fake_get24(path, params=None):
                    if (params or {}).get("page") == 2:
                        raise RuntimeError("429 page 2")
                    return {"data": {"items": [{"x": 1}],
                                     "pager": {"total_pages": 2}}}
                _dc24._get = _fake_get24
                try:
                    await _dc24._get_items("/variants", strict=True)
                    raise AssertionError("strict fetch did not raise")
                except RuntimeError:
                    pass
                assert len(await _dc24._get_items("/variants")) == 1
                # Conversion of a leftover pending row + forced
                # DKP-23170291 block.
                await _db24.enqueue_stock_confirmation(
                    _dbp24, "401", "دستبند عقیق مدل A401", 8001,
                    "دستبند عقیق باسلام", 1700000, 100000)
                await _db24.enqueue_stock_confirmation(
                    _dbp24, "23170291", "آویز قلبی مدل CB91", 8002,
                    "آویز چشم ببر", 4649500, 273500)
                async def _fetch_conv24(pid):
                    return {"basalam_pid": pid,
                            "title": ("آویز چشم ببر" if pid == 8002
                                      else "دستبند عقیق باسلام"),
                            "vendor_id": "javaheri_masih",
                            "price_toman": 90000,
                            "primary_price_toman": 100000,
                            "stock": 9, "is_available": 1,
                            "photo_url": ""}
                _conv24 = await _sq24.convert_pending_to_auto(
                    _dbp24, fetcher=_fetch_conv24)
                assert _conv24["auto_queued"] == 1, _conv24
                assert _conv24["blocked_title_mismatch"] == 1, _conv24
                assert (await _db24.get_stock_confirmation(
                    _dbp24, "401"))["status"] == "pending_creation"
                assert (await _db24.get_stock_confirmation(
                    _dbp24, "23170291"))["status"] == \
                    "blocked_title_mismatch"
                # Creation outcome marking.
                _done24 = await _db24.mark_stock_decision_result(
                    _dbp24, "401", "done", variant_id="99001")
                assert _done24["status"] == "done"
                assert _done24["variant_id"] == "99001"
                assert _done24["result_at"], _done24
                _digest24 = await _db24.variant_digest_since(
                    _dbp24, "2000-01-01 00:00")
                assert any(r["dkp"] == "401"
                           for r in _digest24["created"]), _digest24
                assert any(r["dkp"] == "303"
                           for r in _digest24["blocked"]), _digest24
                assert _digest24["pending_queue"] >= 3, _digest24
            finally:
                _admins24.STOCK_CONFIRMATION_ENABLED = False
                settings.database_path = _old_db24
        check("roles stock+non-manager+auto v1.9.3", True,
              "manager keyboard/guide unchanged, Milad stock+orders+"
              "help, stranger orders+help only, gate denies stock/"
              "manager callbacks, ship-only list/detail no-Basalam, "
              "PDF for non-manager, guides differ, queue "
              "seeding (gem/unmapped/variant/vendor/no-price excluded, "
              "target price), one-by-one card photo/links/Rial+Toman, "
              "+/-/±5, typed stock fa/ar/en, price edit+validation, "
              "confirm/no-stock/typed-0/skip-requeue, restart "
              "persistence, no immediate enqueue/decision message "
              "(daily digest), Bale link, "
              f"card {_ms24:.0f}ms")
    except Exception as exc:
        import traceback as _tb24
        check("roles stock+non-manager+auto v1.9.3", False,
              " | ".join(_tb24.format_exc().strip().splitlines()[-3:])[:300])

    # 25. Extras cleanup (v1.10.0): reorder deleted, price audit,
    # weekly merged into Saturday digest.
    try:
        import pathlib as _pl25
        from datetime import datetime as _dt25
        import reports as _rep25
        from handlers.menu import GUIDE_TEXT as _guide25
        from handlers.menu import HOME_INLINE as _home25
        from handlers.menu import MORE_PAGES as _more25
        from handlers.menu import main_menu_keyboard as _mmk25
        from pricing import audit_prices as _audit25
        from utils import TEHRAN_TZ as _tz25
        _labels25 = [b.text for r in _mmk25().keyboard for b in r]
        _labels25 += [x for page in _more25 for x, _c in page]
        _labels25 += [x for row in _home25 for x, _c in row]
        assert not any("سفارش مجدد" in x or "گزارش هفتگی" in x
                       or "پیشنهاد قیمت" in x for x in _labels25), _labels25
        assert any("بررسی قیمت" in x for x in _labels25)
        assert "سفارش مجدد" not in _guide25
        assert "بررسی قیمت" in _guide25 and "فروش هفتگی" in _guide25
        assert not _pl25.Path("handlers/reorder.py").exists()
        assert not _pl25.Path("basalam_client.py").exists()
        _sched_src25 = _pl25.Path("scheduler.py").read_text(encoding="utf-8")
        assert "add_job(weekly_report" not in _sched_src25
        # Audit fixture: groups, counts, pagination, empty state.
        _rows25 = [{"title": f"زیر کف {_i}", "dkp": str(100 + _i),
                    "price": 1_000_000, "purchase_price_rial": 900_000,
                    "basalam_pid": 1000 + _i,
                    "basalam_price_toman": 100_000,
                    "basalam_primary_toman": 100_000} for _i in range(7)]
        _rows25 += [
            {"title": "گران", "dkp": "200", "price": 3_000_000,
             "purchase_price_rial": 700_000, "basalam_pid": 2000,
             "basalam_price_toman": 100_000,
             "basalam_primary_toman": 100_000},
            {"title": "سالم", "dkp": "201", "price": 2_100_000,
             "purchase_price_rial": 700_000, "basalam_pid": 2001,
             "basalam_price_toman": 100_000,
             "basalam_primary_toman": 100_000},
            {"title": "بی‌تطبیق", "dkp": "202", "price": 1,
             "purchase_price_rial": None, "basalam_pid": None,
             "basalam_price_toman": None, "basalam_primary_toman": None},
            {"title": "کش‌نشده", "dkp": "203", "price": 1,
             "purchase_price_rial": None, "basalam_pid": 2003,
             "basalam_price_toman": None, "basalam_primary_toman": None}]
        _a25 = _audit25(_rows25)
        assert len(_a25["groups"]["below_target"]) == 7, _a25
        assert len(_a25["groups"]["low_margin"]) == 7, _a25
        assert len(_a25["groups"]["too_high"]) == 1, _a25
        assert _a25["checked"] == 9 and _a25["unmapped"] == 1
        assert _a25["mapped_uncached"] == 1
        assert _a25["problem_total"] == 8
        _item25 = _a25["groups"]["below_target"][0]
        assert _item25["target_rial"] == 2_500_000, _item25
        from handlers.suggest import _group_view as _gv25
        from handlers.suggest import _overview_text as _ov25
        assert "۷ کالا زیر قیمت هدف" in _ov25(_a25, "تازه")
        _t25, _kb25 = _gv25(_a25, "below_target", 1, "تازه")
        assert "صفحه ۲ از ۲" in _t25 and _t25.count("قیمت فعلی") == 2
        assert "به هدف رسیده‌اند" in _ov25(
            _audit25([_rows25[8]]), "تازه")
        # Bale rendering of audit overview: no HTML leak.
        from utils import assert_no_html_leak as _leak25
        from utils import to_bale_markdown as _bale25
        _leak25(_bale25(_ov25(_a25, "تازه")))
        # Saturday digest weekly section; other days none.
        _weekly25 = {"start": "2026-12-12", "end": "2026-12-19",
                     "amount": 7000, "quantity": 7, "days": 7,
                     "prev_amount": 5000, "prev_quantity": 5,
                     "prev_days": 7, "top": []}
        _now25 = _dt25.now(_tz25)
        _sat25 = _rep25.daily_report_text(
            counts={"approved": 1}, baseline={"approved": 1},
            events=[], now=_now25, weekly=_weekly25)
        assert "فروش هفتگی" in _sat25 and "۷,۰۰۰ ریال" in _sat25
        assert "فروش هفتگی" not in _rep25.daily_report_text(
            counts={"approved": 1}, baseline={"approved": 1},
            events=[], now=_now25)
        check("extras cleanup v1.10.0", True,
              "reorder absent (buttons/guide/files), price-audit "
              "groups/pagination/empty + Bale render, no weekly job, "
              "Saturday digest weekly section only")
    except Exception as exc:
        import traceback as _tb25
        check("extras cleanup v1.10.0", False,
              " | ".join(_tb25.format_exc().strip().splitlines()[-3:])[:300])


    # 26. PROCUREMENT MARKING + NEWEST-FIRST v1.11.0: per-item and
    # whole-order marks survive refresh replace-all, role guard
    # (managers + Milad mark, strangers view-only), progress +
    # unprocured filter, PDF status/totals, lists newest->oldest.
    try:
        import tempfile as _tf26
        from types import SimpleNamespace as _NS26
        import db as _db26
        from handlers import orders as _ord26
        from handlers.access import can_mark_procurement as _can26
        import reports as _rep26
        with _tf26.TemporaryDirectory() as _td26:
            _path26 = f"{_td26}/t.db"
            await _db26.init_db(_path26)
            # Three ship orders, oldest..newest by created_at.
            for _oid, _created in (("111", "2026-12-17 10:00"),
                                   ("222", "2026-12-18 10:00"),
                                   ("333", "2026-12-19 10:00")):
                await _db26.upsert_order(_path26, {
                    "order_id": _oid, "status": "awaiting_shipment",
                    "amount": 3000, "quantity": 2, "item_count": 2,
                    "order_created_at": _created,
                    "product_title": "کالا"})
                await _db26.replace_order_items(_path26, _oid, [
                    {"order_item_id": f"{_oid}1",
                     "product_variant_id": "9001",
                     "product_title": "دستبند عقیق", "quantity": 1,
                     "unit_price": 1000, "amount": 1000,
                     "status": "awaiting_shipment"},
                    {"order_item_id": f"{_oid}2",
                     "product_variant_id": "9002",
                     "product_title": "گردنبند یشم", "quantity": 1,
                     "unit_price": 2000, "amount": 2000,
                     "status": "awaiting_shipment"}])
            # Newest first everywhere.
            _rows26 = await _db26.list_orders(
                _path26, source="digikala",
                statuses=_ord26.SHIP_STATUSES)
            assert [r["order_id"] for r in _rows26] == \
                ["333", "222", "111"], _rows26
            assert all(r["proc_done"] == 0 and r["proc_total"] == 2
                       for r in _rows26), _rows26
            # Mark one item of the newest order (Milad).
            _items26 = await _db26.list_order_items(_path26, "333")
            assert not _items26[0].get("procured_at")
            await _db26.set_item_procurement(
                _path26, "333", _items26[0], True,
                "bale", __import__('admins').STOCK_USERS[0][1], "میلاد")
            # Refresh replace-all must NOT wipe the mark.
            await _db26.replace_order_items(_path26, "333", [
                {"order_item_id": "3331", "product_variant_id": "9001",
                 "product_title": "دستبند عقیق", "quantity": 1,
                 "unit_price": 1000, "amount": 1000,
                 "status": "awaiting_shipment"},
                {"order_item_id": "3332", "product_variant_id": "9002",
                 "product_title": "گردنبند یشم", "quantity": 1,
                 "unit_price": 2000, "amount": 2000,
                 "status": "awaiting_shipment"}])
            _items26 = await _db26.list_order_items(_path26, "333")
            assert _items26[0]["procured_at"], _items26
            assert _items26[0]["procured_by_name"] == "میلاد"
            assert not _items26[1].get("procured_at")
            # Progress + unprocured filter + summary counts.
            _rows26 = await _db26.list_orders(
                _path26, source="digikala",
                statuses=_ord26.SHIP_STATUSES)
            assert (_rows26[0]["proc_done"],
                    _rows26[0]["proc_total"]) == (1, 2), _rows26[0]
            assert "تأمین: ۱ از ۲ قلم" in _ord26._order_line(
                _rows26[0], "ship")
            # Whole-order mark for 222 -> leaves unprocured filter.
            assert await _db26.set_order_procurement(
                _path26, "222", True, "bale", __import__('admins').ADMIN_CHATS[2][1],
                "حیدر") == 2
            _un26 = await _db26.list_orders(
                _path26, source="digikala",
                statuses=_ord26.SHIP_STATUSES, unprocured_only=True)
            assert [r["order_id"] for r in _un26] == ["333", "111"], _un26
            _sum26 = await _db26.orders_summary(_path26)
            assert _sum26["groups"]["unproc"] == 3, _sum26
            assert _sum26["group_orders"]["unproc"] == 2, _sum26
            # Unmark whole order again.
            await _db26.set_order_procurement(
                _path26, "222", False, "bale", __import__('admins').ADMIN_CHATS[2][1], "حیدر")
            _un26 = await _db26.list_orders(
                _path26, source="digikala",
                statuses=_ord26.SHIP_STATUSES, unprocured_only=True)
            assert [r["order_id"] for r in _un26] == \
                ["333", "222", "111"], _un26
            # Digest numbers.
            _dig26 = await _db26.procurement_digest(
                _path26, "2000-01-01 00:00", _ord26.SHIP_STATUSES)
            assert _dig26 == {"marked_24h": 1, "unprocured_items": 5,
                              "unprocured_orders": 3}, _dig26
            # PDF: status column stats + unprocured totals, newest
            # order first in the document order list.
            _open26 = await _db26.list_open_orders_with_items(
                _path26, _ord26.SHIP_STATUSES)
            assert [o["order_id"] for o in _open26] == \
                ["333", "222", "111"]
            for _o in _open26:
                for _i in _o["items"]:
                    _i["purchase_price_rial"] = 700
            _pdf26, _stats26 = _rep26.build_open_orders_pdf(_open26)
            assert _pdf26[:4] == b"%PDF"
            assert _stats26["procured_items"] == 1, _stats26
            assert _stats26["unprocured_items"] == 5, _stats26
            assert _stats26["unprocured_purchase_total"] == 3500
            assert _stats26["unprocured_sale_total"] == 8000, _stats26
            # v1.12.0 split: mixed order 333 in both sections with
            # only that state's items; separate PDFs likewise.
            _un_o, _pr_o = _rep26.split_orders_by_procurement(_open26)
            assert [o["order_id"] for o in _un_o] == ["333", "222", "111"]
            assert [o["order_id"] for o in _pr_o] == ["333"]
            assert len(_un_o[0]["items"]) == 1
            assert not _un_o[0]["items"][0].get("procured_at")
            assert len(_pr_o[0]["items"]) == 1
            assert _pr_o[0]["items"][0].get("procured_at")
            assert _un_o[0]["amount"] == 2000 and _pr_o[0]["amount"] == 1000
            _pdfu, _statsu = _rep26.build_procurement_pdf(_open26, False)
            assert _pdfu[:4] == b"%PDF"
            assert (_statsu["orders"], _statsu["items"]) == (3, 5), _statsu
            assert _statsu["grand_total"] == 8000, _statsu
            assert _statsu["grand_purchase_total"] == 3500, _statsu
            assert _statsu["pages"] == 4, _statsu  # summary+3 orders
            _pdfp, _statsp = _rep26.build_procurement_pdf(_open26, True)
            assert (_statsp["orders"], _statsp["items"]) == (1, 1), _statsp
            assert _statsp["grand_total"] == 1000, _statsp
            assert _statsp["grand_purchase_total"] == 700, _statsp
            assert _statsp["pages"] == 2, _statsp  # summary+1 order
            # Open PDF pages: summary + divider + 3 unproc orders
            # + divider + 1 proc order.
            assert _stats26["pages"] == 7, _stats26
            assert _stats26["procured_orders"] == 1
            assert _stats26["unprocured_orders"] == 3
            # Buttons + callbacks + empty-state text.
            import inspect as _insp26
            _src26 = _insp26.getsource(_ord26.orders_callback)
            assert "orders:pdf:unproc" in _src26
            assert "orders:pdf:proc" in _src26
            assert "در سفارش‌های باز نیست" in _insp26.getsource(
                _ord26._send_open_orders_pdf)
        # Role guard: managers + Milad mark; stranger cannot.
        def _upd26(chat_id):
            return _NS26(effective_chat=_NS26(id=chat_id),
                         effective_user=_NS26(id=chat_id),
                         callback_query=None)
        _ctx_bale = _NS26(bot_data={"platform": "bale"})
        _ctx_tg = _NS26(bot_data={"platform": "telegram"})
        assert _can26(_upd26(__import__('admins').STOCK_USERS[0][1]), _ctx_bale)  # Milad
        assert _can26(_upd26(__import__('admins').ADMIN_CHATS[2][1]), _ctx_bale)  # Heydar
        assert _can26(_upd26(__import__('admins').ADMIN_CHATS[0][1]), _ctx_tg)    # owner TG
        assert not _can26(_upd26(999999999), _ctx_bale)  # stranger
        # Detail keyboard: whole-order button primary + per-item.
        _kb26 = _ord26._detail_keyboard(
            "ship", 0, "333",
            [{"product_title": "دستبند عقیق",
              "procured_at": "2026-12-20 01:00"},
             {"product_title": "گردنبند یشم", "procured_at": None}],
            restricted=True, can_mark=True, proc_done=1, proc_total=2)
        _cbs26 = [b.callback_data for r in _kb26.inline_keyboard
                  for b in r]
        assert "orders:procall:333:1" in _cbs26, _cbs26
        assert "orders:proc:333:0" in _cbs26
        assert "orders:proc:333:1" in _cbs26
        _labels26 = [b.text for r in _kb26.inline_keyboard for b in r]
        assert any("کل سفارش تأمین شد" in x for x in _labels26)
        # View-only stranger: no marking buttons.
        _kb26b = _ord26._detail_keyboard(
            "ship", 0, "333",
            [{"product_title": "دستبند عقیق", "procured_at": None}],
            restricted=True, can_mark=False, proc_done=0, proc_total=1)
        assert not any((b.callback_data or "").startswith(
            ("orders:proc:", "orders:procall:"))
            for r in _kb26b.inline_keyboard for b in r)
        check("procurement + newest-first v1.11.0/v1.12.0 split PDFs", True,
              "per-item/whole-order marks survive refresh, role "
              "guard Milad+managers, progress/filter/summary, PDF "
              "status+unprocured totals, newest->oldest lists+PDF, "
              "v1.12.0 mixed order in both sections, separate "
              "procured/unprocured PDFs subset totals/pages, buttons")
    except Exception as exc:
        import traceback as _tb26
        check("procurement + newest-first v1.11.0/v1.12.0 split PDFs", False,
              " | ".join(_tb26.format_exc().strip().splitlines()[-3:])[:300])


    # 27. READABILITY v1.13.0: buyer questions redesign + long-text
    # rules everywhere (blocks, word-boundary truncation, counts
    # over ALL, bidi isolates, message-length guard).
    try:
        from handlers import buyer_questions as _bq27
        from handlers.format import (DIVIDER as _DIV27,
                                     MAX_MESSAGE_CHARS as _MAX27,
                                     page_text as _pt27,
                                     truncate_words as _tw27)
        from utils import to_bale_markdown as _bale27
        _long_title = ("دستبند زنانه و مردانه سنگ آونتورین سنگستوون "
                       "مدل AV01 بسته سه عددی")
        _long_q = ("سلام این دستبند اصل هست؟ سایزش چقدره و رنگش ثابت "
                   "می‌مونه یا نه؟ برای مچ هفده سانتی مناسبه؟")
        _rows27 = [{"question_id": str(i),
                    "product_title": _long_title,
                    "question": _long_q,
                    "status": "unanswered" if i % 2 else "answered",
                    "dkp": "23188873",
                    "created_at": "2026-12-19 10:00"}
                   for i in range(1, 13)]
        _sorted27 = _bq27._sorted(_rows27)
        assert _sorted27[0]["status"] == "unanswered"
        assert _sorted27[0]["question_id"] == "11", _sorted27[0]
        _list27 = _bq27._list_text(_sorted27[:5], 0, 3, "تازه",
                                   total_all=12, unanswered_all=6)
        assert "۶ سوال بی‌پاسخ" in _list27 and "از ۱۲ سوال" in _list27
        assert _long_title.split("مدل")[0].strip() in _list27
        assert "\n\n" in _list27  # blank-line block separators
        assert "صفحه ۱ از ۳ — مجموع ۱۲" in _list27
        assert "\u2066AV01\u2069" in _list27  # bidi isolate
        assert "\u2066AV01\u2069" in _bale27(_list27)  # survives Bale
        assert len(_list27) < _MAX27
        _kb27 = _bq27._list_keyboard(_sorted27[:5], 0, True)
        _labels27 = [b.text for r in _kb27.inline_keyboard for b in r]
        assert _labels27[0].startswith("❓ سوال ۱ — "), _labels27[0]
        assert _long_q[:20] not in _labels27[0]  # no crammed question
        _detail27 = _bq27._detail_text(_sorted27[0], "تازه")
        for _sec in ("🛍 کالا", "💬 متن سوال", "📌 وضعیت و تاریخ",
                     "✍️ پیش‌نویس‌های پاسخ", _DIV27,
                     "مشاهده در دیجی‌کالا", "DKP-23188873"):
            assert _sec in _detail27, _sec
        assert _long_q in _detail27  # full question, no 300-char cut
        assert len(_detail27) < _MAX27
        # Word-boundary truncation: never ends mid-word.
        _tr27 = _tw27(_long_title, 20)
        assert _tr27.endswith("…") and _long_title.startswith(
            _tr27[:-1]) and _long_title[len(_tr27) - 1] == " ", _tr27
        assert _pt27(2, 10, 47) == "صفحه ۲ از ۱۰ — مجموع ۴۷"
        # Orders/products/analytics/digest blocks + length guard.
        from handlers import orders as _ord27
        _oline27 = _ord27._order_line(
            {"order_id": "123", "amount": 1000000, "item_count": 3,
             "proc_total": 3, "proc_done": 1,
             "ship_deadline": "2026-12-22"}, "ship")
        assert _oline27.count("\n") >= 3 and "• مبلغ:" in _oline27
        from reports import daily_report_text as _digest27
        from datetime import datetime as _dt27
        from utils import TEHRAN_TZ as _tz27
        _ev27 = [{"old_status": None, "new_status": "in_review",
                  "title": _long_title, "dkp": str(1000 + i)}
                 for i in range(60)]
        _txt27 = _digest27(
            counts={"approved": 320, "in_review": 340},
            baseline={"approved": 316, "in_review": 283},
            events=_ev27, now=_dt27.now(_tz27))
        assert len(_txt27) <= _MAX27, len(_txt27)
        assert "DKP-" not in _txt27 and _long_title[:20] not in _txt27, _txt27
        check("readability v1.13.0", True,
              "questions blocks/counts/buttons/detail sections, "
              "word-boundary truncation, bidi isolates survive Bale, "
              "order blocks, digest divider+length guard")
    except Exception as exc:
        import traceback as _tb27
        check("readability v1.13.0", False,
              " | ".join(_tb27.format_exc().strip().splitlines()[-3:])[:300])

    # 28. PROCUREMENT COLORS + BUTTON PRIORITY v1.13.1: red
    # unprocured / green procured PDF titles, تأمین‌شده‌ها filter,
    # procurement state on every order detail button.
    try:
        import tempfile as _tf28
        import db as _db28
        from handlers import orders as _ord28
        import reports as _rep28
        # Button state labels: none / all / mixed.
        assert _ord28._procurement_state_label(
            {"proc_total": 3, "proc_done": 0}) == "⏳ تأمین‌نشده"
        assert _ord28._procurement_state_label(
            {"proc_total": 3, "proc_done": 3}) == "✅ تأمین‌شده"
        assert _ord28._procurement_state_label(
            {"proc_total": 5, "proc_done": 2}) == "◐ ناقص (۲ از ۵)"
        _rows28 = [
            {"order_id": "901", "proc_total": 2, "proc_done": 0},
            {"order_id": "902", "proc_total": 2, "proc_done": 2},
            {"order_id": "903", "proc_total": 5, "proc_done": 2}]
        for _restr28 in (False, True):
            _kb28 = _ord28._list_keyboard(
                _rows28, 0, False, 1, "ship",
                {"unproc": (2, 1), "procdone": (4, 2),
                 "ship": (9, 3), "all": (9, 3), "proc": (0, 0),
                 "return": (0, 0), "cancel": (0, 0)},
                restricted=_restr28)
            _det28 = [b.text for r in _kb28.inline_keyboard for b in r
                      if (b.callback_data or "").startswith(
                          "orders:detail:")]
            assert _det28 == [
                "جزئیات 901 — ⏳ تأمین‌نشده",
                "جزئیات 902 — ✅ تأمین‌شده",
                "جزئیات 903 — ◐ ناقص (۲ از ۵)"], _det28
        assert _ord28.RESTRICTED_FILTERS == (
            "ship", "unproc", "procdone")
        # تأمین‌شده‌ها filter + summary counts on a fixture DB.
        with _tf28.TemporaryDirectory() as _td28:
            _path28 = f"{_td28}/t.db"
            await _db28.init_db(_path28)
            for _oid, _created in (("111", "2026-12-17 10:00"),
                                   ("222", "2026-12-18 10:00"),
                                   ("333", "2026-12-19 10:00")):
                await _db28.upsert_order(_path28, {
                    "order_id": _oid, "status": "awaiting_shipment",
                    "amount": 3000, "quantity": 2, "item_count": 2,
                    "order_created_at": _created,
                    "product_title": "کالا"})
                await _db28.replace_order_items(_path28, _oid, [
                    {"order_item_id": f"{_oid}1",
                     "product_variant_id": "9001",
                     "product_title": "دستبند عقیق", "quantity": 1,
                     "unit_price": 1000, "amount": 1000,
                     "status": "awaiting_shipment"},
                    {"order_item_id": f"{_oid}2",
                     "product_variant_id": "9002",
                     "product_title": "گردنبند یشم", "quantity": 1,
                     "unit_price": 2000, "amount": 2000,
                     "status": "awaiting_shipment"}])
            _it28 = await _db28.list_order_items(_path28, "333")
            await _db28.set_item_procurement(
                _path28, "333", _it28[0], True, "bale", __import__('admins').STOCK_USERS[0][1],
                "میلاد")
            await _db28.set_order_procurement(
                _path28, "222", True, "bale", __import__('admins').ADMIN_CHATS[2][1], "حیدر")
            _pd28 = await _db28.list_orders(
                _path28, source="digikala",
                statuses=_ord28.SHIP_STATUSES, procured_only=True)
            assert [r["order_id"] for r in _pd28] == ["333", "222"], _pd28
            assert (_pd28[0]["proc_done"], _pd28[0]["proc_total"]) == (1, 2)
            assert "تأمین: ۱ از ۲ قلم" in _ord28._order_line(
                _pd28[0], "procdone")
            _sum28 = await _db28.orders_summary(_path28)
            assert _sum28["groups"]["procdone"] == 3, _sum28
            assert _sum28["group_orders"]["procdone"] == 2, _sum28
            assert _sum28["groups"]["unproc"] == 3, _sum28
            # PDF title colours: red/green operators in the bytes.
            _open28 = await _db28.list_open_orders_with_items(
                _path28, _ord28.SHIP_STATUSES)
            for _o in _open28:
                for _i in _o["items"]:
                    _i["purchase_price_rial"] = 700
            def _rgb28(hexcolor):
                h = hexcolor.lstrip("#")
                return tuple(int(h[i:i + 2], 16) / 255
                             for i in (0, 2, 4))
            def _has_color28(pdf, hexcolor):
                # ReportLab content streams are ASCII85+Flate;
                # decode them and compare `r g b rg` operators.
                import base64 as _b64_28
                import re as _re28
                import zlib as _z28
                blob = b""
                for _m in _re28.finditer(
                        rb"stream\r?\n(.*?)endstream", pdf, _re28.S):
                    _raw = _m.group(1).strip()
                    try:
                        blob += _z28.decompress(
                            _b64_28.a85decode(_raw, adobe=True))
                    except Exception:
                        try:
                            blob += _z28.decompress(_raw)
                        except Exception:
                            pass
                want = _rgb28(hexcolor)
                for _m in _re28.finditer(
                        rb"([\d.]+) ([\d.]+) ([\d.]+) rg", blob):
                    got = tuple(float(_m.group(i)) for i in (1, 2, 3))
                    if all(abs(a - b) < 0.01
                           for a, b in zip(got, want)):
                        return True
                return False
            _pdf28, _st28 = _rep28.build_open_orders_pdf(_open28)
            assert _has_color28(_pdf28, _rep28.UNPROCURED_COLOR), \
                "red unprocured title missing"
            assert _has_color28(_pdf28, _rep28.PROCURED_COLOR), \
                "green procured title missing"
            assert _has_color28(_pdf28,
                                _rep28.UNPROCURED_ORDER_COLOR)
            assert _has_color28(_pdf28, _rep28.PROCURED_ORDER_COLOR)
            _pdfu28, _ = _rep28.build_procurement_pdf(_open28, False)
            assert _has_color28(_pdfu28, _rep28.UNPROCURED_COLOR)
            assert not _has_color28(_pdfu28, _rep28.PROCURED_COLOR)
            _pdfp28, _ = _rep28.build_procurement_pdf(_open28, True)
            assert _has_color28(_pdfp28, _rep28.PROCURED_COLOR)
            assert not _has_color28(_pdfp28, _rep28.UNPROCURED_COLOR)
        check("procurement colors + priority v1.13.1", True,
              "red/green PDF titles+tints, تأمین‌شده‌ها filter/"
              "summary, detail-button states none/all/mixed both "
              "roles, restricted filters")
    except Exception as exc:
        import traceback as _tb28
        check("procurement colors + priority v1.13.1", False,
              " | ".join(_tb28.format_exc().strip().splitlines()[-3:])[:300])

    # 29. MATCH SUGGESTIONS (v1.14.0/v1.14.1): suggestions inside
    # each unmatched product's detail, NO «مبهم‌ها» section,
    # javaheri_masih only, pick -> existing confirm flow (vendor
    # guard + explicit conflict move), managers only.
    try:
        import tempfile as _tf29
        import time as _time29
        from types import SimpleNamespace as _SN29
        import aiosqlite as _aio29
        from db import init_db as _init29
        from handlers import menu as _menu29
        from handlers import products as _prod29
        from match_suggest import (
            CandidateIndex as _Idx29,
            candidate_reason as _reason29,
            get_match_candidates as _cands29,
            is_javaheri_masih as _isjv29,
            refresh_match_candidates as _refresh29,
            seed_basalam_catalog as _seed29,
        )
        assert "مبهم‌ها" not in _menu29.GUIDE_TEXT
        assert "پیشنهادهای تطبیق" in _menu29.GUIDE_TEXT
        # Pure scoring fixtures: similar titles rank first, a
        # glued model code matches, unrelated titles get nothing.
        _fix29 = [
            {"pid": 11, "title": "دستبند مرجان سرخ دفرمه کشی"},
            {"pid": 12, "title": "دستبند مرجان سرخ دفرمه کشویی"},
            {"pid": 13, "title": "نگین یاقوت سرخ کدya12"},
            {"pid": 14, "title": "تسبیح شاه مقصود اصل"},
            {"pid": 15, "title": "دستبند مرجان سرخ دفرمه کشی",
             "vendor": "someone_else"},
        ]
        assert _isjv29({"vendor": "javaheri_masih"})
        assert _isjv29({"vendor_id": 363394})
        assert not _isjv29({"vendor": "someone_else"})
        assert not _isjv29({"vendor_id": 999})
        _idx29 = _Idx29(_fix29)
        _s29 = _idx29.suggest("دستبند مرجان سرخ دفرمه مدل MD094")
        assert [c["pid"] for c in _s29][:2] == [11, 12], _s29
        assert 15 not in [c["pid"] for c in _idx29.suggest(
            "دستبند مرجان سرخ دفرمه کشی")]
        assert _idx29.suggest("نگین یاقوت مصنوعی مدل ya12")[0]["pid"] == 13
        assert _idx29.suggest("گواشا سنگی ماساژ صورت") == []
        assert "هم‌قدرت" in _reason29(
            {"holder_key": None},
            [{"score": 0.60}, {"score": 0.58}])
        assert "جابه‌جایی" in _reason29(
            {"holder_key": "d1"}, [{"score": 0.60}])
        # Probability display: monotonic, conservative, capped.
        from match_suggest import match_probability as _prob29
        assert _prob29(0.35) == 30 and _prob29(0.7) == 59
        assert _prob29(1.0) == 85 and _prob29(1.5) == 95
        assert _prob29(0.4) < _prob29(0.6) < _prob29(0.9)
        _old_db29 = settings.database_path
        with _tf29.TemporaryDirectory() as _td29:
            _db29 = os.path.join(_td29, "ambig.db")
            settings.database_path = _db29
            try:
                await _init29(_db29)
                # Expected seed size is derived from the seed file
                # itself (javaheri_masih rows only); a hardcoded
                # count breaks the start whenever the catalog grows.
                _seed_rows29 = json.loads(
                    (Path(__file__).resolve().parent
                     / "basalam_catalog.json").read_text(
                         encoding="utf-8"))
                _expected29 = sum(
                    1 for _r29 in _seed_rows29
                    if _r29.get("pid") and _isjv29(_r29))
                assert _expected29 > 0
                assert await _seed29(_db29) == _expected29
                async with _aio29.connect(_db29) as _c29:
                    await _c29.execute("DELETE FROM digikala_catalog")
                    await _c29.executemany(
                        "INSERT INTO digikala_catalog(product_key, dkp,"
                        " title, panel_status, basalam_pid, not_in_panel)"
                        " VALUES(?,?,?,?,?,0)",
                        [("d1001", "1001",
                          "دستبند مرجان سرخ دفرمه مدل MD094",
                          "approved", None),
                         ("d1002", "1002", "گواشا سنگی ماساژ صورت",
                          "approved", None),
                         ("d1003", "1003", "دستبند مرجان سرخ دفرمه",
                          "approved", 11)])
                    await _c29.execute("DELETE FROM basalam_catalog")
                    await _c29.executemany(
                        "INSERT INTO basalam_catalog(pid, title,"
                        " price_toman, original_price_toman, stock,"
                        " photo_url) VALUES(?,?,?,?,?,?)",
                        [(11, "دستبند مرجان سرخ دفرمه کشی", 100000,
                          120000, 5, "https://example.invalid/11.jpg"),
                         (12, "دستبند مرجان سرخ دفرمه کشویی", 90000,
                          90000, 0, "")])
                    # Foreign-shop row in DB: never a candidate.
                    await _c29.execute(
                        "INSERT INTO basalam_catalog(pid, title,"
                        " price_toman, original_price_toman, stock,"
                        " photo_url, vendor) VALUES(15,"
                        " 'دستبند مرجان سرخ دفرمه کشی', 1, 1, 9, '',"
                        " 'someone_else')")
                    await _c29.commit()
                _res29 = await _refresh29(_db29)
                assert _res29["unmatched"] == 2, _res29
                assert _res29["with_candidates"] == 1, _res29
                _cands_d1001 = await _cands29(_db29, "d1001")
                assert [c["pid"] for c in _cands_d1001] == [11, 12]
                # pid 11 is held by d1003 — reason must say so.
                assert _cands_d1001[0]["holder_key"] == "d1003"
                assert "جابه‌جایی" in _reason29(
                    _cands_d1001[0], _cands_d1001)
                assert await _cands29(_db29, "d1002") == []
                _next_p29 = {"product_key": "d1001", "dkp": "1001",
                             "title": "دستبند مرجان سرخ دفرمه مدل MD094",
                             "panel_status": "approved",
                             "basalam_pid": None}
                # Candidates inside a product: score descending,
                # foreign-shop pid 15 excluded.
                assert 15 not in [c["pid"] for c in _cands_d1001]
                _scores29 = [c["score"] for c in _cands_d1001]
                assert _scores29 == sorted(_scores29, reverse=True)
                # Views: full titles, Toman, stock, link, reason;
                # no-candidate product says so plainly.
                _t0_29 = _time29.perf_counter()
                _text29, _kb29, _ = await _prod29._suggest_view(_next_p29)
                _ms29 = (_time29.perf_counter() - _t0_29) * 1000
                assert _ms29 < 500, _ms29
                for _frag29 in ("دستبند مرجان سرخ دفرمه کشی",
                                "تومان", "مشاهده در باسلام", "چرا مبهم است",
                                "فقط پیشنهادند", "احتمال تطبیق", "٪"):
                    assert _frag29 in _text29, _frag29
                _cbs29 = [b.callback_data or "" for r in _kb29.inline_keyboard
                          for b in r]
                assert "products:pick:d1001:11" in _cbs29, _cbs29
                assert not any("amb" in c for c in _cbs29), _cbs29
                _none29 = {"product_key": "d1002", "dkp": "1002",
                           "title": "گواشا سنگی ماساژ صورت",
                           "panel_status": "approved",
                           "basalam_pid": None}
                _text29b, _kb29b, _ = await _prod29._suggest_view(_none29)
                assert "گزینه قابل اعتمادی" in _text29b, _text29b
                _cbs29b = [b.callback_data or ""
                           for r in _kb29b.inline_keyboard for b in r]
                assert any(c.startswith("products:link:")
                           for c in _cbs29b), _cbs29b
                # Home has NO «مبهم‌ها» entry (seller correction).
                _home29, _home_kb29 = await _prod29._home_view()
                _hcbs29 = [b.callback_data or ""
                           for r in _home_kb29.inline_keyboard for b in r]
                assert "products:ambig" not in _hcbs29, _hcbs29
                _htexts29 = [b.text for r in _home_kb29.inline_keyboard
                             for b in r]
                assert not any("مبهم" in t for t in _htexts29), _htexts29
                # Detail of an unmatched product offers suggestions.
                _det29, _det_kb29 = await _prod29._detail_view(
                    _next_p29, "approved", 0, "unmatched")
                _dcbs29 = [b.callback_data or ""
                           for r in _det_kb29.inline_keyboard for b in r]
                assert "products:suggest:d1001" in _dcbs29, _dcbs29

                class _Msg29:
                    def __init__(self):
                        self.texts = []
                        self.edits = []
                        self.photos = []
                        self.photo = None
                        self.text = ""
                        self.chat = _SN29(id=__import__('admins').ADMIN_CHATS[0][1])
                    async def reply_text(self, text, **kwargs):
                        self.texts.append(text)
                    async def reply_photo(self, photo, caption=None, **kwargs):
                        self.photos.append(caption or "")
                    async def reply_media_group(self, media, **kwargs):
                        self.photos.append("media-group")
                    async def edit_message_text(self, text, **kwargs):
                        self.edits.append(text)
                    async def delete(self):
                        return None

                class _Query29:
                    def __init__(self, data, msg, uid=__import__('admins').ADMIN_CHATS[0][1]):
                        self.data = data
                        self.message = msg
                        self.from_user = _SN29(id=uid)
                    async def answer(self, *a, **k):
                        return None
                    async def edit_message_text(self, text, **kwargs):
                        self.message.edits.append(text)

                def _upd29(msg=None, query=None, uid=__import__('admins').ADMIN_CHATS[0][1]):
                    return _SN29(message=msg, callback_query=query,
                                 effective_user=_SN29(id=uid),
                                 effective_chat=_SN29(id=uid))

                _ctx29 = _SN29(bot_data={"platform": "telegram"},
                               args=[], user_data={})
                # Non-manager (incl. Milad's Bale chat): refused.
                for _uid29, _plat29 in ((999999, "telegram"),
                                        (__import__('admins').STOCK_USERS[0][1], "bale")):
                    _m29 = _Msg29()
                    _q29 = _Query29("products:suggest:d1001", _m29, uid=_uid29)
                    await _prod29.products_callback(
                        _upd29(query=_q29, uid=_uid29),
                        _SN29(bot_data={"platform": _plat29},
                              args=[], user_data={}))
                    assert _m29.texts and "برای شما فعال نیست" in _m29.texts[0], \
                        _m29.texts
                # Old «مبهم‌ها» button: polite removed answer.
                _m29 = _Msg29()
                _q29 = _Query29("products:ambig", _m29)
                await _prod29.products_callback(_upd29(query=_q29), _ctx29)
                assert any("حذف شد" in t for t in _m29.texts), _m29.texts
                # Pick with a foreign shop: vendor guard, no match.
                _orig_fetch29 = _prod29.fetch_product
                async def _other29(pid):
                    return {"basalam_pid": pid, "title": "کالای دیگر",
                            "vendor_id": "someone_else",
                            "vendor_name": "دیگر", "price_toman": 1000,
                            "primary_price_toman": 1000, "stock": 1,
                            "is_available": 1, "photo_url": ""}
                _prod29.fetch_product = _other29
                try:
                    _m29 = _Msg29()
                    _q29 = _Query29("products:pick:d1001:12", _m29)
                    _ret29 = await _prod29.products_pick_entry(
                        _upd29(query=_q29), _ctx29)
                finally:
                    _prod29.fetch_product = _orig_fetch29
                assert _ret29 == _prod29.ConversationHandler.END
                assert any("نه جواهری مسیح" in t for t in _m29.texts), _m29.texts
                # Pick the held pid: conflict card; duplicate recorded
                # only on the explicit tap, never transferred.
                async def _good29(pid):
                    return {"basalam_pid": pid,
                            "title": "دستبند مرجان سرخ دفرمه کشی",
                            "vendor_id": "javaheri_masih",
                            "vendor_name": "جواهری مسیح",
                            "price_toman": 100000,
                            "primary_price_toman": 120000, "stock": 5,
                            "is_available": 1, "photo_url": ""}
                _prod29.fetch_product = _good29
                try:
                    _m29 = _Msg29()
                    _q29 = _Query29("products:pick:d1001:11", _m29)
                    _ret29 = await _prod29.products_pick_entry(
                        _upd29(query=_q29), _ctx29)
                finally:
                    _prod29.fetch_product = _orig_fetch29
                assert _ret29 == _prod29.WAIT_CONFIRM, _m29.texts
                assert any("قبلاً تطبیق دارد" in t for t in _m29.texts), _m29.texts
                from db import get_catalog_product as _get29
                assert (await _get29(_db29, "d1001"))["basalam_pid"] is None
                assert (await _get29(_db29, "d1003"))["basalam_pid"] == 11
                # v1.14.2: NO transfer — duplicate case recorded,
                # holder keeps pid, claimant marked pending.
                _m29 = _Msg29()
                _q29 = _Query29("products:dup:11", _m29)
                _ret29 = await _prod29.products_dup(
                    _upd29(query=_q29), _ctx29)
                assert _ret29 == _prod29.ConversationHandler.END
                assert _m29.edits and "در تکراری‌ها ثبت شد" in _m29.edits[0], _m29.edits
                assert (await _get29(_db29, "d1001"))["basalam_pid"] is None
                assert (await _get29(_db29, "d1003"))["basalam_pid"] == 11
                from db import get_duplicate_case_for_product as _dup29
                _case29 = await _dup29(_db29, "d1001")
                assert _case29 and _case29["basalam_pid"] == 11 \
                    and _case29["holder_dkp"] == "1003", _case29
            finally:
                settings.database_path = _old_db29
        check("match suggestions v1.14.1", True,
              "candidates in product detail only, no ambig section, "
              "javaheri_masih only (foreign excluded), holder/close "
              "reasons, pick via existing confirm (vendor guard, "
              "duplicate recorded, no transfer), non-manager/Milad refused, <500ms")
    except Exception as exc:
        import traceback as _tb29
        check("match suggestions v1.14.1", False,
              " | ".join(_tb29.format_exc().strip().splitlines()[-3:])[:300])

    # 30. MAPPING RECONCILIATION (v1.14.2): seed is authoritative,
    # stale duplicate rows are deleted, catalog agrees with map,
    # final manual match survives, superseded manual row does not.
    try:
        import json as _json30
        import sqlite3 as _sq30
        import tempfile as _tf30
        from pathlib import Path as _P30
        from db import reconcile_catalog_map as _rec30
        with _tf30.TemporaryDirectory() as _td30:
            _db30 = str(_P30(_td30) / "t.db")
            _seed30 = _P30(_td30) / "seed.json"
            _seed30.write_text(_json30.dumps([
                {"dkp": "1001", "basalam_pid": 11, "title": "a"},
                {"dkp": "1002", "basalam_pid": 22, "title": "b"}]),
                encoding="utf-8")
            _c30 = _sq30.connect(_db30)
            _c30.executescript(
                "CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY,"
                " basalam_pid INTEGER NOT NULL, title TEXT);"
                "CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,"
                " dkp TEXT, draft_id INTEGER, title TEXT,"
                " panel_status TEXT, basalam_pid INTEGER,"
                " not_in_panel INTEGER NOT NULL DEFAULT 0);"
                "CREATE TABLE manual_matches(id INTEGER PRIMARY KEY,"
                " product_key TEXT, dkp TEXT, draft_id INTEGER,"
                " basalam_pid INTEGER, matched_at TEXT,"
                " matched_by_platform TEXT, matched_by_chat_id INTEGER,"
                " source TEXT, moved_from_product_key TEXT,"
                " moved_from_dkp TEXT);"
                "INSERT INTO basalam_map VALUES('1001',11,'a'),"
                "('1009',11,'stale duplicate loser'),('1003',33,'manual'),"
                "('1004',44,'superseded manual');"
                "INSERT INTO digikala_catalog VALUES"
                "('d1001','1001',NULL,'a','approved',NULL,0),"
                "('d1002','1002',NULL,'b','needs_edit',999,0),"
                "('d1003','1003',NULL,'c','approved',NULL,0),"
                "('d1004','1004',NULL,'d','approved',44,0);"
                "INSERT INTO manual_matches(id,product_key,dkp,basalam_pid)"
                " VALUES(1,'d1004','1004',44),(2,'d1003','1003',33),"
                "(3,'d1005','1005',44);")
            _c30.commit(); _c30.close()
            _r30 = await _rec30(_db30, seed_path=str(_seed30))
            _c30 = _sq30.connect(_db30)
            _map30 = dict(_c30.execute(
                "SELECT dkp,basalam_pid FROM basalam_map"))
            _cat30 = dict(_c30.execute(
                "SELECT dkp,basalam_pid FROM digikala_catalog"))
            _c30.close()
            assert _map30 == {"1001": 11, "1002": 22, "1003": 33}, _map30
            assert _cat30 == {"1001": 11, "1002": 22,
                              "1003": 33, "1004": None}, _cat30
            assert _r30["removed_stale"] == 2, _r30
        check("mapping reconciliation v1.14.2", True,
              "stale duplicate seed rows deleted, catalog=map, "
              "final manual preserved, superseded removed")
    except Exception as exc:
        import traceback as _tb30
        check("mapping reconciliation v1.14.2", False,
              " | ".join(_tb30.format_exc().strip().splitlines()[-3:])[:300])

    # 31. PRICE-AUDIT TARGET RULE v1.15.1: target on purchase only,
    # weekly 5% ramp gap/weeks, AV01/onakit excluded, pricing_ramp
    # read (mismatched pid ignored), old below_floor alias, Bale safe.
    try:
        import time as _time31
        from pricing import audit_prices as _audit31
        from pricing import target_sale_rial as _target31
        from pricing import weeks_remaining as _weeks31
        # Both branches: fixed-cost branch wins for small purchase,
        # 2.43x wins for large; ceil to 100 Rial.
        assert _target31(700_000) == 2_053_600, _target31(700_000)
        assert _target31(4_761_400) == 11_570_300, _target31(4_761_400)
        assert _weeks31(1_000_000, 2_500_000) == 19
        assert _weeks31(2_500_000, 2_500_000) == 0
        _rows31 = [
            {"product_id": "11", "title": "زیر هدف", "dkp": "300",
             "price": 1_000_000, "purchase_price_rial": 900_000,
             "basalam_pid": 3000, "basalam_price_toman": 100_000,
             "basalam_primary_toman": 100_000},
            {"product_id": "12", "title": "AV01", "dkp": "23188873",
             "price": 981_000, "purchase_price_rial": 4_430_300,
             "basalam_pid": 17552721, "basalam_price_toman": 575_939,
             "basalam_primary_toman": 632_900},
            {"product_id": "13", "title": "اوناکیت", "dkp": "14052042",
             "price": 4_000_000, "purchase_price_rial": 4_761_400,
             "basalam_pid": 17316831, "basalam_price_toman": 618_982,
             "basalam_primary_toman": 680_200},
            {"product_id": "14", "title": "به هدف رسیده", "dkp": "301",
             "price": 1_700_000, "purchase_price_rial": 700_000,
             "basalam_pid": 3001, "basalam_price_toman": 100_000,
             "basalam_primary_toman": 100_000}]
        _ramp31 = {"14": {"variant_id": 14, "basalam_pid": 3001,
                          "purchase_price_rial": 700_000,
                          "target_sale_rial": 1_701_000,
                          "step_pct": 5.0, "status": "reached"},
                   "11": {"variant_id": 11, "basalam_pid": 9999,
                          "purchase_price_rial": 1,
                          "target_sale_rial": 100,
                          "step_pct": 5.0, "status": "ramping"}}
        _t0_31 = _time31.perf_counter()
        _a31 = _audit31(_rows31, _ramp31)
        _ms31 = (_time31.perf_counter() - _t0_31) * 1000
        assert _ms31 < 500, _ms31
        assert _a31["excluded"] == 2 and _a31["checked"] == 2, _a31
        assert len(_a31["groups"]["below_target"]) == 1, _a31
        _i31 = _a31["groups"]["below_target"][0]
        # Mismatched ramp pid ignored: computed target, gap, weeks.
        assert _i31["target_rial"] == 2_500_000 and not _i31["ramp_used"]
        assert round(_i31["gap_pct"], 1) == 150.0
        assert _i31["weeks_remaining"] == 19
        # Ramp-reached row (within 0.5%) is in no group.
        assert all(i["dkp"] != "301" for g in _a31["groups"].values()
                   for i in g), _a31
        assert _a31["ramp_used"] == 1, _a31
        from handlers.suggest import _group_view as _gv31
        from handlers.suggest import _overview_text as _ov31
        _ov31t = _ov31(_a31, "تازه")
        assert "زیر قیمت هدف" in _ov31t and "رشد هفتگی ۵٪" in _ov31t
        assert "کف قیمت" not in _ov31t and "۱٫۴" not in _ov31t
        _t31, _kb31 = _gv31(_a31, "below_floor", 0, "تازه")  # old button
        assert "قیمت هدف" in _t31 and "فاصله تا هدف" in _t31
        assert "۱۹ هفته" in _t31 and "ریال" in _t31 and "تومان" in _t31
        from utils import assert_no_html_leak as _leak31
        from utils import to_bale_markdown as _bale31
        _leak31(_bale31(_t31)); _leak31(_bale31(_ov31t))
        check("price-audit target rule v1.15.1", True,
              "target=max(2.43x purchase,(purchase+22000T)/0.448) "
              "ceil100, gap/weeks at 5%, AV01+onakit excluded, "
              "pricing_ramp read + pid guard, below_floor alias, "
              f"Bale-safe, audit {_ms31:.1f}ms")
    except Exception as exc:
        import traceback as _tb31
        check("price-audit target rule v1.15.1", False,
              " | ".join(_tb31.format_exc().strip().splitlines()[-3:])[:300])

    # 32. CANONICAL SYNC v1.15.2: synthetic canonical with a
    # transferred pid (keeper 2002, loser 2001 stale in bot seed
    # state) + a conflicting stale manual row + a free unsynced
    # manual row. Sync twice: map must equal canonical pairs plus
    # the free manual pair, bare DKPs only, catalog agrees.
    try:
        import sqlite3 as _sq32
        import tempfile as _tf32
        from pathlib import Path as _P32
        from canonical_sync import sync_canonical_to_bot as _sync32
        with _tf32.TemporaryDirectory() as _td32:
            _can32 = str(_P32(_td32) / "canon.db")
            _bot32 = str(_P32(_td32) / "bot.db")
            _c = _sq32.connect(_can32)
            _c.executescript("""
              CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, draft_id INT,
                title_fa TEXT, panel_status TEXT, deleted_at TEXT,
                not_in_panel INT, main_image_url TEXT, fetched_at TEXT);
              CREATE TABLE matches(dkp TEXT PRIMARY KEY, basalam_pid INT,
                deleted_at TEXT);
              CREATE TABLE basalam_products(pid INT PRIMARY KEY, title TEXT,
                price_toman INT, original_price_toman INT, stock INT,
                deleted_at TEXT);
              CREATE TABLE basalam_photos(pid INT, position INT, url TEXT);
              INSERT INTO dk_products VALUES
                ('DKP-2001',NULL,'بازنده','approved',NULL,0,NULL,NULL),
                ('DKP-2002',NULL,'نگه‌دارنده','approved',NULL,0,NULL,NULL),
                ('DKP-2003',NULL,'سوم','approved',NULL,0,NULL,NULL);
              INSERT INTO matches VALUES
                ('DKP-2002',555,NULL),('DKP-2003',666,NULL);
              INSERT INTO basalam_products VALUES
                (555,'باسلام ۵۵۵',100,100,5,NULL),
                (666,'باسلام ۶۶۶',200,200,5,NULL),
                (777,'باسلام ۷۷۷',300,300,5,NULL);
            """)
            _c.commit(); _c.close()
            _b = _sq32.connect(_bot32)
            _b.executescript("""
              CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,
                dkp TEXT, draft_id INT, title TEXT, panel_status TEXT,
                basalam_pid INT, not_in_panel INT NOT NULL DEFAULT 0);
              CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY,
                basalam_pid INT NOT NULL, title TEXT);
              CREATE TABLE basalam_catalog(pid INT PRIMARY KEY, title TEXT,
                price_toman INT NOT NULL DEFAULT 0,
                original_price_toman INT NOT NULL DEFAULT 0,
                stock INT NOT NULL DEFAULT 0, photo_url TEXT,
                vendor TEXT NOT NULL DEFAULT 'javaheri_masih');
              CREATE TABLE digikala_image_urls(dkp TEXT PRIMARY KEY,
                image_url TEXT, fetched_at TEXT);
              CREATE TABLE manual_matches(id INT PRIMARY KEY,
                product_key TEXT, dkp TEXT, basalam_pid INT);
              INSERT INTO digikala_catalog VALUES
                ('d2001','2001',NULL,'بازنده','approved',555,0),
                ('d2002','2002',NULL,'نگه‌دارنده','approved',NULL,0);
              INSERT INTO basalam_map VALUES ('2001',555,'بازنده');
              INSERT INTO manual_matches VALUES
                (1,'d2001','2001',555),(2,'d2004','2004',777);
              INSERT INTO basalam_map VALUES ('2004',777,'دستی');
            """)
            _b.commit(); _b.close()
            _sync32(_bot32, _can32)
            _sync32(_bot32, _can32)  # idempotent
            _b = _sq32.connect(_bot32)
            _map32 = dict(_b.execute(
                "SELECT dkp,basalam_pid FROM basalam_map"))
            _cat32 = dict(_b.execute(
                "SELECT dkp,basalam_pid FROM digikala_catalog"))
            _soft32 = _b.execute(
                "SELECT count(*) FROM basalam_map_soft_deleted"
            ).fetchone()[0]
            _b.close()
            assert _map32 == {"2002": 555, "2003": 666, "2004": 777}, _map32
            assert _cat32.get("2002") == 555, _cat32
            assert _cat32.get("2001") is None, _cat32
            assert _soft32 == 1, _soft32
        check("canonical sync v1.15.2", True,
              "bare DKP, canonical transfer wins over stale seed/manual, "
              "free manual kept, catalog=map, idempotent")
    except Exception as exc:
        import traceback as _tb32
        check("canonical sync v1.15.2", False,
              " | ".join(_tb32.format_exc().strip().splitlines()[-3:])[:300])

    # 33. UNPROCURED LIST ITEMS v1.16.0: synthetic orders — one
    # matched item qty 2, one unmatched, one procured (excluded),
    # one order without item rows (fallback). The grouped query +
    # line renderer must show full name, Rial purchase price with
    # line total, «—» for unmatched, cap remainder counted.
    try:
        import sqlite3 as _sq33
        import tempfile as _tf33
        from pathlib import Path as _P33
        from db import unprocured_items_by_order as _unproc33
        from handlers.orders import _unproc_item_lines as _lines33
        with _tf33.TemporaryDirectory() as _td33:
            _db33 = str(_P33(_td33) / "bot.db")
            _c33 = _sq33.connect(_db33)
            _c33.executescript("""
              CREATE TABLE orders(order_id TEXT PRIMARY KEY,
                product_title TEXT, quantity INT, product_variant_id TEXT);
              CREATE TABLE order_items(id INT PRIMARY KEY, order_id TEXT,
                order_item_id TEXT, product_variant_id TEXT,
                product_title TEXT, quantity INT,
                purchase_price_rial INT);
              CREATE TABLE products_cache(product_id TEXT PRIMARY KEY,
                purchase_price_rial INT);
              INSERT INTO orders VALUES
                ('9001','سفارش یک',3,'v1'),('9002','بدون قلم',1,'v9');
              INSERT INTO order_items VALUES
                (1,'9001','i1','v1','دستبند آونتورین مدل DB957',2,4430300),
                (2,'9001','i2','v2','کالای بدون تطبیق',1,NULL),
                (3,'9001','i3','v3','قلم تأمین‌شده',1,100000);
              INSERT INTO products_cache VALUES ('v9',316400);
              CREATE TABLE order_item_procurement(order_id TEXT,
                item_key TEXT, procured_at TEXT,
                PRIMARY KEY(order_id,item_key));
              INSERT INTO order_item_procurement VALUES
                ('9001','i:i3','2026-12-20T10:00:00');
            """)
            _c33.commit(); _c33.close()
            _got33 = await _unproc33(_db33, ["9001", "9002"])
            assert [i["product_title"] for i in _got33["9001"]] == [
                "دستبند آونتورین مدل DB957", "کالای بدون تطبیق"], _got33
            assert _got33["9002"][0]["purchase_price_rial"] == 316400
            _txt33 = "\n".join(_lines33(_got33["9001"]))
            assert "دستبند آونتورین مدل" in _txt33, _txt33
            assert "۴,۴۳۰,۳۰۰ ریال × ۲ عدد = ۸,۸۶۰,۶۰۰ ریال" in _txt33, _txt33
            assert "— (نامشخص)" in _txt33, _txt33
            assert "قلم تأمین‌شده" not in _txt33, _txt33
            _cap33 = "\n".join(_lines33(
                [{"product_title": f"کالا {i}", "quantity": 1,
                  "purchase_price_rial": 1000} for i in range(7)]))
            assert "۲ قلم تأمین‌نشده دیگر" in _cap33, _cap33
            from utils import assert_no_html_leak as _leak33
            from utils import to_bale_markdown as _bale33
            _leak33(_bale33(_txt33))
        check("unprocured list items v1.16.0", True,
              "name+purchase Rial in unproc list, qty line total, "
              "unmatched —, procured excluded, fallback, cap, Bale-safe")
    except Exception as exc:
        import traceback as _tb33
        check("unprocured list items v1.16.0", False,
              " | ".join(_tb33.format_exc().strip().splitlines()[-3:])[:300])

    # 34. BIDIRECTIONAL FLOW v1.16.0: synthetic bot+canonical.
    # Bot-entered procurement/goal/skip/stock/order/manual/duplicate
    # push to canonical; canonical duplicate case + buyer status
    # pull back; wipe bot operational rows, sync again, all return.
    try:
        import sqlite3 as _sq34
        import tempfile as _tf34
        from pathlib import Path as _P34
        from canonical_sync import _bidirectional as _bidir34
        from db import update_purchase_prices as _upp34
        with _tf34.TemporaryDirectory() as _td34:
            _bot34 = str(_P34(_td34) / "bot.db")
            _can34 = _P34(_td34) / "canon.db"
            _b = _sq34.connect(_bot34)
            _b.executescript("""
              CREATE TABLE order_item_procurement(order_id TEXT,
                item_key TEXT, order_item_id TEXT,
                product_variant_id TEXT, product_title TEXT,
                procured_at TEXT, procured_by_platform TEXT,
                procured_by_chat_id INT, procured_by_name TEXT,
                updated_at TEXT, PRIMARY KEY(order_id,item_key));
              INSERT INTO order_item_procurement VALUES
                ('9001','i:i1','i1','v1','دستبند','2026-12-20 10:00',
                 'bale',111,'میلاد','2026-12-20 10:00');
              CREATE TABLE goals(id INT PRIMARY KEY, user_id INT,
                month TEXT, target_amount INT, created_at TEXT,
                UNIQUE(user_id,month));
              INSERT INTO goals VALUES(1,111,'2026-12',300000000,'2026-12-19');
              CREATE TABLE match_skips(product_key TEXT PRIMARY KEY,
                skipped_at TEXT, skipped_by TEXT);
              INSERT INTO match_skips VALUES('d2005','2026-12-20','111');
              CREATE TABLE stock_confirmations(id INT PRIMARY KEY,
                dkp TEXT, title TEXT, basalam_pid INT, basalam_title TEXT,
                proposed_price_rial INT, basalam_primary_toman INT,
                status TEXT, confirmed_stock INT,
                confirmed_price_rial INT, decided_by_platform TEXT,
                decided_by_chat_id INT, decided_at TEXT,
                decision_seq INT, queue_order REAL, created_at TEXT,
                source TEXT, block_reason TEXT, variant_id TEXT,
                result_at TEXT);
              INSERT INTO stock_confirmations(id,dkp,status,confirmed_stock)
                VALUES(1,'2002','confirmed',10);
              CREATE TABLE feature_requests(id INT PRIMARY KEY,
                user_id INT, text TEXT, created_at TEXT);
              CREATE TABLE orders(order_id TEXT PRIMARY KEY,
                product_title TEXT, amount INT, ship_deadline TEXT,
                status TEXT, order_item_id TEXT,
                product_variant_id TEXT, quantity INT, unit_price INT,
                created_at TEXT, shipping_type TEXT, source TEXT,
                customer_name TEXT, notes TEXT, updated_at TEXT,
                image_url TEXT, item_count INT);
              INSERT INTO orders(order_id,amount,status,quantity,
                created_at,source) VALUES
                ('9001',10759300,'awaiting_shipment',1,
                 '2026-12-20','digikala');
              CREATE TABLE order_items(id INT PRIMARY KEY, order_id TEXT,
                order_item_id TEXT, product_variant_id TEXT,
                product_title TEXT, quantity INT, unit_price INT,
                amount INT, status TEXT, image_url TEXT,
                purchase_price_rial INT);
              INSERT INTO order_items VALUES
                (1,'9001','7001','93819123','دستبند آونتورین',1,
                 10759300,10759300,NULL,'',4430300);
              CREATE TABLE manual_matches(id INT PRIMARY KEY,
                product_key TEXT, dkp TEXT, draft_id INT,
                basalam_pid INT, matched_at TEXT,
                matched_by_platform TEXT, matched_by_chat_id INT,
                source TEXT, moved_from_product_key TEXT,
                moved_from_dkp TEXT);
              INSERT INTO manual_matches(id,product_key,dkp,basalam_pid,
                matched_at,matched_by_platform,source) VALUES
                (1,'d2002','2002',555,'2026-12-20','bale','bot_link');
              CREATE TABLE duplicate_cases(id INT PRIMARY KEY,
                claimant_product_key TEXT, claimant_dkp TEXT,
                claimant_draft_id INT, claimant_title TEXT,
                claimant_status TEXT, holder_product_key TEXT,
                holder_dkp TEXT, holder_title TEXT, holder_status TEXT,
                basalam_pid INT, recorded_at TEXT,
                recorded_by_platform TEXT, recorded_by_chat_id INT,
                source TEXT DEFAULT 'bot_link',
                status TEXT DEFAULT 'pending_decision',
                UNIQUE(claimant_product_key,basalam_pid));
              CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,
                dkp TEXT, draft_id INT, title TEXT, panel_status TEXT,
                basalam_pid INT, not_in_panel INT DEFAULT 0);
              INSERT INTO digikala_catalog VALUES
                ('d2001','2001',NULL,'بازنده','approved',555,0),
                ('d2002','2002',NULL,'نگه‌دارنده','approved',555,0);
              CREATE TABLE buyer_questions(question_id TEXT PRIMARY KEY,
                product_title TEXT, question TEXT, status TEXT,
                dkp TEXT, created_at TEXT);
              CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY,
                basalam_pid INT, title TEXT);
              INSERT INTO basalam_map VALUES('2002',555,'');
              CREATE TABLE basalam_catalog(pid INT PRIMARY KEY,
                title TEXT, price_toman INT, original_price_toman INT,
                stock INT, photo_url TEXT, vendor TEXT);
              INSERT INTO basalam_catalog VALUES
                (555,'باسلام',575939,632900,100,'','javaheri_masih');
              CREATE TABLE basalam_cache(basalam_pid INT PRIMARY KEY,
                title TEXT, price_toman INT, primary_price_toman INT,
                stock INT, is_available INT, photo_url TEXT,
                fetched_at TEXT);
              INSERT INTO basalam_cache VALUES
                (555,'کهنه',1,1000,1,1,'','2026-01-01');
              CREATE TABLE products_cache(product_id TEXT PRIMARY KEY,
                title TEXT, price INT, stock INT, dkp TEXT,
                active INT, purchase_price_rial INT);
              INSERT INTO products_cache VALUES
                ('93819123','دستبند',10759300,10,'2002',1,NULL);
            """)
            _b.commit()
            _c = _sq34.connect(_can34)
            _c.executescript("""
              CREATE TABLE dk_orders(order_id INT PRIMARY KEY,
                order_created_at TEXT, status TEXT, status_title TEXT,
                total_price_rial INT, quantity INT,
                commitment_date TEXT, shipping_type TEXT,
                payment_type TEXT, fetched_at TEXT);
              CREATE TABLE dk_order_items(order_item_id INT PRIMARY KEY,
                order_id INT, variant_id INT, product_title TEXT,
                quantity INT, selling_price_rial INT,
                total_price_rial INT, image_url TEXT,
                supplier_code TEXT, fetched_at TEXT);
              CREATE TABLE manual_matches(id INT PRIMARY KEY, dkp TEXT,
                draft_id INT, basalam_pid INT, matched_at TEXT,
                matched_by TEXT, source TEXT, synced_at TEXT);
              CREATE TABLE duplicate_cases(id INT PRIMARY KEY,
                claimant_dkp TEXT, holder_dkp TEXT, basalam_pid INT,
                status TEXT, decision TEXT, ticket_code TEXT,
                evidence TEXT, recorded_by TEXT, recorded_at TEXT,
                UNIQUE(claimant_dkp,holder_dkp,basalam_pid));
              INSERT INTO duplicate_cases(claimant_dkp,holder_dkp,
                basalam_pid,status,recorded_at) VALUES
                ('DKP-2001','DKP-2002',555,'pending_decision',
                 '2026-12-20');
              CREATE TABLE dk_buyer_questions(question_id INT PRIMARY KEY,
                dkp TEXT, product_title TEXT, body TEXT,
                answer_count INT, answers_json TEXT, asked_on TEXT,
                asker_hash TEXT, fetched_at TEXT);
              INSERT INTO dk_buyer_questions VALUES
                (42,'DKP-2002','دستبند','سوال؟',0,NULL,'2026-12-20',
                 NULL,NULL);
            """)
            _c.commit(); _c.close()
            _bidir34(_b, _can34)
            _c = _sq34.connect(_can34)
            assert _c.execute("SELECT procured_by_name FROM"
                " dk_order_item_procurement").fetchone()[0] == 'میلاد'
            assert _c.execute("SELECT target_amount FROM sales_goals"
                ).fetchone()[0] == 300000000
            assert _c.execute("SELECT count(*) FROM bot_match_skips"
                ).fetchone()[0] == 1
            assert _c.execute("SELECT confirmed_stock FROM"
                " bot_stock_confirmations").fetchone()[0] == 10
            assert _c.execute("SELECT status FROM dk_orders"
                " WHERE order_id=9001").fetchone()[0] == 'awaiting_shipment'
            assert _c.execute("SELECT count(*) FROM dk_order_items"
                ).fetchone()[0] == 1
            assert _c.execute("SELECT dkp FROM manual_matches"
                ).fetchone()[0] == 'DKP-2002'
            _c.close()
            # pull side landed in bot
            assert _b.execute("SELECT status FROM duplicate_cases"
                " WHERE claimant_dkp='2001'").fetchone()[0] \
                == 'pending_decision'
            assert _b.execute("SELECT status FROM buyer_questions"
                " WHERE question_id='42'").fetchone()[0] == 'unanswered'
            # purchase price from canonical catalog, not stale cache
            await _upp34(_bot34)
            assert _b.execute("SELECT purchase_price_rial FROM"
                " products_cache").fetchone()[0] == 4430300
            # bot-DB loss: wipe operational rows, sync, all return
            _b.executescript("DELETE FROM order_item_procurement;"
                "DELETE FROM goals;DELETE FROM match_skips;")
            _b.commit()
            _bidir34(_b, _can34)
            assert _b.execute("SELECT count(*) FROM"
                " order_item_procurement").fetchone()[0] == 1
            assert _b.execute("SELECT count(*) FROM goals"
                ).fetchone()[0] == 1
            assert _b.execute("SELECT count(*) FROM match_skips"
                ).fetchone()[0] == 1
            _b.close()
        check("bidirectional flow v1.16.0", True,
              "procurement/goal/skip/stock/order/manual push, "
              "duplicate+buyer pull, DB-loss recovery, purchase "
              "from canonical catalog")
    except Exception as exc:
        import traceback as _tb34
        check("bidirectional flow v1.16.0", False,
              " | ".join(_tb34.format_exc().strip().splitlines()[-3:])[:300])


    # 35. SYNC-EVERYTHING v1.16.4: panel scan writes through
    # canonical; bot catalog is a materialization, never ahead.
    try:
        import sqlite3 as _sq35
        import tempfile as _tf35
        from pathlib import Path as _P35
        from canonical_sync import (push_panel_catalog as _push35,
                                    sync_canonical_to_bot as _sync35,
                                    sync_health as _health35)
        with _tf35.TemporaryDirectory() as _td35:
            _bot35 = str(_P35(_td35) / "bot.db")
            _can35 = str(_P35(_td35) / "canon.db")
            _c = _sq35.connect(_can35)
            _c.executescript("""
              CREATE TABLE dk_products(dkp TEXT PRIMARY KEY,
                draft_id INT UNIQUE, title_fa TEXT, panel_status TEXT,
                moderation_status TEXT, main_image_url TEXT,
                digikala_url TEXT, not_in_panel INT DEFAULT 0,
                source TEXT, fetched_at TEXT, updated_at TEXT,
                deleted_at TEXT);
              INSERT INTO dk_products(dkp,title_fa,panel_status)
                VALUES('DKP-1001','الف','approved');
              INSERT INTO dk_products(dkp,draft_id,title_fa,panel_status)
                VALUES('DKP-1002',77,'ب','in_review');
              CREATE TABLE matches(dkp TEXT PRIMARY KEY,
                basalam_pid INT UNIQUE, basalam_url TEXT,
                digikala_url TEXT, deleted_at TEXT);
              INSERT INTO matches VALUES('DKP-1001',555,'u','u',NULL);
              CREATE TABLE basalam_products(pid INT PRIMARY KEY,
                title TEXT, price_toman INT, original_price_toman INT,
                stock INT, deleted_at TEXT);
              INSERT INTO basalam_products VALUES(555,'باسلام',1,2,3,NULL);
              CREATE TABLE basalam_photos(pid INT, position INT, url TEXT);
              CREATE TABLE dk_status_history(dkp TEXT, old_status TEXT,
                new_status TEXT, changed_at TEXT, source TEXT,
                UNIQUE(dkp,old_status,new_status,changed_at));
              CREATE TABLE duplicate_cases(claimant_dkp TEXT,
                holder_dkp TEXT, basalam_pid INT, status TEXT,
                recorded_by TEXT, recorded_at TEXT);
              INSERT INTO duplicate_cases VALUES
                ('DKP-1002','DKP-1001',555,'pending_decision','t','2026-12-21');
              CREATE TABLE dk_photos(id INT PRIMARY KEY, dkp TEXT);
              INSERT INTO dk_photos VALUES(1,'DKP-1001');
              CREATE TABLE dk_buyer_questions(question_id INT PRIMARY KEY);
              INSERT INTO dk_buyer_questions VALUES(1);
            """); _c.commit(); _c.close()
            _b = _sq35.connect(_bot35)
            _b.executescript("""
              CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,
                dkp TEXT, draft_id INT, title TEXT, panel_status TEXT,
                basalam_pid INT, not_in_panel INT DEFAULT 0);
              CREATE UNIQUE INDEX idx_cat_draft ON digikala_catalog(draft_id)
                WHERE draft_id IS NOT NULL;
              INSERT INTO digikala_catalog VALUES
                ('d9999','9999',NULL,'جلوتر از canonical','in_review',NULL,0),
                ('r77',NULL,77,'پیش‌نویس','incomplete_draft',NULL,0);
              CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY,
                basalam_pid INT, title TEXT);
              CREATE TABLE basalam_catalog(pid INT PRIMARY KEY,
                title TEXT, price_toman INT, original_price_toman INT,
                stock INT, photo_url TEXT, vendor TEXT);
              CREATE TABLE digikala_image_urls(dkp TEXT PRIMARY KEY,
                image_url TEXT, fetched_at TEXT);
              CREATE TABLE manual_matches(id INT PRIMARY KEY,
                product_key TEXT, dkp TEXT, draft_id INT,
                basalam_pid INT, matched_at TEXT,
                matched_by_platform TEXT, source TEXT);
              CREATE TABLE duplicate_cases(id INT PRIMARY KEY,
                claimant_product_key TEXT, claimant_dkp TEXT,
                claimant_title TEXT, claimant_status TEXT,
                holder_product_key TEXT, holder_dkp TEXT,
                holder_title TEXT, holder_status TEXT,
                basalam_pid INT, recorded_at TEXT, source TEXT,
                status TEXT, UNIQUE(claimant_product_key,basalam_pid));
            """); _b.commit(); _b.close()
            _res35 = _push35([
                {"dkp": "1001", "title": "الف",
                 "panel_status": "approved",
                 "moderation_status": "approved", "image_url": ""},
                {"dkp": "1002", "title": "ب",
                 "panel_status": "in_review",
                 "moderation_status": "waiting_for_confirm",
                 "image_url": ""},
                {"dkp": "1003", "title": "ج تازه",
                 "panel_status": "in_review",
                 "moderation_status": "waiting_for_confirm",
                 "image_url": ""}], complete=False, canonical_db=_can35)
            assert _res35["added"] == 1, _res35
            _sync35(_bot35, _can35)
            _h35 = _health35(_bot35, _can35)
            assert _h35["ok"], _h35
            _b = _sq35.connect(_bot35)
            assert _b.execute("SELECT not_in_panel FROM digikala_catalog"
                              " WHERE dkp='9999'").fetchone()[0] == 1
            assert _b.execute("SELECT count(*) FROM digikala_catalog"
                              " WHERE not_in_panel=0 AND dkp IS NOT NULL"
                              ).fetchone()[0] == 3
            _b.close()
            _sync35(_bot35, _can35)  # refresh again: still equal
            assert _health35(_bot35, _can35)["ok"]
        check("sync-everything v1.16.4", True,
              "panel->canonical->bot, bot-ahead hidden, draft_id "
              "collision retired, per-status equality, idempotent")
    except Exception as exc:
        import traceback as _tb35
        check("sync-everything v1.16.4", False,
              " | ".join(_tb35.format_exc().strip().splitlines()[-3:])[:300])

    # 36. REVIEW FIXES v1.16.7 (seller repo review 2026-12-21):
    # access gate blocks, content sync_health, scan guard, restore
    # index, manual-match completion, goal Toman, settlement next,
    # scheduler timezone, admins from local secrets.
    try:
        from types import SimpleNamespace as _SN36
        import admins as _adm36
        assert len(_adm36.ADMIN_CHATS) == 3, "admin chats not loaded"
        assert len(_adm36.STOCK_USERS) == 1, "stock user not loaded"
        _app36 = bot_module.build_application("telegram")
        _gate36 = _app36.handlers.get(-1, [])
        assert _gate36 and _gate36[0].block is True, \
            "access_gate must block (P0)"
        from handlers.access import deny_non_manager as _deny36
        class _Msg36:
            text = "x"
            def __init__(self): self.replies = []
            async def reply_text(self, text, reply_markup=None):
                self.replies.append(text)
        _m36 = _Msg36()
        _upd36 = _SN36(callback_query=None, effective_message=_m36,
                       effective_chat=_SN36(id=999000111),
                       effective_user=_SN36(id=999000111))
        assert await _deny36(_upd36, _SN36(bot_data={})) is True
        assert _m36.replies and "فعال نیست" in _m36.replies[0]
        _upd36b = _SN36(callback_query=None, effective_message=_Msg36(),
                        effective_chat=_SN36(id=_adm36.ADMIN_CHATS[0][1]),
                        effective_user=_SN36(id=_adm36.ADMIN_CHATS[0][1]))
        assert await _deny36(_upd36b, _SN36(bot_data={})) is False
        from utils import parse_price as _pp36
        assert _pp36("۱۰۰٬۰۰۰ تومان") == 1_000_000
        assert _pp36("100000 ریال") == 100000
        from handlers.settlement import classify_settlements as _cs36
        _cls36 = _cs36([
            {"due_date": "2026-01-01", "status": "پرداخت شد"},
            {"due_date": "2026-01-02", "status": "در انتظار پرداخت"},
            {"due_date": "2027-01-01", "status": "در انتظار پرداخت"}],
            "2026-12-21")
        assert _cls36["next"]["due_date"] == "2027-01-01", _cls36
        assert len(_cls36["overdue"]) == 1 and len(_cls36["final"]) == 1
        from apscheduler.triggers.cron import CronTrigger as _CT36
        import scheduler as _sched36, inspect as _insp36
        assert 'timezone="Asia/Tehran"' in _insp36.getsource(_sched36)
        # scan guard + health content + restore index + manual match
        import sqlite3 as _sq36, tempfile as _tf36
        from pathlib import Path as _P36
        from canonical_sync import (push_panel_catalog as _push36,
                                    sync_canonical_to_bot as _sync36,
                                    sync_health as _health36)
        with _tf36.TemporaryDirectory() as _td36:
            _bot36 = str(_P36(_td36) / "bot.db")
            _can36 = str(_P36(_td36) / "canon.db")
            _c = _sq36.connect(_can36)
            _c.executescript("""
              CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, draft_id INT,
                title_fa TEXT, panel_status TEXT, moderation_status TEXT,
                main_image_url TEXT, digikala_url TEXT,
                not_in_panel INT DEFAULT 0, source TEXT, fetched_at TEXT,
                updated_at TEXT, deleted_at TEXT);
              CREATE TABLE matches(dkp TEXT PRIMARY KEY, basalam_pid INT UNIQUE,
                basalam_url TEXT, digikala_url TEXT, match_method TEXT,
                matched_on TEXT, matched_by TEXT, deleted_at TEXT);
              CREATE TABLE basalam_products(pid INT PRIMARY KEY, title TEXT,
                price_toman INT, original_price_toman INT, stock INT,
                deleted_at TEXT);
              CREATE TABLE basalam_photos(pid INT, position INT, url TEXT);
              CREATE TABLE dk_status_history(dkp TEXT, old_status TEXT,
                new_status TEXT, changed_at TEXT, source TEXT,
                UNIQUE(dkp,old_status,new_status,changed_at));
              CREATE TABLE duplicate_cases(claimant_dkp TEXT, holder_dkp TEXT,
                basalam_pid INT, status TEXT, recorded_by TEXT, recorded_at TEXT);
              INSERT INTO duplicate_cases VALUES('DKP-1','DKP-2',1,'pending_decision','t','x');
              CREATE TABLE dk_photos(id INT PRIMARY KEY, dkp TEXT);
              INSERT INTO dk_photos VALUES(1,'DKP-1');
              CREATE TABLE dk_buyer_questions(question_id INT PRIMARY KEY);
              INSERT INTO dk_buyer_questions VALUES(1);
              CREATE TABLE manual_matches(dkp TEXT, draft_id INT,
                basalam_pid INT, matched_at TEXT, matched_by TEXT,
                source TEXT, synced_at TEXT);
              CREATE TABLE dk_orders(order_id INT PRIMARY KEY,
                order_created_at TEXT, status TEXT, total_price_rial INT,
                quantity INT, commitment_date TEXT, shipping_type TEXT,
                fetched_at TEXT);
              CREATE TABLE dk_order_items(order_item_id INT PRIMARY KEY,
                order_id INT, variant_id INT, product_title TEXT,
                quantity INT, selling_price_rial INT, total_price_rial INT,
                image_url TEXT, fetched_at TEXT, bot_item_key TEXT);
            """)
            for _i in range(1, 601):
                _c.execute("INSERT INTO dk_products(dkp,title_fa,panel_status)"
                           " VALUES(?,?,?)", (f"DKP-{_i}", "کالا", "approved"))
            _c.execute("INSERT INTO basalam_products VALUES(777,'ب',10,20,5,NULL)")
            _c.commit(); _c.close()
            _b = _sq36.connect(_bot36)
            _b.executescript("""
              CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,
                dkp TEXT, draft_id INT, title TEXT, panel_status TEXT,
                basalam_pid INT, not_in_panel INT DEFAULT 0);
              CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY, basalam_pid INT, title TEXT);
              CREATE TABLE basalam_catalog(pid INT PRIMARY KEY, title TEXT,
                price_toman INT, original_price_toman INT, stock INT,
                photo_url TEXT, vendor TEXT);
              CREATE TABLE digikala_image_urls(dkp TEXT PRIMARY KEY,
                image_url TEXT, fetched_at TEXT);
              CREATE TABLE manual_matches(id INT PRIMARY KEY, product_key TEXT,
                dkp TEXT, draft_id INT, basalam_pid INT, matched_at TEXT,
                matched_by_platform TEXT, source TEXT);
              INSERT INTO manual_matches VALUES(1,'d1','1',NULL,777,'2026-12-21','telegram','bot');
              CREATE TABLE duplicate_cases(id INT PRIMARY KEY,
                claimant_product_key TEXT, claimant_dkp TEXT, claimant_title TEXT,
                claimant_status TEXT, holder_product_key TEXT, holder_dkp TEXT,
                holder_title TEXT, holder_status TEXT, basalam_pid INT,
                recorded_at TEXT, source TEXT, status TEXT,
                UNIQUE(claimant_product_key,basalam_pid));
              CREATE TABLE orders(order_id TEXT, created_at TEXT, status TEXT,
                amount INT, quantity INT, ship_deadline TEXT,
                shipping_type TEXT, source TEXT);
              INSERT INTO orders VALUES('9001','2026-12-20','awaiting_shipment',100,1,NULL,'digikala','digikala');
              CREATE TABLE order_items(order_id TEXT, order_item_id TEXT,
                product_variant_id TEXT, product_title TEXT, quantity INT,
                unit_price INT, amount INT, image_url TEXT);
              INSERT INTO order_items VALUES('9001',NULL,'55','کالا',1,100,100,NULL);
            """); _b.commit(); _b.close()
            # sudden-drop complete scan hides nothing
            _r36 = _push36([{"dkp": str(_i), "title": "کالا",
                             "panel_status": "approved",
                             "moderation_status": "approved",
                             "image_url": ""} for _i in range(1, 501)],
                           complete=True, canonical_db=_can36)
            assert _r36["hidden"] == 0 and _r36["complete"] is False, _r36
            _sync36(_bot36, _can36)
            _c = _sq36.connect(_can36)
            assert _c.execute("SELECT count(*) FROM matches"
                              " WHERE dkp='DKP-1' AND basalam_pid=777"
                              ).fetchone()[0] == 1, "manual match not completed"
            assert _c.execute("SELECT count(*) FROM dk_order_items"
                              " WHERE bot_item_key IS NOT NULL"
                              ).fetchone()[0] == 1, "no-ID item not transferred"
            assert _c.execute("SELECT count(*) FROM sqlite_master"
                              " WHERE type='index' AND"
                              " name='idx_dk_order_items_bot_key'"
                              ).fetchone()[0] == 1, "bot_item_key index missing"
            _c.close()
            assert _health36(_bot36, _can36)["ok"], _health36(_bot36, _can36)
            # content drift with same counts must fail health
            _b = _sq36.connect(_bot36)
            _b.execute("UPDATE basalam_catalog SET price_toman=999 WHERE pid=777")
            _b.commit(); _b.close()
            assert not _health36(_bot36, _can36)["ok"], "content drift undetected"
        check("review fixes v1.16.7", True,
              "gate blocks, deny non-manager, Toman x10, settlement "
              "next/overdue/final, Tehran cron, scan guard, manual "
              "completion, restore index, content health")
    except Exception as exc:
        import traceback as _tb36
        check("review fixes v1.16.7", False,
              " | ".join(_tb36.format_exc().strip().splitlines()[-3:])[:300])


    # 37. MANUAL MATCH MISSING BASALAM PID v1.16.9: pid absent from
    # canonical snapshot is fetched live (vendor-verified) and
    # inserted with photos/attributes/purchase price, then the
    # match completes; wrong vendor / fetch failure is loud in
    # sync_state + sync_health, never a silent skip.
    try:
        import sqlite3 as _sq37
        import tempfile as _tf37
        from pathlib import Path as _P37
        import canonical_sync as _cs37
        def _fixture37(td):
            bot = str(_P37(td) / "bot.db"); can = str(_P37(td) / "canon.db")
            c = _sq37.connect(can)
            c.executescript("""
              CREATE TABLE dk_products(dkp TEXT PRIMARY KEY, draft_id INT,
                title_fa TEXT, panel_status TEXT, moderation_status TEXT,
                main_image_url TEXT, digikala_url TEXT,
                not_in_panel INT DEFAULT 0, source TEXT, fetched_at TEXT,
                updated_at TEXT, deleted_at TEXT);
              INSERT INTO dk_products(dkp,title_fa,panel_status)
                VALUES('DKP-22055998','دستبند چرمی حدید','approved');
              CREATE TABLE basalam_products(pid INT PRIMARY KEY,
                vendor TEXT DEFAULT 'javaheri_masih', title TEXT,
                price_toman INT, original_price_toman INT,
                purchase_price_rial INT, stock INT, in_stock INT,
                description TEXT, url TEXT, fetched_at TEXT,
                deleted_at TEXT);
              CREATE TABLE basalam_photos(id INT PRIMARY KEY,
                pid INT REFERENCES basalam_products(pid),
                position INT, url TEXT, original_url TEXT,
                UNIQUE(pid,position,url));
              CREATE TABLE basalam_attributes(id INT PRIMARY KEY,
                pid INT REFERENCES basalam_products(pid),
                name TEXT, value TEXT, UNIQUE(pid,name,value));
              CREATE TABLE matches(dkp TEXT PRIMARY KEY
                REFERENCES dk_products(dkp),
                basalam_pid INT UNIQUE REFERENCES basalam_products(pid),
                basalam_url TEXT, digikala_url TEXT, match_method TEXT,
                matched_on TEXT, matched_by TEXT, deleted_at TEXT);
              CREATE TABLE manual_matches(dkp TEXT, draft_id INT,
                basalam_pid INT, matched_at TEXT, matched_by TEXT,
                source TEXT, synced_at TEXT);
              CREATE TABLE duplicate_cases(claimant_dkp TEXT,
                holder_dkp TEXT, basalam_pid INT, status TEXT,
                recorded_by TEXT, recorded_at TEXT);
              INSERT INTO duplicate_cases VALUES
                ('DKP-1','DKP-2',1,'pending_decision','t','x');
              CREATE TABLE dk_photos(id INT PRIMARY KEY, dkp TEXT);
              INSERT INTO dk_photos VALUES(1,'DKP-22055998');
              CREATE TABLE dk_buyer_questions(question_id INT PRIMARY KEY);
              INSERT INTO dk_buyer_questions VALUES(1);
            """); c.commit(); c.close()
            b = _sq37.connect(bot)
            b.executescript("""
              CREATE TABLE digikala_catalog(product_key TEXT PRIMARY KEY,
                dkp TEXT, draft_id INT, title TEXT, panel_status TEXT,
                basalam_pid INT, not_in_panel INT DEFAULT 0);
              CREATE TABLE basalam_map(dkp TEXT PRIMARY KEY,
                basalam_pid INT, title TEXT);
              CREATE TABLE basalam_catalog(pid INT PRIMARY KEY, title TEXT,
                price_toman INT, original_price_toman INT, stock INT,
                photo_url TEXT, vendor TEXT);
              CREATE TABLE digikala_image_urls(dkp TEXT PRIMARY KEY,
                image_url TEXT, fetched_at TEXT);
              CREATE TABLE manual_matches(id INT PRIMARY KEY,
                product_key TEXT, dkp TEXT, draft_id INT,
                basalam_pid INT, matched_at TEXT,
                matched_by_platform TEXT, source TEXT);
              INSERT INTO manual_matches VALUES
                (30,'d22055998','22055998',NULL,12866628,
                 '2026-12-21','bale','bot_link');
              CREATE TABLE duplicate_cases(id INT PRIMARY KEY,
                claimant_product_key TEXT, claimant_dkp TEXT,
                claimant_title TEXT, claimant_status TEXT,
                holder_product_key TEXT, holder_dkp TEXT,
                holder_title TEXT, holder_status TEXT,
                basalam_pid INT, recorded_at TEXT, source TEXT,
                status TEXT, UNIQUE(claimant_product_key,basalam_pid));
            """); b.commit(); b.close()
            return bot, can
        _payload37 = {
            "id": 12866628, "title": "دستبند حدید بافت چرمی",
            "price": 4231500, "primary_price": 4650000,
            "inventory": 15, "is_available": True,
            "description": "توضیح", "preparation_day": 3,
            "photos": [{"large": "https://x/1.jpg"},
                       {"large": "https://x/2.jpg"}],
            "attributes": [{"key": "ابعاد", "value": "فیری سایز"}],
            "vendor": {"identifier": "javaheri_masih"}}
        _orig_fetch37 = _cs37.fetch_basalam_product_sync
        try:
            with _tf37.TemporaryDirectory() as _td37:
                _bot37, _can37 = _fixture37(_td37)
                _cs37.fetch_basalam_product_sync = lambda pid: \
                    _cs37.parse_basalam_payload(_payload37, pid)
                _out37 = _cs37.sync_canonical_to_bot(_bot37, _can37)
                assert not _out37.get("bidirectional_error"), _out37
                _c37 = _sq37.connect(_can37)
                _row37 = _c37.execute(
                    "SELECT price_toman,original_price_toman,"
                    "purchase_price_rial,stock FROM basalam_products"
                    " WHERE pid=12866628").fetchone()
                assert _row37 == (423150, 465000, 3255000, 15), _row37
                assert _c37.execute("SELECT count(*) FROM basalam_photos"
                    " WHERE pid=12866628").fetchone()[0] == 2
                assert _c37.execute("SELECT count(*) FROM"
                    " basalam_attributes WHERE pid=12866628"
                    ).fetchone()[0] == 1
                assert _c37.execute("SELECT count(*) FROM matches"
                    " WHERE dkp='DKP-22055998'"
                    " AND basalam_pid=12866628").fetchone()[0] == 1
                assert not _c37.execute(
                    "PRAGMA foreign_key_check").fetchall()
                _c37.close()
                assert _cs37.sync_health(_bot37, _can37)["ok"], \
                    _cs37.sync_health(_bot37, _can37)
                # idempotent second round, no refetch needed
                _cs37.fetch_basalam_product_sync = \
                    lambda pid: (_ for _ in ()).throw(
                        AssertionError("refetch"))
                _cs37.sync_canonical_to_bot(_bot37, _can37)
            with _tf37.TemporaryDirectory() as _td37:
                _bot37, _can37 = _fixture37(_td37)
                _bad37 = dict(_payload37,
                              vendor={"identifier": "other_shop"})
                _cs37.fetch_basalam_product_sync = lambda pid: \
                    _cs37.parse_basalam_payload(_bad37, pid)
                _out37 = _cs37.sync_canonical_to_bot(_bot37, _can37)
                assert "not javaheri_masih" in \
                    (_out37.get("bidirectional_error") or ""), _out37
                _c37 = _sq37.connect(_can37)
                assert _c37.execute("SELECT count(*) FROM matches"
                    ).fetchone()[0] == 0
                assert _c37.execute("SELECT count(*) FROM"
                    " basalam_products").fetchone()[0] == 0
                _c37.close()
                _h37 = _cs37.sync_health(_bot37, _can37)
                assert not _h37["ok"] and any(
                    "bidirectional" in p for p in _h37["problems"]), _h37
        finally:
            _cs37.fetch_basalam_product_sync = _orig_fetch37
        check("manual match missing basalam pid v1.16.9", True,
              "missing pid live-fetched+inserted (photos/attrs/"
              "purchase 70%), match completed, FK clean, health ok, "
              "idempotent; wrong vendor loud, nothing inserted")
    except Exception as exc:
        import traceback as _tb37
        check("manual match missing basalam pid v1.16.9", False,
              " | ".join(_tb37.format_exc().strip().splitlines()[-3:])[:300])


    # 38. NEW-VARIANT TARGET PRICE v1.16.10 (seller 2026-12-21
    # «تنوع تازه مستقیم با قیمت هدف ساخته شود», replacing x1.7):
    # purchase=70% undiscounted (Toman x7 Rial exact), target=
    # max(2.43x purchase,(purchase+22,000T)/0.448) ceil 100 Rial.
    try:
        from stock_queue import proposed_price_rial as _pp38
        from pricing import target_sale_rial as _ts38
        import importlib.util as _ilu38
        _spec38 = _ilu38.spec_from_file_location(
            "pricing_ramp38", "digikala/pricing_ramp.py")
        _pr38 = _ilu38.module_from_spec(_spec38)
        _spec38.loader.exec_module(_pr38)
        # cheap: fixed term dominates
        assert _pp38(100_000) == 2_053_600, _pp38(100_000)
        # expensive: 2.43x purchase dominates
        assert _pp38(2_000_000) == 34_020_000, _pp38(2_000_000)
        # rounding up to 100 Rial + unit conversion exact
        assert _pp38(333_333) == 5_699_400, _pp38(333_333)
        for _primary38 in (2_300, 100_000, 330_300, 632_900,
                           2_000_000):
            _purchase38 = _primary38 * 7
            assert _pp38(_primary38) == _ts38(_purchase38)
            assert _pp38(_primary38) == _pr38.target_sale(_purchase38)
            assert _pp38(_primary38) % 100 == 0
            # never the old x1.7 price
            assert _pp38(_primary38) != round(
                _primary38 * 17 / 100) * 100
        check("new-variant target price v1.16.10", True,
              "cheap fixed-term 100kT->2,053,600R, expensive "
              "2.43x 2M T->34,020,000R, ceil100, equals pricing + "
              "pricing_ramp target, never old x1.7")
    except Exception as exc:
        import traceback as _tb38
        check("new-variant target price v1.16.10", False,
              " | ".join(_tb38.format_exc().strip().splitlines()[-3:])[:300])


    # 39. MONITORING v1.17.0: divergence/price-anomaly/stale/stuck
    # detection + dedupe/cooldown/recovery on isolated DBs.
    try:
        import sqlite3 as _sq39, tempfile as _tf39
        from datetime import datetime as _dt39, timezone as _tz39, timedelta as _td39
        import monitoring as _mon39
        _dir39 = _tf39.mkdtemp()
        _bot39, _can39 = f"{_dir39}/bot.db", f"{_dir39}/canonical.db"
        _b = _sq39.connect(_bot39); _c = _sq39.connect(_can39)
        _b.executescript("""CREATE TABLE cache_meta(dataset TEXT,last_updated_at TEXT);
          CREATE TABLE basalam_map(dkp TEXT,basalam_pid INTEGER);
          CREATE TABLE digikala_catalog(dkp TEXT,not_in_panel INTEGER);
          CREATE TABLE basalam_catalog(pid INTEGER);
          CREATE TABLE orders(order_id INTEGER); CREATE TABLE buyer_questions(id INTEGER);
          CREATE TABLE duplicate_cases(status TEXT);
          CREATE TABLE stock_confirmations(status TEXT);
          INSERT INTO basalam_map VALUES ('111',222);""")
        _now39 = _dt39.now(_tz39.utc)
        _b.execute("INSERT INTO cache_meta VALUES ('light_panel_check',?)",
                   ((_now39 - _td39(hours=2)).isoformat(),)); _b.commit(); _b.close()
        _c.executescript("""CREATE TABLE dk_products(dkp TEXT,not_in_panel INTEGER,
            deleted_at TEXT,purchase_price_rial INTEGER);
          CREATE TABLE matches(dkp TEXT,basalam_pid INTEGER,deleted_at TEXT);
          CREATE TABLE basalam_products(pid INTEGER,deleted_at TEXT,fetched_at TEXT,
            title TEXT,original_price_toman INTEGER,stock INTEGER);
          CREATE TABLE dk_orders(order_id INTEGER,status TEXT,commitment_date TEXT);
          CREATE TABLE dk_buyer_questions(question_id INTEGER,dkp TEXT,answer_count INTEGER,asked_on TEXT);
          CREATE TABLE duplicate_cases(status TEXT);
          CREATE TABLE manual_matches(id INTEGER,dkp TEXT,basalam_pid INTEGER,matched_at TEXT,synced_at TEXT);
          CREATE TABLE dk_tickets(ticket_code TEXT,status TEXT,created_at TEXT);
          CREATE TABLE pricing_ramp(status TEXT,deleted_at TEXT);
          CREATE TABLE dk_variants(dkp TEXT,variant_id INTEGER,active INTEGER,deleted_at TEXT,
            price_sale_rial INTEGER,marketplace_stock INTEGER);
          CREATE TABLE model_codes(code TEXT,dkp TEXT); CREATE TABLE meta_kv(key TEXT,value TEXT);
          CREATE VIEW v_unmatched AS SELECT dkp FROM dk_products WHERE 0;
          INSERT INTO dk_products VALUES ('DKP-111',0,NULL,1000000);
          INSERT INTO dk_variants VALUES ('DKP-111',1,1,NULL,90000,10);""")
        _c.execute("INSERT INTO manual_matches VALUES (1,'DKP-111',222,?,NULL)",
                   ((_now39 - _td39(hours=1)).isoformat(),)); _c.commit(); _c.close()
        _f39 = _mon39.evaluate(_bot39, _can39, now=_now39, data_dir=_dir39)
        _keys39 = {f["key"] for f in _f39 if f["severity"] == "critical"}
        assert {"matches_diverge", "price_anomaly", "refresh_stale",
                "manual_queue_stuck"} <= _keys39, _keys39
        _m1, _r1 = _mon39.process_alerts(_bot39, _f39, now=_now39)
        _m2, _r2 = _mon39.process_alerts(_bot39, _f39, now=_now39)
        assert _m1 and not _m2 and not _r1, (_m1, _m2)
        _m3, _r3 = _mon39.process_alerts(_bot39, [], now=_now39)
        assert _r3 and not _m3, (_m3, _r3)
        assert "سلامت سیستم" in _mon39.health_text(_f39)
        check("monitoring v1.17.0", True,
              "divergence+price anomaly+stale refresh+stuck queue detected, "
              "dedupe/cooldown, recovery notice, health view")
    except Exception as exc:
        import traceback as _tb39
        check("monitoring v1.17.0", False,
              " | ".join(_tb39.format_exc().strip().splitlines()[-3:])[:300])

    # 40. EVENT LOG v1.18.0: write/query/sanitize/retention isolated.
    try:
        import sqlite3 as _sq40, tempfile as _tf40, os as _os40
        import eventlog as _el40
        _dir40 = _tf40.mkdtemp(); _os40.makedirs(f"{_dir40}/logs")
        _sq40.connect(f"{_dir40}/canonical.db").close()
        _bot40 = f"{_dir40}/bot.db"
        _el40.log_event("sync", "canonical", entity="DKP-111", outcome="ok",
                        detail={"token": "x", "error": "bot123456:AAE"
                                "abcdefghijklmnopqrstuvwxyz0123456789"},
                        bot_db=_bot40)
        _el40.log_event("bot", "update", actor="bale", entity="/orders",
                        bot_db=_bot40)
        assert _el40.flush()
        _rows40 = _el40.query_events(_bot40, entity="DKP-111")
        assert len(_rows40) == 1 and "REDACTED" in _rows40[0]["detail"], _rows40
        assert "token" not in _rows40[0]["detail"]
        assert _el40.event_counts(_bot40)
        assert "رویدادهای اخیر" in _el40.events_text(_bot40)
        assert _os40.path.exists(f"{_dir40}/logs/events.jsonl")
        check("event log v1.18.0", True,
              "structured write+entity query, sanitizer redacts secrets, "
              "rotating JSONL, counts/health text")
    except Exception as exc:
        import traceback as _tb40
        check("event log v1.18.0", False,
              " | ".join(_tb40.format_exc().strip().splitlines()[-3:])[:300])

    # 41. MONITORING ARCH v1.18.1: queue/batch/RED/taxonomy/alert sim.
    try:
        import sqlite3 as _sq41, tempfile as _tf41, os as _os41, time as _t41
        import eventlog as _el41
        _dir41 = _tf41.mkdtemp(); _os41.makedirs(f"{_dir41}/logs")
        _sq41.connect(f"{_dir41}/canonical.db").close()
        _bot41 = f"{_dir41}/bot.db"
        _t0 = _t41.perf_counter()
        for _i in range(300):
            _el41.log_event("bot", "update", actor="telegram",
                            entity="products", duration_ms=10, bot_db=_bot41)
        _burst_ms = (_t41.perf_counter() - _t0) * 1000
        assert _burst_ms < 500, _burst_ms
        _el41.log_event("sync", "divergence", level="critical",
                        entity="DKP-222", correlation_id="corr41",
                        detail={"count": 1, "chat_id": 123, "text": "hi"},
                        bot_db=_bot41)
        assert _el41.flush()
        _crit = _el41.query_events(_bot41, correlation_id="corr41")
        assert len(_crit) == 1 and _crit[0]["schema_version"] == 1
        assert "chat_id" not in _crit[0]["detail"]
        assert "text" not in _crit[0]["detail"]
        _red = _el41.red_metrics(_bot41)
        assert _red["bot"]["count"] == 300 and _red["bot"]["p95_ms"] == 10
        assert _red["sync"]["error_pct"] == 100.0
        assert set(_el41.TAXONOMY) == _el41.SUBSYSTEMS
        assert _el41.saturation()["queue_max"] == 1000
        # alert state machine: dedupe + recovery (isolated bot db)
        import monitoring as _mon41
        _sq41.connect(_bot41).close()
        _f = [dict(domain="sync", severity="critical", key="k41",
                   title="t", detail="d", action="a")]
        _m1, _r1 = _mon41.process_alerts(_bot41, _f)
        _m2, _r2 = _mon41.process_alerts(_bot41, _f)
        _m3, _r3 = _mon41.process_alerts(_bot41, [])
        assert len(_m1) == 1 and not _m2 and len(_r3) == 1, (_m1, _m2, _r3)
        check("monitoring arch v1.18.1", True,
              f"queue burst 300 in {_burst_ms:.0f}ms, critical sync, "
              "schema/correlation, RED, taxonomy, alert dedupe/recovery")
    except Exception as exc:
        import traceback as _tb41
        check("monitoring arch v1.18.1", False,
              " | ".join(_tb41.format_exc().strip().splitlines()[-3:])[:300])

    # 42. MILAD ORDER ALERTS v1.18.2: new-order + cancellation go to
    # managers + Milad (deduped); every other alert managers only;
    # Milad stays non-manager; monitoring event logged, no chat IDs.
    try:
        import sqlite3 as _sq42, tempfile as _tf42, os as _os42
        import admins as _ad42
        _mgr42 = (("telegram", 111), ("bale", 222), ("bale", 333))
        _milad42 = ("bale", 444)
        _saved42 = (_ad42.ADMIN_CHATS, _ad42.STOCK_USERS,
                    _ad42.ADMIN_CHAT_SET, _ad42.STOCK_USER_SET)
        # duplicate manager inside stock list proves dedupe
        _ad42.ADMIN_CHATS = _mgr42
        _ad42.STOCK_USERS = (_milad42, ("bale", 333))
        _ad42.ADMIN_CHAT_SET = frozenset(_mgr42)
        _ad42.STOCK_USER_SET = frozenset(_ad42.STOCK_USERS)
        try:
            assert _ad42.alert_recipients("new_order") == _mgr42 + (_milad42,)
            assert _ad42.alert_recipients("order_canceled") == _mgr42 + (_milad42,)
            for _k42 in ("login_code", "low_stock", "match", "sync",
                         "release", "order_status"):
                assert _ad42.alert_recipients(_k42) == _mgr42, _k42
            assert not _ad42.is_admin_chat(*_milad42)
            assert _ad42.is_stock_chat(*_milad42)

            class _FakeN42:
                def __init__(self):
                    self.sent = []

                async def send_telegram(self, cid, text, kb=None):
                    self.sent.append(("telegram", cid))
                    return True

                async def send_bale(self, cid, text, kb=None):
                    self.sent.append(("bale", cid))
                    return True

            _dir42 = _tf42.mkdtemp(); _os42.makedirs(f"{_dir42}/logs")
            _sq42.connect(f"{_dir42}/canonical.db").close()
            _bot42 = f"{_dir42}/bot.db"
            _n42 = _FakeN42()
            _r42 = await _ad42.notify_order_alert(
                _n42, "🛒 سفارش جدید", kind="new_order",
                order_id="9001", bot_db=_bot42)
            assert _n42.sent == list(_mgr42) + [_milad42], _n42.sent
            assert len(_r42) == 4 and all(_r42.values())
            _n42.sent.clear()
            await _ad42.notify_order_alert(
                _n42, "❌ لغو سفارش", kind="order_canceled",
                order_id="9001", bot_db=_bot42)
            assert _n42.sent == list(_mgr42) + [_milad42], _n42.sent
            _n42.sent.clear()
            await _ad42.notify_admins(_n42, "manager only")
            assert _n42.sent == list(_mgr42), _n42.sent
            import eventlog as _el42
            assert _el42.flush()
            _ev42 = _el42.query_events(_bot42, entity="9001")
            assert len(_ev42) == 2, _ev42
            assert all("alert_kind" in e["detail"] for e in _ev42)
            assert all("444" not in e["detail"] for e in _ev42)
        finally:
            (_ad42.ADMIN_CHATS, _ad42.STOCK_USERS,
             _ad42.ADMIN_CHAT_SET, _ad42.STOCK_USER_SET) = _saved42
        check("Milad order alerts v1.18.2", True,
              "new/canceled = 3 managers + Milad deduped, other alerts "
              "managers only, Milad non-manager, event logged no IDs")
    except Exception as exc:
        import traceback as _tb42
        check("Milad order alerts v1.18.2", False,
              " | ".join(_tb42.format_exc().strip().splitlines()[-3:])[:300])

    # 43. ORDER DELIVERY STATUS v1.18.3: delivered order still in
    # /orders + received package covering all items ->
    # warehouse_received; partial coverage / old package / order
    # created after receipt stay awaiting; FIFO across orders
    # sharing a variant; processed history consumes first.
    try:
        from cache import derive_warehouse_received as _dwr
        def _it(vid, qty=1, created="2026-12-18T10:00:00+03:30",
                commit="2026-12-20T00:00:00+03:30", status="awaiting_shipment"):
            return {"product_variant_id": vid, "quantity": qty,
                    "order_created_at": created,
                    "commitment_date": commit, "status": status}
        _open = {
            "1": [_it("10"), _it("11")],
            "2": [_it("10", commit="2026-12-21T00:00:00+03:30")],
            "3": [_it("12"), _it("13")],          # partial: 13 missing
            "4": [_it("14", created="2026-12-22T10:00:00+03:30")],  # after receipt
        }
        _hist = {"9": [_it("10", status="processed")]}
        _pkgs = [{"received_at": "2026-12-21T16:54:09+03:30",
                  "products": [
                      {"variant_id": "10", "delivered_count": 3},
                      {"variant_id": "11", "delivered_count": 1},
                      {"variant_id": "12", "delivered_count": 1},
                      {"variant_id": "14", "delivered_count": 1}]}]
        _got = _dwr(_open, _hist, _pkgs)
        assert _got == {"1", "2"}, _got
        assert _dwr(_open, _hist, []) == set()
        from handlers.orders import STATUS_FA as _sfa43, FILTERS as _f43
        assert _sfa43["warehouse_received"] == "تحویل انبار شده"
        assert "warehouse_received" in _f43["proc"]["statuses"]
        assert "warehouse_received" not in _f43["ship"]["statuses"]
        check("order delivery status v1.18.3", True,
              "awaiting+received package -> warehouse_received, "
              "partial/after-receipt stay awaiting, FIFO + history-first")
    except Exception as exc:
        import traceback as _tb43
        check("order delivery status v1.18.3", False,
              " | ".join(_tb43.format_exc().strip().splitlines()[-3:])[:300])

    # 44. SHIPMENT MODEL v1.19.0: split item across packages,
    # multi-order package, partial coverage never delivered,
    # ambiguous allocation flagged, canonical sync + bot
    # materialization + detail/list rendering.
    try:
        import sqlite3 as _sq44, tempfile as _tf44, time as _time44
        from shipments import (allocate_warehouse_units as _alloc44,
                               sync_shipments_canonical as _sync44,
                               materialize_shipments_to_bot as _mat44)
        def _i44(vid, qty=1, commit="2026-12-20T00:00:00+03:30"):
            return {"product_variant_id": vid, "quantity": qty,
                    "order_created_at": "2026-12-18T10:00:00+03:30",
                    "commitment_date": commit,
                    "status": "awaiting_shipment",
                    "product_title": "کالا " + vid}
        _open44 = {"1": [_i44("10", 2)], "2": [_i44("10")],
                   "3": [_i44("11", 2)]}
        _pkgs44 = [
            {"package_id": "p1", "package_number": "N1",
             "status": "received", "status_title": "دریافت شده",
             "warehouse": "انبار دانش", "delivery_type": "توسط فروشنده",
             "created_at": "2026-12-20T10:00:00+03:30",
             "received_at": "2026-12-21T10:00:00+03:30",
             "products": [{"variant_id": "10", "delivered_count": 1},
                          {"variant_id": "11", "delivered_count": 1}]},
            {"package_id": "p2", "package_number": "N2",
             "status": "received", "status_title": "دریافت شده",
             "warehouse": "اسلام شهر", "delivery_type": "تحویل به انبار سیار",
             "created_at": "2026-12-20T11:00:00+03:30",
             "received_at": "2026-12-21T11:00:00+03:30",
             "products": [{"variant_id": "10", "delivered_count": 2},
                          {"variant_id": "99", "delivered_count": 5}]}]
        _del44, _al44, _unc44 = _alloc44(_open44, {}, _pkgs44)
        assert _del44 == {"1", "2"}, _del44  # split + multi-order
        assert _unc44 == {("3", "11"): 1}, _unc44  # partial, not delivered
        _split44 = [a for a in _al44 if a["order_id"] == "1"]
        assert {a["shipment_id"] for a in _split44} == {"p1", "p2"}
        assert all(a["ambiguous"] == 1 for a in _split44)  # variant shared
        assert any(a["allocation_method"] == "unallocated"
                   and a["allocated_quantity"] == 5 for a in _al44)
        with _tf44.TemporaryDirectory() as _td44:
            _can44 = _sq44.connect(f"{_td44}/canonical.db")
            _can44.execute("CREATE TABLE dk_orders(order_id INTEGER"
                           " PRIMARY KEY)")
            _can44.executemany("INSERT INTO dk_orders VALUES(?)",
                               [(1,), (2,), (3,), (7,)])
            _hist44 = [{"order_id": "7", "shipment_id": "s7",
                        "product_variant_id": "10", "quantity": 1,
                        "product_title": "کالا 10",
                        "order_status": "processed",
                        "order_status_title": "پردازش‌شده",
                        "serials": [{"serial": "X1",
                                     "order_shipped_at":
                                     "2026-12-21T12:00:00+03:30",
                                     "warehouse_title": "انبار دانش"}]}]
            _c44 = _sync44(_can44, _pkgs44, _hist44, _al44,
                           bot_db=f"{_td44}/bot.db")
            assert _c44["shipments"] == 3, _c44
            _bot44 = _sq44.connect(f"{_td44}/bot.db")
            _m44 = _mat44(_bot44, _can44)
            assert _m44["shipments"] == 3 and _m44["shipment_items"] >= 5
            from db import shipments_for_order as _sfo44
            from db import list_shipments as _ls44
            _t0 = _time44.perf_counter()
            _rows44 = await _sfo44(f"{_td44}/bot.db", "1")
            _all44, _tot44 = await _ls44(f"{_td44}/bot.db")
            assert (_time44.perf_counter() - _t0) < 0.5
            assert len(_rows44) == 2 and _tot44 == 3
            from handlers.orders import _shipment_lines as _sl44
            _txt44 = "\n".join(_sl44(_rows44))
            assert "محموله‌ها" in _txt44 and "N1" in _txt44
            _can44.close(); _bot44.close()
        check("shipment model v1.19.0", True,
              "split/multi-order/partial/ambiguous allocation, "
              "canonical+bot sync, detail lines, <500ms")
    except Exception as exc:
        import traceback as _tb44
        check("shipment model v1.19.0", False,
              " | ".join(_tb44.format_exc().strip().splitlines()[-3:])[:300])


    # 45. TWO-LAYER REFRESH v1.20.0 (بررسی سبک پنل): light layer
    # never calls catalog endpoints, records named meta + health
    # line; heavy layer owns catalog/settlements.
    try:
        import tempfile as _tf45
        from cache import refresh_all as _ra45
        from db import get_cache_meta as _gcm45, init_db as _init45
        from digikala_client import DigikalaClient as _DC45
        from monitoring import health_text as _ht45
        from notifier import DualNotifier as _DN45
        with _tf45.TemporaryDirectory() as _td45:
            _db45 = f"{_td45}/bot.db"
            await _init45(_db45)
            _cl45 = _DC45(mock_mode=True)
            async def _boom45(*a, **k):
                raise AssertionError("light layer called catalog endpoint")
            _cl45.get_products = _boom45
            _cl45.get_seller_products = _boom45
            _cl45.get_products_seller_total = _boom45
            _c45 = await _ra45(_cl45, _DN45("", ""), db_path=_db45,
                               notify=False, layer="light")
            assert _c45["layer"] == "light" and "products" not in _c45, _c45
            assert "new_orders" in _c45 and "order_status_flips" in _c45
            _meta45 = await _gcm45(_db45, "light_panel_check")
            assert _meta45 and "new_orders" in (_meta45.get("note") or "")
            assert "بررسی سبک پنل" in _ht45([], bot_db=_db45)
        check("two-layer refresh v1.20.0", True,
              "light 5min no catalog calls + named meta/health, heavy 30min")
    except Exception as exc:
        import traceback as _tb45
        check("two-layer refresh v1.20.0", False,
              " | ".join(_tb45.format_exc().strip().splitlines()[-3:])[:300])


    # 46. AUTO-SUPPLY v1.20.1: processed/warehouse-delivered items
    # become تأمین‌شده (backfill + future), manual actor/date kept,
    # cancelled/awaiting untouched, idempotent.
    try:
        import sqlite3 as _sq46
        import tempfile as _tf46
        from db import (auto_mark_delivered_procurement as _am46,
                        init_db as _init46)
        with _tf46.TemporaryDirectory() as _td46:
            _db46 = f"{_td46}/bot.db"
            await _init46(_db46)
            _c46 = _sq46.connect(_db46)
            for _oid, _st in (("1", "processed"),
                              ("2", "warehouse_received"),
                              ("3", "canceled"),
                              ("4", "awaiting_shipment")):
                _c46.execute(
                    "INSERT INTO orders(order_id,status,source)"
                    " VALUES(?,?,'digikala')", (_oid, _st))
                _c46.execute(
                    "INSERT INTO order_items(order_id,order_item_id,"
                    "product_variant_id,product_title,quantity)"
                    " VALUES(?,'',?, 't',1)", (_oid, f"v{_oid}"))
            _c46.execute(
                "CREATE TABLE IF NOT EXISTS order_item_procurement("
                "order_id TEXT NOT NULL, item_key TEXT NOT NULL,"
                "order_item_id TEXT, product_variant_id TEXT,"
                "product_title TEXT, procured_at TEXT,"
                "procured_by_platform TEXT,"
                "procured_by_chat_id INTEGER, procured_by_name TEXT,"
                "updated_at TEXT, PRIMARY KEY(order_id,item_key))")
            # manual mark under old i: key for processed order 1
            _c46.execute(
                "INSERT INTO order_item_procurement VALUES"
                "('1','i:old','old','v1','t','2026-12-20 01:53',"
                "'telegram',123,'Manual','2026-12-20 01:53')")
            _c46.commit(); _c46.close()
            _r46 = await _am46(_db46)
            assert _r46["converted"] == 2, _r46
            assert _r46["preserved_manual"] == 1, _r46
            assert _r46["system"] == 1, _r46
            _r46b = await _am46(_db46)
            assert _r46b["converted"] == 0, _r46b
            _c46 = _sq46.connect(_db46)
            _rows46 = dict(_c46.execute(
                "SELECT order_id, procured_by_name"
                " FROM order_item_procurement"
                " WHERE item_key LIKE 'v:%'").fetchall())
            assert _rows46 == {"1": "Manual",
                               "2": "خودکار (تحویل‌شده)"}, _rows46
            _c46.close()
        check("auto-supply delivered v1.20.1", True,
              "processed+warehouse marked, manual kept, "
              "cancelled/awaiting untouched, idempotent")
    except Exception as exc:
        import traceback as _tb46
        check("auto-supply delivered v1.20.1", False,
              " | ".join(_tb46.format_exc().strip().splitlines()[-3:])[:300])
    # 47. LABEL PDF + COUNTS REPORT v1.21.0: PC-<variant> column in
    # generated PDF text, brand+title order, سایز/رنگ extraction.
    try:
        import reports as _rep46
        _orders46 = [{"order_id": "396307659", "status": "awaiting_shipment",
                      "created_at": "2026-12-21", "ship_deadline": "2026-12-23",
                      "amount": 1000000,
                      "items": [{"product_title": "مهره دستبند مدل کوارتز طبیعی دفرمه کد SN2737 | گارانتی اصالت و سلامت فیزیکی کالا",
                                 "dkp": "23532737", "product_variant_id": "93707244",
                                 "quantity": 1, "unit_price": 1000000,
                                 "amount": 1000000, "purchase_price_rial": 700000},
                                {"product_title": "گردنبند زنانه بند چرمی مدل BC28 | طوسی | گارانتی اصالت و سلامت فیزیکی کالا",
                                 "dkp": "23170228", "product_variant_id": "93832830",
                                 "quantity": 1, "unit_price": 1000000,
                                 "amount": 1000000, "purchase_price_rial": 700000}]}]
        _pdf46, _stats46 = _rep46.build_open_orders_pdf(_orders46)
        assert _pdf46[:4] == b"%PDF" and _stats46["items"] == 2
        assert _rep46.variant_attribute_text(_orders46[0]["items"][1]) == "طوسی"
        assert _rep46.variant_attribute_text(_orders46[0]["items"][0]) == "—"
        assert _rep46.label_title_text(_orders46[0]["items"][0]).endswith("SN2737")
        import subprocess as _sp46, tempfile as _tf46
        with _tf46.NamedTemporaryFile(suffix=".pdf") as _f46:
            _f46.write(_pdf46); _f46.flush()
            _text46 = _sp46.run(["pdftotext", _f46.name, "-"],
                                capture_output=True, text=True,
                                timeout=30).stdout
        assert "PC-93707244" in _text46, _text46[:500]
        assert "PC-93832830" in _text46, _text46[:500]
        check("label PDF v1.21.0", True,
              "PC-<variant> in PDF text, brand/title order, سایز/رنگ")
    except Exception as exc:
        import traceback as _tb46
        check("label PDF v1.21.0", False,
              " | ".join(_tb46.format_exc().strip().splitlines()[-3:])[:300])



    # 48. SHIPMENT STATUS FILTER v1.22.0: full Digikala status set
    # (panel package_statuses + spec error + parcel history enum),
    # zero-count buttons, filtered list/counts, pagination callback.
    try:
        import sqlite3 as _sq48
        import tempfile as _tf48
        from db import (init_db as _init48, list_shipments as _ls48,
                        shipment_status_counts as _sc48)
        from shipments import SHIPMENT_STATUS_FILTERS as _F48
        from handlers.orders import _shipment_filter_rows as _rows48
        _keys48 = [k for k, _l, _t in _F48]
        assert _keys48 == ["new", "received", "partially_received",
                           "rejected", "error", "deleted",
                           "processed", "canceled", "returned"], _keys48
        with _tf48.TemporaryDirectory() as _td48:
            _db48 = f"{_td48}/bot.db"
            await _init48(_db48)
            _c48 = _sq48.connect(_db48)
            _c48.execute("DELETE FROM shipment_items")
            _c48.execute("DELETE FROM shipments")
            for _i, (_k, _l, _t) in enumerate(_F48):
                for _j in range(_i % 3):
                    _c48.execute(
                        "INSERT INTO shipments(shipment_id,"
                        "shipment_type,status_key,status_title)"
                        " VALUES(?,?,?,?)",
                        (f"s{_i}-{_j}", _t, _k, _l))
            _c48.commit(); _c48.close()
            _counts48 = await _sc48(_db48)
            for _i, (_k, _l, _t) in enumerate(_F48):
                assert _counts48.get(_k, 0) == _i % 3, (_k, _counts48)
                _r48, _tot48 = await _ls48(_db48, limit=2, offset=0,
                                            status=_k)
                assert _tot48 == _i % 3, (_k, _tot48)
                assert all(r["status_key"] == _k for r in _r48)
            _all48, _tall48 = await _ls48(_db48, limit=50, offset=0)
            assert _tall48 == sum(_counts48.values())
        _btns48 = [b for row in _rows48({"received": 7}, "received")
                   for b in row]
        assert len(_btns48) == 10, len(_btns48)
        assert any("دریافت ناقص" in b.text and "۰" in b.text
                   for b in _btns48)
        assert any(b.callback_data == "orders:shipments:received:0"
                   and b.text.startswith("✅") for b in _btns48)
        check("shipment status filter v1.22.0", True,
              "9 Digikala statuses + همه, counts/filter/pagination")
    except Exception as exc:
        import traceback as _tb48
        check("shipment status filter v1.22.0", False,
              " | ".join(_tb48.format_exc().strip().splitlines()[-3:])[:300])

    # 49. PHOTO SCORING + MILAD PHOTO-ISSUES v1.23.0: scorer range/
    # ordering on synthetic images, one-main selection tie-break,
    # threshold/problematic counts derived from a temp canonical,
    # Milad+manager allowed, stranger denied (gate + handler).
    try:
        import importlib.util as _ilu49, json as _json49
        import sqlite3 as _sq49, tempfile as _tf49
        from types import SimpleNamespace as _SN49
        _spec49 = _ilu49.spec_from_file_location(
            "score_basalam_photos49", "digikala/score_basalam_photos.py")
        _sc49 = _ilu49.module_from_spec(_spec49); _spec49.loader.exec_module(_sc49)
        assert abs(sum(_sc49.WEIGHTS.values()) - 1.0) < 1e-9
        assert 0 < _sc49.ACCEPTABLE_THRESHOLD < 1
        from PIL import Image as _Img49, ImageDraw as _Draw49
        with _tf49.TemporaryDirectory() as _td49:
            def _mk49(name, bg, draw):
                _im = _Img49.new("RGB", (800, 800), bg)
                draw(_Draw49.Draw(_im))
                _path = f"{_td49}/{name}.jpg"; _im.save(_path); return _path
            _clean = _mk49("clean", (255, 255, 255), lambda d: d.ellipse(
                [90, 90, 710, 710], fill=(30, 90, 160)))
            _dark = _mk49("dark", (25, 25, 28), lambda d: d.ellipse(
                [90, 90, 710, 710], fill=(200, 170, 60)))
            _hand = _mk49("hand", (240, 235, 225), lambda d: (
                d.rectangle([0, 300, 800, 800], fill=(222, 172, 138)),
                d.ellipse([300, 80, 520, 300], fill=(30, 90, 160))))
            _r_clean = _sc49.score_image(_clean, "دستبند عقیق")
            _r_dark = _sc49.score_image(_dark, "دستبند عقیق")
            _r_hand = _sc49.score_image(_hand, "دستبند عقیق")
            for _r in (_r_clean, _r_dark, _r_hand):
                assert 0 <= _r["score"] <= 1, _r
                assert set(_sc49.WEIGHTS) <= set(_r["components"]) and "fixability" in _r["components"]
            assert _r_clean["score"] > _r_dark["score"] > _r_hand["score"], \
                (_r_clean["score"], _r_dark["score"], _r_hand["score"])
            # uniform dark background alone must not sink near 0
            assert _r_dark["score"] > 0.45, _r_dark
            assert "hand_or_model" in _r_hand["reasons"] or \
                "skin_tones" in _r_hand["reasons"], _r_hand["reasons"]
            assert _sc49.score_image(f"{_td49}/missing.jpg", "x")["score"] == 0
            # temp canonical: selection + problematic derivation
            _cdb49 = f"{_td49}/canonical.db"
            _c49 = _sq49.connect(_cdb49)
            _c49.executescript(
                "CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY,"
                " title TEXT, url TEXT, deleted_at TEXT);"
                "CREATE TABLE basalam_photos(id INTEGER PRIMARY KEY,"
                " pid INTEGER, position INTEGER, url TEXT, file_hash TEXT,"
                " file_path TEXT);"
                "CREATE TABLE matches(dkp TEXT PRIMARY KEY,"
                " basalam_pid INTEGER, deleted_at TEXT);"
                "CREATE TABLE dk_products(dkp TEXT PRIMARY KEY,"
                " panel_status TEXT);")
            _sc49.ensure_schema(_c49)
            for _pid, _title in [(11, "کالای خوب"), (12, "کالای بد"),
                                 (13, "بدون عکس")]:
                _c49.execute("INSERT INTO basalam_products VALUES(?,?,?,NULL)",
                             (_pid, _title, f"https://basalam.com/p/{_pid}"))
            # pid 11: tie at top score -> earlier position wins
            for _id, _pid, _pos, _score in [(1, 11, 2, 0.9), (2, 11, 1, 0.9),
                                            (3, 11, 3, 0.4), (4, 12, 1, 0.3)]:
                _c49.execute("INSERT INTO basalam_photos VALUES(?,?,?,?,?,?)",
                             (_id, _pid, _pos, f"https://x/{_id}.jpg",
                              f"h{_id}", _clean))
                _c49.execute(
                    "INSERT INTO basalam_photo_scores(photo_id,pid,"
                    "scorer_version,score,score_percent,acceptable,"
                    "threshold,components_json,reasons_json,file_hash,"
                    "width,height,scored_at) VALUES"
                    "(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (_id, _pid, _sc49.SCORER_VERSION, _score,
                     _score * 100,
                     1 if _score >= _sc49.ACCEPTABLE_THRESHOLD else 0,
                     _sc49.ACCEPTABLE_THRESHOLD, "{}", "[]", f"h{_id}",
                     800, 800, "2026-12-22T00:00:00+00:00"))
            assert _sc49.reselect_mains(_c49, "2026-12-22T00:00:00+00:00") == 2
            _main49 = dict(_c49.execute(
                "SELECT pid, photo_id FROM basalam_product_main_photo"))
            assert _main49 == {11: 2, 12: 4}, _main49
            _sc49.sync_config(_c49, "2026-12-22T00:00:00+00:00")
            _tag49 = _sc49.recompute_tags(_c49, "2026-12-22T00:00:00+00:00")
            assert _tag49["tags_active"] == 2 and _tag49["tags_added"] == 2
            # a new acceptable photo clears the tag (history kept)
            _c49.execute("INSERT INTO basalam_photos VALUES(5,12,2,"
                         "'https://x/5.jpg','h5',?)", (_clean,))
            _c49.execute(
                "INSERT INTO basalam_photo_scores(photo_id,pid,"
                "scorer_version,score,score_percent,acceptable,"
                "threshold,components_json,reasons_json,file_hash,"
                "width,height,scored_at) VALUES"
                "(5,12,?,0.95,95,1,?,'{}','[]','h5',800,800,"
                "'2026-12-22T01:00:00+00:00')",
                (_sc49.SCORER_VERSION, _sc49.ACCEPTABLE_THRESHOLD))
            _sc49.reselect_mains(_c49, "2026-12-22T01:00:00+00:00")
            _tag49 = _sc49.recompute_tags(_c49, "2026-12-22T01:00:00+00:00")
            assert _tag49["tags_removed"] == 1 and _tag49["tags_active"] == 1
            assert _c49.execute(
                "SELECT COUNT(*) FROM basalam_product_photo_tags "
                "WHERE pid=12 AND active=0 AND cleared_at IS NOT NULL"
            ).fetchone()[0] == 1
            # restore the two-tag state for the handler assertions
            _c49.execute("DELETE FROM basalam_photo_scores WHERE photo_id=5")
            _c49.execute("DELETE FROM basalam_photos WHERE id=5")
            _sc49.reselect_mains(_c49, "2026-12-22T02:00:00+00:00")
            _sc49.recompute_tags(_c49, "2026-12-22T02:00:00+00:00")
            # park tags v1.24.0: parked queue-top product leaves the
            # registration queue; needs-new-photo joins Milad's list;
            # a new photo soft-clears the park (history kept)
            for _col49 in ("stock INTEGER", "price_toman INTEGER",
                           "original_price_toman INTEGER"):
                _c49.execute(f"ALTER TABLE basalam_products ADD {_col49}")
            _c49.execute("UPDATE basalam_products SET stock=10")
            _q49 = lambda: [r[0] for r in _c49.execute(
                "SELECT pid FROM v_digikala_registration_queue")]
            assert _q49() == [11], _q49()
            _park49 = _sc49.park_products(_c49, [
                {"pid": 11, "reason_category": "needs_new_photo",
                 "reason_code": "single_bead_no_single_photo",
                 "detail_fa": "بدون عکس تک‌مهره",
                 "needed_fa": "عکس یک مهرهٔ تنها"},
                {"pid": 13, "reason_category": "needs_new_photo",
                 "reason_code": "no_photo",
                 "detail_fa": "بدون عکس",
                 "needed_fa": "عکس کالا روی پس‌زمینهٔ سفید"}],
                "2026-12-22T03:00:00+00:00", "preflight")
            assert _park49["park_added"] == 2, _park49
            assert _q49() == [], _q49()
            _c49.execute("INSERT INTO basalam_photos VALUES(6,13,1,"
                         "'https://x/6.jpg','h6',?)", (_clean,))
            _clr49 = _sc49.clear_stale_park_tags(
                _c49, "2026-12-22T04:00:00+00:00")
            assert _clr49["park_cleared_by"] == \
                {"new_photo_arrived": 1}, _clr49
            assert _c49.execute(
                "SELECT COUNT(*) FROM basalam_registration_park_tags "
                "WHERE pid=13 AND active=0 AND cleared_at IS NOT NULL"
            ).fetchone()[0] == 1
            _c49.commit(); _c49.close()
            import handlers.photo_issues as _pi49
            _orig49 = _pi49.canonical_path
            _pi49.canonical_path = lambda: _cdb49
            try:
                _counts49 = _pi49.photo_issue_counts()
                assert _counts49 == {"all": 3, "nophoto": 1,
                                     "lowscore": 1, "retake": 1}, _counts49
                _rows49, _tot49, _ = _pi49.list_photo_issues("all", 0)
                assert _tot49 == 3 and \
                    [r["pid"] for r in _rows49] == [13, 12, 11]
                _rrows49, _rtot49, _ = _pi49.list_photo_issues("retake", 0)
                assert _rtot49 == 1 and _rrows49[0]["pid"] == 11
                _rtext49, _ = _pi49.render_photo_issues("retake", 0)
                assert "عکس درست" in _rtext49 and \
                    "عکس یک مهرهٔ تنها" in _rtext49, _rtext49
                _text49, _kb49 = _pi49.render_photo_issues("all", 0)
                assert "بدون عکس" in _text49 and "صفحه ۱ از ۱" in _text49
                assert "مجموع ۳" in _text49
                # access: Milad + manager allowed, stranger denied
                import admins as _adm49
                from handlers.access import access_gate as _gate49
                from telegram.ext import ApplicationHandlerStop as _Stop49
                class _M49:
                    def __init__(self, text=""):
                        self.text = text; self.texts = []
                    async def reply_text(self, text, **kw):
                        self.texts.append(text); return self
                def _u49(uid, text="🖼 عکس‌های مشکل‌دار", query=None):
                    _m = _M49(text)
                    return _SN49(message=_m, effective_message=_m,
                                 callback_query=query,
                                 effective_user=_SN49(id=uid),
                                 effective_chat=_SN49(id=uid))
                _milad49 = _adm49.STOCK_USERS[0]
                _ctx49 = _SN49(bot_data={"platform": _milad49[0]}, args=[])
                assert _pi49.can_see_photo_issues(_u49(_milad49[1]), _ctx49)
                await _gate49(_u49(_milad49[1]), _ctx49)  # must not stop
                _mgr49 = _adm49.ADMIN_CHATS[0]
                _mctx49 = _SN49(bot_data={"platform": _mgr49[0]}, args=[])
                assert _pi49.can_see_photo_issues(_u49(_mgr49[1]), _mctx49)
                assert not _pi49.can_see_photo_issues(_u49(999999), _ctx49)
                try:
                    await _gate49(_u49(999999), _ctx49)
                    raise AssertionError("stranger photo-issues gate")
                except _Stop49:
                    pass
                _sm49 = _M49("🖼 عکس‌های مشکل‌دار")
                _su49 = _u49(999999); _su49.message = _sm49
                _su49.effective_message = _sm49
                await _pi49.photo_issues_command(_su49, _ctx49)
                assert "فعال نیست" in _sm49.texts[0], _sm49.texts
                _mm49 = _M49("🖼 عکس‌های مشکل‌دار")
                _mu49 = _u49(_milad49[1]); _mu49.message = _mm49
                _mu49.effective_message = _mm49
                await _pi49.photo_issues_command(_mu49, _ctx49)
                assert "عکس‌های مشکل‌دار" in _mm49.texts[0], _mm49.texts
            finally:
                _pi49.canonical_path = _orig49
        check("photo scoring + Milad list v1.24.0", True,
              "scorer ordering/caps, tie-break main, derived counts, "
              "Milad+manager allowed, stranger denied")
    except Exception as exc:
        import traceback as _tb49
        check("photo scoring + Milad list v1.24.0", False,
              " | ".join(_tb49.format_exc().strip().splitlines()[-3:])[:300])



    # 50. BASALAM-ONLY ANALYTICS FOR MILAD v1.25.0: seller scope —
    # Milad sees ONLY Basalam analytics (no Digikala string in any
    # rendered page/report/bundle), alert CAP worst case (all 6,606
    # products trigger at once -> exactly one bundle, <=5 items,
    # bounded length), dedupe/ack/cooldown/auto-resolve, morning
    # count+top5 bounded, weekly <=20 items, snapshot idempotent,
    # stale-price baseline label, Milad+manager allowed, stranger
    # denied, renders <500ms.
    try:
        import sqlite3 as _sq50, tempfile as _tf50, time as _time50
        from datetime import date as _date50, timedelta as _td50
        from types import SimpleNamespace as _SN50
        import basalam_analytics as _ba50
        import handlers.basalam_analytics as _hb50
        with _tf50.TemporaryDirectory() as _tdir50:
            _cdb50 = f"{_tdir50}/canonical.db"
            _c50 = _sq50.connect(_cdb50)
            _c50.executescript(
                "CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY,"
                " title TEXT, price_toman INTEGER,"
                " original_price_toman INTEGER, discount_pct REAL,"
                " discount_ends TEXT, stock INTEGER, sales_count INTEGER,"
                " rating REAL, review_count INTEGER, category_path TEXT,"
                " url TEXT, fetched_at TEXT, deleted_at TEXT);"
                "CREATE TABLE basalam_price_history(id INTEGER PRIMARY"
                " KEY, pid INTEGER, price_toman INTEGER,"
                " original_price_toman INTEGER, stock INTEGER,"
                " observed_at TEXT);"
                "CREATE TABLE meta_kv(key TEXT PRIMARY KEY, value TEXT);")
            _today50 = _date50.today()
            _yday50 = _today50 - _td50(days=1)
            # 6,606 products, all with sales; price jumps +20% today:
            # the seller's worst case — every product triggers at once.
            _c50.executemany(
                "INSERT INTO basalam_products VALUES"
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                [(pid, f"کالای باسلام {pid}", 120000, 120000, 0, None,
                  5, 10 + pid % 50, 4.5, 3, "سنگ های قیمتی",
                  f"https://basalam.com/p/{pid}",
                  "2026-12-22T00:00:00+00:00")
                 for pid in range(1, 6607)])
            _c50.commit()
            _ba50.ensure_schema(_c50)
            # yesterday snapshot at old price, today at new price
            _c50.execute("UPDATE basalam_products SET price_toman=100000")
            _c50.commit()
            _snap50 = _ba50.take_snapshot(_c50, _yday50.isoformat())
            assert _snap50["products"] == 6606, _snap50
            _c50.execute("UPDATE basalam_products SET price_toman=120000")
            _c50.commit()
            _ba50.take_snapshot(_c50, _today50.isoformat())
            # snapshot idempotent: same day again, same row count
            _ba50.take_snapshot(_c50, _today50.isoformat())
            assert _c50.execute(
                "SELECT COUNT(*) FROM basalam_daily_snapshots"
            ).fetchone()[0] == 2 * 6606
            _res50 = _ba50.compute_alerts(_c50, _today50)
            assert _res50["candidates"] == 6606, _res50
            assert _res50["created"] == 6606, _res50
            # dedupe: recompute creates nothing new
            _res50b = _ba50.compute_alerts(_c50, _today50)
            assert _res50b["created"] == 0, _res50b
            # THE CAP: one bundle, <=5 items, bounded, overflow count
            _bundle50 = _ba50.build_alert_bundle(_c50, _today50)
            assert _bundle50 is not None
            _btext50, _bids50, _bover50 = _bundle50
            assert len(_bids50) == 5, _bids50
            assert _bover50 == 6606 - 5, _bover50
            assert len(_btext50) <= _ba50.BUNDLE_MAX_CHARS
            assert "دیجی‌کالا" not in _btext50 and "DKP" not in _btext50
            _ba50.mark_bundle_sent(_c50, _bids50, _bover50, _today50)
            # second bundle same day: refused
            assert _ba50.build_alert_bundle(_c50, _today50) is None
            # ack snoozes; acked alert leaves the new inbox
            assert _ba50.ack_alert(_c50, _bids50[0], "bale:test")
            _rows50, _tot50 = _ba50.pending_alerts(_c50, "seen", 0, 5)
            assert _tot50 == 1 and _rows50[0]["id"] == _bids50[0]
            # state alert auto-resolve (stock cover, verified flag on)
            _c50.execute(
                "INSERT OR REPLACE INTO meta_kv VALUES"
                "('basalam_analytics_stock_verified','1')")
            _c50.execute(
                "UPDATE basalam_daily_snapshots SET sales_count=0"
                " WHERE snapshot_date=?", (_yday50.isoformat(),))
            _c50.execute(
                "UPDATE basalam_products SET stock=1 WHERE pid=1")
            _c50.execute(
                "UPDATE basalam_daily_snapshots SET stock=1"
                " WHERE pid=1 AND snapshot_date=?",
                (_today50.isoformat(),))
            _c50.commit()
            _ba50.compute_alerts(_c50, _today50)
            assert _c50.execute(
                "SELECT COUNT(*) FROM basalam_alerts"
                " WHERE alert_type='stock_cover' AND status='new'"
            ).fetchone()[0] >= 1
            _c50.execute("UPDATE basalam_products SET stock=500")
            _c50.execute(
                "UPDATE basalam_daily_snapshots SET stock=500"
                " WHERE snapshot_date=?", (_today50.isoformat(),))
            _c50.commit()
            _ba50.compute_alerts(_c50, _today50)
            assert _c50.execute(
                "SELECT COUNT(*) FROM basalam_alerts"
                " WHERE alert_type='stock_cover' AND status='new'"
            ).fetchone()[0] == 0, "stock_cover did not auto-resolve"
            # reports bounded; weekly <=20 numbered items
            _morning50 = _ba50.morning_report(_c50, _today50)
            assert len(_morning50) <= _ba50.MORNING_MAX_CHARS
            _weekly50 = _ba50.weekly_report(_c50, _today50)
            assert len(_weekly50) <= _ba50.WEEKLY_MAX_CHARS
            _items50 = [l for l in _weekly50.splitlines()
                        if l[:2].rstrip(".").isdigit()
                        or (len(l) > 2 and l[1] == "." )]
            assert len(_items50) <= 20, len(_items50)
            for _txt50 in (_morning50, _weekly50):
                assert "دیجی‌کالا" not in _txt50 and "DKP" not in _txt50
            _c50.commit(); _c50.close()
            # section renders: all pages, no Digikala, <500ms each
            _orig50 = _hb50.canonical_path
            _hb50.canonical_path = lambda: _cdb50
            try:
                for _key50, _lbl50 in _hb50.SECTIONS:
                    _t050 = _time50.perf_counter()
                    _txt50, _kb50 = _hb50.render_page(_key50, "-", 0)
                    _ms50 = (_time50.perf_counter() - _t050) * 1000
                    assert _ms50 < 500, (_key50, _ms50)
                    assert "دیجی‌کالا" not in _txt50, _key50
                    assert "DKP" not in _txt50, _key50
                _stale50, _ = _hb50.render_page("stale", "14", 0)
                assert "از ۲۹ آذر" in _stale50, _stale50[:300]
                # access: Milad + manager allowed, stranger denied
                import admins as _adm50
                from handlers.access import (access_gate as _gate50,
                                             milad_keyboard as _mkb50,
                                             MILAD_GUIDE_TEXT as _mg50)
                from telegram.ext import ApplicationHandlerStop as _Stop50
                assert "تحلیل باسلام" in _mg50
                assert any(b.text == "📊 تحلیل باسلام"
                           for r in _mkb50().keyboard for b in r)
                class _M50:
                    def __init__(self, text=""):
                        self.text = text; self.texts = []
                    async def reply_text(self, text, **kw):
                        self.texts.append(text); return self
                def _u50(uid, text="📊 تحلیل باسلام", query=None):
                    _m = _M50(text)
                    return _SN50(message=_m, effective_message=_m,
                                 callback_query=query,
                                 effective_user=_SN50(id=uid),
                                 effective_chat=_SN50(id=uid))
                _milad50 = _adm50.STOCK_USERS[0]
                _ctx50 = _SN50(bot_data={"platform": _milad50[0]},
                               args=[])
                assert _hb50.can_see_basalam_analytics(
                    _u50(_milad50[1]), _ctx50)
                await _gate50(_u50(_milad50[1]), _ctx50)
                _mgr50 = _adm50.ADMIN_CHATS[0]
                _mctx50 = _SN50(bot_data={"platform": _mgr50[0]},
                                args=[])
                assert _hb50.can_see_basalam_analytics(
                    _u50(_mgr50[1]), _mctx50)
                assert not _hb50.can_see_basalam_analytics(
                    _u50(999999), _ctx50)
                try:
                    await _gate50(_u50(999999), _ctx50)
                    raise AssertionError("stranger basalam gate")
                except _Stop50:
                    pass
                _sm50 = _M50("📊 تحلیل باسلام")
                _su50 = _u50(999999); _su50.message = _sm50
                _su50.effective_message = _sm50
                await _hb50.basalam_analytics_command(_su50, _ctx50)
                assert "فعال نیست" in _sm50.texts[0], _sm50.texts
                _mm50 = _M50("📊 تحلیل باسلام")
                _mu50 = _u50(_milad50[1]); _mu50.message = _mm50
                _mu50.effective_message = _mm50
                await _hb50.basalam_analytics_command(_mu50, _ctx50)
                assert "تحلیل باسلام" in _mm50.texts[0], _mm50.texts
                assert "دیجی‌کالا" not in _mm50.texts[0]
            finally:
                _hb50.canonical_path = _orig50
        check("basalam analytics Milad v1.25.0", True,
              "only-Basalam renders, alert cap worst case 6606->1 "
              "bundle/5 items, dedupe/ack/auto-resolve, morning+"
              "weekly bounded, Milad+manager allowed, stranger denied")
    except Exception:
        import traceback as _tb50
        check("basalam analytics Milad v1.25.0", False,
              " | ".join(_tb50.format_exc().strip().splitlines()[-3:])[:300])


    # 51. BASALAM REPORT MARKER RELIABILITY v1.25.1: a failed Bale
    # send must NOT claim the once-per-day marker (v1.25.0 claimed
    # before sending and ignored the result — one failed send lost
    # that day's report silently). Simulated end to end through the
    # scheduler: Saturday morning+weekly send failure leaves both
    # markers unclaimed, the catch-up retry sends each exactly
    # once, a third attempt sends nothing; same for the daily
    # compute/alert bundle. Recipients: Milad only, never managers.
    try:
        import sqlite3 as _sq51, tempfile as _tf51
        from datetime import datetime as _dt51
        import basalam_analytics as _ba51
        import scheduler as _sched51
        from utils import TEHRAN_TZ as _tz51
        with _tf51.TemporaryDirectory() as _tdir51:
            _cdb51 = f"{_tdir51}/canonical.db"
            _bdb51 = f"{_tdir51}/bot.db"
            _c51 = _sq51.connect(_cdb51)
            _c51.executescript(
                "CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY,"
                " title TEXT, price_toman INTEGER,"
                " original_price_toman INTEGER, discount_pct REAL,"
                " discount_ends TEXT, stock INTEGER, sales_count INTEGER,"
                " rating REAL, review_count INTEGER, category_path TEXT,"
                " url TEXT, fetched_at TEXT, deleted_at TEXT);"
                "CREATE TABLE basalam_price_history(id INTEGER PRIMARY"
                " KEY, pid INTEGER, price_toman INTEGER,"
                " original_price_toman INTEGER, stock INTEGER,"
                " observed_at TEXT);"
                "CREATE TABLE meta_kv(key TEXT PRIMARY KEY, value TEXT);")
            _c51.executemany(
                "INSERT INTO basalam_products VALUES"
                "(?,?,?,?,?,?,?,?,?,?,?,?,?,NULL)",
                [(pid, f"کالای باسلام {pid}", 100000, 100000, 0, None,
                  5, 10, 4.5, 3, "سنگ های قیمتی",
                  f"https://basalam.com/p/{pid}",
                  "2026-12-25T00:00:00+00:00")
                 for pid in range(1, 4)])
            _c51.commit()
            _ba51.ensure_schema(_c51)
            _ba51.take_snapshot(_c51, "2026-12-25")  # baseline (Fri)
            _c51.commit(); _c51.close()
            _b51 = _sq51.connect(_bdb51)
            _b51.executescript(
                "CREATE TABLE notifications_log(id INTEGER PRIMARY KEY"
                " AUTOINCREMENT, platform TEXT, user_id INTEGER,"
                " kind TEXT, text TEXT, created_at TEXT NOT NULL"
                " DEFAULT (datetime('now')));"
                "CREATE UNIQUE INDEX ux_notif51"
                " ON notifications_log(kind, text);")
            _b51.commit(); _b51.close()

            def _markers51():
                _db51 = _sq51.connect(_bdb51)
                try:
                    return {(r[0], r[1]) for r in _db51.execute(
                        "SELECT kind, text FROM notifications_log")}
                finally:
                    _db51.close()

            class _FakeNotifier51:
                def __init__(self):
                    self.fail = True
                    self.sent = []      # (chat_id, text) successes
                    self.attempts = 0
                async def send_bale(self, chat_id, text, reply_markup=None):
                    self.attempts += 1
                    if self.fail:
                        return False
                    self.sent.append((chat_id, text))
                    return True
                async def send_telegram(self, chat_id, text,
                                        reply_markup=None):
                    self.attempts += 1
                    if self.fail:
                        return False
                    self.sent.append((chat_id, text))
                    return True

            _fake51 = _FakeNotifier51()
            _orig_db51 = _sched51.settings.database_path
            _orig_cp51 = _ba51.canonical_path
            _sched51.settings.database_path = _bdb51
            _ba51.canonical_path = lambda: _cdb51
            try:
                # Saturday 2026-12-26 09:05 Tehran: morning + weekly.
                _sat51 = _dt51(2026, 12, 26, 9, 5, tzinfo=_tz51)
                assert _sat51.weekday() == 5
                _r51 = await _sched51.basalam_morning_report(
                    _fake51, _sat51)
                assert _r51 is False and not _fake51.sent, _fake51.sent
                _m51 = _markers51()
                assert ("basalam_morning_report",
                        "basalam_morning:2026-12-26") not in _m51, _m51
                assert ("basalam_weekly_report",
                        "basalam_weekly:2026-12-26") not in _m51, _m51
                # catch-up retry with Bale back: each exactly once
                _fake51.fail = False
                _r51 = await _sched51.basalam_morning_report(
                    _fake51, _sat51)
                assert _r51 is True, _r51
                assert len(_fake51.sent) == 2, _fake51.sent
                _m51 = _markers51()
                assert ("basalam_morning_report",
                        "basalam_morning:2026-12-26") in _m51
                assert ("basalam_weekly_report",
                        "basalam_weekly:2026-12-26") in _m51
                # third attempt: nothing more sent
                _att51 = _fake51.attempts
                _r51 = await _sched51.basalam_morning_report(
                    _fake51, _sat51)
                assert _r51 is False
                assert _fake51.attempts == _att51, _fake51.attempts
                assert len(_fake51.sent) == 2
                # recipients: Milad (stock user) only, no managers
                import admins as _adm51
                _chats51 = {c for c, _t in _fake51.sent}
                assert _chats51 == {_adm51.STOCK_USERS[0][1]}, _chats51
                assert not (_chats51
                            & {c for _p, c in _adm51.ADMIN_CHATS})
                for _c51x, _t51 in _fake51.sent:
                    assert "دیجی‌کالا" not in _t51 and "DKP" not in _t51
                # alert bundle: price jump Sunday -> bundle send
                # failure leaves the compute marker unclaimed
                _c51 = _sq51.connect(_cdb51)
                _c51.execute("UPDATE basalam_products"
                             " SET price_toman=120000")
                _c51.commit(); _c51.close()
                _sun51 = _dt51(2026, 12, 27, 8, 35, tzinfo=_tz51)
                _fake51.fail = True
                _before51 = len(_fake51.sent)
                _r51 = await _sched51.basalam_daily_compute(
                    _fake51, _sun51)
                assert _r51 is False
                assert len(_fake51.sent) == _before51
                assert ("basalam_daily_compute",
                        "basalam_daily_compute:2026-12-27") \
                    not in _markers51()
                _fake51.fail = False
                _r51 = await _sched51.basalam_daily_compute(
                    _fake51, _sun51)
                assert _r51 is True
                assert len(_fake51.sent) == _before51 + 1, _fake51.sent
                assert ("basalam_daily_compute",
                        "basalam_daily_compute:2026-12-27") \
                    in _markers51()
                _att51 = _fake51.attempts
                _r51 = await _sched51.basalam_daily_compute(
                    _fake51, _sun51)
                assert _r51 is False
                assert _fake51.attempts == _att51
                # marker release helper rolls a claim back
                from db import (notification_already_recorded as _rec51,
                                notification_release as _rel51,
                                notification_sent_once as _once51)
                assert await _once51(_bdb51, "probe51", "k51")
                assert await _rec51(_bdb51, "probe51", "k51")
                assert await _rel51(_bdb51, "probe51", "k51")
                assert not await _rec51(_bdb51, "probe51", "k51")
            finally:
                _sched51.settings.database_path = _orig_db51
                _ba51.canonical_path = _orig_cp51
        check("basalam report marker reliability v1.25.1", True,
              "send failure leaves morning/weekly/compute markers "
              "unclaimed, catch-up retry sends exactly once, third "
              "attempt sends nothing, Milad-only recipients")
    except Exception:
        import traceback as _tb51
        check("basalam report marker reliability v1.25.1", False,
              " | ".join(_tb51.format_exc().strip().splitlines()[-3:])[:300])

    # 52. central DB connection helper v1.25.2: explicit
    # busy_timeout + foreign_keys on async and sync connections,
    # and no scattered raw connects left in runtime modules.
    try:
        import tempfile as _tf52
        from dbconn import connect as _conn52, connect_sync as _cs52
        with _tf52.TemporaryDirectory() as _td52:
            _p52 = f"{_td52}/t.db"
            async with _conn52(_p52) as _db52:
                _bt = (await (await _db52.execute(
                    "PRAGMA busy_timeout")).fetchone())[0]
                _fk = (await (await _db52.execute(
                    "PRAGMA foreign_keys")).fetchone())[0]
                assert _bt == 5000 and _fk == 1, (_bt, _fk)
                await _db52.execute(
                    "CREATE TABLE parent(id INTEGER PRIMARY KEY)")
                await _db52.execute(
                    "CREATE TABLE child(pid INTEGER REFERENCES parent(id))")
                await _db52.commit()
                _blocked = False
                try:
                    await _db52.execute(
                        "INSERT INTO child VALUES (999)")
                    await _db52.commit()
                except Exception:
                    _blocked = True
                assert _blocked, "FK violation not enforced (async)"
            _c52 = _cs52(_p52, busy_timeout_ms=30000)
            assert _c52.execute(
                "PRAGMA busy_timeout").fetchone()[0] == 30000
            assert _c52.execute(
                "PRAGMA foreign_keys").fetchone()[0] == 1
            _blocked = False
            try:
                _c52.execute("INSERT INTO child VALUES (998)")
                _c52.commit()
            except Exception:
                _blocked = True
            assert _blocked, "FK violation not enforced (sync)"
            _c52.close()
        import re as _re52
        for _f52 in ("db.py", "canonical_sync.py", "cache.py",
                     "catalog_sync.py", "match_suggest.py",
                     "stock_queue.py", "eventlog.py", "monitoring.py",
                     "basalam_analytics.py", "handlers/orders.py",
                     "handlers/basalam_analytics.py",
                     "handlers/photo_issues.py"):
            _src52 = (HERE / _f52).read_text(encoding="utf-8")
            assert not _re52.search(
                r"(aiosqlite|sqlite3|_sq|_aiosqlite)\.connect\(",
                _src52), f"raw connect left in {_f52}"
        check("central db connection helper v1.25.2", True,
              "busy_timeout+foreign_keys enforced async+sync, "
              "no raw connects in runtime modules")
    except Exception:
        import traceback as _tb52
        check("central db connection helper v1.25.2", False,
              " | ".join(_tb52.format_exc().strip().splitlines()[-3:])[:300])

    # 53. v1.25.3 review fixes: monitoring export_stale must look at
    # canonical.sql.gz (gzip export replaced canonical.sql, so the
    # stale check silently never fired), and dbconn.connect_sync must
    # close the connection when PRAGMA setup raises.
    try:
        _mon53 = (HERE / "monitoring.py").read_text(encoding="utf-8")
        assert '"canonical.sql.gz"' in _mon53, "export path not .gz"
        assert '"canonical.sql"' not in _mon53, "stale canonical.sql path"
        import dbconn as _dbc53
        _closed53 = []
        class _FakeCon53:
            def execute(self, *_a):
                raise RuntimeError("pragma boom")
            def close(self):
                _closed53.append(True)
        _orig53 = _dbc53.sqlite3.connect
        _dbc53.sqlite3.connect = lambda *a, **k: _FakeCon53()
        try:
            _raised53 = False
            try:
                _dbc53.connect_sync("ignored.db")
            except RuntimeError:
                _raised53 = True
        finally:
            _dbc53.sqlite3.connect = _orig53
        assert _raised53 and _closed53, (_raised53, _closed53)
        check("v1.25.3 export path + connect_sync close", True,
              "canonical.sql.gz watched; PRAGMA failure closes con")
    except Exception:
        import traceback as _tb53
        check("v1.25.3 export path + connect_sync close", False,
              " | ".join(_tb53.format_exc().strip().splitlines()[-3:])[:300])


    # 54. v1.25.4 deep-review fixes: eventlog sinks independent
    # (DB failure still writes the file copy and closes con),
    # monitoring evaluate early return closes its connection,
    # refresh shipment/canonical sync blocks run off the loop.
    try:
        import eventlog as _el54, tempfile as _tf54
        from pathlib import Path as _P54
        with _tf54.TemporaryDirectory(dir=HERE / "work"
                                      if (HERE / "work").exists()
                                      else None) as _td54:
            _data54 = _P54(_td54)
            (_data54 / "canonical.db").write_bytes(b"not a database")
            _bot54 = str(_data54 / "bot.db")
            _rec54 = {k: None for k in _el54._COLS}
            _rec54.update(schema_version=1, ts_utc="2026-12-25T00:00:00+00:00",
                          ts_tehran="x", level="info", subsystem="bot",
                          event_type="update", outcome="check54")
            _el54._write_batch([(_rec54, _bot54)])
            _log54 = _data54 / "logs" / "events.jsonl"
            assert _log54.exists() and "check54" in _log54.read_text(
                encoding="utf-8"), "file sink lost on DB failure"
            # monitoring early return must close the bot connection
            import monitoring as _mon54, sqlite3 as _sq54
            _closed54 = []
            class _Fake54:
                def close(self):
                    _closed54.append(True)
            _orig54 = _mon54._ro
            _mon54._ro = lambda _p: _Fake54()
            try:
                _f54 = _mon54.evaluate(_bot54,
                                       canonical_db=str(_data54 / "nope.db"))
            finally:
                _mon54._ro = _orig54
            assert _closed54 and _f54[0]["key"] == "canonical_missing", (
                _closed54, _f54)
        _cache54 = (HERE / "cache.py").read_text(encoding="utf-8")
        assert "await asyncio.to_thread(_shipments_sync)" in _cache54
        assert "await asyncio.to_thread(sync_canonical_to_bot" in _cache54
        _cat54 = (HERE / "catalog_sync.py").read_text(encoding="utf-8")
        assert "await asyncio.to_thread(push_panel_catalog" in _cat54
        assert "await asyncio.to_thread(sync_canonical_to_bot" in _cat54
        _mon_src54 = (HERE / "monitoring.py").read_text(encoding="utf-8")
        assert ".close()" not in _mon_src54, "manual close left in monitoring"
        check("v1.25.4 eventlog sinks + monitoring close + off-loop sync",
              True, "file copy survives DB failure; early return closes; "
                    "shipment/canonical sync via to_thread")
    except Exception:
        import traceback as _tb54
        check("v1.25.4 eventlog sinks + monitoring close + off-loop sync",
              False,
              " | ".join(_tb54.format_exc().strip().splitlines()[-3:])[:300])

    # 55. v1.25.5 central shadow: pipeline builder + parser +
    # comparison logic with mocked payloads (no network), token
    # file presence without reading its value into any log, and
    # the scheduler wiring (interval job, off-loop fetch).
    try:
        import central_shadow as _cs55
        _pipe55 = _cs55.build_pipeline()
        assert _pipe55["requests"][0]["stmt"]["sql"] == _cs55.METRICS_SQL
        assert _pipe55["requests"][-1] == {"type": "close"}
        def _cell55(v):
            return {"type": "integer", "value": str(v)}
        _payload55 = {"results": [
            {"type": "ok", "response": {"result": {"rows": [
                [_cell55(3000), _cell55(6600), _cell55(2070),
                 _cell55(430), _cell55(225), _cell55(0)]]}}},
            {"type": "ok", "response": {"result": {"rows": [
                [_cell55(2070), _cell55(123456), _cell55(789),
                 _cell55(424242)]]}}},
            {"type": "ok", "response": {"result": {"rows": []}}}]}
        _central55 = _cs55.parse_pipeline(_payload55)
        assert _central55["dk_products"] == 3000
        assert _central55["claims_open"] == 225
        assert _central55["matches_hash"] == "2070-123456-789-424242"
        _live55 = dict(_central55, dk_products=3010, matches=2075,
                       claims=425, claims_open=220)
        _cmp55 = _cs55.compare(_live55, _central55)
        assert not _cmp55["problems"], _cmp55  # expected lags only
        _bad55 = dict(_central55, dk_products=3050)
        assert _cs55.compare(_live55, _bad55)["problems"]
        _tok55 = _cs55._token_path()
        assert _tok55.exists() and _tok55.stat().st_size > 0, _tok55
        _sched55 = (HERE / "scheduler.py").read_text(encoding="utf-8")
        assert 'id="central_shadow"' in _sched55
        _src55 = (HERE / "central_shadow.py").read_text(encoding="utf-8")
        assert "asyncio.to_thread(fetch_central)" in _src55
        assert "CENTRAL_SHADOW_ENABLED" in _src55
        check("v1.25.5 central shadow logic", True,
              "mocked pipeline/compare ok; expected lags not alerts; "
              "token file present; 3h job wired off-loop")
    except Exception:
        import traceback as _tb55
        check("v1.25.5 central shadow logic", False,
              " | ".join(_tb55.format_exc().strip().splitlines()[-3:])[:300])

    # 56. v1.25.7 direction-aware shadow thresholds: expected
    # central-ahead claims (registered directly in central, pulled
    # back to live daily) must never alert by magnitude — delta
    # 115 > 100 false-alerted 2026-12-29 — while live-ahead claims,
    # catalog central-ahead, and catalog central-behind beyond the
    # daily-lag threshold still alert.
    try:
        import central_shadow as _cs57
        _base57 = {"dk_products": 3000, "basalam_products": 6600,
                   "matches": 2090, "claims": 431, "claims_open": 228,
                   "queue": 19, "matches_hash": "2090-1-2-3"}
        for _ahead57 in (115, 500, 5000):
            _c57 = dict(_base57, claims=431 + _ahead57)
            _r57 = _cs57.compare(_base57, _c57)
            assert not _r57["problems"], (_ahead57, _r57)
            assert any("claims: central ahead" in _n57
                       for _n57 in _r57["notes"]), _r57
        _r57 = _cs57.compare(dict(_base57, claims=432), _base57)
        assert any("claims: live ahead" in _p57
                   for _p57 in _r57["problems"]), _r57
        _r57 = _cs57.compare(_base57, dict(_base57, dk_products=3001))
        assert any("dk_products: central ahead" in _p57
                   for _p57 in _r57["problems"]), _r57
        _r57 = _cs57.compare(dict(_base57, dk_products=3200), _base57)
        assert any("dk_products: central behind live by 200 > 100"
                   in _p57 for _p57 in _r57["problems"]), _r57
        _r57 = _cs57.compare(dict(_base57, matches=2200),
                             dict(_base57, claims=931))
        assert any("matches: central behind" in _p57
                   for _p57 in _r57["problems"]), _r57
        assert not any("claims" in _p57 for _p57 in _r57["problems"]), _r57
        assert "claims" not in _cs57.THRESHOLDS
        check("v1.25.7 direction-aware central shadow thresholds", True,
              "claims central-ahead +115/+500/+5000 note-only; "
              "live-ahead claims, catalog ahead, catalog behind "
              ">threshold still problems")
    except Exception:
        import traceback as _tb57
        check("v1.25.7 direction-aware central shadow thresholds", False,
              " | ".join(_tb57.format_exc().strip().splitlines()[-3:])[:300])


    # 57. v1.26.0 photo-issues stock+reason filters: literal stock
    # split (NULL only under همه), overlapping reason buckets vs
    # direct SQL, combined filters, old-callback compat, Milad
    # Basalam-only render (no Digikala code/status), stranger
    # denied, render inside the 500ms gate on the gate DB.
    try:
        import json as _json57, sqlite3 as _sq57
        import tempfile as _tf57, time as _time57
        from types import SimpleNamespace as _SN57
        import handlers.photo_issues as _pi57
        import handlers.access as _acc57
        assert "زیر ۵" in _acc57._PHOTO_ISSUES_GUIDE
        assert "تک‌عکس" in _acc57._PHOTO_ISSUES_GUIDE
        assert "دیجی‌کالا" not in _acc57._PHOTO_ISSUES_GUIDE
        # warm first: a cold render can sit in busy_timeout behind
        # another gate check writing the test DB (5.5s observed);
        # the 500ms gate is about the cached answer itself.
        _pi57.render_photo_issues("gt5", "bg", 0, manager=False)
        _t57 = _time57.time()
        _pi57.render_photo_issues("gt5", "bg", 0, manager=False)
        _ms57 = (_time57.time() - _t57) * 1000
        assert _ms57 < 500, f"photo render {_ms57:.0f}ms"
        with _tf57.TemporaryDirectory() as _td57:
            _cdb57 = f"{_td57}/canonical.db"
            _c57 = _sq57.connect(_cdb57)
            _c57.executescript(
                "CREATE TABLE basalam_products(pid INTEGER PRIMARY KEY,"
                " title TEXT, url TEXT, deleted_at TEXT, stock INTEGER);"
                "CREATE TABLE basalam_photos(id INTEGER PRIMARY KEY,"
                " pid INTEGER, url TEXT, deleted_at TEXT);"
                "CREATE TABLE basalam_product_main_photo(pid INTEGER"
                " PRIMARY KEY, photo_id INTEGER, score REAL,"
                " acceptable INTEGER);"
                "CREATE TABLE basalam_photo_scores(photo_id INTEGER"
                " PRIMARY KEY, pid INTEGER, reasons_json TEXT);"
                "CREATE TABLE basalam_product_photo_tags(id INTEGER"
                " PRIMARY KEY, pid INTEGER, tag TEXT, reason TEXT,"
                " best_score REAL, active INTEGER);"
                "CREATE TABLE basalam_registration_park_tags(id INTEGER"
                " PRIMARY KEY, pid INTEGER, reason_category TEXT,"
                " detail_fa TEXT, needed_fa TEXT, best_score REAL,"
                " active INTEGER);"
                "CREATE TABLE matches(dkp TEXT PRIMARY KEY,"
                " basalam_pid INTEGER, deleted_at TEXT);"
                "CREATE TABLE dk_products(dkp TEXT PRIMARY KEY,"
                " panel_status TEXT);"
                "CREATE VIEW v_basalam_product_photo_best AS"
                " SELECT p.pid, p.title, p.url,"
                " (SELECT COUNT(*) FROM basalam_photos ph"
                "  WHERE ph.pid=p.pid AND ph.deleted_at IS NULL)"
                "  AS photo_count, m.photo_id AS main_photo_id,"
                " m.score AS best_score,"
                " m.acceptable AS has_acceptable_photo"
                " FROM basalam_products p"
                " LEFT JOIN basalam_product_main_photo m"
                "  ON m.pid=p.pid WHERE p.deleted_at IS NULL;")
            # pid, stock, photos, best reasons, tag reason (None=park)
            _rows57 = [
                (1, 3, 0, [], "no_photo"),
                (2, 5, 1, ["background_busy", "shadow_gradient"],
                 "best_below_threshold"),
                (3, 10, 2, ["hand_or_model",
                            "cropped_or_touching_edge"],
                 "best_below_threshold"),
                (4, None, 2, ["text_or_watermark"],
                 "best_below_threshold"),
                (5, 10, 2, [], None),  # park retake only
                (6, 2, 2, ["blurry", "color_cast"],
                 "best_below_threshold"),
            ]
            for _pid, _stock, _nph, _reasons, _tag in _rows57:
                _c57.execute(
                    "INSERT INTO basalam_products VALUES(?,?,?,?,?)",
                    (_pid, f"کالا {_pid}",
                     f"https://basalam.com/p/{_pid}", None, _stock))
                for _i in range(_nph):
                    _phid = _pid * 10 + _i
                    _c57.execute(
                        "INSERT INTO basalam_photos VALUES(?,?,?,NULL)",
                        (_phid, _pid, f"https://x/{_phid}.jpg"))
                if _nph:
                    _c57.execute(
                        "INSERT INTO basalam_product_main_photo"
                        " VALUES(?,?,0.3,0)", (_pid, _pid * 10))
                    _c57.execute(
                        "INSERT INTO basalam_photo_scores VALUES(?,?,?)",
                        (_pid * 10, _pid, _json57.dumps(_reasons)))
                if _tag:
                    _c57.execute(
                        "INSERT INTO basalam_product_photo_tags VALUES"
                        "(?,?, 'digikala_photo_unregistrable',?,0.3,1)",
                        (_pid, _pid, _tag))
            _c57.execute(
                "INSERT INTO basalam_registration_park_tags VALUES"
                "(5,5,'needs_new_photo','زاویهٔ لازم نیست',"
                "'عکس تک‌مهره روی سفید',0.9,1)")
            _c57.execute("INSERT INTO matches VALUES('DKP-111',3,NULL)")
            _c57.execute(
                "INSERT INTO dk_products VALUES('DKP-111','approved')")
            _c57.commit(); _c57.close()
            _orig57 = _pi57.canonical_path
            _pi57.canonical_path = lambda: _cdb57
            try:
                _cnt57 = _pi57.photo_filter_counts()
                assert _cnt57["grand"] == 6, _cnt57
                assert _cnt57["stock"] == {
                    "all": 6, "lt5": 2, "eq5": 1, "gt5": 2}, _cnt57
                # NULL stock only under همه: split sums to grand-1
                assert sum(_cnt57["stock"][k] for k in
                           ("lt5", "eq5", "gt5")) == 5
                assert _cnt57["reason"] == {
                    "all": 6, "nophoto": 1, "single": 1, "bg": 1,
                    "hand": 1, "frame": 1, "multi": 0, "quality": 1,
                    "text": 1, "retake": 1}, _cnt57
                # bucket count vs independent direct SQL
                _db57 = _sq57.connect(_cdb57)
                _bg57 = _db57.execute(
                    "SELECT COUNT(*) FROM basalam_product_photo_tags t"
                    " JOIN basalam_product_main_photo m ON m.pid=t.pid"
                    " JOIN basalam_photo_scores s"
                    "  ON s.photo_id=m.photo_id"
                    " WHERE t.active=1 AND (s.reasons_json LIKE"
                    "  '%\"background_not_white\"%'"
                    "  OR s.reasons_json LIKE '%\"background_busy\"%'"
                    "  OR s.reasons_json LIKE"
                    "  '%\"shadow_gradient\"%')").fetchone()[0]
                _db57.close()
                assert _bg57 == _cnt57["reason"]["bg"] == 1
                # combined filters + retake stock split
                for _s, _r, _want in [("gt5", "hand", 1),
                                      ("lt5", "bg", 0),
                                      ("eq5", "single", 1),
                                      ("gt5", "retake", 1),
                                      ("lt5", "retake", 0),
                                      ("all", "lowscore", 4)]:
                    _rr, _tot, _cc = _pi57.list_photo_issues(_s, _r, 0)
                    assert _tot == _want, (_s, _r, _tot, _want)
                # counts cross-dimension: gt5 view reason counts
                _cgt = _pi57.photo_filter_counts("gt5", "hand")
                assert _cgt["stock"]["all"] == 1, _cgt
                assert _cgt["reason"]["all"] == 2, _cgt
                assert _cgt["reason"]["retake"] == 1, _cgt
                # old callbacks + old API compat
                assert _pi57.parse_callback(
                    "photoissues:all:0") == ("all", "all", 0)
                assert _pi57.parse_callback(
                    "photoissues:nophoto:1") == ("all", "nophoto", 1)
                assert _pi57.parse_callback(
                    "photoissues:lowscore:2") == ("all", "lowscore", 2)
                assert _pi57.parse_callback(
                    "photoissues:retake:0") == ("all", "retake", 0)
                assert _pi57.parse_callback(
                    "photoissues:gt5:hand:3") == ("gt5", "hand", 3)
                _orows, _otot, _ = _pi57.list_photo_issues("retake", 0)
                assert _otot == 1 and _orows[0]["pid"] == 5
                # Milad render: Basalam-only, stock/count/shot shown
                _mtext, _mkb = _pi57.render_photo_issues(
                    "gt5", "hand", 0, manager=False)
                assert "دیجی‌کالا" not in _mtext, _mtext
                assert "DKP-111" not in _mtext and \
                    "approved" not in _mtext
                assert "موجودی باسلام: ۱۰" in _mtext, _mtext
                assert "تعداد عکس: ۲" in _mtext
                assert "📷 عکس درست:" in _mtext
                assert "بدون دست" in _mtext
                _cbs57 = [b.callback_data for row in _mkb.inline_keyboard
                          for b in row]
                assert "photoissues:lt5:hand:0" in _cbs57, _cbs57
                assert "photoissues:gt5:bg:0" in _cbs57, _cbs57
                # manager render keeps the Digikala line
                _gtext, _ = _pi57.render_photo_issues(
                    "gt5", "hand", 0, manager=True)
                assert "DKP-111" in _gtext, _gtext
                # NULL stock shown نامشخص under همه/متن
                _ntext, _ = _pi57.render_photo_issues(
                    "all", "text", 0, manager=False)
                assert "موجودی باسلام: نامشخص" in _ntext, _ntext
                # stranger denied
                _ctx57 = _SN57(bot_data={"platform": "bale"}, args=[])
                _u57 = _SN57(effective_chat=_SN57(id=999999),
                             effective_user=_SN57(id=999999),
                             callback_query=None)
                assert not _pi57.can_see_photo_issues(_u57, _ctx57)
            finally:
                _pi57.canonical_path = _orig57
        check("photo-issues stock+reason filters v1.26.0", True,
              "stock split sums (NULL only همه), reason buckets vs "
              "direct SQL, combined filters, old callbacks, Milad "
              f"no-Digikala render, stranger denied, render "
              f"{_ms57:.0f}ms<500")
    except Exception:
        import traceback as _tb57b
        check("photo-issues stock+reason filters v1.26.0", False,
              " | ".join(_tb57b.format_exc().strip().splitlines()[-3:])[:300])

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nPREFLIGHT: {len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("PREFLIGHT FAILED — service start blocked")
        return 1
    print("PREFLIGHT OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
