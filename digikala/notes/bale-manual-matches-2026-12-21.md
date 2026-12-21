# تطبیق‌های دستی ربات بله — آشتی با canonical (2026-12-21)

منبع: `manual_matches` در canonical.db — ۲۹ ردیف، همه `source='bot_link'` و `matched_by='bale:1549620209'` (۱۸–۱۹ دسامبر ۲۰۲۶). کد DKP در این جدول بدون پیشوند `DKP-` است.

## نتیجه
- **۲۶ جفت معتبر یک‌به‌یک** از قبل در `matches` بودند (۲۵ با `match_method='manual_bot_link'` و ۱ با `source_evidence`: DKP-23167379↔pid17320455)؛ نیازی به درج دوباره نبود و هیچ تطبیقی منتقل/بازنویسی نشد.
- **۱ ردیف تکراری دقیق:** id21 = id18 (DKP-23170241↔pid18651050).
- **۱ ردیف اصلاح‌شده/منسوخ:** id19 (DKP-23170241↔pid23073851) که فروشنده بلافاصله اصلاح کرد: id20 DKP-23170291↔pid23073851 و id21 DKP-23170241↔pid18651050؛ وضعیت فعلی `matches` همان اصلاح‌شده است.
- **۱ تعارض:** id25 DKP-23181172↔pid17320455؛ pid از قبل دارنده زنده DKP-23167379 دارد و DKP-23181172 بدون تطبیق است. در `duplicate_cases` id=3 با وضعیت `pending_decision` ثبت است؛ انتقال انجام نشد و تصمیم نگه‌دارنده با فروشنده است.

## ثبت اقدام
در canonical.db: `actions` با `external_ref='bale-manual-matches-29-2026-12-21'` + ۲۹ ردیف `action_products` (۲۶ matched، ۱ duplicate_row، ۱ superseded_by_correction، ۱ conflict_duplicate_pending_decision). FK سالم.

قاعده در `PROTOCOL.md` ثبت شد: پیش از ثبت/اصلاح/ساخت تنوع، `manual_matches` ربات بله هم چک می‌شود.
