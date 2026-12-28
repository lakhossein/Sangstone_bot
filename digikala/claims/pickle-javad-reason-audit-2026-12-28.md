# بازبینی دلایل رد `pickle-javad` — ۲۸ دسامبر ۲۰۲۶

- **اکانت**: `pickle-javad`
- **دستور**: بازبینی دلایل رد ثبت‌شدهٔ دسته‌های `pickle-javad` با طبقه‌بندی ۶۳ مقداری `REASON_TAXONOMY` (`digikala/registration_log.py`، کامیت `4b5d6ca`) و آماده‌سازی نقشهٔ JSON برای `muse-main`، هم‌راستا با الگوی `digikala/claims/pickle-hossein40-reason-audit-2026-12-28.{md,json}` (کامیت `5f1c1ea`).
- **محدودیت‌ها**: **صفر نوشتن روی Turso**، صفر تغییر در پنل دیجی‌کالا، بدون مرورگر. کل کار روی گزارش‌های دسته و داده‌های محلی از قبل ثبت‌شده انجام شد.
- **دامنه**: ۱۰ گزارش دستهٔ ۲۶ دسامبر (`batch395` تا `batch425`، ۸۰ کالا) + گزارش `batch427` (۸ کالا) + گزارش `batch440` (۸ کالای ۲۸ دسامبر) + گزارش `batch441` (۸ کالای ۲۸ دسامبر، افزودهٔ ۲۱:۳۰ تهران) = **۱۰۴ کالا**.
- **خروجی‌ها**:
  - این گزارش.
  - ۱۳ فایل گزارش دسته در `digikala/claims/pickle-javad-batch<N>-neededit-<date>.md` که هر کدام بخش `REASONS-REVIEW-4b5d6ca` (جدول یک‌ردیف‌به‌دلیل با کد ۶۳گانه و متن دلیل) دارند.
  - نقشهٔ ماشین‌خوان: `digikala/claims/pickle-javad-reason-audit-2026-12-28.json` — **۳۲۵ ردیف دلیل** (۱۰۴ DKP) با متن دلیل، کد ۶۳گانهٔ پیشنهادی و کد `catalog_issues` (فقط از ۲۵ کد مجاز FK).
- **نتیجهٔ عددی**: ۳۲۱ ردیف دلیل (۲۸۱ ردیف با کد مشخص ۶۳گانه + ۴۰ ردیف `unknown` خوانده‌نشده؛ **۰ ردیف `other`**). هیچ کد ۶۳گانه‌ای وارد جدول/فایل SQL مربوط به `catalog_issues` نشد (محدودیت FK جدول `catalog_issues` — فقط ۲۵ کد بزرگ `catalog_issue_codes` — رعایت شد).

---

## ۱) دو واژگان جدا: `catalog_issues` در برابر `registration_reason`

- جدول `catalog_issues` (`digikala/catalog-issues-schema.sql`) کلید خارجی به `catalog_issue_codes` دارد و فقط **۲۵ کد بزرگ** می‌پذیرد (`PHOTO_BACKGROUND`, `PHOTO_MASK`, `PHOTO_LAYOUT`, `PHOTO_CROP`, `OTHER_REVIEW`, `TITLE_FORMAT`, `CATEGORY_MISMATCH`, `ATTRIBUTE_DIMENSIONS`, `ATTRIBUTE_OTHER`, …). اگر کدهای ۶۳ مقداری `registration_reason` (مثل `photo_quality` یا `authenticity_non_original`) در SQL مربوط به `catalog_issues` بیاید، `digikala/build_catalog_issues.py` با خطای FK متوقف می‌شود.
- ۶۳ مقدار تازه در `registration_reason` / `rejection_reason_code` / `rejection_category` (`dk_registration_event_reasons.reason_enum`، `dk_products.rejection_reason_enum`) است که تک‌نویسنده‌اش `muse-main` است.
- بنابراین در این بازبینی:
  - کد ۶۳گانهٔ هر ردیف فقط در ستون «کد ۶۳گانه» گزارش‌های `digikala/claims/pickle-javad-batch*.md` و در فیلد `suggested_reason_enum` فایل JSON آمده است.
  - فیلد `catalog_code` فایل JSON فقط از ۲۵ کد بزرگ `catalog_issue_codes` انتخاب شده است (نگاشت زیر) و هیچ فایل SQL تازه‌ای برای `pickle-javad` اضافه نشد.

