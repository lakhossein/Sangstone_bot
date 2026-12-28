# Batch 408 — pickle-javad — needs_edit — RESULT

Date: 2026-12-26, 18:25–19:30 Asia/Tehran
Claim: `account_claims` id=476 (`batch_no=408`, `claim_key='pickle-javad-batch408-neededit-2026-12-26'`, claimed 2026-12-26 15:03:02 UTC = 18:33:02 Tehran) — released 2026-12-26 15:53:00 UTC (19:23 Tehran), final note appended.
AI token balance on panel: **۹۰۰ (unchanged; 0 AI tokens spent — no «ویرایش هوشمند» item/«استانداردسازی»/«حذف پس‌زمینه» action run; only the free «انتخاب به عنوان عکس اصلی» menu item was used; «توکن‌های شما: ۹۰۰» seen in panel at 18:53, 19:02)**.
Reserved windows respected: panel writes only at 18:52–18:53 (DKP-23252753), 18:58–18:59 (DKP-23568426), 19:19–19:21 (DKP-23276288) — nothing during 18:32–18:47 (reads/stock/downloads/prep only).

## Screening & selection
- Turso `account_claims`: `MAX(batch_no)=407` (pickle-hossein40 batch407, open, claimed 14:41:56 UTC = 18:11 Tehran) → this batch `batch_no=408`. Open claims read: 464 (muse-thomas batch396), 469 (muse-main batch400, 40 items), 475 (pickle-hossein40 batch407, 8 items). Recent claims id 455–475 read; fresh `accounts/README.md` + `accounts/*/NEXT.md` fetched from raw.githubusercontent (lakhossein/Sangstone_bot@main) at 18:26 + local `batch395/RESULT.md`, `batch399/RESULT.md`, `batch402/RESULT.md`, `batch404/RESULT.md` read.
- Query (same as batch404): `dk_products` (panel_status='needs_edit', deleted_at IS NULL, not_in_panel=0) JOIN `matches` active JOIN `basalam_products` (deleted_at IS NULL, vendor javaheri_masih, canonical stock>5) JOIN `basalam_product_main_photo` (acceptable=1, check_status='pass') WHERE NOT EXISTS duplicate_cases (claimant/holder/pid) ORDER BY score_b DESC → **84** rows.
- Full-number (5+ digit) match of DKP/pid against ALL claim notes id>=400 + all fetched NEXT files + local reports 395/399/402/404: after the correct treatment of batch404's «Candidate pool after batch404: 5 clean needs_edit candidates remain» line (those 5 were NOT submitted/held by batch404 — they are the untouched remainder) **7 clean pass-pool candidates** remained: DKP-23252753 (pid 10572768, score_b 0.7913), DKP-23258561 (19640178, 0.7828), DKP-23276288 (14424402, 0.7046), DKP-23169634 (27202158, 0.698), DKP-23251292 (22085196, 0.6914), DKP-23275355 (14424523, 0.6705), DKP-23270678 (19639386, 0.6646).
- Fewer than 8 in the pass pool → per brief, 1 more from the remaining `needs_edit` items with active javaheri_masih match and live stock>5 (non-pass pool, no main-photo check row): clean after the same exclusions = **386** rows; panel rejection reasons probed for 23568426 / 23568445 / 23259768 / 23568412 (re-check) and **DKP-23568426** (pid 21814912) chosen — its only rejection was `step_image` 101 (layout), source pendant large enough. (23568445 was 101+4; 23259768 3+75; 23568412 is batch402's and was re-flagged.)
- Live Basalam (`javaheri_masih`) stock verified via `basalam.com/p/<pid>` `__NEXT_DATA__` at 18:27 Tehran: 10572768=8, 19640178=13, 14424402=10, 27202158=7, 22085196=1703, 14424523=15, 19639386=682 — all > 5; 21814912=100 at 18:43.
- Claim registered: row id=476, `batch_no=408`, `claim_key='pickle-javad-batch408-neededit-2026-12-26'`, note contains exact DKP|pid|score_b list.

## Counts
- Items in batch: **8**
- Handled with panel edits (submitted «در حال بررسی»): **3** — DKP-23252753, DKP-23568426, DKP-23276288
  - After fast re-review: **1** returned to «نیاز به ویرایش» — DKP-23568426 (step_image 5/136/101 on the new main, 22 min after submit)
  - Still «در حال بررسی»: **2** — DKP-23252753 (checked 19:21:44 / 19:32:04, 38 min — no bounce), DKP-23276288 (submitted 19:21, checked 19:31:56, 10.5 min — no bounce)
- Held (**no change saved**; still needs_edit): **5** — DKP-23258561, DKP-23169634, DKP-23251292, DKP-23275355, DKP-23270678
- Every save showed toast «ویرایش با موفقیت انجام شد.» and the API confirmed the saved state (edit_status / moderation_status / title / description / images).

## Per-DKP outcomes

### 1) DKP-23252753 (pid 10572768, AG34, نگین زینتی عقیق جزع یمنی، سنگ زینتی 10988) — **SUBMITTED — waiting_for_confirm**
- Initial rejection (read 18:28 via `/api/v2/product-edit/23252753`): only `step_image`; main `IMG_18755278` (d52835c0…, 1416²): **5** «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…». Title/category/attribute steps green — untouched.
- Source: Basalam 10572768 `_1` (3000²; five brown cabochons on a light surface) — bottom-left big stone, bbox 1324×996 px. `_2` is a 6-7-stone cluster.
- Edit (18:52–18:53): GrabCut (core S>0.55 eroded 41 px, ROI 1600–2850 × 600–2250) → largest component → fill holes → convex hull → Gaussian σ5 → feather 1.2; 1200² pure white, centered, 85 % fill (996×750, scale 0.75 downscale). Uploaded `IMG_18755403` (=297b9070…), set as main via ویرایش هوشمند → انتخاب به عنوان عکس اصلی, closed menu, deleted old main `IMG_18755278` via its ⋮ → حذف; album `IMG_18755279` (0963bb48…) & `IMG_18755280` (df156d13…) kept.
- Toast «ویرایش با موفقیت انجام شد.»; API 18:53:36: `edit_status=waiting_for_confirm`, `moderation_status=waiting_for_confirm`, main 297b9070…, steps null, `moderation_response {images:[]}`.
- Re-check 19:21:44 (28 min) and 19:32:04 (38 min after submit): still `waiting_for_confirm`, steps null, no fast bounce.

### 2) DKP-23568426 (pid 21814912, AVM19226, آویز دفرمه لابرادوریت سیاه بدون زنجیر، آویز زنانه 9410) — **SUBMITTED → FAST RETURNED (step_image 5/136/101)**
- Initial rejection (read 18:31): only `step_image`; main `IMG_18756011` (f2d1d488…, 1000²): **101** «چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید.» — agent comment sample link `dkp-5428144` (vertical pendant, bail up).
- Source: Basalam `21814912_1` (2292²; pendant in fingers — ball + fold-over bail/clip + ring + bottom bead). `_2` (2325²) is the tumbled view used by the old main.
- Edit (18:55–18:59): polygon (42 pts) + GrabCut (core 25 px) → skin removal (R−G>22, R>60) → keep ring hole open (4126 px hole kept, only holes <1200 px filled) → σ2.2 + feather 1.0; rotated +24.1° (bail-ring centre ↔ bottom-bead axis vertical) → 1200² pure white, 83 % height (793×996, scale 1.024); no shadow, no skin fringe, ring hole white. Uploaded `IMG_18756102` (=e62087b6…), set main, deleted old main `IMG_18756011`; album `d527550e…` kept. Toast 18:59:40; API 18:59:48 `waiting_for_confirm`.
- **Fast re-review 19:21:50** (22 min after save): returned — `step_image` on the NEW main e62087b6…: **5** «لکه و کثیفی…», **136** «دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم…», **101** «چیدمان…» (sample now `dkp-23228901`, vertical pearl pendant bail-up). Same pattern as its sibling DKP-23568412 (batch402): after its vertical re-cut the same trio 5/136/101 came back with this sample → the clip/ring pendant shape keeps drawing 101. Stopped iterating (no better source photo).

### 3) DKP-23276288 (pid 14424402, g26, سنگ چشم گربه پرچمی سه رنگ، سنگ زینتی 10988) — **SUBMITTED — waiting_for_confirm**
- Initial rejection (18:28): `step_title` «عنوان فارسی ناقص یا دارای اشتباه است…» + agent comment «عنوان را مانند نمونه اصلاح کنید: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل / لینک برای عکس اصلی است: dkp-23564692»; `description` ««شرح کالا» باید به شکل جمله‌های کامل و با فعل مناسب نوشته شود…»; `step_image` main (0f7c0afb…, 2500², 24 stones on white): **1** «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت، عکس کالا را اصلاح کنید.» + **5** «لکه و کثیفی…».
- Title → «سنگ زینتی چشم گربه پرچمی سه رنگ تراش مربع مدل g26» (49 chars; format of sample dkp-23564692 «سنگ زینتی یاقوت مدل …» and batch404 23556624's accepted title).
- Description → 231-char complete-sentence text (grounded in Basalam attrs: جنس چشم گربه / رنگ سه رنگ / تراش مربع / مناسب جواهرات; unit عددی×1): «سنگ زینتی چشم گربه پرچمی سه رنگ مدل g26 با تراش مربع و جلوه نوری زیبا مناسب ساخت زیورآلاتی مانند انگشتر و گردنبند است. سنگ چشم گربه هنگام تابش نور نواری روشن شبیه مردمک چشم گربه را نشان می‌دهد. این محصول به صورت یک عدد عرضه می‌شود.»
- Main → single stone cut from `14424402_1` / panel `IMG_18756473` (2400², hand-held stone; bbox ~715×733 px): polygon + GrabCut (core 41 px) → fill → σ5 → feather 1.2; 1200² pure white, 83 % height (974×996, scale 1.36); uploaded `IMG_18757908` (=91bdab25…), set main, deleted old main `IMG_18756472` (2500², 24 stones); album `IMG_18756473` (hand-held) + `IMG_18756474` (24 stones + ruler) kept.
- Technical: the title step's own «ذخیره و خروج» hangs whenever the description is <150 chars («طول متن حداقل باید ۱۵۰ کاراکتر باشد» appeared only after clicking «ادامه»); with a valid description the save went through from step_image («ذخیره و خروج» → «تایید و خروج») which saved title + description + main together. Persian keyboard typing produced random «س» substitutions — several fills were retried until the exact string was confirmed by reading the field value.
- Toast «ویرایش با موفقیت انجام شد.» 19:21; API 19:21:28: `waiting_for_confirm`, title_fa & description updated, main 91bdab25…. Re-check 19:31:56 (10.5 min after submit): still `waiting_for_confirm`, steps null — no fast bounce.

### 4) DKP-23258561 (pid 19640178, Y1, ریسه سنگ زینتی یشم تایوان معدنی متفرقه) — HOLD
- Rejection (18:28): `step_basic_info`: division_id «در بخش نامگذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است. لطفاً این بخش را بازبینی و اصلاح فرمایید.» (division 15093 ریسه سنگ زینتی، type 22093); `step_image` main (42967df0…, 1000², single-stone cutout): **73** «کیفیت عکس کالا پایین است…» + **258** «اطراف کالا سایه دیده می‌شود…».
- Source: Basalam 19640178 photos (3000²/2844²/2912²): `_1` pile of ~35 tiny tumbled jade stones on white paper (single stone ≈130–175 px), `_2`/`_3` stones in hand. A single-stone 1200 main needs ≈6–8× upscale (would repeat 73), a pile photo contradicts unit عددی×1 (100); after a division change to سنگ زینتی 15094 the title's «ریسه» would also be wrong (title step is currently green/locked). → **HOLD, nothing saved.**

### 5) DKP-23169634 (pid 27202158, ZS001, زنجیر توپی استیل نقره‌ای، زنجیر زنانه 9404) — HOLD
- Rejection (18:28): only `step_image` main (f26c2095…, 1600²): **101** «چیدمان کالا در عکس اصلی نادرست است…» — sample link `dkp-21107432` (chain laid open in a wide U / hanging shape filling the square).
- Current main = the chain closed as a long narrow vertical loop (clasp + extension at top). Basalam 27202158 has 4 photos (1064²/1113²/1022²/1011²): in palm, on glove, on beige cloth, close-up in hand — no clean white-background open-U shot, and all ≤1113 px (a new 1200 main would be upscaled). → **HOLD, nothing saved** (needs seller photo: chain open in U-shape on white).

### 6) DKP-23251292 (pid 22085196, MA012, سنگ زینتی آمیتیست اتمی مخراجی ۱ میلی‌متر، سنگ زینتی 10988) — HOLD
- Rejection (18:28): only `step_image` main (1cc5a2f8…, 1600², a round heap of tiny beads): **100** «تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد…».
- Source: Basalam 22085196 (2664²/2840²) = heaps of ~1 mm amethyst beads (a bead ≈40–60 px). Same genre as batch404 held DKP-23260535. Unit عددی×1 → a single 1 mm bead cannot fill an 85 % frame without 10×+ upscale. → **HOLD, nothing saved.**

### 7) DKP-23275355 (pid 14424523, g27, سنگ چشم گربه پرچمی دو رنگ، سنگ زینتی 10988) — HOLD
- Rejection (18:29): `step_title` «عنوان فارسی ناقص یا دارای اشتباه است…»; `step_basic_info`: division (15093 → should be 15094 سنگ زینتی) and **fake=true** («…اگر کالای شما غیر اصل نیست لطفاً گزینه «غیر اصل» را غیرفعال کنید»); `step_image` main (85e3bde2…, 1000², single-stone cutout): **136** «دوربری… دندانه‌دندانه…», **258** «اطراف کالا سایه», **3** «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…».
- Source: Basalam 14424523 `_1`/`_2` (3000²/2941²) = ~15 square stones with a ruler strip in frame; single stone ≈425 px → a 1200 main at 85 % needs ≈2.4× upscale (past the 2.5–3.4× held threshold). Needs title + division + fake flag + a new cutout together; partial save is not allowed. → **HOLD, nothing saved.**

### 8) DKP-23270678 (pid 19639386, s678, ریسه سنگ زینتی چشم ببر متفرقه مدل s678، سنگ زینتی 10988) — HOLD
- Rejection (18:29): only `step_image` main (995e523f…, 2000²): **100** «تعداد… مغایرت دارد» + **258** «اطراف کالا سایه دیده می‌شود».
- Source: Basalam 19639386 has 4 photos (3000²): piles of hundreds of tiny tiger-eye chips (chip ≈50–70 px) and in-hand shots. Sales unit عددی×1; panel title says «ریسه». → **HOLD, nothing saved.**

## Technical notes
- Read path for reasons: GET `https://seller.digikala.com/api/v2/product-edit/<dkp>?productId=<dkp>` in an authenticated tab, then read `document.body.innerText` (it is a JSON-encoded string → parse twice) via `browser_evaluate` (read-only).
- Edit page URLs: `https://seller.digikala.com/pwa/product/edit/<dkp>/step_title`, `/step_image`.
- Upload flow: `browser_upload` on the «افزودن» paragraph (first upload after a fresh page load fails silently ~half the time — reload and retry) → new `IMG_…` card → «ویرایش هوشمند» → «انتخاب به عنوان عکس اصلی» (0 tokens; only for main) → «بستن» → old main's ⋮ button (left side of the row; click by coordinates from `getBoundingClientRect` or state boxes — the ref click misses it) → «حذف» → «ذخیره و خروج» → «تایید و خروج» → toast «ویرایش با موفقیت انجام شد.».
- `step_title` save: «ذخیره و خروج»/«ادامه» validation needs the description ≥150 chars («طول متن حداقل باید ۱۵۰ کاراکتر باشد»); when invalid the save button just spins. A valid save can also be done from step_image with «ذخیره و خروج» → «تایید و خروج» (saves all steps together).
- Persian typing flakiness in `browser_type` / `browser_fill_form`: random chars become «س» (e.g. دستبند→دستسند, گربه→گسبه). Always re-read the field value and retry until exact.
- After a fast return the panel re-encrypts image ids (new IMG_ numbers for the same files) — always re-read the edit page before the next round. An API URL in a new tab once returned a 401 «Invalid token» (transient; reload restored it).
- Files: `batch408/` — `cands_all.json` (84), `cands_clean.json`, `cands_nonpass.json` (544), `cands_nonpass_clean.json` (386), `claims_recent.json`, `claims_ge400.json`, `live_stock.jsonl`, `basalam_meta.json`, `panel_urls.json`; originals `orig/` (7 pids × all photos + 5 candidate pids), panel images `panel/`, checks/zooms `check/`, prepared mains `new/` (`23252753_main.jpg`, `23568426_main.jpg`, `23276288_main.jpg`), scripts `cut_23252753d.py`, `cut_23568426b.py`, `cut_23276288.py`, `github/`.
- Turso writes: only `account_claims` INSERT (id=476) and its UPDATE (note + released_at). No other table touched.

## Left for follow-up
- DKP-23276288: submitted 19:21 → `waiting_for_confirm` at 19:31:56 (10.5 min, no fast bounce); re-check later for regular moderation.
- DKP-23252753: `waiting_for_confirm` since 18:53 (still waiting at 19:32:04, 38 min).
- DKP-23568426: returned 19:21 on the new main (5/136/101, sample 23228901) — stopped; needs seller photo with a simpler bail/ring or accept as is.
- Candidate pool after batch408: the clean `check_status='pass'` pool is exhausted (0 left after this batch's 7); remaining pool = 386 non-pass (`needs_edit`, active javaheri_masih match, live stock>5, no photo-check row) — one of them (23568426) was taken here.

<!-- REASONS-REVIEW-4b5d6ca START -->

## بازبینی دلایل رد — طبقه‌بندی ۶۳ کدی `REASON_TAXONOMY` (۲۰۲۶-۱۲-۲۸، commit `4b5d6ca`)

- دامنه: ۸ کالای پوشهٔ `batch408` (ردیف ادعا `account_claims.id=476`، `batch_no=408`).
- منبع طبقه‌بندی: `digikala/ENUMS.md` و `digikala/registration_log.py` در `lakhossein/Sangstone_bot@4b5d6ca` (۶۳ مقدار `registration_reason`؛ گروه با `reason_group()`).
- هر ردیف جدول یک دلیل جداست (کالای چندان‌دلیلی چند ردیف دارد). متن ستون «متن دلیل» عین متن ثبت‌شده در همین گزارش است؛ هرجا پنل متن کامل را داشت، همان متن پنل نقل شده و کد عددی پنل در ستون «کد پنل» آمده است. کد نمونهٔ کارشناس (`dkp-...`) در ستون «نمونه» حفظ شده است.
- `unknown` فقط برای دلایلی است که متنشان هنوز خوانده نشده است؛ `other` در این پوشه به کار نرفته است (هیچ متن خوانده‌شده‌ای طبقه‌بندی‌نشده نماند).
- ستون «وضعیت نهایی ۲۸ دسامبر» از پیمایش صبحگاهی فقط‌خواندنی ۲۸ دسامبر ۲۰۲۶ است (`handoffs/☀️-پیمایش-صبحگاهی-سنگستوون/work/morning_check_2026-12-28.md`).

| # | DKP | pid | مرحله | گام / عکس | کد پنل | کد ۶۳گانه (گروه) | متن دلیل — عین ثبت‌شده | نمونه dkp | وضعیت نهایی ۲۸ دسامبر |
|---|---|---|---|---|---|---|---|---|---|
| 1 | DKP-23252753 | 10572768 | رد اولیه | step_image / main IMG_18755278 | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 2 | DKP-23252753 | 10572768 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 3 | DKP-23568426 | 21814912 | رد اولیه | step_image / main IMG_18756011 | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 «چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید.» — sample link dkp-5428144 (vertical pendant, bail up) | dkp-5428144 | نیازمند ویرایش (برگشتی از بررسی) |
| 4 | DKP-23568426 | 21814912 | برگشت بازبینی سریع ۱۹:۲۱:۵۰ (عکس اصلی جدید e62087b6…) | step_image / main e62087b6… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «لکه و کثیفی…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 5 | DKP-23568426 | 21814912 | برگشت بازبینی سریع ۱۹:۲۱:۵۰ (عکس اصلی جدید e62087b6…) | step_image / main e62087b6… | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: 136 «دور‌بری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 6 | DKP-23568426 | 21814912 | برگشت بازبینی سریع ۱۹:۲۱:۵۰ (عکس اصلی جدید e62087b6…) | step_image / main e62087b6… | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 «چیدمان…» (sample now dkp-23228901, vertical pearl pendant bail-up) | dkp-23228901 | نیازمند ویرایش (برگشتی از بررسی) |
| 7 | DKP-23276288 | 14424402 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title «عنوان فارسی ناقص یا دارای اشتباه است…» + agent comment «عنوان را مانند نمونه اصلاح کنید: ماهیت کالا+کلمه زینتی+نوع سنگ(الماس،یاقوت،یاقوت کبودو...)+برند+مدل» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 8 | DKP-23276288 | 14424402 | رد اولیه | — | — | `photo_reference_link` (photo) | agent comment «لینک برای عکس اصلی است: dkp-23564692» | dkp-23564692 | نیازمند ویرایش (برگشتی از بررسی) |
| 9 | DKP-23276288 | 14424402 | رد اولیه | step_title | — | `description` (non_photo) | description ««شرح کالا» باید به شکل جمله‌های کامل و با فعل مناسب نوشته شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 10 | DKP-23276288 | 14424402 | رد اولیه | step_image / main 0f7c0afb… | 1 | `photo_unit_count` (photo) | با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود. در غیر این صورت عکس کالا را اصلاح کنید. — ثبت گزارش: 1 «با توجه به عکس اصلی، در صورتی که کالا به‌صورت چند عددی فروخته می‌شود، لطفاً تعداد دقیق آن در انتهای عنوان نوشته شود…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 11 | DKP-23276288 | 14424402 | رد اولیه | step_image / main 0f7c0afb… | 5 | `photo_background` (photo) | در پس‌زمینه عکس اصلی، لکه و کثیفی دیده می‌شود. — ثبت گزارش: 5 «لکه و کثیفی…» | — | نیازمند ویرایش (برگشتی از بررسی) |
| 12 | DKP-23276288 | 14424402 | برگشت بعد از ارسال — دلیل خوانده‌نشده | — | — | `unknown` (unknown) | دلیل برگشت بعد از ارسال (بررسی عادی) خوانده نشده است. | — | نیازمند ویرایش (برگشتی از بررسی) |
| 13 | DKP-23258561 | 19640178 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info: division_id «در بخش نام‌گذاری خودکار، ماهیت کالا به اشتباه انتخاب شده است. لطفاً این بخش را بازبینی و اصلاح فرمایید.» (division 15093 ریسه سنگ زینتی، type 22093) | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 14 | DKP-23258561 | 19640178 | رد اولیه | step_image / main 42967df0… | 73 | `photo_quality` (photo) | کیفیت عکس کالا پایین است. — ثبت گزارش: 73 «کیفیت عکس کالا پایین است…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 15 | DKP-23258561 | 19640178 | رد اولیه | step_image / main 42967df0… | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه دیده می‌شود…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 16 | DKP-23169634 | 27202158 | رد اولیه | step_image / main f26c2095… | 101 | `photo_occupancy` (photo) | چیدمان کالا در عکس اصلی نادرست است. لطفاً تصویر را مطابق نمونه لینک ارسالی در بخش «دلایل رد کلی» اصلاح کنید. — ثبت گزارش: 101 «چیدمان کالا در عکس اصلی نادرست است…» — sample link dkp-21107432 | dkp-21107432 | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 17 | DKP-23251292 | 22085196 | رد اولیه | step_image / main 1cc5a2f8… | 100 | `photo_unit_count` (photo) | تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. — ثبت گزارش: 100 «تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 18 | DKP-23275355 | 14424523 | رد اولیه | step_title | — | `title_format` (non_photo) | step_title «عنوان فارسی ناقص یا دارای اشتباه است…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 19 | DKP-23275355 | 14424523 | رد اولیه | step_basic_info | — | `category` (non_photo) | step_basic_info: division (15093 → should be 15094 سنگ زینتی) | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 20 | DKP-23275355 | 14424523 | رد اولیه | step_basic_info | — | `authenticity_non_original` (non_photo) | step_basic_info: fake=true «…اگر کالای شما غیر اصل نیست لطفاً گزینه «غیر اصل» را غیرفعال کنید» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 21 | DKP-23275355 | 14424523 | رد اولیه | step_image / main 85e3bde2… | 136 | `photo_halo_edge` (photo) | دوربری انجام‌شده به‌صورت دندانه‌دندانه و نامنظم است. — ثبت گزارش: 136 «دور‌بری… دندانه‌دندانه…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 22 | DKP-23275355 | 14424523 | رد اولیه | step_image / main 85e3bde2… | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 23 | DKP-23275355 | 14424523 | رد اولیه | step_image / main 85e3bde2… | 3 | `photo_lighting_color` (photo) | نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است. — ثبت گزارش: 3 «نورپردازی عکس باعث تغییر رنگ بخشی از کالا شده است…» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 24 | DKP-23270678 | 19639386 | رد اولیه | step_image / main 995e523f… | 100 | `photo_unit_count` (photo) | تعداد قرار داده شده در عکس اصلی با عنوان فارسی یا جدول مشخصات مغایرت دارد. — ثبت گزارش: 100 «تعداد… مغایرت دارد» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |
| 25 | DKP-23270678 | 19639386 | رد اولیه | step_image / main 995e523f… | 258 | `photo_shadow` (photo) | اطراف کالا سایه دیده می‌شود. — ثبت گزارش: 258 «اطراف کالا سایه دیده می‌شود» | — | نیازمند ویرایش (HOLD — تغییری ذخیره نشد) |

**جمع پوشه:** 8 کالا، 25 ردیف دلیل (23 خوانده‌شده + 2 `unknown`).
**توزیع کدها:** `photo_background`×3، `photo_occupancy`×3، `photo_unit_count`×3، `photo_shadow`×3، `unknown`×2، `photo_halo_edge`×2، `title_format`×2، `category`×2، `photo_reference_link`×1، `description`×1، `photo_quality`×1، `authenticity_non_original`×1، `photo_lighting_color`×1.
**موارد `unknown` (متن دلیل خوانده نشده):** DKP-23252753، DKP-23276288

**یادداشت‌های وضعیت:**
- DKP-23568426: وضعیت نهایی needs_edit همان برگشت خوانده‌شدهٔ ۱۹:۲۱ است.

فایل ساخت‌یافتهٔ همین ردیف‌ها (همهٔ دسته‌ها): `work/pickle-javad-reasons-review/reasons.json` و `reasons.csv`؛ خلاصه: `work/pickle-javad-reasons-review/REVIEW-SUMMARY.md`.

<!-- REASONS-REVIEW-4b5d6ca END -->
