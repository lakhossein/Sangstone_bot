# Batch 404 — pickle-javad — needs_edit — RESULT

Date: 2026-12-26, 17:06–18:24 Asia/Tehran
Claim: `account_claims` id=472 (`batch_no=404`, `claim_key='pickle-javad-batch404-neededit-2026-12-26'`, claimed 2026-12-26 13:39:30 UTC = 17:09:30 Tehran) — released 2026-12-26 14:54:13 UTC (18:24:13 Tehran), final note appended.
AI token balance on panel: **۹۰۰ (unchanged; 0 AI tokens spent — no «ویرایش هوشمند» item/«استانداردسازی»/«حذف پس‌زمینه» action run; only the free «انتخاب به عنوان عکس اصلی» menu item was used; «توکن‌های شما: ۹۰۰» seen in panel at 17:22, 18:11, 18:12)**.
Reserved windows respected: panel writes only at 17:22–17:29 (rounds 1), 17:48–17:52 (rounds 2), 17:59–18:01 (title/sleep), 18:11–18:12 (album) — nothing during 17:32–17:47 (reads/stock/downloads/prep only) nor 18:32–18:47 (batch closed before 18:32).

## Screening & selection
- Turso `account_claims`: `MAX(batch_no)=403` (pickle-hossein40 batch403, released 13:30:34 UTC) → this batch `batch_no=404`. Open claims read: 469 (muse-main batch400, 40 items), 468 (muse-thomas batch401, 40 items), 464 (muse-thomas batch396), 448 (muse-main batch384), 425 (muse-thomas batch369) + old imported rows; recent released claims id 430–471 read; fresh `accounts/README.md` + `accounts/*/NEXT.md` fetched from raw.githubusercontent (lakhossein/Sangstone_bot@main) at 17:10 + local `batch395/RESULT.md`, `batch399/RESULT.md`, `batch402/RESULT.md` read.
- Query: `dk_products` (panel_status='needs_edit', deleted_at IS NULL, not_in_panel=0) JOIN `matches` active JOIN `basalam_products` (deleted_at IS NULL, vendor javaheri_masih, canonical stock>5) JOIN `basalam_product_main_photo` (acceptable=1, check_status='pass') WHERE NOT EXISTS duplicate_cases (claimant/holder/pid) ORDER BY score_b DESC → **84** rows. Excluded 71 by full-number (5+ digit) match of DKP/pid against ALL claim notes id>=400 + all open claims + local reports + all fetched NEXT files → **13** clean candidates; top 8 by score_b taken; all 8 confirmed 0 hits against open claims 469/468/464/448/425 and no mention in batches 395–403 or NEXT files.
- Note: campaign claims 468/469 list their DKPs as bare comma-separated numbers (e.g. «23271974,23519699,…»), so number-token matching (not only `DKP-`/`pid=` patterns) is required — 7 of the top 15 by score_b were batch400/401 items already.
- Live Basalam (`javaheri_masih`) stock verified via `basalam.com/p/<pid>` `__NEXT_DATA__` at 17:24 Tehran: 181, 7, 840, 6, 10, 6, 550, 50 — all > 5. Unit types read from Basalam (گرم/عددی, unit_quantity).
- Claim registered: row id=472, `batch_no=404`, `claim_key='pickle-javad-batch404-neededit-2026-12-26'`, note contains exact DKP|pid|score_b list.

## Counts
- Items in batch: **8**
- Handled with panel edits: **2** — DKP-23556162 (3 rounds) and DKP-23556624 (4 rounds)
  - Final state **«در حال بررسی» (waiting_for_confirm)**: **1** — DKP-23556162 (round 3, main v3, no fast return at 16–21 min after submit; locked_for_moderation=true)
  - Final state **returned to «نیاز به ویرایش»** after fast re-review: **1** — DKP-23556624 (step_title fixed & accepted ✓; album replaced & accepted ✓; on the last review the MAIN got flagged again 3/73/258 — stopped iterating)
  - DKP-23556624 first submission at 17:29 and DKP-23556162 at 17:26 both got fast bounces (see below), which led to the extra rounds.
- Held (**no change saved**; still needs_edit): **6** — DKP-23519384, DKP-23275173, DKP-23253465, DKP-23270192, DKP-23260535, DKP-23273803
- Every save showed toast «ویرایش با موفقیت انجام شد.» and the API confirmed the saved state (moderation_status/edit_status).