## ۲) ساختار فایل JSON (`pickle-javad-reason-audit-2026-12-28.json`)

هم‌شکل با `pickle-hossein40-reason-audit-2026-12-28.json`: آرایه‌ای از ۳۰۲ شیء با کلیدهای
`issue_id`, `dkp`, `batch_no`, `observed_on`, `observed_at`, `field`, `catalog_code`, `verbatim_reason_text`, `suggested_reason_enum`, `classification_source`, `evidence_ref`, `source_event_id`.

- `batch_no` = شمارهٔ ادعای `account_claims` (نه نام پوشهٔ محلی): پوشه‌های `batch409→413`، `batch414→416`، `batch417→421`، `batch421→423`؛ بقیه هم‌نام‌اند.
- `observed_on`: `2026-12-26` برای دسته‌های ۳۹۵–۴۲۷ و `2026-12-28` برای دستهٔ ۴۴۰؛ `observed_at` فقط وقتی زمان دقیق مستند بود ثبت می‌شد و اینجا برای هیچ ردیفی زمان دقیقِ مستندِ هر دلیل جداگانه وجود نداشت، پس `null` است.
- `evidence_ref`: مسیر گزارش همان دسته در `digikala/claims/` (`pickle-javad-batch<N>-neededit-<date>.md`).
- `source_event_id`: `pickle-javad-b{batch_no}-{digits}` برای هر DKP؛ اگر بیش از یک کد `catalog_code` مشترک بین چند دلیل یک DKP بود یا برگشت سریع روی عکس جدید همان کد را تکرار کرده بود، پسوند `-{reason_enum}` و در صورت تکرار `-r<N>` می‌گیرد تا `issue_id` و `(source_event_id, catalog_code)` یکتا بمانند.
- `suggested_reason_enum`: آرایه‌ای از کدهای ۶۳ مقداری `REASON_TAXONOMY`؛ برای ۴۰ ردیف خوانده‌نشده `["unknown"]`.
- `classification_source`: منشأ هر ردیف به‌صراحت آمده — متن عین پنل (`exact panel quote`: ۱۵۹ ردیف + ۱۴ ردیف جدول batch440)، متن نقل‌شده در گزارش (`panel quote recorded in batch report`: ۵۸)، خلاصهٔ گزارش (`condensed report summary phrase`: ۱۹)، کد عددی یادداشت ادعا (`claim-note numeric panel code …`: ۱۲)، و `kept unknown` برای ۴۰ ردیف خوانده‌نشده.
- `verbatim_reason_text`: متن ثبت‌شدهٔ همان ردیف در بازبینی (`reasons.json` / جدول batch440)؛ برای ردیف‌های `unknown` جملهٔ صریح «خوانده نشده است» (بدون حدس‌زدن متن کارشناس).

### نگاشت `catalog_code` (فقط از ۲۵ کد FK)

| کد ۶۳گانه (`suggested_reason_enum`) | `catalog_code` | تعداد ردیف |
|---|---|---:|
| `photo_background` | `PHOTO_BACKGROUND` | ۳۸ |
| `photo_lighting_color` | `PHOTO_COLOR` | ۳۴ |
| `photo_occupancy` | `PHOTO_LAYOUT` | ۳۲ |
| `photo_quality` | `OTHER_REVIEW` (کد اختصاصی در رجیستری قدیمی نیست) | ۲۷ |
| `photo_crop_frame` | `PHOTO_CROP` | ۲۱ |
| `photo_halo_edge` | `PHOTO_MASK` | ۲۰ |
| `title_format` | `TITLE_FORMAT` | ۱۶ |
| `category` | `CATEGORY_MISMATCH` | ۱۶ |
| `photo_shadow` | `PHOTO_SHADOW` | ۱۶ |
| `photo_unit_count` | `PHOTO_COUNT` | ۹ |
| `photo_reference_link` | `OTHER_REVIEW` | ۶ |
| `product_dimensions` | `ATTRIBUTE_DIMENSIONS` | ۵ |
| `brand_origin_country` | `ATTRIBUTE_ORIGIN` | ۵ |
| `authenticity_non_original` | `ATTRIBUTE_OTHER` | ۳ |
| `description` | `DESCRIPTION_CONTENT` | ۳ |
| `photo_album_mismatch` | `PHOTO_ALBUM` | ۲ |
| `brand` (عنوان) | `TITLE_FORMAT` | ۱ |
| `brand` (تصویر آلبوم) | `PHOTO_ALBUM` | ۱ |
| `photo_wrong_product` | `OTHER_REVIEW` | ۲ |
| `photo_extra_object` | `PHOTO_LAYOUT` | ۱ |
| `moderation_policy` | `OTHER_REVIEW` | ۱ |
| `model_code` | `TITLE_FORMAT` | ۱ |
| `photo_reflection_glare` | `OTHER_REVIEW` | ۱ |
| `description_mismatch` | `DESCRIPTION_CONTENT` | ۱ |
| `unknown` (خوانده‌نشده) | `OTHER_REVIEW` | ۴۰ |
| **جمع** | | **۳۰۲** |

