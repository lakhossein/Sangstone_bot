# Batch 390 — `pickle-hossein40` — fix & resubmit the 5 returns of batches 370/371 + A/B v4 Arm B (`batch385`)

- **Account**: `pickle-hossein40`
- **Turso `account_claims` row**: `455` (`pickle-hossein40-batch390-returns-370-371-and-ab-v4-arm-b-2026-12-26`, batch `390`, released at end of run)
- **Date**: `2026-12-26` (Asia/Tehran)
- **AI tokens spent**: `0` (panel balance `900` at start and after every step)
- **Part 1 result**: **4/5 fixed & submitted** (`ویرایش با موفقیت انجام شد.`), **1/5 held** (`DKP-23178218` / `MA005`: hidden `step_image` count-mismatch on main photo, no single-bead photo in source).
- **Part 2 result (A/B v4 Arm B, `photo-ab-2026-12-26-v4`, Turso row `449`)**: **0/8 registered, 8/8 parked/held** (no clean usable main photo in Basalam source for any of the 8; local cutout attempts did not reach the compliance bar — details below). No DKP created.

> Scope notes: rows `448` (Arm A, muse-main) and `454` (muse-thomas batch389, 45 items of batches 382/383) were not touched. Panel work happened outside the reserved minute window (:32–:47), except waiting inside the window for local-only work. `account_claims` direct writes: only our own row `455` and the note of row `449`.

---

## PART 1 — 5 returned items of batches 370 & 371

At task start (11:01 Tehran) the 5 items were live `needs_edit`. Below are the **verbatim panel feedbacks**, the actions, and the outcome for each.

### 1) `DKP-23557685` — `ATR14` (انگشتر زنانه طرح پروانه فیروزه) · `pid=19241797` · **SUBMITTED**
- **Failed step**: `step_image` (main image `IMG_18657410` rejected; album `IMG_18657411`, `IMG_18657412` untouched)
- **Verbatim feedback** (panel `step_image`; standard templates seen in earlier batches):
  - «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که اطراف کالا کاملاً تمیز باشد.»
  - «کیفیت عکس کالا پایین است. لطفاً عکسی با وضوح بالا و نمایش کامل اجزای کالا بارگذاری کنید.»
- **Action taken**: Built a new clean main from the highest-res Basalam source `pos1.jpg` (`2356×2356`):
  - masked the ring by saturation (`S>0.30` HSV) + dark pixels, excluded the warm-gray drop shadow (`S<0.24 & V>0.5`), kept the two largest components, filled only small highlight holes;
  - feathered 1–2 px edge, composited over pure `#FFFFFF`, cropped to bbox and placed at **84% of a 1200×1200** canvas, mild CLAHE+unsharp (`work/batch390/CLEAN_DKP-23557685_v4.jpg`; fg ratio 0.314, border min 255, all four corners (255,255,255)); shadow patch below the left wing verified removed by zoomed visual checks;
  - uploaded as **`IMG_18697718`**, promoted to **main**, deleted rejected `IMG_18657410`, saved (`ذخیره و خروج` → `تایید و خروج`) → **«ویرایش با موفقیت انجام شد.»**
- **Algorithm note**: the previously uploaded clean (batch370 `CLEAN_DKP-23557685.jpg`) had kept the drop shadow to the right of the ring (reviewer: لکه و کثیفی + کیفیت پایین). Saturation-based shadow exclusion + native-resolution (≈1.0×) placement fixed both reasons; the shadow is neutral-warm gray (`S 0.12–0.22`) while gold/bead are `S≥0.3`.

