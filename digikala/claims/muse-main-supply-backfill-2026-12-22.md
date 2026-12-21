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

Result 2026-12-22: bot v1.20.1 deployed (preflight 46/46, check 46
auto-supply). Backfill converted 10 processed items / 9 orders
(4 manual marks preserved under current keys, 6 system
«خودکار (تحویل‌شده)»); warehouse_received 40/40 already supplied.
Auto-mark runs every refresh; next light cycle auto-marked 1 new
transition. Final: processed 10 orders/11 items + warehouse 4/39,
all supplied, 0 unsupplied; marks bot=canonical=55, sync_health ok.
Cancelled/returned untouched. Release note sent to 3 manager chats.
