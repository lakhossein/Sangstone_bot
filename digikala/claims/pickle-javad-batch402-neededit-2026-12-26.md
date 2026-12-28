# Batch 402 — pickle-javad — needs_edit — RESULT

Date: 2026-12-26, 16:23–17:10 Asia/Tehran
Claim: `account_claims` id=470 (`batch_no=402`, `claim_key='pickle-javad-batch402-neededit-2026-12-26'`, claimed 2026-12-26 12:54:44 UTC = 16:24:44 Tehran) — released 2026-12-26 13:35:45 UTC = 17:05:45 Tehran (same row, final note appended).
AI token balance on panel: **۹۰۰ (unchanged; 0 AI tokens spent — no «ویرایش هوشمند»/«استانداردسازی»/«حذف پس‌زمینه» action run; only the free «انتخاب به عنوان عکس اصلی» menu item was used. Panel showed «موجودی ۹۰۰» at 16:42 and 16:50)**.
Reserved window respected: no panel writes 16:32–16:47 Tehran. Panel writes 16:47–16:57; Turso screening / Basalam live stock / downloads / cutouts in 16:24–16:47.

## Screening & selection
- Turso `account_claims`: `MAX(batch_no)=401`; open claims read (469 muse-main batch400 40 items, 468 muse-thomas batch401 40 items, 464 muse-thomas batch396, 448 muse-main batch384, 425 muse-thomas batch369 + old imported rows); recent released claims id ≥ 440 read for overlap; accounts/README.md + accounts/*/NEXT.md fetched from raw.githubusercontent (lakhossein/Sangstone_bot@main) at 16:24; local `batch395/RESULT.md` + `batch399/RESULT.md` read.
- Query: `dk_products` (panel_status='needs_edit', deleted_at IS NULL, not_in_panel=0) JOIN `matches` active JOIN `basalam_products` (deleted_at IS NULL, vendor javaheri_masih, canonical stock>5) JOIN `basalam_product_main_photo` (acceptable=1, check_status='pass') WHERE NOT EXISTS duplicate_cases (claimant/holder/pid) ORDER BY score_b DESC → **84** rows; 49 excluded by DKP/pid string match against claim notes (open + recent) → 35 candidates; top 8 by score_b taken; 0 hits in open claims (469/468/464/448/425) or recent batches 391–400 or dot-catalog NEXT notes (top 8 clean).
- Live Basalam (`javaheri_masih`) stock verified via basalam.com/p/<pid> `__NEXT_DATA__` at 16:31 Tehran: 189, 8, 89, 100, 6, 655, 253, 34 — all >5. Unit types read from Basalam (گرم/عددی, unit_quantity).
- Claim registered: `batch_no=402` (MAX was 401), `claim_key='pickle-javad-batch402-neededit-2026-12-26'`, row id=470, note contains exact DKP|pid|score_b list.

## Counts
- Items in batch: **8**
- Submitted to review: **4** (each showed toast «ویرایش با موفقیت انجام شد.» and panel API moderation_status=in_review/waiting_for_confirm)
  - Still «در حال بررسی» (waiting_for_confirm) at final re-check 17:05:28 / 17:05:33 Tehran (9–10 min after submit, API read): **2** — DKP-23256977, DKP-23568412 (moderation_response empty, steps null)
  - Returned by fast re-review (same session, 3–5 min after submit, step flagged, still edit_status=in_review with moderation_response): **2** — DKP-23170229 (step_category: group 10988 → suggested 9546), DKP-23251852 (step_image: 99/258/3/136/73)
- Held (**no change saved**; still needs_edit): **4** — DKP-23275836, DKP-23278473, DKP-23275590, DKP-23257278
- Round-2: attempted only for DKP-23170229 (category 9546) — not saved (see below). DKP-23251852 not re-submitted (title step locked).

## Per-DKP outcomes

### 1) DKP-23170229 (pid 18484370, DG29, خورده سنگ دلربا گلدستون، یک گرم) — SUBMITTED, FAST RETURN (step_category)
- Original rejection (read via `/api/v2/product-edit/23170229`): `step_title` («عنوان فارسی ناقص یا دارای خطا...»; agent comment: «ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]», sample link `https://www.digikala.com/product/dkp-10084373`) and `step_image` main `IMG_17848498` (101: «چیدمان کالا در عکس اصلی نادرست است...» — jar/wood-board photo instead of white-background product shot).
- Round 1 edit (16:47–16:50):
  - Title: «خورده سنگ زینتی دلربا گلدستون طلایی بدون سوراخ مدل DG29 یک گرمی» → **«خورده سنگ زینتی دلربا گلدستون مدل DG29 یک گرمی»** (46 chars).
  - New main `IMG_18741389` from Basalam original `18484370_2` (1001², pile of chips on white; 1200×1200 pure white, centered, 85% width fill, slight 1.08×); old main `IMG_17848498` deleted; album `IMG_17848499`, `IMG_17848500` kept.
  - Profile: waiting_for_confirm → «در حال بررسی» (toast seen). Verified via API.
- Fast re-review (read at 16:56 Tehran, ~6 min after save): `step_category` flagged: «گروه کالایی انتخاب‌شده برای این محصول اشتباه است. لطفاً گروه مناسب را انتخاب نمایید.» — original_category_id 10988 → **suggested_category_id 9546** (ملزومات زیورآلات).
- Round 2 attempt (16:57–16:59): step_category → «انتخاب دسته بندی پیشنهادی» (9546) accepted; step_basic_info under 9546: brand «متفرقه» re-selected, نوع کالا = «ملزومات ساخت», مدل DG29 kept, پکیجینگ 10×10×5 cm / 40 g kept. **Blocked:** 9546 requires «شناسه عمومی *» — its list has no stone/chips item (only مفتول گرد مسی، مهره گرد قطعه جنرال، بند عینک تجهیزات چشم‌پزشکی، فوم سیلیکون مواد پلیمری × داخلی/وارداتی; search «سنگ» و «خرده» = «نتیجه ای یافت نشد»), and form validation «این قسمت نباید خالی باشد». No matching شناسه عمومی could be established → **not saved**; navigated away (changes discarded; category_id remains 10988 with step_category flagged).
- Current: `moderation_status=in_review`, `steps_moderation_status.step_category=true`, other steps false; changes of round 1 are saved (title + main image); needs seller/owner decision on correct 9546 «شناسه عمومی» (or whether 9546 is really the right group for خورده سنگ).

### 2) DKP-23251852 (pid 24819387, کلسیت زرد، 0.2 گرم/عدد) — SUBMITTED, FAST RETURN (step_image)
- Original rejection: `step_basic_info` division_id (نامگذاری خودکار: ماهیت کالا اشتباه) + `step_image` main `IMG_18735702` (258 سایه، 3 تغییر رنگ نور، 73 کیفیت پایین).
- Round 1 edit (16:50–16:53):
  - «اطلاعات کلی»: دسته بندی کالا 15093 (ریسه سنگ زینتی) → **15094 (سنگ زینتی)**; نوع کالا «ریسه سنگ» → **«سنگ تراش‌خورده»** (ریسه سنگ deselected). Title (green, locked) unchanged: «ریسه سنگ زینتی کلسیت سنگستون مدل نگین طبیعی».
  - New main `IMG_18741732` from Basalam original `24819387_2` (2870², 11-stone group photo): bottom-left isolated stone segmented by HSV saturation (S>28, ellipse region), filled/smoothed, 1200×1200 pure white, ~82% width (1.28× scale); old main `IMG_18735702` deleted; album 3 photos kept.
  - waiting_for_confirm → «در حال بررسی»; verified via API.
- Fast re-review (read 16:56–16:59, ~4 min after save): only `step_image` flagged on the NEW main `IMG_18741732` (`WkdW…`): **99** «عکس موجود با محصول ذکر شده در عنوان مغایرت دارد», **258** «اطراف کالا سایه دیده می‌شود», **3** «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است», **136** «دوربری دندانه‌دار و نامنظم», **73** «کیفیت عکس پایین است».
  - Cause of 99: title still says «ریسه سنگ زینتی…» (string) while the photo/unit is a single stone; `step_title` is green/locked and not editable (per protocol green steps are locked).
  - No round 2 (title not editable; single-stone source is only 763×492 px → 1.28× upscale keeps low quality).
- Current: `moderation_status=in_review`, `steps_moderation_status.step_image=true` only; division_id=15094, product_type_ids=[22092] saved. Needs title unlock (ریسه → سنگ/نگین زینتی) or new seller photo.

### 3) DKP-23256977 (pid 21726141, آویز زنانه، گوی اوناکیت) — SUBMITTED — «در حال بررسی» (waiting_for_confirm)
- Rejection (read 16:26): only `step_image` main `IMG_18735752`: 101 «چیدمان کالا در عکس اصلی نادرست است» + 5 «لکه و کثیفی در پس‌زمینه»; agent comment sample link `https://www.digikala.com/product/dkp-23506860` (vertical pendant, bail up, centered, ~85%).
- Edit (16:53–16:55): new main `IMG_18741910` from Basalam original `21726141_1` (2864², on white with shadow): manual bail polygon + ball circle → hard-polygon GrabCut, rotated +14.3° to vertical (bail top-center above ball), 1200×1200 pure white, 83% height, no shadow. Old main `IMG_18735752` deleted; album `IMG_18735753`, `IMG_18735754` kept.
- Toast «ویرایش با موفقیت انجام شد.»; API at 16:56:48: waiting_for_confirm (moderation_response empty, steps null).

### 4) DKP-23568412 (pid 21814370, آویز زنانه، گوی لابرادوریت سیاه، AVM19225) — SUBMITTED — «در حال بررسی» (waiting_for_confirm)
- Rejection (read 16:26): only `step_image` main `IMG_18085406`: 101 چیدمان (sample link `https://www.digikala.com/product/dkp-5428144/`), 136 دوربری دندانه‌دار، 73 کیفیت پایین، 8 «کالای نمایش‌داده‌شده در تصاویر آلبوم با عکس اصلی متفاوت است».
- Edit (16:55–16:56): new main `IMG_18742071` from Basalam original `21814370_2` (1897², on paper): bail polygon + ball circle → hard-polygon GrabCut, rotated +39.5° to vertical, 1200×1200 pure white, 83% height. Old main `IMG_18085406` deleted; **album `IMG_18085407` kept** — it is the cut-out of the same source photo (`21814370_2`), so album now matches main (fixes reason 8).
- Toast «ویرایش با موفقیت انجام شد.»; API at 16:56:53: waiting_for_confirm.

### 5) DKP-23275836 (pid 22041339, گردنبند گوی ستاره آویزگوی آبی همراه زنجیر، 9409) — HOLD
- Rejection: `step_title` «عنوان فارسی ناقص یا دارای اشتباه…» + `step_image` main (old main IMG id not recorded; 101 چیدمان — sample link `https://www.digikala.com/product/dkp-21838610` U-shaped closed chain — و 5 لکه/کثیفی).
- Source: Basalam 22041339 has only 2 photos: `_1` pendant+chain on white but the chain exits the top-left frame (cropped), `_2` many pendants in hand. Per protocol «زنجیر گردنبند از بالا بسته، عمودی یا U شکل … و زنجیر کامل داخل قاب» / «عکس گردنبند با زنجیر خارج‌شده یا بریده از بالای کادر آماده نیست و ارسال نمی‌شود»; no closed-chain shot exists in Javaheri Masih. Also title has no model code and no registry model code exists.
- → **HOLD, nothing saved** (needs seller photo with complete closed chain; title model code).

### 6) DKP-23278473 (pid 13058525, حلقه/حلقچه نقره‌ای، بسته 2 عددی، 9546) — HOLD
- Rejection: `step_title` (عنوان + **مدل**: «از رنگ، ماهیت، برند، سایز یا حجم کالا به‌عنوان مدل نمی‌توان استفاده کرد»; شرح باید جمله‌های کامل), `step_basic_info`/`step_attribute` attr 174 «کشور مبدا برند» (باید برای کالای بدون برند خالی باشد), `step_image` main (3 تغییر رنگ، 4 بریده‌شدن، 6 پس‌زمینه غیریکدست، 100 «تعداد در عکس با عنوان/مشخصات مغایرت دارد»).
- Source: Basalam 13058525 unit=عددی×2 (بسته 2 عددی) but only 2 photos: 40+ rings pile on white, and 4 rings held in fingers — **no photo with exactly 2 rings**. No model code exists in `model_codes` for this item (codes only issued by registry; guessing banned). Description needs rewrite (complete sentences).
- → **HOLD, nothing saved** (needs seller 2-ring clean photo + a registry model code).

### 7) DKP-23275590 (pid 19638477, سنگ زینتی جاسپر سرخ مخراجی بیضی، واحد 1 عددی) — HOLD
- Rejection: `step_basic_info` division_id (نامگذاری خودکار: ماهیت کالا اشتباه → باید «سنگ زینتی») + `step_image` main (old main IMG id not recorded; 258 سایه، 3 تغییر رنگ نور، 73 کیفیت پایین؛ main is an upscaled single-stone cut-out from the pile).
- Source: all 3 Basalam photos (19638477_1..3, 3000²) are piles of dozens of cabochons; the largest single cabochon is only ~280 px wide → to make a unit=1 single-stone main photo at ~85% of 1200 needs ~3.5× upscale (already rejected as «کیفیت پایین»; precedent batch393: 2.7× upscale held). A pile photo would contradict unit=1 (code 100/99).
- → **HOLD, nothing saved** (needs seller high-resolution single-stone photo).

### 8) DKP-23257278 (pid 20433006, سنگ زینتی جاسپر اقیانوسی اشکی، مدل J2، واحد 1 عددی) — HOLD
- Rejection: `step_title` (agent comment: «ماهیت کالا+کلمه زینتی+نوع سنگ+برند+مدل+[بسته/مجموعه...عددی]»; current title has no مدل J2), `step_basic_info` division_id (نامگذاری خودکار → باید «سنگ زینتی»), `step_image` main (258 سایه، 3 تغییر رنگ، 73 کیفیت پایین).
- Source: all 3 Basalam photos (2688²/2504²/2728²) are piles of teardrops; the isolated bottom teardrop is 356×413 px → ~2.8× upscale for a unit=1 single-stone main photo (would repeat «کیفیت پایین»; batch393 precedent held at 2.7×).
- → **HOLD, nothing saved** (needs seller high-resolution single-stone photo).

## Technical notes
- Read path for reasons: GET `https://seller.digikala.com/api/v2/product-edit/<dkp>?productId=<dkp>` in an authenticated tab (returns `steps_moderation_status`, `moderation_response`, `product_data`, `edit_status`).
- Edit URL direct: `https://seller.digikala.com/pwa/product/edit/<dkp>` opens the first flagged step. Flow: upload via file input (افزودن) → new IMG row → «ویرایش هوشمند» → «انتخاب به عنوان عکس اصلی» (0 tokens — only the selection menu, no AI action) → «بستن» → old main's ⋮ → «حذف» → «ذخیره و خروج» → «تایید و خروج» → toast «ویرایش با موفقیت انجام شد.».
- Do NOT click «افزودن» (it opens a native file dialog that stays over the page); `browser_upload` directly on the «افزودن» paragraph attaches without a dialog. First upload after a fresh page load may fail («مشکلی پیش آمده است») — repeating the upload succeeds (same as batch399).
- Product-list search by DKP returns the row only while the item is in the list queue; after submit (waiting_for_confirm) the search returns «تعداد نتایج: ۰» — verify status via the API `moderation_status` / `edit_status` instead (`waiting_for_confirm` = «در حال بررسی»).
- Fast re-review in this shift happened in 3–6 minutes after save (both returns were read from the API before any panel list refresh).
- Files: originals `batch402/orig/`, prepared mains `batch402/new/` (`23170229_main.jpg`, `23251852_main.jpg`, `23256977_main.jpg`, `23568412_main.jpg`), source previews/contact sheets/grids `batch402/check/`, current panel images `batch402/panel/`, scripts `batch402/prep.py`, `prep2.py`, `prep3.py`, `prep4.py`.
- Turso writes: only `account_claims` INSERT (id=470) and its UPDATE (note + released_at). No other table touched.

## Left for follow-up
- DKP-23170229: step_category flags «گروه کالایی اشتباه → 9546 ملزومات زیورآلات». 9546 requires «شناسه عمومی» and its list has no matching stone/chips item («سنگ»/«خرده» → no result). Needs seller decision: suitable شناسه عمومی in 9546, or whether 9546 truly fits خورده سنگ; then redo basic info (brand متفرقه، نوع کالا ملزومات ساخت) + likely re-check attribute/title under 9546.
- DKP-23251852: image flagged 99 (photo vs title «ریسه سنگ زینتی…» mismatch), 258/3/136/73; step_title is locked (green) so the title can't be fixed in-panel; needs title unlock via support (e.g. «سنگ/نگین زینتی کلسیت زرد…») or a new clean seller photo of one stone (source single stone only 763×492 px).
- DKP-23256977 & DKP-23568412: still «در حال بررسی» (waiting_for_confirm) at final check — re-check later for fast/regular moderation result; if 23568412 returns for "album differs" again, consider replacing album.
- Held: 23275836 (needs closed-chain photo + model code), 23278473 (needs 2-ring photo + registry model code + description rewrite), 23275590 & 23257278 (need high-res single-stone photos; + 23257278 needs title «… مدل J2»).

<!-- REASONS-REVIEW-4b5d6ca START -->

## بازبینی دلایل رد — طبقه‌بندی ۶۳ کدی `REASON_TAXONOMY` (۲۰۲۶-۱۲-۲۸، commit `4b5d6ca`)

- دامنه: ۸ کالای پوشهٔ `batch402` (ردیف ادعا `account_claims.id=470`، `batch_no=402`).
- منبع طبقه‌بندی: `digikala/ENUMS.md` و `digikala/registration_log.py` در `lakhossein/Sangstone_bot@4b5d6ca` (۶۳ مقدار `registration_reason`؛ گروه با `reason_group()`).
- هر ردیف جدول یک دلیل جداست (کالای چندان‌دلیلی چند ردیف دارد). متن ستون «متن دلیل» عین متن ثبت‌شده در همین گزارش است؛ هرجا پنل متن کامل را داشت، همان متن پنل نقل شده و کد عددی پنل در ستون «کد پنل» آمده است. کد نمونهٔ کارشناس (`dkp-...`) در ستون «نمونه» حفظ شده است.
- `unknown` فقط برای دلایلی است که متنشان هنوز خوانده نشده است؛ `other` در این پوشه به کار نرفته است (هیچ متن خوانده‌شده‌ای طبقه‌بندی‌نشده نماند).
- ستون «وضعیت نهایی ۲۸ دسامبر» از پیمایش صبحگاهی فقط‌خواندنی ۲۸ دسامبر ۲۰۲۶ است (`handoffs/☀️-پیمایش-صبحگاهی-سنگستوون/work/morning_check_2026-12-28.md`).

| # | DKP | pid | مرحله | گام / عکس | کد پنل | کد ۶۳گانه (گروه) | متن دلیل — عین ثبت‌شده | نمونه dkp | وضعیت نهایی ۲۸ دسامبر |
|---|---|---|---|---|---|---|---|---|---|
| 1 | DKP-23170229 | 18484370 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title: «عنوان فارسی ناقص یا دارای خطا...»; agent comment: «ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]» | dkp-10084373 | نیازمند ویرایش (برگشتی از بررسی) |
| 2 | DKP-23170229 | 18484370 | رد اولیه | step_image / main IMG_17848498 | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101: «چیدمان کالا در عکس اصلی نادرست است...» — jar/wood-board photo instead of white-background product shot | — | نیازمند ویرایش (برگشتی از بررسی) |
| 3 | DKP-23170229 | 18484370 | برگشت بازبینی سریع ۱۶:۵۶ (step_category؛ دور ۲ ذخیره نشد) | step_category | — | `category` (non_photo) | step_category: «گروه کالایی انتخاب‌شده برای این محصول اشتباه است. لطفاً گروه مناسب را انتخاب نمایید.» — original_category_id 10988 → suggested_category_id 9546 (ملزومات زیورآلات) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 4 | DKP-23251852 | 24819387 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info division_id (نام‌گذاری خودکار: ماهیت کالا اشتباه) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 5 | DKP-23251852 | 24819387 | رد اولیه | step_image / main IMG_18735702 | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 سایه | — | نیازمند ویرایش (برگشتی از بررسی) |
| 6 | DKP-23251852 | 24819387 | رد اولیه | step_image / main IMG_18735702 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ نور | — | نیازمند ویرایش (برگشتی از بررسی) |
| 7 | DKP-23251852 | 24819387 | رد اولیه | step_image / main IMG_18735702 | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (برگشتی از بررسی) |
| 8 | DKP-23251852 | 24819387 | برگشت بازبینی سریع ۱۶:۵۶ (step_image روی عکس اصلی جدید IMG_18741732) | step_image / main IMG_18741732 | 99 | `photo_wrong_product` (photo) | عکس موجود با محصول ذکر شده در عنوان مغایرت دارد. — ثبت گزارش: 99 «عکس موجود با محصول ذکر شده در عنوان مغایرت دارد» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 9 | DKP-23251852 | 24819387 | برگشت بازبینی سریع ۱۶:۵۶ (step_image روی عکس اصلی جدید IMG_18741732) | step_image / main IMG_18741732 | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه دیده می‌شود» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 10 | DKP-23251852 | 24819387 | برگشت بازبینی سریع ۱۶:۵۶ (step_image روی عکس اصلی جدید IMG_18741732) | step_image / main IMG_18741732 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 11 | DKP-23251852 | 24819387 | برگشت بازبینی سریع ۱۶:۵۶ (step_image روی عکس اصلی جدید IMG_18741732) | step_image / main IMG_18741732 | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: 136 «دور‌بری دندانه‌دار و نامنظم» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 12 | DKP-23251852 | 24819387 | برگشت بازبینی سریع ۱۶:۵۶ (step_image روی عکس اصلی جدید IMG_18741732) | step_image / main IMG_18741732 | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 «کیفیت عکس پایین است» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 13 | DKP-23256977 | 21726141 | رد اولیه | step_image / main IMG_18735752 | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 «چیدمان کالا در عکس اصلی نادرست است» + agent comment sample link dkp-23506860 (vertical pendant, bail up, centered, ~85%) | dkp-23506860 | نیازمند ویرایش (برگشتی از بررسی) |
| 14 | DKP-23256977 | 21726141 | رد اولیه | step_image / main IMG_18735752 | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «لکه و کثیفی در پس‌زمینه» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 15 | DKP-23256977 | 21726141 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 16 | DKP-23568412 | 21814370 | رد اولیه | step_image / main IMG_18085406 | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 چیدمان (sample link dkp-5428144) | dkp-5428144 | نیازمند ویرایش (برگشتی از بررسی) |
| 17 | DKP-23568412 | 21814370 | رد اولیه | step_image / main IMG_18085406 | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: 136 دور‌بری دندانه‌دار | — | نیازمند ویرایش (برگشتی از بررسی) |
| 18 | DKP-23568412 | 21814370 | رد اولیه | step_image / main IMG_18085406 | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (برگشتی از بررسی) |
| 19 | DKP-23568412 | 21814370 | رد اولیه | step_image / album (عکس آلبوم) | 8 | `photo_album_mismatch` (photo) | کالای نمایش‌داده‌شده در تصاویر آلبوم با عکس اصلی متفاوت است. — ثبت گزارش: 8 «کالای نمایش‌داده‌شده در تصاویر آلبوم با عکس اصلی متفاوت است» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 20 | DKP-23568412 | 21814370 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 21 | DKP-23275836 | 22041339 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title «عنوان فارسی ناقص یا دارای اشتباه…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 22 | DKP-23275836 | 22041339 | رد اولیه | step_image | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 چیدمان — sample link dkp-21838610 (U-shaped closed chain) | dkp-21838610 | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 23 | DKP-23275836 | 22041339 | رد اولیه | step_image | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 لکه/کثیفی | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 24 | DKP-23278473 | 13058525 | رد اولیه | step_title | — | `model_code` (non_photo) | step_title (مدل): «از رنگ، ماهیت، برند، سایز یا حجم کالا به‌عنوان مدل نمی‌توان استفاده کرد» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 25 | DKP-23278473 | 13058525 | رد اولیه | step_title | — | `description` (non_photo) | step_title: «شرح باید جمله‌های کامل» باشد | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 26 | DKP-23278473 | 13058525 | رد اولیه | step_attribute | — | `brand_origin_country` (non_photo) | step_basic_info/step_attribute attr 174 «کشور مبدا برند» (باید برای کالای بدون برند خالی باشد) | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 27 | DKP-23278473 | 13058525 | رد اولیه | step_image | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 28 | DKP-23278473 | 13058525 | رد اولیه | step_image | 4 | `photo_crop_frame` (photo) | بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. — ثبت گزارش: 4 بریده‌شدن | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 29 | DKP-23278473 | 13058525 | رد اولیه | step_image | 6 | `photo_background` (photo) | پس‌زمینه عکس اصلی غیریکدست است. — ثبت گزارش: 6 پس‌زمینه غیریکدست | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 30 | DKP-23278473 | 13058525 | رد اولیه | step_image | 100 | `photo_unit_count` (photo) | تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. — ثبت گزارش: 100 «تعداد در عکس با عنوان/مشخصات مغایرت دارد» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 31 | DKP-23275590 | 19638477 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info division_id (نام‌گذاری خودکار: ماهیت کالا اشتباه → باید «سنگ زینتی») | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 32 | DKP-23275590 | 19638477 | رد اولیه | step_image | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 سایه | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 33 | DKP-23275590 | 19638477 | رد اولیه | step_image | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ نور | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 34 | DKP-23275590 | 19638477 | رد اولیه | step_image | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 35 | DKP-23257278 | 20433006 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title agent comment «ماهیت کالا+کلمه زینتی+نوع سنگ+برند+مدل+[بسته/مجموعه...عددی]»; current title has no مدل J2 | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 36 | DKP-23257278 | 20433006 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info division_id (نام‌گذاری خودکار → باید «سنگ زینتی») | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 37 | DKP-23257278 | 20433006 | رد اولیه | step_image | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 سایه | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 38 | DKP-23257278 | 20433006 | رد اولیه | step_image | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 39 | DKP-23257278 | 20433006 | رد اولیه | step_image | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |

**جمع پوشه:** 8 کالا، 39 ردیف دلیل (37 خوانده‌شده + 2 `unknown`).
**توزیع کدها:** `photo_lighting_color`×5، `photo_quality`×5، `photo_occupancy`×4، `category`×4، `photo_shadow`×4، `title_format`×3، `photo_background`×3، `photo_halo_edge`×2، `unknown`×2، `photo_wrong_product`×1، `photo_album_mismatch`×1، `model_code`×1، `description`×1، `brand_origin_country`×1، `photo_crop_frame`×1، `photo_unit_count`×1.
**موارد `unknown` (متن دلیل خوانده نشده):** DKP-23256977، DKP-23568412

**یادداشت‌های وضعیت:**
- DKP-23170229: وضعیت نهایی needs_edit همان برگشت خوانده‌شدهٔ step_category است؛ دور ۲ به‌دلیل نبود «شناسه عمومی» برای ۹۵۴۶ ذخیره نشد.
- DKP-23251852: وضعیت نهایی needs_edit همان برگشت خوانده‌شدهٔ عکس است.

فایل ساخت‌یافتهٔ همین ردیف‌ها (همهٔ دسته‌ها): `work/pickle-javad-reasons-review/reasons.json` و `reasons.csv`؛ خلاصه: `work/pickle-javad-reasons-review/REVIEW-SUMMARY.md`.

<!-- REASONS-REVIEW-4b5d6ca END -->
