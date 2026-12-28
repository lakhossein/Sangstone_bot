# Batch 395 — pickle-javad — needs_edit — RESULT

Date: 2026-12-26, 13:50–15:27 Asia/Tehran
Claim: `account_claims` id=463 (`pickle-javad-batch395-neededit-2026-12-26`) — **released** at 2026-12-26 11:56 UTC (15:26 Tehran) with closing note.
AI token balance on panel: **۹۰۰ (unchanged, 0 AI tokens spent; no «ویرایش هوشمند» AI action used)**.
Reserved window respected: panel writes only at 14:47–15:26 (no writes 14:32–14:47 or before 14:32).

## Counts
- Items in batch: **8**
- Submitted to review (**در حال بررسی**): **7**
  - DKP-23275816, DKP-23556095, DKP-23270991, DKP-23274209, DKP-23256742, DKP-23519843, DKP-23168460
- Held (**no change saved**; still «نیاز به ویرایش»): **1** — DKP-23276341
- Every submission showed toast «ویرایش با موفقیت انجام شد.» and the product list (filtered search) then showed «در حال بررسی» for that DKP.

## Per-DKP outcomes

### 1) DKP-23276341 (pid 19174430, stock 6) — **HOLD**
- Rejection read: only step «دسته‌بندی» is red. Panel suggested category «آویز زنانه و مردانه» (9544) via the official «انتخاب دسته بندی پیشنهادی» button.
- After selecting suggested category locally (not saved): «اطلاعات کلی» requires re-filling brand/type/division/general-mefa/etc. for the new category, and the attributes step needs **«ابعاد تقریبی پلاک»** which is not available from sourced data:
  - Basalam attrs for pid 19174430: **none**; description: «گردنبند طرح عاج فیل»; weight_g 10, packaging 400 g; title «آویز عاج فیل مدل سبز گردنبند عاج فیل».
  - Source photos 3977/3978/3979 show a pen beside the pendant for scale but give **no numeric dimension** (nothing in canonical DB/raw payload).
- Per brief: no dimension guessing, no partial save → **held with no write** (list still shows «نیاز به ویرایش», category still «گردنبند زنانه»).

### 2) DKP-23256742 (pid 14406788, stock 48) — **submitted**
- Rejection read: banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-23564692»; title (عنوان) red (model/plan/code missing), main photo red (background specks / low quality / jagged cutout).
- **Duplicate inspection of dkp-23564692**: live page is «سنگ زینتی یاقوت مدل دونه اناری افریقایی 8 فول گرید کد 110005» (فروشنده جواهرات سورنا) — all 5 gallery photos are red ruby stones; not in canonical DB, no duplicate_cases. Our item is transparent quartz (Basalam photo 673, two clear crystals). **Conclusion: NOT a duplicate** — the rejection is a wrong-photo-link flag on the old white cutout; fixed by replacing the main photo (no duplicate recorded; `duplicate_cases` has no row for this pid).
- Title set: «سنگ زینتی کریستال کوارتز تراش باگت کد 14406788».
- Main photo replaced with `new/14406788_main.jpg` (polygon-masked cutout of the right crystal from the 2532² Basalam original 673; old 2000² upscaled cutout deleted; album photo IMG_18718223 kept).
- Result: «در حال بررسی».

