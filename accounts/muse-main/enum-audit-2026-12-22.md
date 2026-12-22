# ممیزی enum کل دیتابیس canonical — ۲۰۲۶-۱۲-۲۲ (muse-main)

دستور فروشنده: enum قابل‌کوئری در کل دیتابیس؛ تبدیل در صورت امکان، وگرنه ستون مکمل enum کنار ستون فعلی.

## معماری انتخاب‌شده
- `enum_registry(domain,value,label_fa,description,sort_order,active)`: منبع واحد؛ ۷۳ دامنه، ۴۹۶ مقدار. سند انسانی: `digikala/ENUMS.md`.
- `enum_columns`: فهرست هر ستون تحت قاعده و نوعش.
- **converted (۳۹ ستون)**: کد تمیز داخلی؛ تریگر BEFORE INSERT/UPDATE مقدار را برابر رجیستری اعتبارسنجی می‌کند (معادل CHECK/FK بدون بازسازی ۴۰+ جدول زیر نویسندهٔ زنده؛ مقدار تازه = اول درج در رجیستری).
- **complementary (۷۱ ستون)**: متن خام/فارسی یا منبع خارجی دست‌نخورده می‌ماند؛ `<col>_enum` ایندکس‌دار با تریگر AFTER همگام می‌شود؛ نامنگاشت=`unknown`/`other` و شمرده می‌شود، حدس ممنوع. نویسنده‌های پنل/باسلام/اکانت دیگر با مقدار تازه نمی‌شکنند.
- **boolean (۱۸ پرچم)**: اعتبارسنجی ۰/۱ با تریگر.
- خارج از دامنه با دلیل: عنوان/شرح/URL/شناسه (DKP/pid/کد مدل/پیشوند)، JSON خام (`source_raw`، payloadها؛ کدهای داخل JSONهای مهم ستون enum گرفتند)، `meta_kv` (کلید-مقدار)، FTS، نام گزینه‌های باسلام و نام ویژگی‌های دیجی‌کالا (واژگان باز منبع خارجی؛ نام ویژگی باسلام و گروه ویژگی دیجی‌کالا enum گرفتند).

## پوشش و راستی‌آزمایی
- هر ۷۱ ستون مکمل: unknown/other = **۰** در دادهٔ فعلی؛ null فقط جایی که متن خام null است.
- شمارش ردیف همهٔ جدول‌ها قبل/بعد یکسان (جز schema_migrations +۱ نسخهٔ ۸)؛ integrity ok، FK تمیز؛ تطبیق ۲٬۰۲۸ و صف ثبت ۲۳۶ ثابت.
- تست تریگر: مقدار نامعتبر `photo_outcomes.outcome` رد شد؛ وضعیت خارجی تازه در `panel_status` پذیرفته و `panel_status_enum='unknown'` شد؛ پرچم بولی ۷ رد شد.
- خروجی `canonical.sql` بازتولید و روی دیتابیس خالی بازیابی شد: شمارش همهٔ جدول‌های خروجی برابر، ۲۵۶ تریگر enum برگشت، مقدار نامعتبر در بازیابی هم رد شد. `products.sql` معنایی عوض نشد.
- sync_health ربات: ok با برابری هش محتوا. کد ربات عوض نشد (تریگرها نویسنده‌ها را پوشش می‌دهند)؛ نسخهٔ تازه لازم نبود. اسکریپت‌ها به پوشهٔ ربات هم کپی شدند.
- پشتیبان پیش از مهاجرت: `work/enum-audit/canonical-pre-enum-2026-12-22.db`؛ مهاجرت idempotent و دوباره اجرا شد.

## نمونه کوئری
```sql
SELECT panel_status_enum, count(*) FROM dk_products GROUP BY 1; -- deleted=126, in_review=486, needs_edit=1835 ...
SELECT reason_category, count(*) FROM basalam_registration_park_tags WHERE active=1 GROUP BY 1;
SELECT outcome, count(*) FROM photo_outcomes GROUP BY 1; -- approved 343, deleted_unknown 2, photo_rejected 2 ...
SELECT * FROM enum_registry WHERE domain='panel_status';
```

