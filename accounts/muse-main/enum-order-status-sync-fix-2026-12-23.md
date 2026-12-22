# اصلاح خطای همگام‌سازی enum وضعیت سفارش — ۲۰۲۶-۱۲-۲۳

## خطا
پس از بازیابی نگهبان ۰۰:۲۸ تهران: ربات فعال، تک‌پروسه، preflight ‏۵۰/۵۰،
هر دو پلتفرم در حال polling و تازه‌سازی کامل انجام شد، اما همگام‌سازی
دوطرفه canonical پی‌درپی شکست:
`sqlite3.IntegrityError: enum violation: dk_orders.status domain order_status`
و `sync_ok=False / SYNC DIVERGENCE`.

## علت ریشه‌ای
مهاجرت enum در ۲۰۲۶-۱۲-۲۲ دامنه `order_status` را فقط با مقادیر موجود
آن روز در `dk_orders` ‏(canceled/processed/returned/warehouse_received)
به‌علاوه سه مقدار اضافی (open/shipped/delivered) ثبت کرده بود. واژگان
وضعیت سفارش ربات (`cache.ORDER_STATUS_FA`) دوازده مقدار دارد و کلید
وضعیت API دیجی‌کالا خام عبور می‌کند؛ با رسیدن دو سفارش
`awaiting_shipment`، درج در `dk_orders` با تریگر enum رد شد و
همگام‌سازی دوطرفه ناتمام ماند.

## اصلاح (داده‌ای، بدون تغییر کد و بدون ری‌استارت ربات)
- پشتیبان: `data/backups/canonical-before-enum-order-status-2026-12-23.db`
- هشت مقدار در `enum_registry` دامنه `order_status` با برچسب فارسی ثبت شد:
  `awaiting_shipment` (در انتظار ارسال)، `awaited_drop_off` (در انتظار تحویل)،
  `delayed_drop_off` (تاخیر در تحویل)، `pending` (در انتظار)،
  `processing` (در حال پردازش)، `edited` (ویرایش‌شده)،
  `rejected` (ردشده)، `registered_locally` (ثبت محلی (دستی)).
- seed مهاجرت `digikala/enum_migration.py` (مقادیر + برچسب‌ها) و سند
  `digikala/ENUMS.md` به‌روز شد تا بازسازی بعدی مقادیر را نگه دارد.
  برچسب `qc_status/pending` هم با seed هم‌تراز شد (در انتظار).
- جاروب کل مجموعه: همه ستون‌های converted در canonical بدون مقدار
  ثبت‌نشده؛ مقادیر سمت ربات برای shipping/promotion/package/shipment/
  settlement هم داخل رجیستری بودند. `PRAGMA foreign_key_check` خالی.

## راستی‌آزمایی
- چرخه بعدی همگام‌سازی موفق شد: `dk_orders` حالا
  awaiting_shipment=2، canceled=14، processed=11، returned=1،
  warehouse_received=3 (مجموع ۳۱ = سفارش‌های ربات).
- `sync_health()` مستقیم: `ok=True`، بدون problem؛ همه شمارش‌ها و
  هش‌های محتوا برابر (matches 2052، catalog completed 2950،
  unmatched 898، basalam_catalog 6606، shipments 40/86).
- ربات active، تک PID ‏(MainPID=2721)، polling هر دو پلتفرم تازه
  (تلگرام ۰٫۸ ثانیه، بله ۵٫۸ ثانیه هنگام چک)، preflight ‏۵۰/۵۰.
- خروجی `digikala/canonical.sql` بازتولید شد؛
  `check_data_freshness.py --full` سالم (matches=2052).

ادعا: `digikala/claims/muse-main-enum-order-status-2026-12-23.md` (بسته شد).
