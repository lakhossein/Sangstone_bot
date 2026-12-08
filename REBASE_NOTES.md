# Rebase notes — v1.2.3 login-code forwarding onto v1.2.2

Base: live v1.2.1 → v1.2.2 deployed (order images) while this patch was
being built. This copy was rebuilt from the live v1.2.2 tree on
2026-12-08 ~23:50 Tehran (rsync of the live root, excluding releases/,
data/, secrets/, .env, .venv/, __pycache__/, work/) and the v1.2.3
changes were re-applied on top. Live VERSION read 1.2.2 at rebase time.

## v1.2.2 changes kept (from live)
- `order_images.py` (new file), `cache.py`, `digikala_client.py`,
  `handlers/format.py`, `handlers/orders.py`, `handlers/refresh.py`
  (order-image pipeline + photo/text transitions).
- `db.py`: `image_url` column on orders + products_cache, `get_variant_image_url`.
- `preflight.py`: check 14 (order images).
- `smoke_test.py`: order-images section.
- `handlers/menu.py`: photo-aware `_say_text` / photo-message handling.
- `CHANGELOG.md`: v1.2.2 entry. `VERSION`: 1.2.2 → bumped to 1.2.3 here.

## v1.2.3 changes re-applied (no conflicts beyond the files below)
- `handlers/logincode.py`: full rewrite (forwarding flow) — copied wholesale.
- `db.py`: `login_code_requests` table (metadata only, NO code column)
  + `add/get_pending/get/claim/resolve/release_login_code_request` +
  `log_login_code_delivery` (appended after `notification_sent_once`).
- `bot.py`: `logincode.logincode_conversation()` registered before the
  generic `logincode:` callback handler.
- `handlers/menu.py`: one GUIDE_TEXT line (logincode forwarding note).
- `preflight.py`: logincode-forward check added as check **15** (v1.2.2's
  order-images check stays 14; both kept).
- `smoke_test.py`: logincode-forward section after the retry print.
- `VERSION`: 1.2.3. `CHANGELOG.md`: v1.2.3 entry. `README.md`: forwarding
  paragraph. `DEPLOY_REPORT.md`: v1.2.3 section.

## Verification (in this copy, before deploy)
- `smoke_test.py` (offline, temp DB) — must pass.
- `preflight.py` (live tokens via USE_VAULT_TOKENS=1, symlinked
  secrets/data) — must pass 15/15.
- Deploy only via `./deploy.sh 1.2.3 --from work/logincode-forward-122`
  from the live tree; it re-runs both gates itself.
