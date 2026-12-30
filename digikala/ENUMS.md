# رجیستری enum دیتابیس canonical (قاعدهٔ فروشنده، ۲۰۲۶-۱۲-۲۲)

هر وضعیت/حالت/دلیل/نوع متناهی باید enum قابل‌کوئری باشد: یا ستون کد تمیزِ اعتبارسنجی‌شده با `enum_registry` (converted) یا ستون مکمل `<col>_enum` کنار متن خام (complementary، نامنگاشت=`unknown`/`other`). منبع واحد مقادیر جدول `enum_registry` و فهرست ستون‌های تحت قاعده `enum_columns` است؛ مهاجرت/بازسازی: `digikala/enum_migration.py` (idempotent). مقدار تازهٔ مشروع در ستون converted: اول ردیفش در `enum_registry` درج شود، بعد نوشته شود.

## `action_product_role`
- ستون‌ها: `action_products.role` (converted)
- مقادیر: `basalam_refresh` (به‌روزرسانی باسلام), `buyer_question_answered` (پاسخ سؤال خریدار), `claimant` (مدعی), `duplicate_claimant` (مدعی تکراری), `holder` (دارنده), `keeper` (نگه‌دارنده), `loser` (بازندهٔ تکراری), `matched` (تطبیق‌یافته), `pending_subject` (موضوع در انتظار), `reference_price` (قیمت مرجع), `registered` (ثبت‌شده), `subject` (موضوع)

## `action_type`
- ستون‌ها: `actions.action_type` (converted)
- مقادیر: `basalam_daily_refresh` (basalam_daily_refresh), `buyer_question_answered` (پاسخ سؤال خریدار), `correction_blocked` (correction_blocked), `correction_submitted` (correction_submitted), `deletion_requested` (درخواست حذف ثبت‌شده), `duplicate_case_reclassified` (duplicate_case_reclassified), `duplicate_case_recorded` (duplicate_case_recorded), `duplicate_keeper_swap` (duplicate_keeper_swap), `mapping_moved_after_deletion` (mapping_moved_after_deletion), `match_recorded` (match_recorded), `match_transferred_seller_decision` (match_transferred_seller_decision), `match_transferred_seller_rule` (match_transferred_seller_rule), `matching_round` (matching_round), `price_blocked` (price_blocked), `price_change_intent` (price_change_intent), `price_changed` (price_changed), `pricing_ramp_applied` (pricing_ramp_applied), `pricing_ramp_first_step_retry` (pricing_ramp_first_step_retry), `pricing_ramp_intent` (pricing_ramp_intent), `pricing_ramp_verified_readback` (pricing_ramp_verified_readback), `reference_price_request` (reference_price_request), `registered` (ثبت‌شده), `registration_batch` (registration_batch), `registration_pending_verification` (registration_pending_verification), `registration_submitted` (registration_submitted), `support_ticket_filed` (support_ticket_filed), `support_ticket_replied` (پاسخ تیکت پشتیبانی), `stock_cap_intent` (قصد سقف موجودی), `stock_cap_applied` (سقف موجودی اعمال شد), `null_purchase_fixed` (اصلاح قیمت خرید خالی)

## `actor_account`
- ستون‌ها: `actions.actor` (converted), `answer_library.approved_by` (converted), `basalam_products.deleted_by` (complementary), `dk_products.deleted_by` (complementary), `dk_variants.deleted_by` (complementary), `duplicate_cases.recorded_by` (complementary), `matches.deleted_by` (complementary), `matches.matched_by` (complementary), `pricing_ramp.deleted_by` (complementary)
- مقادیر: `bot` (ربات), `seller` (فروشنده), `muse-main` (muse-main), `bale` (بله), `muse-thomas` (muse-thomas), `system` (سیستم), `telegram` (تلگرام), `unknown` (نامشخص), `muse-javad` (muse-javad)

## `allocation_confidence`
- ستون‌ها: `dk_shipment_items.confidence` (converted)
- مقادیر: `certain` (قطعی), `derived` (مشتق‌شده), `unknown` (نامشخص)

## `allocation_method`
- ستون‌ها: `dk_shipment_items.allocation_method` (converted)
- مقادیر: `explicit` (صریح), `fifo_commitment` (FIFO بر اساس مهلت تعهد), `fifo_partial` (FIFO جزئی), `unallocated` (تخصیص‌نیافته)

## `basalam_attribute_name`
- ستون‌ها: `basalam_attributes.name` (complementary)
- مقادیر: `material` (material), `suitable_for` (suitable_for), `other_notes` (other_notes), `dimensions` (dimensions), `color` (color), `brand` (brand), `usage` (usage), `size` (size), `care` (care), `unknown` (نامشخص)

## `basalam_category`
- ستون‌ها: `basalam_products.category_path` (complementary)
- مقادیر: `gemstones` (gemstones), `jewelry_women` (jewelry_women), `jewelry_men` (jewelry_men), `tasbih` (تسبیح), `jewelry_girls` (jewelry_girls), `accessory_women` (accessory_women), `accessory_men` (accessory_men), `macrame` (macrame), `bronze` (bronze), `knitting_tools` (knitting_tools), `enamel_tools` (enamel_tools), `leather_tools` (leather_tools), `sewing` (sewing), `accessory_girls` (accessory_girls), `accessory_boys` (accessory_boys), `mobile_accessory` (mobile_accessory), `prayer_cards` (prayer_cards), `glass` (glass), `brass` (brass), `glasses_men` (glasses_men), `stone_engraving` (stone_engraving), `unknown` (نامشخص)

## `basalam_status`
- ستون‌ها: `basalam_products.basalam_status` (complementary)
- مقادیر: `available` (در دسترس), `not_in_snapshot` (در اسنپ‌شات نیست), `unknown` (نامشخص)

## `basalam_vendor`
- ستون‌ها: `basalam_products.vendor` (complementary), `basalam_shop.vendor` (complementary)
- مقادیر: `javaheri_masih` (javaheri_masih), `unknown` (نامشخص)

