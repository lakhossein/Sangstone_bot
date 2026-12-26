# `pickle-javad` — NEXT.md

Last updated: 2026-12-26 (account registered; no batch run yet)

## Current Status
- Account registered on `main` by `pickle-hossein40` (approved by Hossein, requested via Javad `@mhmdjwdmswmy8`).
- Scope: کالاهای «نیاز به ویرایش» دیجی‌کالا (Digikala `needs_edit` items), only in batches non-overlapping with other accounts' active claims, per `PROTOCOL.md`.
- **Blocked / pending**: own Turso central token (to register and release claims in live `account_claims`) — to be received directly from Hossein. Until then, no claim is registered and no batch is started.
- Seller panel (`seller.digikala.com`, «سنگستوون») sign-in is email-OTP only and done by Javad himself.

## Standing Rules (read `PROTOCOL.md` in full before the first run)
- Always `git pull origin main` (or `pull --rebase`) before starting.
- Before any work: read other accounts' `accounts/*/NEXT.md`, `digikala/claims/` reports, and live Turso `account_claims` for open claims; pick only items with no overlap.
- Register each batch in live Turso `account_claims` (claim file archives under `digikala/claims/` are no longer created for new claims).
- Commit prefix: `[pickle-javad] <description>`. Write only in `accounts/pickle-javad/`, own claim/report files, and own patch/report paths.
- No direct writes to canonical/Turso data except claim rows in `account_claims`; data changes go through single-writer patches (`digikala/patches/<account>-<batch>.json`) to `muse-main`.
- Never commit tokens, keys, passwords, `.env`, or raw user data — this repo is public.
- No AI image tokens spent; photos are edited with local tools. Record Digikala expert feedback verbatim with reference link, and update this file after every run.

## Next
- Receive the Turso token from Hossein and verify `POST https://sangstone-canonical-sangestoon.aws-eu-central-1.turso.io/v2/pipeline` access (read `account_claims`).
- Run the first `needs_edit` batch (next free `batch_no`, non-overlapping scope): report at `digikala/claims/pickle-javad-batch<N>-neededit-<YYYY-MM-DD>.md`.