## Per-DKP outcomes

### 1) DKP-23556162 (pid 15552864, NG152, نگین عقیق سیاه اونیکس خطاطی بیضی 25×18، سنگ زینتی 10988، واحد 1 عددی) — **waiting_for_confirm (round 3)**
- Initial rejection (read `/api/v2/product-edit/23556162` at 17:11): only `step_image`; old main `IMG_18745561` (f8a37ae7…): **258** «اطراف کالا سایه دیده می‌شود…» + **3** «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…». Title/category/attribute steps green (locked) — untouched.
- **Round 1** (17:24–17:26): cut the bottom-left stone (largest fully visible ellipse) from Basalam original `15552864_1` (2778², group photo of 10 black onyx calligraphy stones); source bbox x 657–1501, y 1633–2372 (845×740) via threshold g<140 ∩ ellipse → component → fill holes → smooth + 1px feather; 1200² pure white, centered, 85 % fill (1.179×). Uploaded `IMG_18745722`, set main, deleted `IMG_18745561`; album `IMG_18745562` (a2db88fd…, existing single-stone cutout) kept. → toast, API 17:26:32: waiting_for_confirm (main 345b4fc8…).
  - **Fast re-review 17:36:44** (10 min after save): returned — `step_image` on the NEW main 345b4fc8…: **5** «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» + **73** «کیفیت عکس کالا پایین است…».
- **Round 2** (17:48–17:50): rebuilt mask harder-smoothed (threshold g<150, close 31, fill, dilate 11, Gaussian σ6 → threshold, feather 1.1) to remove the notches/specks along the top-right rim (found small white notch-specks at top edge); 1200², 85 % fill (1.154×). Uploaded `IMG_18748934`, set main, deleted `IMG_18745722` (re-encrypted as `IMG_18748894` after return). → toast, API 17:50:34: waiting_for_confirm (main 47be021c…).
  - **Fast re-review 17:58:13** (7.5 min later): returned — `step_image` on 47be021c…: **5** only (73 gone ✓).
- **Round 3** (18:00–18:01): cleaned the last 6 stray 1-px gray specks in the white field (outside the object mask → pure 255; re-saved JPEG 4:4:4, quality 95, verified single component, min gray outside 250). Uploaded `IMG_18750270`, set main, deleted the round-2 main `IMG_18750243` (re-encrypted 47be021c…), kept album a2db88fd…. → toast 18:01:43, API 18:01:49: waiting_for_confirm (main **23fb643f…**), moderation_response `{images:[]}`, locked_for_moderation=true.
  - **Final re-checks 18:12:29, 18:17:54, 18:22:52** (11–21 min after submit): still **waiting_for_confirm**, `steps_moderation_status:null`, `moderation_response.images:[]`, no fast bounce this time.
- Current state: **«در حال بررسی»** — main = 23fb643f… (single onyx stone on pure white), album = a2db88fd….

### 2) DKP-23556624 (pid 14456218, NG220, نگین چشم ببر سرخ تراش دامله گرد 24×24، سنگ زینتی 10988، واحد 1 عددی) — **returned to needs_edit (step_image on main 3/73/258); title & album now clean**
- Initial rejection (17:11): only `step_image`; old main `IMG_18746036` (ad385f13…): **3** + **258**; title/category/attribute green.
- **Round 1** (17:27–17:29): isolated bottom-left stone from Basalam original `14456218_2` (3000²; bottom row of 3 stones under a ruler): saturation mask S>55 ∩ ellipse (stone S≈70–130; shadow/bg S≈0–45) → component → fill → smooth → 1200² pure white, 85 % fill (1.145×), source bbox 434–1297 × 1545–2414. Uploaded `IMG_18746171`, set main, deleted `IMG_18746036`; album `IMG_18746037` (e09dcd74…) kept. → toast, API 17:29:20 waiting_for_confirm (main 336d6e8a…).
  - **Fast re-review 17:50:43** (~21 min after save; first check 17:38:41 was still waiting): returned — `step_image` on the new main 336d6e8a…: **136** only «دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است…» (3/258 fixed ✓).
