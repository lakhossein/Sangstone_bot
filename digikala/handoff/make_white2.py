#!/usr/bin/env python3
"""v2: rembg + نگه‌داشتن فقط جزیره‌های بزرگ ماسک (حذف متن/لکه/تکه‌های جدا) → سفید خالص → مربعی ۲۰۰۰.
Usage: make_white2.py <batch_file.md> <out_dir> <photo_index: 01|02|03> [dkp1,dkp2,...]
"""
import sys, os, glob, re
import numpy as np
from PIL import Image
from scipy import ndimage
from rembg import remove, new_session

BATCH, OUT, IDX = sys.argv[1], sys.argv[2], sys.argv[3]
ONLY = set(sys.argv[4].split(',')) if len(sys.argv) > 4 and sys.argv[4] else None
os.makedirs(OUT, exist_ok=True)
ARCH = os.path.expanduser('~/workspace/basalam_javaheri_masih/images_original_root/javaheri_masih_images_original')
session = new_session('u2net')

items = []
for line in open(BATCH, encoding='utf-8'):
    m = re.match(r'\d+\. (DKP-\d+) \| pid=(\S+) \|', line)
    if m and m.group(2) != 'نامشخص' and (ONLY is None or m.group(1) in ONLY):
        items.append((m.group(1), m.group(2)))

def photo(pid, idx):
    for d in glob.glob(os.path.join(ARCH, pid + '_*')):
        p = os.path.join(d, idx + '.jpg')
        if os.path.exists(p):
            return p
    return None

def clean_mask(alpha):
    fg = alpha > 40
    lab, n = ndimage.label(fg)
    if n > 1:
        sizes = ndimage.sum(fg, lab, range(1, n + 1))
        keep = set((np.where(sizes >= 0.12 * sizes.max())[0] + 1).tolist())
        alpha = np.where(np.isin(lab, list(keep)), alpha, 0).astype(np.uint8)
        fg = alpha > 40
    # سخت‌کردن لبه: فرسایش ۱px + آستانه تند — حذف هاله/لکه خاکستری دور کالا (دستور کاربر ۲۰۲۶-۱۱-۱۱: استانداردسازی پنل ممنوع، اصلاح فقط محلی)
    fg = ndimage.binary_erosion(fg, iterations=1)
    hard = np.clip((alpha.astype(np.int32) - 70) * 3, 0, 255)
    return np.where(fg, np.maximum(hard, 200), 0).astype(np.uint8)

ok, fail = [], []
for dkp, pid in items:
    src = photo(pid, IDX)
    if not src:
        fail.append((dkp, 'no-photo-' + IDX)); continue
    try:
        im = Image.open(src).convert('RGB')
        cut = remove(im, session=session)
        r, g, b, a = cut.split()
        a2 = Image.fromarray(clean_mask(np.array(a)))
        cut = Image.merge('RGBA', (r, g, b, a2))
        bbox = a2.getbbox()
        if not bbox:
            fail.append((dkp, 'empty-mask')); continue
        cut = cut.crop(bbox)
        SIDE = 2000
        fit = int(SIDE * 0.92)
        scale = fit / max(cut.size)
        cut = cut.resize((max(1, int(cut.size[0] * scale)), max(1, int(cut.size[1] * scale))), Image.LANCZOS)
        canvas = Image.new('RGB', (SIDE, SIDE), (255, 255, 255))
        canvas.paste(cut, ((SIDE - cut.size[0]) // 2, (SIDE - cut.size[1]) // 2), cut)
        canvas.save(os.path.join(OUT, f'{dkp}_main.jpg'), quality=92)
        ok.append(dkp)
    except Exception as e:
        fail.append((dkp, str(e)[:80]))

print('OK:', len(ok), ok)
print('FAIL:', len(fail), fail)
