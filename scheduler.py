"""Scheduled jobs (APScheduler, Asia/Tehran) — DB-first (2026-12-07).

All jobs read from SQLite, never from Digikala directly, except the
two-layer refresh (v1.20.0, seller 2026-12-22): بررسی سبک پنل
(light_panel_check, 5 min: orders/shipments/statuses/questions) and
heavy_refresh (30 min: catalog statuses/variants/settlements/…).
Order status changes are REPORT-ONLY: the refresh detects them, records
them in order_status_history and notifies the admin. Nothing here writes
to Digikala.

Jobs:
- light_panel_check (5 min): orders/shipments/statuses/questions,
  new-order/cancellation alerts; never touches catalog visibility
- heavy_refresh (30 min, offset +17 min): catalog status scan
  (canonical first), variants, settlements, sync_health
- shipping_reminders (30 min): 24h / 6h deadlines, from stored orders
- settlements_reminder (daily 08:00): tomorrow/today + amount mismatch, from DB
- (v1.10.0: no standalone weekly_report — Saturday's daily
  digest carries the weekly sales section)
- daily_status_report (daily 09:00 Tehran, v1.7.0, digest
  v1.9.7): ALL product status changes + variant created/blocked/
  queue of the last 24h in ONE message to all managers (no
  per-event messages); a 15-min
  catch-up tick sends it the same day if the bot was down at
  09:00 (once per day, DB marker)
- daily_goal_check (daily 20:00): monthly progress from DB
"""
from __future__ import annotations

import asyncio
import logging
from datetime import date, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from admins import notify_admins, notify_stock_users
from cache import refresh_all
from config import settings
from db import (
    daily_sales,
    get_goal,
    list_orders,
    list_settlements_cache,
    list_users,
    monthly_sales_total,
    notification_already_recorded,
    notification_sent_once,
)
from digikala_client import DigikalaClient
from notifier import DualNotifier
from utils import fa_num, fmt_jalali, fmt_jalali_month, fmt_jalali_short, month_key_today, parse_gregorian, tehran_now_jalali, fmt_rial, TEHRAN_TZ

ORDER_STATUS_FA = {
    "awaiting_shipment": "در انتظار ارسال",
    "processed": "پردازش‌شده",
    "canceled": "لغوشده",
    "returned": "مرجوع‌شده",
    "registered_locally": "ثبت محلی (دستی)",
    "pending": "در انتظار",
    "processing": "در حال پردازش",
    "edited": "ویرایش‌شده",
    "rejected": "ردشده",
    "awaited_drop_off": "در انتظار تحویل",
    "delayed_drop_off": "تاخیر در تحویل",
}


def _status_fa(status: str | None) -> str:
    return ORDER_STATUS_FA.get(status or "", status or "—")

logger = logging.getLogger(__name__)


async def _notify_admins(notifier: DualNotifier, text: str, reply_markup=None) -> None:
    # v1.4.1: scheduled alerts go to the hardcoded admin chats
    # (owner Telegram/Bale + Heydar Bale), never the users table.
    await notify_admins(notifier, text, reply_markup)


def _alert_keyboard(*buttons) -> "InlineKeyboardMarkup":
    """One action button per scheduled alert (v1.1.2, audit P2-15)."""
    from telegram import InlineKeyboardButton, InlineKeyboardMarkup
    return InlineKeyboardMarkup([[InlineKeyboardButton(label, callback_data=cb)]
                                 for label, cb in buttons])


async def orders_poll(client: DigikalaClient, notifier: DualNotifier) -> None:
    """Backwards-compatible name: a full refresh round (orders included)."""
    await refresh_all(client, notifier)


