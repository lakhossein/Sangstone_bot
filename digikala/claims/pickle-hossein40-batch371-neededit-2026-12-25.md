# Batch 371 — `pickle-hossein40` (`needs_edit` live panel pass)

- **Account**: `pickle-hossein40`
- **Claim key**: `pickle-hossein40-batch371-neededit-2026-12-25`
- **Turso `account_claims` row**: `432` (batch `371`)
- **Date**: `2026-12-25` (Asia/Tehran)
- **AI tokens spent**: `0` (balance remained `900` throughout)
- **Result summary**: **3/6 fixed & submitted** (`ویرایش با موفقیت انجام شد.`), **3/6 held cleanly** due to **item-count mismatch** or **album/photo identity mismatch** (no misleading photos uploaded).

> **Purpose for image/content scoring algorithm:** Verbatim rejections copied from the live Digikala seller panel (`seller.digikala.com/pwa/product/edit/<id>`). All 6 items originally scored **0.952–0.986** on Basalam photo quality (`acceptable=1`), yet 3 still failed because of **count mismatch** (`تعداد در عکس != تعداد فروش`) — proving that visual quality score alone misses unit/count validation.

---

## Summary Table

| # | DKP | Model | Basalam PID | Basalam Photo Score | Failed Step | Status | Uploaded / New Main Image | Old Rejected Image Deleted |
|---|-----|-------|-------------|---------------------|-------------|--------|---------------------------|----------------------------|
| 1 | `DKP-23181574` | Goldstone 10mm | `34631906` | `0.986` | `step_image` | **SUBMITTED** | `IMG_18633586` (`CLEAN_DKP-23181574.jpg`) | `IMG_18037642` |
| 2 | `DKP-23178218` | Lapis 10mm | `38492500` | `0.979` | `step_image` | **SUBMITTED** | `IMG_18633659` (`CLEAN_DKP-23178218.jpg`) | `IMG_17870790` |
| 3 | `DKP-23178224` | `AS01` (2-pack) | `12653869` | `0.962` | `step_image` | **SUBMITTED** | `IMG_18633820` (`CLEAN_DKP-23178224_v2.jpg`) | `IMG_18633771` |
| 4 | `DKP-23179970` | `LB8` (1 pc) | `27436549` | `0.952` | `step_image` | **HELD** | — (count mismatch) | — |
| 5 | `DKP-23181168` | `BST02` (10-pack) | `18786683` | `0.970` | `step_image` | **HELD** | — (count mismatch) | — |
| 6 | `DKP-23567904` | `MG18501` (1 pc) | `16488284` | `0.956` | `step_image` | **HELD** | — (album mismatch + dup photo with `MG015`) | — |

---

## Verbatim Reviewer Feedback & Fixes

### 1. `DKP-23181574` — تک‌مهره سنتتیک دلربا سرمه‌ای شایندار ۱۰ میل · `pid=34631906`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Rejected image**: `IMG_18037642`
- **Verbatim feedback**: `نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید.`
- **Action taken**: Selected studio white-bg `pos3.jpg` (`1000x1000`, natural deep navy sparkle, no hand), cleaned near-white background to `#FFFFFF` onto `1200x1200` (`CLEAN_DKP-23181574.jpg`, `fg=0.234`, `border_white=1.000`). Uploaded as `IMG_18633586`, promoted to main, deleted `IMG_18037642`, submitted.

### 2. `DKP-23178218` — مهره تک لاجورد افغان ۱۰ میل · `pid=38492500`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Rejected image**: `IMG_17870790`
- **Verbatim feedback**: `نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید.`
- **Action taken**: Selected pure white-bg `pos6.jpg` (`800x800`, true natural Afghan lapis color, no dark background / no color cast), upscaled cleanly onto `1200x1200` (`CLEAN_DKP-23178218.jpg`, `fg=0.235`, `border_white=1.000`). Uploaded as `IMG_18633659`, promoted to main, deleted `IMG_17870790`, submitted.