## `boolean`
- ستون‌ها: `basalam_photo_scores.acceptable` (boolean), `basalam_product_main_photo.acceptable` (boolean), `basalam_product_photo_tags.active` (boolean), `basalam_products.free_shipping` (boolean), `basalam_products.in_stock` (boolean), `basalam_products.per_piece_wording` (boolean), `basalam_registration_park_tags.active` (boolean), `dk_photos.is_main` (boolean), `dk_price_history.active` (boolean), `dk_products.active` (boolean), `dk_products.fake` (boolean), `dk_products.is_owner` (boolean), `dk_products.not_in_panel` (boolean), `dk_shipment_items.ambiguous` (boolean), `dk_variants.active` (boolean), `dk_variants.is_archived` (boolean), `enum_registry.active` (boolean), `photo_recalibration_runs.promoted` (boolean)
- مقادیر: `0` (0), `1` (1)

## `brand`
- ستون‌ها: `dk_products.brand_title_fa` (complementary)
- مقادیر: `misc` (misc), `mehr_o_mah` (mehr_o_mah), `steel` (steel), `mark_gold` (mark_gold), `selin_kala` (selin_kala), `sangestoon` (sangestoon), `unknown` (نامشخص)

## `data_type`
- ستون‌ها: `data_dictionary.data_type` (converted)
- مقادیر: `INTEGER` (INTEGER), `REAL` (REAL), `TEXT` (TEXT)

## `deleted_reason_code`
- ستون‌ها: `basalam_products.deleted_reason` (complementary), `dk_products.deleted_reason` (complementary), `dk_variants.deleted_reason` (complementary), `matches.deleted_reason` (complementary), `pricing_ramp.deleted_reason` (complementary)
- مقادیر: `not_in_list_scan` (not_in_list_scan), `duplicate` (تکراری), `variant_gone` (variant_gone), `duplicate_loser_keeper_swap` (duplicate_loser_keeper_swap), `moderation_deleted` (حذف ممیزی), `other` (سایر)

## `delivery_type`
- ستون‌ها: `dk_shipments.delivery_type` (complementary)
- مقادیر: `digikala` (digikala), `mobile_warehouse` (mobile_warehouse), `seller` (فروشنده), `unknown` (نامشخص)

## `dimension_level`
- ستون‌ها: `dk_products.dimension_level` (complementary)
- مقادیر: `product` (کالا), `item` (قلم), `unknown` (نامشخص)

## `dk_attribute_group`
- ستون‌ها: `dk_attributes.group_title` (complementary)
- مقادیر: `specs` (specs), `necklace_women` (necklace_women), `unknown` (نامشخص)

## `dk_category`
- ستون‌ها: `dk_products.category_title` (complementary)
- مقادیر: `bracelet_unisex` (bracelet_unisex), `bracelet_women` (bracelet_women), `bracelet_men` (bracelet_men), `bracelet` (دستبند), `accessory_women` (accessory_women), `accessory` (خرجکار/ملزومات), `gemstone` (gemstone), `rough_stone` (rough_stone), `tasbih` (تسبیح), `pendant_unisex` (pendant_unisex), `pendant_women` (pendant_women), `pendant_men` (pendant_men), `necklace_unisex` (necklace_unisex), `necklace_women` (necklace_women), `necklace_men` (necklace_men), `earring_women` (earring_women), `ring_unisex` (ring_unisex), `ring_women` (ring_women), `ring_men` (ring_men), `chain_women` (chain_women), `set_women` (set_women), `bracelet_set_unisex` (bracelet_set_unisex), `anklet_women` (anklet_women), `decorative_other` (decorative_other), `massager` (massager), `hardware` (hardware), `unknown` (نامشخص)

## `dk_product_tags`
- ستون‌ها: `dk_products.tags_json` (complementary)
- مقادیر: `none` (هیچ‌کدام), `high_selling` (high_selling), `low_stock` (low_stock), `high_selling_low_stock` (high_selling_low_stock), `other` (سایر)

## `duplicate_case_status`
- ستون‌ها: `duplicate_cases.status` (converted)
- مقادیر: `deletion_requested` (درخواست حذف ثبت‌شده), `no_action` (بدون اقدام), `pending_decision` (در انتظار تصمیم فروشنده), `resolved` (تعیین تکلیف‌شده)

## `duplicate_decision`
- ستون‌ها: `duplicate_cases.decision` (complementary)
- مقادیر: `undecided` (undecided), `keeper_swap` (keeper_swap), `keeper_loser_named` (keeper_loser_named), `other` (سایر)

## `enrichment_field`
- ستون‌ها: `dk_field_provenance.table_name`+`field_name` (converted)
- مقادیر: `dk_products.rejection_reason` (دلیل رد کالا)، `dk_products.deleted_reason` (دلیل حذف کالا)، `matches.evidence` (شاهد تطبیق)، `matches.matched_on` (تاریخ تطبیق)، `duplicate_cases.evidence` (شاهد پرونده تکراری)، `model_codes.code` (کد مدل)، `dk_registration_experience.batch_no` (شماره دسته)

## `experience_confidence`
- ستون‌ها: `dk_registration_experience.confidence` (converted)
- مقادیر: `high` (بالا)، `medium` (متوسط)، `low` (پایین)

## `main_photo_method`
- ستون‌ها: `basalam_product_main_photo.method` (complementary)
- مقادیر: `highest_score` (بالاترین امتیاز), `other` (سایر)

## `manual_match_source`
- ستون‌ها: `manual_matches.source` (converted)
- مقادیر: `bot_link` (bot_link)

## `mask_model`
- ستون‌ها: `basalam_photo_mask_checks.model` (converted)
- مقادیر: `u2netp` (u2netp)

## `match_candidate_reason`
- ستون‌ها: `match_candidates.reason` (complementary)
- مقادیر: `pid_held_by_other_identity` (pid_held_by_other_identity), `equally_strong_candidates` (equally_strong_candidates), `duplicate_claimant_deletion_requested` (duplicate_claimant_deletion_requested), `duplicate_claimant_pending_decision` (duplicate_claimant_pending_decision), `deleted_or_duplicate_status` (deleted_or_duplicate_status), `strong_but_not_certain` (strong_but_not_certain), `weak_generic_title` (weak_generic_title), `unknown` (نامشخص)