async def _refresh_layer(client, notifier, layer: str, job_id: str) -> None:
    import time as _time
    _t0 = _time.perf_counter()
    _outcome = "ok"
    try:
        await refresh_all(client, notifier, layer=layer)
    except Exception:
        _outcome = "error"
        raise
    finally:
        try:
            from eventlog import log_event as _le
            from config import settings as _s
            _le("job", "finished", actor="job", entity=job_id,
                duration_ms=int((_time.perf_counter() - _t0) * 1000),
                outcome=_outcome,
                detail={"job": job_id, "layer": layer,
                        "name_fa": "بررسی سبک پنل"},
                bot_db=_s.database_path)
        except Exception:
            pass


async def light_panel_check(client: DigikalaClient,
                            notifier: DualNotifier) -> None:
    """بررسی سبک پنل (5 min): orders/shipments/statuses/questions."""
    await _refresh_layer(client, notifier, "light", "light_panel_check")


async def heavy_refresh(client: DigikalaClient,
                        notifier: DualNotifier) -> None:
    """Heavy layer (30 min): catalog statuses/variants/settlements."""
    await _refresh_layer(client, notifier, "heavy", "heavy_refresh")


async def data_refresh(client: DigikalaClient, notifier: DualNotifier) -> None:
    """Backwards-compatible full refresh."""
    await _refresh_layer(client, notifier, "full", "data_refresh")


async def shipping_reminders(client: DigikalaClient, notifier: DualNotifier) -> None:
    # v1.2.0 fix (deadline audit): `now` used to be timezone-NAIVE
    # while the stored deadline is tz-aware (+03:30), so
    # `deadline - now` raised TypeError on the first open order with
    # a real deadline — outside the try, so the whole 24h/6h reminder
    # job died and the reminders likely never fired live. Both sides
    # are Tehran-aware now (parse_gregorian handles the stored ISO).
    now = datetime.now(TEHRAN_TZ)
    stored = await list_orders(settings.database_path, limit=100)
    seen_ids: set[str] = set()
    for order in stored:
        oid = str(order.get("order_id") or "")
        # Manual rows (if any) are excluded from reminders — v1.1.0
        # removed manual order registration from the bot.
        if not oid or oid in seen_ids or order.get("source") == "manual" or oid.startswith("LOCAL-"):
            continue
        seen_ids.add(oid)
        deadline = parse_gregorian(order.get("ship_deadline"))
        if deadline is None:
            continue
        delta = deadline - now
        hours = delta.total_seconds() / 3600
        if 23 <= hours <= 25:
            key = f"ship24:{oid}:{deadline.date().isoformat()}"
            if await notification_sent_once(settings.database_path, "shipping_reminder", key):
                await _notify_admins(
                    notifier, f"<b>⏰ مهلت ارسال سفارش</b>\nسفارش {order['order_id']} ({order.get('product_title')}) تا ۲۴ ساعت دیگر است.",
                    _alert_keyboard(("📦 دیدن سفارش", f"orders:detail:{oid}")))
        elif 5 <= hours <= 7:
            key = f"ship6:{oid}:{deadline.date().isoformat()}"
            if await notification_sent_once(settings.database_path, "shipping_reminder", key):
                await _notify_admins(
                    notifier, f"<b>⏰ مهلت ارسال سفارش</b>\nسفارش {order['order_id']} ({order.get('product_title')}) تا ۶ ساعت دیگر است.",
                    _alert_keyboard(("📦 دیدن سفارش", f"orders:detail:{oid}")))


async def settlements_reminder(client: DigikalaClient, notifier: DualNotifier) -> None:
    today = datetime.now(TEHRAN_TZ).date()
    for s in await list_settlements_cache(settings.database_path):
        try:
            due = datetime.fromisoformat(s["due_date"]).date()
        except ValueError:
            continue
        if due == today + timedelta(days=1):
            key = f"settlement:tomorrow:{s.get('settlement_id') or s['due_date']}:{today.isoformat()}"
            if await notification_sent_once(settings.database_path, "settlement_reminder", key):
                await _notify_admins(notifier, f"<b>💰 تسویه فردا</b>\nمبلغ: {fmt_rial(s['amount'])}",
                                     _alert_keyboard(("💰 تسویه‌ها", "more:settlement")))
        elif due == today:
            key = f"settlement:today:{s.get('settlement_id') or s['due_date']}:{today.isoformat()}"
            if await notification_sent_once(settings.database_path, "settlement_reminder", key):
                await _notify_admins(notifier, f"<b>💰 تسویه امروز</b>\nمبلغ: {fmt_rial(s['amount'])}",
                                     _alert_keyboard(("💰 تسویه‌ها", "more:settlement")))


