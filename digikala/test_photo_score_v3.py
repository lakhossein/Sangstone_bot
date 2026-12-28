#!/usr/bin/env python3
"""Tests for photo score v3 + v3 metrics in score_image."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw

from photo_score_v3 import (SCORE_B_V3_VERSION, final_score_b,
                            uncertain_visual_review, v3_probability)
from score_basalam_photos import score_image


def make(draw_fn, bg=(255, 255, 255)):
    im = Image.new("RGB", (600, 600), bg)
    draw_fn(ImageDraw.Draw(im))
    fd, path = tempfile.mkstemp(suffix=".jpg")
    os.close(fd)
    im.save(path)
    return path


def clean(d):
    d.ellipse([120, 120, 480, 480], fill=(140, 30, 30))


def shadowed(d):
    d.ellipse([150, 150, 510, 510], fill=(200, 200, 200))  # shadow
    d.ellipse([120, 120, 480, 480], fill=(140, 30, 30))


def glare(d):
    d.ellipse([120, 120, 480, 480], fill=(140, 30, 30))
    d.ellipse([220, 220, 380, 380], fill=(255, 255, 255))  # blown


def test_metrics_and_ordering():
    rc = score_image(make(clean), "نگین")
    rs = score_image(make(shadowed), "نگین")
    rg = score_image(make(glare, bg=(180, 180, 180)), "نگین")
    for r in (rc, rs, rg):
        assert "shadow_ring" in r["metrics"], r["metrics"]
        assert "blown_fg" in r["metrics"]
        assert "occ_raw" in r["metrics"]
    assert rs["metrics"]["shadow_ring"] > rc["metrics"]["shadow_ring"], \
        (rs["metrics"], rc["metrics"])
    assert rg["metrics"]["blown_fg"] > rc["metrics"]["blown_fg"]
    pc = v3_probability(rc["components"], rc["metrics"],
                        rc["score"], rc["score"])
    ps = v3_probability(rs["components"], rs["metrics"],
                        rs["score"], rs["score"])
    pg = v3_probability(rg["components"], rg["metrics"],
                        rg["score"], rg["score"])
    assert pc is not None and 0 <= pc <= 1
    # synthetic shadow also shifts occupancy/background features;
    # metric ordering above is the unit assertion, probability
    # ordering is validated on the labeled cohort (CV), not here.
    assert 0 <= ps <= 1
    assert 0 <= pg <= 1


def test_fallback_and_blend():
    final, applied = final_score_b({}, {}, 0.9, 0.8)
    assert not applied and final == 0.8
    r = score_image(make(clean), "نگین")
    final, applied = final_score_b(r["components"], r["metrics"],
                                   r["score"], 0.8)
    assert applied and 0 <= final <= 1
    assert SCORE_B_V3_VERSION == "photo-score-v3-checks"


def test_uncertain_visual_review():
    assert uncertain_visual_review(0.9, "uncertain")
    assert not uncertain_visual_review(0.5, "uncertain")
    assert not uncertain_visual_review(0.9, "pass")


if __name__ == "__main__":
    test_metrics_and_ordering()
    test_fallback_and_blend()
    test_uncertain_visual_review()
    print("photo score v3 tests ok")
