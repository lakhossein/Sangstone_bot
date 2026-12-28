# Batch 399 — pickle-javad — needs_edit — RESULT

Date: 2026-12-26, 15:33–16:20 Asia/Tehran
Claim: `account_claims` id=467 (`pickle-javad-batch399-neededit-2026-12-26`) — claimed 2026-12-26 12:03:59 UTC (15:33:59 Tehran) — **released** 2026-12-26 12:47 UTC (16:17 Tehran); note appended again after the 16:20–16:21 round-2 resubmission of DKP-23275018.
AI token balance on panel: **۹۰۰ (unchanged; 0 AI tokens spent — no «ویرایش هوشمند» / «استانداردسازی» / AI action used)**.
Reserved window respected: no panel writes 15:32–15:47 Tehran; panel writes only at 16:03–16:16 and 16:20–16:21. Turso screening, Basalam live stock check, original photo download and local cutouts were done during 15:32–15:47 and 15:47–16:03.

## Selection
- Source: `dk_products` (panel_status = needs_edit, deleted_at IS NULL, not_in_panel=0) JOIN `matches` (active) JOIN `basalam_products` (deleted_at IS NULL, canonical stock > 5) JOIN `basalam_product_main_photo` (acceptable=1, score_b descending), 0 rows in `duplicate_cases` (claimant/holder/basalam_pid), `basalam_product_photo_checks` pass, and no overlap with open claims 448/462/464/466 or batches 394/395/397/398 notes/other accounts' NEXT reports.
- Base eligible count: 84; after excluding claimed/recently handled DKPs and known multi-item false-positive candidates (e.g. `DKP-23275187`, `DKP-23275197`, old dot-catalog mentions) the top 8 by score_b were taken.
- Live Basalam (`javaheri_masih`) stock verified via live product page (`inventory` field in `__NEXT_DATA__`) at 15:33 Tehran: 98, 81, 91, 94, 18, 99, 80, 98 — all > 5.
- Claim registered: `batch_no=399` (MAX was 398), `claim_key='pickle-javad-batch399-neededit-2026-12-26'`, row id=467.

## Counts
- Items in batch: **8**
- Submitted to review (**در حال بررسی**): **5** (DKP-23275018 was returned in ~10 min and resubmitted once — see below)
  - DKP-23275018 (round 2), DKP-23262079, DKP-23273308, DKP-23275540, DKP-23274676
- Held (**no change saved**; still «نیاز به ویرایش»): **3** — DKP-23251328, DKP-23251819, DKP-23251709
- Each submission showed the toast «ویرایش با موفقیت انجام شد.» and the product list search then showed «در حال بررسی» for that DKP.

## Per-DKP outcomes

### 1) DKP-23275018 (pid 20054222, NG315, سنگ زینتی 10988) — **submitted & resubmitted after fast return**
- Round 1 rejection read (via `/api/v2/product-edit/23275018`): only `step_image`; main `IMG_18730290`:
  - «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است.»
  - «دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است.»
- Round 1 action: new main `IMG_18734249` from Basalam original `20054222_3` (2542²): dark-stone threshold (V<100 → morphological close → largest component → convex hull → Gaussian-smoothed silhouette, eroded) → 1200×1200 pure white, ~85% fill. Old main `IMG_18730290` deleted. Album `IMG_18730291` kept. → «در حال بررسی» 16:05.
- **Fast re-review (~16:17 Tehran, ~10 min after submit)**: returned to «نیاز به ویرایش» with:
  - `step_basic_info`: «در بخش نامگذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است» (prev «دسته بندی کالا»: ریسه سنگ زینتی) — same class of issue as DKP-23275540;
  - `step_image`: main `IMG_18736823` → «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است.» (the bright highlight streak on the stone in photo 3).