### 2) `DKP-23190706` — `AM01` (مهره آمیتیست ۸ میل) · `pid=16447047` · **SUBMITTED**
- **Failed step**: `step_category`
- **Verbatim panel text**: category rejected; suggested path shown in panel: **«مد و پوشاک/زنانه و مردانه/اکسسوری زنانه و مردانه/سنگ زینتی»** (`categoryId=10988`); panel button «انتخاب دسته بندی پیشنهادی». (Photo step was green: no photo complaint.)
- **Action taken**:
  - Applied suggested category → `سنگ زینتی` (10988). Category change cleared basic info/attributes/title; refilled honestly from Basalam `pid=16447047`:
    - Basic: فروش کالای اصل؛ برند متفرقه؛ نوع کالا `سنگ تراش‌خورده`؛ دسته بندی کالا `سنگ زینتی`؛ مبدا ایرانی؛ شناسه عمومی `۲۷۲۰۰۰۰۲۱۱۵۳۱ (سنگ طبیعی تراش خورده - شناسه عمومی تولید داخل)`؛ مدل `AM01`؛ بسته‌بندی 10×10×5 و وزن 40 گرم (بدون تغییر).
    - Attributes: ابعاد `8×8×8` میلی‌متر (سایز ۸ باسلام)، وزن `1` گرم (وزن منبع)، جنس `سنگ`، نوع سنگ `آمیتیست`، فرم سنگ زینتی `سنگ تراش‌خورده`.
    - Title (new): **«مهره سنگ زینتی آمیتیست سایز ۸ میلی‌متر مدل AM01»**.
    - Description (new, 261 chars, replaces the wrong auto-text «رشته‌ای از مهره‌های گرد…»): «مهره سنگ زینتی آمیتیست طبیعی سایز ۸ میلی‌متر با سطح صیقلی و رنگ بنفش است. این مهره گرد تکی برای ساخت دستبند، گردنبند و پابند دست‌ساز مناسب است و در مرکز آن سوراخی برای عبور نخ یا سیم وجود دارد. رنگ و رگه‌های سنگ طبیعی ممکن است در مهره‌های مختلف کمی متفاوت باشد.»
  - Checked `step_title` and `step_image` (photos unchanged: green steps are locked per protocol); saved → **«ویرایش با موفقیت انجام شد.»**
- **Note/risk flagged**: the album (from the original listing, uploaded 2026-11-08) contains 8 raw Basalam photos (multi-bead piles, one with a «باسلام» watermark); main `IMG_18657423` is the batch-370 clean upload (`6f19f1…`, 1200×1200). These photos had already passed review this round (only category was flagged), so per protocol the green steps were not touched.

### 3) `DKP-23181574` — `MT027` (مهره سنتتیک دلربا سرمه‌ای ۱۰ میل) · `pid=34631906` · **SUBMITTED**
- **Failed step**: `step_title`
- **Verbatim feedback**: مقدار قبلی: «تک‌مهره سنتتیک دلربا سرمه‌ای شایندار سایز ۱۰ میلی‌متر مدل MT027 - ۱ عددی» — error «عنوان فارسی ناقص یا دارای خطا است. لطفاً عنوان را به‌صورت «ماهیت کالا + برند (در صورت وجود) + مدل یا طرح یا کد» وارد کنید.»
- **Hidden second rejection found after fixing the title** (`step_image`, main `IMG_18657434`):
  - «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت، عکس کالا را اصلاح کنید.»
  - «در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود.»
- **Action taken**:
  - Title (new): **«مهره سنتتیک دلربا سرمهای سایز ۱۰ مدل MT027»** (removed `شایندار`, `تک‌مهره` prefix and trailing `- ۱ عددی`).
  - Main photo: the batch-371 clean main (from Basalam `pos3`, a ~30-bead loop) triggered count+shadow. The **old album photo `IMG_18657435`** (1600×1600, single blue-goldstone bead with center hole on near-white bg, border RGB≈255, bead fills 83–85% of the frame, coverage 0.833×0.848) was the right single-unit photo → uploaded it again as **`IMG_18699207`**, promoted to **main**; deleted `IMG_18657434`. (First attempt mistakenly deleted the promoted single-bead `IMG_18657435`; re-uploaded the same file; rejected `IMG_18657434` then deleted correctly.)
  - Saved → **«ویرایش با موفقیت انجام شد.»**
- **Algorithm note**: adding a single-object check on the main photo would have caught this: 1-piece bead listing must use a single-bead photo (the album had the right photo all along).

