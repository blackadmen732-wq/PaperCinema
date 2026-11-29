"""FACE SHEET: compare-faces.png = per face: the board crop | the plate alone | on two real heads, front and three-quarter.

    python3 tools/face_sheet.py [--faces face-oval,face-fox] [--recipes ronin-ai,monk-ai] [--out output/boards/compare-faces.png]

Reads output/boards (the boards, never committed) and output/boards/faces (blender/character/face_compare.py renders).
"""
import argparse
import os

from PIL import Image, ImageDraw

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
ALL = ['round', 'square', 'oval', 'long', 'heart', 'diamond', 'pear', 'long-jaw', 'fox', 'eyeholes', 'mouth-guard',
       'eye-mask']

ap = argparse.ArgumentParser()
ap.add_argument('--faces')
ap.add_argument('--recipes', default='ronin-ai,monk-ai')
ap.add_argument('--out', default=os.path.join(REPO, 'output', 'boards', 'compare-faces.png'))
ap.add_argument('--cell', type=int, default=300)
a = ap.parse_args()
faces = [f if f.startswith('face-') else 'face-' + f for f in (a.faces.split(',') if a.faces else ['face-' + n for n in ALL])]
recipes = a.recipes.split(',')
C = a.cell
B = os.path.join(REPO, 'output', 'boards')
cols = ['board'] + ['alone'] + [f'{r} {v}' for r in recipes for v in ('front', '3/4')]
im = Image.new('RGB', (C * len(cols), C * len(faces) + 24), (40, 40, 44))
d = ImageDraw.Draw(im)
for i, c in enumerate(cols):
    d.text((i * C + 6, 6), c, fill=(230, 230, 230))
for r, f in enumerate(faces):
    tiles = [os.path.join(B, f'faces__{f}.png'), os.path.join(B, 'faces', f'{f}__alone.png')]
    for rn in recipes:
        tiles += [os.path.join(B, 'faces', f'{f}__{rn}__front.png'), os.path.join(B, 'faces', f'{f}__{rn}__three.png')]
    for c, t in enumerate(tiles):
        if os.path.exists(t):
            x = Image.open(t).convert('RGB')
            x.thumbnail((C, C))
            im.paste(x, (c * C, 24 + r * C))
    d.text((6, 24 + r * C + C - 14), f, fill=(255, 220, 120))
im.save(a.out)
print('wrote', a.out, im.size)
