# ادعای اصلاح enum وضعیت سفارش — muse-main، ۲۰۲۶-۱۲-۲۳ ۰۰:۳۳ تهران

خطای همگام‌سازی ربات↔canonical پس از بازیابی نگهبان ۰۰:۲۸ تهران:
`sqlite3.IntegrityError: enum violation: dk_orders.status domain order_status`
و `sync_ok=False / SYNC DIVERGENCE`. علت: مقدار `awaiting_shipment`
(۲ سفارش زنده در ربات) و بقیه واژگان وضعیت سفارش ربات در
`enum_registry` دامنه `order_status` ثبت نشده‌اند؛ مهاجرت enum
(۲۰۲۶-۱۲-۲۲) فقط مقادیر موجود آن روز + سه مقدار اضافی را ثبت کرده بود.

دامنه کار: ثبت همه مقادیر مشروع واژگان وضعیت سفارش ربات در
`enum_registry` canonical، به‌روزرسانی seed در `digikala/enum_migration.py`
و سند `digikala/ENUMS.md`، جاروب بقیه ستون‌های converted تغذیه‌شده از
همگام‌سازی ربات، راستی‌آزمایی sync_health محتوایی و کلیدهای خارجی،
بازتولید خروجی‌های ریپو و پوش. بدون تغییر کد ربات و بدون ری‌استارت
(اصلاح داده‌ای است؛ چرخه تازه‌سازی بعدی باید همگام شود).

وضعیت: در حال انجام

## نتیجه
هشت مقدار واژگان وضعیت سفارش ربات در `enum_registry` ثبت شد
(`awaiting_shipment` و هفت مقدار دیگر)، seed مهاجرت و `ENUMS.md`
به‌روز، جاروب همه ستون‌های converted بدون نقض، FK خالی.
همگام‌سازی بعدی موفق: `dk_orders` مجموع ۳۱ با awaiting_shipment=2،
`sync_health ok=True` با هش‌های محتوای برابر، ربات active تک‌پروسه،
polling هر دو پلتفرم تازه، preflight ‏۵۰/۵۰، خروجی canonical بازتولید
و freshness کامل سالم.
گزارش: accounts/muse-main/enum-order-status-sync-fix-2026-12-23.md
وضعیت: بسته شد