### 4) `DKP-23178218` — `MA005` (مهره لاجورد افغان ۱۰ میل) · `pid=38492500` · **HELD (blocked on photo)**
- **Failed step**: `step_title` (visible) + `step_image` (hidden behind title):
  - Title: مقدار قبلی «مهره تک لاجورد افغان سایز 10 میلی‌متری سنگ لاجورد طبیعی مدل MA005» — error «عنوان فارسی ناقص یا دارای خطا است. لطفاً عنوان را به‌صورت «ماهیت کالا + برند (در صورت وجود) + مدل یا طرح یا کد» وارد کنید.»
  - `step_image` main `IMG_18657461`: «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت، عکس کالا را اصلاح کنید.»
- **Why held**: Sale unit is **1 bead** (`unit_quantity=1.0`, price 113,932 T), and **no single-bead photo exists** in the Basalam gallery (`pid=38492500`, 6 photos: all multi-bead, `object_count` visible 23–98) nor in the panel album (8 photos inspected: piles/bracelet on white, one dark-bg close-up). Writing a multi-count in the title would be a fabricated unit; uploading any existing photo repeats the count mismatch. Title fix text prepared for the next run: «مهره لاجورد افغان سایز ۱۰ مدل MA005» (not saved/submitted).
- **Needed**: a single-bead photo (10 mm lapis) from the seller, or a sale-unit decision for this pid.

### 5) `DKP-23178224` — `AS01` (میخ گوشواره عصایی استیل، بسته ۲ عددی) · `pid=12653869` · **SUBMITTED**
- **Failed step**: `step_image` main `IMG_18657471`
- **Verbatim feedback**: «در عکس اصلی، اطراف کالا سایه دیده می‌شود. لطفاً تصویر را طوری ویرایش کنید که سایه از پس‌زمینه حذف شود.»
- **Action taken**: Rebuilt the main from Basalam `pos2.jpg` crop (exactly the 2 silver hooks = 2-pack unit):
  - flat-field background estimate (morphological close 81 px + blur), normalized luminance `L = g/bg`; mask = `L < 0.62` (after sweep 0.55/0.62/0.68 — 0.55 cut metal, 0.68 kept shadow), kept large components, filled **thin** enclosed holes by inscribed radius (`dt.max()<4.5`), dilated 1 px and feathered; composited on `#FFFFFF`, scaled to 1200×1200 at 84% (`work/batch390/CLEAN_DKP-23178224_final_1200.jpg`, fg 0.057, halo gray pixels away from metal 3,242 vs 3,756 at 0.68);
  - uploaded as **`IMG_18700590`**, promoted to **main**, deleted `IMG_18657471`; saved → **«ویرایش با موفقیت انجام شد.»**
- **Algorithm note**: yesterday's illumination-flattening (`v2`) still left a soft drop-shadow halo; a luminance-ratio threshold with hole-preserving rule removed it while keeping the wire highlights intact (verified in 2× zooms).

---

## PART 2 — A/B v4 Arm B (`batch385`, Turso row `449`)

**Experiment**: `photo-ab-2026-12-26-v4` (relaxed both-model rule, test-only, seller decision 03:35 Tehran). Row `449` note updated at 11:02 Tehran to record acceptance by `pickle-hossein40`; released at end of this run with this result.

**Pre-checks (read-only)** — all 8 pids (Arm B): `unit_type=عددی`, `unit_quantity=1`, Basalam live stock `9,10,30,8,50,10,50,49` (all >5, `در دسترس`), no `matches`, no `manual_matches`, no duplicate_cases reference, no active registration park tag; canonical scores 0.439–0.588 (below-0.65 test exception) and all `photo-checks-v1` pass; `photo_ab_assignments.gate_result = FREE`.

**Gate note**: `python3 digikala/check_basalam_pid.py <8 pids>` currently prints `BLOCKED — claimed in: phase3-3-2-batchXXX-muse-thomas.md (open, 0d old (basis 2026-12-25))` for all 8. Cause: these Dec-17 claim files were (re)added to git on 2026-12-25 (commit ed8090d, bot v1.25.4), so the script's "last git commit" age basis sees them as 0 days old although their content date is 2026-12-17 (older than 7 days → stale per seller rule 2026-12-22). The frozen v4 assignment themselves record `gate=FREE`, and no live listing / match / duplicate case exists for any of the 8. This stale-file gate artefact should be fixed (e.g. exclude repo-wide re-add commits or read Turso `account_claims`), otherwise every old phase3 mention blocks.