## `match_method`
- ستون‌ها: `matches.match_method` (complementary)
- مقادیر: `recorded` (recorded), `title_exact` (title_exact), `title_near` (title_near), `source_evidence` (source_evidence), `seller_rule_match_before_deletion` (seller_rule_match_before_deletion), `photo_title` (photo_title), `title_strong` (title_strong), `recorded_claim_or_price_title` (recorded_claim_or_price_title), `manual_bot_link` (manual_bot_link), `photo_exact` (photo_exact), `model_code` (model_code), `title_series` (title_series), `title_fuzzy` (title_fuzzy), `photo_title_unique` (photo_title_unique), `title_numeric_exact` (title_numeric_exact), `title_core` (title_core), `title_unique` (title_unique), `legacy_registration_report` (legacy_registration_report), `title_tokens` (title_tokens), `title_exact_elimination` (title_exact_elimination), `seller_decision_duplicate_keeper` (seller_decision_duplicate_keeper), `seller_approved_keeper_swap` (seller_approved_keeper_swap), `price_title_keeper` (price_title_keeper), `photo_exact_title` (photo_exact_title), `photo_exact_live` (photo_exact_live), `model_code_numeric` (model_code_numeric), `duplicate_keeper_after_holder_deleted` (duplicate_keeper_after_holder_deleted), `description_stones` (description_stones), `registration_batch` (registration_batch), `matching_round` (matching_round), `unknown` (نامشخص)

## `model_category`
- ستون‌ها: `model_codes.category` (converted)
- مقادیر: `accessory` (خرجکار/ملزومات), `anklet` (پابند), `bead` (مهره), `bracelet` (دستبند), `chain` (زنجیر), `earring` (گوشواره), `necklace` (گردنبند), `pendant` (آویز), `ring` (انگشتر), `set` (ست), `tasbih` (تسبیح)

## `moderation_status`
- ستون‌ها: `dk_products.moderation_status` (complementary)
- مقادیر: `approved` (تأییدشده), `in_review` (در حال بررسی), `removed` (حذف‌شدهٔ ممیزی), `waiting_for_confirm` (در انتظار تأیید), `in_review_after_approved` (بررسی پس از تأیید), `edit_after_approved` (ویرایش پس از تأیید), `duplicate` (تکراری), `unknown` (نامشخص)

## `monitoring_actor`
- ستون‌ها: `monitoring_events.actor` (converted)
- مقادیر: `bale` (بله), `job` (job), `system` (سیستم), `telegram` (تلگرام)

## `monitoring_event_type`
- ستون‌ها: `monitoring_events.event_type` (converted)
- مقادیر: `activated` (activated), `alert` (alert), `alert_sent` (alert_sent), `blocked` (blocked), `canonical` (canonical), `catalog` (catalog), `changed` (changed), `checked` (checked), `created` (created), `cycle` (cycle), `deactivated` (deactivated), `deployed` (deployed), `divergence` (divergence), `dropped` (dropped), `evaluate` (evaluate), `failed` (failed), `filed` (filed), `finished` (finished), `handler_error` (handler_error), `health` (health), `heavy_cycle` (heavy_cycle), `light_panel_check` (light_panel_check), `manual_completed` (manual_completed), `missed` (missed), `polling` (polling), `question_answered` (question_answered), `ramp_step` (ramp_step), `recovered` (recovered), `recovery` (recovery), `reference_request` (reference_request), `reply` (reply), `restart` (restart), `restore_test` (restore_test), `shipment_created` (shipment_created), `shipment_received` (shipment_received), `shipment_status` (shipment_status), `source` (source), `source_error` (source_error), `started` (started), `status` (status), `supply_marked` (supply_marked), `update` (update), `watchdog` (watchdog)

## `monitoring_level`
- ستون‌ها: `monitoring_events.level` (converted)
- مقادیر: `critical` (critical), `debug` (اشکال‌زدایی), `error` (خطا), `info` (اطلاع), `warning` (هشدار)

## `monitoring_outcome`
- ستون‌ها: `monitoring_events.outcome` (complementary)
- مقادیر: `ok` (سالم), `incomplete` (ناقص), `complete` (کامل), `findings` (یافته‌ها), `http_error` (خطای HTTP), `canceled` (لغوشده), `processed` (پردازش‌شده), `sent` (sent), `received` (دریافت‌شده), `deleted` (حذف‌شده), `supplied` (supplied), `auto_delivered` (auto_delivered), `returned` (مرجوعی), `unknown` (نامشخص)

## `monitoring_subsystem`
- ستون‌ها: `monitoring_events.subsystem` (converted)
- مقادیر: `backup` (backup), `bot` (bot), `deploy` (deploy), `job` (job), `match` (match), `monitoring` (monitoring), `order` (order), `refresh` (refresh), `sync` (sync), `ticket` (ticket), `variant` (variant)

## `order_status`
- ستون‌ها: `dk_orders.status` (converted)
- مقادیر: `canceled` (لغوشده), `delivered` (delivered), `open` (open), `processed` (پردازش‌شده), `returned` (مرجوعی), `shipped` (shipped), `warehouse_received` (تحویل انبار شده), `awaiting_shipment` (در انتظار ارسال), `awaited_drop_off` (در انتظار تحویل), `delayed_drop_off` (تاخیر در تحویل), `pending` (در انتظار), `processing` (در حال پردازش), `edited` (ویرایش‌شده), `rejected` (ردشده), `registered_locally` (ثبت محلی (دستی))
- هشت مقدار آخر واژگان وضعیت سفارش ربات‌اند (`cache.ORDER_STATUS_FA`)؛ نبودنشان همگام‌سازی ربات↔canonical را در ۲۰۲۶-۱۲-۲۳ شکست (`awaiting_shipment`) و همان روز ثبت شدند. هر وضعیت تازهٔ سفارش اول اینجا و در `enum_registry` ثبت شود، بعد نوشته شود.