- **Round 2** (17:51–17:52): rebuilt mask smoothed (S>55, close 31, fill, open 41, dilate 13, Gaussian σ8 → threshold, feather 1.1): perfectly smooth round stone. Uploaded `IMG_18749218`, set main, deleted `IMG_18749186` (old 336d6e8a…). → toast 17:52:43, API 17:52:49 waiting_for_confirm (main **e324ed7e…**).
  - **Fast re-review 17:58:34** (6 min later): `step_image` now **false** (image accepted ✓), but **`step_title` flagged**: «عنوان فارسی ناقص یا دارای خطا است… «ماهیت کالا + برند (در صورت وجود) + مدل یا طرح یا کد»» + agent comment «سینتکس صحیح: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]» (previous title «نگین چشم ببر سرخ تراش دامله گرد 24×24 میلی‌متر مدل NG220» — lacked «زینتی»; title field was cleared by the panel).
- **Round 3** (17:59): typed title «نگین زینتی چشم ببر سرخ تراش دامله گرد 24×24 میلی‌متر مدل NG220» (62 chars) in the (empty) title textarea («مقدار قبلی» shown) → «ذخیره و خروج» → toast 17:59:33 → API 17:59:40 waiting_for_confirm, title_fa = new title.
  - **Re-review 18:07:24**: `step_title` ✓ green (title accepted, never flagged since); `step_image` flagged on the **ALBUM** image e09dcd74… («عکس اصلی» wording but the flagged image id is the album): **5** only.
- **Round 4** (18:11–18:12): replaced the old album e09dcd74… with a freshly cut single stone from other Basalam photo `14456218_1` (2746², bottom-middle stone; note: it is a different stone than main): S>55 ∩ ellipse (473,552,124,85) → close 31 → fill → open 31 → dilate 7 → Gaussian σ6 → 1200² pure white, 85 % fill (1.3×), source bbox 1060–1425 × 1420–1943 → saved as `batch404/new/23556624_album3.jpg`, cleaned specks (4:4:4 q95). Uploaded `IMG_18751545` (album), deleted old album `IMG_18751494`, main e324ed7e… kept. → toast 18:12:22, API 18:12:37: waiting_for_confirm (main e324ed7e…, album 9c369566…).
  - **Final re-review 18:22:39** (10 min later): `step_title` ✓, album ✓ (no longer flagged); **`step_image` flagged again on the MAIN e324ed7e…**: **3** «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…», **73** «کیفیت عکس کالا پایین است…», **258** «اطراف کالا سایه دیده می‌شود…». (Same main that had passed 24 min earlier at 17:58 — reviewer-dependent flip; source stone is 869 px → 1.145× upscale and has strong specular highlights.)
- Current state: **«نیاز به ویرایش»** (step_image only; main = e324ed7e…, album = 9c369566…, title = «نگین زینتی چشم ببر سرخ تراش دامله گرد 24×24 میلی‌متر مدل NG220»). Stopped iterating (no better source photo exists; same photo returned mixed verdicts).

### 3) DKP-23519384 (pid 37369431, FC01, خرج کار کاسبرگ طرح گل سایز 7، ملزومات زیورآلات 9546، پک ۱۰ گرمی) — HOLD
- Rejection read: only `step_image`; current main (55221d56…, last registration's cutout of the palm pile): **5** «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» + **73** «کیفیت عکس کالا پایین است…». (Attribute «ابعاد بسته‌بندی» = 15x15x15 placeholder sits in the green/locked step — not touched.)
- Source: Basalam 37369431 has only 2 photos: `_1` = pile of openwork metal beads lying on a palm (skin visible through the openwork holes and between beads; the previous cutout from it is what got rejected for spots/low quality), `_2` = the pile on a light surface but **cut at left/bottom/right frame edges** with hard shadows. Sale unit is «پک ۱۰ گرمی» (Basalam unit گرم 10), so the main must show the whole pack; no source photo shows the complete pack cleanly separated from hand/background.
- → **HOLD, nothing saved** (needs a new seller photo of the 10 g pack on clean white/plain background).

### 4) DKP-23275173 (pid 15944190, g44, چشم گربه نارنجی، سنگ زینتی 10988، واحد 1 عددی) — HOLD
- Rejection read: `step_title` — «عنوان فارسی ناقص یا دارای اشتباه است…» + agent comment «عنوان مناسب: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]» (current title «چشم گربه نارنجی g44 تلألورنگ عالی عین الحر»; model field is the same long phrase); `step_image` main (0cd45549…): **5** «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…».
- Source: Basalam 15944190 has 2 photos (2911² / 2893²) — both **piles of ~100 tiny cat's-eye cabochons**; one stone is only ≈220–330 px wide → a single-stone 1200 main (85 % ≈ 1020 px) needs ≈3.2–4.5× upscale (would repeat 73 «کیفیت پایین»), while a pile photo contradicts unit=1 عددی (100 «تعداد مغایرت»). Current panel main and 2 album photos are all piles.
- → **HOLD, nothing saved** (needs seller high-resolution single-stone photo; title also needs «… زینتی … مدل g44» rewrite together with a valid photo).

