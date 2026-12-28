#!/usr/bin/env python3
"""Synthetic tests for photo_pipeline_qc (reconstruction-output QC).

Run: python3 digikala/test_photo_pipeline_qc.py
Images are generated with PIL in a temp dir: clean product on pure
white (pass), dirty background specks, gray halo ring, cropped at the
frame edge, strong shadow band, too-small occupancy -- plus the
submission gate (fail blocks, review flags visual check) and the CLI
exit codes (0 pass / 2 review / 3 fail).
"""
import json
import math
import random
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import photo_pipeline_qc as qc

from PIL import Image, ImageDraw, ImageFilter

SIZE = 1000
TEAL = (18, 108, 122)


def draw_product(draw, cx=500, cy=500, rx=410, ry=310):
    """Textured saturated 'stone' ellipse; default bbox occupancy
    820/1000 = 0.82, centred -- the reconstruction target."""
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                 fill=TEAL, outline=(10, 62, 74), width=5)
    for i in range(-3, 4):                      # facet lines
        x = cx + i * rx // 4
        draw.line([x, cy - ry + 30, x + 60, cy + ry - 30],
                  fill=(46, 150, 158), width=7)
        y = cy + i * ry // 4
        draw.line([cx - rx + 40, y, cx + rx - 40, y + 36],
                  fill=(12, 84, 98), width=6)
    for gx in range(cx - rx + 60, cx + rx - 40, 74):   # speckle texture
        for gy in range(cy - ry + 50, cy + ry - 40, 68):
            if ((gx - cx) / rx) ** 2 + ((gy - cy) / ry) ** 2 < 0.72:
                draw.ellipse([gx, gy, gx + 17, gy + 17],
                             fill=(96, 186, 190))
    # redraw crisp outline over texture spill
    draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry],
                 outline=(10, 62, 74), width=5)


def clean():
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    draw_product(ImageDraw.Draw(im))
    return im


def save(tmp, name, im):
    path = Path(tmp) / name
    im.save(path)
    return str(path)


def test_clean_passes(tmp):
    path = save(tmp, "clean.png", clean())
    res = qc.qc_output_photo(path)
    assert res["verdict"] == "pass", res
    assert res["score"] >= 0.82, res["score"]
    assert res["reasons"] == [], res["reasons"]
    assert set(res["subscores"]) == set(qc.WEIGHTS)
    assert all(0 <= s <= 1 for s in res["subscores"].values())
    assert abs(res["metrics"]["bbox_occupancy"] - 0.82) < 0.02, res["metrics"]
    allowed, gate_qc = qc.gate_submission_photo(path)
    assert allowed and not gate_qc["needs_visual_check"], gate_qc
    print("OK clean pass", res["score"], res["subscores"])


def test_dirty_background(tmp):
    im = clean()
    d = ImageDraw.Draw(im)
    rnd = random.Random(42)
    for _ in range(60):                     # specks in top/bottom margins
        x = rnd.randint(15, SIZE - 25)
        y = rnd.choice([rnd.randint(12, 150), rnd.randint(850, 975)])
        r = rnd.randint(3, 8)
        d.ellipse([x - r, y - r, x + r, y + r], fill=(70, 58, 44))
    res = qc.qc_output_photo(save(tmp, "dirty.png", im))
    assert "background_dirty_specks" in res["reasons"], res
    assert res["verdict"] in ("review", "fail"), res["verdict"]
    assert res["checks"]["background"]["status"] in ("review", "fail")
    assert res["metrics"]["speck_count_outside_bbox"] >= 25, res["metrics"]
    print("OK dirty background", res["verdict"], res["score"],
          res["metrics"]["speck_count_outside_bbox"], "specks")


def test_halo_ring(tmp):
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse([500 - 424, 500 - 324, 500 + 424, 500 + 324],
              fill=(185, 185, 185))          # gray fringe around product
    draw_product(d)
    res = qc.qc_output_photo(save(tmp, "halo.png", im))
    assert "halo_fringe" in res["reasons"], res
    assert res["verdict"] in ("review", "fail"), res["verdict"]
    assert res["metrics"]["halo_effective_gray_frac"] > 0.5, res["metrics"]
    print("OK halo ring", res["verdict"], res["score"],
          res["metrics"]["halo_effective_gray_frac"])


def test_cropped_at_edge(tmp):
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    draw_product(ImageDraw.Draw(im), cx=290)   # spills past left edge
    path = save(tmp, "cropped.png", im)
    res = qc.qc_output_photo(path)
    assert res["verdict"] == "fail", res
    assert "cropped_touching_edge" in res["reasons"], res["reasons"]
    allowed, _ = qc.gate_submission_photo(path)
    assert not allowed
    print("OK cropped fail + gate blocks", res["score"])


