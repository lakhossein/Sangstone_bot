# Fundamental reliability options — Sangstone bot (@sangstonebot)

Date: 2026-12-08 (17 Azar 1405). Research only — nothing deployed, bought, or signed up for.
Live bot at research time: v1.2.1, running on this VM with the 5-minute watchdog cron.
No token or credential values appear in this file.

## 1. Why the bot keeps stopping — the root cause

This VM is ephemeral and is replaced by the runtime, wiping `/etc`,
systemd units, running processes, and the journal. Only `~` (home,
including `~/workspace`), runtime-managed crons, and the Secure Vault
survive. The 5-minute watchdog cron (v1.2.1) only **bounds** the outage;
it cannot prevent it.

Observed evidence (2026-12-07 17:39 → 2026-12-08 11:12 Tehran):
**6 VM replacements in ~18 hours, 5 of them on the morning of 2026-12-08
alone.** Longest-lived VM observed that morning: ~69 minutes
(04:27→05:36 UTC); shortest: 27 minutes (07:15→07:42 UTC). No document
states what triggers a replacement, how often they are scheduled, or any
uptime SLA — the trigger and true frequency are undocumented and unknown.

Honest ceiling: any process hosted here should be assumed to die within
the hour, possibly within half an hour, at unpredictable times, with no
warning. Recovery is bounded (watchdog tick ≤ ~5 min + ~20 s restart),
uptime is not. **No fix inside this VM can guarantee zero downtime
through a VM replacement.** The always-on part must move off this VM.

Other failure modes found (secondary, already partly fixed):
- Preflight-fail restart loop from a half-finished live-tree edit
  (2026-12-07 20:29) — fixed by the dev-separation rule + `deploy.sh`.
- Bale polling silent stall (2026-12-07 20:26–20:28) — event proven,
  cause unproven; defences are the pool split (v1.1.5) + 180 s in-process
  watchdog + poll-health file + the 5-min external cron.
- `shipping_reminders` TypeError crash — fixed in v1.2.0.
- Token refresh: has succeeded every time; latent bug (refresh-token
  loss on rotation) fixed in v1.2.1.
- No DB lock, OOM, or token-refresh failure ever found.

## 2. Options

No static IP, domain, or TLS certificate is needed for any option: the
bot only makes outbound polling connections. Best region is Frankfurt /
EU-central (close to Telegram's EU datacenters; Digikala and Bale are
already reachable from a non-Iran VM). Prices checked 2026-12-08; verify
again before buying.

| Option | Cost / month | Setup effort | Reliability | Migration risk |
|---|---|---|---|---|
| **Hetzner CX22** (2 vCPU, 4 GB, 40 GB NVMe) | **~€4.50 incl. VAT** (list €3.79 ex-VAT; one late-2026 source says the lineup moved to CX23 at €5.99 — verify at hetzner.com/cloud) | Medium (~1–2 h): Ubuntu 24.04, venv, systemd unit, fonts | **SLA 99.9%/mo**; 90-day measured 99.96% | Low — near-identical to this VM |
| **Vultr Regular 1 GB** (1 vCPU, 1 GB, 25 GB) | **$5/mo** ($6 for NVMe) | Medium (~1–2 h), same routine | 100% host-node + network SLA (credits); measured 99.98% | Low |
| **DigitalOcean Basic 1 GB** | **$6/mo** | Medium (~1–2 h) | **SLA 99.99%/mo**; measured 99.97% | Low |
| **Linode / Akamai Nanode 1 GB** | **$5/mo** ($100 free credit 60 days for new accounts) | Medium (~1–2 h) | SLA 99.99%/mo; measured 99.95% | Low |
| **Fly.io** (shared-cpu-1x, 512 MB–1 GB) | **$3.69–$6.70/mo** + volume $0.15/GB/mo | Medium-high (~2–3 h): Dockerfile, fly.toml, volume, secrets | No SLA below Enterprise; machines auto-restart on host failure | Medium — PaaS rework, persistent volume mandatory |
| **Render** (Background Worker Starter) | **$7/mo** + persistent disk ~$1/mo | Medium-high (~2–3 h): Dockerfile/render.yaml, disk, env vars | No SLA below Enterprise | Medium — most rework; free tier unusable (sleeps after 15 min) |
| **Railway Hobby** | **$5/mo floor** (metered on top; ~$5–7/mo typical) | Low-medium (~1 h): GitHub + Nixpacks, volume | 99.9% availability target (not a contractual SLA) | Medium — metered billing, volume mandatory |
| **Home server — Raspberry Pi 5 (4 GB)** | **One-off ~$163**, then ~$1–3/mo electricity; reusing an existing always-on PC: $0 | Medium (~2–3 h) + UPS/power is the user's problem | No SLA; uptime = home power + internet + SD-card health | Medium — **Telegram is filtered by Iranian ISPs; polling api.telegram.org from a home Iranian connection may be blocked and need a proxy/VPN. Must test before committing.** |

Payment caveat (unverified, must be checked before committing): all
foreign providers bill by international card or PayPal; an Iranian bank
card will generally not work. If the user has no international payment
method, the home Pi/PC is the only option needing no foreign payment.

## 3. Architecture alternatives (do they fix it?)

- **Webhooks (Telegram and Bale):** Bale *does* support `setWebhook`
  (docs.bale.ai, ports 443/88 only); Telegram too. But a webhook still
  needs a stable public HTTPS endpoint somewhere. On this ephemeral VM
  it fixes nothing and adds failure modes (DNS/TLS/IP change on every
  replacement; updates dropped after 24 h while the endpoint is down).
  Polling is strictly more forgiving here. Only worth doing as part of a
  move to a stable host. Do NOT do webhooks without a hosting move.
