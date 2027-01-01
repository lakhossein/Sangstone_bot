#!/usr/bin/env python3
"""Score Basalam javaheri_masih photos for Digikala main-photo suitability.

Seller instruction 2026-12-22: every Basalam photo in canonical.db gets a
0..1 score (percent), the highest-scoring photo per product is the
Digikala main-photo candidate, and products whose best photo is below
the acceptable threshold (plus no-photo products) form the problematic
list shown to Milad in the bot.

Score meaning (important): closeness/suitability of the Basalam photo to
BECOME the Digikala main photo under the existing allowed local pipeline
(background/shadow removal + square framing, PROTOCOL.md «ممیزی عکس
اصلی») — not raw-upload readiness alone and not a guarantee of Digikala
approval. A clean, complete, centered single product on a uniform dark
background therefore keeps a decent score (background is removable);
hand/model, text/watermark/collage, packaging/extra objects, wrong or
multiple sales unit, cropping/incompleteness, blur/low resolution, busy
background and reflection risk are heavy penalties. Component subscores
and machine-readable reason codes are stored so every score is auditable.

Deterministic, local only: PIL + numpy (+scipy ndimage when available).
No panel AI, no tokens, no external API.

Usage:
  python3 digikala/score_basalam_photos.py            # score new/changed
  python3 digikala/score_basalam_photos.py --all      # rescore everything
  python3 digikala/score_basalam_photos.py --db PATH --workers 4
  python3 digikala/score_basalam_photos.py --stats    # print stats only
  # every run also applies photo checks (duplicate/count/album,
  # photo-checks-v1) and caps the effective main-photo score
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sqlite3
import sys
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

SCORER_VERSION = "photo-score-v1"
ACCEPTABLE_THRESHOLD = 0.65

WEIGHTS = {
    "background": 0.18,        # uniformity (removable) + whiteness bonus
    "no_hand_model": 0.16,     # skin/hand/model presence
    "no_text_extra": 0.14,     # text/watermark/collage/frame/packaging/extra
    "completeness": 0.14,      # nothing cropped / touching frame edge
    "occupancy_centering": 0.10,  # ~85% of square frame, centered
    "unit_category_fit": 0.12,  # exactly one sales unit, category fit
    "sharpness": 0.06,
    "resolution_aspect": 0.05,  # >=600x600, square-ish
    "lighting_reflection": 0.05,
}

REASON_FA = {
    "no_photo": "بدون عکس",
    "unreadable_file": "فایل عکس خوانا نیست",
    "background_not_white": "پس‌زمینه سفید خالص نیست",
    "background_busy": "پس‌زمینه شلوغ/ناهمگون است",
    "shadow_gradient": "سایه یا گرادیان در پس‌زمینه",
    "hand_or_model": "دست یا مدلینگ در عکس",
    "skin_tones": "رنگ پوست/دست دیده می‌شود",
    "text_or_watermark": "متن/واترمارک/قاب احتمالی",
    "collage_or_frame": "کلاژ یا قاب‌بندی احتمالی",
    "extra_objects": "شیء اضافه کنار کالا",
    "cropped_or_touching_edge": "کالا بریده یا چسبیده به لبه کادر",
    "too_small_in_frame": "کالا در کادر کوچک است",
    "too_large_in_frame": "کالا بیش از حد قاب را پر کرده",
    "off_center": "کالا وسط کادر نیست",
    "multiple_units": "چند واحد/چند کالا در یک عکس",
    "unit_mismatch": "تعداد واحد با عنوان نمی‌خواند",
    "blurry": "عکس تار/کم‌وضوح است",
    "low_resolution": "رزولوشن کمتر از ۶۰۰×۶۰۰",
    "not_square": "قاب مربعی نیست",
    "reflection_risk": "بازتاب شدید/برق‌زدگی احتمالی",
    "color_cast": "ته‌رنگ نور/رنگ غیرطبیعی",
    "dark_or_uneven_light": "نور کم یا ناهمگون",
}

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS basalam_photo_scores(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  scorer_version TEXT NOT NULL,
  score REAL NOT NULL CHECK(score>=0 AND score<=1),
  score_percent REAL NOT NULL CHECK(score_percent>=0 AND score_percent<=100),
  acceptable INTEGER NOT NULL CHECK(acceptable IN (0,1)),
  threshold REAL NOT NULL,
  components_json TEXT NOT NULL,
  reasons_json TEXT NOT NULL,
  file_hash TEXT,
  width INTEGER, height INTEGER,
  confidence REAL CHECK(confidence>=0 AND confidence<=1),
  phash TEXT,
  scored_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_photo_scores_pid_score
  ON basalam_photo_scores(pid, score DESC);
CREATE INDEX IF NOT EXISTS idx_photo_scores_acceptable
  ON basalam_photo_scores(acceptable, score);
CREATE TABLE IF NOT EXISTS basalam_product_main_photo(
  pid INTEGER PRIMARY KEY REFERENCES basalam_products(pid),
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  score REAL NOT NULL CHECK(score>=0 AND score<=1),
  acceptable INTEGER NOT NULL CHECK(acceptable IN (0,1)),
  selected_at TEXT NOT NULL,
  method TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_main_photo_acceptable
  ON basalam_product_main_photo(acceptable, score);
CREATE VIEW IF NOT EXISTS v_basalam_product_photo_best AS
  SELECT p.pid, p.title, p.url,
         (SELECT COUNT(*) FROM basalam_photos ph WHERE ph.pid=p.pid
           AND ph.deleted_at IS NULL)
           AS photo_count,
         m.photo_id AS main_photo_id, m.score AS best_score,
         m.acceptable AS has_acceptable_photo
  FROM basalam_products p
  LEFT JOIN basalam_product_main_photo m ON m.pid=p.pid
  WHERE p.deleted_at IS NULL;
CREATE VIEW IF NOT EXISTS v_basalam_problematic_photos AS
  SELECT * FROM v_basalam_product_photo_best b
  WHERE b.photo_count=0 OR b.has_acceptable_photo=0
     OR EXISTS (SELECT 1 FROM basalam_registration_park_tags pk
                WHERE pk.pid=b.pid AND pk.active=1
                  AND pk.reason_category='needs_new_photo');
-- Single source for scorer version + optimal threshold + weights.
CREATE TABLE IF NOT EXISTS photo_scoring_config(
  id INTEGER PRIMARY KEY CHECK(id=1),
  scorer_version TEXT NOT NULL,
  threshold REAL NOT NULL CHECK(threshold>0 AND threshold<1),
  weights_json TEXT NOT NULL,
  derivation TEXT,
  updated_at TEXT NOT NULL);
-- Explicit tag for products not registrable on Digikala for photo
-- reasons (seller 2026-12-22). History kept: clearing sets cleared_at
-- and active=0, never hard-deletes. One active tag per product.
CREATE TABLE IF NOT EXISTS basalam_product_photo_tags(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  tag TEXT NOT NULL,
  label_fa TEXT NOT NULL,
  reason TEXT NOT NULL CHECK(reason IN ('no_photo','best_below_threshold')),
  best_score REAL,
  threshold REAL NOT NULL,
  scorer_version TEXT NOT NULL,
  tagged_at TEXT NOT NULL,
  cleared_at TEXT,
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
CREATE UNIQUE INDEX IF NOT EXISTS idx_photo_tags_one_active
  ON basalam_product_photo_tags(pid, tag) WHERE active=1;
CREATE INDEX IF NOT EXISTS idx_photo_tags_milad_list
  ON basalam_product_photo_tags(tag, active, best_score, pid);
-- Labeled validation set for tuning (product-level split; sources:
-- approved/needs-reedit history, visual contact-sheet labels).
CREATE TABLE IF NOT EXISTS basalam_photo_labels(
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL,
  label TEXT NOT NULL,
  source TEXT NOT NULL,
  labeled_at TEXT NOT NULL,
  PRIMARY KEY(photo_id, label, source));
-- Feedback loop: later Digikala outcome vs the selected main photo.
CREATE TABLE IF NOT EXISTS photo_outcome_feedback(
  id INTEGER PRIMARY KEY,
  dkp TEXT, pid INTEGER, photo_id INTEGER,
  scorer_version TEXT, outcome TEXT NOT NULL,
  detail TEXT, observed_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS idx_photo_feedback_pid
  ON photo_outcome_feedback(pid, observed_at);
-- rembg mask-quality checks (borderline band + top queue candidates).
CREATE TABLE IF NOT EXISTS basalam_photo_mask_checks(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  model TEXT NOT NULL, mask_frac REAL, fragmentation REAL,
  mask_quality REAL, checked_at TEXT NOT NULL);
-- Registration park tags (2026-12-22, batch 276): products reviewed at
-- the top of the queue and deliberately NOT registered (wrong sales
-- unit/pack, no usable photo angle, duplicate, unknown size/gold
-- claim). Active park excludes the product from the registration
-- queue so the next piece does not restart from known-parked items.
-- Soft-cleared (history kept) by the daily scoring run when a new
-- photo arrives or the title/unit changes materially vs the baseline
-- snapshot taken at park time.
CREATE TABLE IF NOT EXISTS basalam_registration_park_tags(
  id INTEGER PRIMARY KEY,
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  tag TEXT NOT NULL DEFAULT 'digikala_registration_parked',
  label_fa TEXT NOT NULL DEFAULT 'پارک ثبت دیجی‌کالا',
  reason_category TEXT NOT NULL CHECK(reason_category IN
    ('needs_new_photo','sale_unit_pack','duplicate',
     'size_gold_claim','moderation_deleted','other')),
  reason_code TEXT NOT NULL,
  detail_fa TEXT NOT NULL,
  needed_fa TEXT,
  best_score REAL,
  source TEXT NOT NULL,
  baseline_title TEXT,
  baseline_photos_json TEXT NOT NULL DEFAULT '[]',
  tagged_at TEXT NOT NULL,
  cleared_at TEXT,
  clear_reason TEXT,
  active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)));
CREATE UNIQUE INDEX IF NOT EXISTS idx_park_tags_one_active
  ON basalam_registration_park_tags(pid) WHERE active=1;
CREATE INDEX IF NOT EXISTS idx_park_tags_active_reason
  ON basalam_registration_park_tags(active, reason_category, pid);
-- Registration priority queue (seller 2026-12-22): eligible = live,
-- unmatched (not yet registered/matched); score is ranking only,
-- NO 0.65 gate (2027-01-02: gate collapsed queue to 22 and approvals fell),
-- Basalam stock > 5; ordered highest score first. Eligibility rules
-- (one-to-one pid check, claim, title/category) still apply on top.
-- queue view created in ensure_schema (needs A/B tables)
"""

TAG_UNREGISTRABLE = "digikala_photo_unregistrable"
TAG_LABEL_FA = "قابل ثبت در دیجی‌کالا نیست — عکس"
TAG_BORDERLINE = "photo_borderline_review"
TAG_BORDERLINE_FA = "عکس مرزی — بازبینی بصری"
BORDERLINE_BAND = 0.05
TAG_PARKED = "digikala_registration_parked"
TAG_PARKED_FA = "پارک ثبت دیجی‌کالا"
PARK_CATEGORIES = ("needs_new_photo", "sale_unit_pack", "duplicate",
                   "size_gold_claim", "moderation_deleted", "other")


def clamp(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, x))


