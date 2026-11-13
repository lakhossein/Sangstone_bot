#!/usr/bin/env python3
"""عکس اصلی سفید برای دیجی‌کالا: حذف پس‌زمینه (rembg) → سفید خالص → مربعی، ضلع ≤۲۰۰۰.
Usage: make_white.py <batch_file.md> <out_dir>
batch_file lines: 'N. DKP-xxx | pid=yyy | title | url'
"""
import sys, os, glob, re
from PIL import Image
from rembg import remove, new_session

BATCH, OUT = sys.argv[1], sys.argv[2]
os.makedirs(OUT, exist_ok=True)
ARCH = os.path.expanduser('~/workspace/basalam_javaheri_masih/images_original_root/javaheri_masih_images_original')
session = new_session('u2net')

items = []
for line in open(BATCH, encoding='utf-8'):
    m = re.match(r'\d+\. (DKP-\d+) \| pid=(\S+) \|', line)
    if m and m.group(2) != 'نامشخص':
        items.append((m.group(1), m.group(2)))

def main_photo(pid):
    for d in glob.glob(os.path.join(ARCH, pid + '_*')):
        p = os.path.join(d, '01.jpg')
        if os.path.exists(p):
            return p
    return None

ok, fail = [], []
for dkp, pid in items:
    src = main_photo(pid)
    if not src:
        fail.append((dkp, 'no-archive')); continue
    try:
        im = Image.open(src).convert('RGB')
        cut = remove(im, session=session)  # RGBA
        # crop to alpha bbox with small margin
        bbox = cut.split()[3].getbbox()
        if not bbox:
            fail.append((dkp, 'empty-mask')); continue
        cut = cut.crop(bbox)
        SIDE = 2000
        fit = int(SIDE * 0.92)
        scale = fit / max(cut.size)
        cut = cut.resize((max(1, int(cut.size[0] * scale)), max(1, int(cut.size[1] * scale))), Image.LANCZOS)
        canvas = Image.new('RGB', (SIDE, SIDE), (255, 255, 255))
        canvas.paste(cut, ((SIDE - cut.size[0]) // 2, (SIDE - cut.size[1]) // 2), cut)
        out = os.path.join(OUT, f'{dkp}_main.jpg')
        canvas.save(out, quality=92)
        ok.append((dkp, canvas.size))
    except Exception as e:
        fail.append((dkp, str(e)[:80]))

print('OK:', len(ok))
for d, s in ok: print(' ', d, s)
print('FAIL:', len(fail))
for d, r in fail: print(' ', d, r)