## ستون‌ها به تفکیک تصمیم
### تبدیل‌شده (اعتبارسنجی رجیستری)
- `action_products.role` [action_product_role]: basalam_refresh, buyer_question_answered, claimant, duplicate_claimant, holder, keeper, loser, matched, pending_subject, reference_price, registered, subject
- `actions.action_type` [action_type]: basalam_daily_refresh, buyer_question_answered, correction_blocked, correction_submitted, deletion_requested, duplicate_case_reclassified, duplicate_case_recorded, duplicate_keeper_swap, mapping_moved_after_deletion, match_recorded, match_transferred_seller_decision, match_transferred_seller_rule, matching_round, price_blocked, price_change_intent, price_changed, pricing_ramp_applied, pricing_ramp_first_step_retry, pricing_ramp_intent, pricing_ramp_verified_readback, reference_price_request, registered, registration_batch, registration_pending_verification, registration_submitted, support_ticket_filed
- `actions.actor` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `answer_library.approved_by` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `basalam_photo_labels.label` [photo_label]: approved_history, needs_reedit_history
- `basalam_photo_mask_checks.model` [mask_model]: u2netp
- `basalam_photos.qc_status` [qc_status]: failed, passed, pending
- `basalam_product_photo_tags.reason` [photo_tag_reason]: best_below_threshold, no_photo
- `basalam_product_photo_tags.tag` [photo_tag]: digikala_photo_unregistrable, photo_borderline_review
- `basalam_registration_park_tags.reason_category` [park_reason_category]: duplicate, moderation_deleted, needs_new_photo, sale_unit_pack, size_gold_claim
- `basalam_registration_park_tags.tag` [park_tag]: digikala_registration_parked
- `bot_stock_confirmations.decided_by_platform` [platform]: auto, bale, system, telegram, unknown
- `bot_stock_confirmations.source` [stock_confirmation_source]: auto, manual
- `bot_stock_confirmations.status` [stock_confirmation_status]: blocked_bead_protocol, blocked_existing_inactive, blocked_no_variant, blocked_reference_price_pending, blocked_reference_price_rejected, blocked_ring_size, blocked_title_mismatch, done, done_existing
- `data_dictionary.data_type` [data_type]: INTEGER, REAL, TEXT
- `dk_order_item_procurement.procured_by_platform` [platform]: auto, bale, system, telegram, unknown
- `dk_orders.payment_type` [payment_type]: cash, credit
- `dk_orders.shipping_type` [shipping_type]: digikala, seller
- `dk_orders.status` [order_status]: canceled, delivered, open, processed, returned, shipped, warehouse_received
- `dk_packages.status_key` [package_status]: deleted, in_transit, new, received
- `dk_photos.qc_status` [qc_status]: failed, passed, pending
- `dk_promotions.status` [promotion_status]: active, expired, scheduled
- `dk_returns.status` [return_status]: received, refunded, returned
- `dk_settlements.status` [settlement_status]: canceled, paid, waiting_for_paid
- `dk_shipment_items.allocation_method` [allocation_method]: explicit, fifo_commitment
- `dk_shipment_items.confidence` [allocation_confidence]: certain, derived
- `dk_shipments.shipment_type` [shipment_type]: customer_parcel, warehouse_delivery
- `dk_shipments.status_key` [shipment_status]: canceled, deleted, delivered, in_transit, processed, received, returned
- `duplicate_cases.status` [duplicate_case_status]: deletion_requested, no_action, pending_decision, resolved
- `manual_matches.source` [manual_match_source]: bot_link
- `model_codes.category` [model_category]: accessory, anklet, bead, bracelet, chain, earring, necklace, pendant, ring, set, tasbih
- `monitoring_events.actor` [monitoring_actor]: bale, job, system, telegram
- `monitoring_events.event_type` [monitoring_event_type]: alert, canonical, catalog, cycle, evaluate, finished, heavy_cycle, light_panel_check, manual_completed, recovery, shipment_created, source, source_error, supply_marked, update
- `monitoring_events.level` [monitoring_level]: critical, debug, error, info, warning
- `monitoring_events.subsystem` [monitoring_subsystem]: bot, job, match, monitoring, order, refresh, sync
- `photo_outcome_feedback.outcome` [photo_outcome]: approved, deleted_unknown, in_review_pending, non_photo_rejected, photo_rejected
- `photo_outcomes.outcome` [photo_outcome]: approved, deleted_unknown, in_review_pending, non_photo_rejected, photo_rejected
- `pricing_ramp.status` [pricing_ramp_status]: above, blocked, excluded, inactive, no_price, no_variant, ramping, reached
- `rejection_reasons.category` [rejection_category]: category, duplicate, other, photo, prohibited_or_approved_price, spec, title

