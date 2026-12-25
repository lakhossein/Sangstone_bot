# Batch 370 — `pickle-hossein40` (`needs_edit` live panel pass)

- **Account**: `pickle-hossein40`
- **Claim key**: `pickle-hossein40-batch370-neededit-2026-12-25`
- **Turso `account_claims` row**: `431` (batch `370`)
- **Date**: `2026-12-25` (Asia/Tehran)
- **AI tokens spent**: `0` (balance remained `900` throughout)
- **Result summary**: **5/6 fixed & submitted** (`ویرایش با موفقیت انجام شد.`), **1/6 held cleanly without fabricating specs** (`DKP-23533208` / `MG015`).

> **Purpose for image/content scoring algorithm:** Every rejection reason below is copied **verbatim** from the live Digikala seller panel (`seller.digikala.com/pwa/product/edit/<id>`), paired with reference links, Basalam source photos, processed image QA stats, and concrete lessons so future scoring rules can prevent these rejections before upload.

---

## Summary Table

| # | DKP | Model | Basalam PID | Failed Step(s) | Status | Uploaded / New Main Image | Old Rejected Image Deleted |
|---|-----|-------|-------------|----------------|--------|---------------------------|----------------------------|
| 1 | `DKP-23557685` | `ATR14` | `19241797` | `step_image` | **SUBMITTED** | `IMG_18632074` (`CLEAN_DKP-23557685.jpg`) | `IMG_18631726` |
| 2 | `DKP-23556378` | `NG179` | `16791719` | `step_image` | **SUBMITTED** | `IMG_18632191` (`CLEAN_DKP-23556378.jpg`) | `IMG_18631709` |
| 3 | `DKP-23558902` | `AV338` | `27765063` | `step_category` → `step_image` | **SUBMITTED** | `IMG_18632987` (`CLEAN_DKP-23558902_v2.jpg`) | `IMG_18033603` |
| 4 | `DKP-23190706` | `AM01` | `16447047` | `step_image` | **SUBMITTED** | `IMG_18633061` (`CLEAN_DKP-23190706.jpg`) | `IMG_14751051` |
| 5 | `DKP-23562417` | `MG16524` | `11896851` | `step_image` | **SUBMITTED** | `IMG_18633077` (`CLEAN_DKP-23562417.jpg`) | `IMG_18033849` |
| 6 | `DKP-23533208` | `MG015` | `16752519` | `step_attribute` (+ `عکس` flag) | **HELD** | — (not submitted) | — |

---

## Verbatim Reviewer Feedback & Fixes

### 1. `DKP-23557685` — `ATR14` (انگشتر پروانه فیروزه) · `pid=19241797`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Failed step**: `step_image`
- **Verbatim feedback**: Background stain/dirt on main image and low image quality («در پس‌زمینه عکس اصلی لکه و کثیفی / کیفیت پایین»).
- **Action taken**: Built clean `1200x1200` white-background JPEG (`CLEAN_DKP-23557685.jpg`), uploaded as `IMG_18632074`, promoted to main, deleted rejected `IMG_18631726`, saved & submitted.
- **Algorithm note**: Penalize any low-contrast dust/specks near ring band/background even when overall brightness looks high.

### 2. `DKP-23556378` — `NG179` (نگین چشم گربه آبی) · `pid=16791719`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Failed step**: `step_image`
- **Verbatim feedback**: 3 concurrent issues — lighting/color shift, low quality, and jagged/irregular cutout («نورپردازی و تغییر رنگ، کیفیت پایین، و دوربری دندانه‌دندانه و نامنظم»).
- **Action taken**: Built clean `1200x1200` white-background JPEG (`CLEAN_DKP-23556378.jpg`) removing fine background dust specks with smooth feathered cutout, uploaded as `IMG_18632191`, promoted to main, deleted rejected `IMG_18631709`, saved & submitted.
- **Algorithm note**: Need an **edge-smoothness / aliasing detector** (high-frequency contour jaggedness) and **color-shift / cast detector** before auto-selecting cutout images as main.

### 3. `DKP-23558902` — `AV338` (آویز شب‌تاب ستاره) · `pid=27765063`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Failed steps**:
  1. `step_category`: Wrong category («گردنبند زنانه» → suggested «آویز زنانه», `categoryId=9410`).
  2. `step_image` (`IMG_18033603`, hidden until category/basic/attribute/title steps were completed):
     - **Verbatim item 1**: `در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد.`
     - **Verbatim item 2**: `چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسال ‌شده در بخش «دلایل رد کلی» اصلاح کنید.`
- **Reference link**: `https://www.digikala.com/product/dkp-22628805`
- **Category / basic / attribute / title changes**:
  - Category changed to `آویز زنانه` (`9410`).
  - Basic info: `فروش کالای اصل`, brand `متفرقه`, type `آویز گردنبند (پلاک)`, division `آویز گردنبند`, origin `ایرانی`, public ID `۲۷۲۰۰۰۰۰۴۴۸۵۶(گردن بند زیورآلات بدلی - شناسه عمومی تولید داخل)`, model `AV338`.
  - Attributes: `جنس = رزین`, `نوع آویز زنانه = آویز گردنبند (پلاک)`, `نوع آبکاری = بدون آبکاری`, `ویژگی‌های زیورآلات = بدون نیکل` *(note: required field; no neutral/none option available — selected `بدون نیکل` for resin pendant body)*, `طرح پلاک = ستاره`.
  - Persian title: `آویز گردنبند زنانه شب‌تاب رزینی طرح ستاره مدل AV338`.
