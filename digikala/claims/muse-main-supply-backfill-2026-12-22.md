# Claim — supply-mark backfill for processed/warehouse-delivered orders

Account: muse-main. Started 2026-12-22 ~02:03 Tehran.
Seller order: «یه دور کالاهای پردازش شده و تحویل انبار داده شده رو به تأمین شده تبدیل کن.»

Scope: mark every order item of processed (پردازش‌شده) and
warehouse_received (تحویل انبار شده) orders as تأمین‌شده in bot +
canonical, preserve existing manual marks' actor/date, auto-mark on
future refresh when an order reaches those statuses. Cancelled /
returned excluded.

Pre-check (2026-12-22): processed 9 orders / 10 bot items, 0 supplied
under current item keys (4 manual marks exist under old i: keys);
warehouse_received 5 orders / 40 items, 40 supplied.