**Visual review of all 3/2 source photos per pid** (`work/batch385/<pid>/pos*.jpg`):

| # | pid | title (Basalam) | A/B | photos | assessment under v4 | decision |
|---|---|---|---|---|---|---|
| 1 | `53588019` | دستبند سیترین آونتورین دورَج ترکیب شانس ثروت طبیعی | 0.588/0.588 | 3 | pos1 in hand + text, pos2/pos3 on **wood slice + Persian text** («سیترین و آونتورین»); no clean-bg photo | PARKED `no_clean_main_photo` |
| 2 | `19707529` | دستبند آنجلیت دفرمه معدنی و طبیعی | 0.585/0.585 | 2 | both photos **cropped/incomplete** bracelet (no closed loop, part of band missing) | PARKED `source_incomplete` |
| 3 | `56632164` | دستبند فیروزه دورج فیروزه طبیعی افریقایی چرم | 0.583/0.583 | 2 | pos1 on black leather + text strip, pos2 on wrist. Local cutout attempted (GrabCut + cord restore v1–v5): either lost the dark drawstring cord/2 black beads (broken bracelet) or kept leather chunks around cord; not clean | PARKED `cutout_incomplete` |
| 4 | `17552350` | دستبند سیترین طلایی برزیلی اصلی سایز8 تضمینی کشی | 0.568/0.568 | 2 | pos1 flat on cream bg with **soft drop shadow under beads**; pos2 in hand. Local cleanup tried (GrabCut, interior flood, morphological opening, Hough): shadow remains / bead edges nicked | PARKED `shadow_not_removable` |
| 5 | `23632742` | دستبند رز کوارتز دستساز زنجیراستیل رزکوارتز سنگ عشق | 0.561/0.561 | 3 | pos1/pos2 on wrist, pos3 on dark slate with plant, **bracelet clipped at right edge** | PARKED `source_incomplete` |
| 6 | `17317330` | دستبند فلورین یا فلوریت اصلی دفرمه طبیعی کشی | 0.547/0.547 | 3 | all 3 photos **in hand** on dark bg | PARKED `hand_only` |
| 7 | `22761422` | دستبند رز کوارتز طبیعی قفلT رزکوارتز سنگ عشق | 0.439/0.439 | 2 | pos1 on wrist, pos2 on **wood planks**; GrabCut failed (fg 0.466, wood kept) | PARKED `background_not_removable` |
| 8 | `21862402` | دستبند رز کوارتز و گارنت ترکیب | 0.478/0.478 | 2 | both photos **in hand** (palm), albeit on white bg; bracelet fully backed by hand | PARKED `hand_only` |

**Result**: **0 registered, 0 DKP created, 8 parked.** The v4 relaxation (not requiring both flat + 3/4 clean photos) is not enough for this Arm B set: **none of the 8 has any source photo that is a complete product on a clean background without hand/text/extra object** (2 incomplete, 2 hand-only, 1 clipped, 1 wood+text, 2 background-not-removable). Submitting imperfect photos would repeat the known rejection reasons (دست، متن، سایه، برش/ناقص) and break the experiment's pre-registered readiness rule; none was forced.

**Needed to run Arm B v4 honestly**: new seller photos (flat on white, complete, single unit) for these pids, or a seller decision to allow using the best existing photos despite hand/text/shadow (which would change the design from "same rules" further).

---

## Files / state
- Turso `account_claims`: row `455` (batch 390) released with summary; row `449` note updated (accepted by pickle-hossein40) and released with this result.
- Working files: `work/batch390/` (ATR14 clean v4, AS01 final, panel photo checks), `work/batch385/` (Basalam sources, cutout attempts), `work/batch390/canonical.db` (local DB built from freshly pulled `canonical.sql.gz`).
- AI token balance: **900** (0 spent).