### 3) DKP-23274209 (pid 17446928, stock 11) — **submitted**
- Rejection read: only «عکس» red — main IMG_18719286: lighting changed color, low quality, jagged cutout.
- Main replaced with `new/17446928_main.jpg` (ellipse-fit cutout from Basalam original 2229, 2962², single green cat's-eye cabochon). Old main deleted; 2 album photos kept.
- Result: «در حال بررسی».

### 4) DKP-23275816 (pid 15424620, stock 6) — **submitted**
- Rejection read: banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-19536581» (ruby item — same layout false-positive; our product is yellow synthetic opal); main IMG_18031408 low quality + jagged cutout; album IMG_18031409 & IMG_18031410 «فروش کالا با طرح‌های مختلف مجاز نیست…».
- Main replaced with `new/15424620_main.jpg` (ellipse-fit cutout from Basalam original 1214, 2592²).
- Deleted IMG_18031408, IMG_18031409, IMG_18031410 (rejected: old main + two multi-design group photos).
- Wizard requires ≥2 photos, so added album `new/15424620_album.jpg` = same chosen opal on cleaned light-gray background (natural context from 1214, other stones removed).
- Result: «در حال بررسی».

### 5) DKP-23519843 (pid 19269183, stock 9) — **submitted**
- Rejection read: banner links sample https://www.digikala.com/product/dkp-23095953 (heart pendant, vertical on white); main IMG_17804867: extra objects, wrong layout vs sample, shadow around product; album IMG_17804868: «مغایر با شئونات اسلامی … حذف شود».
- Main replaced with `new/19269183_main.jpg`: cutout of the bronze talisman tube from Basalam original 4079 (2845²), shadow band removed (SAT scan + smoothing), rotated 24.4° to **vertical, centered** on pure white 1200² per sample.
- Deleted IMG_17804867 and IMG_17804868; added album `new/19269183_album.jpg` (second angle from Basalam 4080: same tube on its cord, 999² crop, white letterbox 1200²).
- Result: «در حال بررسی».

### 6) DKP-23168460 (pid 17319679, stock 10) — **submitted**
- Rejection read: title red «برند درج‌شده روی کالا یا بسته‌بندی، باید در عنوان فارسی نیز ذکر گردد»; main IMG_16349585 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود»; album IMG_16349588 «باتوجه به اینکه در عنوان کالا برند نوشته شده, تصویری از برند در آلبوم بارگذاری شود».
- No brand evidence exists for this Basalam product (pid 17319679: title «دستبند رزکوارتز سایز 8 طبیعی و معدنی کشویی», attrs جنس سنگ رز کوارتز / سایز فیری / مناسب بانوان و آقایان, description «دستبند هفت سنگ مدل رز کوارتز»; photos show no brand mark/packaging; no brand-name photo exists for the album requirement).
- Action: changed brand field in «اطلاعات کلی» from «مهر و ماه» → **متفرقه**; title set «دستبند رز کوارتز مدل RQ60» (matches nature+model, no brand claim); main replaced with `new/17319679_main.jpg` (the existing 2000² DK main, background gray stains/smudges cleaned to pure white, beads untouched); deleted rejected album IMG_16349588 (brand-image requirement no longer applies without brand in title).
- Result: «در حال بررسی» (list shows brand متفرقه, title دستبند رز کوارتز مدل RQ60).

### 7) DKP-23270991 (pid 19639672, stock 943) — **submitted**
- Rejection read: only «عکس» red — main IMG_18719461: lighting changed color; «عکس موجود با محصول ذکر شده در عنوان مغایرت دارد»; jagged cutout. (Old title «ریسه سنگ زینتی چشم گربه متفرقه مدل g75» + old description described a 15×15×15 cm / 100 g garland — wrong for a single 6×8 cabochon.)
- Title set: «سنگ زینتی چشم گربه قهوه‌ای مدل g75».
- Description rewritten (198 chars, ≥150 required) to match Basalam description/attrs (cat's-eye optical band, polished surface, suitable for jewelry).
- Main replaced with `new/19639672_main.jpg` (ellipse-fit cutout from Basalam original 4300, 2804², leftmost brown cat's-eye stone). Old main deleted; album IMG_18719462 kept.
- Result: «در حال بررسی».

### 8) DKP-23556095 (pid 19639246, stock 10) — **submitted**
- Rejection read: banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-19536581»; main IMG_18031874 lighting/color + jagged cutout.
- Main replaced with `new/19639246_main.jpg` (ellipse-fit cutout from Basalam original 4291, 2750², top-right wood-jasper stone). Old main deleted; albums IMG_18031875/76 kept.
- Result: «در حال بررسی».

## Technical notes
- Edit wizard is SPA/client-state only: changes accumulate in page state; the only server write is «ذخیره و خروج» → confirm modal «تایید و خروج» (before that nothing persists; reload discards). Each item was completed in one continuous session.
- Upload retry: first upload attempt after each fresh page load sometimes returned toast «مشکلی پیش آمده است»; repeating the same upload succeeded.
- Main-photo change path used: «افزودن» (upload) → «ویرایش هوشمند» dialog → «انتخاب به عنوان عکس اصلی» (non-AI option, no tokens) → «بستن» → delete previous photo via ⋮ → «حذف».
- Photo library requires ≥2 valid photos on submit («لطفا حداقل دو عکس انتخاب کنید»); invalid-flagged photos block submit («لطفا ابتدا ایرادات عکس را رفع کنید») and were deleted where rejected.
- Field typing on the React form occasionally dropped a character; all titles/descriptions were verified after typing (description built in verified appended chunks) and corrected before submit.
- New photos are high-res local cutouts built from the original Basalam files (`basalam_photos.original_url`, 2500–3000 px; previously used 800 px copies caused «کیفیت پایین/دندانه‌دار» rejects). Files: `batch395/new/` (`14406788_main.jpg`, `15424620_main.jpg`, `15424620_album.jpg`, `17446928_main.jpg`, `19269183_main.jpg`, `19269183_album.jpg`, `19639672_main.jpg`, `19639246_main.jpg`, `17319679_main.jpg`); comparison/preview material in `batch395/check/`; originals in `batch395/orig/`; earlier prepared files untouched in `batch395/prepared/` and `batch395/sources/`.
- Turso writes: only `UPDATE account_claims SET released_at=datetime('now'), note=note||' | …' WHERE id=463` (1 row).

## Left for follow-up
- DKP-23276341: needs seller-provided «ابعاد تقریبی پلاک» (pendant dimensions) — then category switch to 9544 + basic-info refill + attribute fill can be done in one pass.
- DKP-23168460 brand decision (مهر و ماه → متفرقه): taken because no brand mark exists in Basalam data/photos and no brand-board photo was available for the album requirement; if the store actually owns brand «مهر و ماه» proof, the opposite fix would need a brand photo in album.

<!-- REASONS-REVIEW-4b5d6ca START -->

## بازبینی دلایل رد — طبقه‌بندی ۶۳ کدی `REASON_TAXONOMY` (۲۰۲۶-۱۲-۲۸، commit `4b5d6ca`)

- دامنه: ۸ کالای پوشهٔ `batch395` (ردیف ادعا `account_claims.id=463`، `batch_no=395`).
- منبع طبقه‌بندی: `digikala/ENUMS.md` و `digikala/registration_log.py` در `lakhossein/Sangstone_bot@4b5d6ca` (۶۳ مقدار `registration_reason`؛ گروه با `reason_group()`).
- هر ردیف جدول یک دلیل جداست (کالای چندان‌دلیلی چند ردیف دارد). متن ستون «متن دلیل» عین متن ثبت‌شده در همین گزارش است؛ هرجا پنل متن کامل را داشت، همان متن پنل نقل شده و کد عددی پنل در ستون «کد پنل» آمده است. کد نمونهٔ کارشناس (`dkp-...`) در ستون «نمونه» حفظ شده است.
- `unknown` فقط برای دلایلی است که متنشان هنوز خوانده نشده است؛ `other` در این پوشه به کار نرفته است (هیچ متن خوانده‌شده‌ای طبقه‌بندی‌نشده نماند).
- ستون «وضعیت نهایی ۲۸ دسامبر» از پیمایش صبحگاهی فقط‌خواندنی ۲۸ دسامبر ۲۰۲۶ است (`handoffs/☀️-پیمایش-صبحگاهی-سنگستوون/work/morning_check_2026-12-28.md`).

| # | DKP | pid | مرحله | گام / عکس | کد پنل | کد ۶۳گانه (گروه) | متن دلیل — عین ثبت‌شده | نمونه dkp | وضعیت نهایی ۲۸ دسامبر |
|---|---|---|---|---|---|---|---|---|---|
| 1 | DKP-23276341 | 19174430 | رد اولیه | step_category | — | `category` (non_photo) | فقط مرحلهٔ «دسته‌بندی» قرمز است؛ پنل دستهٔ «آویز زنانه و مردانه» (9544) را پیشنهاد داد (Rejection read: only step «دسته‌بندی» is red. Panel suggested category «آویز زنانه و مردانه» (9544)). | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 2 | DKP-23256742 | 14406788 | رد اولیه | step_image | — | `photo_reference_link` (photo) | banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-23564692» | dkp-23564692 | نیازمند ویرایش (برگشتی از بررسی) |
| 3 | DKP-23256742 | 14406788 | رد اولیه | step_title | — | `title_format` (non_photo) | title (عنوان) red (model/plan/code missing) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 4 | DKP-23256742 | 14406788 | رد اولیه | step_image | — | `photo_background` (photo) | main photo red (background specks) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 5 | DKP-23256742 | 14406788 | رد اولیه | step_image | — | `photo_quality` (photo) | main photo red (low quality) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 6 | DKP-23256742 | 14406788 | رد اولیه | step_image | — | `photo_halo_edge` (photo) | main photo red (jagged cutout) | — | نیازمند ویرایش (برگشتی از بررسی) |
| 7 | DKP-23256742 | 14406788 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 8 | DKP-23274209 | 17446928 | رد اولیه | step_image / main IMG_18719286 | — | `photo_lighting_color` (photo) | only «عکس» red — main IMG_18719286: lighting changed color | — | نیازمند ویرایش (برگشتی از بررسی) |
| 9 | DKP-23274209 | 17446928 | رد اولیه | step_image / main IMG_18719286 | — | `photo_quality` (photo) | main IMG_18719286: low quality | — | نیازمند ویرایش (برگشتی از بررسی) |
| 10 | DKP-23274209 | 17446928 | رد اولیه | step_image / main IMG_18719286 | — | `photo_halo_edge` (photo) | main IMG_18719286: jagged cutout | — | نیازمند ویرایش (برگشتی از بررسی) |
| 11 | DKP-23274209 | 17446928 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 12 | DKP-23275816 | 15424620 | رد اولیه | step_image | — | `photo_reference_link` (photo) | banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-19536581» | dkp-19536581 | نیازمند ویرایش (برگشتی از بررسی) |
| 13 | DKP-23275816 | 15424620 | رد اولیه | step_image / main IMG_18031408 | — | `photo_quality` (photo) | main IMG_18031408 low quality | — | نیازمند ویرایش (برگشتی از بررسی) |
| 14 | DKP-23275816 | 15424620 | رد اولیه | step_image / main IMG_18031408 | — | `photo_halo_edge` (photo) | main IMG_18031408 jagged cutout | — | نیازمند ویرایش (برگشتی از بررسی) |
| 15 | DKP-23275816 | 15424620 | رد اولیه | step_image / album IMG_18031409، IMG_18031410 | — | `photo_album_mismatch` (photo) | album IMG_18031409 & IMG_18031410 «فروش کالا با طرح‌های مختلف مجاز نیست…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 16 | DKP-23275816 | 15424620 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 17 | DKP-23519843 | 19269183 | رد اولیه | step_image | — | `photo_reference_link` (photo) | banner links sample https://www.digikala.com/product/dkp-23095953 | dkp-23095953 | حذف‌شدهٔ ممیزی |
| 18 | DKP-23519843 | 19269183 | رد اولیه | step_image / main IMG_17804867 | — | `photo_extra_object` (photo) | main IMG_17804867: extra objects | — | حذف‌شدهٔ ممیزی |
| 19 | DKP-23519843 | 19269183 | رد اولیه | step_image / main IMG_17804867 | — | `photo_occupancy` (photo) | main IMG_17804867: wrong layout vs sample | — | حذف‌شدهٔ ممیزی |
| 20 | DKP-23519843 | 19269183 | رد اولیه | step_image / main IMG_17804867 | — | `photo_shadow` (photo) | main IMG_17804867: shadow around product | — | حذف‌شدهٔ ممیزی |
| 21 | DKP-23519843 | 19269183 | رد اولیه | step_image / album IMG_17804868 | — | `moderation_policy` (moderation) | album IMG_17804868: «مغایر با شئونات اسلامی … حذف شود» | — | حذف‌شدهٔ ممیزی |
| 22 | DKP-23519843 | 19269183 | حذف ممیزی — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | کالا توسط ممیزی حذف شد (panel_status=deleted، moderation_status=removed)؛ متن دلیل حذف خوانده نشده است. | — | حذف‌شدهٔ ممیزی |
| 23 | DKP-23168460 | 17319679 | رد اولیه | step_title | — | `brand` (non_photo) | title red «برند درج‌شده روی کالا یا بسته‌بندی، باید در عنوان فارسی نیز ذکر گردد» | — | تأییدشده |
| 24 | DKP-23168460 | 17319679 | رد اولیه | step_image / main IMG_16349585 | — | `photo_background` (photo) | main IMG_16349585 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود» | — | تأییدشده |
| 25 | DKP-23168460 | 17319679 | رد اولیه | step_image / album IMG_16349588 | — | `brand` (non_photo) | album IMG_16349588 «باتوجه به اینکه در عنوان کالا برند نوشته شده, تصویری از برند در آلبوم بارگذاری شود» | — | تأییدشده |
| 26 | DKP-23270991 | 19639672 | رد اولیه | step_image / main IMG_18719461 | — | `photo_lighting_color` (photo) | only «عکس» red — main IMG_18719461: lighting changed color | — | تأییدشده |
| 27 | DKP-23270991 | 19639672 | رد اولیه | step_image / main IMG_18719461 | — | `photo_wrong_product` (photo) | «عکس موجود با محصول ذکر شده در عنوان مغایرت دارد» | — | تأییدشده |
| 28 | DKP-23270991 | 19639672 | رد اولیه | step_image / main IMG_18719461 | — | `photo_halo_edge` (photo) | main IMG_18719461: jagged cutout | — | تأییدشده |
| 29 | DKP-23556095 | 19639246 | رد اولیه | step_image | — | `photo_reference_link` (photo) | banner «لینک برای عکس اصلی است: https://www.digikala.com/product/dkp-19536581» | dkp-19536581 | نیازمند ویرایش (برگشتی از بررسی) |
| 30 | DKP-23556095 | 19639246 | رد اولیه | step_image / main IMG_18031874 | — | `photo_lighting_color` (photo) | main IMG_18031874 lighting/color | — | نیازمند ویرایش (برگشتی از بررسی) |
| 31 | DKP-23556095 | 19639246 | رد اولیه | step_image / main IMG_18031874 | — | `photo_halo_edge` (photo) | main IMG_18031874 jagged cutout | — | نیازمند ویرایش (برگشتی از بررسی) |
| 32 | DKP-23556095 | 19639246 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |

**جمع پوشه:** 8 کالا، 32 ردیف دلیل (27 خوانده‌شده + 5 `unknown`).
**توزیع کدها:** `photo_halo_edge`×5، `unknown`×5، `photo_reference_link`×4، `photo_quality`×3، `photo_lighting_color`×3، `photo_background`×2، `brand`×2، `category`×1، `title_format`×1، `photo_album_mismatch`×1، `photo_extra_object`×1، `photo_occupancy`×1، `photo_shadow`×1، `moderation_policy`×1، `photo_wrong_product`×1.
**موارد `unknown` (متن دلیل خوانده نشده):** DKP-23256742، DKP-23274209، DKP-23275816، DKP-23519843، DKP-23556095

فایل ساخت‌یافتهٔ همین ردیف‌ها (همهٔ دسته‌ها): `work/pickle-javad-reasons-review/reasons.json` و `reasons.csv`؛ خلاصه: `work/pickle-javad-reasons-review/REVIEW-SUMMARY.md`.

<!-- REASONS-REVIEW-4b5d6ca END -->