### 5) DKP-23253465 (pid 7067871, ST018, سنگ زینتی عقیق نباتی، سنگ زینتی 10988، واحد گرم 3.0) — HOLD
- Rejection read: only `step_image`; main (bd008564…): **1** «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت عکس کالا را اصلاح کنید.» — main shows a **pile of ~60 cabochons** while description says «یک نگین … به‌صورت تکی عرضه می‌شود» (Basalam unit 3 g). Panel has 3 images (main + 2 album), all pile photos.
- Source: Basalam 7067871 has only 1 photo (3000²) of the pile; single stones ≈300–420 px → single-stone main needs ≈2.5–3.4× upscale (batch393/402 precedent held at 2.7× as «کیفیت پایین»). Also unit ambiguity: Basalam گرم 3.0 vs description «تکی، ۱٫۳ گرم».
- → **HOLD, nothing saved** (needs seller single-stone high-resolution photo + unit/count decision: single stone vs 3-gram pack).

### 6) DKP-23270192 (pid 7068196, a192, سنگ زینتی عقیق صورتی برزیلی، سنگ زینتی 10988، واحد 1 عددی) — HOLD
- Rejection read: `step_basic_info` — `division_id`: «در بخش نامگذاری خودکار خودکار، ماهیت کالا به اشتباه انتخاب شده است…» (current division 15093 ریسه سنگ زینتی / type 22093; must be سنگ زینتی 15094 + سنگ تراش‌خورده); `step_image` main (b486aa12…): **258** سایه، **4** بریده‌شدن/خروج از کادر، **3** تغییر رنگ نور، **100** عدم تطابق تعداد با عنوان. (Attribute «ابعاد بسته‌بندی» = 150x150x150 placeholder in green/locked step.)
- Source: Basalam 7068196 has 1 photo (3000²) of a **pile of ~55 pink agate cabochons**; single stones ≈300–410 px → single-stone main needs ≈2.5–3.4× upscale. Panel description says «ریسه‌ای … با وزن 100 گرم» which contradicts unit=1 عددی and the title «سنگ زینتی عقیق متفرقه مدل a192».
- → **HOLD, nothing saved** (needs high-resolution single-stone photo and description/division alignment).

### 7) DKP-23260535 (pid 22088210, MC012, سنگ زینتی سیترین، سنگ زینتی 10988، واحد 1 عددی) — HOLD
- Rejection read: only `step_image`; main (48066a2d…): **100** تعداد مغایرت با عنوان/مشخصات، **73** کیفیت پایین، **3** تغییر رنگ نور، **4** بریده‌شدن. (Dims 1x1x1 and «ابعاد بسته‌بندی» 1x1x1 in green/locked step.)
- Source: Basalam 22088210 has 2 photos (2632²/2575²) of **hundreds of ~1 mm citrine beads** (beads ≈50–100 px; title/description say «اتمی مخراجی ریز ۱ میلی‌متر … یک عددی»). A 1 mm stone cannot fill an 85 % frame without 10×+ upscale; the pile contradicts unit=1.
- → **HOLD, nothing saved** (needs macro photo of a single stone, or multi-piece sale unit decided by seller).

### 8) DKP-23273803 (pid 14405756, onyx1, عقیق سیاه/اونیکس تراش دامله، سنگ زینتی 10988، واحد 1 عددی) — HOLD
- Rejection read: `step_title` — title_fa «عنوان فارسی ناقص یا دارای اشتباه است…» + description «شرح کالا باید به شکل جمله‌های کامل و با فعل مناسب نوشته شود…» + agent comment «عنوان را مانند نمونه اصلاح کنید: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل / لینک برای عکس اصلی: https://www.digikala.com/product/dkp-23564692»; `step_image` main (a068022b…): **5** لکه/کثیفی، **73** کیفیت پایین، **17** «روی کالا در عکس اصلی بازتابی از محیط اطراف یا عکاس دیده می‌شود…».
- Source: Basalam 14405756 has 2 photos: `_1` pile of black onyx domes with a **ruler strip in frame** and stones cut at right edge; `_2` hand holding one stone over the pile — held stone ≈360 px diameter (of 2682²) → single-stone main needs ≈2.8× upscale; description also has list-like lines and claims («افزایش قدرت شخصی و تمرکز») needing full rewrite.
- → **HOLD, nothing saved** (needs seller high-resolution single-stone photo without reflections; title+description rewrite then).

