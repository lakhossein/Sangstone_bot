PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES
 ('dot-catalog-r001-23504848', 'DKP-23504848', 8754575, 16163087, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23492119', 'DKP-23492119', 8739742, 55140841, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23492081', 'DKP-23492081', 8739067, 27223197, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
 ('r001-23491957-4', 'dot-catalog-r001-23491957', 4, '2026-12-12', NULL, 'blocker', 'basic_info', NULL, NULL, NULL, 'accounts/dot-catalog/remediation-batch-001-run-03.md', 'نیاز به ویرایش', 'انتخاب‌های معتبر در فرم موقت اعمال شدند. هنگام انتخاب برند متفرقه یا اصالت، دیگری پاک شد و ادامه اعتبارسنجی نشد. بدون ذخیره و ارسال.'),
 ('r001-23504951-3', 'dot-catalog-r001-23504951', 3, '2026-12-12', NULL, 'blocker', 'main_photo', NULL, 'IMG_17523521', NULL, 'accounts/dot-catalog/remediation-batch-001-run-03.md', 'نیاز به ویرایش', 'ویرایش بیرونی رنگ و جزئیات کالا را تغییر داد و منتشر نشد. بدون توکن دیجی‌کالا.'),
 ('r001-23504848-1', 'dot-catalog-r001-23504848', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'کالا کوچک است؛ حدود ۸۰٪ کادر.', 'IMG_17525007', NULL, 'accounts/dot-catalog/remediation-batch-001-run-03.md', 'نیاز به ویرایش', 'لبهٔ سمت راست در هر دو نمای فعلی ناقص است؛ بدون جایگزینی.'),
 ('r001-23492119-1', 'dot-catalog-r001-23492119', 1, '2026-12-12', NULL, 'rejection', 'photo_role_unconfirmed', 'لکهٔ پس‌زمینه و کوچک بودن کالا.', 'IMG_17319972', NULL, 'accounts/dot-catalog/remediation-batch-001-run-03.md', 'نیاز به ویرایش', 'نشان عکس اصلی روی IMG_17319973 است؛ قبل از تغییر عکس هدف را راستی‌آزمایی کن.'),
 ('r001-23492081-1', 'dot-catalog-r001-23492081', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'کالا کوچک است و اطراف آن سایه دیده می‌شود.', 'IMG_17524992', NULL, 'accounts/dot-catalog/remediation-batch-001-run-03.md', 'نیاز به ویرایش', 'بدون تغییر یا ارسال.');
COMMIT;
