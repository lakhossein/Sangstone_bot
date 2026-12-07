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
import logging
import os
import signal

from telegram.ext import (
    AIORateLimiter,
    Application,
    CallbackQueryHandler,
    CommandHandler,
    MessageHandler,
    filters,
)

from bale_bot import BaleBot
from config import settings
from db import init_db
from digikala_client import DigikalaClient
from handlers import (
    analytics,
    buyer_questions,
    feature_request,
    goal,
    logincode,
    menu,
    orders,
    qa,
    refresh,
    reorder,
    settlement,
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
    app.add_handler(CommandHandler("start", menu.start, block=False))
    app.add_handler(CommandHandler("help", menu.help_command, block=False))  # v1.1.1 (audit H6)
    app.add_handler(CommandHandler("orders", orders.orders_command, block=False))
    app.add_handler(CommandHandler("order", orders.order_command, block=False))
    app.add_handler(CallbackQueryHandler(orders.orders_callback, pattern=r"^orders:", block=False))
    app.add_handler(CommandHandler("questions", buyer_questions.questions_command, block=False))
    app.add_handler(CommandHandler("settlement", settlement.settlement_command, block=False))
    app.add_handler(CommandHandler("reorder", reorder.reorder_command, block=False))
    app.add_handler(CommandHandler("goal", goal.goal_command, block=False))
    app.add_handler(CommandHandler("suggest", suggest.suggest_command, block=False))
    app.add_handler(CommandHandler("analytics", analytics.analytics_command, block=False))
    app.add_handler(CommandHandler("refresh", refresh.refresh_command, block=False))
    app.add_handler(CommandHandler("logincode", logincode.logincode_command, block=False))
    app.add_handler(feature_request.feature_conversation())
    app.add_handler(CallbackQueryHandler(menu.more_callback, pattern=r"^more:", block=False))
    app.add_handler(CallbackQueryHandler(refresh.refresh_callback, pattern=r"^refresh:", block=False))
    app.add_handler(CallbackQueryHandler(logincode.logincode_callback, pattern=r"^logincode:", block=False))
    app.add_handler(CallbackQueryHandler(feature_request.feature_cancel_callback, pattern=r"^feature:cancel$", block=False))
    app.add_handler(CallbackQueryHandler(buyer_questions.question_callback, pattern=r"^(q|draft):", block=False))
    app.add_handler(CallbackQueryHandler(analytics.analytics_callback, pattern=r"^analytics:", block=False))
    app.add_handler(CallbackQueryHandler(qa.qa_callback, pattern=r"^qa:", block=False))
    # v1.1.2: the dead noop handler is gone (no button emits noop).
    # Voice: downloaded and queued for Muse transcription (handlers/voice.py).
    app.add_handler(MessageHandler(filters.VOICE | filters.AUDIO, voice.voice_handler, block=False))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_menu.text_menu_handler, block=False))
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
    builder = Application.builder()
    if platform == "bale":
        # Bale renders Markdown only (no parse_mode) — BaleBot converts
        # every outgoing HTML text/caption to Bale Markdown and drops
        # parse_mode, so the same handlers work on both platforms.
        builder = builder.bot(BaleBot(token=token, base_url="https://tapi.bale.ai/bot",
                                      rate_limiter=AIORateLimiter()))
    else:
        builder = builder.token(token).rate_limiter(AIORateLimiter())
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
    """Every 20 minutes, verify both tokens still work. If either fails,
    exit so systemd restarts the process with fresh vault surrogates."""
    while True:
        await asyncio.sleep(20 * 60)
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