def _components(mask):
    """Connected components of a boolean mask -> list of (area, bbox)."""
    try:
        from scipy import ndimage
        lab, n = ndimage.label(mask)
        if n == 0:
            return []
        objs = ndimage.find_objects(lab)
        areas = ndimage.sum(mask, lab, range(1, n + 1))
        out = []
        for i, sl in enumerate(objs):
            out.append((float(areas[i]),
                        (sl[1].start, sl[0].start, sl[1].stop, sl[0].stop)))
        return sorted(out, reverse=True)
    except Exception:
        return [(float(mask.sum()), (0, 0, mask.shape[1], mask.shape[0]))] \
            if mask.any() else []


def category_of(title: str) -> str:
    t = title or ""
    for key, words in [
        ("bead", ("مهره",)),
        ("earring", ("گوشواره",)),
        ("bracelet", ("دستبند", "پابند", "النگو", "بنگل")),
        ("tasbih", ("تسبیح",)),
        ("ring", ("انگشتر",)),
        ("necklace", ("گردنبند", "زنجیر")),
        ("pendant", ("آویز", "پلاک")),
        ("gem", ("نگین", "سنگ زینتی", "گوهر")),
    ]:
        if any(w in t for w in words):
            return key
    return "other"


_PACK_RE = re.compile(r"(بسته|پک|مجموعه)\s*(\d+|[۰-۹]+)?|(\d+|[۰-۹]+)\s*(عددی|تایی|عدد)")