- Round 2 action (16:20–16:21): «اطلاعات کلی» → «دسته بندی کالا» = **سنگ زینتی** (نوع کالا stayed «سنگ تراش‌خورده»); new main `IMG_18736912` from Basalam original `20054222_2` (2380², uniform lighting, no glare streak): threshold V<110 → hull → smoothed silhouette → 1200×1200 pure white; old main `IMG_18736823` deleted; album `IMG_18736824` kept. → toast «ویرایش با موفقیت انجام شد.» → list shows «در حال بررسی» (16:21).
- Result: «در حال بررسی» (round 2).

### 2) DKP-23262079 (pid 21812567, PE05, آویز زنانه 9410) — **submitted**
- Rejection read: only `step_image`; main `IMG_18044643`:
  - «چیدمان کالا در عکس اصلی نادرست است...» — sample link given by expert: `https://www.digikala.com/product/dkp-21999239` (checked: vertical pendant, bail up, centered on white)
  - «کیفیت عکس کالا پایین است...»
  - «دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است.»
- Action: new main `IMG_18734657` from Basalam original `21812567_1` (2252²): traced bail polygon + ball circle (centre ≈1187,1420 r≈317) + ring box mask, smoothed, rotated −19.1° to vertical bail-up, 1200×1200 pure white. Old main `IMG_18044643` deleted; 5 album photos kept.
- Result: «در حال بررسی».

### 3) DKP-23273308 (pid 21815232, MG114, آویز زنانه 9410) — **submitted**
- Rejection read: `step_title` (title syntax: «ماهیت کالا + زنانه + برند + مدل»), `step_basic_info` («روی کالا لوگو یا نام برند معروفی دیده نمی‌شود... گزینه «غیراصل» را غیرفعال کنید» — fake=true), `step_image` main `IMG_18734875` («در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود»).
- Action:
  - Title changed from «آویز زنانه متفرقه مدل گوی سلنایت MG114» → «آویز گردنبند زنانه گوی سلنایت مدل MG114».
  - «اطلاعات کلی»: selected «فروش کالای اصل» (brand re-selected «متفرقه»).
  - New main `IMG_18735143` from Basalam original `21815232_1` (2376²): hand-traced bail polygon + ball circle (1250,1490 r≈368), smoothed mask, rotated −42.6° to vertical, 1200×1200 pure white. Old main `IMG_18734875` deleted; 5 album photos kept.
- Result: «در حال بررسی» (list shows brand متفرقه, new title).

### 4) DKP-23275540 (pid 19639862, سنگ زینتی 10988) — **submitted**
- Rejection read: `step_basic_info`: «در بخش نامگذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است» (prev «دسته بندی کالا»: ریسه سنگ زینتی); `step_image` main `IMG_18731583`: lighting color change, jagged cutout, shadow around product, low quality.
- Action:
  - «اطلاعات کلی»: «دسته بندی کالا» → **سنگ زینتی**; «نوع کالا» → **سنگ تراش‌خورده** (deselected ریسه سنگ).
  - New main `IMG_18735671` from Basalam original `19639862_1` (2402²): hand-traced outline polygon of the teardrop, skin colour (R−B warm) trimmed inside polygon, smoothed, 1200×1200 pure white, ~85% fill. Old main `IMG_18731583` deleted; 4 album photos kept.
- Result: «در حال بررسی» (heading «ادامه» from basic_info went straight to step_image — attribute/title steps stayed green/locked).

### 5) DKP-23274676 (pid 21813509, آویز زنانه 9410) — **submitted**
- Rejection read: `step_basic_info` (fake=true → «غیراصل» should be disabled), `step_image` main `IMG_18045758`:
  - «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است.»
  - «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود.»
- Action:
  - «اطلاعات کلی»: selected «فروش کالای اصل», brand re-selected «متفرقه».
  - New main `IMG_18736011` from Basalam original `21813509_1` (2352²): hand-traced bail polygon + ball circle (1350,1410 r≈264) mask, trimmed strong pink edge pixels (R−B>38) at bail, smoothed, rotated −22.1° to vertical, 1200×1200 pure white. Old main `IMG_18045758` deleted; 4 album photos kept.
- Result: «در حال بررسی».