جمع `catalog_code`ها: `OTHER_REVIEW` ۷۷، `PHOTO_BACKGROUND` ۳۸، `PHOTO_COLOR` ۳۴، `PHOTO_LAYOUT` ۳۳، `PHOTO_CROP` ۲۱، `PHOTO_MASK` ۲۰، `TITLE_FORMAT` ۱۸، `CATEGORY_MISMATCH` ۱۶، `PHOTO_SHADOW` ۱۶، `PHOTO_COUNT` ۹، `ATTRIBUTE_DIMENSIONS` ۵، `ATTRIBUTE_ORIGIN` ۵، `DESCRIPTION_CONTENT` ۴، `PHOTO_ALBUM` ۳، `ATTRIBUTE_OTHER` ۳ — همه در محدودهٔ ۲۵ کد مجاز.

### نگاشت `field`

- گام `step_image` (یا هر دلیل عکسی) → `main_photo`؛ اگر عکسِ ایراد `album` بوده → `album_photo`.
- `step_title` → `title` (به‌جز `description`/`description_mismatch` → `description` و `model_code` → `title_model`).
- `step_category` و `bas_info` دسته/ماهیت → `category`؛ `authenticity_non_original` → `authenticity`.
- `step_attribute` → `dimensions` (ابعاد) یا `attributes` (سایر صفت‌ها مانند کشور مبدأ برند).
- ردیف‌های خوانده‌نشده → `unknown`.

## ۳) پوشش و شمارش دسته‌ها

| پوشهٔ محلی | ردیف ادعا | batch_no | کالا | ارسالی | HOLD | approved | needs_edit | deleted | ردیف دلیل | unknown |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| batch395 | 463 | 395 | 8 | 7 | 1 | 2 | 5 | 1 | 32 | 5 |
| batch399 | 467 | 399 | 8 | 5 | 3 | 1 | 7 | 0 | 28 | 4 |
| batch402 | 470 | 402 | 8 | 4 | 4 | 0 | 8 | 0 | 39 | 2 |
| batch404 | 472 | 404 | 8 | 2 | 6 | 0 | 8 | 0 | 34 | 1 |
| batch408 | 476 | 408 | 8 | 3 | 5 | 0 | 8 | 0 | 25 | 2 |
| batch409 | 481 | 413 | 8 | 6 | 2 | 2 | 6 | 0 | 28 | 4 |
| batch414 | 485 | 416 | 8 | 8 | 0 | 0 | 8 | 0 | 27 | 8 |
| batch417 | 490 | 421 | 8 | 5 | 3 | 0 | 8 | 0 | 21 | 5 |
| batch421 | 492 | 423 | 8 | 3 | 5 | 0 | 8 | 0 | 17 | 3 |
| batch425 | 495 | 425 | 8 | 6 | 2 | 0 | 8 | 0 | 25 | 6 |
| batch427 | 497 | 427 | 8 | 0 | 0 | 0 | 8 | 0 | 12 | 0 |
| batch440 | 511 | 440 | 8 | 8 | 0 | — | — (در حال بررسی) | 0 | 14 | 0 |
| **جمع** | | | **96** | **57** | **31** | **5** | **82** | **1** | **302** | **40** |

