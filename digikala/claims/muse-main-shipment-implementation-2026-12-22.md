# Claim — shipment (محموله) implementation (muse-main, 2026-12-22)

Seller approved 2026-12-22 01:43 Tehran: «محموله را با همین پیشنهاد پیاده کن»
(logic report: accounts/muse-main/order-delivery-shipment-logic-2026-12-22.md).

Scope claimed:
- Canonical dk_shipments + dk_shipment_items (warehouse_delivery packages
  and customer_parcel shipments), explicit FIFO allocation with confidence,
  ambiguous allocation recorded, never silently guessed.
- 15-min refresh sync packages+products and history shipment_ids;
  backfill from source_raw; canonical→bot materialization; repo export
  sanitized; sync_health content equality includes shipments.
- Bot: order-detail «محموله‌ها», shipments list (managers + Milad within
  orders), uncovered-item deadline alert managers only, monitoring events.
- Tests, version bump, deploy, release note, docs, commit/push.

Status: done 2026-12-22 — bot v1.19.0 live, preflight 44/44, 38 shipments/84 items live, sync_health ok, release note sent.
