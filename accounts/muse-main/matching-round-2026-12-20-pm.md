# گزارش دور شب تطبیق دیجی‌کالا↔باسلام — ۲۰ دسامبر ۲۰۲۶ (muse-main)

اجرای دستور فروشنده برای بررسی دوبار در روز همه کالاهای تطبیق‌نشده؛ دور شب ۲۲:۴۲ تهران. جست‌وجو در باسلام فقط غرفه جواهری مسیح (javaheri_masih)؛ تطبیق فقط قطعی و یک‌به‌یک؛ انتقال تطبیق انجام نشد.

## خلاصه عددی

- بررسی‌شده: ۷۵۸ کالای بدون تطبیق در همه وضعیت‌ها (تأییدشده ۶۰ شامل ۱۸ غایب از پنل، در حال بررسی ۵۴، نیاز به ویرایش ۵۸۷، نیاز به ویرایش مجدد ۲، تکراری ۲۷، حذف‌شده ۲۸).
- تطبیق قطعی تازه: **۳۶** (تأییدشده ۴، نیاز به ویرایش ۳۲).
- نگاشت canonical: **۱٬۹۰۱ ← ۱٬۹۳۷**؛ نقشه ربات (basalam_map) **۱٬۹۳۷** و برابری canonical↔ربات با نرمال‌سازی DKP بدون پیشوند: گمشده ۰، اضافه ۰؛ کاتالوگ ربات هم ۱٬۹۳۷ pid دارد و با نقشه برابر است.
- باقی‌مانده بدون تطبیق: **۷۲۲** (تأییدشده ۵۶ شامل ۱۸ غایب از پنل، در حال بررسی ۵۴، نیاز به ویرایش ۵۵۵، نیاز به ویرایش مجدد ۲، تکراری ۲۷، حذف‌شده ۲۸).
- آشتی ربات: `sync_bot_manual_matches.py --apply` در شروع و `--check` در پایان هر دو exit 0 (manual 29: synced 26, superseded 3؛ duplicate_unsynced 0).
- تنوع تازه ساخته نشد: از ۴ تأییدشده تازه، SS30 و AV19243 و NG1017 سنگ/نگین تکی‌اند و طبق پروتکل تنوع نمی‌گیرند؛ DB813 از قبل تنوع دارد. نگهبان AV01 (DKP-23188873) و اوناکیت دست نخورد.

## تطبیق‌های قطعی تازه (۳۶)