- وضعیت ۸۸ کالای دسته‌های ۳۹۵–۴۲۷ از پیمایش صبحگاهی ۲۸ دسامبر ۲۰۲۶: `approved`=۵ (`DKP-23168460`، `DKP-23270991`، `DKP-23275018`، `DKP-23259301`، `DKP-23275151`)، `deleted`=۱ (`DKP-23519843`)، بقیه `needs_edit` (شامل ۳۱ HOLD و ۸ کالای ارسال‌نشدهٔ batch427).
- ۸ کالای `batch440` در ۱۳:۲۶ تهران ۲۸ دسامبر در وضعیت «در حال بررسی» (`waiting_for_confirm`) بودند و نتیجهٔ بررسی عادی‌شان هنوز نیامده است؛ ۱۴ ردیف دلیل اولیه‌شان (همه `step_image` و خوانده‌شده) در JSON آمده است.

## ۴) توزیع کدهای ۶۳گانه (کل ۳۰۲ ردیف)

| کد `reason_enum` | گروه | تعداد |
|---|---|---:|
| `unknown` | unknown | 40 |
| `photo_background` | photo | 38 |
| `photo_lighting_color` | photo | 34 |
| `photo_occupancy` | photo | 32 |
| `photo_quality` | photo | 27 |
| `photo_crop_frame` | photo | 21 |
| `photo_halo_edge` | photo | 20 |
| `category` | non_photo | 16 |
| `title_format` | non_photo | 16 |
| `photo_shadow` | photo | 16 |
| `photo_unit_count` | photo | 9 |
| `photo_reference_link` | photo | 6 |
| `product_dimensions` | non_photo | 5 |
| `brand_origin_country` | non_photo | 5 |
| `authenticity_non_original` | non_photo | 3 |
| `description` | non_photo | 3 |
| `photo_album_mismatch` | photo | 2 |
| `brand` | non_photo | 2 |
| `photo_wrong_product` | photo | 2 |
| `photo_extra_object` | photo | 1 |
| `moderation_policy` | moderation | 1 |
| `model_code` | non_photo | 1 |
| `photo_reflection_glare` | photo | 1 |
| `description_mismatch` | non_photo | 1 |

**جمع گروه‌ها:** photo=۲۰۹، non_photo=۵۲، moderation=۱، unknown=۴۰ — جمع ۳۰۲.

## ۵) موارد `unknown` (دلیل خوانده‌نشده) — بدون حدس

۴۰ ردیف `unknown` همه مربوط به رویدادهای **پس از ارسال** هستند که متن دلیلشان هرگز خوانده نشد؛ هیچ‌کدام «رد اولیهٔ» کالاها نیست (رد اولیهٔ همهٔ ۹۶ کالا خوانده شده بود):

| نوع | تعداد | کالاها |
|---|---:|---|
| برگشت بعد از ارسال (بررسی عادی) — `needs_edit` | 39 | DKP-23256742، DKP-23274209، DKP-23275816، DKP-23556095 (batch395)؛ DKP-23262079، DKP-23273308، DKP-23275540، DKP-23274676 (batch399)؛ DKP-23256977، DKP-23568412 (batch402)؛ DKP-23556162 (batch404)؛ DKP-23252753، DKP-23276288 (batch408)؛ DKP-23257100، DKP-23251786، DKP-23251460، DKP-23273705 (batch413)؛ DKP-23253433، DKP-23260862، DKP-23271226، DKP-23272221، DKP-23273272، DKP-23272307، DKP-23254507، DKP-23271408 (batch416)؛ DKP-23258545، DKP-23256296، DKP-23259081، DKP-23256543، DKP-23270726 (batch421)؛ DKP-23170126، DKP-23178867، DKP-23170098 (batch423)؛ DKP-23187181، DKP-23556353، DKP-23259284، DKP-23176624، DKP-23277462، DKP-23254588 (batch425) |
| حذف ممیزی (`panel_status=deleted`، `moderation_status=removed`) | 1 | DKP-23519843 (batch395) |