### 6) DKP-23251328 (pid 21813329, AP04, آویز زنانه 9410) — **HOLD**
- Rejection read: `step_title`: «عنوان فارسی ناقص یا دارای خطا است... «ماهیت کالا + برند + مدل یا طرح یا کد»» + expert comment «عنوان مناسب: آویز گردبند زنانه مدل گوی آپاتیت کد AP04»; `step_attribute`: «ابعاد» (previous 1x1x1) — «مقدار واردشده صحیح نیست. لطفاً با توجه به واحد پیش‌فرض...» + expert comment «ابعاد کالا به صورت 3 بعدی نوشته شود. مثال:1x2x3».
- Basalam source (pid 21813329) attrs: only «مناسب برای: تمامی افراد» and «سایر توضیحات: مینیمال بدون زنجیر میباشد»; title/description have no size/میل numbers; live Basalam page attributes identical. No photo scale reference (hand only).
- Per rule (no invented dimensions, no partial save) → **held, nothing saved**. Needs seller-provided dimensions (طول×عرض×ارتفاع in cm) or a decision to try clearing the optional «ابعاد» field.

### 7) DKP-23251819 (pid 21725387, OP07, آویز زنانه 9410) — **HOLD**
- Rejection read: `step_title` (same incomplete-title message; expert: «عنوان مناسب: آویز گردنبند زنانه مدل اپال کد OP07»); `step_attribute`: «ابعاد» previous 1x1x1, same «3 بعدی» comment.
- Basalam source (pid 21725387): no dimension/size in attributes (only «مناسب برای: تمامی افراد»، «سایر توضیحات: مینیمال بدون زنجیر میباشد») or description; live page same.
- → **held, nothing saved** (needs seller dimensions).

### 8) DKP-23251709 (pid 21811005, JS32, آویز زنانه 9410) — **HOLD**
- Rejection read: `step_title` (expert: «عنوان مناسب: آویز گردنبند زنانه گوی جاسپر مدل JS32»); `step_attribute`: «ابعاد» previous 1x1x1, same «3 بعدی» comment.
- Basalam source (pid 21811005): no dimension/size in attributes or description; live page same.
- → **held, nothing saved** (needs seller dimensions).

## Technical notes
- Fast rejection reading path discovered: GET `https://seller.digikala.com/api/v2/product-edit/<dkp_num>?productId=<dkp_num>` (same session, navigate in a tab) returns the same JSON the wizard uses: `steps_moderation_status`, `moderation_response` (per-field/per-image reason codes + `agent_comment` sample links), `product_data`. Much faster than visiting each step. `step_description` URL does not exist (description is inside step_title).
- Image-upload flow (same as batch 395): «افزودن» → upload → wait for new `IMG_…` row → «ویرایش هوشمند» → «انتخاب به عنوان عکس اصلی» → «بستن» → old main's ⋮ menu → «حذف» → «ذخیره و خروج» → «تایید و خروج» → toast «ویرایش با موفقیت انجام شد.» → search DKP in product list to confirm «در حال بررسی».
- One upload after fresh page load failed silently (23262079), repeating the same upload succeeded (same as batch 395 note).
- React title field drops characters occasionally; typed in 2 chunks (clear + append) and verified exact character count before continuing.
- Selecting «فروش کالای اصل» clears the brand field; brand «متفرقه» must be re-selected from the brand dropdown before «ادامه» is accepted.
- New main photo files in `batch399/new/` (copied from `batch_next/new/`: `20054222_main.jpg` round 1, `20054222_main_v2.jpg` round 2, `21812567_main.jpg`, `21815232_main.jpg`, `19639862_main.jpg`, `21813509_main.jpg`); originals in `batch_next/orig/`; preview/contact material in `batch_next/check/`.
- Turso writes: only `account_claims` INSERT (id=467) and UPDATE release for id=467. No other table touched.

## Left for follow-up
- DKP-23251328, DKP-23251819, DKP-23251709: need source/seller dimensions (ابعاد three-number in cm) before the title fix can be saved in one pass; both title and attribute steps must go green together.
- Photo-quality note: `new/21813509_main.jpg` (23274676) has a thin reddish sliver along the bail's left edge (reflection of skin on metal) — accepted visually at 1200px; if returned for cutout, retouch that edge.