## Technical notes
- Read path for reasons: GET `https://seller.digikala.com/api/v2/product-edit/<dkp>?productId=<dkp>` in an authenticated tab (JSON shown as the page).
- Upload flow: `browser_upload` on the «افزودن» paragraph (first upload after a fresh page load silently fails ~half the time — retry or reload then succeeds) → new `IMG_…` card → «ویرایش هوشمند» → «انتخاب به عنوان عکس اصلی» (0 tokens; only for main) → «بستن» → target image's append-icon (⋮) button → «حذف» → «ذخیره و خروج» → «تایید و خروج» → toast «ویرایش با موفقیت انجام شد.».
- After a fast return the panel re-encrypts image ids (new IMG_ numbers for the same files) — always re-read the edit page before the next round.
- In the title step, when the title is flagged the textarea arrives empty with «مقدار قبلی: …» beneath — the full title must be typed.
- A 401 «Invalid token!» once on the API URL was transient (reloading seller home restored it).
- Files: originals `batch404/orig/`, prepared mains/album `batch404/new/` (`23556162_main.jpg` r1, `_v2` r2, `_v3` r3; `23556624_main.jpg` r1, `_v2` r2; `23556624_album3.jpg` r4 album), panel images `batch404/panel/`, sheets/grids/crops `batch404/check/`, helper `batch404/prep.py`, data `batch404/cands_all.json`, `cands_clean.json`, `claims_recent2.json`, `live_stock.jsonl`, `batch404/github/`.
- Turso writes: only `account_claims` INSERT (id=472) and its UPDATE (note + released_at). No other table touched.

## Left for follow-up
- DKP-23556162: waiting_for_confirm at 18:22:52 (main 23fb643f…, round 3) — re-check later for the normal review result.
- DKP-23556624: returned to needs_edit at 18:22:39 on the main image (3 lighting color change / 73 low quality / 258 shadow), while title («نگین زینتی … مدل NG220») and new album are clean. The same main had passed at 17:58; source stone is only 869 px (1.145× upscale) with strong sheen. Needs seller higher-resolution photo or accept as-is; no further edit attempted.
- Held 6 items as above (all need seller photos; 23273803/23275173 also title+description rewrite; 23253465/23260535 unit decision; 23270192 division fix + description rewrite) — none saved.
- Candidate pool after batch404: 5 clean `needs_edit` candidates remain (next score_b: DKP-23276288 pid 14424402 0.7046, DKP-23169634 pid 27202158 0.698, DKP-23251292 pid 22085196 0.6914, DKP-23275355 pid 14424523 0.6705, DKP-23270678 pid 19639386 0.6646).

<!-- REASONS-REVIEW-4b5d6ca START -->

## بازبینی دلایل رد — طبقه‌بندی ۶۳ کدی `REASON_TAXONOMY` (۲۰۲۶-۱۲-۲۸، commit `4b5d6ca`)

- دامنه: ۸ کالای پوشهٔ `batch404` (ردیف ادعا `account_claims.id=472`، `batch_no=404`).
- منبع طبقه‌بندی: `digikala/ENUMS.md` و `digikala/registration_log.py` در `lakhossein/Sangstone_bot@4b5d6ca` (۶۳ مقدار `registration_reason`؛ گروه با `reason_group()`).
- هر ردیف جدول یک دلیل جداست (کالای چندان‌دلیلی چند ردیف دارد). متن ستون «متن دلیل» عین متن ثبت‌شده در همین گزارش است؛ هرجا پنل متن کامل را داشت، همان متن پنل نقل شده و کد عددی پنل در ستون «کد پنل» آمده است. کد نمونهٔ کارشناس (`dkp-...`) در ستون «نمونه» حفظ شده است.
- `unknown` فقط برای دلایلی است که متنشان هنوز خوانده نشده است؛ `other` در این پوشه به کار نرفته است (هیچ متن خوانده‌شده‌ای طبقه‌بندی‌نشده نماند).
- ستون «وضعیت نهایی ۲۸ دسامبر» از پیمایش صبحگاهی فقط‌خواندنی ۲۸ دسامبر ۲۰۲۶ است (`handoffs/☀️-پیمایش-صبحگاهی-سنگستوون/work/morning_check_2026-12-28.md`).