| DKP | وضعیت | pid باسلام | قیمت اصلی باسلام (تومان) | موجودی باسلام | شاهد |
|---|---|---:|---:|---:|---|
| DKP-23172630 | approved | [9970942](https://basalam.com/p/9970942) | 98,400 | 14 | SS30 yellow cabochon photo+title unique sharaf al-shams dome; dhash12 |
| DKP-23587018 | needs_edit | [19705551](https://basalam.com/p/19705551) | 456,300 | 5 | DB1023 labradorite chips photo matches basalam album; title stone+form exact |
| DKP-23577476 | needs_edit | [21655492](https://basalam.com/p/21655492) | 575,200 | 5 | DB732 hawk-eye leather woven photo exact |
| DKP-23577450 | needs_edit | [23072668](https://basalam.com/p/23072668) | 460,900 | 5 | DB764 crystal quartz white leather woven photo exact; dhash47 |
| DKP-23577789 | needs_edit | [19704770](https://basalam.com/p/19704770) | 433,200 | 5 | DB796 mahogany obsidian chips photo+title exact |
| DKP-23577592 | needs_edit | [19705885](https://basalam.com/p/19705885) | 444,600 | 5 | DB789 strawberry quartz chips pink red cord photo+title |
| DKP-23577596 | needs_edit | [21023688](https://basalam.com/p/21023688) | 665,300 | 5 | DB809 apatite chips teal photo+title |
| DKP-23577595 | needs_edit | [21605559](https://basalam.com/p/21605559) | 459,700 | 5 | DB812 lapis chips clasp photo+title |
| DKP-23185252 | needs_edit | [15495697](https://basalam.com/p/15495697) | 390,300 | 1 | ZB-07 emerald 11.05ct code zb7 in basalam title, carat exact |
| DKP-23577463 | needs_edit | [61314642](https://basalam.com/p/61314642) | 634,000 | 5 | DB757 ruby zoisite black woven photo exact |
| DKP-23577454 | needs_edit | [59110199](https://basalam.com/p/59110199) | 634,000 | 5 | DB731 howlite black woven photo exact |
| DKP-23556813 | needs_edit | [21321514](https://basalam.com/p/21321514) | 576,400 | 10 | JP34 picasso jasper size8 photo+title |
| DKP-23576231 | needs_edit | [59639248](https://basalam.com/p/59639248) | 1,096,000 | 4 | DB702 green tiger-eye black woven photo exact |
| DKP-23557504 | needs_edit | [23072451](https://basalam.com/p/23072451) | 553,300 | 19 | TB99 brown tiger-eye leather woven photo; blue/green variants are other DKPs |
| DKP-23576188 | needs_edit | [59638955](https://basalam.com/p/59638955) | 1,096,000 | 5 | DB701 blue tiger-eye woven photo exact arrangement |
| DKP-23577380 | needs_edit | [39158579](https://basalam.com/p/39158579) | 1,192,800 | 49 | DB745 amethyst+blue tiger-eye woven photo exact |
| DKP-23576226 | needs_edit | [59643742](https://basalam.com/p/59643742) | 749,500 | 4 | DB703 sapphire woven photo exact |
| DKP-23578197 | needs_edit | [19709238](https://basalam.com/p/19709238) | 449,200 | 5 | DB885 moss agate chips deformeh photo+title; other claimants necklace/earrings |
| DKP-23556059 | needs_edit | [17316219](https://basalam.com/p/17316219) | 634,000 | 9 | HS40 seven-stone muted beads black cord photo; HS36 bright beads differ |
| DKP-23186228 | needs_edit | [17319806](https://basalam.com/p/17319806) | 1,374,400 | 10 | LJ-01 lapis round elastic photo+title |
| DKP-23577502 | needs_edit | [22330185](https://basalam.com/p/22330185) | 575,200 | 10 | DB733 wood jasper woven photo exact |
| DKP-23555901 | needs_edit | [18544868](https://basalam.com/p/18544868) | 278,100 | 4 | NG148 cherry quartz heart pendant photo+title |
| DKP-23577817 | needs_edit | [23701040](https://basalam.com/p/23701040) | 553,300 | 29 | DB734 serpentine jade woven photo exact |
| DKP-23578311 | needs_edit | [55029064](https://basalam.com/p/55029064) | 496,600 | 34 | DB888 garnet chips red cord photo collage+title |
| DKP-23580558 | needs_edit | [51949732](https://basalam.com/p/51949732) | 1,406,000 | 8 | TST350 moss agate tasbih photo exact |
| DKP-23577787 | needs_edit | [23701093](https://basalam.com/p/23701093) | 433,200 | 10 | DB822 rose quartz+goldstone chips photo exact |
| DKP-23556840 | needs_edit | [25320475](https://basalam.com/p/25320475) | 64,600 | 95 | CQ01 cherry quartz ball pendant photo+title |
| DKP-23178844 | needs_edit | [34863672](https://basalam.com/p/34863672) | 1,414,200 | 7 | ruby double-row faceted photo+title exact |
| DKP-23578804 | needs_edit | [17080011](https://basalam.com/p/17080011) | 64,600 | 8 | AV19217 red teardrop pendant photo exact |
| DKP-23577452 | needs_edit | [22081453](https://basalam.com/p/22081453) | 1,221,600 | 498 | DB772 lapis shamballa photo = basalam album photo2 exact |
| DKP-23577624 | needs_edit | [23699939](https://basalam.com/p/23699939) | 1,206,200 | 5 | DB778 lapis round blue cord photo = basalam album photo2 exact |
| DKP-23580612 | approved | [64333825](https://basalam.com/p/64333825) | 395,000 | 5 | AV19243 hebehab rectangular stone album photo exact |
| DKP-23578942 | approved | [64334823](https://basalam.com/p/64334823) | 164,600 | 5 | NG1017 hebehab oval stone album photo exact |
| DKP-23586848 | needs_edit | [15365356](https://basalam.com/p/15365356) | 250,100 | 7 | TST322 navy jade tasbih blue tassel live basalam photo exact, vendor javaheri_masih |
| DKP-23577627 | needs_edit | [20266138](https://basalam.com/p/20266138) | 436,600 | 11 | DB786 clear quartz size8 white cord photo; QZ01 large beads and DB813 spaced macrame differ |
| DKP-23577590 | approved | [19705089](https://basalam.com/p/19705089) | 448,100 | 5 | DB813 approved crystal quartz, variant 7636400 Rial vs basalam orig 448100 Toman x1.7, only crystal-quartz bracelet pid; QZ01 duplicate claimant recorded |

نکته‌ها: AVN01 (DKP-23181438) عمداً تطبیق داده نشد؛ بازنده تکراری pid 55142460 است و تطبیق روی نگه‌دارنده تأییدشده DB895 است. DB772 و DB778 دو pid جدا هستند (22081453 و 23699939) و ابهام دور صبح حل شد. برای خوشه کوارتز شفاف: DB786↔20266138 و DB813 تأییدشده↔19705089 (قیمت تنوع ۷٬۶۳۶٬۴۰۰ ریال نزدیک قیمت اصلی باسلام ۴۴۸٬۱۰۰ تومان ×۱٫۷)؛ QZ01 مدعی تکراری ثبت شد.

## پرونده‌های تکراری تازه (۷) — منتظر تصمیم فروشنده

در canonical `duplicate_cases` (جمع ۲۹۸: deletion_requested 202، pending_decision 75، no_action 21)، `digikala/duplicate_cases.json` (۲۷۳) و لیست یکپارچه `duplicate-decision-list-2026-12-20.md` ثبت شد؛ تطبیق منتقل نشد و تیکت حذف برای این ۷ مورد هنوز ثبت نشده است.

| مدعی | دارنده | pid | دلیل |
|---|---|---:|---|
| DKP-23559218 | DKP-23578356 | [55932764](https://basalam.com/p/55932764) | DB380 photo exact to pid held by approved DB896; duplicate claimant, deletion decisive by rule, ticket not yet filed |
| DKP-23564087 | DKP-23591758 | [63835592](https://basalam.com/p/63835592) | TST122 kerkush moss agate photo exact to pid held by in-review KR20327 |
| DKP-23556783 | DKP-23568904 | [63744772](https://basalam.com/p/63744772) | KK72 kerkush glow-yellow photo exact to pid held by KR19218 needs_edit |
| DKP-23557384 | DKP-23568897 | [63695935](https://basalam.com/p/63695935) | KK35 kerkush navy goldstone photo exact to pid held by KR19223 needs_edit |
| DKP-23580490 | DKP-23589807 | [66573338](https://basalam.com/p/66573338) | TST336 hematite tasbih same title/pid as in-review TST20127 |
| DKP-23587027 | DKP-23474649 | [19705237](https://basalam.com/p/19705237) | DB1317 dalmatian jasper deformeh; only dalmatian pid held by DJ01 needs_edit |
| DKP-23188870 | DKP-23577590 | [19705089](https://basalam.com/p/19705089) | QZ01 crystal quartz large beads claimant to pid matched to approved DB813 keeper |

## باقی‌مانده‌ها چرا تطبیق داده نشدند

- چند نامزد هم‌قدرت: 240
- مدعی تکراری با تیکت حذف: 152
- pid در اختیار هویت دیگر: 113
- عنوان کلی/شاهد ضعیف: 74
- مدعی تکراری منتظر تصمیم فروشنده: 65
- وضعیت حذف‌شده/تکراری: 55
- غایب از پنل: 18
- شاهد قوی ولی غیرقطعی: 5

موارد قوی ولی غیرقطعی که عمداً تطبیق داده نشدند: DB889 (DKP-23578320، آکوامارین تأییدشده دارای تنوع) بین دو pid آزاد 17555448 و 17552440 با قیمت اصلی یکسان ۴۵۶٬۳۰۰ تومان و مدعی دوم AQ49؛ SH39 (DKP-23557661) بین 25512439 (۰٫۷) و 25512495؛ ON05 (DKP-23557486) نامزد 23443437 با عکس قالبی باسلام؛ AZ63 (DKP-23557378) نامزد 59084963 با عکس تیره دیجی‌کالا. این‌ها با احتمال در نامزدها آمده‌اند.

## نامزدها، دیتابیس و ربات

- `digikala/matching_candidates.json` بازتولید شد: examined 758، new_certain 36، remaining 722، entries 722؛ نامزدها نزولی بر اساس احتمال، برای «💡 پیشنهادهای تطبیق» داخل جزئیات کالا؛ بخش جداگانه مبهم ساخته نشد. نسخه زنده ربات (`~/workspace/sangstonebot/matching_candidates.json`) هم به‌روز شد و در بازتازه‌سازی ۱۵ دقیقه‌ای ربات خوانده می‌شود.
- canonical: ۳۶ تطبیق + ۷ پرونده تکراری + اقدام `matching_round` با action_products ثبت شد؛ `match_candidates` canonical = ۱٬۹۹۹؛ FK خالی. `digikala/canonical.sql` بازتولید و بارگذاری آزمایشی شد: integrity ok، FK خالی، matches ۱٬۹۳۷، duplicate_cases ۲۹۸.
- `digikala/products.sql` با `build_products_sql.py` بازسازی شد: نگاشت ۱٬۸۷۰ ← ۱٬۹۰۶، هیچ جفت قبلی حذف/تغییر نکرد (lost 0) و هر ۳۶ جفت تازه داخل آن است؛ FK خالی و integrity ok. توجه: products.sql قدیمی نسبت به canonical واگرایی پیشین دارد (۸۴ جفت canonical در آن نیست و ۵۳ جفت اضافه دارد، عمدتاً جابه‌جایی‌های تکراری)؛ canonical مرجع است و این واگرایی در این دور ساخته نشده است. برای ساخت مجدد، روش‌های عکس (`photo_exact` و مانند آن) به فهرست مجاز `build_products_sql.py` اضافه شد.
- seed ربات با `regen_bot_basalam_map.py`: basalam_map ۱٬۹۳۷، basalam_catalog ۶٬۶۰۹ (همه javaheri_masih)، digikala_catalog ۲٬۹۳۴؛ هم در ریپو هم در پوشه زنده ربات.
- ۱۴ ثبت عصر در انتظار راستی‌آزمایی DKP دست نخوردند و DKP حدسی ساخته نشد؛ ۴۷ ثبت در حال بررسی بازنده تکراری دور چهارم از قبل پرونده deletion_requested داشتند.

## کامیت‌ها

- ادعا: `dfe2624 [muse-main] Claim matching round 2026-12-20 PM (twice-daily unmatched review)` (پوش و برابری HEAD با ls-remote تأیید شد).
- کامیت نتیجه این دور در ادامه همین گزارش پس از پوش ثبت می‌شود.
