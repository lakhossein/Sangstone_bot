#!/usr/bin/env python3
"""QC gate for the RECONSTRUCTED Digikala photo (pipeline output).

Why this exists (seller order 2026-12-28, algorithm-vs-reasons review):
the input-photo scorer (score_basalam_photos.py) predicts weakly because
most panel rejections are defects of the reconstruction OUTPUT, not of
the Basalam source photo -- background dirty 1038, layout/occupancy
797, quality 565, halo/edge 418, crop 400, lighting 310, shadow 221
(of 2302 read needs-edit/needs-reedit products). This module checks the
final prepared file itself, exactly as it would be uploaded: product on
pure white, square, occupancy ~80-85% of frame, no halo/shadow/dirt,
not cropped, sharp enough at its delivered resolution.

Checks (weights follow the rejection frequencies above):
  background            near-white purity of non-product pixels,
                        dirty speck count/area outside the product bbox
  occupancy_centering   bbox max-dim fraction vs the 0.80-0.85 band
                        (continuous), centre offset
  sharpness_resolution  Laplacian variance + boundary gradient (blur /
                        over-upscale), delivered resolution, squareness
  halo_edge             desaturated gray fringe ring around the product
                        core, mask perimeter vs smoothed perimeter
  crop                  product touching the frame edge, margin size
  shadow                gray gradient band adjacent to the product
                        (outside the halo ring), quadrant asymmetry

Verdict: pass / review / fail. A fail check (or a low weighted score)
fails the photo; any review check makes it review. The returned score
is soft-capped by the verdict (fail <= 0.55, review <= 0.78) so a
high score can never hide a blocking defect.

How submission preparation must call it (when batch work resumes --
it is PAUSED until the weekly-limit reset, 2027-01-01 10:00 Tehran;
no live submission, panel write or DB write happens from here):

    from digikala.photo_pipeline_qc import gate_submission_photo

    allowed, qc = gate_submission_photo(prepared_path)  # final file,
    # after background removal, framing, resize and compression --
    # i.e. byte-for-byte the file that would be uploaded, per photo
    # (main photo at minimum, album photos too).
    if not allowed:            # verdict == "fail"
        park_or_rework(qc["reasons"])   # do NOT upload; log qc dict
    elif qc["needs_visual_check"]:      # verdict == "review"
        put_on_contact_sheet(prepared_path, qc["reasons"])
        # upload only after the mandatory visual check passes
    else:
        upload(prepared_path)
    # log the qc dict (score, verdict, reasons, metrics) with the
    # submission record so panel outcomes can recalibrate thresholds
    # (feedback loop), same as the input scorer.

Deterministic, local only: PIL + numpy (+scipy ndimage when available,
with a pure-numpy/python fallback). No panel AI, no tokens, no DB.

Known limits (why some verdicts are review, not fail): a white, pale
or silver product is hard to separate from a gray halo/shadow by
colour alone -- when the product "core" (saturated or dark pixels) is
a small fraction of the non-white blob, halo/shadow fails are
downgraded to review for the visual contact sheet. Intricate chains /
filigree legitimately have long perimeters, so jaggedness alone never
fails. Thresholds are initial values; recalibrate against panel
outcomes once submissions resume.

CLI:
  python3 digikala/photo_pipeline_qc.py <image...>
  prints one JSON object per line; exit 0 = all pass, 2 = worst is
  review, 3 = worst is fail (64 = usage error, no images given).
"""
from __future__ import annotations

import json
import math
import sys

QC_VERSION = "photo-pipeline-qc-v1"
ANALYSIS_MAX = 512          # analyse at most this many px on long side
OCC_TARGET = (0.80, 0.85)   # bbox max-dim fraction band (PROTOCOL)

WEIGHTS = {
    "background": 0.24,             # 1038 rejections
    "occupancy_centering": 0.20,    # 797
    "sharpness_resolution": 0.16,   # 565 quality (+310 lighting partly)
    "halo_edge": 0.16,              # 418
    "crop": 0.12,                   # 400
    "shadow": 0.12,                 # 221
}

