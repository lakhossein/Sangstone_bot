#!/usr/bin/env python3
"""Fix-previous queue ordered by score + recorded rejection reasons.

Seller order 2026-12-28 (algorithm optimization); design from
algorithm-vs-reasons-2026-12-28.md section 5: ordering the
fix-previous campaign by score_b alone is wrong, because the top of
that list is mostly products whose source photo scored well but whose
submitted photo was rejected for pipeline defects, while quick field
fixes and single-reason products sit below hard new-photo cases.

Queue = dk_products in needs_edit / needs_reedit with reasons recorded
from the panel API extraction (dk_registration_event_reasons,
source='panel-api:product-edit:2026-12-28', not soft-deleted).
Products without recorded panel-api reasons are NOT in the queue:
never resubmit blind, read the reason first.

Tiers (precedence top to bottom; a product gets exactly one tier):

  3  any HARD_NEW_PHOTO reason (or 'unknown', i.e. unread): needs a
     new/different photo or a manual decision first; park last.
     This wins over the single-reason rule: a lone photo_quality
     still needs a photo we do not have, so it does not jump the
     queue just for being single. (Review count for the core hard
     set quality/lighting/glare/hand/angle/unit/album_count was
     1,053 of 2,302 read products.)
  1  no photo defect: every reason is a non-photo field reason or
     'other' (read but unclassifiable, quick manual look); or a
     single (non-hard) reason. Quick wins first. (Review: 69
     no-photo-reason, 603 single-reason, overlapping groups.)
  2  pipeline/field only: every reason is in PIPELINE_FIELD, i.e.
     fixable by re-running the local photo pipeline
     (background/occupancy/halo/crop/shadow/...) plus field edits,
     no new photo needed. (Review: ~1,201 such products before
     tier-1 products are taken out.)
  3  anything else (e.g. pipeline reasons mixed with moderation /
     duplicate / 'other'): manual/park, not a blind resubmission.

Within a tier: score_b descending (Basalam main-photo score of the
matched pid); unmatched products and matched products without a
score_b sort last within the tier and are flagged in ``flags``
('unmatched' / 'no_score'; 'no_stock' when a matched pid has no live
basalam_products row). Ties break by dkp for determinism. Stock is
reported, not filtered or sorted on: the campaign applies its own
stock gate on top of this ordering.

Read-only: this module never writes to canonical. QUEUE_VIEW_SQL is
provided as a string for whoever owns the schema to apply; it is not
applied here.
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from collections import Counter
from pathlib import Path
from urllib.parse import quote

sys.path.insert(0, str(Path(__file__).resolve().parent))
from registration_log import REASON_TAXONOMY  # noqa: E402

REASON_SOURCE = "panel-api:product-edit:2026-12-28"
QUEUE_STATUSES = ("needs_edit", "needs_reedit")
DEFAULT_DB = Path.home() / "workspace/sangstonebot/data/canonical.db"

# Reasons that need a new/different photo (or, for the generic
# photo_main/photo_other, an unspecified photo defect that must be
# read before anyone can fix it). The local pipeline cannot repair
# these from the existing source photo, and we have no new photos,
# so these park in tier 3. Core set from the 2026-12-28 review:
# quality/lighting/glare/hand/angle/unit/album; the rest are the
# remaining taxonomy photo codes with the same property.
HARD_NEW_PHOTO = frozenset({
    "photo_quality",            # blur/low resolution in source
    "photo_lighting_color",     # lighting changed product colour
    "photo_reflection_glare",   # glare burned into source
    "photo_hand_model",         # hand/model in frame
    "photo_angle_view",         # wrong angle/view
    "photo_unit_count",         # count in photo != sale unit
    "photo_album_count",        # album needs more photos
    "photo_album_mismatch",     # album shows different design/model
    "photo_album",              # generic album defect (unspecified)
    "photo_wrong_product",      # photo of another product
    "photo_duplicate_image",    # same photo as another product
    "photo_text_watermark",     # text/logo/watermark on source
    "photo_missing",            # no photo at all
    "photo_main",               # generic main-photo defect, unread
    "photo_other",              # photo step flagged, defect unread
})

# Reasons fixable without a new photo: local pipeline rework of the
# existing photo plus non-photo field edits. photo_reference_link is
# the expert's sample link, not a defect by itself; it rides along
# with the real defect and never blocks tier 2 on its own.
PIPELINE_FIELD = frozenset({
    # pipeline-fixable photo defects
    "photo_background",         # dirty/uneven background -> whiten
    "photo_background_color",   # coloured background -> whiten
    "photo_occupancy",          # frame occupancy/centering
    "photo_halo_edge",          # halo/jagged cutout edge
    "photo_crop_frame",         # cropped / out of frame
    "photo_shadow",             # residual shadow around cutout
    "photo_extra_object",       # stand/box beside product -> cutout
    "photo_size_format",        # dimensions/format -> re-encode
    "photo_reference_link",     # expert sample link, not a defect
    # non-photo field edits (every non_photo taxonomy code)
    "title_model_mismatch",
    "title_format",
    "title_en",
    "title_promotional",
    "model_code",
    "title",
    "description_mismatch",
    "description_promotional",
    "description",
    "category",
    "brand_origin_country",
    "authenticity_non_original",
    "brand",
    "attributes_missing",
    "material_wrong",
    "color_wrong",
    "stone_identity",
    "gender_suitable_for",
    "size_wrong",
    "ring_size",
    "attributes_specs",
    "package_dimensions",
    "package_weight",
    "product_dimensions",
    "dimensions_weight",
    "sales_unit_pack",
    "price_reference",
    "price_out_of_band",
    "stock",
    "variant",
    "warranty",
    "shipping_lead_time",
})

# Taxonomy codes in neither set: moderation (4), duplicate, other,
# unknown. 'other' alone/with field reasons is tier 1 (quick manual
# look); moderation/duplicate/unknown mixed with anything else park
# in tier 3. test_fix_queue asserts this stays exactly the taxonomy
# remainder, so a new taxonomy code forces a conscious classification
# here instead of silently landing in a tier.
REST_CODES = frozenset(REASON_TAXONOMY) - HARD_NEW_PHOTO - PIPELINE_FIELD

_NON_PHOTO = frozenset(
    code for code, (group, *_rest) in REASON_TAXONOMY.items()
    if group == "non_photo")
# Tier-1 "no photo defect": field reasons plus read-but-unclassifiable.
NO_PHOTO_DEFECT = _NON_PHOTO | {"other"}


def classify_tier(reasons):
    """(tier, tier_reason) for one product's reason codes."""
    codes = set(reasons)
    hard = sorted(codes & HARD_NEW_PHOTO)
    if hard:
        return 3, "hard_new_photo:" + ",".join(hard)
    if "unknown" in codes:
        return 3, "unknown_reason_unread"
    if codes <= NO_PHOTO_DEFECT:
        return 1, "only_non_photo"
    if len(codes) == 1:
        return 1, "single_reason:" + next(iter(codes))
    if codes <= PIPELINE_FIELD:
        return 2, "pipeline_field_only"
    rest = sorted(codes - PIPELINE_FIELD)
    return 3, "manual_or_park:" + ",".join(rest)