## `package_status`
- ستون‌ها: `dk_packages.status_key` (converted)
- مقادیر: `deleted` (حذف‌شده), `error` (خطا), `in_transit` (in_transit), `new` (جدید), `partially_received` (دریافت ناقص), `received` (دریافت‌شده), `rejected` (دریافت نشده)

## `panel_status`
- ستون‌ها: `dk_products.panel_status` (complementary), `dk_status_history.new_status` (complementary), `dk_status_history.old_status` (complementary)
- مقادیر: `approved` (تأییدشده), `in_review` (در حال بررسی), `needs_edit` (نیاز به ویرایش), `edit_after_approved` (ویرایش پس از تأیید), `needs_reedit` (نیاز به ویرایش مجدد), `deleted` (حذف‌شده), `duplicate` (تکراری), `in_review_after_approved` (بررسی پس از تأیید), `unknown` (نامشخص), `removed` (حذف‌شدهٔ ممیزی), `waiting_for_confirm` (در انتظار تأیید)

## `park_clear_reason`
- ستون‌ها: `basalam_registration_park_tags.clear_reason` (complementary)
- مقادیر: `new_photo` (new_photo), `title_changed` (title_changed), `manual` (manual), `other` (سایر)

## `park_reason_category`
- ستون‌ها: `basalam_registration_park_tags.reason_category` (converted)
- مقادیر: `duplicate` (تکراری), `moderation_deleted` (حذف ممیزی), `needs_new_photo` (عکس تازه لازم), `sale_unit_pack` (واحد فروش/پک ناهمخوان), `size_gold_claim` (سایز/ادعای طلا نامعلوم)

## `park_reason_code`
- ستون‌ها: `basalam_registration_park_tags.reason_code` (complementary)
- مقادیر: `single_bead_no_single_photo` (single_bead_no_single_photo), `prohibited_or_approved_price_list` (prohibited_or_approved_price_list), `wholesale_pack100_single_photo` (wholesale_pack100_single_photo), `wholesale_pack1000_single_photo` (wholesale_pack1000_single_photo), `text_incomplete_layout` (text_incomplete_layout), `stand_and_cropped` (stand_and_cropped), `set_no_complete_photo` (set_no_complete_photo), `ring_size_unknown_gold_claim` (ring_size_unknown_gold_claim), `pack10_photo6` (pack10_photo6), `pack100_single_photo` (pack100_single_photo), `pack100_photo6` (pack100_photo6), `mannequin_pile_only` (mannequin_pile_only), `extra_object_all_angles` (extra_object_all_angles), `chain_cropped` (chain_cropped), `duplicate_of` (duplicate_of), `unknown` (نامشخص)

## `park_tag`
- ستون‌ها: `basalam_registration_park_tags.tag` (converted)
- مقادیر: `digikala_registration_parked` (digikala_registration_parked)

## `payment_type`
- ستون‌ها: `dk_orders.payment_type` (converted)
- مقادیر: `cash` (cash), `credit` (credit)

## `photo_label`
- ستون‌ها: `basalam_photo_labels.label` (converted)
- مقادیر: `approved_history` (approved_history), `needs_reedit_history` (needs_reedit_history)

## `photo_label_source`
- ستون‌ها: `basalam_photo_labels.source` (complementary)
- مقادیر: `matches_approved` (matches_approved), `matches_needs_reedit` (matches_needs_reedit), `unknown` (نامشخص)

## `photo_outcome`
- ستون‌ها: `photo_outcome_feedback.outcome` (converted), `photo_outcomes.outcome` (converted)
- مقادیر: `approved` (تأییدشده), `deleted_unknown` (حذف‌شدهٔ ممیزی (دلیل نامشخص)), `in_review_pending` (در حال بررسی (در انتظار نتیجه)), `non_photo_rejected` (ردشده غیرعکسی), `photo_rejected` (ردشده به دلیل عکس), `unknown_rejected` (ردشده (دلیل خوانده نشده)), `photo_parked` (پارک عکسی)

## `photo_reason_code`
- ستون‌ها: `photo_outcomes.reason_codes` (complementary)
- مقادیر: `none` (هیچ‌کدام), `moderation_removed` (moderation_removed), `photo` (عکس), `other` (سایر), `unknown` (نامشخص)

## `photo_score_reason`
- ستون‌ها: `basalam_photo_scores.reasons_json` (complementary)
- مقادیر: `none` (هیچ‌کدام), `hand_or_model` (hand_or_model), `text_or_watermark` (text_or_watermark), `cropped` (cropped), `multiple_units` (multiple_units), `skin_tones` (skin_tones), `too_large_in_frame` (too_large_in_frame), `too_small_in_frame` (too_small_in_frame), `low_resolution` (low_resolution), `off_center` (off_center), `extra_objects` (extra_objects), `shadow` (shadow), `color_cast` (color_cast), `blur` (blur), `background` (background), `other` (سایر)

## `photo_tag`
- ستون‌ها: `basalam_product_photo_tags.tag` (converted)
- مقادیر: `digikala_photo_unregistrable` (قابل ثبت در دیجی‌کالا نیست — عکس), `photo_borderline_review` (مرزی — بازبینی بصری)

## `photo_tag_reason`
- ستون‌ها: `basalam_product_photo_tags.reason` (converted)
- مقادیر: `best_below_threshold` (بهترین عکس زیر حد), `no_photo` (بدون عکس)

## `platform`
- ستون‌ها: `bot_stock_confirmations.decided_by_platform` (converted), `dk_order_item_procurement.procured_by_platform` (converted), `manual_matches.matched_by` (complementary)
- مقادیر: `auto` (خودکار), `bale` (بله), `system` (سیستم), `telegram` (تلگرام), `unknown` (نامشخص)

## `pricing_blocked_reason`
- ستون‌ها: `pricing_ramp.blocked_reason` (complementary)
- مقادیر: `readback_mismatch` (readback_mismatch), `reference_price` (قیمت مرجع), `other` (سایر)

