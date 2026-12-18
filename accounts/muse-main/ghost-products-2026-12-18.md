# 18 ghost approved products — verified not in the seller panel (2026-12-18)

## What they are

18 rows in `digikala_products` carry `panel_status='approved'` with
`basalam_pid IS NULL` (part of the 39 approved-unmatched), but they
are **not real Sangestoon products**. They are stale catalog rows
(old catalog-join era, leather bracelets, DKP range
22055559–22056093). No photo exists for them in the seller API,
and their public DKP now belongs to other sellers' products
(phone covers, socks, posters; some inactive), so a public photo
fetch or Digikala link would show the wrong product.

## DKPs (18)

DKP-22055559, DKP-22055566, DKP-22055568, DKP-22055573,
DKP-22055583, DKP-22055608, DKP-22055652, DKP-22055682,
DKP-22055718, DKP-22055743, DKP-22055768, DKP-22055796,
DKP-22055818, DKP-22055853, DKP-22056035, DKP-22056049,
DKP-22056069, DKP-22056093.

## Verification (live, read-only)

2026-12-18 22:22–22:31 Asia/Tehran, seller panel signed in as
Sangestoon (seller code 1948836):

- Code search in completed products returned **0** for every one
  of the 18 DKPs. Control DKP-22057282 was found fine, so search
  itself works.
- Edit pages for these DKPs redirect with **not_owner**.
- Variant search returned **0** for them.
- Publicly, the DKPs resolve to other sellers' products
  (reassigned codes), confirming they are not ours anymore.

## Consequences already applied

- Bot v1.6.2 (`ghost_products.json` seed): ghost detail shows no
  Digikala link (the v1.6.1 link pointed to the wrong product),
  no photo fetch attempt, no register-link button, and the note
  «این کالا در پنل فروشنده پیدا نشد؛ احتمالاً رکورد قدیمی است».
  Unmatched list rows are marked «در پنل نیست»; the Products home
  summary notes the 18 old records inside the approved count.
  Catalog counts/rows in the bot are unchanged — the bot does not
  delete shared catalog rows.
- Real approved-unmatched needing a Basalam link: **21**, not 39.

## Recommendation for the shared database

- Do **not** hand-edit `digikala/products.sql` rows. In the next
  panel-snapshot rebuild, mark these 18 with a deleted/not_owner
  status (or drop them if the snapshot no longer returns them),
  so approved-unmatched counts become truthful everywhere.
- Until then, every account should treat these 18 as examined,
  non-existent products: no matching, no variant, no photo work.