async def login_code_watch(notifier: DualNotifier) -> None:
    """Check Gmail for a NEW Digikala login-code email and alert the
    admin chats (sender + time only — the code digits are redacted by
    the Gmail connector, see login_code_watcher.py).

    ON-DEMAND ONLY (user decision 2026-12-07 17:07, «هر وقت خودم در
    ربات گفتم»). NO automatic Gmail polling at ANY interval — the
    15-min job was removed too. The user triggers the check himself
    in the bot (/logincode or the «🔐 کد ورود دیجی‌کالا» button in
    «➕ بیشتر»), and the bot checks Gmail ONCE under the one-time
    authorization (2026-12-07 17:00) with ZERO per-check approvals.
    Alert-only: sender + time, the user opens Gmail for the code
    itself. The code digits are never forwarded, stored or logged
    (Gmail redacts them to a [credential] placeholder in every
    output path — see login_code_watcher.py). This function is kept
    for programmatic use; it is NOT a scheduled job, and the handler
    does not call it — the handler runs its own inline Gmail check
    and broadcasts the arrival alert via
    login_code_watcher.send_arrival_alert (v1.2.7; the docstring that
    claimed the handler calls this was stale)."""
    try:
        from login_code_watcher import check_and_alert
        await check_and_alert(notifier)
    except Exception as exc:
        logger.warning("login_code_watch failed: %s", exc)


async def daily_goal_check(client: DigikalaClient, notifier: DualNotifier) -> None:
    month = month_key_today()  # internal key; display is Shamsi
    month_fa = fmt_jalali_month(month)
    total = await monthly_sales_total(settings.database_path, month)
    users = await list_users(settings.database_path)
    for user in users:
        goal = await get_goal(settings.database_path, user["user_id"], month)
        if not goal:
            continue
        target = goal["target_amount"]
        pct = (total / target * 100) if target else 0
        if total >= target:
            key = f"goal:reached:{user['user_id']}:{month}"
            if not await notification_sent_once(settings.database_path, "goal_reached", key):
                continue
            text = f"🎉 به هدف فروش {month_fa} رسیدی! فروش: {fmt_rial(total)} از {fmt_rial(target)}"
        elif pct < 50 and date.today().day >= 20:
            text = f"⚠️ هدف {month_fa}: {fmt_rial(total)} از {fmt_rial(target)} — از هدف عقبی."
        else:
            continue
        if user.get("platform") == "bale":
            await notifier.notify_all(None, user["user_id"], text,
                                      _alert_keyboard(("🎯 هدف فروش", "more:goal")))
        else:
            await notifier.notify_all(user["user_id"], None, text,
                                      _alert_keyboard(("🎯 هدف فروش", "more:goal")))


async def maybe_send_daily_status_report(notifier: DualNotifier,
                                         now: datetime | None = None) -> bool:
    """09:00 Tehran daily product-status report (v1.7.0).

    Once per Tehran day, guaranteed across restarts by the
    notifications_log marker; if the bot was down at 09:00 the
    15-minute catch-up tick sends it later the same day. On the
    very first day (baseline snapshot seeded at deploy, no snapshot
    from before today) nothing is sent — the day is claimed
    silently so tomorrow's 09:00 report carries real deltas
    instead of a same-day partial one. Returns True if sent."""
    from db import record_status_snapshot
    from reports import build_daily_report
    now = now or datetime.now(TEHRAN_TZ)
    if now.hour < 9:
        return False
    text, counts, has_baseline = await build_daily_report(
        settings.database_path, now)
    key = f"daily_status:{now.date().isoformat()}"
    if not await notification_sent_once(
            settings.database_path, "daily_status_report", key):
        return False  # already handled today
    if not has_baseline:
        logger.info("daily status report: baseline day, first "
                    "report tomorrow 09:00")
        return False
    await _notify_admins(notifier, text)
    await record_status_snapshot(settings.database_path, counts)
    return True


