PRAGMA foreign_keys=ON;
BEGIN;
INSERT OR IGNORE INTO remediation_attempts (attempt_id,dkp,draft_id,basalam_pid,claim_ref,actor,opened_on) VALUES
 ('dot-catalog-r001-23486082', 'DKP-23486082', 8739818, 21943955, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23485933', 'DKP-23485933', 8739819, 19704528, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23475494', 'DKP-23475494', 8737790, 21510150, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23475444', 'DKP-23475444', 8737036, 14934077, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23475428', 'DKP-23475428', 8736865, 23699660, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12'),
 ('dot-catalog-r001-23475381', 'DKP-23475381', 8737026, 24464086, 'digikala/claims/dot-catalog-remediation-001.md', 'dot-catalog', '2026-12-12');
INSERT OR IGNORE INTO remediation_events (event_id,attempt_id,event_seq,observed_on,observed_at,event_type,field_name,moderation_reason,before_value,after_value,evidence_ref,panel_status,note) VALUES
 ('r001-23486082-1', 'dot-catalog-r001-23486082', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'نورپردازی رنگ بخشی از کالا را عوض کرده.', 'IMG_17524888', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23485933-1', 'dot-catalog-r001-23485933', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'نورپردازی رنگ بخشی از کالا را عوض کرده.', 'IMG_17524874', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23485933-2', 'dot-catalog-r001-23485933', 2, '2026-12-12', NULL, 'rejection', 'main_photo', 'پس‌زمینه لکه دارد.', 'IMG_17524874', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23485933-3', 'dot-catalog-r001-23485933', 3, '2026-12-12', NULL, 'rejection', 'main_photo', 'چیدمان مطابق نمونه نیست.', 'IMG_17524874', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475494-1', 'dot-catalog-r001-23475494', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'کالا کوچک دیده می‌شود؛ حدود ۸۰ درصد قاب مورد انتظار است.', 'IMG_17150172', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475444-1', 'dot-catalog-r001-23475444', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'بخشی از کالا بریده یا خارج از کادر است.', 'IMG_17150149', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475444-2', 'dot-catalog-r001-23475444', 2, '2026-12-12', NULL, 'rejection', 'main_photo', 'پس‌زمینه لکه دارد.', 'IMG_17150149', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475444-3', 'dot-catalog-r001-23475444', 3, '2026-12-12', NULL, 'rejection', 'main_photo', 'چیدمان مطابق نمونه نیست.', 'IMG_17150149', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475428-1', 'dot-catalog-r001-23475428', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'پس‌زمینه لکه دارد.', 'IMG_17150130', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475428-2', 'dot-catalog-r001-23475428', 2, '2026-12-12', NULL, 'rejection', 'main_photo', 'کالا کوچک دیده می‌شود.', 'IMG_17150130', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475381-1', 'dot-catalog-r001-23475381', 1, '2026-12-12', NULL, 'rejection', 'main_photo', 'پس‌زمینه لکه دارد.', 'IMG_17150084', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475381-2', 'dot-catalog-r001-23475381', 2, '2026-12-12', NULL, 'rejection', 'main_photo', 'کالا کوچک دیده می‌شود.', 'IMG_17150084', NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'نیاز به ویرایش', NULL),
 ('r001-23475494-2', 'dot-catalog-r001-23475494', 2, '2026-12-12', NULL, 'field_change', 'main_photo', NULL, 'IMG_17150172، 2000×2000', 'IMG_17150172، 808×808؛ دستبند کامل و مرکز قاب', 'accounts/dot-catalog/remediation-batch-001-run-04.md', NULL, 'فقط برش رایگان؛ آلبوم دست نخورده.'),
 ('r001-23475494-3', 'dot-catalog-r001-23475494', 3, '2026-12-12', '2026-12-12T20:03:01.554Z', 'submission', NULL, NULL, NULL, NULL, 'accounts/dot-catalog/remediation-batch-001-run-04.md', 'در حال بررسی', 'تأیید و خروج؛ پیام موفقیت و وضعیت با شناسهٔ دقیق راستی‌آزمایی شد. زمان کلیک مشاهده شد؛ نه مهر زمانی سرور.');
COMMIT;