REASON_FA = {
    "unreadable_file": "فایل عکس خوانا نیست",
    "no_product_detected": "کالایی در عکس پیدا نشد",
    "background_not_pure_white": "پس‌زمینه سفید خالص نیست",
    "background_dirty_specks": "لکه/کثیفی در پس‌زمینه",
    "background_color_cast": "ته‌رنگ در پس‌زمینه سفید",
    "halo_fringe": "هاله خاکستری دور کالا",
    "edge_jagged": "لبه دوربری ناصاف/دندانه‌دار",
    "mask_low_confidence": "تفکیک کالا از هاله/سایه نامطمئن (کالای روشن/نقره‌ای)",
    "cropped_touching_edge": "کالا بریده یا چسبیده به لبه کادر",
    "margin_too_small": "حاشیه سفید دور کالا کم است",
    "shadow_residue": "سایه باقی‌مانده کنار کالا",
    "occupancy_too_small": "کالا در کادر کوچک است",
    "occupancy_too_large": "کالا بیش از حد قاب را پر کرده",
    "off_center": "کالا وسط کادر نیست",
    "blurry_or_upscaled": "عکس تار یا بیش‌ازحد بزرگ‌شده",
    "low_resolution": "رزولوشن پایین",
    "not_square": "قاب مربعی نیست",
}


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


