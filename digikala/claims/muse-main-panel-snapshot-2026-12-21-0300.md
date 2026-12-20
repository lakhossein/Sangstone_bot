# Claim: panel snapshot 2026-12-21 03:00 (muse-main)
- Account: muse-main; scheduled 4x-daily snapshot (03:00 Tehran run).
- Scope: read-only seller Open API scan of Sangestoon (1948836) completed products; replace digikala/basalam_snapshot/panel_completed.json; rebuild digikala/products.sql; regen bot basalam map seed; canonical update (temp-first, no regression) + archive photos + export digikala/canonical.sql; update digikala/README.md and accounts/muse-main/NEXT.md.
- Status: done 2026-12-21 03:00 run: snapshot 2788 complete, products.sql rebuilt (matches 1907), bot seed 1940, canonical temp build blocked by API 429 on /variants (live canonical kept, exported+round-trip verified).