def test_shadow_band(tmp):
    shadow = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    d = ImageDraw.Draw(shadow)
    d.ellipse([500 - 470 + 55, 500 - 370 + 48,
               500 + 470 + 55, 500 + 370 + 48], fill=(196, 196, 196))
    im = shadow.filter(ImageFilter.GaussianBlur(16))
    draw_product(ImageDraw.Draw(im))
    res = qc.qc_output_photo(save(tmp, "shadow.png", im))
    assert "shadow_residue" in res["reasons"], res
    assert res["verdict"] in ("review", "fail"), res["verdict"]
    assert res["metrics"]["shadow_band_gray_frac"] > 0.16, res["metrics"]
    print("OK shadow band", res["verdict"], res["score"],
          res["metrics"]["shadow_band_gray_frac"],
          "asym", res["metrics"]["shadow_quadrant_asymmetry"])


def test_too_small_occupancy(tmp):
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    draw_product(ImageDraw.Draw(im), rx=225, ry=175)   # occupancy 0.45
    res = qc.qc_output_photo(save(tmp, "small.png", im))
    assert "occupancy_too_small" in res["reasons"], res
    assert res["verdict"] == "fail", res["verdict"]
    assert abs(res["metrics"]["bbox_occupancy"] - 0.45) < 0.02
    print("OK too-small occupancy", res["verdict"], res["score"])


def test_review_gate_and_cli(tmp):
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    draw_product(ImageDraw.Draw(im), rx=350, ry=270)   # occupancy 0.70
    review_path = save(tmp, "review.png", im)
    res = qc.qc_output_photo(review_path)
    assert res["verdict"] == "review", res
    allowed, gate_qc = qc.gate_submission_photo(review_path)
    assert allowed and gate_qc["needs_visual_check"], gate_qc
    assert gate_qc["gate"] == "visual_check"

    clean_path = save(tmp, "clean2.png", clean())
    cropped = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    draw_product(ImageDraw.Draw(cropped), cx=290)
    fail_path = save(tmp, "fail.png", cropped)
    script = str(Path(__file__).parent / "photo_pipeline_qc.py")
    for paths, code in [([clean_path], 0), ([clean_path, review_path], 2),
                        ([review_path, fail_path], 3)]:
        proc = subprocess.run([sys.executable, script, *paths],
                              capture_output=True, text=True)
        assert proc.returncode == code, (paths, proc.returncode, proc.stdout)
        lines = [json.loads(x) for x in proc.stdout.strip().splitlines()]
        assert len(lines) == len(paths)
        assert all("verdict" in x and "reasons" in x for x in lines)
    bad = qc.qc_output_photo(str(Path(tmp) / "missing.png"))
    assert bad["verdict"] == "fail" and bad["reasons"] == ["unreadable_file"]
    print("OK review gate + CLI exit codes 0/2/3 + unreadable")


def test_calibration_cases(tmp):
    # JPEG-compressed clean output still passes.
    jpg = save(tmp, "clean.jpg", clean())
    assert qc.qc_output_photo(jpg)["verdict"] == "pass"
    # Silver/pale product: halo evidence is ambiguous -> review for
    # the visual sheet, never a hard fail from halo/shadow alone.
    im = Image.new("RGB", (SIZE, SIZE), (255, 255, 255))
    d = ImageDraw.Draw(im)
    d.ellipse([90, 190, 910, 810], fill=(196, 198, 202),
              outline=(120, 122, 128), width=6)
    for i in range(-3, 4):
        d.line([500 + i * 100, 230, 560 + i * 100, 770],
               fill=(150, 152, 158), width=8)
    res = qc.qc_output_photo(save(tmp, "silver.png", im))
    assert res["verdict"] == "review", res
    assert "mask_low_confidence" in res["reasons"], res["reasons"]
    # Over-upscaled (blurry) output is flagged for quality.
    blurred = clean().resize((220, 220)).resize((SIZE, SIZE),
                                                Image.LANCZOS)
    res = qc.qc_output_photo(save(tmp, "blur.png", blurred))
    assert "blurry_or_upscaled" in res["reasons"], res
    assert res["verdict"] in ("review", "fail")
    # Uniformly off-white background is not pure white.
    im = Image.new("RGB", (SIZE, SIZE), (238, 236, 230))
    draw_product(ImageDraw.Draw(im))
    res = qc.qc_output_photo(save(tmp, "offwhite.png", im))
    assert "background_not_pure_white" in res["reasons"], res
    assert res["verdict"] in ("review", "fail")
    print("OK calibration: jpeg pass, silver review, blur, off-white")


def test_no_scipy_fallback():
    import numpy as np
    mask = np.zeros((20, 30), dtype=bool)
    mask[2:8, 3:9] = True
    mask[15, 25] = True
    saved = sys.modules.get("scipy")
    sys.modules["scipy"] = None          # force ImportError in _components
    try:
        _lab, comps = qc._components(mask)
    finally:
        if saved is None:
            del sys.modules["scipy"]
        else:
            sys.modules["scipy"] = saved
    assert [c[0] for c in comps] == [36.0, 1.0], comps
    print("OK no-scipy component fallback")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test_clean_passes(tmp)
        test_dirty_background(tmp)
        test_halo_ring(tmp)
        test_cropped_at_edge(tmp)
        test_shadow_band(tmp)
        test_too_small_occupancy(tmp)
        test_review_gate_and_cli(tmp)
        test_calibration_cases(tmp)
    test_no_scipy_fallback()
    print("ALL OK photo_pipeline_qc")