def _connect_readonly(path):
    uri = "file:" + quote(str(path)) + "?mode=ro"
    return sqlite3.connect(uri, uri=True)


def build_fix_queue(db):
    """Ordered fix-previous queue as a list of dicts.

    ``db`` is a sqlite3.Connection or a path to canonical.db (opened
    read-only). Each dict: dkp, pid, score_a, score_b, stock,
    reasons (sorted list), tier, tier_reason, flags (list, possibly
    empty). Sorted tier asc, then score_b desc with unmatched /
    no-score last within the tier, then dkp asc.
    """
    own = not isinstance(db, sqlite3.Connection)
    con = _connect_readonly(db) if own else db
    try:
        rows = con.execute(
            """
            SELECT d.dkp, m.basalam_pid, p.score_a, p.score_b,
                   b.stock, r.reason_enum
            FROM dk_products d
            JOIN dk_registration_event_reasons r
              ON r.dkp = d.dkp
             AND r.source = ?
             AND r.deleted_at IS NULL
            LEFT JOIN matches m
              ON m.dkp = d.dkp AND m.deleted_at IS NULL
            LEFT JOIN basalam_product_main_photo p
              ON p.pid = m.basalam_pid
            LEFT JOIN basalam_products b
              ON b.pid = m.basalam_pid AND b.deleted_at IS NULL
            WHERE d.panel_status_enum IN (?, ?)
              AND d.deleted_at IS NULL
            """,
            (REASON_SOURCE, *QUEUE_STATUSES)).fetchall()
    finally:
        if own:
            con.close()

    by_dkp = {}
    for dkp, pid, score_a, score_b, stock, reason in rows:
        entry = by_dkp.get(dkp)
        if entry is None:
            entry = by_dkp[dkp] = {
                "dkp": dkp, "pid": pid, "score_a": score_a,
                "score_b": score_b, "stock": stock, "reasons": set(),
            }
        entry["reasons"].add(reason)

    queue = []
    for entry in by_dkp.values():
        reasons = sorted(entry.pop("reasons"))
        tier, tier_reason = classify_tier(reasons)
        flags = []
        if entry["pid"] is None:
            flags.append("unmatched")
        else:
            if entry["score_b"] is None:
                flags.append("no_score")
            if entry["stock"] is None:
                flags.append("no_stock")
        queue.append({**entry, "reasons": reasons, "tier": tier,
                      "tier_reason": tier_reason, "flags": flags})

    queue.sort(key=lambda e: (
        e["tier"],
        e["score_b"] is None,                    # no-score last
        -(e["score_b"] if e["score_b"] is not None else 0.0),
        e["dkp"],
    ))
    return queue


