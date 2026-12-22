#!/usr/bin/env python3
"""rembg mask-quality check for borderline + top-queue photos.

Measured 2026-12-22: u2netp ~1.0s/photo at 512px in the photo venv
(~/workspace/digikala-batches-handoff/.venv-photo) — all 16,753
photos would take ~4.7h single-worker, so this runs only on the
borderline band (±0.05 of threshold) and top registration-queue
candidates. Writes basalam_photo_mask_checks (mask fraction,
fragmentation = share of mask outside the largest component,
mask_quality = 1 - fragmentation, penalised for tiny/huge masks).

Run with the photo venv python:
  ~/workspace/digikala-batches-handoff/.venv-photo/bin/python \
      digikala/photo_mask_check.py [--limit 300]
"""
from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--db", default=str(
        Path.home() / "workspace/sangstonebot/data/canonical.db"))
    ap.add_argument("--limit", type=int, default=300)
    args = ap.parse_args()
    from PIL import Image
    import numpy as np
    from rembg import new_session, remove
    from scipy import ndimage

    db = sqlite3.connect(args.db)
    db.executescript(
        """CREATE TABLE IF NOT EXISTS basalam_photo_mask_checks(
             photo_id INTEGER PRIMARY KEY REFERENCES basalam_photos(id),
             model TEXT NOT NULL, mask_frac REAL, fragmentation REAL,
             mask_quality REAL, checked_at TEXT NOT NULL);""")
    rows = db.execute(
        """SELECT DISTINCT photo_id, file_path FROM (
             SELECT m.photo_id, ph.file_path, 0 AS prio
             FROM basalam_product_photo_tags t
             JOIN basalam_product_main_photo m ON m.pid = t.pid
             JOIN basalam_photos ph ON ph.id = m.photo_id
             WHERE t.tag='photo_borderline_review' AND t.active=1
             UNION ALL
             SELECT q.main_photo_id, ph.file_path, 1
             FROM (SELECT * FROM v_digikala_registration_queue
                   LIMIT 100) q
             JOIN basalam_photos ph ON ph.id = q.main_photo_id)
           ORDER BY prio LIMIT ?""", (args.limit,)).fetchall()
    sess = new_session("u2netp")
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    done = 0
    for photo_id, path in rows:
        try:
            im = Image.open(path).convert("RGB")
            im.thumbnail((512, 512))
            cut = remove(im, session=sess)
            alpha = np.asarray(cut)[:, :, 3] > 128
            frac = float(alpha.mean())
            lab, n = ndimage.label(alpha)
            if n and alpha.any():
                sizes = ndimage.sum(alpha, lab, range(1, n + 1))
                frag = 1 - float(sizes.max() / alpha.sum())
            else:
                frag = 1.0
            quality = max(0.0, min(1.0, (1 - frag)
                                   - (0.4 if frac < 0.02 or frac > 0.92
                                      else 0)))
            db.execute(
                "INSERT OR REPLACE INTO basalam_photo_mask_checks "
                "VALUES (?,?,?,?,?,?)",
                (photo_id, "u2netp", round(frac, 4), round(frag, 4),
                 round(quality, 4), now))
            done += 1
        except Exception as exc:
            print(f"photo {photo_id}: {exc}", file=sys.stderr)
    db.commit()
    print(f"mask_checked={done} of {len(rows)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