- `other` در هیچ ردیفی به کار نرفت (۰ ردیف): هر متنی که خوانده شده بود به یکی از کدهای اختصاصی خانواده‌اش نگاشت شد.
- چهار کالای برگشتی دلیل برگشتشان از قبل خوانده شده بود و با همان دلیل در جدول آمده‌اند (بدون ردیف `unknown`): `DKP-23170229`، `DKP-23251852`، `DKP-23556624`، `DKP-23568426`.
- **ناسازگاری ثبت‌شده در گزارش اصلی:** در `DKP-23170054` (ادعای ۴۲۳) کد عددی ۴ با «تغییر رنگ نور» توصیف شده در حالی که پیام استاندارد کد ۴ در سایر دسته‌ها «بریده‌شدن از کادر» است؛ کد عددی ۴ حفظ و ناسازگاری در گزارش علامت‌گذاری شد (بدون حدس).

## ۶) batch440 (ردیف ۵۱۱) — ۱۴ ردیف دلیل

۸ کالای `batch440` در ۲۸ دسامبر ۲۰۲۶ همه فقط `step_image` داشتند؛ ۱۴ ردیف دلیل از جدول بخش `REASONS-REVIEW-4b5d6ca` گزارش `digikala/claims/pickle-javad-batch440-neededit-2026-12-28.md` عیناً به JSON اضافه شد:
`photo_lighting_color`×۶ (کد پنل 3)، `photo_crop_frame`×۳ (کد 4)، `photo_quality`×۲ (کد 73)، `photo_background`×۱ (کد 5)، `photo_occupancy`×۱ (کد 101)، `photo_halo_edge`×۱ (کد 136) — همه خوانده‌شده، ۰ `unknown`، ۰ `other`.
- DKPهای دسته: `23563308`، `23565893`، `23563288`، `23563017`، `23567158`، `23623066`، `23485933`، `23561439`.
- یادداشت‌های کلی کارشناس (لینک نمونهٔ عکس اصلی): `23567158` → `dkp-22628857`، `23485933` → `dkp-22704718`.

## ۷) شکاف الگوهای `classify_reasons()` در `4b5d6ca` (برای `muse-main`)

کد ۶۳گانهٔ هر ردیف بر اساس معنای پیام کارشناس تعیین شد (`digikala/registration_log.py` تغییر نکرد). اگر همین متن‌های واقعی پنل با `classify_reasons()` کامیت `4b5d6ca` پردازش شوند، الگوهای فعلی این‌ها را نمی‌گیرند (خروجی فعلی طبقه‌بند در پرانتز):

- `category` ← «در بخش نام‌گذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است…» (فعلی: other)
- `category` ← «گروه کالایی انتخاب‌شده برای این محصول اشتباه است. لطفاً گروه مناسب را انتخاب نمایید.» (فعلی: unknown)
- `photo_wrong_product` ← «عکس موجود با محصول ذکر شده در عنوان مغایرت دارد» (فعلی: title)
- `photo_album_mismatch` ← «فروش کالا با طرح‌های مختلف مجاز نیست…» (فعلی: unknown)
- `moderation_policy` ← «مغایر با شئونات اسلامی … حذف شود» (فعلی: unknown)
- `brand` ← «برند درج‌شده روی کالا یا بسته‌بندی، باید در عنوان فارسی نیز ذکر گردد» / «باتوجه به اینکه در عنوان کالا برند نوشته شده, تصویری از برند در آلبوم بارگذاری شود» (فعلی: other / unknown)
- `description_mismatch` ← «در بخش شرح نوشته‌شده با محصول درج شده مطابقت ندارد. لطفاً بازنویسی و اصلاح شود» (فعلی: other)
- `description` ← «شرح کالا باید به شکل جمله‌های کامل و با فعل مناسب نوشته شود…» (فعلی: other)
- `model_code` ← «از رنگ، ماهیت، برند، سایز یا حجم کالا به‌عنوان مدل نمی‌توان استفاده کرد» (فعلی: unknown)
- `photo_reference_link` ← «لینک برای عکس اصلی است: …» (الگو فقط «لینک عکس اصلی» را دارد) (فعلی: unknown)
- `title_format` ← «عنوان مناسب: …» (الگو فقط «عنوان پیشنهادی» دارد) (فعلی: unknown)
- `product_dimensions` ← attr «ابعاد»: «مقدار واردشده صحیح نیست. لطفاً با توجه به واحد پیش‌فرض…» (بدون نام «ابعاد کالا») (فعلی: attributes_specs/dimensions_weight)