async def daily_status_report(client: DigikalaClient,
                              notifier: DualNotifier) -> None:
    await maybe_send_daily_status_report(notifier)


# --- v1.25.0 Basalam-only analytics for Milad ---------------------
# Seller 2026-12-22: Milad sees ONLY Basalam (javaheri_masih)
# analytics. Daily snapshot + alert compute at 08:30 Tehran (after
# the 03:00 Basalam refresh), morning report ~09:00 to Milad on
# Bale, Saturday weekly deep report. ALERT CAP: at most ONE bundled
# message per day, at most 5 items (basalam_analytics enforces);
# managers do NOT get Milad's reports (they can open the section).
#
# v1.25.1 reliability: every once-per-day marker here is claimed
# ONLY AFTER a successful send. v1.25.0 claimed the morning marker
# before sending and ignored the send result, so one failed Bale
# send silently lost that day's report and the catch-up tick never
# retried. Now a failed send leaves the marker unclaimed and the
# 15-min catch-up retries the same day; a successful send claims
# exactly once. The in-process lock serializes the cron job against
# its catch-up twin (single bot process), so send-then-claim cannot
# double-send. The Saturday weekly report has its own marker and is
# attempted independently of the morning report's outcome.

_basalam_send_lock = asyncio.Lock()


async def _basalam_claim(kind: str, key: str) -> None:
    """Claim a once-per-day marker after a successful send. A claim
    failure after the message already went out must not turn into a
    duplicate resend, so it is logged, not raised."""
    try:
        await notification_sent_once(settings.database_path, kind, key)
    except Exception:
        logger.exception("basalam marker claim failed after send: %s %s",
                         kind, key)


async def _basalam_daily_compute_locked(notifier: DualNotifier,
                                        now: datetime) -> bool:
    """Snapshot + alert compute once per Tehran day; send the capped
    alert bundle (<=1/day, <=5 items) to Milad if any. The compute
    marker is claimed only when the day is fully handled: no bundle,
    or the bundle actually sent. A failed bundle send leaves the
    marker unclaimed — the catch-up reruns the (idempotent) compute
    and resends; the bundle cap table still guards one bundle/day.
    Returns True if the day's compute completed."""
    if (now.hour, now.minute) < (8, 30):
        return False
    key = f"basalam_daily_compute:{now.date().isoformat()}"
    if await notification_already_recorded(
            settings.database_path, "basalam_daily_compute", key):
        return False  # already computed today

    def _run():
        import basalam_analytics as _ba
        db = _ba.connect()
        try:
            result = _ba.daily_run(db, now.date())
            bundle = _ba.build_alert_bundle(db, now.date())
            return result, bundle
        finally:
            db.close()

    result, bundle = await asyncio.to_thread(_run)
    logger.info("basalam daily compute: %s", result)
    if bundle:
        text, item_ids, overflow = bundle
        sent = await notify_stock_users(
            notifier, text,
            _alert_keyboard(("📊 هشدارها در تحلیل باسلام",
                             "basalamanalytics:alerts:new:0")))
        if not any(sent.values()):
            logger.warning("basalam alert bundle send failed; marker "
                           "unclaimed, catch-up will retry today")
            return False

        def _mark():
            import basalam_analytics as _ba
            db = _ba.connect()
            try:
                _ba.mark_bundle_sent(db, item_ids, overflow, now.date())
            finally:
                db.close()

        try:
            await asyncio.to_thread(_mark)
        except Exception:
            # Bundle already delivered; claim the compute marker
            # anyway so the catch-up cannot resend it today. The
            # inbox still holds the items.
            logger.exception("basalam bundle mark-sent failed after "
                             "successful send")
    await _basalam_claim("basalam_daily_compute", key)
    return True