## `pricing_ramp_status`
- ستون‌ها: `pricing_ramp.status` (converted)
- مقادیر: `above` (بالاتر از هدف), `blocked` (مسدود), `excluded` (حذف‌شده از رمپ), `inactive` (غیرفعال), `no_price` (بدون قیمت), `no_variant` (بدون تنوع), `ramping` (در حال افزایش پلکانی), `reached` (به هدف رسیده)

## `promotion_status`
- ستون‌ها: `dk_promotions.status` (converted)
- مقادیر: `active` (active), `expired` (expired), `scheduled` (scheduled)

## `qc_status`
- ستون‌ها: `basalam_photos.qc_status` (converted), `dk_photos.qc_status` (converted)
- مقادیر: `failed` (failed), `passed` (passed), `pending` (pending)

## `record_source`
- ستون‌ها: `basalam_registration_park_tags.source` (complementary), `dk_photos.source` (complementary), `dk_price_history.source` (complementary), `dk_products.source` (complementary), `dk_returns.source` (complementary), `dk_shipment_items.source` (complementary), `dk_shipments.source` (complementary), `dk_status_history.source` (complementary), `dk_tickets.source` (complementary), `dk_variants.source` (complementary), `photo_outcomes.source` (complementary), `rejection_reasons.source` (complementary), `source_raw.source` (complementary)
- مقادیر: `seller-api` (seller-api), `bot-catalog` (bot-catalog), `digikala-seller-api` (digikala-seller-api), `bot-panel-scan` (bot-panel-scan), `seller_api` (seller_api), `bot` (ربات), `canonical_status` (canonical_status), `batch276_submission` (batch276_submission), `legacy-drafts` (legacy-drafts), `panel-tooltip-2026-12-22` (panel-tooltip-2026-12-22), `digikala-history` (digikala-history), `digikala-packages` (digikala-packages), `fifo-allocation` (fifo-allocation), `pricing-ramp-5pct` (pricing-ramp-5pct), `pricing-ramp-5pct-readback` (pricing-ramp-5pct-readback), `digikala-public-api` (digikala-public-api), `basalam` (basalam), `basalam-list` (basalam-list), `batch276` (batch276), `batch276-feedback` (batch276-feedback), `manual` (manual), `auto` (خودکار), `repo` (repo), `muse-main` (muse-main), `muse-thomas` (muse-thomas), `legacy_report` (legacy_report), `unknown` (نامشخص)

## `registration_event`
- ستون‌ها: `dk_registration_experience.event_type` (converted)
- مقادیر: `submitted` (ارسال برای بررسی)، `correction_submitted` (ارسال اصلاح)، `approved` (تأییدشده)، `photo_rejected` (ردشده به دلیل عکس)، `non_photo_rejected` (ردشده غیرعکسی)، `rejected_unknown` (ردشده با دلیل نامشخص)، `in_review` (در حال بررسی)، `photo_parked` (پارک عکس)، `parked` (پارک‌شده)، `blocked` (مسدود)، `duplicate` (تکراری)، `deletion_requested` (درخواست حذف)، `deleted` (حذف‌شده)، `score_recorded` (امتیاز عکس ثبت‌شده)

## `registration_reason`
- ستون‌ها: `dk_registration_event_reasons.reason_enum` (converted)
- مقادیر: `photo_reference_link` (لینک/نمونهٔ عکس مرجع کارشناس), `photo_duplicate_image` (عکس تکراری بین کالاها), `photo_wrong_product` (عکس کالای دیگر/ناهمخوان با کالا), `photo_album_mismatch` (ناهماهنگی آلبوم با عکس اصلی), `photo_album_count` (تعداد عکس آلبوم ناکافی), `photo_unit_count` (مغایرت تعداد در عکس با واحد فروش), `photo_hand_model` (دست/مدل/مانکن در عکس), `photo_text_watermark` (متن/لوگو/واترمارک در عکس), `photo_extra_object` (شیء اضافی/استند در عکس), `photo_background_color` (پس‌زمینهٔ رنگی/طرح‌دار (سفید لازم)), `photo_background` (پس‌زمینهٔ کثیف/لکه/نایکدست), `photo_shadow` (سایه در عکس), `photo_halo_edge` (هاله/دوربری/لبهٔ دندانه‌دار), `photo_crop_frame` (برش/خارج از کادر بودن کالا), `photo_occupancy` (اشغال قاب/چیدمان/وسط‌نبودن), `photo_angle_view` (زاویه/نمای نامناسب عکس), `photo_lighting_color` (نورپردازی/تغییر رنگ کالا در عکس), `photo_reflection_glare` (بازتاب/انعکاس نور در عکس), `photo_quality` (کیفیت/وضوح پایین عکس), `photo_size_format` (ابعاد/فرمت/حجم فایل عکس), `photo_missing` (نبود عکس/آپلودنشدن), `photo_main` (عکس اصلی (بدون ایراد مشخص)), `photo_album` (آلبوم عکس (بدون ایراد مشخص)), `photo_other` (عکس (مرحلهٔ عکس علامت‌دار، ایراد نامشخص)), `title_model_mismatch` (مغایرت مدل/عنوان با عکس یا کالا), `title_format` (فرمت/ساختار/نقص عنوان فارسی), `title_en` (عنوان انگلیسی), `title_promotional` (کلمات تبلیغاتی/تکرار در عنوان), `model_code` (فیلد/کد مدل (خالی، اشتباه، غیر یکتا)), `title` (عنوان (بدون ایراد مشخص)), `description_mismatch` (مغایرت شرح با عنوان/مشخصات/ادعای نادرست), `description_promotional` (متن تبلیغاتی/قیمت/گارانتی در شرح یا مشخصات), `description` (شرح/توضیحات (بدون ایراد مشخص)), `category` (دسته‌بندی/ماهیت کالا اشتباه), `brand_origin_country` (کشور مبدأ برند), `authenticity_non_original` (اصالت/نشان غیراصل/برند روی کالا), `brand` (برند (بدون ایراد مشخص)), `attributes_missing` (مشخصات/فیلد اجباری ناقص یا خالی), `material_wrong` (جنس/متریال اشتباه), `color_wrong` (رنگ اشتباه در مشخصات/عنوان), `stone_identity` (نوع/نام/هویت سنگ اشتباه یا نامشخص), `gender_suitable_for` (مناسب برای/جنسیت اشتباه), `size_wrong` (سایز/اندازهٔ اشتباه), `ring_size` (سایز انگشتر نامعلوم/اشتباه), `attributes_specs` (مشخصات/ویژگی‌ها (بدون ایراد مشخص)), `package_dimensions` (ابعاد/واحد ابعاد بسته‌بندی), `package_weight` (وزن بسته‌بندی), `product_dimensions` (ابعاد کالا), `dimensions_weight` (ابعاد/وزن (بدون ایراد مشخص)), `sales_unit_pack` (واحد فروش/پک/اقلام همراه), `price_reference` (قیمت مرجع), `price_out_of_band` (قیمت خارج از بازه/اشتباه), `stock` (موجودی), `variant` (تنوع (رنگ/سایز) اشتباه یا ناقص), `warranty` (گارانتی/ضمانت), `shipping_lead_time` (زمان آماده‌سازی/ارسال), `prohibited_approved_price` (کالای ممنوعه/نیازمند قیمت مصوب), `license_permit` (مجوز/مدرک لازم فروش), `moderation_policy` (نقض قوانین/محتوای نامناسب), `moderation_deleted` (حذف ممیزی), `duplicate` (کالای تکراری), `other` (سایر (متن خوانده‌شده، طبقه‌بندی‌نشدنی)), `unknown` (نامشخص (دلیل خوانده نشده))