## ۸) اعتبارسنجی

- `pickle-javad-reason-audit-2026-12-28.json`: ۳۰۲ ردیف، ۹۶ DKP یکتا، ۳۰۲ `issue_id` یکتا و ۳۰۲ زوج `(source_event_id, catalog_code)` یکتا؛ همهٔ `catalog_code`ها عضو ۲۵ کد `catalog_issue_codes`؛ همهٔ `suggested_reason_enum`ها عضو ۶۳ مقدار `REASON_TAXONOMY`ِ `digikala/registration_log.py@4b5d6ca`؛ `observed_on` همه با قالب `YYYY-MM-DD`.
- شمارش ردیف‌ها با جمع ردیف‌های جدول‌های `REASONS-REVIEW-4b5d6ca` در ۱۲ گزارش دسته برابر است (۲۸۸ + ۱۴ = ۳۰۲).
- هیچ فایلی بیرون از `accounts/pickle-javad/` و `digikala/claims/pickle-javad-*` تغییر نکرد؛ Turso و پنل دست‌نخورده؛ توکن/کلید/داده خصوصی در فایل‌ها نیست.


---

## ۹) افزودهٔ دستهٔ ۴۴۱ — ۲۸ دسامبر ۲۰۲۶ (۲۱:۳۰ تهران)

- **۲۳ ردیف تازه** برای ۸ کالای دستهٔ ۴۴۱ (`batch_no=441`, ردیف ادعا `account_claims.id=513`): **۱۶ ردیف رد اولیه** (پیش از ویرایش، خوانده‌شده از `GET /api/v2/product-edit/<dkp>` در ۲۰:۵۳–۲۰:۵۹ تهران) + **۷ ردیف برگشت سریع** (fast-bounce) روی عکس اصلی تازه پس از ارسال (۳ کد 5؛ `DKP-23277934` کدهای 4,73؛ `DKP-23577939` کدهای 5,73).
- کدهای ۶۳گانه (۲۳ ردیف): `photo_background`×۸ (۴ اولیه + ۴ برگشت سریع)، `photo_quality`×۶ (۴ اولیه + ۲ برگشت سریع)، `photo_crop_frame`×۳ (۲ اولیه + ۱ برگشت سریع)، `photo_halo_edge`×۲، `photo_occupancy`×۲، `photo_lighting_color`×۱، `photo_shadow`×۱؛ ۰ ردیف `unknown`، ۰ ردیف `other`.
- هر ۱۶ ردیف اولیه فقط `step_image` بودند (`step_title`, `step_category`, `step_basic_info`, `step_attribute` همه false). دو یادداشت کلی کارشناس (لینک نمونهٔ عکس اصلی) ثبت شد: `DKP-23567397` → `https://www.digikala.com/product/dkp-22628857` و `DKP-23277934` → `https://www.digikala.com/product/dkp-22704718`؛ یادداشت متنی `DKP-23563238`: «ادیت عکس اصلی کالا را به شکل بهتری انجام دهید کالا در برخی قسمت ها محو شده است ».
- نتیجهٔ برگشت سریع (بررسی ۲۱:۱۶–۲۱:۲۹ تهران): ۵ کالا برگشت سریع خوردند — `DKP-23569343` [5]، `DKP-23569841` [5]، `DKP-23569862` [5]، `DKP-23277934` [4,73]، `DKP-23577939` [5,73]؛ ۳ کالا (`DKP-23559622`, `DKP-23567397`, `DKP-23563238`) در وضعیت «در حال بررسی» (`waiting_for_confirm`) ماندند.
- JSON کل: **۳۲۵ ردیف** (۳۰۲ قبلی + ۲۳ تازه)؛ همهٔ `catalog_code`ها عضو ۲۵ کد `catalog_issue_codes` و همهٔ `suggested_reason_enum`ها عضو ۶۳ مقدار `REASON_TAXONOMY`؛ بدون فایل `issues-*.sql` تازه.

