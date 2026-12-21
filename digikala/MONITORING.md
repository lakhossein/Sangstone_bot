# Monitoring (v1.17.0, seller order 2026-12-21)

Evaluation runs every 15-min bot refresh (off-loop, `monitoring.py`),
snapshot stored in bot DB; managers see «تحلیل‌ها ← ۱۱. سلامت سیستم».
Critical = immediate to all 3 manager chats, dedupe 6h cooldown,
escalate 🚨 after 24h, ✅ recovery notice on clear.
Warning = daily 09:00 digest section only. Product-status news stays
daily-digest-only per standing rule.

| Domain | Check | Threshold | Severity |
|---|---|---|---|
| bot | polling age Telegram/Bale | >300s | critical |
| bot | refresh freshness | >40min | critical |
| sync | FK / integrity canonical+bot | any | critical |
| sync | matches pair-set canonical vs bot | differ | critical |
| sync | catalog/Basalam/orders counts | differ | critical |
| sync | questions/duplicate-case counts | differ | warning |
| sync | manual-match queue stuck | >10min | critical |
| sources | panel complete scan age | >8h | critical |
| sources | Basalam data age / catalog drop | >26h / <6000 | warning/critical |
| business | unanswered buyer question | >24h | warning |
| business | order commitment deadline, uncovered items only (v1.19.0; managers only) | <24h | critical |
| business | variant creation blocked / ramp blocked | >0 | warning |
| business | ticket no reply | >3d | warning |
| business | active price below purchase | any | critical |
| business | Digikala stock vs Basalam ≤3 | >0 | warning |
| business | active unmatched variants | >0 | warning |
| jobs | job_registry last_ok vs cadence | matching/ticket 26h, snapshot 8h, weekly 192h | critical |
| infra | disk free / WAL / backup age / export age | <5GB / >64MB / >2d / >8h | critical/warning |
| quality | null purchase price, Basalam stub | >0 | warning |
| quality | model-code/pid collision, soft-delete leak | any | critical |

Job runs record `data/job_registry.json` {job: {last_ok}}; missing
registry = no job findings (registry adoption is incremental).

## Structured event log (v1.18.0)
Subsystem `eventlog.py`: every operation writes one sanitized event
to canonical table `monitoring_events` (local only, excluded from
public export) + rotating JSONL `data/logs/events.jsonl`
(10MB x 10). Fields: ts UTC+Tehran, level, subsystem, event_type,
actor (platform/system/job, never chat IDs), entity (DKP/pid/order/
command), run_id, duration_ms, outcome, detail JSON.
Sanitizer drops forbidden keys (token/password/otp/code/...) and
redacts secret-shaped strings; message text is never logged.
Retention: 90 days hot in DB (hourly-throttled prune), file
rotation bounds disk. Indexes: ts, (entity,ts), (subsystem,level,ts).
Taxonomy: bot/update, bot/handler_error, refresh/cycle,
monitoring/evaluate (+alert/recovery via findings), sync, match,
variant, price, order, ticket, job, deploy, backup.
Query: bot «تحلیل‌ها ← ۱۲. رویدادهای سیستم», or
`python3 digikala/log_query.py [--entity DKP-...] [--subsystem sync]
[--level error] [--limit 50]`.

## Architecture v1.18.1 (seller approved 2026-12-21)
`log_event()` non-blocking → bounded queue (1000) → batch writer
thread (50 events / 0.5s) → canonical `monitoring_events`
(append-only, WAL) + rotating JSONL (10MB×10). Critical events
synchronous/guaranteed; debug drops under pressure with counter;
user path never waits on disk (≤500ms). Schema: schema_version=1,
ts UTC+Tehran, level, subsystem, event_type (taxonomy registry in
eventlog.py), actor (platform/system/job, never chat ID), entity,
correlation_id/run_id, duration_ms, outcome, detail JSON allowlist.
Indexes: ts, (entity,ts), (subsystem,level,ts), correlation.
Redaction at emission (forbidden keys, secret patterns, no message
text). Retention 90d hot hourly prune; logs local, excluded from
public export; backup includes events.
RED metrics per subsystem (rate/h, error %, p50/p95 duration) via
`eventlog.red_metrics()`; saturation = queue depth/dropped debug,
DB/WAL/disk checks. Instrumented: bot updates/errors, refresh
cycle + panel API status/latency/429/425, sync canonical/catalog/
health, manual match + completion, supply marking, refresh job,
monitoring evaluate/alert/recovery, shipment created/received/status (v1.19.0).
Runbooks: critical alert text carries action; sync divergence →
complete pair into canonical; refresh stale → panel/API logs
(`log_query.py --subsystem refresh --level error`); queue stuck →
manual-match completion cause; price anomaly → fix/deactivate now.