- **Serverless (AWS Lambda / Cloudflare Workers + D1/KV):** removes the
  always-on process for update handling, but forces a rewrite (no
  long-polling, no in-process scheduler, no local SQLite file — the DB
  must move to DynamoDB/RDS/D1), 1–3 weeks of work, cold starts threaten
  the 500 ms response KPI, and Digikala/Bale reachability from those
  egresses is unverified. Most robust end-state, worst effort-to-benefit
  ratio for a single-admin bot. Not recommended as the fix.
- **Splitting the bot (two processes, one per platform; or a polling
  gateway + queue/workers):** fault isolation only. Both processes still
  die together on VM replacement. Hygiene improvement for later, not a
  fix. Do not do the gateway + queue at this scale.
- **Persistent host (cheap VPS or always-on PaaS):** the actual fix.
  VM replacement as a failure mode disappears; systemd `Restart=always`
  handles process crashes; the current architecture works unchanged.

## 4. Recommendation

**Move the bot to a small VPS in Frankfurt — Hetzner CX22 (~€4.50/mo
incl. VAT) first choice, Vultr Regular 1 GB ($5/mo) as the safer fallback
if Hetzner balks on signup/payment from the user's location.** Keep
polling + SQLite + scheduler + systemd exactly as they are; the watchdog
cron here becomes unnecessary (keep a cheap external uptime check
instead). Total cost ~€4.50–$5/month. Effort ~1 day (provision, test
reachability, copy, cut over).

If the user has no international payment method: the home Pi/PC is the
only no-payment option — but only after a Telegram reachability test
from the home connection.

Avoid for this bot: Render (no SLA, most rework) and Railway (metered
billing) unless the user specifically wants zero server maintenance;
Fly.io is the cheapest PaaS but has no SLA at this tier and a
contradictory free-tier picture.

## 5. Migration plan (VPS — recommended option)

Full plan saved at
`~/workspace/goals/sangstone-bot-rebuild/files/migration-plan-2026-12-08.md`.

1. Prep (1–3 h, zero downtime): provision the host; **connectivity test
   from the VPS to api.telegram.org, tapi.bale.ai, Digikala Open API,
   and Basalam — a hard gate before cutover** (geo reachability is the
   biggest unknown: this VM already cannot reach `seller.digikala.com`
   directly, and Telegram is filtered inside Iran); rsync code + fonts +
   unit + `releases/v1.2.1` (excl. `.venv`, `__pycache__`, `work/`,
   `data/`, `secrets/`); rebuild venv from `requirements.txt`; install
   secrets via encrypted transfer only (0600); Telegram/Bale tokens as a
   0600 `.env`/`EnvironmentFile` (Vault surrogates do not exist off-VM —
   tokens must be re-entered); adapt the unit (new paths, remove all
   Hatch proxy/CA/auth-socket lines, `USE_VAULT_TOKENS=0`, TZ
   Asia/Tehran); dry-run `smoke_test.py`.
2. Cutover: disable the watchdog crons here first (they would resurrect
   the old bot) → stop the old bot → confirm dead → SQLite `.backup` →
   transfer → integrity check + row counts → `systemctl enable --now` →
   verify preflight + "Polling started for telegram/bale" + poll-health
   freshness + full data pull + test commands on both platforms.
3. **Downtime: ~15–30 min** (worst case 1–2 h if the first start fails
   preflight). Rollback to this VM: ~10–20 min (5–10 min with the
   pre-migration backup); the watchdog cron + canonical unit stay here
   as the fallback.
4. What stays the same for the user: same `@sangstonebot`, same chats,
   same admin binding (in the copied DB), same commands, same Shamsi
   dates, same 5 scheduler jobs, same data (orders, questions,
   settlements, goals), same version 1.2.1. Only visible change is the
   short downtime window.
5. Day one on the new host: billing alert, nightly SQLite `.backup` +
   rsync, test one restore.

Top risks: double-polling / Telegram 409 Conflict (mitigated by strict
stop-old-first order + disabling the watchdog before cutover); token
exposure (encrypted transfer only, 0600/0700, never in chat/logs;
private-key loss = panel re-registration); DB corruption (stop first,
`.backup`, integrity check both ends); geo reachability (connectivity
test gate; fallback is another region or a proxy — the bot honours
`HTTP(S)_PROXY`); Digikala token refresh on a new host (preflight
validates; preserved private key allows re-exchange without panel
re-registration).

## 6. What CANNOT be fixed

- No hosting here can guarantee zero downtime through a VM replacement;
  the watchdog only bounds recovery to minutes.
- Even on a VPS, no host guarantees 100% uptime: a 99.9% SLA still
  allows ~43 min/month of downtime, 99.99% ~4 min/month — and SLAs pay
  credits, not uptime. What the move buys is *rare, short, predictable*
  outages instead of *hourly, unpredictable* ones, plus a host that does
  not evaporate.
- The trigger/frequency of this VM's replacements is undocumented and
  unknown; it cannot be scheduled around or negotiated from inside.

## 7. Decision needed from the user (before any action)

1. Approve the move off this VM and the ~€4.50–$5/month cost?
2. Provider: Hetzner (cheapest, verify price/lineup + signup) or Vultr
   ($5, safer fallback) — or another provider they already use?
3. Do they have a working international payment method (card/PayPal)
   for the provider? (If not: home Pi/PC is the only option.)
4. Approve a 15–30 min downtime window, ideally early morning Tehran?
5. Provide account access (SSH key / platform invite) via the secure
   flow, and re-enter the Telegram/Bale tokens into the new host's
   secret store (the agent cannot extract them from the Vault as
   plaintext).
6. Go-ahead for the connectivity test + dry-run deploy before any
   cutover is scheduled.