## `registration_score_status`
- ستون‌ها: `dk_registration_coverage.score_status` (converted)
- مقادیر: `scored` (امتیاز دارد)، `unscored_no_match` (بی‌امتیاز — بدون تطبیق باسلام)، `unscored_no_basalam_photo` (بی‌امتیاز — کالای باسلام عکس ندارد)

## `rejection_category`
- ستون‌ها: `rejection_reasons.category` (converted)
- مقادیر: `category` (category), `spec` (spec), `photo_reference_link` (لینک/نمونهٔ عکس مرجع کارشناس), `photo_duplicate_image` (عکس تکراری بین کالاها), `photo_wrong_product` (عکس کالای دیگر/ناهمخوان با کالا), `photo_album_mismatch` (ناهماهنگی آلبوم با عکس اصلی), `photo_album_count` (تعداد عکس آلبوم ناکافی), `photo_unit_count` (مغایرت تعداد در عکس با واحد فروش), `photo_hand_model` (دست/مدل/مانکن در عکس), `photo_text_watermark` (متن/لوگو/واترمارک در عکس), `photo_extra_object` (شیء اضافی/استند در عکس), `photo_background_color` (پس‌زمینهٔ رنگی/طرح‌دار (سفید لازم)), `photo_background` (پس‌زمینهٔ کثیف/لکه/نایکدست), `photo_shadow` (سایه در عکس), `photo_halo_edge` (هاله/دوربری/لبهٔ دندانه‌دار), `photo_crop_frame` (برش/خارج از کادر بودن کالا), `photo_occupancy` (اشغال قاب/چیدمان/وسط‌نبودن), `photo_angle_view` (زاویه/نمای نامناسب عکس), `photo_lighting_color` (نورپردازی/تغییر رنگ کالا در عکس), `photo_reflection_glare` (بازتاب/انعکاس نور در عکس), `photo_quality` (کیفیت/وضوح پایین عکس), `photo_size_format` (ابعاد/فرمت/حجم فایل عکس), `photo_missing` (نبود عکس/آپلودنشدن), `photo_main` (عکس اصلی (بدون ایراد مشخص)), `photo_album` (آلبوم عکس (بدون ایراد مشخص)), `photo_other` (عکس (مرحلهٔ عکس علامت‌دار، ایراد نامشخص)), `title_model_mismatch` (مغایرت مدل/عنوان با عکس یا کالا), `title_format` (فرمت/ساختار/نقص عنوان فارسی), `title_en` (عنوان انگلیسی), `title_promotional` (کلمات تبلیغاتی/تکرار در عنوان), `model_code` (فیلد/کد مدل (خالی، اشتباه، غیر یکتا)), `title` (عنوان (بدون ایراد مشخص)), `description_mismatch` (مغایرت شرح با عنوان/مشخصات/ادعای نادرست), `description_promotional` (متن تبلیغاتی/قیمت/گارانتی در شرح یا مشخصات), `description` (شرح/توضیحات (بدون ایراد مشخص)), `category` (دسته‌بندی/ماهیت کالا اشتباه), `brand_origin_country` (کشور مبدأ برند), `authenticity_non_original` (اصالت/نشان غیراصل/برند روی کالا), `brand` (برند (بدون ایراد مشخص)), `attributes_missing` (مشخصات/فیلد اجباری ناقص یا خالی), `material_wrong` (جنس/متریال اشتباه), `color_wrong` (رنگ اشتباه در مشخصات/عنوان), `stone_identity` (نوع/نام/هویت سنگ اشتباه یا نامشخص), `gender_suitable_for` (مناسب برای/جنسیت اشتباه), `size_wrong` (سایز/اندازهٔ اشتباه), `ring_size` (سایز انگشتر نامعلوم/اشتباه), `attributes_specs` (مشخصات/ویژگی‌ها (بدون ایراد مشخص)), `package_dimensions` (ابعاد/واحد ابعاد بسته‌بندی), `package_weight` (وزن بسته‌بندی), `product_dimensions` (ابعاد کالا), `dimensions_weight` (ابعاد/وزن (بدون ایراد مشخص)), `sales_unit_pack` (واحد فروش/پک/اقلام همراه), `price_reference` (قیمت مرجع), `price_out_of_band` (قیمت خارج از بازه/اشتباه), `stock` (موجودی), `variant` (تنوع (رنگ/سایز) اشتباه یا ناقص), `warranty` (گارانتی/ضمانت), `shipping_lead_time` (زمان آماده‌سازی/ارسال), `prohibited_approved_price` (کالای ممنوعه/نیازمند قیمت مصوب), `license_permit` (مجوز/مدرک لازم فروش), `moderation_policy` (نقض قوانین/محتوای نامناسب), `moderation_deleted` (حذف ممیزی), `duplicate` (کالای تکراری), `other` (سایر (متن خوانده‌شده، طبقه‌بندی‌نشدنی)), `unknown` (نامشخص (دلیل خوانده نشده))