<!-- REASONS-REVIEW-4b5d6ca START -->

## بازبینی دلایل رد — طبقه‌بندی ۶۳ کدی `REASON_TAXONOMY` (۲۰۲۶-۱۲-۲۸، commit `4b5d6ca`)

- دامنه: ۸ کالای پوشهٔ `batch399` (ردیف ادعا `account_claims.id=467`، `batch_no=399`).
- منبع طبقه‌بندی: `digikala/ENUMS.md` و `digikala/registration_log.py` در `lakhossein/Sangstone_bot@4b5d6ca` (۶۳ مقدار `registration_reason`؛ گروه با `reason_group()`).
- هر ردیف جدول یک دلیل جداست (کالای چندان‌دلیلی چند ردیف دارد). متن ستون «متن دلیل» عین متن ثبت‌شده در همین گزارش است؛ هرجا پنل متن کامل را داشت، همان متن پنل نقل شده و کد عددی پنل در ستون «کد پنل» آمده است. کد نمونهٔ کارشناس (`dkp-...`) در ستون «نمونه» حفظ شده است.
- `unknown` فقط برای دلایلی است که متنشان هنوز خوانده نشده است؛ `other` در این پوشه به کار نرفته است (هیچ متن خوانده‌شده‌ای طبقه‌بندی‌نشده نماند).
- ستون «وضعیت نهایی ۲۸ دسامبر» از پیمایش صبحگاهی فقط‌خواندنی ۲۸ دسامبر ۲۰۲۶ است (`handoffs/☀️-پیمایش-صبحگاهی-سنگستوون/work/morning_check_2026-12-28.md`).

