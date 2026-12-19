"""Scheduled jobs (APScheduler, Asia/Tehran) — DB-first (2026-12-07).

All jobs read from SQLite, never from Digikala directly, except the
single background refresh job (data_refresh, every 15 min) which polls
every live Digikala read endpoint and upserts into the DB (see cache.py).
Order status changes are REPORT-ONLY: the refresh detects them, records
them in order_status_history and notifies the admin. Nothing here writes
to Digikala.

Jobs:
- data_refresh (15 min): full refresh incl. new-order / status-change alerts
- (v1.6.3, user 2026-12-18 23:28: no separate daily job — the
  15-minute data_refresh updates EVERYTHING, incl. catalog sync
  with the panel)
- shipping_reminders (30 min): 24h / 6h deadlines, from stored orders
- settlements_reminder (daily 08:00): tomorrow/today + amount mismatch, from DB
- weekly_report (Sat 09:00): 7-day sales from DB sales_history
- daily_status_report (daily 09:00 Tehran, v1.7.0, digest
  v1.9.7): ALL product status changes + variant created/blocked/
  queue of the last 24h in ONE message to all managers (no
  per-event messages); a 15-min
  catch-up tick sends it the same day if the bot was down at
  09:00 (once per day, DB marker)
- daily_goal_check (daily 20:00): monthly progress from DB
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from admins import notify_admins
from cache import refresh_all
from config import settings
from db import (
    daily_sales,
    get_goal,
    list_orders,
    list_settlements_cache,
    list_users,
    monthly_sales_total,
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


async def data_refresh(client: DigikalaClient, notifier: DualNotifier) -> None:
    """The single background refresh job (every 15 min)."""
    await refresh_all(client, notifier)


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
    today = datetime.now().date()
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


async def weekly_report(client: DigikalaClient, notifier: DualNotifier) -> None:
    from db import list_sales_history_db
    history = await list_sales_history_db(settings.database_path, 7)
    total = sum(h["amount"] for h in history)
    prev = await list_sales_history_db(settings.database_path, 14)
    prev_total = sum(h["amount"] for h in prev[7:]) if len(prev) > 7 else 0
    if history:
        span = f"{fmt_jalali_short(history[0]['day'])} تا {fmt_jalali_short(history[-1]['day'])}"
    else:
        span = tehran_now_jalali()
    lines = [f"<b>📅 گزارش هفتگی سنگستوون</b> — {span}",
             f"فروش ۷ روز گذشته: <b>{fmt_rial(total)}</b>"]
    if prev_total:
        diff = total - prev_total
        arrow = "▲" if diff >= 0 else "▼"
        lines.append(f"هفته قبل: {fmt_rial(prev_total)} ({arrow} {fmt_rial(abs(diff))})")
    for h in history:
        lines.append(f"• {fmt_jalali_short(h['day'])}: {fmt_rial(h['amount'])}")
    lines.append("جزئیات کامل: /analytics")
    await _notify_admins(notifier, "\n".join(lines),
                         _alert_keyboard(("📊 تحلیل‌ها", "more:analytics")))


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


def build_scheduler(client: DigikalaClient, notifier: DualNotifier) -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone=settings.timezone)
    # v1.1.3 (performance): the job options used to be implicit
    # APScheduler defaults. Make them explicit — a Digikala-slow round
    # (45 s timeout x retries) must never overlap itself or silently
    # misfire; coalesce collapses a backlog into one run.
    sched.add_job(data_refresh, "interval", minutes=15, args=[client, notifier], id="data_refresh",
                  max_instances=1, coalesce=True, misfire_grace_time=60)
    # NO login_code_watch job here: on-demand only (user decision
    # 2026-12-07 17:07, «هر وقت خودم در ربات گفتم»). No automatic
    # Gmail polling at any interval — neither 2 min nor 15 min.
    # Trigger: /logincode or the «🔐 کد ورود دیجی‌کالا» button
    # (handlers/logincode.py), which runs its own inline Gmail check
    # and broadcasts the arrival alert via
    # login_code_watcher.send_arrival_alert (v1.2.7).
    sched.add_job(shipping_reminders, "interval", minutes=30, args=[client, notifier], id="shipping_reminders")
    sched.add_job(settlements_reminder, CronTrigger(hour=8, minute=0), args=[client, notifier], id="settlements")
    sched.add_job(weekly_report, CronTrigger(day_of_week="sat", hour=9, minute=0), args=[client, notifier], id="weekly_report")
    sched.add_job(daily_goal_check, CronTrigger(hour=20, minute=0), args=[client, notifier], id="daily_goal")
    # v1.7.0: daily 09:00 product-status report + 15-min catch-up
    # tick (same-day send if the bot was down at 09:00; the DB
    # marker keeps it to once per day).
    sched.add_job(daily_status_report, CronTrigger(hour=9, minute=0), args=[client, notifier], id="daily_status_report")
    sched.add_job(daily_status_report, "interval", minutes=15, args=[client, notifier], id="daily_status_catchup")
    return sched
