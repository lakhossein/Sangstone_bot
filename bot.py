"""Sangstone bot entry point — Telegram (@sangstonebot) + Bale, Digikala Sangestoon.

Cloud deployment: two python-telegram-bot Applications run in one process,
one for Telegram (api.telegram.org) and one for Bale
(base_url https://tapi.bale.ai/bot). Both share one live DigikalaClient
and one DualNotifier, and both register the same handlers. Each app's
bot_data carries "platform" so handlers record the right platform.

Tokens come from the Secure Vault as surrogates (USE_VAULT_TOKENS=1 in
config.py) or from TELEGRAM_BOT_TOKEN / BALE_BOT_TOKEN env vars. The
surrogate colon stays unencoded in request URLs — python-telegram-bot
with httpx keeps it that way, verified 2026-12-07 with getMe on both
platforms. Surrogates are short-lived, so a watchdog task calls getMe
every 20 minutes on both bots and exits the process (systemd restarts
it with fresh surrogates) if either token stops working.

Run:  python bot.py
Without a Telegram token the bot exits with a clear message — it never
starts a half-configured bot. Bale is optional for startup but is
expected in the cloud deployment; if its token is missing the bot logs
a warning and runs Telegram-only.
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import signal
import time
from pathlib import Path

from telegram import Update
from telegram.ext import (
    AIORateLimiter,
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    TypeHandler,
    filters,
)

from telegram.request import HTTPXRequest

from bale_bot import BaleBot
from config import settings
from db import init_db
from digikala_client import DigikalaClient
from handlers import (
    analytics,
    basalam_analytics,
    buyer_questions,
    feature_request,
    goal,
    logincode,
    menu,
    orders,
    photo_issues,
    products,
    qa,
    refresh,
    settlement,
    stock,
    suggest,
    text_menu,
    voice,
)
from notifier import DualNotifier
from scheduler import build_scheduler

logging.basicConfig(
    format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=settings.log_level
)
# httpx logs full request URLs at INFO, and bot URLs carry the vault
# surrogate token — keep those loggers quiet so journals never carry it.
for _noisy in ("httpx", "httpcore", "telegram"):
    logging.getLogger(_noisy).setLevel(logging.WARNING)
logger = logging.getLogger("sangstone")

_scheduler_started = False


async def _error_handler(update, context) -> None:
    """v1.1.3: no error handler was registered — a failed edit/send
    (e.g. the Telegram 500 seen in the journal 2026-12-07 15:54) used
    to kill the update silently and the user got NO reply at all.
    Log it, and where possible tell the user to retry."""
    logger.exception("Handler error: %s", context.error)
    try:
        from eventlog import log_event as _le_err
        from config import settings as _set_err
        _le_err("bot", "handler_error", level="error",
                detail={"error": type(context.error).__name__},
                bot_db=_set_err.database_path)
    except Exception as _le_exc:
        logger.warning("handler_error event log failed: %s", _le_exc)
    try:
        if update is not None and update.effective_message is not None:
            await update.effective_message.reply_text(
                "خطایی رخ داد؛ لطفاً دوباره تلاش کن.")
    except Exception:
        pass


def register_handlers(app: Application) -> None:
    # v1.1.3 (performance — the core fix): every STATELESS handler
    # runs with block=False, so the dispatcher does NOT await its
    # network round-trip before starting the next update. PTB's
    # default (block=True, one update at a time) meant one slow
    # handler queued every later update behind it. The ONE stateful
    # handler — the feature-request ConversationHandler — keeps the
    # default block=True, because PTB warns against concurrent
    # processing of stateful handlers; its updates stay sequential.
    # v1.9.0: role gate FIRST (group -1): managers pass; every
    # non-manager is stopped here outside «🧾 سفارش‌ها» (برای
    # ارسال + PDF) and «❓ راهنما» — plus, for the stock user
    # only, «📦 اعلام موجودی» and typed numbers while a card is
    # open. See handlers/access.py.
    from handlers.access import access_gate, manager_only
    async def _event_log(update, context):
        # v1.18.0 structured event log: who/what, never message text.
        try:
            from eventlog import log_event
            from config import settings as _s
            q = update.callback_query
            what = (q.data or "").split(":")[0] if q else \
                ((update.effective_message.text or "").split()[0][:30]
                 if update.effective_message and
                 (update.effective_message.text or "").startswith("/")
                 else "message")
            log_event("bot", "update", actor=context.bot_data.get(
                "platform", "unknown"), entity=what,
                bot_db=_s.database_path)
        except Exception as _le_exc:
            logger.warning("update event log failed: %s", _le_exc)
    app.add_handler(TypeHandler(Update, _event_log, block=False), group=-2)
    app.add_handler(TypeHandler(Update, access_gate, block=True), group=-1)
    app.add_handler(CommandHandler("start", menu.start, block=False))
    app.add_handler(CommandHandler("help", menu.help_command, block=False))  # v1.1.1 (audit H6)
    app.add_handler(CommandHandler("orders", orders.orders_command, block=False))
    app.add_handler(CommandHandler("order", orders.order_command, block=False))
    app.add_handler(CallbackQueryHandler(orders.orders_callback, pattern=r"^orders:", block=False))
    # v1.23.0: photo-issues list — Milad + managers; access_gate lets
    # only Milad's photoissues: callbacks through, handler re-checks.
    app.add_handler(CallbackQueryHandler(
        photo_issues.photo_issues_callback, pattern=r"^photoissues:",
        block=False))
    # v1.25.0: Basalam-only analytics — Milad + managers; access_gate
    # lets only Milad's basalamanalytics: callbacks through, handler
    # re-checks. Distinct prefix from manager-only ^analytics:.
    app.add_handler(CommandHandler(
        "basalam", basalam_analytics.basalam_analytics_command,
        block=False))
    app.add_handler(CallbackQueryHandler(
        basalam_analytics.basalam_analytics_callback,
        pattern=r"^basalamanalytics:", block=False))
    app.add_handler(CommandHandler("products", manager_only(products.products_command), block=False))
    # v1.4.0: link-matching conversation claims products:link /
    # products:orderlink entries before the generic products handler.
    app.add_handler(products.products_conversation())
    # v1.5.1: confirm/move/cancel with no live conversation (bot
    # restarted mid-flow) resume from pending_link_flows in the DB,
    # or answer «منقضی شده» — never silence.
    app.add_handler(CallbackQueryHandler(
        manager_only(products.products_orphan_callback),
        pattern=r"^products:(confirm|move|cancel)(:\d+)?$", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(products.products_callback), pattern=r"^products:", block=False))
    app.add_handler(CommandHandler("questions", manager_only(buyer_questions.questions_command), block=False))
    app.add_handler(CommandHandler("settlement", manager_only(settlement.settlement_command), block=False))
    app.add_handler(CommandHandler("goal", manager_only(goal.goal_command), block=False))
    app.add_handler(CommandHandler("priceaudit", manager_only(suggest.price_audit_command), block=False))
    app.add_handler(CommandHandler("suggest", manager_only(suggest.suggest_command), block=False))
    app.add_handler(CallbackQueryHandler(manager_only(suggest.price_audit_callback), pattern=r"^priceaudit:", block=False))
    app.add_handler(CommandHandler("analytics", manager_only(analytics.analytics_command), block=False))
    app.add_handler(CommandHandler("refresh", manager_only(refresh.refresh_command), block=False))
    app.add_handler(CommandHandler("logincode", manager_only(logincode.logincode_command), block=False))
    # v1.2.3: the send-code ConversationHandler must come BEFORE the
    # generic logincode: callback handler below, so «logincode:send» /
    # «logincode:confirm» / «logincode:cancel» are claimed here and
    # «logincode:retry» still falls through to logincode_callback.
    app.add_handler(logincode.logincode_conversation())
    app.add_handler(feature_request.feature_conversation())
    # v1.5.1: /cancel + plain text after a restart resume/clear a
    # DB-persisted link flow; registered after the other
    # conversations so an active one still claims its updates first.
    # v1.8.0: /cancel routes the stock user to their flow; managers
    # fall through to the link-flow cancel inside stock_cancel.
    app.add_handler(CommandHandler(
        "cancel", stock.stock_cancel, block=False))
    app.add_handler(CallbackQueryHandler(
        stock.stock_callback, pattern=r"^stock:", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(menu.more_callback), pattern=r"^more:", block=False))
    app.add_handler(CallbackQueryHandler(menu.user_callback, pattern=r"^user:", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(refresh.refresh_callback), pattern=r"^refresh:", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(logincode.logincode_callback), pattern=r"^logincode:", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(feature_request.feature_cancel_callback), pattern=r"^feature:cancel$", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(buyer_questions.question_callback), pattern=r"^(q|draft):", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(analytics.analytics_callback), pattern=r"^analytics:", block=False))
    app.add_handler(CallbackQueryHandler(manager_only(qa.qa_callback), pattern=r"^qa:", block=False))
    # v1.1.2: the dead noop handler is gone (no button emits noop).
    # Voice: downloaded and queued for Muse transcription (handlers/voice.py).
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, manager_only(voice.voice_handler), block=False))
    # v1.5.1: DB-backed pending-link text routing wraps the text
    # menu (admins with a live awaiting_link flow send the link;
    # everyone else gets the normal menu/Q&A behaviour).
    # v1.8.0/v1.9.0: stock typed input (number / «لغو» / his
    # buttons) and the non-manager «🧾 سفارش‌ها»/«❓ راهنما»
    # buttons claim their chats; managers fall through inside
    # stock_text to the pending-link text routing below.
    app.add_handler(MessageHandler(
        filters.TEXT & ~filters.COMMAND,
        stock.stock_text, block=False))
    # v1.1.1 (audit H6): unknown commands used to get NO reply at all.
    app.add_handler(MessageHandler(filters.COMMAND, menu.unknown_command, block=False))
    app.add_error_handler(_error_handler)


def build_application(platform: str = "telegram") -> Application:
    """Build one PTB application (no network)."""
    token = settings.telegram_token if platform == "telegram" else settings.bale_token
    if not token:
        raise SystemExit(
            f"{platform.upper()}_BOT_TOKEN is not set. Set USE_VAULT_TOKENS=1 "
            "or the env token."
        )
    client = DigikalaClient(
        mock_mode=settings.mock_mode,
        api_key=settings.digikala_api_key,
        panel_session=settings.digikala_panel_session,
        base_url=settings.digikala_panel_base_url,
        tokens_file=settings.digikala_tokens_file,
    )
    notifier = DualNotifier(settings.telegram_token, settings.bale_token, settings.database_path)
    # v1.1.3: the PTB rate limiter (extra is in requirements.txt) —
    # alert + refresh-completion sends used to risk 429 bursts; the
    # limiter queues them instead of failing. Single-admin traffic
    # is far below the limits, so it adds no latency to replies.
    # NOTE: the builder rejects .rate_limiter() when a custom Bot
    # instance is passed (.bot(...)), so on the Bale path the limiter
    # goes into the BaleBot constructor instead (ExtBot accepts it).
    # v1.1.5 (Bale outage 2026-12-07 20:26): PTB's default HTTPXRequest
    # has connection_pool_size=1 — one long-poll getUpdates holds the
    # ONLY connection, and concurrent sends/answers can fail with
    # "Pool timeout: All connections in the connection pool are
    # occupied" (journal 2026-12-07 16:59:28 + 17:01:19 UTC). Fix: a
    # DEDICATED request object for polling (get_updates_request), so
    # the long-poll never shares a pool with replies, plus a pool of
    # 8 for sends. This is PTB's own documented remedy for pool
    # timeouts under polling.
    poll_request = HTTPXRequest(connection_pool_size=2)
    send_request = HTTPXRequest(connection_pool_size=8)
    builder = Application.builder()
    if platform == "bale":
        # Bale renders Markdown only (no parse_mode) — BaleBot converts
        # every outgoing HTML text/caption to Bale Markdown and drops
        # parse_mode, so the same handlers work on both platforms.
        builder = builder.bot(BaleBot(token=token, base_url="https://tapi.bale.ai/bot",
                                      rate_limiter=AIORateLimiter(),
                                      request=send_request,
                                      get_updates_request=poll_request))
    else:
        builder = (builder.token(token).rate_limiter(AIORateLimiter())
                   .request(send_request).get_updates_request(poll_request))
    # NOTE: PTB calls post_init only from run_polling/run_webhook, not
    # from initialize()/start(), and this process drives the apps manually
    # (two apps, one loop) — so _post_init is called explicitly in _run().
    app = builder.build()
    app.bot_data["digikala"] = client
    app.bot_data["notifier"] = notifier
    app.bot_data["platform"] = platform
    register_handlers(app)
    return app


async def _post_init(app: Application) -> None:
    global _scheduler_started
    settings.data_dir()
    await init_db(settings.database_path)
    if not _scheduler_started:
        # v1.8.2: warm the PDF stack (fonts/reportlab) off-loop before
        # polling, so the first PDF click meets the 500 ms KPI instead
        # of paying the ~660 ms cold font parse. Failure only warns —
        # preflight already gates font presence before start.
        try:
            from reports import warm_up_pdf
            _warm_ms = await asyncio.to_thread(warm_up_pdf)
            logger.info("PDF warm-up done in %.0f ms", _warm_ms)
        except Exception as exc:
            logger.warning("PDF warm-up failed: %s", exc)
        scheduler = build_scheduler(app.bot_data["digikala"], app.bot_data["notifier"])
        scheduler.start()
        _scheduler_started = True
        # One immediate background refresh so the DB fills quickly after
        # (re)start — handlers reply from cache from the first click.
        from cache import refresh_all
        asyncio.create_task(refresh_all(app.bot_data["digikala"], app.bot_data["notifier"]))
    me = await app.bot.get_me()
    logger.info(
        "Sangstone %s started (bot_id=%s username=%s mock_mode=%s live_digikala=%s)",
        app.bot_data["platform"], me.id, me.username, settings.mock_mode, settings.live_digikala,
    )


async def _watchdog(apps: list[Application]) -> None:
    """Two guards, checked every 60s (v1.1.5):
    1. POLLING STALENESS — the 2026-12-07 20:26 Bale outage showed
       polling can go silently stuck (4 taps pending in getUpdates,
       no error in the journal, getMe OK) — the old watchdog only
       checked getMe, which stays green while polling is dead. _run()
       wraps each app's POLLING request post() to stamp
       bot_data["last_poll_ok"] on every completed poll attempt
       (success OR timeout/network error — either proves the loop is
       alive; only a poll that never returns leaves the stamp stale).
       If either platform's polling has not completed an attempt for
       180s while the process is alive, exit so systemd restarts it.
       Healthy polling completes an attempt at least every ~15s
       (long-poll read-timeout cap), so 180s cannot false-positive
       in normal operation, including slow-proxy episodes (failed
       attempts still stamp). It cannot catch a fully blocked event
       loop (the watchdog itself runs on that loop) — that case is
       left to systemd's supervision, not this guard.
    2. TOKEN CHECK (as before) — every 20 minutes, verify both
       tokens still work. If either fails, exit so systemd restarts
       the process with fresh vault surrogates."""
    checks = 0
    while True:
        await asyncio.sleep(60)
        checks += 1
        # v1.2.1: expose poll freshness outside the process. The 2026-12-07
        # Bale stall left NO trace because last_poll_ok lived only in
        # memory and the restart destroyed it. Each cycle now logs the
        # per-platform poll age (INFO, so the journal shows it) and
        # writes data/poll_health.json (persistent home — survives a
        # VM replacement, unlike the journal) so an external check can
        # tell live polling from a silently-stuck poller without the
        # disruptive getUpdates probe (a concurrent getUpdates 409s
        # the live poller — proven 2026-12-07 17:26:59 UTC).
        _ages: dict[str, float | None] = {}
        for app in apps:
            last = app.bot_data.get("last_poll_ok")
            _ages[app.bot_data["platform"]] = (
                round(time.monotonic() - last, 1) if last is not None else None
            )
        logger.info("Watchdog poll age (s): %s", _ages)
        try:
            _health_path = Path(settings.database_path).parent / "poll_health.json"
            _health_path.parent.mkdir(parents=True, exist_ok=True)
            _health_path.write_text(json.dumps(
                {"checked_at": time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime()),
                 "poll_age_seconds": _ages}, ensure_ascii=False))
        except Exception as exc:  # observability must never kill the bot
            logger.warning("Watchdog could not write poll_health.json: %s", exc)
        for app in apps:
            last = app.bot_data.get("last_poll_ok")
            if last is not None and time.monotonic() - last > 180:
                logger.critical(
                    "Watchdog %s polling stale for %.0fs; exiting for restart.",
                    app.bot_data["platform"], time.monotonic() - last,
                )
                os._exit(2)
        if checks % 20 == 0:
            for app in apps:
                try:
                    me = await app.bot.get_me()
                    logger.info("Watchdog %s getMe OK (id=%s)", app.bot_data["platform"], me.id)
                except Exception as exc:
                    logger.critical(
                        "Watchdog %s token check failed (%s); exiting for restart.", app.bot_data["platform"], exc
                    )
                    os._exit(2)


async def _run() -> None:
    apps: list[Application] = []
    if settings.has_telegram:
        apps.append(build_application("telegram"))
    else:
        raise SystemExit("TELEGRAM_BOT_TOKEN is not set. Copy .env.example to .env and fill it in.")
    if settings.has_bale:
        apps.append(build_application("bale"))
    else:
        logger.warning("BALE_BOT_TOKEN is not set; running Telegram-only.")

    stop = asyncio.Event()

    def _on_signal(*_args) -> None:
        stop.set()

    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            asyncio.get_running_loop().add_signal_handler(sig, _on_signal)
        except (NotImplementedError, RuntimeError):
            pass

    for app in apps:
        await app.initialize()
        await app.start()
        await _post_init(app)
        await app.updater.start_polling(drop_pending_updates=True)
        logger.info("Polling started for %s", app.bot_data["platform"])
        # v1.1.5: stamp every completed getUpdates attempt so the
        # watchdog can tell live polling from silently-stuck polling
        # (see _watchdog). The stamp is recorded by wrapping the
        # POLLING request object's post() — PTB routes getUpdates (and
        # ONLY getUpdates) through bot._request[0] (see
        # telegram/_bot.py), so this fires on every poll attempt.
        # The stamp is written in `finally`: a poll that RETURNS —
        # with updates, empty, or with a timeout/network error the
        # retry loop handles — proves the loop is alive. Only a poll
        # that never returns at all (dead loop task, hung request)
        # leaves the stamp stale, which is exactly the silent-stall
        # symptom. NOTE: wrapping bot.get_updates directly does NOT
        # work — PTB's TelegramObject forbids setting method
        # attributes (AttributeError at runtime; caught by the copy's
        # watchdog_test.py before deploy). The wrapper only records
        # timing — it never changes, drops or reorders updates.
        app.bot_data["last_poll_ok"] = time.monotonic()
        _poll_req = app.bot._request[0]
        _orig_post = _poll_req.post

        async def _tracked_poll_post(url, request_data=None, *args, _orig=_orig_post, _app=app, **kwargs):
            try:
                return await _orig(url, request_data, *args, **kwargs)
            finally:
                _app.bot_data["last_poll_ok"] = time.monotonic()

        _poll_req.post = _tracked_poll_post

    watchdog = asyncio.create_task(_watchdog(apps))
    try:
        await stop.wait()
    finally:
        watchdog.cancel()
        for app in apps:
            try:
                await app.updater.stop()
                await app.stop()
                await app.shutdown()
            except Exception as exc:
                logger.warning("Error stopping %s: %s", app.bot_data.get("platform"), exc)
            # v1.1.3: close the shared httpx clients (Digikala + Bale)
            # so shutdown is clean and no connection leaks across
            # restarts.
            try:
                await app.bot_data["digikala"].close()
            except Exception:
                pass
            try:
                await app.bot_data["notifier"].close()
            except Exception:
                pass


def main() -> None:
    asyncio.run(_run())


if __name__ == "__main__":
    main()
