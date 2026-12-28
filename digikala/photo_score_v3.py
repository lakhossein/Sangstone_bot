#!/usr/bin/env python3
"""Photo score v3 (2026-12-28, Ekhtesasi: «الگوریتم رو بهینه کن»).

Ground truth = both classes: approved products (436 scored) vs
photo-rejected with exact panel taxonomy reasons (1,372 scored),
main-photo source scores. Logistic model on v1 components + explicit
shadow-ring / glare (blown foreground) / continuous occupancy /
margin features, fitted with L2 (lambda=0.01, class-balanced) on all
1,808 labeled products; evaluated by 5-fold cross-validation
(product-level): AUC 0.631 raw, blended final below AUC 0.624 vs
score_a 0.562 / score_b(v2) 0.556. Top-of-queue (approved in top
50/100/200): A 28/57/88, B 33/54/73, v3 final 31/55/86.
False-registrable @0.65: A 605, B 265, v3 final 175.

Final score_b (v3) = 0.7 * v3_probability + 0.3 * score_b_v2
(A capped by duplicate/count/album checks). score_a is untouched.

Threshold semantics: 0.65 is a RANKING cutoff for queue order and
tags, not a registrable verdict — separation in the labeled data is
weak at 0.65 and real only above ~0.9. A high score must mean
faster, problem-free registration (Ekhtesasi 2026-12-28); the
pipeline-output QC gate (photo_pipeline_qc.py) is the pre-submission
check for reconstruction defects, which dominate panel reasons.
"""
from __future__ import annotations

import math

SCORE_B_V3_VERSION = "photo-score-v3-checks"
BLEND_V3 = 0.7
RANKING_CUTOFF = 0.65  # ranking only, not a registrable verdict

FEATURES = ['background', 'no_hand', 'no_text', 'completeness', 'occupancy', 'unit', 'sharpness', 'resolution', 'lighting', 'fixability', 'score_a', 'score_b', 'shadow_ring', 'blown_fg', 'glare_fg', 'occ_band', 'occ_raw', 'margin', 'bg_uniformity', 'bg_whiteness', 'shadow_gradient', 'edge_touch', 'fg_frac', 'center_off', 'edge_density', 'straight', 'skin_blob', 'small_comps', 'big_comps', 'sharp_var_log', 'white_x_uniform', 'sharp_x_white', 'occ_x_center']
WEIGHTS = [-0.05353020228226235, -0.2603329596721149, 0.004527768827318863, 0.019652474529442365, 0.1894552314091334, 0.0029374037897472115, 0.06078461300220939, -0.12263618076335873, 0.006933420593203757, -0.06995904854135464, -0.053643825389379646, 0.19611718211614915, 0.09120761455986527, -0.07503456783637227, -0.16061671773049438, -0.01688741194396333, 0.06330378102770434, 0.04461179944599643, -0.09224826310345371, 6.409328805532082e-05, 0.1164316296086655, -0.05947980286462466, -0.17328989799687744, -0.015136670022629266, 0.19772294457732564, -0.04153041873627363, 0.08279835456836727, -0.056949380913730065, 0.10231098353297575, 0.2216657480374564, 0.4073687718734625, -0.055886396569469615, -0.0755069469815185]
INTERCEPT = -0.08140323067573949
MEANS = [0.5248418694690262, 0.7947138274336271, 0.9418141592920317, 0.36266305309734476, 0.8297052544247651, 0.7959900442477915, 0.9076607300884958, 0.9970599004424776, 0.7534269358407072, 0.6557723451327442, 0.6821497234513271, 0.597153263274336, -0.13476691313297823, -0.13244719925703446, -0.12272648317026424, -0.1358800297289848, 0.9382669904590708, 0.0710276375829646, 0.6106461283185848, 0.5143407079646024, -0.4832014933628305, -0.34025779867256867, 0.4633553097345136, -0.02833440265486727, -0.07994950221238972, -0.0016293141592920342, -0.09392018805309771, -0.08009955752212386, -0.24972345132743362, 2.889932284614807, 0.38396845546460306, 0.4667896650110614, -0.022098404773230072]
SCALES = [0.29636443625628967, 0.34128410658791497, 0.14663785335812948, 0.44086264712685697, 0.08616452123023287, 0.17619853239925587, 0.10457754984945773, 0.020751478487408805, 0.16752319157237724, 0.23509784150755203, 0.1906901333080406, 0.1640983894948534, 0.132979829361611, 0.30674461123704455, 0.26932043615875106, 0.05665565304501251, 0.11782268040890123, 0.15176813818039042, 0.3104214488830452, 0.35584652605503764, 0.3489809542054776, 0.2977155276279794, 0.25419773512830796, 0.042055489394120384, 0.06853993033662112, 0.00831142913135746, 0.18096615110863729, 0.17419661151481072, 0.19047218401666255, 0.41814210295104814, 0.326680908478897, 0.3308689936175691, 0.031919345899984936]

