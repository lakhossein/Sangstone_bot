# اصلاح خطای همگام‌سازی enum وضعیت محموله — ۲۰۲۶-۱۲-۲۴

## خطا
ژورنال ۱۳:۲۱ تهران: `shipments sync failed: enum violation:
dk_shipments.status_key domain shipment_status`. بستهٔ تازهٔ انبار
36909371 با وضعیت `new` (اماده ارسال/تحویل، ساخته‌شده ۱۱:۰۶ تهران)
رسیده بود، اما دامنهٔ `shipment_status` آن را نداشت؛ همان الگوی
خطای `order_status` در ۲۰۲۶-۱۲-۲۳.

## علت ریشه‌ای
مهاجرت enum دامنه را فقط با مقادیر موجود آن روز + in_transit/delivered
ثبت کرده بود. واژگان کامل در `shipments.SHIPMENT_STATUS_FILTERS` است:
بستهٔ انبار new/received/partially_received/rejected/error/deleted و
مرسولهٔ مشتری processed/canceled/returned، به‌علاوهٔ awaiting_shipment.

## اصلاح (داده‌ای، بدون تغییر کد و بدون ری‌استارت ربات)
- پشتیبان: `data/backups/canonical-before-enum-shipment-status-2026-12-24.db`
- `shipment_status`: ‏new (آماده ارسال/تحویل)، partially_received
  (دریافت ناقص)، rejected (دریافت نشده)، error (خطا)،
  awaiting_shipment (در انتظار ارسال).
- همان مکانیسم نهفته در مسیر محموله هم جارو شد: `package_status`
  ‏(partially_received/rejected/error)، `allocation_method`
  ‏(fifo_partial/unallocated)، `allocation_confidence` ‏(unknown) و
  واژگان کامل مانیتورینگ (`eventlog.SUBSYSTEMS`/`TAXONOMY`:
  زیرسامانه‌های variant/ticket/deploy/backup و ۲۷ نوع رویداد از جمله
  shipment_status/shipment_received).
- seed مهاجرت `digikala/enum_migration.py` و `digikala/ENUMS.md`
  به‌روز شد.

## راستی‌آزمایی
- جاروب همهٔ ستون‌های converted: هیچ مقدار ثبت‌نشده‌ای نیست؛
  integrity سالم، نقض FK صفر.
- چرخهٔ سبک بعدی (۱۳:۲۶ تهران) موفق: shipments=45،
  shipment_items=109، بدون enum violation؛ ردیف 36909371 با
  status_key=new در canonical نشست.
- `sync_health()` ‏ok=True، بدون problem، هش‌های محتوا برابر
  (matches 2066، shipments 45/109). ربات active، تک PID، بدون ری‌استارت.
- `digikala/canonical.sql` بازتولید شد؛
  `check_data_freshness.py --full` سالم (matches=2066).

ادعا: `digikala/claims/muse-main-enum-shipment-status-2026-12-24.md` (بسته شد).
