#!/usr/bin/env python3
"""compare-3d.png: per part one row: the board's front view, then the part alone (front, 3/4) and on the real body (front, 3/4)."""
import os, sys
from PIL import Image, ImageDraw
R = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
rows = [('strap-sandal', 'views-d__strap-sandal'), ('armour-boot', 'views-e__armour-boot'), ('wrapped-leg', 'views-d__wrapped-leg'),
        ('shin-guard', 'views-e__shin-guard'), ('red-cord-bracer', 'views-b__red-cord-bracer'), ('horned-sode', 'views-c__horned-sode'),
        ('oni-menpo', 'views-c__oni-menpo'), ('red-obi', 'views-d__red-obi')]
T = 360
cols = ['board front', 'alone front', 'alone 3/4', 'on body front', 'on body 3/4']
sheet = Image.new('RGB', (T * 5, 24 + T * len(rows)), (20, 20, 24))
d = ImageDraw.Draw(sheet)
for j, c in enumerate(cols):
    d.text((j * T + 6, 6), c, fill=(230, 230, 230))
for i, (n, b) in enumerate(rows):
    files = [f'{R}/output/boards/{b}__front.png'] + [f'{R}/output/boards/3d/{n}-{m}.png' for m in ('alone-front', 'alone-q', 'on-front', 'on-q')]
    for j, f in enumerate(files):
        if os.path.exists(f):
            im = Image.open(f).convert('RGB')
            im.thumbnail((T, T))
            sheet.paste(im, (j * T + (T - im.width) // 2, 24 + i * T + (T - im.height) // 2))
    d.text((6, 24 + i * T + 6), n, fill=(255, 220, 120))
out = f'{R}/output/boards/compare-3d.png'
sheet.save(out)
print(out, sheet.size)