### 3. `DKP-23178224` — میخ گوشواره عصایی استیل آبکاری نقره `AS01` (بسته ۲ عددی) · `pid=12653869`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Rejected image**: `IMG_18633771`
- **Verbatim feedback**: `در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود.`
- **Action taken**: Cropped strictly the **2 clean silver hooks** at the bottom of `pos2.jpg` (matching `بسته 2 عددی` exactly!), applied smooth local illumination flattening so the background is completely seamless pure `#FFFFFF` with zero shadow box (`CLEAN_DKP-23178224_v2.jpg`, `1200x1200`, `fg=0.072`). Uploaded as `IMG_18633820`, promoted to main, deleted `IMG_18633771`, submitted.
- **Algorithm note**: **Illumination flattening** (`divide-by-dilated-background`) removes subtle shadow boxes around metallic jewelry far better than global luminance thresholding.

### 4. `DKP-23179970` — مهره زینتی لابرادوریت سایز ۸ `LB8` (`unit_quantity=1`) · `pid=27436549` — **HELD**
- **Status**: **HELD** (not submitted)
- **Rejected image**: `IMG_15379693`
- **Verbatim feedback**:
  - `پس‌زمینه عکس اصلی یکدست نیست. لطفاً پس‌زمینه را به‌گونه‌ای ویرایش کنید که کاملاً یکنواخت و بدون سایه‌روشن باشد.`
  - `تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. لطفاً بازبینی شود.`
- **Why held**: Basalam sells `unit_quantity=1.0` (`مهره تکی`), while gallery photos (`pos2.jpg`, etc.) show a full bead strand (~40 beads). Uploading a strand photo would trigger the exact same count-mismatch rejection.

### 5. `DKP-23181168` — بست عینک متفرقه `BST02` (۱۰ عددی) · `pid=18786683` — **HELD**
- **Status**: **HELD** (not submitted)
- **Rejected image**: `IMG_15377892`
- **Verbatim feedback**:
  - `با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت، عکس کالا را اصلاح کنید.`
  - `بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. لطفاً دوربری عکس را با دقت بیشتری انجام دهید تا کالا به‌طور کامل قابل مشاهده باشد.`
  - `در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد.`
- **Why held**: Basalam listing sells **10 pcs** (`unit_quantity=10.0`), while the cleanest studio photo `pos4.jpg` shows **6 pcs** (3×2 grid). Needs a verified 10-piece photo or unit-count decision.

### 6. `DKP-23567904` — مهره زمرد سبز تراش جواهری سایز ۶ `MG18501` (`unit_quantity=1`) · `pid=16488284` — **HELD**
- **Status**: **HELD** (not submitted)
- **Rejected images**:
  - `IMG_18111084` (main):
    - `نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. لطفاً عکس را ویرایش کنید.`
    - `کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید.`
  - `IMG_18111085` (album):
    - `کالای نمایش‌داده‌شده در تصاویر آلبوم با عکس اصلی متفاوت است. لطفاً عکسی هماهنگ با عکس اصلی جایگزین کنید.`
- **Why held**: `pos2.jpg` (`3000x3000`) is **pixel-identical** to `DKP-23533208` (`MG015`, Batch 370) showing ~40 loose beads while selling 1 bead, AND the album image itself is flagged as inconsistent with the main image. Needs duplicate/source verification with `MG015`.

---

## Key Algorithm Takeaways from Batch 371
1. **High visual photo score (`0.95–0.98`) does NOT prevent count-mismatch rejections**: Cross-check visible object count in main photo vs `unit_quantity` / Persian title (`2-pack`, `10-pack`, `1 pc`).
2. **Same-supplier photo reuse across DKPs**: `MG18501` (`DKP-23567904`) and `MG015` (`DKP-23533208`) share the exact same `pos2.jpg` pile photo; a perceptual-hash duplicate detector should flag cross-DKP image collisions.
3. **Illumination flattening beats global thresholding** for removing soft shadows around silver/metallic findings (`AS01`).
4. **Album consistency check**: Digikala reviewers reject album photos (`IMG_18111085`) that don't match the main photo's product/color/layout.