| # | DKP | pid | مرحله | گام / عکس | کد پنل | کد ۶۳گانه (گروه) | متن دلیل — عین ثبت‌شده | نمونه dkp | وضعیت نهایی ۲۸ دسامبر |
|---|---|---|---|---|---|---|---|---|---|
| 1 | DKP-23556162 | 15552864 | رد اولیه | step_image / main IMG_18745561 | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه دیده می‌شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 2 | DKP-23556162 | 15552864 | رد اولیه | step_image / main IMG_18745561 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 3 | DKP-23556162 | 15552864 | برگشت بازبینی سریع ۱۷:۳۶ (عکس اصلی جدید 345b4fc8…) | step_image / main 345b4fc8… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 4 | DKP-23556162 | 15552864 | برگشت بازبینی سریع ۱۷:۳۶ (عکس اصلی جدید 345b4fc8…) | step_image / main 345b4fc8… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 «کیفیت عکس کالا پایین است…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 5 | DKP-23556162 | 15552864 | برگشت بازبینی سریع ۱۷:۵۸ (عکس اصلی جدید 47be021c…) | step_image / main 47be021c… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 only | — | نیازمند ویرایش (برگشتی از بررسی) |
| 6 | DKP-23556162 | 15552864 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 7 | DKP-23556624 | 14456218 | رد اولیه | step_image / main IMG_18746036 | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 + 258 (دور ۱): 3 نورپردازی | — | نیازمند ویرایش (برگشتی از بررسی) |
| 8 | DKP-23556624 | 14456218 | رد اولیه | step_image / main IMG_18746036 | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258: اطراف کالا سایه دیده می‌شود | — | نیازمند ویرایش (برگشتی از بررسی) |
| 9 | DKP-23556624 | 14456218 | برگشت بازبینی سریع ۱۷:۵۰ (عکس اصلی جدید 336d6e8a…) | step_image / main 336d6e8a… | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: 136 only «دور‌بری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 10 | DKP-23556624 | 14456218 | برگشت بازبینی ۱۷:۵۸ (step_title) | step_title | — | `title_format` (non_photo) | step_title: «عنوان فارسی ناقص یا دارای خطا است… «ماهیت کالا + برند (در صورت وجود) + مدل یا طرح یا کد»» + agent comment «سینتکس صحیح: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 11 | DKP-23556624 | 14456218 | بازبینی ۱۸:۰۷ (عکس آلبوم e09dcd74…) | step_image / album e09dcd74… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: step_image flagged on the ALBUM image e09dcd74…: 5 only | — | نیازمند ویرایش (برگشتی از بررسی) |
| 12 | DKP-23556624 | 14456218 | بازبینی نهایی ۱۸:۲۲ (عکس اصلی e324ed7e…) | step_image / main e324ed7e… | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 13 | DKP-23556624 | 14456218 | بازبینی نهایی ۱۸:۲۲ (عکس اصلی e324ed7e…) | step_image / main e324ed7e… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 «کیفیت عکس کالا پایین است…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 14 | DKP-23556624 | 14456218 | بازبینی نهایی ۱۸:۲۲ (عکس اصلی e324ed7e…) | step_image / main e324ed7e… | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه دیده می‌شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 15 | DKP-23519384 | 37369431 | رد اولیه | step_image / main 55221d56… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 16 | DKP-23519384 | 37369431 | رد اولیه | step_image / main 55221d56… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 «کیفیت عکس کالا پایین است…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 17 | DKP-23275173 | 15944190 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title «عنوان فارسی ناقص یا دارای اشتباه است…» + agent comment «عنوان مناسب: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل+[بسته/مجموعه...عددی]» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 18 | DKP-23275173 | 15944190 | رد اولیه | step_image / main 0cd45549… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 19 | DKP-23253465 | 7067871 | رد اولیه | step_image / main bd008564… | 1 | `photo_unit_count` (photo) | با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت عکس کالا را اصلاح کنید. — ثبت گزارش: 1 «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت عکس کالا را اصلاح کنید.» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 20 | DKP-23270192 | 7068196 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info — division_id: «در بخش نام‌گذاری خودکار خودکار، ماهیت کالا به اشتباه انتخاب شده است…» (current division 15093 ریسه سنگ زینتی / type 22093) | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 21 | DKP-23270192 | 7068196 | رد اولیه | step_image / main b486aa12… | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 سایه | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 22 | DKP-23270192 | 7068196 | رد اولیه | step_image / main b486aa12… | 4 | `photo_crop_frame` (photo) | بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. — ثبت گزارش: 4 بریده‌شدن/خروج از کادر | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 23 | DKP-23270192 | 7068196 | رد اولیه | step_image / main b486aa12… | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ نور | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 24 | DKP-23270192 | 7068196 | رد اولیه | step_image / main b486aa12… | 100 | `photo_unit_count` (photo) | تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. — ثبت گزارش: 100 عدم تطابق تعداد با عنوان | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 25 | DKP-23260535 | 22088210 | رد اولیه | step_image / main 48066a2d… | 100 | `photo_unit_count` (photo) | تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. — ثبت گزارش: 100 تعداد مغایرت با عنوان/مشخصات | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 26 | DKP-23260535 | 22088210 | رد اولیه | step_image / main 48066a2d… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 27 | DKP-23260535 | 22088210 | رد اولیه | step_image / main 48066a2d… | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 تغییر رنگ نور | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 28 | DKP-23260535 | 22088210 | رد اولیه | step_image / main 48066a2d… | 4 | `photo_crop_frame` (photo) | بخشی از کالای شما در عکس اصلی بریده شده یا از کادر عکس خارج شده است. — ثبت گزارش: 4 بریده‌شدن | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 29 | DKP-23273803 | 14405756 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title — title_fa «عنوان فارسی ناقص یا دارای اشتباه است…» + agent comment «عنوان را مانند نمونه اصلاح کنید: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 30 | DKP-23273803 | 14405756 | رد اولیه | — | — | `photo_reference_link` (photo) | agent comment «لینک برای عکس اصلی: https://www.digikala.com/product/dkp-23564692» | dkp-23564692 | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 31 | DKP-23273803 | 14405756 | رد اولیه | step_title | — | `description` (non_photo) | step_title — description «شرح کالا باید به شکل جمله‌های کامل و با فعل مناسب نوشته شود…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 32 | DKP-23273803 | 14405756 | رد اولیه | step_image / main a068022b… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 لکه/کثیفی | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 33 | DKP-23273803 | 14405756 | رد اولیه | step_image / main a068022b… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 کیفیت پایین | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 34 | DKP-23273803 | 14405756 | رد اولیه | step_image / main a068022b… | 17 | `photo_reflection_glare` (photo) | روی کالا در عکس اصلی بازتابی از محیط اطراف یا عکاس دیده می‌شود. — ثبت گزارش: 17 «روی کالا در عکس اصلی بازتابی از محیط اطراف یا عکاس دیده می‌شود…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |

**جمع پوشه:** 8 کالا، 34 ردیف دلیل (33 خوانده‌شده + 1 `unknown`).
**توزیع کدها:** `photo_background`×6، `photo_lighting_color`×5، `photo_quality`×5، `photo_shadow`×4، `title_format`×3، `photo_unit_count`×3، `photo_crop_frame`×2، `unknown`×1، `photo_halo_edge`×1، `category`×1، `photo_reference_link`×1، `description`×1، `photo_reflection_glare`×1.
**موارد `unknown` (متن دلیل خوانده نشده):** DKP-23556162

**یادداشت‌های وضعیت:**
- DKP-23556162: دور ۳ در ۱۸:۰۱ ارسال شد و تا ۱۸:۲۲ در حال بررسی بود؛ بعداً به needs_edit برگشت و متن دلیل آن خوانده نشده است.
- DKP-23556624: وضعیت نهایی needs_edit همان برگشت خوانده‌شدهٔ عکس اصلی است.

فایل ساخت‌یافتهٔ همین ردیف‌ها (همهٔ دسته‌ها): `work/pickle-javad-reasons-review/reasons.json` و `reasons.csv`؛ خلاصه: `work/pickle-javad-reasons-review/REVIEW-SUMMARY.md`.

<!-- REASONS-REVIEW-4b5d6ca END -->