| # | DKP | pid | مرحله | گام / عکس | کد پنل | کد ۶۳گانه (گروه) | متن دلیل — عین ثبت‌شده | نمونه dkp | وضعیت نهایی ۲۸ دسامبر |
|---|---|---|---|---|---|---|---|---|---|
| 1 | DKP-23275018 | 20054222 | رد اولیه | step_image / main IMG_18730290 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. | — | تأییدشده |
| 2 | DKP-23275018 | 20054222 | رد اولیه | step_image / main IMG_18730290 | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: دور‌بری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. | — | تأییدشده |
| 3 | DKP-23275018 | 20054222 | برگشت بازبینی سریع ۱۶:۱۷ (دور ۲) | step_basic_info | — | `category` (non_photo) | step_basic_info: «در بخش نام‌گذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است» (prev «دسته بندی کالا»: ریسه سنگ زینتی) | — | تأییدشده |
| 4 | DKP-23275018 | 20054222 | برگشت بازبینی سریع ۱۶:۱۷ (دور ۲) | step_image / main IMG_18736823 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. (the bright highlight streak on the stone in photo 3) | — | تأییدشده |
| 5 | DKP-23262079 | 21812567 | رد اولیه | step_image / main IMG_18044643 | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: «چیدمان کالا در عکس اصلی نادرست است...» — sample link dkp-21999239 (vertical pendant, bail up, centered on white) | dkp-21999239 | نیازمند ویرایش (برگشتی از بررسی) |
| 6 | DKP-23262079 | 21812567 | رد اولیه | step_image / main IMG_18044643 | — | `photo_quality` (photo) | «کیفیت عکس کالا پایین است...» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 7 | DKP-23262079 | 21812567 | رد اولیه | step_image / main IMG_18044643 | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: «دور‌بری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است.» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 8 | DKP-23262079 | 21812567 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 9 | DKP-23273308 | 21815232 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title (title syntax: «ماهیت کالا + زنانه + برند + مدل») | — | نیازمند ویرایش (برگشتی از بررسی) |
| 10 | DKP-23273308 | 21815232 | رد اولیه | step_basic_info | — | `authenticity_non_original` (non_photo) | step_basic_info: «روی کالا لوگو یا نام برند معروفی دیده نمی‌شود... گزینه «غیراصل» را غیرفعال کنید» — fake=true | — | نیازمند ویرایش (برگشتی از بررسی) |
| 11 | DKP-23273308 | 21815232 | رد اولیه | step_image / main IMG_18734875 | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 12 | DKP-23273308 | 21815232 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 13 | DKP-23275540 | 19639862 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info: «در بخش نام‌گذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است» (prev «دسته بندی کالا»: ریسه سنگ زینتی) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 14 | DKP-23275540 | 19639862 | رد اولیه | step_image / main IMG_18731583 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: lighting color change | — | نیازمند ویرایش (برگشتی از بررسی) |
| 15 | DKP-23275540 | 19639862 | رد اولیه | step_image / main IMG_18731583 | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: jagged cutout | — | نیازمند ویرایش (برگشتی از بررسی) |
| 16 | DKP-23275540 | 19639862 | رد اولیه | step_image / main IMG_18731583 | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: shadow around product | — | نیازمند ویرایش (برگشتی از بررسی) |
| 17 | DKP-23275540 | 19639862 | رد اولیه | step_image / main IMG_18731583 | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: low quality | — | نیازمند ویرایش (برگشتی از بررسی) |
| 18 | DKP-23275540 | 19639862 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 19 | DKP-23274676 | 21813509 | رد اولیه | step_basic_info | — | `authenticity_non_original` (non_photo) | step_basic_info (fake=true → «غیراصل» should be disabled) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 20 | DKP-23274676 | 21813509 | رد اولیه | step_image / main IMG_18045758 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است.» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 21 | DKP-23274676 | 21813509 | رد اولیه | step_image / main IMG_18045758 | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود.» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 22 | DKP-23274676 | 21813509 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 23 | DKP-23251328 | 21813329 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title: «عنوان فارسی ناقص یا دارای خطا است... «ماهیت کالا + برند + مدل یا طرح یا کد»» + expert comment «عنوان مناسب: آویز گردبند زنانه مدل گوی آپاتیت کد AP04» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 24 | DKP-23251328 | 21813329 | رد اولیه | step_attribute | — | `product_dimensions` (non_photo) | step_attribute «ابعاد» (previous 1x1x1): «مقدار واردشده صحیح نیست. لطفاً با توجه به واحد پیش‌فرض...» + expert comment «ابعاد کالا به صورت 3 بعدی نوشته شود. مثال:1x2x3» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 25 | DKP-23251819 | 21725387 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title (same incomplete-title message; expert: «عنوان مناسب: آویز گردنبند زنانه مدل اپال کد OP07») | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 26 | DKP-23251819 | 21725387 | رد اولیه | step_attribute | — | `product_dimensions` (non_photo) | step_attribute «ابعاد» previous 1x1x1, same «3 بعدی» comment. | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 27 | DKP-23251709 | 21811005 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title (expert: «عنوان مناسب: آویز گردنبند زنانه گوی جاسپر مدل JS32») | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 28 | DKP-23251709 | 21811005 | رد اولیه | step_attribute | — | `product_dimensions` (non_photo) | step_attribute «ابعاد» previous 1x1x1, same «3 بعدی» comment. | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |

**جمع پوشه:** 8 کالا، 28 ردیف دلیل (24 خوانده‌شده + 4 `unknown`).
**توزیع کدها:** `photo_lighting_color`×4، `unknown`×4، `title_format`×4، `photo_halo_edge`×3، `product_dimensions`×3، `category`×2، `photo_quality`×2، `authenticity_non_original`×2، `photo_background`×2، `photo_occupancy`×1، `photo_shadow`×1.
**موارد `unknown` (متن دلیل خوانده نشده):** DKP-23262079، DKP-23273308، DKP-23274676، DKP-23275540

فایل ساخت‌یافتهٔ همین ردیف‌ها (همهٔ دسته‌ها): `work/pickle-javad-reasons-review/reasons.json` و `reasons.csv`؛ خلاصه: `work/pickle-javad-reasons-review/REVIEW-SUMMARY.md`.

<!-- REASONS-REVIEW-4b5d6ca END -->
