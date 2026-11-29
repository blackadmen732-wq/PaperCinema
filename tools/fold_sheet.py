#!/usr/bin/env python3
"""Compose output/boards/compare-fold.png: per part a row = board crop | part alone (3/4, side) | on a real body (front, 3/4).
    python3 tools/fold_sheet.py --rows part:board[:body] ... --out output/boards/compare-fold.png [--fold output/fold]
board = the file stem in output/boards (single-a__tabi-zori), body defaults to kojiro-ai2-paper. The boards are Mark's
and stay out of the repo (output/ is ignored)."""
import argparse, os
from PIL import Image, ImageDraw
ap = argparse.ArgumentParser()
ap.add_argument('--rows', nargs='+', required=True)
ap.add_argument('--out', default='output/boards/compare-fold.png')
ap.add_argument('--fold', default='output/fold')
ap.add_argument('--cell', type=int, default=300)
a = ap.parse_args()
C = a.cell
rows = []
for r in a.rows:
    pid, board, *rest = r.split(':')
    body = rest[0] if rest else 'kojiro-ai2-paper'
    cells = []
    bp = f'output/boards/{board}.png'
    cells.append(Image.open(bp).convert('RGB') if os.path.exists(bp) else Image.new('RGB', (C, C), (30, 30, 30)))
    for n in (f'{pid}-alone-3q', f'{pid}-alone-side', f'{pid}-{body}-front', f'{pid}-{body}-3q'):
        p = f'{a.fold}/{n}.png'
        cells.append(Image.open(p).convert('RGB') if os.path.exists(p) else Image.new('RGB', (C, C), (60, 20, 20)))
    rows.append((pid, [c.resize((C, C), Image.LANCZOS) for c in cells]))
W = Image.new('RGB', (C * 5, (C + 18) * len(rows)), (20, 20, 22))
d = ImageDraw.Draw(W)
for i, (pid, cells) in enumerate(rows):
    y = i * (C + 18)
    d.text((6, y + 3), pid + '   | board | alone 3/4 | alone side | on body front | on body 3/4', fill=(230, 230, 230))
    for j, c in enumerate(cells):
        W.paste(c, (j * C, y + 18))
os.makedirs(os.path.dirname(a.out), exist_ok=True)
W.save(a.out)
print('wrote', a.out, W.size)
