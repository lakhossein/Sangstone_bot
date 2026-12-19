# Claim: purchase_price_rial column (muse-main, 2026-12-19)

Ekhtesasi approved 2026-12-19: «ستون قیمت خرید را به دیتابیس ریپازیتوری هم اضافه کن»
(the bot DB already got the column in bot v1.9.4).

Definition: purchase price = 70% of Basalam UNDISCOUNTED price, in Rial,
rounded to nearest 100: round(undiscounted_toman × 7 / 100) × 100
(undiscounted Toman ×10 = Rial, ×0.7 → ×7). Undiscounted base is
original_price_toman when discounted, else price_toman (snapshot stores
original_price_toman only when primary_price > price).

Scope claimed before editing shared files:
- digikala/pull_basalam_catalog.py — schema (basalam_products +
  digikala_products), PRODUCT_COLS / DIGIKALA_PRODUCT_COLS, row value for
  basalam_products, data-dictionary rows.
- digikala/build_products_sql.py — fill digikala_products.purchase_price_rial
  from the matched Basalam product after matching overlays.
- digikala/products.sql — regenerated.
- digikala/README.md schema note + accounts/muse-main/NEXT.md.

No mapping, row-count, or price changes; NULL where unmapped/no price.
Baseline at claim: basalam_products 6518, digikala_products 2573,
mapped 1974.
