# اصلاح طبقه‌بندی وضعیت — ۲۰۲۶-۱۲-۲۶

تأیید فروشنده ۲۰۲۶-۱۲-۲۶ ساعت ۱۲:۳۱ تهران؛ ادعای مرکزی `account_claims` ردیف ۴۵۹
(`muse-main-classification-fix-2026-12-26`). گزارش ریشه:
`workspace/proactivity/classification-divergence-2026-12-26/report-fa.md`.

## تغییر

- `canonical_sync.push_panel_catalog`: قاعدهٔ حفظ وضعیت قبلی برای
  `moderation=in_review` برداشته شد. نگاشت مستقیم است:
  `waiting_for_confirm` ← در حال بررسی، `in_review` ← نیاز به ویرایش
  (همان نگاشت `catalog_sync` از ۲۰۲۶-۱۲-۱۸؛ شاهد دستهٔ ۳۹۱: هر ۱۲ ارسال
  `waiting_for_confirm`).
- برگرداندن یک‌باره در یک تراکنش `BEGIN IMMEDIATE` (بازشماری داخل تراکنش):
  **۷۱۶ ردیف** `in_review/in_review` ← `needs_edit`، با ۷۱۶ ردیف
  `dk_status_history` (source=`muse-main-classification-fix-2026-12-26`)،
  اکشن ۴۳۰ (`classification_corrected`، مقدار enum تازه ثبت شد) و پیوند هر ۷۱۶
  کالا در `action_products`. پشتیبان پیش از تغییر:
  `data/backups/canonical-before-classification-fix-2026-12-26.db` (محلی).
- بدون اسپم گزارش ۰۹:۰۰ ربات: برگرداندن مستقیم در canonical بود و هیچ
  `product_status_events` ساخته نشد (شمارش پیش و پس: ۳٬۹۴۹).

## شمارش (قابل‌مشاهده در پنل، `not_in_panel=0`)

| وضعیت | پیش | پس |
|---|---|---|
| approved | ۴۴۷ | ۴۴۷ |
| in_review | ۷۵۶ | **۴۰** (= فقط `waiting_for_confirm`) |
| needs_edit | ۱٬۵۵۰ | **۲٬۲۶۶** |
| needs_reedit | ۵۰ | ۵۰ |
| deleted / duplicate | ۱۲۹ / ۵۱ | ۱۲۹ / ۵۱ |

کراس‌تب پس از اصلاح: `in_review|waiting_for_confirm`=۴۰ و
`needs_edit|in_review`=۲٬۲۶۶؛ دیگر هیچ ردیف `in_review/in_review` نیست.
canonical و فیلتر پنل حالا یک عدد می‌گویند.

## راستی‌آزمایی

- integrity ok، FK خالی.
- مادی‌سازی ربات + `sync_health`: ok، همهٔ دامنه‌ها برابر
  (in_review ‏۴۰/۴۰، needs_edit ‏۲٬۲۶۶/۲٬۲۶۶، completed ‏۲٬۹۸۳،
  matches ‏۲٬۰۷۹، هش‌ها برابر).
- خروجی‌ها بازتولید شدند: `digikala/canonical.sql.gz` و `digikala/products.sql`
  (matches=2079، pair-set == canonical)؛ `check_data_freshness.py --full` OK.
- ربات v1.25.6 با کد تازه ری‌استارت و فعال شد (تک‌پردازش، پولینگ تلگرام/بله).
