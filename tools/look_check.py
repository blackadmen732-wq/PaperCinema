#!/usr/bin/env python3
"""LOOK CHECK: read the look of the paper character off its own renders.

    blender -b -P blender/check_look.py -- --recipe library/character-recipes/ronin-reference.json --out DIR
    python3 tools/look_check.py DIR [--sheet out.png] [--gate] [--frame film-frame.png ...]

Prints one line per measure and, with --gate, exits 1 if any is on the wrong side of its line. The
lines are the look target (docs/LOOK-TARGET.md) turned into things a script can see:

  faces          the character has enough geometry for folds to exist            (was 654, now 1432)
  fold_pinned    share of fold-attribute vertices stuck at 0 or 1                (was 75%: a mask, not a gradient)
  hem_ratio      silhouette width at the hem / figure height, front view         (the board's is a wide triangle)
  triangle       hem width / shoulder width                                      (> 1 = widens downward)
  red            share of the figure that is saturated red                       (obi, cords, sash: was 0)
  creases        share of the figure's pixels that sit on a tonal edge           (folds you can see)
  glow_area      share of the lit figure brighter than 200                       (light in cavities = SMALL)
  eyes_brightest the brightest pixels of the lit figure are in the head          (the eye slits)
  --frame F      a finished frame: luma 1% < 10, median 30-70, 95% > 195
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFilter

VIEWS = ('front', 'three-quarter', 'side', 'back')


def luma_pct(im, qs=(1, 50, 95)):
    h = im.convert('L').histogram()
    n, c, out = sum(h), 0, {}
    for i, v in enumerate(h):
        c += v
        for q in qs:
            if q not in out and c >= n * q / 100:
                out[q] = i
    return [out[q] for q in qs]


def on_black(im):
    bg = Image.new('RGBA', im.size, (0, 0, 0, 255))
    return Image.alpha_composite(bg, im.convert('RGBA')).convert('RGB')


def silhouette(im):
    a = im.convert('RGBA').split()[3]
    w, h = a.size
    px = a.load()
    rows = []
    for y in range(h):
        xs = [x for x in range(w) if px[x, y] > 96]
        rows.append((min(xs), max(xs)) if xs else None)
    ys = [y for y, r in enumerate(rows) if r]
    return rows, ys[0], ys[-1]


def measure(d):
    m = json.load(open(os.path.join(d, 'mesh.json')))
    out = {'faces': m['faces'], 'fold_pinned': round(m['fold_pinned'] / max(1, m['fold_vertices']), 3)}
    f = Image.open(os.path.join(d, 'flat-front.png')).convert('RGBA')
    rows, y0, y1 = silhouette(f)
    H = y1 - y0 + 1

    def width(a, b):                    # widest row between two heights, as fractions down the figure
        ws = [r[1] - r[0] + 1 for r in rows[y0 + int(H * a): y0 + int(H * b)] if r]
        return max(ws) if ws else 0
    hem, sleeve, shoulder = width(0.86, 1.0), width(0.36, 0.62), width(0.22, 0.30)
    out['hem_ratio'] = round(hem / H, 3)
    out['sleeve_ratio'] = round(sleeve / H, 3)
    out['triangle'] = round(hem / max(1, shoulder), 3)
    # colour and crease measures inside the silhouette, over all four flat views
    area = red = edge = 0
    for v in VIEWS:
        im = Image.open(os.path.join(d, f'flat-{v}.png')).convert('RGBA')
        rgb, al = on_black(im), im.split()[3]
        ed = rgb.convert('L').filter(ImageFilter.FIND_EDGES)
        inner = al.filter(ImageFilter.MinFilter(5))          # not the outline itself
        for (r, g, b), a, e, i in zip(rgb.getdata(), al.getdata(), ed.getdata(), inner.getdata()):
            if a > 128:
                area += 1
                red += r > 70 and r > 2.0 * g and r > 2.0 * b
                edge += i > 128 and e > 28
    out['red'] = round(red / max(1, area), 4)
    out['creases'] = round(edge / max(1, area), 4)
    lit = os.path.join(d, 'lit-front.png')
    if os.path.exists(lit):
        garea = glow = 0
        hits = []
        for v in VIEWS:
            im = Image.open(os.path.join(d, f'lit-{v}.png')).convert('RGBA')
            L, al = on_black(im).convert('L'), im.split()[3]
            for lv, a in zip(L.getdata(), al.getdata()):
                if a > 128:
                    garea += 1
                    glow += lv > 200
            if v in ('front', 'three-quarter'):
                r2, a0, a1 = silhouette(im)
                px = L.load()
                top = sorted(((px[x, y], y) for y in range(a0, a1 + 1) if r2[y]
                              for x in range(r2[y][0], r2[y][1] + 1)), reverse=True)[:max(8, garea // 2500)]
                frac = sum(1 for _, y in top if (y - a0) / (a1 - a0 + 1) < 0.24) / len(top)
                hits.append(frac)
        out['glow_area'] = round(glow / max(1, garea), 4)
        out['eyes_brightest'] = round(min(hits), 2) if hits else 0.0
    return out


def sheet(d, path, label=''):
    tiles = []
    for kind in ('flat', 'lit'):
        row = [Image.open(os.path.join(d, f'{kind}-{v}.png')) for v in VIEWS if os.path.exists(os.path.join(d, f'{kind}-{v}.png'))]
        if row:
            tiles.append((kind, row))
    if not tiles:
        return
    w, h = tiles[0][1][0].size
    S = Image.new('RGB', (w * 4, h * len(tiles) + 22), (16, 17, 20))
    for j, (kind, row) in enumerate(tiles):
        bg = (150, 152, 156) if kind == 'flat' else (9, 10, 14)
        for i, im in enumerate(row):
            t = Image.new('RGBA', im.size, bg + (255,))
            S.paste(Image.alpha_composite(t, im.convert('RGBA')).convert('RGB'), (i * w, j * h + 22))
    ImageDraw.Draw(S).text((6, 5), label, fill=(230, 230, 230))
    S.save(path)


# Each line sits between the measured BEFORE and AFTER of 30 Nov (docs/CHARACTER-LOOK-V2.md), so the old
# character fails every one of them and the new one passes with room. `creases` is reported, not gated:
# it did not separate the two (0.059 before, 0.054 after), so it proves nothing and gates nothing.
GATE = {'faces': ('>=', 1100), 'fold_pinned': ('<=', 0.10), 'hem_ratio': ('>=', 0.42),
        'red': ('>=', 0.003), 'glow_area': ('<=', 0.06), 'eyes_brightest': ('>=', 0.5)}


def main():
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    d = args[0]
    m = measure(d)
    gate = '--gate' in args
    bad = 0
    for k, v in m.items():
        line = f'  {k:<15}{v}'
        if k in GATE:
            op, lim = GATE[k]
            ok = v >= lim if op == '>=' else v <= lim
            line += f'   (want {op} {lim}) {"ok" if ok else "FAIL"}'
            bad += not ok
        print(line)
    if '--frame' in args:
        for p in args[args.index('--frame') + 1:]:
            if p.startswith('--'):
                break
            a, b, c = luma_pct(Image.open(p))
            ok = a < 10 and 30 <= b <= 70 and c >= 195
            bad += not ok
            print(f'  frame {os.path.basename(p)}: luma 1%={a} median={b} 95%={c}   (want <10, 30-70, >=195) {"ok" if ok else "FAIL"}')
    if '--sheet' in args:
        sheet(d, args[args.index('--sheet') + 1], os.path.basename(os.path.normpath(d)) + '  ' + '  '.join(f'{k}={v}' for k, v in m.items()))
    json.dump(m, open(os.path.join(d, 'look.json'), 'w'), indent=1)
    return 1 if (gate and bad) else 0


if __name__ == '__main__':
    sys.exit(main())