def _sql_list(codes):
    return ", ".join("'" + c.replace("'", "''") + "'"
                     for c in sorted(codes))


# Same tiers in SQL, for a canonical view. Generated from the sets
# above so the view cannot drift from classify_tier; tier_reason is
# the branch label only (python adds the offending codes). Ordering
# is exposed as queue_rank; consumers should still ORDER BY it.
# Not applied to the live DB by this module.
QUEUE_VIEW_SQL = f"""
CREATE VIEW IF NOT EXISTS v_fix_previous_queue AS
WITH reasons AS (
  SELECT DISTINCT r.dkp, r.reason_enum
  FROM dk_registration_event_reasons r
  JOIN dk_products d ON d.dkp = r.dkp
  WHERE r.source = '{REASON_SOURCE}'
    AND r.deleted_at IS NULL
    AND d.panel_status_enum IN ('needs_edit', 'needs_reedit')
    AND d.deleted_at IS NULL
),
agg AS (
  SELECT dkp,
         COUNT(*) AS reason_count,
         GROUP_CONCAT(reason_enum, ',') AS reasons,
         SUM(reason_enum IN ({_sql_list(HARD_NEW_PHOTO | {'unknown'})}))
           AS hard_count,
         SUM(reason_enum NOT IN ({_sql_list(NO_PHOTO_DEFECT)}))
           AS outside_no_photo_count,
         SUM(reason_enum NOT IN ({_sql_list(PIPELINE_FIELD)}))
           AS outside_pipeline_count
  FROM reasons
  GROUP BY dkp
),
tiered AS (
  SELECT d.dkp AS dkp,
         m.basalam_pid AS pid,
         p.score_a AS score_a,
         p.score_b AS score_b,
         b.stock AS stock,
         agg.reasons AS reasons,
         CASE
           WHEN agg.hard_count > 0 THEN 3
           WHEN agg.outside_no_photo_count = 0 THEN 1
           WHEN agg.reason_count = 1 THEN 1
           WHEN agg.outside_pipeline_count = 0 THEN 2
           ELSE 3
         END AS tier,
         CASE
           WHEN agg.hard_count > 0 THEN 'hard_new_photo_or_unknown'
           WHEN agg.outside_no_photo_count = 0 THEN 'only_non_photo'
           WHEN agg.reason_count = 1 THEN 'single_reason'
           WHEN agg.outside_pipeline_count = 0
             THEN 'pipeline_field_only'
           ELSE 'manual_or_park'
         END AS tier_reason,
         CASE
           WHEN m.basalam_pid IS NULL THEN 'unmatched'
           WHEN p.score_b IS NULL AND b.stock IS NULL
             THEN 'no_score,no_stock'
           WHEN p.score_b IS NULL THEN 'no_score'
           WHEN b.stock IS NULL THEN 'no_stock'
           ELSE ''
         END AS flags
  FROM dk_products d
  JOIN agg ON agg.dkp = d.dkp
  LEFT JOIN matches m
    ON m.dkp = d.dkp AND m.deleted_at IS NULL
  LEFT JOIN basalam_product_main_photo p
    ON p.pid = m.basalam_pid
  LEFT JOIN basalam_products b
    ON b.pid = m.basalam_pid AND b.deleted_at IS NULL
  WHERE d.panel_status_enum IN ('needs_edit', 'needs_reedit')
    AND d.deleted_at IS NULL
)
SELECT *,
       ROW_NUMBER() OVER (
         ORDER BY tier ASC, (score_b IS NULL) ASC,
                  score_b DESC, dkp ASC) AS queue_rank
FROM tiered;
""".strip()


def tier_counts(queue):
    counts = Counter(e["tier"] for e in queue)
    return {tier: counts.get(tier, 0) for tier in (1, 2, 3)}


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Fix-previous queue by score+reason tiers "
                    "(read-only).")
    ap.add_argument("--db", default=str(DEFAULT_DB),
                    help="canonical.db path (opened read-only)")
    ap.add_argument("--limit", type=int, default=20,
                    help="rows of the queue head to print")
    ap.add_argument("--json", action="store_true",
                    help="print counts + queue head as JSON")
    args = ap.parse_args(argv)

    queue = build_fix_queue(args.db)
    counts = tier_counts(queue)
    head = queue[:args.limit]
    if args.json:
        print(json.dumps(
            {"total": len(queue), "counts": counts, "top": head},
            ensure_ascii=False, indent=2))
        return 0

    print(f"total {len(queue)}  tier1 {counts[1]}  "
          f"tier2 {counts[2]}  tier3 {counts[3]}")
    for e in head:
        score_b = ("-" if e["score_b"] is None
                   else f"{e['score_b']:.3f}")
        print(f"t{e['tier']} {e['dkp']} pid={e['pid']} "
              f"score_b={score_b} stock={e['stock']} "
              f"[{','.join(e['flags'])}] "
              f"{','.join(e['reasons'])} ({e['tier_reason']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
