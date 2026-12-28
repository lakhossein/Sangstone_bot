# Batch 442 — incomplete drafts audit (muse-javad, 2026-12-28)

Claim: `account_claims` id=515, batch_no=442, claimed 2026-12-28 18:49 UTC, released 18:58 UTC with result note. Turso token received from Ekhtesasi via Javad and verified by reading `account_claims` (max batch was 441); token value never printed or committed.

Panel (read-only): 256 incomplete drafts; at-risk filter 253. First 8 filter cards, all brand متفرقه, next step عکس, 20 days remaining. No panel edit/save/submit/delete, no AI tokens, no 429. Caveat: one unfiltered 18-day draft (9154325, سنگ زینتی) was excluded by the at-risk filter, so these are the first 8 at-risk cards, not proven least-remaining overall.

| draft | Basalam pid | gate | legacy status |
|---|---|---|---|
| 8754576 زیرکؤن سفید مکعبی | 24654626 | BLOCKED possible counterpart DKP-23172629/DKP-23187168 | parked count_mismatch |
| 8754571 گوشواره میخی دوعددی | 18787871 | BLOCKED already DKP-23277135 | parked count_mismatch |
| 8754570 عقیق خزه‌ای مکعبی | 14847261 | BLOCKED already DKP-23251786 | parked count_mismatch |
| 8754566 گوشواره میخی ۱۰عددی | 18787886 | FREE | parked count_mismatch |
| 8754558 چشم گربه مکعبی | 16003265 | BLOCKED already DKP-23492032 + duplicate case DKP-23259005 | parked count_mismatch |
| 8753816 گردنبند هفت سنگ | 21321576 | FREE-WITH-MOVE dead holder DKP-23262257 | parked stand_box_text |
| 8753811 دستبند رزکوارتز | 22792954 | FREE | parked no_photo |
| 8753784 گوشواره میخی با پشت | 18787941 | FREE | parked count_mismatch |

Gate: `python3 digikala/check_basalam_pid.py` on all 8 pids, fresh main, canonical panel_scan_last_complete=2026-12-28T17:43:13Z seen=2986. All counterparts are javaheri_masih with stock >5 in canonical, but stock alone does not clear a BLOCKED gate or a parked photo.

Result: 0 submitted. 4 duplicate-blocked, 4 photo-blocked. All 263 parked legacy drafts in canonical have needs_new_photo=1 (stand_box_text 69, hand 65, pale_collapse 35, single_bead_no_angle 29, other 19, count_mismatch 13, too_small_source 13, cropped 12, bulk_pile 5, no_photo 2, contact_shadow 1), matching the 256 live incomplete drafts: path 1 remainder is photo-blocked, not form-blocked.

Next: seller new photos for parked drafts, or a local photo-fix batch (crop/white-background, no panel AI) on FREE/FREE-WITH-MOVE items first (8754566, 8753816, 8753784; 8753811 has no source photo), under a new claim. Duplicate-blocked drafts must not be completed.
