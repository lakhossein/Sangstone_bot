"""Proactive monitoring (v1.18.1).

One evaluation pass over canonical + bot DBs (read-only) producing
findings {domain, severity, key, title, detail, action}. Critical
findings alert managers immediately (deduped, 6h cooldown, escalate
after 24h, recovery notice on clear); warnings go to the daily
09:00 digest. Thresholds documented in digikala/MONITORING.md.
State lives in bot DB table monitoring_state.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
from contextlib import closing
from dbconn import connect_sync
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

CRITICAL, WARNING = "critical", "warning"
COOLDOWN_H, ESCALATE_H = 6, 24

# thresholds (see MONITORING.md)
T = dict(poll_age_s=300, refresh_stale_min=15, heavy_stale_min=70, panel_scan_stale_h=8,
         basalam_stale_h=26, manual_queue_min=10, question_h=24,
         order_deadline_h=24, ticket_no_reply_d=3, ref_price_d=7,
         disk_free_gb=5, wal_mb=64, backup_age_d=2, export_stale_h=8)


def _ro(path):
    return connect_sync(f"file:{path}?mode=ro", uri=True)


def _q(con, sql, args=()):
    try:
        return con.execute(sql, args).fetchall()
    except sqlite3.Error:
        return []


def _one(con, sql, args=()):
    r = _q(con, sql, args)
    return r[0][0] if r else None


def _parse(ts):
    if not ts:
        return None
    try:
        d = datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
        return d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def evaluate(bot_db: str, canonical_db: str | None = None,
             now: datetime | None = None, data_dir: str | None = None,
             repo_dir: str | None = None) -> list[dict]:
    # v1.25.4: connections close on every path, including the
    # canonical-missing early return and any exception.
    now = now or datetime.now(timezone.utc)
    data_dir = Path(data_dir or Path(bot_db).parent)
    canonical_db = canonical_db or str(data_dir / "canonical.db")
    with closing(_ro(bot_db)) as bot:
        if not Path(canonical_db).exists():
            return _evaluate_open(bot, None, canonical_db, now,
                                  data_dir, repo_dir)
        with closing(_ro(canonical_db)) as can:
            return _evaluate_open(bot, can, canonical_db, now,
                                  data_dir, repo_dir)


def _evaluate_open(bot, can, canonical_db, now, data_dir,
                   repo_dir) -> list[dict]:
    F = []

    def add(domain, sev, key, title, detail, action=""):
        F.append(dict(domain=domain, severity=sev, key=key, title=title,
                      detail=detail, action=action))

    if can is None:
        add("sync", CRITICAL, "canonical_missing", "دیتابیس اصلی پیدا نشد",
            canonical_db, "مسیر canonical.db را بررسی کنید")
        return F

    # 1 bot health -------------------------------------------------
    ph = data_dir / "poll_health.json"
    if ph.exists():
        try:
            d = json.loads(ph.read_text())
            age = (now - _parse(d["checked_at"])).total_seconds()
            for plat, a in (d.get("poll_age_seconds") or {}).items():
                if a > T["poll_age_s"] or age > T["poll_age_s"]:
                    add("bot", CRITICAL, f"poll_{plat}",
                        f"پولینگ {plat} متوقف شده",
                        f"آخرین پیام {int(max(a, age))} ثانیه پیش",
                        "سرویس ربات را ری‌استارت کنید")
        except Exception:
            add("bot", WARNING, "poll_health_bad", "فایل سلامت پولینگ خوانا نیست", str(ph))
    meta = {r[0]: r[1] for r in _q(bot, "SELECT dataset,last_updated_at FROM cache_meta")}
    # v1.20.0: light بررسی سبک پنل every 5 min; heavy catalog 30 min.
    ref = _parse(meta.get("light_panel_check") or meta.get("orders"))
    if ref and (now - ref) > timedelta(minutes=T["refresh_stale_min"]):
        add("bot", CRITICAL, "refresh_stale", "بررسی سبک پنل عقب افتاده",
            f"آخرین بررسی سبک موفق {int((now-ref).total_seconds()//60)} دقیقه پیش",
            "لاگ ربات و دسترسی پنل را چک کنید")
    href = _parse(meta.get("heavy_refresh") or meta.get("catalog_sync"))
    if href and (now - href) > timedelta(minutes=T["heavy_stale_min"]):
        add("bot", WARNING, "heavy_refresh_stale", "رفرش سنگین کاتالوگ عقب افتاده",
            f"آخرین اسکن کاتالوگ {int((now-href).total_seconds()//60)} دقیقه پیش",
            "لاگ ربات و دسترسی پنل را چک کنید")

    # 2 sync integrity ---------------------------------------------
    for name, con in (("canonical", can), ("bot", bot)):
        fk = _q(con, "PRAGMA foreign_key_check")
        if fk:
            add("sync", CRITICAL, f"fk_{name}", f"خطای کلید خارجی در {name}",
                f"{len(fk)} ردیف", "قبل از هر نوشتن، FK را اصلاح کنید")
        ic = _one(con, "PRAGMA quick_check")
        if ic not in (None, "ok"):
            add("sync", CRITICAL, f"integrity_{name}", f"خرابی دیتابیس {name}", str(ic))
    cm = {(r[0].replace("DKP-", ""), r[1]) for r in _q(
        can, "SELECT dkp,basalam_pid FROM matches WHERE deleted_at IS NULL")}
    bm = {(str(r[0]), r[1]) for r in _q(bot, "SELECT dkp,basalam_pid FROM basalam_map")}
    if cm != bm:
        add("sync", CRITICAL, "matches_diverge", "اختلاف نگاشت دیتابیس و ربات",
            f"canonical={len(cm)} bot={len(bm)} "
            f"canonical-only={len(cm-bm)} bot-only={len(bm-cm)}",
            "سینک را اجرا و جفت متفاوت را کامل کنید")
    for tbl, c_sql, b_sql, label in [
            ("catalog", "SELECT count(*) FROM dk_products WHERE not_in_panel=0 AND deleted_at IS NULL",
             "SELECT count(*) FROM digikala_catalog WHERE not_in_panel=0 AND dkp IS NOT NULL", "کاتالوگ"),
            ("basalam", "SELECT count(*) FROM basalam_products WHERE deleted_at IS NULL",
             "SELECT count(*) FROM basalam_catalog", "باسلام"),
            ("orders", "SELECT count(*) FROM dk_orders",
             "SELECT count(*) FROM orders", "سفارش‌ها"),
            ("questions", "SELECT count(*) FROM dk_buyer_questions",
             "SELECT count(*) FROM buyer_questions", "سؤال‌های خریدار"),
            ("dupcases", "SELECT count(*) FROM duplicate_cases WHERE status IN ('pending_decision','deletion_requested')",
             "SELECT count(*) FROM duplicate_cases WHERE status IN ('pending_decision','deletion_requested')", "پرونده تکراری")]:
        c, b = _one(can, c_sql), _one(bot, b_sql)
        if c is not None and b is not None and c != b:
            add("sync", CRITICAL if tbl in ("catalog","basalam","orders") else WARNING, f"count_{tbl}", f"اختلاف شمارش {label}",
                f"canonical={c} bot={b}", "سینک کامل اجرا شود")
    stuck = _q(can, "SELECT id,dkp,basalam_pid,matched_at FROM manual_matches "
                    "WHERE synced_at IS NULL")
    old = [r for r in stuck if _parse(r[3]) and
           now - _parse(r[3]) > timedelta(minutes=T["manual_queue_min"])]
    if old:
        add("sync", CRITICAL, "manual_queue_stuck", "تطبیق دستی در صف گیر کرده",
            f"{len(old)} مورد، اولین: {old[0][1]}↔{old[0][2]}",
            "علت تکمیل‌نشدن در canonical را رفع کنید")

    # 3 sources ------------------------------------------------------
    kv = {r[0]: r[1] for r in _q(can, "SELECT key,value FROM meta_kv")}
    scan = _parse((kv.get("panel_scan_last_complete") or "").split(" ")[0])
    if scan and now - scan > timedelta(hours=T["panel_scan_stale_h"]):
        add("sources", CRITICAL, "panel_scan_stale", "اسنپ‌شات پنل عقب افتاده",
            f"آخرین اسکن کامل {int((now-scan).total_seconds()//3600)} ساعت پیش",
            "اسکن کاتالوگ ۳۰ دقیقه‌ای و اسنپ‌شات‌های ۰۴:۰۰/۲۱:۰۰ را چک کنید")
    bmax = _parse(_one(can, "SELECT max(fetched_at) FROM basalam_products"))
    if bmax and now - bmax > timedelta(hours=T["basalam_stale_h"]):
        add("sources", WARNING, "basalam_stale", "داده باسلام کهنه است",
            f"آخرین دریافت {int((now-bmax).total_seconds()//3600)} ساعت پیش")
    n_base = _one(can, "SELECT count(*) FROM basalam_products WHERE deleted_at IS NULL") or 0
    if 0 < n_base < 6000:
        add("sources", CRITICAL, "basalam_drop", "افت ناگهانی کاتالوگ باسلام",
            f"{n_base} کالا", "اسکن ناقص را برگردانید")

    # 4 business queues ----------------------------------------------
    q = _q(can, "SELECT question_id,dkp,asked_on FROM dk_buyer_questions "
                "WHERE coalesce(answer_count,0)=0")
    old_q = [r for r in q if _parse(r[2]) and now - _parse(r[2]) > timedelta(hours=T["question_h"])]
    if old_q:
        add("business", WARNING, "questions_old", "سؤال خریدار بی‌پاسخ قدیمی",
            f"{len(old_q)} سؤال بالای ۲۴ ساعت: "
            + "، ".join(str(r[0]) for r in old_q[:5]),
            "پاسخ آماده و تأیید فروشنده")
    # v1.19.0 deadline alert at uncovered-item level: an awaiting
    # order whose items are already covered by a received warehouse
    # shipment is delivered, not urgent; partial coverage lists the
    # exact uncovered units. Managers only (seller 2026-12-22).
    soon = _q(can, "SELECT order_id,commitment_date FROM dk_orders WHERE "
                   "status IN ('awaiting_shipment','awaited_drop_off') AND commitment_date IS NOT NULL")
    urgent = [r for r in soon if _parse(r[1]) and
              _parse(r[1]) - now < timedelta(hours=T["order_deadline_h"])]
    if urgent:
        detail_parts = []
        for oid, _cd in urgent:
            uncovered = _q(can, """
                SELECT i.variant_id,
                       i.quantity - COALESCE(SUM(si.allocated_quantity),0)
                FROM dk_order_items i
                LEFT JOIN dk_shipment_items si
                  ON si.order_id=i.order_id
                 AND si.variant_id=CAST(i.variant_id AS TEXT)
                 AND si.deleted_at IS NULL
                 AND si.allocation_method IN
                     ('fifo_commitment','fifo_partial')
                WHERE i.order_id=?
                GROUP BY i.order_item_id, i.variant_id, i.quantity
                HAVING i.quantity - COALESCE(
                    SUM(si.allocated_quantity),0) > 0""", (oid,))
            if uncovered:
                detail_parts.append(
                    f"{oid} ({'، '.join(f'{v}:{q} واحد پوشش‌نداده' for v, q in uncovered)})")
            elif not _q(can, "SELECT 1 FROM dk_order_items"
                             " WHERE order_id=?", (oid,)):
                detail_parts.append(str(oid))
        if detail_parts:
            add("business", CRITICAL, "order_deadline",
                "سفارش نزدیک مهلت ارسال",
                f"{len(detail_parts)} سفارش: " + "، ".join(detail_parts),
                "تأمین و ارسال همین امروز")
    # v1.18.3: order status must not lag the refresh — canonical
    # dk_orders fetched_at vs bot orders cache_meta (the delivered
    # orders stayed awaiting_shipment in both while the panel had
    # them received; derivation now runs every refresh, and any
    # canonical lag behind the bot refresh is itself a finding).
    _can_ord = _parse(_one(can, "SELECT max(fetched_at) FROM dk_orders"))
    _bot_ord = _parse(_one(bot, "SELECT last_updated_at FROM cache_meta "
                                "WHERE dataset='orders'"))
    if _bot_ord:
        # cache_meta timestamps are Tehran wall time stored naive;
        # canonical fetched_at is UTC. Normalize before comparing.
        _bot_ord = _bot_ord - timedelta(hours=3, minutes=30)
    if _can_ord and _bot_ord and _bot_ord - _can_ord > timedelta(minutes=40):
        add("sync", CRITICAL, "order_status_stale",
            "وضعیت سفارش‌ها در دیتابیس از رفرش عقب است",
            f"canonical {int((_bot_ord-_can_ord).total_seconds()//60)} دقیقه عقب‌تر از ربات",
            "سینک سفارش‌ها را بررسی کنید")
    blocked = _q(bot, "SELECT status,count(*) FROM stock_confirmations "
                      "WHERE status LIKE 'blocked%' OR status LIKE '%fail%' GROUP BY status")
    if blocked:
        add("business", WARNING, "variant_blocked", "ثبت تنوع مسدود شده",
            "، ".join(f"{s}: {n}" for s, n in blocked))
    ref_old = _q(can, "SELECT ticket_code,created_at FROM dk_tickets WHERE "
                      "status LIKE '%بررسی%' OR status='in_review' OR status='new'")
    old_t = [r for r in ref_old if _parse(r[1]) and
             now - _parse(r[1]) > timedelta(days=T["ticket_no_reply_d"])]
    if old_t:
        add("business", WARNING, "tickets_aging", "تیکت بدون پاسخ مانده",
            f"{len(old_t)} تیکت بالای {T['ticket_no_reply_d']} روز: "
            + "، ".join(str(r[0]) for r in old_t[:5]))
    ramp_blocked = _one(can, "SELECT count(*) FROM pricing_ramp WHERE status='blocked' "
                             "AND deleted_at IS NULL") or 0
    if ramp_blocked:
        add("business", WARNING, "ramp_blocked", "افزایش قیمت مسدود (بازه مرجع)",
            f"{ramp_blocked} تنوع", "درخواست تغییر قیمت مرجع پیگیری شود")
    # price anomalies: active variant below purchase or ~10x off target
    anom = _q(can, """SELECT v.dkp,v.variant_id,v.price_sale_rial,p.purchase_price_rial
        FROM dk_variants v JOIN dk_products p ON p.dkp=v.dkp
        WHERE v.active=1 AND v.deleted_at IS NULL AND p.purchase_price_rial>0
        AND (v.price_sale_rial < p.purchase_price_rial
             OR v.price_sale_rial < p.purchase_price_rial/5) LIMIT 10""")
    if anom:
        add("business", CRITICAL, "price_anomaly", "قیمت فروش زیر قیمت خرید",
            "، ".join(f"{r[0]}: {r[2]:,}<{r[3]:,} ریال" for r in anom[:5]),
            "همین حالا قیمت را اصلاح یا تنوع را غیرفعال کنید")
    stock_mm = _one(can, """SELECT count(*) FROM dk_variants v
        JOIN matches m ON m.dkp=v.dkp AND m.deleted_at IS NULL
        JOIN basalam_products b ON b.pid=m.basalam_pid
        WHERE v.active=1 AND v.marketplace_stock>0 AND coalesce(b.stock,0)<=3""") or 0
    if stock_mm:
        add("business", WARNING, "stock_mismatch", "موجودی دیجی‌کالا بدون پشتوانه باسلام",
            f"{stock_mm} تنوع فعال با موجودی باسلام ≤۳")
    act_un = _one(can, """SELECT count(DISTINCT v.dkp) FROM dk_variants v
        JOIN dk_products p ON p.dkp=v.dkp AND p.not_in_panel=0
        LEFT JOIN matches m ON m.dkp=v.dkp AND m.deleted_at IS NULL
        WHERE v.active=1 AND m.dkp IS NULL""") or 0
    if act_un:
        add("business", WARNING, "active_unmatched", "تنوع فعال بدون تطبیق باسلام",
            f"{act_un} کالا", "در دور تطبیق اولویت بگیرند")

    # 5 jobs (registry file written by job runs; absence = warning once) --
    reg = data_dir / "job_registry.json"
    if reg.exists():
        try:
            jobs = json.loads(reg.read_text())
            # v1.20.0 schedule: snapshot 04:00+21:00 (17h gap),
            # Basalam daily 03:00, tickets Mon/Wed/Sat, reference
            # Tue+Sat.
            expect = {"matching_am": 26, "matching_pm": 26, "snapshot": 20,
                      "ticket_check": 80, "basalam_weekly": 26,
                      "basalam_daily": 26,
                      "pricing_ramp": 192, "reference_weekly": 110}
            for name, max_h in expect.items():
                last = _parse((jobs.get(name) or {}).get("last_ok"))
                if last and now - last > timedelta(hours=max_h):
                    add("jobs", CRITICAL, f"job_missed_{name}",
                        f"جاب {name} اجرا نشده",
                        f"آخرین اجرای موفق {int((now-last).total_seconds()//3600)} ساعت پیش")
        except Exception:
            add("jobs", WARNING, "job_registry_bad", "رجیستری جاب‌ها خوانا نیست", str(reg))

    # 6 infra ----------------------------------------------------------
    free_gb = shutil.disk_usage(data_dir).free / 1e9
    if free_gb < T["disk_free_gb"]:
        add("infra", CRITICAL, "disk_low", "فضای دیسک کم است",
            f"{free_gb:.1f} گیگابایت آزاد")
    wal = Path(canonical_db + "-wal")
    if wal.exists() and wal.stat().st_size > T["wal_mb"] * 1e6:
        add("infra", WARNING, "wal_big", "WAL دیتابیس بزرگ شده",
            f"{wal.stat().st_size//1000000} مگابایت", "checkpoint اجرا شود")
    backups = sorted((data_dir / "backups").glob("canonical*.db"),
                     key=lambda p: p.stat().st_mtime) if (data_dir / "backups").exists() else []
    if not backups or time.time() - backups[-1].stat().st_mtime > T["backup_age_d"] * 86400:
        add("infra", WARNING, "backup_old", "بکاپ تازه دیتابیس نیست",
            backups[-1].name if backups else "بدون بکاپ")
    if repo_dir:
        exp = Path(repo_dir) / "digikala" / "canonical.sql.gz"
        if exp.exists() and time.time() - exp.stat().st_mtime > T["export_stale_h"] * 3600:
            add("infra", WARNING, "export_stale", "خروجی ریپازیتوری کهنه است",
                f"{int((time.time()-exp.stat().st_mtime)//3600)} ساعت")

    # 7 data quality ---------------------------------------------------
    null_pp = _one(can, """SELECT count(*) FROM matches m JOIN dk_products p ON p.dkp=m.dkp
        WHERE m.deleted_at IS NULL AND p.not_in_panel=0
        AND coalesce(p.purchase_price_rial,0)=0""") or 0
    if null_pp:
        add("quality", WARNING, "null_purchase", "قیمت خرید خالی برای کالای تطبیق‌یافته",
            f"{null_pp} کالا")
    stub = _one(can, """SELECT count(*) FROM matches m JOIN basalam_products b
        ON b.pid=m.basalam_pid WHERE m.deleted_at IS NULL
        AND (b.title IS NULL OR coalesce(b.original_price_toman,0)=0)""") or 0
    if stub:
        add("quality", WARNING, "basalam_stub", "معادل باسلام بدون عنوان/قیمت",
            f"{stub} مورد")
    coll = _q(can, "SELECT code,count(*) c FROM model_codes WHERE dkp IS NOT NULL "
                   "GROUP BY code HAVING c>1")
    dup_pid = _q(can, "SELECT basalam_pid,count(*) c FROM matches WHERE deleted_at IS NULL "
                      "GROUP BY basalam_pid HAVING c>1")
    if coll or dup_pid:
        add("quality", CRITICAL, "code_collision", "برخورد کد مدل یا مالکیت تکراری pid",
            f"کد مدل: {len(coll)}، pid: {len(dup_pid)}")
    leak = _one(can, "SELECT count(*) FROM v_unmatched WHERE dkp IN "
                     "(SELECT dkp FROM matches WHERE deleted_at IS NULL)") or 0
    if leak:
        add("quality", CRITICAL, "soft_delete_leak", "نشت حذف نرم به نما",
            f"{leak} کالای تطبیق‌یافته در نمای بدون‌نگاشت")
    # approved-no-variant stuck (eligible, no variant, >7d in queue)
    anv = _one(bot, "SELECT count(*) FROM stock_confirmations "
                    "WHERE status='pending_creation'") or 0
    if anv:
        add("business", WARNING, "approved_no_variant_stuck",
            "تأییدشده بدون تنوع در صف ساخت", f"{anv} مورد")
    # unmatched trend vs previous snapshot count in meta
    un_now = _one(can, "SELECT count(*) FROM dk_products p "
                       "WHERE p.not_in_panel=0 AND p.deleted_at IS NULL "
                       "AND NOT EXISTS (SELECT 1 FROM matches m "
                       "WHERE m.dkp=p.dkp AND m.deleted_at IS NULL)") or 0
    prev_un = kv.get("monitoring_unmatched_prev")
    if prev_un and un_now - int(prev_un) > 50:
        add("quality", WARNING, "unmatched_jump", "جهش کالای بدون تطبیق",
            f"{prev_un} ← {un_now}")
    # event-log saturation / freshness
    try:
        import eventlog as _el
        sat = _el.saturation()
        if sat["queue_depth"] > 800 or sat["dropped_debug"] > 0:
            add("infra", WARNING, "eventlog_saturation",
                "صف لاگ اشباع شده",
                f"عمق {sat['queue_depth']}/{sat['queue_max']}، "
                f"debug حذف‌شده {sat['dropped_debug']}")
    except Exception:
        pass
    return F


def process_alerts(bot_db: str, findings: list[dict],
                   now: datetime | None = None) -> tuple[list[str], list[str]]:
    """Dedupe/cooldown/recovery. Returns (critical_messages, recovered)."""
    now = now or datetime.now(timezone.utc)
    with closing(connect_sync(bot_db)) as con:
        con.execute("""CREATE TABLE IF NOT EXISTS monitoring_state(
            key TEXT PRIMARY KEY, severity TEXT, signature TEXT,
            first_seen TEXT, last_alerted TEXT, active INTEGER)""")
        msgs, recovered = [], []
        crit = {f["key"]: f for f in findings if f["severity"] == CRITICAL}
        for key, f in crit.items():
            sig = f["title"] + "|" + f["detail"]
            row = con.execute("SELECT signature,first_seen,last_alerted,active "
                              "FROM monitoring_state WHERE key=?", (key,)).fetchone()
            first = _parse(row[1]) if row and row[3] else now
            last = _parse(row[2]) if row else None
            due = (not row or not row[3] or row[0] != sig or last is None or
                   now - last > timedelta(hours=COOLDOWN_H))
            escalate = first and now - first > timedelta(hours=ESCALATE_H) and due
            if due:
                msgs.append(("🚨 " if escalate else "⚠️ ") + f["title"] + "\n" + f["detail"]
                            + (f"\nاقدام: {f['action']}" if f["action"] else ""))
                last = now
            con.execute("INSERT OR REPLACE INTO monitoring_state VALUES (?,?,?,?,?,1)",
                        (key, CRITICAL, sig, (first or now).isoformat(),
                         (last or now).isoformat()))
        for key, title in con.execute(
                "SELECT key,signature FROM monitoring_state WHERE active=1").fetchall():
            if key not in crit:
                con.execute("UPDATE monitoring_state SET active=0 WHERE key=?", (key,))
                recovered.append("✅ رفع شد: " + str(title).split("|")[0])
        con.commit()
    return msgs, recovered


def health_text(findings: list[dict], now: datetime | None = None,
                bot_db: str | None = None) -> str:
    domains = [("bot", "ربات"), ("sync", "همگام‌سازی"), ("sources", "منابع"),
               ("business", "صف‌های کاری"), ("jobs", "جاب‌ها"),
               ("infra", "زیرساخت"), ("quality", "کیفیت داده")]
    lines = ["🩺 <b>سلامت سیستم</b>"]
    for code, fa in domains:
        fs = [f for f in findings if f["domain"] == code]
        icon = "🔴" if any(f["severity"] == CRITICAL for f in fs) else \
               "🟡" if fs else "🟢"
        lines.append(f"{icon} {fa}" + (f" — {len(fs)} مورد" if fs else " — سالم"))
        for f in fs[:6]:
            lines.append(f"• {f['title']}: {f['detail']}")
    # v1.20.0: بررسی سبک پنل as its own visible line (last run +
    # change counts), between the 04:00/21:00 full snapshots.
    if bot_db:
        try:
            with closing(_ro(bot_db)) as con:
                r = con.execute(
                    "SELECT last_updated_at,note FROM cache_meta"
                    " WHERE dataset='light_panel_check'").fetchone()
            if r:
                _c = json.loads(r[1] or "{}")
                lines.append(
                    "🔎 بررسی سبک پنل (هر ۵ دقیقه): آخرین اجرا "
                    f"{r[0]} — سفارش تازه {_c.get('new_orders', 0)}، "
                    f"تغییر وضعیت سفارش {_c.get('order_status_flips', 0)}، "
                    f"سؤال تازه {_c.get('questions_new', 0)}")
            else:
                lines.append("🔎 بررسی سبک پنل: هنوز اجرایی ثبت نشده")
        except Exception:
            pass
    return "\n".join(lines)


def warning_lines(findings: list[dict]) -> list[str]:
    return [f"• {f['title']}: {f['detail']}" for f in findings
            if f["severity"] == WARNING]


def save_snapshot(bot_db: str, findings: list[dict]) -> None:
    with closing(connect_sync(bot_db)) as con:
        con.execute("CREATE TABLE IF NOT EXISTS monitoring_snapshot("
                    "id INTEGER PRIMARY KEY CHECK(id=1), at TEXT, findings TEXT)")
        con.execute("INSERT OR REPLACE INTO monitoring_snapshot VALUES (1,?,?)",
                    (datetime.now(timezone.utc).isoformat(),
                     json.dumps(findings, ensure_ascii=False)))
        con.commit()


def load_snapshot(bot_db: str) -> tuple[str | None, list[dict]]:
    try:
        with closing(_ro(bot_db)) as con:
            r = con.execute("SELECT at,findings FROM monitoring_snapshot WHERE id=1").fetchone()
        return (r[0], json.loads(r[1])) if r else (None, [])
    except sqlite3.Error:
        return None, []


def run_monitoring(bot_db: str, repo_dir: str | None = None):
    findings = evaluate(bot_db, repo_dir=repo_dir)
    msgs, recovered = process_alerts(bot_db, findings)
    save_snapshot(bot_db, findings)
    return findings, msgs, recovered
