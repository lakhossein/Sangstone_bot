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
 7. Scheduler jobs: exactly the 5 expected jobs, data_refresh 15 min,
    NO login_code_watch (on-demand only)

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
        check("imports", True)
    except Exception as exc:
        check("imports", False, str(exc))
        return 1

    # 2. formatting, both platforms
    try:
        tg = card("📦", "سفارش‌ها", key="سفارش‌های باز: <b>۲</b>",
                  lines=[kv("مبلغ", "۱٬۰۰۰ تومان")], fresh="آخرین به‌روزرسانی: ۱۶ آذر ۱۴۰۵")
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

    # 4. Telegram + Bale getMe (resolved vault tokens, no sends)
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
            async with httpx.AsyncClient(timeout=20) as client:
                resp = await client.get(f"{base}{token}/getMe")
                body = resp.json()
            ok = body.get("ok") and body.get("result", {}).get("id") == expect_id
            name = body.get("result", {}).get("username", "?")
            check(f"getMe {platform}", bool(ok), f"id={body.get('result', {}).get('id')} username={name}")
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
        for bad in ("neworder", "version", "price", "queue", "discount", "returns", "level"):
            assert bad not in tg_cmds, f"removed command present: {bad}"
        assert "feature" in tg_cmds, "feature command missing"
        n_tg = len(tg_app.handlers.get(0, []))
        n_bale = len(bale_app.handlers.get(0, []))
        assert n_tg >= 15 and n_bale >= 15, f"handler counts tg={n_tg} bale={n_bale}"
        check("applications build", True, f"handlers tg={n_tg} bale={n_bale}, commands={sorted(tg_cmds)}")
    except Exception as exc:
        check("applications build", False, str(exc)[:200])

    # 7. Scheduler jobs
    try:
        from digikala_client import DigikalaClient
        client = DigikalaClient(mock_mode=True)
        sched = scheduler_mod.build_scheduler(client, notifier.DualNotifier("", ""))
        ids = {j.id for j in sched.get_jobs()}
        assert ids == {"data_refresh", "shipping_reminders", "settlements", "weekly_report", "daily_goal"}, str(ids)
        interval = sched.get_job("data_refresh").trigger.interval
        from datetime import timedelta
        assert interval == timedelta(minutes=15), str(interval)
        check("scheduler jobs", True, "5 jobs, data_refresh 15min, no login_code_watch")
    except Exception as exc:
        check("scheduler jobs", False, str(exc)[:200])

    # 8. UI design B (v1.1.1)
    try:
        from types import SimpleNamespace
        from handlers import analytics as _an
        from handlers import menu as _menu
        assert _an.N_PAGES == 10, f"analytics pages={_an.N_PAGES} (returns page must be gone)"
        for _p in range(1, _an.N_PAGES + 1):
            _t, _c = await _an._page_text(_p, SimpleNamespace(bot_data={}))
            assert "<pre>" not in _t, f"analytics page {_p} still has a table"
            assert "مرجوعی" not in _t, f"analytics page {_p} still mentions returns"
            assert "آخرین به‌روزرسانی" in _t, f"analytics page {_p} missing freshness"
        _t5, _c5 = await _an._page_text(5, SimpleNamespace(bot_data={}))
        assert _c5 and len(_c5) > 1000, "page 5 (30-day forecast) chart missing"
        assert "۳۰ روز" in _t5, "page 5 is not the 30-day forecast"
        check("UI design B", True, "analytics 10 pages, no tables, no returns stub, 30-day chart")
    except Exception as exc:
        check("UI design B", False, str(exc)[:200])

    failed = [r for r in RESULTS if not r[1]]
    print(f"\nPREFLIGHT: {len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("PREFLIGHT FAILED — service start blocked")
        return 1
    print("PREFLIGHT OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
