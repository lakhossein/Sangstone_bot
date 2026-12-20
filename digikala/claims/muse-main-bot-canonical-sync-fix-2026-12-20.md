# muse-main claim — bot canonical sync fix (2026-12-20)

Seller 14:58 Tehran: «الآن همچنان در ربات آونتورین تطبیق نداره!» — DKP-23578584 ↔ pid 17552721 is in canonical but bot seed/catalog/map still stale (1,844 vs 1,870).

Claimed by muse-main: root-cause fix of canonical→bot sync (canonical_sync format, reconcile seed authority, regen script source), regenerate bot seeds from canonical, bot patch release, verify refresh does not revert. No panel price writes; pricing-ramp retry tonight untouched.