---

## ۱۰) افزودهٔ دستهٔ ۴۴۳ — ۲۸ دسامبر ۲۰۲۶ (۲۳:۱۵ تهران)

- **۲۱ ردیف تازه** برای ۸ کالای دستهٔ ۴۴۳ (`batch_no=443`, ردیف ادعا `account_claims.id=516`): **۱۷ ردیف رد اولیه** (پیش از ویرایش، خوانده‌شده از `GET /api/v2/product-edit/<dkp>`) + **۴ ردیف برگشت سریع** (fast-bounce) روی عکس اصلی تازهٔ `DKP-23184403` (کدهای 4، 5، 101، 73؛ نمونهٔ `dkp-23673809`).
- کدهای ۶۳گانه (۲۱ ردیف): `photo_occupancy`×۸ (۷ اولیه + ۱ برگشت سریع)، `photo_halo_edge`×۵، `photo_reflection_glare`×۲، `photo_background`×۳ (۲ اولیه + ۱ برگشت سریع)، `photo_crop_frame`×۱، `photo_quality`×۱، `title_format`×۱؛ ۰ ردیف `unknown`، ۰ ردیف `other`.
- هفت کالا فقط `step_image` داشتند؛ `DKP-23277119` علاوه بر `step_image` (کدهای 5 و 101) مرحلهٔ `step_title` هم داشت (کد 8، `title_format`، نمونهٔ `dkp-14380580`) که عنوانش اصلاح شد: «آویز گردنبند زنانه مدل گوی آبسیدین پریت طلایی».
- نمونه‌های لینک کارشناس (چیدمان عکس اصلی): `DKP-23277061`, `DKP-23275481`, `DKP-23560198`, `DKP-23258789`, `DKP-23254182` → `dkp-23646241`؛ `DKP-23561340` → `dkp-23578820`؛ `DKP-23184403` (برگشت سریع) → `dkp-23673809`.
- نتیجهٔ برگشت سریع (بررسی ۲۳:۰۸:۴۹ و ۲۳:۱۴:۲۵ تهران): ۱ کالا برگشت سریع خورد (`DKP-23184403` [4,5,101,73])؛ ۷ کالا (`DKP-23277061`, `DKP-23275481`, `DKP-23561340`, `DKP-23560198`, `DKP-23258789`, `DKP-23254182`, `DKP-23277119`) در وضعیت «در حال بررسی» (`waiting_for_confirm`) ماندند.
- JSON کل: **۳۴۶ ردیف** (۳۲۵ قبلی + ۲۱ تازه)؛ همهٔ `catalog_code`ها عضو ۲۵ کد `catalog_issue_codes` و همهٔ `suggested_reason_enum`ها عضو ۶۳ مقدار `REASON_TAXONOMY`؛ بدون فایل `issues-*.sql` تازه.


## ۱۱) batch445 — ۲۹ دسامبر ۲۰۲۶ (ردیف ادعای ۵۱۸) — ۳۹ ردیف تازه (کل ۳۸۵ ردیف)

- ۸ کالای دستهٔ ۴۴۵ (۷ تسبیح/دستبند فقط‌عکس + گردنبند 23275953 با عنوان+عکس). ۲۱ ردیف رد اولیه + ۱۸ ردیف برگشت سریع؛ همه با متن عین پنل و کد ۶۳گانه؛ `catalog_code` فقط از ۲۵ کد مجاز؛ `unknown`×۰، `other`×۰.
- توزیع: `photo_halo_edge`×۱۲، `photo_quality`×۸، `photo_background`×۷، `photo_shadow`×۵، `photo_lighting_color`×۳، `photo_crop_frame`×۲، `photo_occupancy`×۱، `title_format`×۱.