async def basalam_daily_compute(notifier: DualNotifier,
                                now: datetime | None = None) -> bool:
    now = now or datetime.now(TEHRAN_TZ)
    async with _basalam_send_lock:
        return await _basalam_daily_compute_locked(notifier, now)


def _basalam_has_baseline(now: datetime) -> bool:
    import basalam_analytics as _ba
    db = _ba.connect(readonly=True)
    try:
        return bool(db.execute(
            "SELECT 1 FROM basalam_daily_snapshots"
            " WHERE snapshot_date < ? LIMIT 1",
            (now.date().isoformat(),)).fetchone())
    finally:
        db.close()


async def _basalam_report_locked(notifier: DualNotifier, now: datetime,
                                 kind: str, key: str, render,
                                 label: str) -> bool:
    """Send one Basalam report to Milad exactly once per day.
    Marker claimed only after a successful send; failure leaves it
    unclaimed for the same-day catch-up. Baseline day claims
    silently (no send attempted) so no same-afternoon 'morning'
    report appears, same rule as the managers' digest."""
    if await notification_already_recorded(
            settings.database_path, kind, key):
        return False  # already sent today
    if not await asyncio.to_thread(_basalam_has_baseline, now):
        logger.info("basalam %s report: baseline day, first report "
                    "tomorrow 09:00", label)
        await _basalam_claim(kind, key)
        return False
    text = await asyncio.to_thread(render)
    sent = await notify_stock_users(
        notifier, text,
        _alert_keyboard(("📊 تحلیل باسلام",
                         "basalamanalytics:menu:-:0")))
    if not any(sent.values()):
        logger.warning("basalam %s report send failed; marker "
                       "unclaimed, catch-up will retry today", label)
        return False
    await _basalam_claim(kind, key)
    return True


async def basalam_morning_report(notifier: DualNotifier,
                                 now: datetime | None = None) -> bool:
    """~09:00 Tehran Basalam morning report to Milad only (counts +
    top 5 per section, bounded). Saturday also sends the weekly
    deep report (max 20 action items), attempted independently so
    a morning failure/success never blocks or duplicates it. Once
    per day each, DB marker claimed after successful send + 15-min
    catch-up retry on failure. Returns True if the morning report
    was sent by this call."""
    now = now or datetime.now(TEHRAN_TZ)
    if now.hour < 9:
        return False
    async with _basalam_send_lock:
        await _basalam_daily_compute_locked(notifier, now)

        def _render_morning():
            import basalam_analytics as _ba
            db = _ba.connect(readonly=True)
            try:
                return _ba.morning_report(db, now.date())
            finally:
                db.close()

        sent_morning = await _basalam_report_locked(
            notifier, now, "basalam_morning_report",
            f"basalam_morning:{now.date().isoformat()}",
            _render_morning, "morning")
        if now.weekday() == 5:  # Saturday weekly deep report
            def _render_weekly():
                import basalam_analytics as _ba
                db = _ba.connect(readonly=True)
                try:
                    return _ba.weekly_report(db, now.date())
                finally:
                    db.close()

            await _basalam_report_locked(
                notifier, now, "basalam_weekly_report",
                f"basalam_weekly:{now.date().isoformat()}",
                _render_weekly, "weekly")
        return sent_morning


async def basalam_daily_job(client: DigikalaClient,
                            notifier: DualNotifier) -> None:
    await basalam_daily_compute(notifier)


async def basalam_morning_job(client: DigikalaClient,
                              notifier: DualNotifier) -> None:
    await basalam_morning_report(notifier)


