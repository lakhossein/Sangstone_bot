"""Scheduled jobs (APScheduler, Asia/Tehran) — DB-first (2026-12-07).

All jobs read from SQLite, never from Digikala directly, except the
single background refresh job (data_refresh, every 15 min) which polls
every live Digikala read endpoint and upserts into the DB (see cache.py).
Order status changes are REPORT-ONLY: the refresh detects them, records
them in order_status_history and notifies the admin. Nothing here writes
to Digikala.

Jobs:
- data_refresh (15 min): full refresh incl. new-order / status-change alerts
- shipping_reminders (30 min): 24h / 6h deadlines, from stored orders
- settlements_reminder (daily 08:00): tomorrow/today + amount mismatch, from DB
- weekly_report (Sat 09:00): 7-day sales from DB sales_history
- daily_goal_check (daily 20:00): monthly progress from DB
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from apscheduler.triggers.cron import CronTrigger

from cache import refresh_all
from config import settings
from db import (
    get_goal,
    list_orders,
    list_settlements_cache,
    list_users,
    monthly_sales_total,
)
from digikala_client import DigikalaClient
from notifier import DualNotifier
from utils import fmt_toman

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


async def _notify_admins(notifier: DualNotifier, text: str) -> None:
    users = await list_users(settings.database_path)
    if not users:
        logger.info("No users registered; scheduled message not sent: %s", text[:60])
        return
    for user in users:
        if user.get("platform") == "bale":
            await notifier.notify_all(None, user["user_id"], text)
        else:
            await notifier.notify_all(user["user_id"], None, text)


async def orders_poll(client: DigikalaClient, notifier: DualNotifier) -> None:
    """Backwards-compatible name: a full refresh round (orders included)."""
    await refresh_all(client, notifier)


async def data_refresh(client: DigikalaClient, notifier: DualNotifier) -> None:
    """The single background refresh job (every 15 min)."""
    await refresh_all(client, notifier)


async def shipping_reminders(client: DigikalaClient, notifier: DualNotifier) -> None:
    now = datetime.now()
    stored = await list_orders(settings.database_path, limit=100)
    seen_ids: set[str] = set()
    for order in stored:
        oid = str(order.get("order_id") or "")
        if not oid or oid in seen_ids:
            continue
        seen_ids.add(oid)
        try:
            deadline = datetime.fromisoformat(str(order["ship_deadline"]))
        except (KeyError, ValueError, TypeError):
            continue
        delta = deadline - now
        hours = delta.total_seconds() / 3600
        if 23 <= hours <= 25:
            await _notify_admins(notifier, f"⏰ مهلت ارسال سفارش {order['order_id']} ({order.get('product_title')}) تا ۲۴ ساعت دیگر است.")
        elif 5 <= hours <= 7:
            await _notify_admins(notifier, f"⏰ مهلت ارسال سفارش {order['order_id']} ({order.get('product_title')}) تا ۶ ساعت دیگر است.")


async def settlements_reminder(client: DigikalaClient, notifier: DualNotifier) -> None:
    today = datetime.now().date()
    for s in await list_settlements_cache(settings.database_path):
        try:
            due = datetime.fromisoformat(s["due_date"]).date()
        except ValueError:
            continue
        if due == today + timedelta(days=1):
            await _notify_admins(notifier, f"💰 تسویه فردا: {fmt_toman(s['amount'])}")
        elif due == today:
            await _notify_admins(notifier, f"💰 تسویه امروز: {fmt_toman(s['amount'])}")
        if s.get("expected_amount") is not None and s["expected_amount"] != s["amount"]:
            await _notify_admins(
                notifier,
                f"⚠️ اختلاف مبلغ تسویه {s['due_date']}: مبلغ {fmt_toman(s['amount'])} با مورد انتظار {fmt_toman(s['expected_amount'])} فرق دارد.",
            )


async def weekly_report(client: DigikalaClient, notifier: DualNotifier) -> None:
    from db import list_sales_history_db
    history = await list_sales_history_db(settings.database_path, 7)
    total = sum(h["amount"] for h in history)
    await _notify_admins(notifier, f"📅 گزارش هفتگی سنگستوون\nفروش ۷ روز گذشته: {fmt_toman(total)}\nجزئیات کامل: /analytics")


async def daily_goal_check(client: DigikalaClient, notifier: DualNotifier) -> None:
    month = date.today().strftime("%Y-%m")
    total = await monthly_sales_total(settings.database_path, month)
    users = await list_users(settings.database_path)
    for user in users:
        goal = await get_goal(settings.database_path, user["user_id"], month)
        if not goal:
            continue
        target = goal["target_amount"]
        pct = (total / target * 100) if target else 0
        if total >= target:
            text = f"🎉 به هدف فروش {month} رسیدی! فروش: {fmt_toman(total)} از {fmt_toman(target)}"
        elif pct < 50 and date.today().day >= 20:
            text = f"⚠️ هدف {month}: {fmt_toman(total)} از {fmt_toman(target)} — از هدف عقبی."
        else:
            continue
        if user.get("platform") == "bale":
            await notifier.notify_all(None, user["user_id"], text)
        else:
            await notifier.notify_all(user["user_id"], None, text)


def build_scheduler(client: DigikalaClient, notifier: DualNotifier) -> AsyncIOScheduler:
    sched = AsyncIOScheduler(timezone=settings.timezone)
    sched.add_job(data_refresh, "interval", minutes=15, args=[client, notifier], id="data_refresh")
    sched.add_job(shipping_reminders, "interval", minutes=30, args=[client, notifier], id="shipping_reminders")
    sched.add_job(settlements_reminder, CronTrigger(hour=8, minute=0), args=[client, notifier], id="settlements")
    sched.add_job(weekly_report, CronTrigger(day_of_week="sat", hour=9, minute=0), args=[client, notifier], id="weekly_report")
    sched.add_job(daily_goal_check, CronTrigger(hour=20, minute=0), args=[client, notifier], id="daily_goal")
    return sched