### مکمل `_enum`
- `basalam_attributes.name` → `name_enum` [basalam_attribute_name]: material, suitable_for, other_notes, dimensions, color, brand, usage, size, care, unknown
- `basalam_photo_labels.source` → `source_enum` [photo_label_source]: matches_approved, matches_needs_reedit, unknown
- `basalam_photo_scores.reasons_json` → `reasons_json_enum` [photo_score_reason]: none, hand_or_model, text_or_watermark, cropped, multiple_units, skin_tones, too_large_in_frame, too_small_in_frame, low_resolution, off_center, extra_objects, shadow, color_cast, blur, background, other
- `basalam_photo_scores.scorer_version` → `scorer_version_enum` [scorer_version]: photo-score-v1, unknown
- `basalam_product_main_photo.method` → `method_enum` [main_photo_method]: highest_score, other
- `basalam_product_photo_tags.scorer_version` → `scorer_version_enum` [scorer_version]: photo-score-v1, unknown
- `basalam_products.basalam_status` → `basalam_status_enum` [basalam_status]: available, not_in_snapshot, unknown
- `basalam_products.category_path` → `category_path_enum` [basalam_category]: gemstones, jewelry_women, jewelry_men, tasbih, jewelry_girls, accessory_women, accessory_men, macrame, bronze, knitting_tools, enamel_tools, leather_tools, sewing, accessory_girls, accessory_boys, mobile_accessory, prayer_cards, glass, brass, glasses_men, stone_engraving, unknown
- `basalam_products.deleted_by` → `deleted_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `basalam_products.deleted_reason` → `deleted_reason_enum` [deleted_reason_code]: not_in_list_scan, duplicate, variant_gone, duplicate_loser_keeper_swap, moderation_deleted, other
- `basalam_products.unit_type` → `unit_type_enum` [unit_type]: piece, gram, pair, cm, slice, kg, meter, unknown
- `basalam_products.vendor` → `vendor_enum` [basalam_vendor]: javaheri_masih, unknown
- `basalam_registration_park_tags.clear_reason` → `clear_reason_enum` [park_clear_reason]: new_photo, title_changed, manual, other
- `basalam_registration_park_tags.reason_code` → `reason_code_enum` [park_reason_code]: single_bead_no_single_photo, prohibited_or_approved_price_list, wholesale_pack100_single_photo, wholesale_pack1000_single_photo, text_incomplete_layout, stand_and_cropped, set_no_complete_photo, ring_size_unknown_gold_claim, pack10_photo6, pack100_single_photo, pack100_photo6, mannequin_pile_only, extra_object_all_angles, chain_cropped, duplicate_of, unknown
- `basalam_registration_park_tags.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `basalam_shop.vendor` → `vendor_enum` [basalam_vendor]: javaheri_masih, unknown
- `bot_stock_confirmations.block_reason` → `block_reason_enum` [stock_block_reason]: low_basalam_stock, ring_size_unknown, existing_inactive_variant, existing_active_variant, variant_created, title_mismatch, reference_price, bead_protocol, other
- `dk_attributes.group_title` → `group_title_enum` [dk_attribute_group]: specs, necklace_women, unknown
- `dk_orders.status_title` → `status_title_enum` [status_title]: canceled, processed, returned, deleted, received, ready_to_ship, unknown
- `dk_packages.status_title` → `status_title_enum` [status_title]: canceled, processed, returned, deleted, received, ready_to_ship, unknown
- `dk_packages.warehouse_title` → `warehouse_title_enum` [warehouse]: eslamshahr, danesh_warehouse, unspecified, unknown
- `dk_photos.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_price_history.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_products.brand_title_fa` → `brand_title_fa_enum` [brand]: misc, mehr_o_mah, steel, mark_gold, selin_kala, sangestoon, unknown
- `dk_products.category_title` → `category_title_enum` [dk_category]: bracelet_unisex, bracelet_women, bracelet_men, bracelet, accessory_women, accessory, gemstone, rough_stone, tasbih, pendant_unisex, pendant_women, pendant_men, necklace_unisex, necklace_women, necklace_men, earring_women, ring_unisex, ring_women, ring_men, chain_women, set_women, bracelet_set_unisex, anklet_women, decorative_other, massager, hardware, unknown
- `dk_products.deleted_by` → `deleted_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `dk_products.deleted_reason` → `deleted_reason_enum` [deleted_reason_code]: not_in_list_scan, duplicate, variant_gone, duplicate_loser_keeper_swap, moderation_deleted, other
- `dk_products.dimension_level` → `dimension_level_enum` [dimension_level]: product, item, unknown
- `dk_products.moderation_status` → `moderation_status_enum` [moderation_status]: approved, in_review, removed, waiting_for_confirm, in_review_after_approved, edit_after_approved, duplicate, unknown
- `dk_products.panel_status` → `panel_status_enum` [panel_status]: approved, in_review, needs_edit, edit_after_approved, needs_reedit, deleted, duplicate, in_review_after_approved, unknown, removed, waiting_for_confirm
- `dk_products.rejection_reason` → `rejection_reason_enum` [rejection_reason_code]: prohibited_or_approved_price, photo, title, other
- `dk_products.site_status` → `site_status_enum` [site_status]: marketable, unmarketable, unknown
- `dk_products.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_products.tags_json` → `tags_json_enum` [dk_product_tags]: none, high_selling, low_stock, high_selling_low_stock, other
- `dk_returns.reason` → `reason_enum` [return_reason]: unspecified, other
- `dk_returns.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_shipment_items.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_shipments.delivery_type` → `delivery_type_enum` [delivery_type]: digikala, mobile_warehouse, seller, unknown
- `dk_shipments.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_shipments.status_title` → `status_title_enum` [status_title]: canceled, processed, returned, deleted, received, ready_to_ship, unknown
- `dk_shipments.warehouse_title` → `warehouse_title_enum` [warehouse]: eslamshahr, danesh_warehouse, unspecified, unknown
- `dk_status_history.new_status` → `new_status_enum` [panel_status]: approved, in_review, needs_edit, edit_after_approved, needs_reedit, deleted, duplicate, in_review_after_approved, unknown, removed, waiting_for_confirm
- `dk_status_history.old_status` → `old_status_enum` [panel_status]: approved, in_review, needs_edit, edit_after_approved, needs_reedit, deleted, duplicate, in_review_after_approved, unknown, removed, waiting_for_confirm
- `dk_status_history.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_tickets.category` → `category_enum` [ticket_category]: reference_price, spec_correction, product_edit, other
- `dk_tickets.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_tickets.status` → `status_enum` [ticket_status]: new, in_review, closed, answered, unknown
- `dk_variants.deleted_by` → `deleted_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `dk_variants.deleted_reason` → `deleted_reason_enum` [deleted_reason_code]: not_in_list_scan, duplicate, variant_gone, duplicate_loser_keeper_swap, moderation_deleted, other
- `dk_variants.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `dk_variants.suppression_reason` → `suppression_reason_enum` [suppression_reason]: price, stock, other
- `duplicate_cases.decision` → `decision_enum` [duplicate_decision]: undecided, keeper_swap, keeper_loser_named, other
- `duplicate_cases.recorded_by` → `recorded_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `manual_matches.matched_by` → `matched_by_enum` [platform]: auto, bale, system, telegram, unknown
- `match_candidates.reason` → `reason_enum` [match_candidate_reason]: pid_held_by_other_identity, equally_strong_candidates, duplicate_claimant_deletion_requested, duplicate_claimant_pending_decision, deleted_or_duplicate_status, strong_but_not_certain, weak_generic_title, unknown
- `matches.deleted_by` → `deleted_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `matches.deleted_reason` → `deleted_reason_enum` [deleted_reason_code]: not_in_list_scan, duplicate, variant_gone, duplicate_loser_keeper_swap, moderation_deleted, other
- `matches.match_method` → `match_method_enum` [match_method]: recorded, title_exact, title_near, source_evidence, seller_rule_match_before_deletion, photo_title, title_strong, recorded_claim_or_price_title, manual_bot_link, photo_exact, model_code, title_series, title_fuzzy, photo_title_unique, title_numeric_exact, title_core, title_unique, legacy_registration_report, title_tokens, title_exact_elimination, seller_decision_duplicate_keeper, seller_approved_keeper_swap, price_title_keeper, photo_exact_title, photo_exact_live, model_code_numeric, duplicate_keeper_after_holder_deleted, description_stones, registration_batch, matching_round, unknown
- `matches.matched_by` → `matched_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `monitoring_events.outcome` → `outcome_enum` [monitoring_outcome]: ok, incomplete, complete, findings, http_error, canceled, processed, sent, received, deleted, supplied, auto_delivered, returned, unknown
- `photo_outcome_feedback.scorer_version` → `scorer_version_enum` [scorer_version]: photo-score-v1, unknown
- `photo_outcomes.reason_codes` → `reason_codes_enum` [photo_reason_code]: none, moderation_removed, photo, other
- `photo_outcomes.scorer_version` → `scorer_version_enum` [scorer_version]: photo-score-v1, unknown
- `photo_outcomes.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `photo_scoring_config.scorer_version` → `scorer_version_enum` [scorer_version]: photo-score-v1, unknown
- `pricing_ramp.blocked_reason` → `blocked_reason_enum` [pricing_blocked_reason]: readback_mismatch, reference_price, other
- `pricing_ramp.deleted_by` → `deleted_by_enum` [actor_account]: bot, seller, muse-main, bale, muse-thomas, redacted, system, telegram, unknown
- `pricing_ramp.deleted_reason` → `deleted_reason_enum` [deleted_reason_code]: not_in_list_scan, duplicate, variant_gone, duplicate_loser_keeper_swap, moderation_deleted, other
- `rejection_reasons.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown
- `source_raw.entity` → `entity_enum` [source_entity]: product_card, product, variant, product_public, product_detail, order_item, order_history, package, question, shop, performance, settlement, duplicate_inventory, unknown
- `source_raw.source` → `source_enum` [record_source]: seller-api, bot-catalog, digikala-seller-api, bot-panel-scan, seller_api, bot, canonical_status, batch276_submission, legacy-drafts, panel-tooltip-2026-12-22, digikala-history, digikala-packages, fifo-allocation, pricing-ramp-5pct, pricing-ramp-5pct-readback, digikala-public-api, basalam, basalam-list, batch276, batch276-feedback, manual, auto, repo, muse-main, muse-thomas, legacy_report, unknown

### پرچم بولی ۰/۱
- `basalam_photo_scores.acceptable` [boolean]: 0, 1
- `basalam_product_main_photo.acceptable` [boolean]: 0, 1
- `basalam_product_photo_tags.active` [boolean]: 0, 1
- `basalam_products.free_shipping` [boolean]: 0, 1
- `basalam_products.in_stock` [boolean]: 0, 1
- `basalam_products.per_piece_wording` [boolean]: 0, 1
- `basalam_registration_park_tags.active` [boolean]: 0, 1
- `dk_photos.is_main` [boolean]: 0, 1
- `dk_price_history.active` [boolean]: 0, 1
- `dk_products.active` [boolean]: 0, 1
- `dk_products.fake` [boolean]: 0, 1
- `dk_products.is_owner` [boolean]: 0, 1
- `dk_products.not_in_panel` [boolean]: 0, 1
- `dk_shipment_items.ambiguous` [boolean]: 0, 1
- `dk_variants.active` [boolean]: 0, 1
- `dk_variants.is_archived` [boolean]: 0, 1
- `enum_registry.active` [boolean]: 0, 1
- `photo_recalibration_runs.promoted` [boolean]: 0, 1