| # | DKP | pid | مرحله | کد پنل | کد ۶۳گانه | catalog_code | متن دلیل — عین پنل |
|---|---|---|---|---|---|---|---|
| 23589581 | DKP-23589581 | 71600777 | رد اولیه | 3 | `photo_lighting_color` | `PHOTO_COLOR` | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید. |
| 23589581 | DKP-23589581 | 71600777 | رد اولیه | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589581 | DKP-23589581 | 71600777 | رد اولیه | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589581 | DKP-23589581 | 71600777 | رد اولیه | 258 | `photo_shadow` | `PHOTO_SHADOW` | در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود. |
| 23589581 | DKP-23589581 | 71600777 | برگشت سریع | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23589581 | DKP-23589581 | 71600777 | برگشت سریع | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589581 | DKP-23589581 | 71600777 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589827 | DKP-23589827 | 58863420 | رد اولیه | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23589827 | DKP-23589827 | 58863420 | برگشت سریع | 4 | `photo_crop_frame` | `PHOTO_CROP` | بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. لطفاً دوربری عکس را با دقت بیشتری انجام دهید تا کالا به‌طور کامل قابل مشاهده باشد. |
| 23589827 | DKP-23589827 | 58863420 | برگشت سریع | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589827 | DKP-23589827 | 58863420 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589658 | DKP-23589658 | 71570194 | رد اولیه | 3 | `photo_lighting_color` | `PHOTO_COLOR` | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید. |
| 23589658 | DKP-23589658 | 71570194 | رد اولیه | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589658 | DKP-23589658 | 71570194 | رد اولیه | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589658 | DKP-23589658 | 71570194 | رد اولیه | 258 | `photo_shadow` | `PHOTO_SHADOW` | در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود. |
| 23589658 | DKP-23589658 | 71570194 | برگشت سریع | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23589658 | DKP-23589658 | 71570194 | برگشت سریع | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589658 | DKP-23589658 | 71570194 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589571 | DKP-23589571 | 71602200 | رد اولیه | 3 | `photo_lighting_color` | `PHOTO_COLOR` | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید. |
| 23589571 | DKP-23589571 | 71602200 | رد اولیه | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589571 | DKP-23589571 | 71602200 | رد اولیه | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589571 | DKP-23589571 | 71602200 | رد اولیه | 258 | `photo_shadow` | `PHOTO_SHADOW` | در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود. |
| 23589571 | DKP-23589571 | 71602200 | برگشت سریع | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23589571 | DKP-23589571 | 71602200 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589612 | DKP-23589612 | 71589423 | رد اولیه | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589612 | DKP-23589612 | 71589423 | رد اولیه | 258 | `photo_shadow` | `PHOTO_SHADOW` | در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود. |
| 23589612 | DKP-23589612 | 71589423 | برگشت سریع | 4 | `photo_crop_frame` | `PHOTO_CROP` | بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. لطفاً دوربری عکس را با دقت بیشتری انجام دهید تا کالا به‌طور کامل قابل مشاهده باشد. |
| 23589612 | DKP-23589612 | 71589423 | برگشت سریع | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589612 | DKP-23589612 | 71589423 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589814 | DKP-23589814 | 61321526 | رد اولیه | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23589814 | DKP-23589814 | 61321526 | رد اولیه | 258 | `photo_shadow` | `PHOTO_SHADOW` | در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود. |
| 23589814 | DKP-23589814 | 61321526 | برگشت سریع | 73 | `photo_quality` | `OTHER_REVIEW` | کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید. |
| 23589814 | DKP-23589814 | 61321526 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23608339 | DKP-23608339 | 69926818 | رد اولیه | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23608339 | DKP-23608339 | 69926818 | برگشت سریع | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23608339 | DKP-23608339 | 69926818 | برگشت سریع | 136 | `photo_halo_edge` | `PHOTO_MASK` | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. لطفاً دوربری عکس را ویرایش کنید. |
| 23275953 | DKP-23275953 | 17711732 | رد اولیه | 8 | `title_format` | `TITLE_FORMAT` | عنوان فارسی ناقص یا دارای خطا است. لطفاً عنوان را به‌صورت «ماهیت کالا + برند (در صورت وجود) + مدل یا طرح یا کد» وارد کنید. |
| 23275953 | DKP-23275953 | 17711732 | رد اولیه | 5 | `photo_background` | `PHOTO_BACKGROUND` | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد. |
| 23275953 | DKP-23275953 | 17711732 | رد اولیه | 101 | `photo_occupancy` | `PHOTO_LAYOUT` | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسال ‌شده در بخش «دلایل رد کلی» اصلاح کنید. |