## `rejection_reason_code`
- ستون‌ها: `dk_products.rejection_reason` (complementary)
- مقادیر: `photo_reference_link` (لینک/نمونهٔ عکس مرجع کارشناس), `photo_duplicate_image` (عکس تکراری بین کالاها), `photo_wrong_product` (عکس کالای دیگر/ناهمخوان با کالا), `photo_album_mismatch` (ناهماهنگی آلبوم با عکس اصلی), `photo_album_count` (تعداد عکس آلبوم ناکافی), `photo_unit_count` (مغایرت تعداد در عکس با واحد فروش), `photo_hand_model` (دست/مدل/مانکن در عکس), `photo_text_watermark` (متن/لوگو/واترمارک در عکس), `photo_extra_object` (شیء اضافی/استند در عکس), `photo_background_color` (پس‌زمینهٔ رنگی/طرح‌دار (سفید لازم)), `photo_background` (پس‌زمینهٔ کثیف/لکه/نایکدست), `photo_shadow` (سایه در عکس), `photo_halo_edge` (هاله/دوربری/لبهٔ دندانه‌دار), `photo_crop_frame` (برش/خارج از کادر بودن کالا), `photo_occupancy` (اشغال قاب/چیدمان/وسط‌نبودن), `photo_angle_view` (زاویه/نمای نامناسب عکس), `photo_lighting_color` (نورپردازی/تغییر رنگ کالا در عکس), `photo_reflection_glare` (بازتاب/انعکاس نور در عکس), `photo_quality` (کیفیت/وضوح پایین عکس), `photo_size_format` (ابعاد/فرمت/حجم فایل عکس), `photo_missing` (نبود عکس/آپلودنشدن), `photo_main` (عکس اصلی (بدون ایراد مشخص)), `photo_album` (آلبوم عکس (بدون ایراد مشخص)), `photo_other` (عکس (مرحلهٔ عکس علامت‌دار، ایراد نامشخص)), `title_model_mismatch` (مغایرت مدل/عنوان با عکس یا کالا), `title_format` (فرمت/ساختار/نقص عنوان فارسی), `title_en` (عنوان انگلیسی), `title_promotional` (کلمات تبلیغاتی/تکرار در عنوان), `model_code` (فیلد/کد مدل (خالی، اشتباه، غیر یکتا)), `title` (عنوان (بدون ایراد مشخص)), `description_mismatch` (مغایرت شرح با عنوان/مشخصات/ادعای نادرست), `description_promotional` (متن تبلیغاتی/قیمت/گارانتی در شرح یا مشخصات), `description` (شرح/توضیحات (بدون ایراد مشخص)), `category` (دسته‌بندی/ماهیت کالا اشتباه), `brand_origin_country` (کشور مبدأ برند), `authenticity_non_original` (اصالت/نشان غیراصل/برند روی کالا), `brand` (برند (بدون ایراد مشخص)), `attributes_missing` (مشخصات/فیلد اجباری ناقص یا خالی), `material_wrong` (جنس/متریال اشتباه), `color_wrong` (رنگ اشتباه در مشخصات/عنوان), `stone_identity` (نوع/نام/هویت سنگ اشتباه یا نامشخص), `gender_suitable_for` (مناسب برای/جنسیت اشتباه), `size_wrong` (سایز/اندازهٔ اشتباه), `ring_size` (سایز انگشتر نامعلوم/اشتباه), `attributes_specs` (مشخصات/ویژگی‌ها (بدون ایراد مشخص)), `package_dimensions` (ابعاد/واحد ابعاد بسته‌بندی), `package_weight` (وزن بسته‌بندی), `product_dimensions` (ابعاد کالا), `dimensions_weight` (ابعاد/وزن (بدون ایراد مشخص)), `sales_unit_pack` (واحد فروش/پک/اقلام همراه), `price_reference` (قیمت مرجع), `price_out_of_band` (قیمت خارج از بازه/اشتباه), `stock` (موجودی), `variant` (تنوع (رنگ/سایز) اشتباه یا ناقص), `warranty` (گارانتی/ضمانت), `shipping_lead_time` (زمان آماده‌سازی/ارسال), `prohibited_approved_price` (کالای ممنوعه/نیازمند قیمت مصوب), `license_permit` (مجوز/مدرک لازم فروش), `moderation_policy` (نقض قوانین/محتوای نامناسب), `moderation_deleted` (حذف ممیزی), `duplicate` (کالای تکراری), `other` (سایر (متن خوانده‌شده، طبقه‌بندی‌نشدنی)), `unknown` (نامشخص (دلیل خوانده نشده)), `photo` (عکس (قدیمی))

## `return_reason`
- ستون‌ها: `dk_returns.reason` (complementary)
- مقادیر: `unspecified` (unspecified), `other` (سایر)

## `return_status`
- ستون‌ها: `dk_returns.status` (converted)
- مقادیر: `received` (دریافت‌شده), `refunded` (refunded), `returned` (مرجوعی)

## `scorer_version`
- ستون‌ها: `basalam_photo_scores.scorer_version` (complementary), `basalam_product_photo_tags.scorer_version` (complementary), `photo_outcome_feedback.scorer_version` (complementary), `photo_outcomes.scorer_version` (complementary), `photo_scoring_config.scorer_version` (complementary)
- مقادیر: `photo-score-v1` (photo-score-v1), `unknown` (نامشخص)