def _feature_values(components, metrics, score_a, score_b_v2):
    c = components or {}
    mt = metrics or {}
    def g(k, default=0.0):
        v = mt.get(k, default)
        return float(v) if v is not None else default
    occ_raw = g("occ_raw", g("bbox_occupancy"))
    d = {
        "background": c.get("background", 0.0),
        "no_hand": c.get("no_hand_model", 0.0),
        "no_text": c.get("no_text_extra", 0.0),
        "completeness": c.get("completeness", 0.0),
        "occupancy": c.get("occupancy_centering", 0.0),
        "unit": c.get("unit_category_fit", 0.0),
        "sharpness": c.get("sharpness", 0.0),
        "resolution": c.get("resolution_aspect", 0.0),
        "lighting": c.get("lighting_reflection", 0.0),
        "fixability": c.get("fixability", 0.0),
        "score_a": float(score_a or 0.0),
        "score_b": float(score_b_v2 or 0.0),
        # explicit shadow attached to the product mask ring and
        # glare/blown pixels inside the foreground (both were
        # inverted in v1: shadow AUC 0.484, glare 0.460)
        "shadow_ring": -min(g("shadow_ring"), 0.6),
        "blown_fg": -min(g("blown_fg") * 8, 1.0),
        "glare_fg": -min(g("glare_fg") * 4, 1.0),
        # continuous occupancy (v1 component median was identical
        # for approved and rejected: dead component)
        "occ_band": -abs(occ_raw - 0.85),
        "occ_raw": occ_raw,
        "margin": min(g("margin_raw"), 0.1) * 5,
        "bg_uniformity": g("bg_uniformity"),
        "bg_whiteness": g("bg_whiteness"),
        "shadow_gradient": -g("shadow_gradient"),
        "edge_touch": -g("edge_touch_frac"),
        "fg_frac": g("fg_frac"),
        "center_off": -g("center_offset"),
        "edge_density": -g("edge_density"),
        "straight": -g("straight_line_frac"),
        "skin_blob": -g("skin_blob_frac"),
        "small_comps": -min(g("small_components"), 100) / 100,
        "big_comps": -min(g("big_components", 1), 8) / 8,
        "sharp_var_log": math.log10(g("sharpness_var", 1) + 1),
    }
    d["white_x_uniform"] = d["bg_whiteness"] * d["bg_uniformity"]
    d["sharp_x_white"] = d["sharpness"] * d["bg_whiteness"]
    d["occ_x_center"] = d["occupancy"] * d["center_off"]
    return d


def v3_probability(components, metrics, score_a, score_b_v2):
    """Approval probability estimate; None when v3 metrics are
    absent (photo scored before v3) so callers fall back to v2."""
    if not metrics or "shadow_ring" not in metrics:
        return None
    d = _feature_values(components, metrics, score_a, score_b_v2)
    z = INTERCEPT + sum(
        w * (d[name] - mu) / sd
        for name, w, mu, sd in zip(FEATURES, WEIGHTS, MEANS, SCALES))
    return 1.0 / (1.0 + math.exp(-z))


def final_score_b(components, metrics, score_a, score_b_v2):
    """Live score_b v3; falls back to v2 when metrics are missing."""
    p = v3_probability(components, metrics, score_a, score_b_v2)
    if p is None:
        return float(score_b_v2 or 0.0), False
    return BLEND_V3 * p + (1 - BLEND_V3) * float(score_b_v2 or 0.0), True


def uncertain_visual_review(score_a, check_status):
    """High-A uncertain-count photos go to visual review instead of
    being silently hard-capped out of the queue: uncertain-count is
    genuinely risky (81.9% photo-rejected) but the 0.64 cap cost 33
    approved products above the A threshold."""
    return bool(check_status == "uncertain"
                and (score_a or 0) >= RANKING_CUTOFF)