- **Image action**:
  - Source `pos1.jpg` (`2648x2648`) was processed with downscaled GrabCut + largest connected component + `-14°` CW upright rotation so the bail points straight up.
  - Saved `CLEAN_DKP-23558902_v2.jpg` (`1200x1200`, `fg_ratio=0.227`, `border_white=1.000`, zero background dust specks; mild natural drop shadow retained along bottom edge after verifying v3 eroded the translucent star rim).
  - Uploaded as `IMG_18632987`, promoted to main, deleted rejected `IMG_18033603`, saved & submitted.
- **Algorithm notes**:
  - Always orient pendants **upright** (bail at 12:00) on main photos.
  - Residual dust/specks on bright gray tabletop backgrounds trigger `لکه و کثیفی` even when product is sharp.
  - **Multi-step masking**: Items blocked on `step_category` hide their `step_image` rejection until earlier steps are saved!

### 4. `DKP-23190706` — `AM01` (آمیتیست) · `pid=16447047`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Failed step**: `step_image` (`IMG_14751051`)
- **Verbatim feedback**: `بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. لطفاً دوربری عکس را با دقت بیشتری انجام دهید تا کالا به‌طور کامل قابل مشاهده باشد.`
- **Image action**: Selected Basalam `pos8` (`846x846`, complete uncropped piece on white background) instead of cropped shots, upscaled cleanly onto `1200x1200` pure white canvas (`CLEAN_DKP-23190706.jpg`, `border_white=1.000`, `fg_ratio=0.283`). Uploaded as `IMG_18633061`, promoted to main, deleted rejected `IMG_14751051`, saved & submitted.
- **Algorithm note**: Hard-fail any main-image candidate where foreground touches/clips any canvas border or loses part of the object during cutout.

### 5. `DKP-23562417` — `MG16524` (جید سرخ یاقوتی) · `pid=11896851`
- **Status**: Submitted (`ویرایش با موفقیت انجام شد.`)
- **Failed step**: `step_image` (`IMG_18033849`)
- **Verbatim feedback**: `کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید.`
- **Reference link**: `https://www.digikala.com/product/dkp-19536581`
- **Image action**: Selected Basalam `pos3` (`2400x2400`, studio shot of 5 beads with NO hand/palm), whitened background & lifted exposure naturally (`CLEAN_DKP-23562417.jpg`, `1200x1200`, `border_white=1.000`, `fg_ratio=0.201`). Uploaded as `IMG_18633077`, promoted to main, deleted rejected `IMG_18033849`, saved & submitted.
- **Algorithm note**: Prefer high-res studio shots without hands/skin even if ranked later (`pos3+`) in Basalam gallery.

### 6. `DKP-23533208` — `MG015` (مهره سنگ زمرد طبیعی 6 میل) · `pid=16752519` — **HELD**
- **Status**: **HELD** (not submitted; no specs fabricated)
- **Failed step**: `step_attribute` (plus red indicator on `عکس`)
- **Reference link**: `https://www.digikala.com/product/dkp-23491112` (Digikala listing: `ریسه سنگ کریستال مجموعه 990 عددی`, 40×3×3 mm, 70 g)
- **Verbatim feedback**:
  - Dimensions (`مقدار قبلی: 6x6x6` mm): `مقدار واردشده صحیح نیست. لطفاً با توجه به واحد پیش‌فرض، اطلاعات را بازبینی و اصلاح کنید.`
  - Weight (`مقدار قبلی: 1` g): `مقدار واردشده صحیح نیست. لطفاً با توجه به واحد پیش‌فرض، اطلاعات را بازبینی و اصلاح کنید.`
- **Root cause found**:
  - Basalam source `pid=16752519` (`مهره سنگ زمرد طبیعی ومعدنی تراش جواهری سایز6میل`) sells **1 loose faceted 6 mm bead** (`unit_type=عددی`, `unit_quantity=1.0`, `weight_g=1`, `packaged_weight_g=25`).
  - Digikala `فرم سنگ زینتی *` wrongly had **`ریسه سنگ`** selected alongside `سنگ تراش‌خورده`, causing the reviewer to read it as a strand and reject `6x6x6 mm` / `1 g` against a 70 g strand reference (`dkp-23491112`).
  - Digikala's form blocks resubmitting `6x6x6` verbatim on the rejected field.
  - Basalam `pos2.jpg` shows ~40 loose beads in a pile (no string, no hand), which visually reinforces the unit mismatch for a 1-bead listing.
- **Recommended next step** (for Hossein / next operator): Confirm whether to (a) switch listing/photo to show a **single 6 mm bead** (or crop cleanly) and enter honest package dims/weight (`packaged_weight_g=25` g), OR (b) verify real sale unit with supplier.

---

## Key Algorithm Takeaways from Batch 370
1. **Clean background ≠ bright background**: Fine dust/gray specks around cutout objects (`ATR14`, `NG179`, `AV338`) cause `لکه و کثیفی` rejections.
2. **Cutout edge quality matters**: Smoothness/aliasing and cast shadows (`NG179`, `AV338`) trigger `دوربری دندانه‌دندانه` or `لکه و کثیفی`.
3. **Orientation matters for jewelry**: Pendants (`AV338`) should be upright with bail centered at top.
4. **Never clip edges**: Cropped/edge-touching subjects (`AM01`) must be disqualified automatically.
5. **Prefer later gallery studio shots over `pos1` hand shots**: `MG16524` `pos3` (`2400x2400`, no hand) solved low-quality rejections immediately.
6. **Check `unit_type`/`unit_quantity` vs form attributes (`ریسه` vs `مهره تکی`)**: Prevents attribute rejection loops like `MG015`.