def build_scheduler(client: DigikalaClient, notifier: DualNotifier) -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone=settings.timezone)
    # v1.1.3 (performance): the job options used to be implicit
    # APScheduler defaults. Make them explicit — a Digikala-slow round
    # (45 s timeout x retries) must never overlap itself or silently
    # misfire; coalesce collapses a backlog into one run.
    # v1.20.0 two-layer refresh: light بررسی سبک پنل every 5 min;
    # heavy catalog layer every 30 min offset +17 min so its start
    # never collides with a light tick (single refresh lock).
    from datetime import datetime as _dt, timezone as _tz
    _now = _dt.now(_tz.utc)
    sched.add_job(light_panel_check, "interval", minutes=5,
                  args=[client, notifier], id="light_panel_check",
                  max_instances=1, coalesce=True, misfire_grace_time=60)
    sched.add_job(heavy_refresh, "interval", minutes=30,
                  args=[client, notifier], id="heavy_refresh",
                  next_run_time=_now + timedelta(minutes=17),
                  max_instances=1, coalesce=True, misfire_grace_time=120)
    # NO login_code_watch job here: on-demand only (user decision
    # 2026-12-07 17:07, «هر وقت خودم در ربات گفتم»). No automatic
    # Gmail polling at any interval — neither 2 min nor 15 min.
    # Trigger: /logincode or the «🔐 کد ورود دیجی‌کالا» button
    # (handlers/logincode.py), which runs its own inline Gmail check
    # and broadcasts the arrival alert via
    # login_code_watcher.send_arrival_alert (v1.2.7).
    sched.add_job(shipping_reminders, "interval", minutes=30, args=[client, notifier], id="shipping_reminders")
    sched.add_job(settlements_reminder, CronTrigger(hour=8, minute=0, timezone="Asia/Tehran"), args=[client, notifier], id="settlements")
    sched.add_job(daily_goal_check, CronTrigger(hour=20, minute=0, timezone="Asia/Tehran"), args=[client, notifier], id="daily_goal")
    # v1.7.0: daily 09:00 product-status report + 15-min catch-up
    # tick (same-day send if the bot was down at 09:00; the DB
    # marker keeps it to once per day).
    sched.add_job(daily_status_report, CronTrigger(hour=9, minute=0, timezone="Asia/Tehran"), args=[client, notifier], id="daily_status_report")
    sched.add_job(daily_status_report, "interval", minutes=15, args=[client, notifier], id="daily_status_catchup")
    # v1.25.0 Basalam-only analytics for Milad: 08:30 snapshot +
    # capped alert bundle, 09:00 morning report (+ Saturday weekly),
    # 15-min catch-ups, once-per-day DB markers.
    sched.add_job(basalam_daily_job, CronTrigger(hour=8, minute=30, timezone="Asia/Tehran"), args=[client, notifier], id="basalam_daily_compute")
    sched.add_job(basalam_daily_job, "interval", minutes=15, args=[client, notifier], id="basalam_daily_catchup")
    sched.add_job(basalam_morning_job, CronTrigger(hour=9, minute=0, timezone="Asia/Tehran"), args=[client, notifier], id="basalam_morning_report")
    sched.add_job(basalam_morning_job, "interval", minutes=15, args=[client, notifier], id="basalam_morning_catchup")
    # v1.25.5 central shadow testing (seller 2026-12-25): bot keeps
    # reading live canonical; every few hours it only tests central
    # connectivity/latency/divergence and logs it. First run 2 min
    # after start so each deploy proves the path. Disable with
    # CENTRAL_SHADOW_ENABLED=0.
    from central_shadow import enabled as _shadow_enabled
    from central_shadow import interval_hours as _shadow_hours
    from central_shadow import run_shadow_check
    if _shadow_enabled():
        async def _central_shadow(notifier=notifier):
            await run_shadow_check(notifier=notifier)
        sched.add_job(_central_shadow, "interval",
                      hours=_shadow_hours(), id="central_shadow",
                      next_run_time=_now + timedelta(minutes=2),
                      max_instances=1, coalesce=True,
                      misfire_grace_time=600)
    return sched