# ---------------------------------------------------------------- masks
def _components(mask):
    """Connected components -> (labels int32 array, [(area, bbox, id)])."""
    import numpy as np
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        if n == 0:
            return lab.astype("int32"), []
        objs = ndimage.find_objects(lab)
        areas = ndimage.sum(mask, lab, range(1, n + 1))
        comps = [(float(areas[i]),
                  (sl[1].start, sl[0].start, sl[1].stop, sl[0].stop),
                  i + 1) for i, sl in enumerate(objs)]
        return lab.astype("int32"), sorted(comps, reverse=True)
    except Exception:
        pass
    # Fallback: flood fill (4-connectivity) over mask pixels.
    h, w = mask.shape
    lab = np.zeros((h, w), dtype="int32")
    comps = []
    cur = 0
    for sy, sx in zip(*np.nonzero(mask & (lab == 0))):
        if lab[sy, sx]:
            continue
        cur += 1
        stack, area = [(sy, sx)], 0
        x0 = x1 = sx
        y0 = y1 = sy
        lab[sy, sx] = cur
        while stack:
            y, x = stack.pop()
            area += 1
            x0, x1 = min(x0, x), max(x1, x)
            y0, y1 = min(y0, y), max(y1, y)
            for ny, nx in ((y - 1, x), (y + 1, x), (y, x - 1), (y, x + 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] \
                        and not lab[ny, nx]:
                    lab[ny, nx] = cur
                    stack.append((ny, nx))
        comps.append((float(area), (x0, y0, x1 + 1, y1 + 1), cur))
    return lab, sorted(comps, reverse=True)


def _shift_or(m):
    import numpy as np
    p = np_pad(m, False)
    out = np.zeros_like(m)
    for dy in range(3):
        for dx in range(3):
            out |= p[dy:dy + m.shape[0], dx:dx + m.shape[1]]
    return out


def _shift_and(m):
    import numpy as np
    p = np_pad(m, False)
    out = np.ones_like(m)
    for dy in range(3):
        for dx in range(3):
            out &= p[dy:dy + m.shape[0], dx:dx + m.shape[1]]
    return out


def np_pad(m, value):
    import numpy as np
    return np.pad(m, 1, constant_values=value)


def _dilate(mask, r):
    import numpy as np
    out = mask.copy()
    for _ in range(max(0, int(r))):
        out = _shift_or(out)
    return out


def _erode(mask, r):
    out = mask.copy()
    for _ in range(max(0, int(r))):
        out = _shift_and(out)
    return out


def _fill_holes(mask):
    """mask plus enclosed background (e.g. the inside of a ring)."""
    import numpy as np
    lab, comps = _components(~mask)
    if not comps:
        return mask.copy()
    border_ids = set(np.concatenate(
        [lab[0], lab[-1], lab[:, 0], lab[:, -1]]).tolist()) - {0}
    holes = np.isin(lab, [c[2] for c in comps if c[2] not in border_ids])
    return mask | holes


def _perimeter(mask):
    return int((mask & ~_erode(mask, 1)).sum())


def _smoothed(mask, radius=2):
    """Majority/box-blur smoothing of a mask (integral image)."""
    import numpy as np
    a = mask.astype("float64")
    ii = np.pad(a.cumsum(0).cumsum(1), ((1, 0), (1, 0)))
    h, w = a.shape
    y0 = np.clip(np.arange(h) - radius, 0, h)
    y1 = np.clip(np.arange(h) + radius + 1, 0, h)
    x0 = np.clip(np.arange(w) - radius, 0, w)
    x1 = np.clip(np.arange(w) + radius + 1, 0, w)
    s = (ii[np.ix_(y1, x1)] - ii[np.ix_(y0, x1)]
         - ii[np.ix_(y1, x0)] + ii[np.ix_(y0, x0)])
    area = (y1 - y0)[:, None] * (x1 - x0)[None, :]
    return (s / np.maximum(area, 1)) >= 0.5


def _bbox(mask):
    import numpy as np
    ys, xs = np.nonzero(mask)
    if len(xs) == 0:
        return None
    return int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1


def _status(score, hard_fail=False, hard_review=False, cap_review=False):
    # cap_review: evidence is ambiguous (e.g. pale/silver product) --
    # force a visual check, never a hard fail from this check alone.
    if not cap_review and (hard_fail or score < 0.45):
        return "fail"
    if hard_review or score < 0.72:
        return "review"
    return "pass"


# ------------------------------------------------------------------ QC
def qc_output_photo(path) -> dict:
    """Pure QC of one reconstructed photo file. See module docstring."""
    from PIL import Image
    import numpy as np

    base = {"path": str(path), "qc_version": QC_VERSION}
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            width, height = im.size
            small = im.copy()
            small.thumbnail((ANALYSIS_MAX, ANALYSIS_MAX))
    except Exception:
        return {**base, "score": 0.0, "verdict": "fail",
                "needs_visual_check": False, "width": None,
                "height": None, "subscores": {k: 0.0 for k in WEIGHTS},
                "checks": {}, "reasons": ["unreadable_file"],
                "metrics": {}}

    a = np.asarray(small).astype(np.float32)
    h, w = a.shape[:2]
    total = h * w
    mn, mx = a.min(axis=2), a.max(axis=2)
    rng = mx - mn
    lum = 0.299 * a[:, :, 0] + 0.587 * a[:, :, 1] + 0.114 * a[:, :, 2]
    near_white = mn >= 242
    pure_white = mn >= 248
    nonwhite = (mn < 238) | (rng > 20)
    # Product "core": saturated or dark pixels. A gray halo / shadow /
    # dirty blotch is desaturated mid-gray and stays OUT of the core.
    core_def = (rng > 28) | (lum < 150)
    gray = (rng < 30) & (lum >= 130) & (lum < 242)

    lab, comps = _components(nonwhite)
    if not comps or comps[0][0] < 0.001 * total:
        return {**base, "score": 0.0, "verdict": "fail",
                "needs_visual_check": False, "width": width,
                "height": height, "subscores": {k: 0.0 for k in WEIGHTS},
                "checks": {}, "reasons": ["no_product_detected"],
                "metrics": {"nonwhite_frac": round(float(nonwhite.mean()), 5)}}

    # Product components: large blobs containing real product core
    # (a pair of earrings = two). A large desaturated blob with no core
    # is a detached shadow/dirt blotch, not product. Largest blob is
    # always product (silver/pale product may have little core).
    product = np.zeros((h, w), dtype=bool)
    dirt = []           # (area, bbox) non-product components
    for i, (area, bbox, cid) in enumerate(comps):
        comp = lab == cid
        core_frac_c = float((comp & core_def).sum()) / max(area, 1)
        if i == 0 or (area >= 0.005 * total and core_frac_c >= 0.20):
            product |= comp
        else:
            dirt.append((area, bbox))
    filled = _fill_holes(product)
    core = core_def & _dilate(product, 2)
    core_frac = float(core.sum()) / max(float(product.sum()), 1)
    core_confident = core_frac >= 0.35
    # Geometry (occupancy/crop/centre) from the core when confident --
    # halo/shadow attached to the blob must not inflate the bbox.
    geom = core if core_confident and core.any() else filled
    gx0, gy0, gx1, gy1 = _bbox(geom)
    bbox_w, bbox_h = (gx1 - gx0) / w, (gy1 - gy0) / h
    occupancy = max(bbox_w, bbox_h)
    cx, cy = (gx0 + gx1) / 2 / w, (gy0 + gy1) / 2 / h
    center_off = math.hypot(cx - 0.5, cy - 0.5)
    margin = min(gx0 / w, gy0 / h, 1 - gx1 / w, 1 - gy1 / h)

    checks, metrics = {}, {}

    # ---- 1. background whiteness / purity + dirty specks
    bg = ~_dilate(filled, 2)
    nw_frac = float(near_white[bg].mean()) if bg.any() else 0.0
    pw_frac = float(pure_white[bg].mean()) if bg.any() else 0.0
    bg_median = np.median(a[bg], axis=0) if bg.any() else np.zeros(3)
    cast = float(bg_median.max() - bg_median.min())
    # Border band median: catches a uniformly off-white background
    # even when it merges into the non-white blob (bg mask empty).
    bb = max(2, int(min(h, w) * 0.03))
    border_px = np.concatenate([a[:bb].reshape(-1, 3), a[-bb:].reshape(-1, 3),
                                a[:, :bb].reshape(-1, 3),
                                a[:, -bb:].reshape(-1, 3)])
    border_median = np.median(border_px, axis=0)
    border_min = float(border_median.min())
    specks = [(ar, bb) for ar, bb in dirt
              if ar >= 3 and not (gx0 <= (bb[0] + bb[2]) / 2 < gx1
                                  and gy0 <= (bb[1] + bb[3]) / 2 < gy1)]
    speck_count = len(specks)
    speck_area = sum(ar for ar, _ in specks) / total
    speck_score = clamp(1 - speck_area / 0.008 - speck_count / 55)
    bg_score = clamp(0.55 * clamp((nw_frac - 0.90) / 0.10)
                     + 0.45 * speck_score - clamp((cast - 6) / 40) * 0.3)
    bg_score = min(bg_score, clamp((border_min - 215) / 30))
    reasons = []
    if speck_count >= 4 or speck_area > 0.0008:
        reasons.append("background_dirty_specks")
    if nw_frac < 0.985 or border_min < 242:
        reasons.append("background_not_pure_white")
    if cast > 10:
        reasons.append("background_color_cast")
    checks["background"] = {
        "score": round(bg_score, 4),
        "status": _status(bg_score,
                          hard_fail=(speck_area > 0.004
                                     or speck_count >= 25
                                     or nw_frac < 0.93
                                     or border_min < 232),
                          hard_review=bool(reasons)),
        "reasons": reasons}
    metrics.update({
        "bg_near_white_frac": round(nw_frac, 4),
        "bg_pure_white_frac": round(pw_frac, 4),
        "bg_median_rgb": [round(float(x), 1) for x in bg_median],
        "bg_color_cast": round(cast, 1),
        "border_median_rgb": [round(float(x), 1) for x in border_median],
        "speck_count_outside_bbox": speck_count,
        "speck_area_frac_outside_bbox": round(speck_area, 5),
        "dirt_components_total": len(dirt)})

    # ---- 2. halo fringe + edge jaggedness
    r_halo = max(2, round(0.008 * min(h, w)))
    ring = _dilate(core, r_halo) & ~core
    # Gray inside the filled blob only counts in its outer shell --
    # a pale stone centre deep inside the product is not a halo.
    outer_shell = filled & ~_erode(filled, r_halo + 2)
    ring = ring & (outer_shell | ~filled)
    ring_gray_frac = float((ring & gray).sum()) / max(float(ring.sum()), 1)
    ring_deficit = float(np.maximum(0, 245 - lum)[ring].mean()) \
        if ring.any() else 0.0
    # Fringe width profile: consecutive dilations still mostly gray.
    halo_width = 0
    for r in range(1, 13):
        band = _dilate(core, r) & ~_dilate(core, r - 1)
        band = band & (outer_shell | ~filled)
        if band.any() and float((band & gray).mean()) > 0.35:
            halo_width = r
        elif r > halo_width + 1:
            break
    # A cast shadow also grays this ring, but on one side and wide;
    # a rembg halo is a thin fringe (often all around). Attribute a
    # wide, strongly asymmetric gray ring to shadow, not halo, so
    # reason logging does not double-count one defect.
    ys, xs = np.nonzero(ring)
    ring_quad = []
    if len(xs):
        for qy in (ys < cy * h, ys >= cy * h):
            for qx in (xs < cx * w, xs >= cx * w):
                sel = qy & qx
                if sel.sum() >= 20:
                    ring_quad.append(float(gray[ys[sel], xs[sel]].mean()))
    ring_asym = (max(ring_quad) - min(ring_quad)) \
        if len(ring_quad) >= 2 else 0.0
    shadow_like_ring = ring_asym > 0.5 and halo_width > 10
    halo_frac = min(ring_quad) if shadow_like_ring and ring_quad \
        else ring_gray_frac
    halo_score = clamp(1 - halo_frac * 1.15
                       - (0 if shadow_like_ring else ring_deficit / 110))
    perim = _perimeter(filled)
    perim_smooth = max(_perimeter(_smoothed(filled)), 1)
    jagged = perim / perim_smooth
    edge_score = clamp(1 - (jagged - 1.05) / 0.9)
    halo_edge_score = clamp(0.75 * halo_score + 0.25 * edge_score)
    reasons = []
    if halo_frac > 0.22:
        reasons.append("halo_fringe")
        if not core_confident:
            reasons.append("mask_low_confidence")
    if jagged > 1.45:
        reasons.append("edge_jagged")
    checks["halo_edge"] = {
        "score": round(halo_edge_score, 4),
        # Low core confidence (pale/silver product): halo alone can
        # only force a visual review, never a hard fail.
        "status": _status(halo_edge_score,
                          hard_fail=halo_frac > 0.55,
                          hard_review=bool(reasons),
                          cap_review=not core_confident),
        "reasons": reasons}
    metrics.update({
        "core_frac_of_product": round(core_frac, 4),
        "halo_ring_gray_frac": round(ring_gray_frac, 4),
        "halo_effective_gray_frac": round(halo_frac, 4),
        "halo_ring_asymmetry": round(ring_asym, 4),
        "halo_ring_lum_deficit": round(ring_deficit, 1),
        "halo_width_frac": round(halo_width / max(min(h, w), 1), 4),
        "perimeter": perim, "perimeter_smoothed": perim_smooth,
        "edge_jaggedness_ratio": round(jagged, 3)})

    # ---- 3. crop completeness
    border = np.concatenate([geom[0], geom[-1], geom[:, 0], geom[:, -1]])
    touch_frac = float(border.mean())
    crop_score = clamp(0.15 + margin / 0.06) if touch_frac == 0 \
        else clamp(0.25 - touch_frac * 0.8)
    reasons = []
    if touch_frac > 0:
        reasons.append("cropped_touching_edge")
    elif margin < 0.03:
        reasons.append("margin_too_small")
    checks["crop"] = {
        "score": round(crop_score, 4),
        "status": _status(crop_score,
                          hard_fail=(touch_frac > 0.01
                                     or margin <= 0.002),
                          hard_review=bool(reasons)),
        "reasons": reasons}
    metrics.update({"edge_touch_frac": round(touch_frac, 4),
                    "min_margin_frac": round(margin, 4)})

    # ---- 4. shadow residue (band beyond the halo ring)
    r_in = r_halo + 2
    r_out = max(r_in + 4, round(0.045 * min(h, w)))
    band = _dilate(core, r_out) & ~_dilate(core, r_in)
    band &= ~_erode(filled, r_in)      # exclude deep product interior
    band_gray_frac = float((band & gray).sum()) / max(float(band.sum()), 1)
    band_deficit = float(np.maximum(0, 245 - lum)[band].mean()) \
        if band.any() else 0.0
    r_mid = (r_in + r_out) // 2
    inner = _dilate(core, r_mid) & ~_dilate(core, r_in) \
        & ~_erode(filled, r_in)
    outer = _dilate(core, r_out) & ~_dilate(core, r_mid) \
        & ~_erode(filled, r_in)
    inner_def = float(np.maximum(0, 245 - lum)[inner].mean()) \
        if inner.any() else 0.0
    outer_def = float(np.maximum(0, 245 - lum)[outer].mean()) \
        if outer.any() else 0.0
    # Quadrant asymmetry: a cast shadow sits on one side.
    ys, xs = np.nonzero(band)
    quad = []
    if len(xs):
        for qy in (ys < cy * h, ys >= cy * h):
            for qx in (xs < cx * w, xs >= cx * w):
                sel = qy & qx
                if sel.sum() >= 20:
                    quad.append(float(gray[ys[sel], xs[sel]].mean()))
    asym = (max(quad) - min(quad)) if len(quad) >= 2 else 0.0
    shadow_score = clamp(1 - band_gray_frac * 1.5 - band_deficit / 70
                         - asym * 0.25)
    reasons = []
    if band_gray_frac > 0.16 or band_deficit > 10:
        reasons.append("shadow_residue")
        if not core_confident:
            reasons.append("mask_low_confidence")
    checks["shadow"] = {
        "score": round(shadow_score, 4),
        "status": _status(shadow_score,
                          hard_fail=(band_gray_frac > 0.38
                                     or band_deficit > 26),
                          hard_review=bool(reasons),
                          cap_review=not core_confident),
        "reasons": reasons}
    metrics.update({
        "shadow_band_gray_frac": round(band_gray_frac, 4),
        "shadow_band_lum_deficit": round(band_deficit, 1),
        "shadow_inner_deficit": round(inner_def, 1),
        "shadow_outer_deficit": round(outer_def, 1),
        "shadow_quadrant_asymmetry": round(asym, 4)})

    # ---- 5. occupancy / centering (continuous)
    lo, hi = OCC_TARGET
    if lo <= occupancy <= hi:
        occ_score = 1.0
    elif occupancy < lo:
        occ_score = clamp(1 - (lo - occupancy) * 2.2)
    else:
        occ_score = clamp(1 - (occupancy - hi) * 3.0)
    center_score = clamp(1 - center_off * 3.2)
    occ_cent_score = clamp(0.70 * occ_score + 0.30 * center_score)
    reasons = []
    if occupancy < 0.75:
        reasons.append("occupancy_too_small")
    elif occupancy > 0.90:
        reasons.append("occupancy_too_large")
    if center_off > 0.07:
        reasons.append("off_center")
    checks["occupancy_centering"] = {
        "score": round(occ_cent_score, 4),
        "status": _status(occ_cent_score,
                          hard_fail=(occupancy < 0.50
                                     or occupancy > 0.97
                                     or center_off > 0.16),
                          hard_review=bool(reasons)
                          or occupancy < 0.72 or occupancy > 0.90),
        "reasons": reasons}
    metrics.update({
        "bbox_occupancy": round(occupancy, 4),
        "bbox_w_frac": round(bbox_w, 4), "bbox_h_frac": round(bbox_h, 4),
        "bbox_area_frac": round(bbox_w * bbox_h, 4),
        "center_offset_frac": round(center_off, 4),
        "product_area_frac": round(float(product.mean()), 4)})

    # ---- 6. sharpness after upscale + resolution / squareness
    lap = (-4 * lum[1:-1, 1:-1] + lum[:-2, 1:-1] + lum[2:, 1:-1]
           + lum[1:-1, :-2] + lum[1:-1, 2:])
    lap_sel = lap[_dilate(filled, 1)[1:-1, 1:-1]]
    lap_var = float(lap_sel.var()) if lap_sel.size else 0.0
    gx = np.zeros_like(lum); gy = np.zeros_like(lum)
    gx[:, :-1] = np.abs(np.diff(lum, axis=1))
    gy[:-1, :] = np.abs(np.diff(lum, axis=0))
    grad = np.hypot(gx, gy)
    boundary = filled & ~_erode(filled, 1)
    boundary_grad = float(grad[boundary].mean()) if boundary.any() else 0.0
    sharp_score = clamp(0.6 * clamp(math.log10(lap_var + 1) / 3.2)
                        + 0.4 * clamp(boundary_grad / 110))
    res_score = clamp(min(width, height) / 1200)
    aspect = min(width, height) / max(width, height)
    sharp_res_score = clamp(0.55 * sharp_score + 0.30 * res_score
                            + 0.15 * clamp((aspect - 0.55) / 0.45))
    reasons = []
    if sharp_score < 0.65:
        reasons.append("blurry_or_upscaled")
    if min(width, height) < 700:
        reasons.append("low_resolution")
    if aspect < 0.92:
        reasons.append("not_square")
    checks["sharpness_resolution"] = {
        "score": round(sharp_res_score, 4),
        "status": _status(sharp_res_score,
                          hard_fail=(sharp_score < 0.35
                                     or min(width, height) < 350
                                     or aspect < 0.75),
                          hard_review=bool(reasons)),
        "reasons": reasons}
    metrics.update({
        "laplacian_var": round(lap_var, 1),
        "boundary_gradient_mean": round(boundary_grad, 1),
        "sharpness_subscore": round(sharp_score, 4),
        "aspect_ratio": round(aspect, 4)})

    # A non-pass check must always carry a machine reason code, even
    # when it was driven by the subscore alone.
    _fallback_reason = {
        "background": "background_not_pure_white",
        "halo_edge": "halo_fringe", "crop": "margin_too_small",
        "shadow": "shadow_residue",
        "occupancy_centering": ("occupancy_too_small" if occupancy < lo
                                else "occupancy_too_large"),
        "sharpness_resolution": "blurry_or_upscaled"}
    for k in WEIGHTS:
        if checks[k]["status"] != "pass" and not checks[k]["reasons"]:
            checks[k]["reasons"].append(_fallback_reason[k])

    # ---- aggregate
    subscores = {k: checks[k]["score"] for k in WEIGHTS}
    raw = sum(WEIGHTS[k] * subscores[k] for k in WEIGHTS)
    statuses = [checks[k]["status"] for k in WEIGHTS]
    if "fail" in statuses or raw < 0.58:
        verdict = "fail"
    elif "review" in statuses or raw < 0.82:
        verdict = "review"
    else:
        verdict = "pass"
    # Soft cap: verdict must be visible in the score (ordering kept).
    cap = {"fail": 0.50, "review": 0.75}.get(verdict)
    score = raw if cap is None or raw <= cap else cap + (raw - cap) * 0.1
    reasons_all = sorted({r for k in WEIGHTS for r in checks[k]["reasons"]})
    return {**base, "score": round(clamp(score), 4),
            "raw_score": round(clamp(raw), 4), "verdict": verdict,
            "needs_visual_check": verdict == "review",
            "width": width, "height": height,
            "subscores": subscores, "checks": checks,
            "reasons": reasons_all, "metrics": metrics}


def gate_submission_photo(path):
    """Submission gate: (allowed, qc dict).

    fail   -> allowed=False, do not upload, rework/park with reasons;
    review -> allowed=True but qc["needs_visual_check"] is True: the
              photo must pass the visual contact-sheet check first;
    pass   -> allowed=True, no extra check required by this gate.
    Call it on the final prepared file (see module docstring).
    """
    qc = qc_output_photo(path)
    qc["gate"] = {"fail": "block", "review": "visual_check",
                  "pass": "ok"}[qc["verdict"]]
    return qc["verdict"] != "fail", qc


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if not argv:
        print("usage: photo_pipeline_qc.py <image...>", file=sys.stderr)
        return 64
    worst = 0
    for path in argv:
        qc = qc_output_photo(path)
        print(json.dumps(qc, ensure_ascii=False))
        worst = max(worst, {"pass": 0, "review": 2, "fail": 3}[qc["verdict"]])
    return worst


if __name__ == "__main__":
    sys.exit(main())