def score_image(path: str, title: str) -> dict:
    """Pure scoring of one image file. Returns components/reasons/meta."""
    from PIL import Image
    import numpy as np

    reasons: list[str] = []
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            width, height = im.size
            small = im.copy()
            small.thumbnail((256, 256))
    except Exception:
        return {"score": 0.0, "components": {k: 0.0 for k in WEIGHTS},
                "reasons": ["unreadable_file"], "width": None,
                "height": None, "metrics": {}, "confidence": 0.05,
                "phash": None}

    a = np.asarray(small).astype(np.float32)
    h, w = a.shape[:2]
    gray = a.mean(axis=2)
    mx, mn = a.max(axis=2), a.min(axis=2)
    sat = np.where(mx > 0, (mx - mn) / np.maximum(mx, 1), 0)

    # --- background: border band statistics
    b = max(2, int(min(h, w) * 0.06))
    border = np.concatenate([
        a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3),
        a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    border_dist = np.sqrt(((border - bg) ** 2).sum(axis=1))
    uniformity = float((border_dist < 28).mean())
    bg_lum = float(bg.mean())
    bg_sat = float((bg.max() - bg.min()) / max(bg.max(), 1))
    whiteness = clamp((bg_lum - 120) / 135) * clamp(1 - bg_sat * 2.2)
    # Uniform non-white background is removable by the local pipeline:
    # it must not by itself sink the score.
    background = clamp(0.62 * uniformity + 0.38 * whiteness
                       if uniformity > 0.55 else
                       0.75 * uniformity + 0.25 * whiteness)
    if whiteness < 0.55:
        reasons.append("background_not_white")
    if uniformity < 0.62:
        reasons.append("background_busy")
    # shadow / gradient: corner luminance spread + border std
    corners = [gray[:b, :b].mean(), gray[:b, -b:].mean(),
               gray[-b:, :b].mean(), gray[-b:, -b:].mean()]
    gradient = clamp((max(corners) - min(corners)) / 90)
    border_std = clamp(float(border.std(axis=0).mean()) / 55)
    shadow_pen = clamp(0.6 * gradient + 0.4 * border_std)
    if shadow_pen > 0.45:
        reasons.append("shadow_gradient")
    background = clamp(background - 0.25 * shadow_pen * uniformity)

    # --- foreground mask vs background colour
    dist = np.sqrt(((a - bg) ** 2).sum(axis=2))
    fg = dist > 42
    # clean speckle: drop tiny components for bbox purposes
    comps = _components(fg)
    total = h * w
    big = [c for c in comps if c[0] >= 0.004 * total]
    if big:
        xs0 = min(c[1][0] for c in big); ys0 = min(c[1][1] for c in big)
        xs1 = max(c[1][2] for c in big); ys1 = max(c[1][3] for c in big)
    else:
        xs0, ys0, xs1, ys1 = 0, 0, w, h
    bbox_w, bbox_h = (xs1 - xs0) / w, (ys1 - ys0) / h
    occupancy = max(bbox_w, bbox_h)
    fg_frac = float(fg.mean())
    cx, cy = (xs0 + xs1) / 2 / w, (ys0 + ys1) / 2 / h
    center_off = math.hypot(cx - 0.5, cy - 0.5)

    # --- hand / skin
    r, g, bl = a[:, :, 0], a[:, :, 1], a[:, :, 2]
    skin = ((r > 95) & (g > 40) & (bl > 20) & (r > g) & (r > bl)
            & ((r - g) > 15) & ((mx - mn) > 15)
            & (np.abs(r - g) < 90) & (sat > 0.08) & (sat < 0.68))
    skin_frac = float(skin.mean())
    skin_fg = float((skin & fg).sum() / max(fg.sum(), 1))
    skin_edge = float(np.concatenate([
        skin[:b].ravel(), skin[-b:].ravel(),
        skin[:, :b].ravel(), skin[:, -b:].ravel()]).mean())
    # copper/rose-gold jewellery can look skin-like: only heavy when the
    # skin area is large and reaches the frame edge (a hand holding).
    # Require a large contiguous skin region (a hand), so skin-toned
    # stones (amber/carnelian/agate) do not false-positive.
    skin_comps = _components(skin)
    skin_blob = (skin_comps[0][0] / total) if skin_comps else 0.0
    hand_risk = clamp(skin_blob * 3.4) * clamp(0.55 + skin_edge * 1.8)
    if skin_blob > 0.16 and skin_edge > 0.18:
        hand_risk = clamp(hand_risk + 0.25)
    no_hand = clamp(1 - hand_risk)
    if hand_risk > 0.42:
        reasons.append("hand_or_model")
    elif skin_frac > 0.10:
        reasons.append("skin_tones")

    # --- text / collage / frame / extra objects proxies
    gx = np.abs(np.diff(gray, axis=1)); gy = np.abs(np.diff(gray, axis=0))
    edge = np.zeros_like(gray); edge[:, :-1] += gx; edge[:-1, :] += gy
    edge_density = float((edge > 42).mean())
    # straight full-length lines (collage seams / frames / text blocks)
    row_edge = (edge > 42).mean(axis=1); col_edge = (edge > 42).mean(axis=0)
    straight = float(max((row_edge > 0.72).mean(), (col_edge > 0.72).mean()))
    # high-frequency detail in the border band suggests text/objects there
    border_edge = float(np.concatenate([
        (edge[:b] > 42).ravel(), (edge[-b:] > 42).ravel(),
        (edge[:, :b] > 42).ravel(), (edge[:, -b:] > 42).ravel()]).mean())
    n_big = len(big)
    extra_area = sum(c[0] for c in big[1:]) / total if n_big > 1 else 0.0
    small_comps = sum(1 for c in comps
                      if 0.0002 * total <= c[0] < 0.004 * total)
    text_risk = clamp(straight * 6 + max(0.0, border_edge - 0.10) * 2.2
                      + max(0.0, edge_density - 0.16) * 1.6
                      + clamp((small_comps - 30) / 90) * 0.45)
    no_text = clamp(1 - text_risk - clamp(extra_area * 1.4) * 0.35)
    if straight > 0.012:
        reasons.append("collage_or_frame")
    if text_risk > 0.42:
        reasons.append("text_or_watermark")
    if extra_area > 0.10:
        reasons.append("extra_objects")

    # --- completeness / crop: foreground touching the frame edge
    touch = float(np.concatenate([
        fg[0].ravel(), fg[-1].ravel(), fg[:, 0].ravel(),
        fg[:, -1].ravel()]).mean())
    margin = min(xs0 / w, ys0 / h, 1 - xs1 / w, 1 - ys1 / h)
    completeness = clamp(1 - clamp(touch * 2.6) * 0.85
                         - (0.25 if margin <= 0.004 and touch > 0.05 else 0))
    if touch > 0.10:
        reasons.append("cropped_or_touching_edge")

    # --- occupancy / centering (target ~85% of square frame)
    occ_score = clamp(1 - abs(occupancy - 0.85) * 1.55)
    if occupancy < 0.45:
        occ_score = clamp(occ_score - 0.18 - (0.45 - occupancy) * 0.5)
        reasons.append("too_small_in_frame")
    if occupancy > 0.985:
        reasons.append("too_large_in_frame")
    centering = clamp(1 - center_off * 2.4)
    if center_off > 0.16:
        reasons.append("off_center")
    occupancy_centering = clamp(0.65 * occ_score + 0.35 * centering)

    # --- unit / category fit
    cat = category_of(title)
    pack = bool(_PACK_RE.search(title or ""))
    unit = 0.82  # neutral prior; only strong evidence moves it
    if cat == "bead" and not pack:
        # single-bead sales unit: many separated beads / a strand is wrong
        if n_big >= 6:
            unit = 0.18; reasons.append("multiple_units")
        elif n_big >= 3:
            unit = 0.42; reasons.append("multiple_units")
        elif n_big == 2:
            unit = 0.62
        else:
            unit = 0.92
        if fg_frac > 0.55 and n_big >= 3:
            unit = min(unit, 0.30)
    elif cat == "earring":
        unit = 0.92 if n_big in (1, 2) else (0.55 if n_big == 3 else 0.35)
        if n_big > 3:
            reasons.append("multiple_units")
    elif cat in ("bracelet", "tasbih", "necklace", "pendant", "ring", "gem"):
        if n_big >= 5:
            unit = 0.38; reasons.append("multiple_units")
        elif n_big >= 3:
            unit = 0.62
        else:
            unit = 0.90
    else:
        if n_big >= 6:
            unit = 0.45; reasons.append("multiple_units")
    if pack:
        unit = max(unit, 0.78)  # pack count in title: multiples expected
        reasons = [x for x in reasons if x != "multiple_units"]
    unit_category_fit = clamp(unit)

    # --- sharpness (Laplacian variance on gray)
    lap = (-4 * gray[1:-1, 1:-1] + gray[:-2, 1:-1] + gray[2:, 1:-1]
           + gray[1:-1, :-2] + gray[1:-1, 2:])
    sharp_var = float(lap.var())
    sharpness = clamp(math.log10(sharp_var + 1) / 3.1)
    if sharpness < 0.42:
        reasons.append("blurry")

    # --- resolution / aspect
    res = clamp(min(width, height) / 600)
    aspect = min(width, height) / max(width, height)
    resolution_aspect = clamp(0.7 * res + 0.3 * clamp((aspect - 0.55) / 0.45))
    if min(width, height) < 600:
        reasons.append("low_resolution")
    if aspect < 0.82:
        reasons.append("not_square")

    # --- lighting / colour cast / reflection
    blown = float(((gray > 248) & fg).mean())          # specular blow-out
    dark_frac = float((gray < 28).mean())
    cast = float(np.abs(border.mean(axis=0) - bg_lum).max()) / 60
    lighting = clamp(1 - clamp(blown * 6) * 0.45
                     - clamp(cast) * 0.30
                     - clamp(max(0.0, dark_frac - 0.35)) * 0.5
                     - shadow_pen * 0.25)
    if blown > 0.045:
        reasons.append("reflection_risk")
    if cast > 0.55:
        reasons.append("color_cast")
    if dark_frac > 0.55:
        reasons.append("dark_or_uneven_light")

    comps_score = {
        "background": round(clamp(background), 4),
        "no_hand_model": round(no_hand, 4),
        "no_text_extra": round(no_text, 4),
        "completeness": round(completeness, 4),
        "occupancy_centering": round(occupancy_centering, 4),
        "unit_category_fit": round(unit_category_fit, 4),
        "sharpness": round(sharpness, 4),
        "resolution_aspect": round(resolution_aspect, 4),
        "lighting_reflection": round(lighting, 4),
    }
    # Fixability («با کدوم عکس‌ها راحتم اصلاحشون کنم»): how comfortably
    # the local pipeline converts this photo to an acceptable main —
    # background separability/uniformity, completeness (no occlusion),
    # no hand to remove, resolution headroom, shadow attachment,
    # unit correctness. Bake-off 2026-12-22: B+25% fixability tied the
    # best AUC (0.562) with lower false-registrable at 0.70 than B;
    # logistic on components was worse (0.526, noisy labels) and was
    # rejected. Final = 0.75*acceptability + 0.25*fixability.
    fixability = clamp(
        0.30 * uniformity + 0.20 * completeness + 0.15 * no_hand
        + 0.15 * resolution_aspect + 0.10 * (1 - shadow_pen)
        + 0.10 * unit_category_fit)
    comps_score["fixability"] = round(fixability, 4)
    score = (0.75 * sum(WEIGHTS[k] * comps_score[k] for k in WEIGHTS)
             + 0.25 * fixability)
    # Fatal-defect caps: defects the local pipeline cannot fix cap the
    # attainable score (good sharpness/whiteness cannot compensate).
    # Soft cap (cap + 20% of the excess) keeps ordering inside the
    # capped group for registration prioritisation.
    caps = []
    if hand_risk > 0.62:
        caps.append(0.45)
    if text_risk > 0.68:
        caps.append(0.50)
    if touch > 0.30:
        caps.append(0.55)
    if unit_category_fit <= 0.30:
        caps.append(0.50)
    if uniformity < 0.35 and hand_risk > 0.4:
        caps.append(0.42)
    for cap in caps:
        if score > cap:
            score = cap + (score - cap) * 0.2
    # Confidence: component agreement + distance from the threshold.
    _vals = list(comps_score.values())
    _spread = (sum((v - sum(_vals) / len(_vals)) ** 2
                   for v in _vals) / len(_vals)) ** 0.5
    confidence = clamp(0.55 + abs(score - ACCEPTABLE_THRESHOLD) * 0.9
                       - _spread * 0.55, 0.05, 0.98)
    # Perceptual hash (dHash 64-bit) for near-duplicate detection.
    _g = np.asarray(small.convert("L").resize((9, 8))).astype(int)
    phash = "".join("1" if _g[i, j] > _g[i, j + 1] else "0"
                    for i in range(8) for j in range(8))
    phash = format(int(phash, 2), "016x")

    metrics = {
        "bg_rgb": [round(float(x), 1) for x in bg],
        "bg_uniformity": round(uniformity, 4),
        "bg_whiteness": round(whiteness, 4),
        "shadow_gradient": round(shadow_pen, 4),
        "skin_frac": round(skin_frac, 4),
        "skin_edge_frac": round(skin_edge, 4),
        "edge_density": round(edge_density, 4),
        "straight_line_frac": round(straight, 4),
        "big_components": n_big,
        "fg_frac": round(fg_frac, 4),
        "bbox_occupancy": round(occupancy, 4),
        "center_offset": round(center_off, 4),
        "edge_touch_frac": round(touch, 4),
        "sharpness_var": round(sharp_var, 1),
        "category": cat,
    }
    metrics["skin_blob_frac"] = round(skin_blob, 4)
    metrics["small_components"] = small_comps
    metrics["caps_applied"] = caps
    # v3 features (2026-12-28): explicit shadow attached to the mask
    # ring, glare/blown pixels inside the foreground, continuous
    # occupancy/margin. Metrics only — score_a (v1) is unchanged.
    try:
        from scipy import ndimage as _ndi
        _ring = _ndi.binary_dilation(fg, iterations=3) & ~fg
        metrics["shadow_ring"] = round(float(
            ((gray < bg_lum - 18) & (sat < 0.25) & _ring).sum()
            / max(_ring.sum(), 1)), 4)
    except Exception:
        metrics["shadow_ring"] = 0.0
    _fg_n = max(int(fg.sum()), 1)
    metrics["blown_fg"] = round(float(
        ((gray > 248) & fg).sum() / _fg_n), 4)
    metrics["glare_fg"] = round(float(
        ((gray > 235) & (sat < 0.12) & fg).sum() / _fg_n), 4)
    metrics["occ_raw"] = round(float(occupancy), 4)
    metrics["margin_raw"] = round(float(margin), 4)
    if metrics["shadow_ring"] > 0.35:
        reasons.append("shadow_gradient")
    if metrics["blown_fg"] > 0.02:
        reasons.append("reflection_risk")
    return {"score": round(clamp(score), 4), "components": comps_score,
            "reasons": sorted(set(reasons)), "width": width,
            "height": height, "metrics": metrics,
            "confidence": round(confidence, 4), "phash": phash}


def _job(args):
    photo_id, pid, path, title = args
    if not path or not os.path.exists(path):
        res = {"score": 0.0, "components": {k: 0.0 for k in WEIGHTS},
               "reasons": ["unreadable_file"], "width": None,
               "height": None, "metrics": {}, "confidence": 0.05,
               "phash": None}
    else:
        res = score_image(path, title or "")
    return photo_id, pid, res


_VIEW_NAMES = ("v_digikala_registration_queue",
               "v_basalam_problematic_photos",
               "v_basalam_product_photo_best")


def ensure_schema(db: sqlite3.Connection) -> None:
    # Migration 2026-12-24: soft-delete columns on basalam_photos
    # (album-removed photos keep score/label history; live-only
    # selection below). Must precede view recreation, whose
    # definitions reference ph.deleted_at.
    cols = {r[1] for r in db.execute("PRAGMA table_info(basalam_photos)")}
    for col in ("deleted_at", "deleted_reason"):
        if cols and col not in cols:
            db.execute(f"ALTER TABLE basalam_photos ADD COLUMN {col} TEXT")
    # Views are dropped/recreated so definition upgrades (e.g. park-tag
    # exclusion from the queue) reach existing canonical DBs; tables
    # are CREATE IF NOT EXISTS and never dropped.
    for view in _VIEW_NAMES:
        db.execute(f"DROP VIEW IF EXISTS {view}")
    db.executescript(SCHEMA_SQL)
    # Migration 2026-12-22: park reason_category CHECK gains
    # 'moderation_deleted' (batch-276 GN20627/GN20631 deleted by
    # moderation, cause unknown). Rebuild in place, rows preserved.
    row = db.execute(
        "SELECT sql FROM sqlite_master WHERE type='table' "
        "AND name='basalam_registration_park_tags'").fetchone()
    if row and "moderation_deleted" not in (row[0] or ""):
        cols = [r[1] for r in db.execute(
            "PRAGMA table_info(basalam_registration_park_tags)")]
        collist = ",".join(cols)
        db.execute("ALTER TABLE basalam_registration_park_tags "
                   "RENAME TO park_tags_pre_moderation_deleted")
        db.executescript(SCHEMA_SQL)
        db.execute(
            f"INSERT INTO basalam_registration_park_tags({collist}) "
            f"SELECT {collist} FROM park_tags_pre_moderation_deleted")
        db.execute("DROP TABLE park_tags_pre_moderation_deleted")
        db.commit()
    # ALTER TABLE ... RENAME rewrites view references to the temp
    # name; always finish with fresh view definitions.
    for view in _VIEW_NAMES:
        db.execute(f"DROP VIEW IF EXISTS {view}")
    db.executescript(SCHEMA_SQL)
    ensure_checks_schema(db)
    db.execute("DROP VIEW IF EXISTS v_digikala_registration_queue")
    db.executescript(QUEUE_VIEW_SQL)


def reselect_mains(db: sqlite3.Connection, now: str) -> int:
    """Exactly one main per product with photos: highest score, then
    earlier position, then higher resolution, then lower photo id."""
    ensure_checks_schema(db)
    db.execute("DELETE FROM basalam_product_main_photo")
    # Effective score = base visual score capped by photo checks
    # (duplicate/count per photo, album per product; batch371).
    db.execute(
        """INSERT INTO basalam_product_main_photo
             (pid, photo_id, score, acceptable, selected_at, method,
              base_score, check_cap, check_status,
              score_a, score_b, score_a_version, score_b_version)
           SELECT pid, photo_id, eff_score,
                  CASE WHEN eff_score >= ? THEN 1 ELSE 0 END, ?, ?,
                  base_score, check_cap, check_status,
                  base_score, eff_score, ?, ?
           FROM (SELECT s.pid, s.photo_id, s.score AS base_score,
                        MIN(s.score,
                            COALESCE(pc.cap, 1.0),
                            COALESCE(ac.cap_score, 1.0)) AS eff_score,
                        NULLIF(MIN(COALESCE(pc.cap, 1.0),
                                   COALESCE(ac.cap_score, 1.0)),
                               1.0) AS check_cap,
                        CASE WHEN pc.worst = 'fail'
                               OR ac.status = 'fail' THEN 'fail'
                             WHEN pc.worst = 'uncertain'
                               OR ac.status = 'uncertain'
                               THEN 'uncertain'
                             ELSE 'pass' END AS check_status,
                        ROW_NUMBER() OVER (
                          PARTITION BY s.pid
                          ORDER BY COALESCE(s.score_b, MIN(s.score,
                                       COALESCE(pc.cap, 1.0),
                                       COALESCE(ac.cap_score, 1.0)))
                                     DESC,
                                   s.score DESC, ph.position ASC,
                                   COALESCE(s.width,0)*
                                     COALESCE(s.height,0) DESC,
                                   s.photo_id ASC) AS rn
                 FROM basalam_photo_scores s
                 JOIN basalam_photos ph ON ph.id = s.photo_id
                      AND ph.deleted_at IS NULL
                 JOIN basalam_products bp ON bp.pid = s.pid
                      AND bp.deleted_at IS NULL
                 LEFT JOIN (SELECT photo_id, MIN(cap_score) AS cap,
                              CASE WHEN SUM(status='fail')>0
                                     THEN 'fail'
                                   WHEN SUM(status='uncertain')>0
                                     THEN 'uncertain'
                                   ELSE 'pass' END AS worst
                            FROM basalam_photo_checks
                            GROUP BY photo_id) pc
                        ON pc.photo_id = s.photo_id
                 LEFT JOIN basalam_product_photo_checks ac
                        ON ac.pid = s.pid
                       AND ac.check_code = 'album_consistency')
           WHERE rn = 1""",
        (ACCEPTABLE_THRESHOLD, now,
         f"highest effective score ({SCORER_VERSION} capped by "
         f"{CHECKER_VERSION}); tie: base score, position, resolution",
         SCORE_A_VERSION, SCORE_B_VERSION))
    # Product-level A/B: best A and best B across the album, stored
    # side by side (photo_id remains the B-main candidate).
    db.execute(
        """UPDATE basalam_product_main_photo SET
             score_a = (SELECT MAX(score_a) FROM basalam_photo_scores
                        WHERE pid = basalam_product_main_photo.pid),
             score_b = (SELECT MAX(score_b) FROM basalam_photo_scores
                        WHERE pid = basalam_product_main_photo.pid)""")
    return db.execute(
        "SELECT COUNT(*) FROM basalam_product_main_photo").fetchone()[0]


def sync_config(db: sqlite3.Connection, now: str,
                derivation: str = "") -> None:
    db.execute(
        """INSERT INTO photo_scoring_config
             (id, scorer_version, threshold, weights_json, derivation,
              updated_at) VALUES (1,?,?,?,?,?)
           ON CONFLICT(id) DO UPDATE SET
             scorer_version=excluded.scorer_version,
             threshold=excluded.threshold,
             weights_json=excluded.weights_json,
             derivation=CASE WHEN excluded.derivation<>''
                             THEN excluded.derivation
                             ELSE photo_scoring_config.derivation END,
             updated_at=excluded.updated_at""",
        (SCORER_VERSION, ACCEPTABLE_THRESHOLD,
         json.dumps(WEIGHTS), derivation, now))


def _apply_tag(db, tag, label, desired, now):
    active = {pid: (tid, reason, best) for tid, pid, reason, best in
              db.execute("SELECT id, pid, reason, best_score "
                         "FROM basalam_product_photo_tags "
                         "WHERE tag=? AND active=1", (tag,))}
    added = removed = updated = 0
    for pid, (reason, best) in desired.items():
        if pid not in active:
            db.execute(
                """INSERT INTO basalam_product_photo_tags
                     (pid, tag, label_fa, reason, best_score, threshold,
                      scorer_version, tagged_at, active)
                   VALUES (?,?,?,?,?,?,?,?,1)""",
                (pid, tag, label, reason, best,
                 ACCEPTABLE_THRESHOLD, SCORER_VERSION, now))
            added += 1
        elif active[pid][1] != reason or active[pid][2] != best:
            db.execute(
                "UPDATE basalam_product_photo_tags SET reason=?, "
                "best_score=?, threshold=?, scorer_version=? WHERE id=?",
                (reason, best, ACCEPTABLE_THRESHOLD, SCORER_VERSION,
                 active[pid][0]))
            updated += 1
    for pid, (tid, _r, _b) in active.items():
        if pid not in desired:
            db.execute(
                "UPDATE basalam_product_photo_tags SET active=0, "
                "cleared_at=? WHERE id=?", (now, tid))
            removed += 1
    return {"active": len(desired), "added": added,
            "removed": removed, "updated": updated}


def recompute_tags(db: sqlite3.Connection, now: str) -> dict:
    """Unregistrable tag = best score < threshold, or no photo.
    Borderline tag = best score within ±BORDERLINE_BAND of threshold
    (visual-review flag, distinct from unregistrable). Recomputed from
    the selected mains every run; history rows are soft-cleared."""
    unreg, borderline = {}, {}
    for pid, photo_count, best in db.execute(
            "SELECT pid, photo_count, best_score "
            "FROM v_basalam_product_photo_best"):
        if photo_count == 0:
            unreg[pid] = ("no_photo", None)
        elif best is None or best < ACCEPTABLE_THRESHOLD:
            unreg[pid] = ("best_below_threshold", best)
        if best is not None and abs(best - ACCEPTABLE_THRESHOLD) \
                <= BORDERLINE_BAND:
            borderline[pid] = ("best_below_threshold", best)
    a = _apply_tag(db, TAG_UNREGISTRABLE, TAG_LABEL_FA, unreg, now)
    b = _apply_tag(db, TAG_BORDERLINE, TAG_BORDERLINE_FA, borderline, now)
    return {"tags_active": a["active"], "tags_added": a["added"],
            "tags_removed": a["removed"], "tags_updated": a["updated"],
            "borderline_active": b["active"],
            "borderline_added": b["added"],
            "borderline_removed": b["removed"]}



def _norm_title(title) -> str:
    return " ".join((title or "").split())


def _photo_signature(db, pid):
    return [[pid_photo, fhash or url] for pid_photo, fhash, url in
            db.execute("SELECT id, file_hash, url FROM basalam_photos "
                       "WHERE pid=? AND deleted_at IS NULL ORDER BY id",
                       (pid,))]


def park_products(db, rows, now: str, source: str) -> dict:
    """Insert/refresh active park tags. rows: dicts with pid,
    reason_category, reason_code, detail_fa, needed_fa (optional).
    Baseline title + photo signature snapshot at park time drive the
    automatic soft-clear in clear_stale_park_tags()."""
    added = updated = skipped = 0
    for row in rows:
        pid = int(row["pid"])
        cat = row["reason_category"]
        if cat not in PARK_CATEGORIES:
            raise ValueError(f"bad park category {cat!r} pid={pid}")
        prod = db.execute(
            "SELECT title FROM basalam_products "
            "WHERE pid=? AND deleted_at IS NULL", (pid,)).fetchone()
        if prod is None:
            skipped += 1
            continue
        best = db.execute(
            "SELECT score FROM basalam_product_main_photo WHERE pid=?",
            (pid,)).fetchone()
        baseline = json.dumps(_photo_signature(db, pid),
                              ensure_ascii=False)
        active = db.execute(
            "SELECT id FROM basalam_registration_park_tags "
            "WHERE pid=? AND active=1", (pid,)).fetchone()
        vals = (TAG_PARKED, TAG_PARKED_FA, cat, row["reason_code"],
                row["detail_fa"], row.get("needed_fa"),
                best[0] if best else None, source, prod[0], baseline)
        if active:
            db.execute(
                """UPDATE basalam_registration_park_tags SET
                     tag=?, label_fa=?, reason_category=?, reason_code=?,
                     detail_fa=?, needed_fa=?, best_score=?, source=?,
                     baseline_title=?, baseline_photos_json=?
                   WHERE id=?""", vals + (active[0],))
            updated += 1
        else:
            db.execute(
                """INSERT INTO basalam_registration_park_tags
                     (pid, tag, label_fa, reason_category, reason_code,
                      detail_fa, needed_fa, best_score, source,
                      baseline_title, baseline_photos_json, tagged_at,
                      active)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1)""",
                (pid,) + vals + (now,))
            added += 1
    return {"park_added": added, "park_updated": updated,
            "park_skipped": skipped,
            "park_active": db.execute(
                "SELECT COUNT(*) FROM basalam_registration_park_tags "
                "WHERE active=1").fetchone()[0]}


def clear_stale_park_tags(db, now: str) -> dict:
    """Soft-clear active park tags whose blocker may have changed:
    a new/changed photo arrived, the title (sale unit) changed
    materially vs baseline, or the product got matched meanwhile.
    Photo removal alone never clears. History rows are kept."""
    cleared = {}
    rows = db.execute(
        """SELECT pk.id, pk.pid, pk.baseline_title,
                  pk.baseline_photos_json, p.title, p.deleted_at,
                  pk.reason_category
           FROM basalam_registration_park_tags pk
           JOIN basalam_products p ON p.pid = pk.pid
           WHERE pk.active=1""").fetchall()
    for (tid, pid, base_title, base_photos, title, deleted_at,
         category) in rows:
        reason = None
        if deleted_at is not None:
            reason = "product_deleted"
        elif category == "moderation_deleted":
            # Cause unknown: a new photo/title change or the still-
            # active match must NOT auto-clear. Cleared manually only
            # after the deletion reason is read from the panel and a
            # re-registration decision is made (match soft-release +
            # park clear in the same action).
            continue
        elif db.execute(
                "SELECT 1 FROM basalam_registration_park_tags "
                "WHERE id=? AND source=?", (tid, CHECKER_VERSION)
                ).fetchone() and not db.execute(
                "SELECT 1 FROM basalam_product_main_photo "
                "WHERE pid=? AND check_status IN ('fail','uncertain')",
                (pid,)).fetchone():
            reason = "new_photo_arrived"
        elif db.execute(
                "SELECT 1 FROM matches WHERE basalam_pid=? "
                "AND deleted_at IS NULL", (pid,)).fetchone():
            reason = "already_matched"
        elif _norm_title(title) != _norm_title(base_title):
            reason = "title_or_unit_changed"
        else:
            baseline = {int(i): h for i, h in
                        json.loads(base_photos or "[]")}
            for photo_id, sig in _photo_signature(db, pid):
                if baseline.get(photo_id) != sig:
                    reason = "new_photo_arrived"
                    break
        if reason:
            db.execute(
                "UPDATE basalam_registration_park_tags "
                "SET active=0, cleared_at=?, clear_reason=? WHERE id=?",
                (now, reason, tid))
            cleared[reason] = cleared.get(reason, 0) + 1
    return {"park_cleared": sum(cleared.values()),
            "park_cleared_by": cleared,
            "park_active": db.execute(
                "SELECT COUNT(*) FROM basalam_registration_park_tags "
                "WHERE active=1").fetchone()[0]}


# ---------------------------------------------------------------------
# Photo checks v1 (seller finding 2026-12-25, batch 371): six products
# scored 0.952-0.986 yet three were held for count mismatch
# (visible objects != sale quantity) and album inconsistency, and one
# main photo was pixel-identical to another DKP's photo. Visual
# quality alone misses these, so every photo/product now also gets:
#   duplicate_photo  exact file hash or verified near-duplicate
#                    (phash candidate + 32x32 correlation) across pids
#   object_count     declared sale quantity (unit_quantity/title pack)
#                    vs visible object estimate (separated similar
#                    components; bead/gem strand-pile peak count)
#   album_consistency album photos vs main candidate: duplicate or
#                    confident count disagreement / identity doubt
# fail = hard cap 0.50, uncertain = cap 0.64 (visual review, never a
# guessed pass); caps apply to the effective main-photo score, so a
# capped product cannot top the registration queue. Reasons are
# queryable enums (photo_check_* domains in enum_registry).
CHECKER_VERSION = "photo-checks-v1"
SCORE_A_VERSION = "photo-score-v1"          # old algorithm (visual)
SCORE_B_VERSION = "photo-score-v3-checks"   # v3 model blended with v2 (A capped by checks); see photo_score_v3.py
CAP_FAIL = 0.50
CAP_UNCERTAIN = 0.64
CHECK_ENUMS = {
    "photo_check_code": [
        ("duplicate_photo", "عکس تکراری بین کالاها"),
        ("object_count", "تعداد اشیا در عکس"),
        ("album_consistency", "هماهنگی آلبوم")],
    "photo_check_status": [
        ("pass", "قبول"), ("fail", "رد"),
        ("uncertain", "نامطمئن — بازبینی بصری"),
        ("not_applicable", "قابل اعمال نیست")],
    "photo_check_reason": [
        ("ok", "بدون مغایرت"),
        ("exact_duplicate_photo", "عکس دقیقاً تکراری با کالای دیگر"),
        ("near_duplicate_photo", "عکس تقریباً تکراری با کالای دیگر"),
        ("count_mismatch", "تعداد در عکس با تعداد فروش مغایر است"),
        ("count_uncertain", "تعداد اشیا با اطمینان شمرده نشد"),
        ("unit_not_countable", "واحد فروش عددی نیست"),
        ("album_count_mismatch", "تعداد در عکس آلبوم با عکس اصلی/فروش مغایر است"),
        ("album_duplicate_photo", "عکس آلبوم تکراری با کالای دیگر است"),
        ("album_identity_uncertain", "هماهنگی هویت عکس آلبوم با اصلی نامطمئن است"),
        ("unreadable_file", "فایل عکس خوانا نیست")],
    "checker_version": [("photo-checks-v1", "photo-checks-v1")],
    "score_algorithm": [("photo-score-v1", "الگوریتم قبلی A"),
                        ("photo-score-v2-checks", "الگوریتم B نسخه ۲"),
                        ("photo-score-v3-checks", "الگوریتم B نسخه ۳")],
    "ab_arm": [("A", "بازوی A — الگوریتم قبلی"),
               ("B", "بازوی B — الگوریتم جدید")],
    "ab_outcome": [("pending", "در انتظار ثبت"),
                   ("submitted", "ارسال‌شده"),
                   ("approved", "تأییدشده"),
                   ("in_review", "در حال بررسی"),
                   ("needs_edit", "نیاز به ویرایش"),
                   ("deleted", "حذف‌شده"),
                   ("duplicate", "تکراری"),
                   ("parked", "پارک‌شده")],
}
CHECKS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS basalam_photo_checks(
  photo_id INTEGER NOT NULL REFERENCES basalam_photos(id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  check_code TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN
    ('pass','fail','uncertain','not_applicable')),
  reason_code TEXT NOT NULL,
  declared_qty REAL,
  visible_count REAL,
  count_confidence REAL CHECK(count_confidence>=0 AND count_confidence<=1),
  duplicate_pid INTEGER,
  duplicate_photo_id INTEGER,
  duplicate_dkp TEXT,
  hamming INTEGER,
  cap_score REAL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  checker_version TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  PRIMARY KEY(photo_id, check_code));
CREATE INDEX IF NOT EXISTS idx_photo_checks_status
  ON basalam_photo_checks(check_code, status, pid);
CREATE TABLE IF NOT EXISTS basalam_product_photo_checks(
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  check_code TEXT NOT NULL,
  status TEXT NOT NULL CHECK(status IN
    ('pass','fail','uncertain','not_applicable')),
  reason_code TEXT NOT NULL,
  main_photo_id INTEGER,
  offending_photo_id INTEGER,
  cap_score REAL,
  detail_json TEXT NOT NULL DEFAULT '{}',
  checker_version TEXT NOT NULL,
  checked_at TEXT NOT NULL,
  PRIMARY KEY(pid, check_code));
CREATE INDEX IF NOT EXISTS idx_product_photo_checks_status
  ON basalam_product_photo_checks(check_code, status);
CREATE TABLE IF NOT EXISTS basalam_photo_fingerprints(
  photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
  file_hash TEXT,
  gray32 BLOB,
  fg_rgb_json TEXT,
  computed_at TEXT NOT NULL);
CREATE VIEW IF NOT EXISTS v_photo_check_summary AS
  SELECT check_code, status, reason_code, COUNT(*) AS n
  FROM basalam_photo_checks GROUP BY check_code, status, reason_code;
CREATE TABLE IF NOT EXISTS photo_ab_experiments(
  experiment_id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  frozen_at TEXT,
  score_a_version TEXT NOT NULL,
  score_b_version TEXT NOT NULL,
  arm_size INTEGER NOT NULL,
  status TEXT NOT NULL DEFAULT 'frozen',
  metrics_json TEXT NOT NULL DEFAULT '{}',
  note TEXT);
CREATE TABLE IF NOT EXISTS photo_ab_assignments(
  experiment_id TEXT NOT NULL
    REFERENCES photo_ab_experiments(experiment_id),
  pid INTEGER NOT NULL REFERENCES basalam_products(pid),
  arm TEXT NOT NULL CHECK(arm IN ('A','B')),
  rank_in_arm INTEGER NOT NULL,
  score_a REAL, score_b REAL,
  category TEXT, stock INTEGER,
  assigned_account TEXT,
  batch_no INTEGER,
  gate_result TEXT,
  outcome TEXT NOT NULL DEFAULT 'pending',
  dkp TEXT,
  submitted_at TEXT, outcome_at TEXT,
  effort_minutes REAL, edits_count INTEGER, reuploads_count INTEGER,
  parked INTEGER NOT NULL DEFAULT 0,
  detail_json TEXT NOT NULL DEFAULT '{}',
  PRIMARY KEY(experiment_id, pid),
  UNIQUE(experiment_id, arm, rank_in_arm));
CREATE INDEX IF NOT EXISTS idx_ab_assignments_arm
  ON photo_ab_assignments(experiment_id, arm, outcome);
CREATE VIEW IF NOT EXISTS v_product_photo_check_summary AS
  SELECT check_code, status, reason_code, COUNT(*) AS n
  FROM basalam_product_photo_checks
  GROUP BY check_code, status, reason_code;
"""
_FA_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")


def declared_quantity(title, unit_type, unit_quantity):
    """Sale quantity in countable objects, or None when the unit is
    not countable (gram/cm/unknown). Title pack count wins when it
    disagrees with unit_quantity (reviewer reads the title)."""
    t = (title or "").translate(_FA_DIGITS)
    m = re.search(r"(?:بسته|پک)\s*(\d+)\s*(?:عددی|تایی)?|"
                  r"(\d+)\s*(?:عددی|تایی)", t)
    title_qty = None
    if m:
        title_qty = int(m.group(1) or m.group(2))
    if unit_type == "جفت":
        return (title_qty or 2), "pair_unit"
    if unit_type == "عددی" and unit_quantity:
        q = float(unit_quantity)
        if title_qty and title_qty != q:
            return float(title_qty), "title_pack"
        return q, "unit_quantity"
    if title_qty:
        return float(title_qty), "title_pack"
    return None, "unit_not_countable"


def _mask_components(a, bg, thr):
    import numpy as np
    from scipy import ndimage
    dist = np.sqrt(((a - bg) ** 2).sum(axis=2))
    fg = dist > thr
    fg = ndimage.binary_opening(fg, structure=np.ones((3, 3)))
    lab, n = ndimage.label(fg)
    total = a.shape[0] * a.shape[1]
    areas = sorted((float(x) for x in
                    ndimage.sum(fg, lab, range(1, n + 1))),
                   reverse=True) if n else []
    big = [x for x in areas if x >= 0.0015 * total]
    similar = []
    if len(big) >= 2:
        med = float(np.median(big))
        similar = [x for x in big if 0.30 * med <= x <= 3.0 * med]
        if sum(similar) < 0.55 * max(sum(big), 1):
            similar = []
    return fg, big, similar


def analyze_count(path, title, unit_type, unit_quantity):
    """Visible-object estimate + count verdict for one photo.
    Strong evidence only fails; merged/ambiguous scenes are
    uncertain (visual review), never a guessed pass."""
    from PIL import Image
    import numpy as np
    from scipy import ndimage
    declared, declared_src = declared_quantity(
        title, unit_type, unit_quantity)
    base = {"declared_qty": declared, "declared_source": declared_src,
            "visible_count": None, "count_confidence": None}
    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((384, 384))
            a = np.asarray(im).astype(np.float32)
            gray32 = np.asarray(
                Image.fromarray(a.astype("uint8")).convert("L")
                .resize((32, 32))).astype("uint8")
    except Exception:
        return {**base, "status": "uncertain",
                "reason_code": "unreadable_file",
                "detail": {}, "gray32": None, "fg_rgb": None}
    h, w = a.shape[:2]
    b = max(2, int(min(h, w) * 0.06))
    border = np.concatenate([
        a[:b].reshape(-1, 3), a[-b:].reshape(-1, 3),
        a[:, :b].reshape(-1, 3), a[:, -b:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    fg, big, similar = _mask_components(a, bg, 42)
    _fg2, _big2, similar2 = _mask_components(a, bg, 85)
    comp_count = max(len(similar), len(similar2))
    dt = ndimage.distance_transform_edt(fg)
    fp = max(9, int(min(h, w) / 19) | 1)
    mx = ndimage.maximum_filter(dt, size=fp)
    peaks = int(ndimage.label((dt == mx) & (dt >= 6))[1])
    dt_max = float(dt.max()) if dt.size else 0.0
    fg_rgb = ([round(float(x), 1) for x in a[fg].mean(axis=0)]
              if fg.any() else None)
    detail = {"components_similar": comp_count,
              "components_big": len(big), "peak_count": peaks,
              "dt_max_frac": round(dt_max / max(min(h, w), 1), 4),
              "fg_frac": round(float(fg.mean()), 4),
              "category": category_of(title or "")}
    out = {**base, "detail": detail, "gray32": gray32.tobytes(),
           "fg_rgb": fg_rgb}
    if declared is None:
        return {**out, "status": "not_applicable",
                "reason_code": "unit_not_countable"}
    cat = detail["category"]
    # Separated similar objects: the reliable counter (pack photos).
    if comp_count >= 2:
        out["visible_count"] = float(comp_count)
        out["count_confidence"] = 0.9
        if comp_count == declared:
            return {**out, "status": "pass", "reason_code": "ok"}
        # Category-aware (2026-12-28): earrings are sold as a pair —
        # two separated earrings with declared 1 is the pair, not a
        # mismatch. Composite single items (bracelet/tasbih/necklace)
        # fragment into several components; separated-component
        # evidence alone must not hard-fail them (count-check
        # precision vs panel unit_count was 10%) — uncertain instead.
        if cat == "earring" and declared == 1 and comp_count == 2:
            return {**out, "status": "pass", "reason_code": "ok",
                    "count_confidence": 0.85}
        if cat in ("bracelet", "tasbih", "necklace") \
                and declared == 1:
            return {**out, "status": "uncertain",
                    "reason_code": "count_uncertain",
                    "count_confidence": 0.5}
        if declared == 1 and comp_count >= 3:
            return {**out, "status": "fail",
                    "reason_code": "count_mismatch"}
        if declared >= 2 and comp_count >= 3:
            return {**out, "status": "fail",
                    "reason_code": "count_mismatch"}
        return {**out, "status": "uncertain",
                "reason_code": "count_uncertain",
                "count_confidence": 0.55}
    # Touching round objects (bead/gem strand or pile): many small
    # distance peaks with small radius. A single large bead/gem has
    # a large dt_max and few peaks; composite items (bracelet,
    # tasbih, necklace) are one sale unit however many beads.
    if cat in ("bead", "gem"):
        out["visible_count"] = float(peaks)
        if declared <= 2 and peaks >= 8 and dt_max < 0.10 * min(h, w):
            return {**out, "status": "fail",
                    "reason_code": "count_mismatch",
                    "count_confidence": 0.85}
        if declared <= 2 and peaks >= 4:
            return {**out, "status": "uncertain",
                    "reason_code": "count_uncertain",
                    "count_confidence": 0.5}
        if declared >= 10:
            if peaks and abs(peaks - declared) <= 0.45 * declared:
                return {**out, "status": "pass", "reason_code": "ok",
                        "count_confidence": 0.7}
            return {**out, "status": "uncertain",
                    "reason_code": "count_uncertain",
                    "count_confidence": 0.45}
        return {**out, "status": "pass", "reason_code": "ok",
                "count_confidence": 0.75}
    if declared >= 3:
        # Merged pack scene: cannot verify the count locally.
        return {**out, "status": "uncertain",
                "reason_code": "count_uncertain",
                "count_confidence": 0.4}
    return {**out, "status": "pass", "reason_code": "ok",
            "visible_count": 1.0, "count_confidence": 0.7}


def _check_job(args):
    photo_id, pid, path, title, unit_type, unit_quantity = args
    if not path or not os.path.exists(path):
        res = {"declared_qty": None, "visible_count": None,
               "count_confidence": None, "status": "uncertain",
               "reason_code": "unreadable_file", "detail": {},
               "gray32": None, "fg_rgb": None}
    else:
        res = analyze_count(path, title, unit_type, unit_quantity)
    return photo_id, pid, res

QUEUE_VIEW_SQL = "CREATE VIEW IF NOT EXISTS v_digikala_registration_queue AS\n  SELECT p.pid, p.title, p.url, p.stock, p.price_toman,\n         p.original_price_toman, m.photo_id AS main_photo_id,\n         m.score AS best_score, m.score_a, m.score_b,\n         RANK() OVER (ORDER BY m.score_a DESC, p.pid ASC) AS rank_a,\n         RANK() OVER (ORDER BY m.score_b DESC, p.pid ASC) AS rank_b,\n         (SELECT a.arm FROM photo_ab_assignments a\n          JOIN photo_ab_experiments e\n            ON e.experiment_id = a.experiment_id\n          WHERE a.pid = p.pid AND e.status IN ('frozen','running')\n          ORDER BY e.created_at DESC LIMIT 1) AS ab_arm,\n         (SELECT a.experiment_id FROM photo_ab_assignments a\n          JOIN photo_ab_experiments e\n            ON e.experiment_id = a.experiment_id\n          WHERE a.pid = p.pid AND e.status IN ('frozen','running')\n          ORDER BY e.created_at DESC LIMIT 1) AS ab_experiment_id\n  FROM basalam_products p\n  JOIN basalam_product_main_photo m ON m.pid = p.pid\n  WHERE p.deleted_at IS NULL\n    AND COALESCE(p.stock, 0) > 5\n    AND NOT EXISTS (SELECT 1 FROM matches mt\n                    WHERE mt.basalam_pid = p.pid\n                      AND mt.deleted_at IS NULL)\n    AND NOT EXISTS (SELECT 1 FROM basalam_registration_park_tags pk\n                    WHERE pk.pid = p.pid AND pk.active = 1)\n    AND NOT EXISTS (SELECT 1 FROM duplicate_cases dc\n                    WHERE dc.basalam_pid = p.pid\n                      AND dc.status IN ('pending_decision','deletion_requested'))\n    AND NOT EXISTS (SELECT 1 FROM match_candidates mc\n                    JOIN dk_products dp ON dp.dkp = mc.dkp\n                    WHERE mc.basalam_pid = p.pid\n                      AND dp.not_in_panel = 0 AND dp.deleted_at IS NULL\n                      AND dp.panel_status NOT IN ('deleted','duplicate'))\n  ORDER BY m.score_b DESC, p.pid ASC;\n"


def _register_check_enums(db):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                      "AND name='enum_registry'").fetchone():
        return
    for domain, values in CHECK_ENUMS.items():
        for i, (value, label) in enumerate(values):
            db.execute(
                "INSERT OR IGNORE INTO enum_registry"
                "(domain,value,label_fa,description,sort_order,active) "
                "VALUES(?,?,?,?,?,1)",
                (domain, value, label,
                 "photo checks v1 (batch371 finding 2026-12-25)", i))
    cols = [
        ("basalam_photo_checks", "check_code", "photo_check_code"),
        ("basalam_photo_checks", "status", "photo_check_status"),
        ("basalam_photo_checks", "reason_code", "photo_check_reason"),
        ("basalam_photo_checks", "checker_version", "checker_version"),
        ("basalam_product_photo_checks", "check_code",
         "photo_check_code"),
        ("basalam_product_photo_checks", "status",
         "photo_check_status"),
        ("basalam_product_photo_checks", "reason_code",
         "photo_check_reason"),
        ("basalam_product_photo_checks", "checker_version",
         "checker_version"),
    ]
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' "
                  "AND name='enum_columns'").fetchone():
        for table, col, domain in cols:
            db.execute(
                "INSERT OR IGNORE INTO enum_columns VALUES"
                "(?,?,?,'converted',NULL,?)",
                (table, col, domain,
                 "clean codes; trigger-validated against "
                 "enum_registry"))
    for table, col, domain in cols:
        for when in ("insert", "update"):
            name = f"enum_chk_{table}_{col}_{when}"
            upd = f"UPDATE OF \"{col}\"" if when == "update" \
                else "INSERT"
            db.execute(f'DROP TRIGGER IF EXISTS "{name}"')
            db.execute(
                f'CREATE TRIGGER "{name}" BEFORE {upd} ON "{table}" '
                f'WHEN NEW."{col}" IS NOT NULL AND NOT EXISTS('
                f'SELECT 1 FROM enum_registry WHERE domain=\'{domain}\' '
                f'AND value=NEW."{col}" AND active=1) '
                f'BEGIN SELECT RAISE(ABORT,'
                f'\'enum violation: {table}.{col} domain {domain}\'); '
                f'END')


def run_photo_checks(db, now, workers=4, force=False):
    """Duplicate + count + album checks for every live photo/product.
    Count/fingerprint recomputed only for new/changed photos (file
    hash); duplicate and album verdicts recomputed every run from
    stored hashes/fingerprints, so a new photo can flag an old one
    in the same daily 03:00 run."""
    ensure_checks_schema(db)
    rows = db.execute(
        """SELECT ph.id, ph.pid, ph.file_path, ph.file_hash, p.title,
                  p.unit_type, p.unit_quantity, s.phash, s.score
           FROM basalam_photos ph
           JOIN basalam_products p ON p.pid = ph.pid
           LEFT JOIN basalam_photo_scores s ON s.photo_id = ph.id
           WHERE ph.deleted_at IS NULL AND p.deleted_at IS NULL
           ORDER BY ph.id""").fetchall()
    have = {r[0]: r[1] for r in db.execute(
        "SELECT photo_id, file_hash FROM basalam_photo_fingerprints")}
    checked = {r[0] for r in db.execute(
        "SELECT photo_id FROM basalam_photo_checks "
        "WHERE check_code='object_count' AND checker_version=?",
        (CHECKER_VERSION,))}
    jobs = [(r[0], r[1], r[2], r[4], r[5], r[6]) for r in rows
            if force or r[0] not in checked
            or have.get(r[0]) != r[3]]
    print(f"photo_checks photos={len(rows)} to_analyze={len(jobs)}",
          flush=True)
    if jobs:
        done_checks = 0
        with ProcessPoolExecutor(max_workers=workers) as pool:
            for photo_id, pid, res in pool.map(_check_job, jobs,
                                               chunksize=64):
                done_checks += 1
                if done_checks % 2000 == 0:
                    db.commit()
                    print(f"  checked {done_checks}/{len(jobs)}",
                          flush=True)
                fhash = next(r[3] for r in rows if r[0] == photo_id)
                cap = (CAP_FAIL if res["status"] == "fail" else
                       CAP_UNCERTAIN if res["status"] == "uncertain"
                       else None)
                db.execute(
                    """INSERT INTO basalam_photo_checks
                         (photo_id,pid,check_code,status,reason_code,
                          declared_qty,visible_count,count_confidence,
                          cap_score,detail_json,checker_version,
                          checked_at)
                       VALUES(?,?,'object_count',?,?,?,?,?,?,?,?,?)
                       ON CONFLICT(photo_id,check_code) DO UPDATE SET
                         pid=excluded.pid,status=excluded.status,
                         reason_code=excluded.reason_code,
                         declared_qty=excluded.declared_qty,
                         visible_count=excluded.visible_count,
                         count_confidence=excluded.count_confidence,
                         cap_score=excluded.cap_score,
                         detail_json=excluded.detail_json,
                         checker_version=excluded.checker_version,
                         checked_at=excluded.checked_at""",
                    (photo_id, pid, res["status"], res["reason_code"],
                     res.get("declared_qty"), res.get("visible_count"),
                     res.get("count_confidence"), cap,
                     json.dumps(res.get("detail", {}),
                                ensure_ascii=False),
                     CHECKER_VERSION, now))
                db.execute(
                    """INSERT INTO basalam_photo_fingerprints
                         (photo_id,file_hash,gray32,fg_rgb_json,
                          computed_at) VALUES(?,?,?,?,?)
                       ON CONFLICT(photo_id) DO UPDATE SET
                         file_hash=excluded.file_hash,
                         gray32=excluded.gray32,
                         fg_rgb_json=excluded.fg_rgb_json,
                         computed_at=excluded.computed_at""",
                    (photo_id, fhash, res.get("gray32"),
                     json.dumps(res.get("fg_rgb")), now))
        db.commit()
    # --- duplicate check (exact + verified near) across pids
    import numpy as np
    by_hash = {}
    for r in rows:
        if r[3]:
            by_hash.setdefault(r[3], []).append(r)
    exact_dup = {}
    for fhash, group in by_hash.items():
        pids = sorted({g[1] for g in group})
        if len(pids) > 1:
            for g in group:
                other = next(x for x in group if x[1] != g[1])
                exact_dup[g[0]] = other
    gray = {r[0]: np.frombuffer(r[1], dtype=np.uint8).astype(float)
            for r in db.execute(
                "SELECT photo_id, gray32 FROM "
                "basalam_photo_fingerprints WHERE gray32 IS NOT NULL")}
    phash = {r[0]: int(r[7], 16) for r in rows if r[7]}
    pid_of = {r[0]: r[1] for r in rows}
    buckets = {}
    for photo_id, hv in phash.items():
        for blk in range(4):
            val = (hv >> (48 - 16 * blk)) & 0xFFFF
            for key_val in [val] + [val ^ (1 << i) for i in range(16)]:
                buckets.setdefault((blk, key_val), []).append(photo_id)
    near_dup = {}
    seen_pairs = set()
    for ids in buckets.values():
        if len(ids) < 2 or len(ids) > 400:
            continue
        for i in range(len(ids)):
            for j in range(i + 1, len(ids)):
                x, y = ids[i], ids[j]
                if pid_of[x] == pid_of[y] or (x, y) in seen_pairs:
                    continue
                seen_pairs.add((x, y))
                ham = bin(phash[x] ^ phash[y]).count("1")
                if ham > 6 or x in exact_dup or y in exact_dup:
                    continue
                gx, gy = gray.get(x), gray.get(y)
                if gx is None or gy is None or gx.shape != gy.shape:
                    continue
                mad = float(np.abs(gx - gy).mean())
                if mad <= 6.0:
                    for a_id, b_id in ((x, y), (y, x)):
                        cur = near_dup.get(a_id)
                        if cur is None or ham < cur[1]:
                            near_dup[a_id] = (b_id, ham, round(mad, 2))
    dkp_of = {pid: dkp for dkp, pid in db.execute(
        "SELECT dkp, basalam_pid FROM matches "
        "WHERE deleted_at IS NULL")}
    for r in rows:
        photo_id, pid = r[0], r[1]
        if photo_id in exact_dup:
            other = exact_dup[photo_id]
            status, reason = "fail", "exact_duplicate_photo"
            dup_pid, dup_photo, ham = other[1], other[0], 0
            detail = {"shared_file_hash": r[3]}
        elif photo_id in near_dup:
            dup_photo, ham, mad = near_dup[photo_id]
            dup_pid = pid_of[dup_photo]
            status, reason = "fail", "near_duplicate_photo"
            detail = {"gray32_mad": mad}
        else:
            status, reason = "pass", "ok"
            dup_pid = dup_photo = ham = None
            detail = {}
        db.execute(
            """INSERT INTO basalam_photo_checks
                 (photo_id,pid,check_code,status,reason_code,
                  duplicate_pid,duplicate_photo_id,duplicate_dkp,
                  hamming,cap_score,detail_json,checker_version,
                  checked_at)
               VALUES(?,?,'duplicate_photo',?,?,?,?,?,?,?,?,?,?)
               ON CONFLICT(photo_id,check_code) DO UPDATE SET
                 pid=excluded.pid,status=excluded.status,
                 reason_code=excluded.reason_code,
                 duplicate_pid=excluded.duplicate_pid,
                 duplicate_photo_id=excluded.duplicate_photo_id,
                 duplicate_dkp=excluded.duplicate_dkp,
                 hamming=excluded.hamming,
                 cap_score=excluded.cap_score,
                 detail_json=excluded.detail_json,
                 checker_version=excluded.checker_version,
                 checked_at=excluded.checked_at""",
            (photo_id, pid, status, reason, dup_pid, dup_photo,
             dkp_of.get(dup_pid) if dup_pid else None, ham,
             CAP_FAIL if status == "fail" else None,
             json.dumps(detail, ensure_ascii=False),
             CHECKER_VERSION, now))
    db.commit()
    # --- album consistency per product (vs base-score main candidate)
    count_row = {(r[0]): r for r in db.execute(
        "SELECT photo_id,status,reason_code,visible_count,"
        "declared_qty FROM basalam_photo_checks "
        "WHERE check_code='object_count'")}
    dup_row = {r[0]: r for r in db.execute(
        "SELECT photo_id,status FROM basalam_photo_checks "
        "WHERE check_code='duplicate_photo'")}
    fg_rgb = {r[0]: json.loads(r[1] or "null") for r in db.execute(
        "SELECT photo_id, fg_rgb_json FROM "
        "basalam_photo_fingerprints")}
    by_pid = {}
    for r in rows:
        by_pid.setdefault(r[1], []).append(r)
    for pid, group in by_pid.items():
        main = max(group, key=lambda r: (r[8] or 0, -r[0]))
        status, reason, offending = "pass", "ok", None
        detail = {"album_photos": len(group)}
        for r in group:
            if dup_row.get(r[0], (None, "pass"))[1] == "fail":
                status, reason, offending = (
                    "fail", "album_duplicate_photo", r[0])
                break
        if status == "pass":
            main_count = count_row.get(main[0])
            for r in group:
                if r[0] == main[0]:
                    continue
                cr = count_row.get(r[0])
                if cr and cr[1] == "fail" and main_count and \
                        main_count[1] in ("pass", "not_applicable"):
                    status, reason, offending = (
                        "fail", "album_count_mismatch", r[0])
                    detail["album_visible_count"] = cr[3]
                    detail["declared_qty"] = cr[4]
                    break
        if status == "pass" and len(group) > 1:
            main_rgb = fg_rgb.get(main[0])
            if main_rgb:
                for r in group:
                    rgb = fg_rgb.get(r[0])
                    if rgb and (r[8] or 0) >= ACCEPTABLE_THRESHOLD:
                        dist = math.sqrt(sum(
                            (a - b) ** 2
                            for a, b in zip(main_rgb, rgb)))
                        if dist > 110:
                            status, reason, offending = (
                                "uncertain",
                                "album_identity_uncertain", r[0])
                            detail["fg_rgb_distance"] = round(dist, 1)
                            break
        cap = (CAP_FAIL if status == "fail" else
               CAP_UNCERTAIN if status == "uncertain" else None)
        db.execute(
            """INSERT INTO basalam_product_photo_checks
                 (pid,check_code,status,reason_code,main_photo_id,
                  offending_photo_id,cap_score,detail_json,
                  checker_version,checked_at)
               VALUES(?,'album_consistency',?,?,?,?,?,?,?,?)
               ON CONFLICT(pid,check_code) DO UPDATE SET
                 status=excluded.status,
                 reason_code=excluded.reason_code,
                 main_photo_id=excluded.main_photo_id,
                 offending_photo_id=excluded.offending_photo_id,
                 cap_score=excluded.cap_score,
                 detail_json=excluded.detail_json,
                 checker_version=excluded.checker_version,
                 checked_at=excluded.checked_at""",
            (pid, status, reason, main[0], offending, cap,
             json.dumps(detail, ensure_ascii=False),
             CHECKER_VERSION, now))
    db.commit()
    # A/B scores side by side: A = stored visual score (old
    # algorithm, untouched), B = A capped by duplicate/count/album
    # checks, with caps+reasons. Backfilled for every scored photo.
    db.execute(
        """UPDATE basalam_photo_scores SET
             score_a = score,
             score_a_version = scorer_version,
             score_a_computed_at = scored_at""")
    db.execute(
        """UPDATE basalam_photo_scores SET
             score_b = MIN(score,
               COALESCE((SELECT MIN(cap_score)
                         FROM basalam_photo_checks c
                         WHERE c.photo_id =
                               basalam_photo_scores.photo_id), 1.0),
               COALESCE((SELECT cap_score
                         FROM basalam_product_photo_checks ac
                         WHERE ac.pid = basalam_photo_scores.pid
                           AND ac.check_code='album_consistency'),
                        1.0)),
             score_b_version = ?,
             score_b_computed_at = ?,
             score_b_caps_json = COALESCE(
               (SELECT json_group_array(json_object(
                         'check', check_code, 'status', status,
                         'reason', reason_code, 'cap', cap_score))
                FROM basalam_photo_checks c
                WHERE c.photo_id = basalam_photo_scores.photo_id
                  AND c.cap_score IS NOT NULL), '[]'),
             score_b_reasons_json = COALESCE(
               (SELECT json_group_array(reason_code)
                FROM basalam_photo_checks c
                WHERE c.photo_id = basalam_photo_scores.photo_id
                  AND c.status IN ('fail','uncertain')), '[]')""",
        (SCORE_B_VERSION, now))
    # v3 blend (2026-12-28): score_b = 0.7*v3 + 0.3*v2 where v3
    # metrics exist; score_a untouched. See photo_score_v3.py for
    # evidence (CV AUC 0.624 vs B 0.556, top100/200 improved,
    # false-registrable @0.65 175 vs 265).
    try:
        from photo_score_v3 import final_score_b as _v3_final
    except ImportError:
        from digikala.photo_score_v3 import final_score_b as _v3_final
    _upd = []
    for _pid_photo, _sa, _sb, _cj in db.execute(
            "SELECT photo_id, score_a, score_b, components_json "
            "FROM basalam_photo_scores"):
        try:
            _payload = json.loads(_cj or "{}")
        except Exception:
            continue
        _metrics = _payload.pop("_metrics", {})
        _payload.pop("_weights", None)
        _final, _applied = _v3_final(_payload, _metrics, _sa, _sb)
        if _applied:
            _upd.append((round(_final, 4), _pid_photo))
    db.executemany(
        "UPDATE basalam_photo_scores SET score_b=? WHERE photo_id=?",
        _upd)
    db.commit()
    summary = {}
    for code, status, n in db.execute(
            "SELECT check_code,status,COUNT(*) FROM "
            "basalam_photo_checks GROUP BY 1,2"):
        summary[f"{code}:{status}"] = n
    for code, status, n in db.execute(
            "SELECT check_code,status,COUNT(*) FROM "
            "basalam_product_photo_checks GROUP BY 1,2"):
        summary[f"{code}:{status}"] = n
    return summary


def ensure_checks_schema(db):
    db.executescript(CHECKS_SCHEMA_SQL)
    _register_check_enums(db)
    # effective-score columns on the main-photo selection
    cols = {r[1] for r in db.execute(
        "PRAGMA table_info(basalam_product_main_photo)")}
    for col, typ in (("base_score", "REAL"),
                     ("check_cap", "REAL"),
                     ("check_status", "TEXT"),
                     ("score_a", "REAL"), ("score_b", "REAL"),
                     ("score_a_version", "TEXT"),
                     ("score_b_version", "TEXT")):
        if cols and col not in cols:
            db.execute(
                f"ALTER TABLE basalam_product_main_photo "
                f"ADD COLUMN {col} {typ}")
    # A and B side by side per photo; A is never overwritten by B.
    scols = {r[1] for r in db.execute(
        "PRAGMA table_info(basalam_photo_scores)")}
    for col, typ in (("score_a", "REAL"),
                     ("score_a_version", "TEXT"),
                     ("score_a_computed_at", "TEXT"),
                     ("score_b", "REAL"),
                     ("score_b_version", "TEXT"),
                     ("score_b_computed_at", "TEXT"),
                     ("score_b_caps_json", "TEXT"),
                     ("score_b_reasons_json", "TEXT")):
        if scols and col not in scols:
            db.execute(
                f"ALTER TABLE basalam_photo_scores "
                f"ADD COLUMN {col} {typ}")


def park_check_failures(db, now):
    """Park queue-eligible products whose effective score fell below
    threshold only because of a photo check (fail/uncertain), so the
    next piece does not restart from them. Existing parks untouched;
    auto-cleared when checks pass again (clear_stale_park_tags)."""
    rows = db.execute(
        """SELECT p.pid, m.base_score, m.score, m.check_status
           FROM basalam_products p
           JOIN basalam_product_main_photo m ON m.pid = p.pid
           WHERE p.deleted_at IS NULL AND COALESCE(p.stock,0) > 5
             AND m.base_score >= ? AND m.score < ?
             AND NOT EXISTS (SELECT 1 FROM matches mt
                             WHERE mt.basalam_pid = p.pid
                               AND mt.deleted_at IS NULL)
             AND NOT EXISTS (SELECT 1 FROM
                             basalam_registration_park_tags pk
                             WHERE pk.pid = p.pid AND pk.active = 1)""",
        (ACCEPTABLE_THRESHOLD, ACCEPTABLE_THRESHOLD)).fetchall()
    parked = []
    for pid, base_score, eff, check_status in rows:
        fails = db.execute(
            """SELECT check_code, reason_code, declared_qty,
                      visible_count, duplicate_pid, duplicate_dkp
               FROM basalam_photo_checks
               WHERE pid=? AND status IN ('fail','uncertain')
               ORDER BY CASE status WHEN 'fail' THEN 0 ELSE 1 END""",
            (pid,)).fetchall()
        album = db.execute(
            "SELECT status, reason_code FROM "
            "basalam_product_photo_checks WHERE pid=? AND "
            "check_code='album_consistency'", (pid,)).fetchone()
        if fails and fails[0][0] == "duplicate_photo":
            cat, code = "duplicate", "duplicate_photo_cross_dkp"
            detail = (f"عکس با کالای دیگر تکراری است "
                      f"(pid={fails[0][4]}"
                      + (f"، {fails[0][5]}" if fails[0][5] else "")
                      + ")؛ ثبت تا تعیین عکس یکتا پارک است.")
            needed = "عکس یکتای همین کالا یا تعیین تکلیف تکراری"
        elif fails and fails[0][0] == "object_count" and \
                fails[0][1] == "count_mismatch":
            cat, code = "sale_unit_pack", "count_photo_mismatch"
            detail = (f"تعداد در عکس ({fails[0][3]:g}) با تعداد فروش "
                      f"({fails[0][2]:g}) مغایر است؛ امتیاز ظاهری "
                      f"{base_score:.3f} با سقف چک {eff:.3f} شد.")
            needed = "عکس با تعداد دقیق واحد فروش"
        elif album and album[0] == "fail":
            cat, code = "needs_new_photo", album[1]
            detail = ("آلبوم با عکس اصلی/تعداد فروش هماهنگ نیست؛ "
                      "ثبت تا اصلاح آلبوم پارک است.")
            needed = "آلبوم هماهنگ با عکس اصلی و تعداد فروش"
        else:
            cat, code = "needs_new_photo", "count_uncertain_review"
            detail = ("تعداد اشیا/هماهنگی آلبوم با اطمینان تأیید نشد؛"
                      " بازبینی بصری پیش از ثبت لازم است.")
            needed = "بازبینی بصری تعداد و آلبوم"
        parked.append({"pid": pid, "reason_category": cat,
                       "reason_code": code, "detail_fa": detail,
                       "needed_fa": needed})
    if parked:
        # register new park reason codes in the enum registry
        for row in parked:
            db.execute(
                "INSERT OR IGNORE INTO enum_registry"
                "(domain,value,label_fa,description,sort_order,active)"
                " VALUES('park_reason_code',?,?,?,900,1)",
                (row["reason_code"], row["reason_code"],
                 "photo checks v1 2026-12-25"))
        park_products(db, parked, now, CHECKER_VERSION)
    return {"check_parked": len(parked)}


def stats(db: sqlite3.Connection) -> dict:
    q = lambda sql: db.execute(sql).fetchone()[0]
    bands = {}
    for lo in range(0, 100, 10):
        bands[f"{lo}-{lo+10}"] = q(
            f"SELECT COUNT(*) FROM basalam_photo_scores s "
            f"JOIN basalam_photos ph ON ph.id=s.photo_id "
            f"WHERE ph.deleted_at IS NULL AND "
            f"((s.score_percent>={lo} AND s.score_percent<{lo+10})"
            + (" OR s.score_percent=100" if lo == 90 else "") + ")")
    return {
        "scorer_version": SCORER_VERSION,
        "threshold": ACCEPTABLE_THRESHOLD,
        "products": q("SELECT COUNT(*) FROM basalam_products "
                      "WHERE deleted_at IS NULL"),
        "photos": q("SELECT COUNT(*) FROM basalam_photos "
                    "WHERE deleted_at IS NULL"),
        "scored": q("SELECT COUNT(*) FROM basalam_photo_scores s "
                    "JOIN basalam_photos ph ON ph.id=s.photo_id "
                    "WHERE ph.deleted_at IS NULL"),
        "acceptable_photos": q(
            "SELECT COUNT(*) FROM basalam_photo_scores s "
            "JOIN basalam_photos ph ON ph.id=s.photo_id "
            "WHERE ph.deleted_at IS NULL AND s.acceptable=1"),
        "selected_mains": q("SELECT COUNT(*) FROM basalam_product_main_photo"),
        "products_with_acceptable": q(
            "SELECT COUNT(*) FROM basalam_product_main_photo "
            "WHERE acceptable=1"),
        "problematic_low_score": q(
            "SELECT COUNT(*) FROM basalam_product_main_photo "
            "WHERE acceptable=0"),
        "problematic_no_photo": q(
            "SELECT COUNT(*) FROM basalam_products p WHERE p.deleted_at IS NULL "
            "AND NOT EXISTS (SELECT 1 FROM basalam_photos ph "
            "WHERE ph.pid=p.pid AND ph.deleted_at IS NULL)"),
        "unreadable": q(
            "SELECT COUNT(*) FROM basalam_photo_scores s "
            "JOIN basalam_photos ph ON ph.id=s.photo_id "
            "WHERE ph.deleted_at IS NULL "
            "AND s.reasons_json LIKE '%unreadable_file%'"),
        "score_bands_percent": bands,
        "avg_score": q(
            "SELECT ROUND(AVG(s.score),4) FROM basalam_photo_scores s "
            "JOIN basalam_photos ph ON ph.id=s.photo_id "
            "WHERE ph.deleted_at IS NULL"),
        "avg_best_score": q(
            "SELECT ROUND(AVG(score),4) FROM basalam_product_main_photo"),
        "tagged_unregistrable": q(
            "SELECT COUNT(*) FROM basalam_product_photo_tags "
            "WHERE active=1 AND tag='digikala_photo_unregistrable'"),
        "borderline_review": q(
            "SELECT COUNT(*) FROM basalam_product_photo_tags "
            "WHERE active=1 AND tag='photo_borderline_review'"),
        "registration_queue": q(
            "SELECT COUNT(*) FROM v_digikala_registration_queue"),
        "parked_active": q(
            "SELECT COUNT(*) FROM basalam_registration_park_tags "
            "WHERE active=1"),
        "parked_by_category": {
            cat: n for cat, n in db.execute(
                "SELECT reason_category, COUNT(*) "
                "FROM basalam_registration_park_tags WHERE active=1 "
                "GROUP BY reason_category")},
        "checker_version": CHECKER_VERSION,
        "photo_checks": {
            f"{c}:{st}": n for c, st, n in db.execute(
                "SELECT check_code,status,COUNT(*) FROM "
                "basalam_photo_checks GROUP BY 1,2")},
        "product_photo_checks": {
            f"{c}:{st}": n for c, st, n in db.execute(
                "SELECT check_code,status,COUNT(*) FROM "
                "basalam_product_photo_checks GROUP BY 1,2")},
        "photos_with_score_a": q(
            "SELECT COUNT(score_a) FROM basalam_photo_scores"),
        "photos_with_score_b": q(
            "SELECT COUNT(score_b) FROM basalam_photo_scores"),
        "photos_with_both_scores": q(
            "SELECT COUNT(*) FROM basalam_photo_scores "
            "WHERE score_a IS NOT NULL AND score_b IS NOT NULL"),
        "mains_capped_by_checks": q(
            "SELECT COUNT(*) FROM basalam_product_main_photo "
            "WHERE check_cap IS NOT NULL"),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--all", action="store_true",
                    help="rescore every photo (default: new/changed only)")
    ap.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    ap.add_argument("--stats", action="store_true")
    ap.add_argument("--park-json",
                    help="JSON list of park rows {pid, reason_category,"
                         " reason_code, detail_fa, needed_fa}; parks "
                         "them (source=--park-source) and exits")
    ap.add_argument("--park-source", default="manual")
    args = ap.parse_args()

    db = sqlite3.connect(args.db)
    db.execute("PRAGMA foreign_keys=ON")
    ensure_schema(db)
    if args.park_json:
        rows = json.loads(Path(args.park_json).read_text(
            encoding="utf-8"))
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        result = park_products(db, rows, now, args.park_source)
        db.commit()
        print(json.dumps(result, ensure_ascii=False))
        print(json.dumps(stats(db), ensure_ascii=False, indent=1))
        return 0
    if args.stats:
        print(json.dumps(stats(db), ensure_ascii=False, indent=1))
        return 0

    rows = db.execute(
        """SELECT ph.id, ph.pid, ph.file_path, p.title, ph.file_hash,
                  s.file_hash, s.scorer_version
           FROM basalam_photos ph
           JOIN basalam_products p ON p.pid = ph.pid
           LEFT JOIN basalam_photo_scores s ON s.photo_id = ph.id
           WHERE ph.deleted_at IS NULL
           ORDER BY ph.id""").fetchall()
    jobs, hashes = [], {}
    for photo_id, pid, path, title, fhash, scored_hash, version in rows:
        hashes[photo_id] = fhash
        if (args.all or scored_hash is None or version != SCORER_VERSION
                or (fhash and scored_hash != fhash)):
            jobs.append((photo_id, pid, path, title))
    print(f"photos={len(rows)} to_score={len(jobs)} workers={args.workers}",
          flush=True)
    mains_before = dict(db.execute(
        "SELECT pid, photo_id FROM basalam_product_main_photo"))
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    done = 0
    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        for photo_id, pid, res in pool.map(_job, jobs, chunksize=64):
            payload = dict(res["components"])
            payload["_metrics"] = res["metrics"]
            payload["_weights"] = WEIGHTS
            db.execute(
                """INSERT INTO basalam_photo_scores
                     (photo_id, pid, scorer_version, score, score_percent,
                      acceptable, threshold, components_json, reasons_json,
                      file_hash, width, height, confidence, phash,
                     scored_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(photo_id) DO UPDATE SET
                     pid=excluded.pid, scorer_version=excluded.scorer_version,
                     score=excluded.score,
                     score_percent=excluded.score_percent,
                     acceptable=excluded.acceptable,
                     threshold=excluded.threshold,
                     components_json=excluded.components_json,
                     reasons_json=excluded.reasons_json,
                     file_hash=excluded.file_hash, width=excluded.width,
                     height=excluded.height,
                     confidence=excluded.confidence, phash=excluded.phash,
                     scored_at=excluded.scored_at""",
                (photo_id, pid, SCORER_VERSION, res["score"],
                 round(res["score"] * 100, 2),
                 1 if res["score"] >= ACCEPTABLE_THRESHOLD else 0,
                 ACCEPTABLE_THRESHOLD,
                 json.dumps(payload, ensure_ascii=False),
                 json.dumps(res["reasons"], ensure_ascii=False),
                 hashes.get(photo_id), res["width"], res["height"],
                 res.get("confidence"), res.get("phash"), now))
            done += 1
            if done % 2000 == 0:
                db.commit()
                print(f"  scored {done}/{len(jobs)}", flush=True)
    # drop scores for photos that no longer exist, then reselect mains
    db.execute("DELETE FROM basalam_photo_scores WHERE photo_id NOT IN "
               "(SELECT id FROM basalam_photos)")
    check_summary = run_photo_checks(db, now, workers=args.workers,
                                     force=args.all)
    print(f"photo_checks {check_summary}", flush=True)
    selected = reselect_mains(db, now)
    sync_config(db, now)
    tag_delta = recompute_tags(db, now)
    tag_delta.update(park_check_failures(db, now))
    # Daily Basalam update path: a parked product whose photo set or
    # title/unit changed since parking re-enters the queue (soft).
    park_delta = clear_stale_park_tags(db, now)
    tag_delta.update(park_delta)
    db.commit()
    mains_after = dict(db.execute(
        "SELECT pid, photo_id FROM basalam_product_main_photo"))
    mains_changed = sum(1 for pid, ph in mains_after.items()
                        if mains_before.get(pid) != ph)
    print(f"selected_mains={selected} mains_changed={mains_changed} "
          f"new_photos_scored={len(jobs)} {tag_delta}")
    print(json.dumps(stats(db), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