## `settlement_status`
- ستون‌ها: `dk_settlements.status` (converted)
- مقادیر: `canceled` (لغوشده), `paid` (paid), `waiting_for_paid` (در انتظار پرداخت)

## `shipment_status`
- ستون‌ها: `dk_shipments.status_key` (converted)
- مقادیر: `awaiting_shipment` (در انتظار ارسال), `canceled` (لغوشده), `deleted` (حذف‌شده), `delivered` (delivered), `error` (خطا), `in_transit` (in_transit), `new` (آماده ارسال/تحویل), `partially_received` (دریافت ناقص), `processed` (پردازش‌شده), `received` (دریافت‌شده), `rejected` (دریافت نشده), `returned` (مرجوعی)
- واژگان کامل وضعیت محموله (`shipments.SHIPMENT_STATUS_FILTERS` + `awaiting_shipment`)؛ نبودن `new` همگام‌سازی محموله‌ها را در ۲۰۲۶-۱۲-۲۴ شکست و همان روز با بقیهٔ واژگان ثبت شد. هر وضعیت تازهٔ محموله اول اینجا و در `enum_registry` ثبت شود، بعد نوشته شود.

## `shipment_type`
- ستون‌ها: `dk_shipments.shipment_type` (converted)
- مقادیر: `customer_parcel` (مرسوله مشتری), `warehouse_delivery` (تحویل به انبار)

## `shipping_type`
- ستون‌ها: `dk_orders.shipping_type` (converted)
- مقادیر: `digikala` (digikala), `seller` (فروشنده)

## `site_status`
- ستون‌ها: `dk_products.site_status` (complementary)
- مقادیر: `marketable` (قابل فروش), `unmarketable` (unmarketable), `unknown` (نامشخص)

## `source_entity`
- ستون‌ها: `source_raw.entity` (complementary)
- مقادیر: `product_card` (product_card), `product` (کالا), `variant` (variant), `product_public` (product_public), `product_detail` (product_detail), `order_item` (order_item), `order_history` (order_history), `package` (package), `question` (question), `shop` (shop), `performance` (performance), `settlement` (settlement), `duplicate_inventory` (duplicate_inventory), `unknown` (نامشخص)

## `status_title`
- ستون‌ها: `dk_orders.status_title` (complementary), `dk_packages.status_title` (complementary), `dk_shipments.status_title` (complementary)
- مقادیر: `canceled` (لغوشده), `processed` (پردازش‌شده), `returned` (مرجوعی), `deleted` (حذف‌شده), `received` (دریافت‌شده), `ready_to_ship` (ready_to_ship), `unknown` (نامشخص)

## `stock_block_reason`
- ستون‌ها: `bot_stock_confirmations.block_reason` (complementary)
- مقادیر: `low_basalam_stock` (low_basalam_stock), `ring_size_unknown` (ring_size_unknown), `existing_inactive_variant` (existing_inactive_variant), `existing_active_variant` (existing_active_variant), `variant_created` (variant_created), `title_mismatch` (title_mismatch), `reference_price` (قیمت مرجع), `bead_protocol` (bead_protocol), `other` (سایر)

## `stock_confirmation_source`
- ستون‌ها: `bot_stock_confirmations.source` (converted)
- مقادیر: `auto` (خودکار), `manual` (manual)

## `stock_confirmation_status`
- ستون‌ها: `bot_stock_confirmations.status` (converted)
- مقادیر: `blocked_bead_protocol` (blocked_bead_protocol), `blocked_existing_inactive` (blocked_existing_inactive), `blocked_no_variant` (blocked_no_variant), `blocked_reference_price_pending` (blocked_reference_price_pending), `blocked_reference_price_rejected` (blocked_reference_price_rejected), `blocked_ring_size` (blocked_ring_size), `blocked_title_mismatch` (blocked_title_mismatch), `done` (انجام‌شده), `done_existing` (انجام‌شده (تنوع موجود))

## `suppression_reason`
- ستون‌ها: `dk_variants.suppression_reason` (complementary)
- مقادیر: `price` (price), `stock` (stock), `other` (سایر)

## `ticket_category`
- ستون‌ها: `dk_tickets.category` (complementary)
- مقادیر: `reference_price` (قیمت مرجع), `spec_correction` (spec_correction), `product_edit` (product_edit), `other` (سایر)

## `ticket_status`
- ستون‌ها: `dk_tickets.status` (complementary)
- مقادیر: `new` (جدید), `in_review` (در حال بررسی), `closed` (closed), `answered` (answered), `unknown` (نامشخص), `awaiting_seller_feedback` (در انتظار نظر شما)

## `unit_type`
- ستون‌ها: `basalam_products.unit_type` (complementary)
- مقادیر: `piece` (عددی), `gram` (گرم), `pair` (جفت), `cm` (سانتی‌متر), `slice` (تکه (اسلایس)), `kg` (کیلوگرم), `meter` (متر), `unknown` (نامشخص)

## `warehouse`
- ستون‌ها: `dk_packages.warehouse_title` (complementary), `dk_shipments.warehouse_title` (complementary)
- مقادیر: `eslamshahr` (eslamshahr), `danesh_warehouse` (danesh_warehouse), `unspecified` (unspecified), `unknown` (نامشخص)

## `photo_check_code` / `photo_check_status` / `photo_check_reason` / `checker_version`
- ستون‌ها: `basalam_photo_checks` و `basalam_product_photo_checks` (converted، تریگر اعتبارسنجی).
- مقادیر: duplicate_photo/object_count/album_consistency؛ pass/fail/uncertain/not_applicable؛ ok/exact_duplicate_photo/near_duplicate_photo/count_mismatch/count_uncertain/unit_not_countable/album_count_mismatch/album_duplicate_photo/album_identity_uncertain/unreadable_file؛ photo-checks-v1. (۲۰۲۶-۱۲-۲۵، بچ ۳۷۱)
## `score_algorithm` / `ab_arm` / `ab_outcome`
- مقادیر: photo-score-v1 (A) و photo-score-v2-checks (B)؛ A/B؛ pending/submitted/approved/in_review/needs_edit/deleted/duplicate/parked.
