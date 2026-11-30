"""FACE PREP: Mark's folded-paper face boards -> library/faces.json + assets/models/faces/<id>/{color,ink,glow}.png

    python3 tools/face_prep.py --boards output/boards [--only oval,fox] [--debug output/boards/face-debug]

A face is DATA: an outline (and holes) traced from the board, landmarks (brow, eyes, nose, mouth) read off it,
and the board itself projected from the front as the paint. blender/character/face_plate.py turns one entry into a
shallow faceted plate and fits it to any head. Pure numpy + PIL: no Blender, no network, zero credits.

Never commit the boards or crops: only the derived texture (color.png, 1024 px like the other parts) and the numbers.
"""
import argparse
import json
import os
import sys

import numpy as np
sys.setrecursionlimit(100000)
from PIL import Image, ImageFilter

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
FACES = ['round', 'square', 'oval', 'long', 'heart', 'diamond', 'pear', 'long-jaw', 'fox', 'eyeholes', 'mouth-guard',
         'eye-mask']
# what each board is: 'full' = a whole face (brow, eyes, nose, mouth painted on it); 'mask' = a partial mask
# boards that are not on the black ground: name -> (file, ground). Their glow mask (amber eyes) becomes glow.png.
OTHER = {'angular': ('views-a__face__front.png', 'gray')}
KIND = {'fox': 'fox', 'eyeholes': 'mask', 'mouth-guard': 'guard', 'eye-mask': 'guard'}
TEX = 1024


def components(mask):
    """4-connected components of a bool array: (labels, count). Plain python flood fill: boards are 343 px."""
    h, w = mask.shape
    lab = np.zeros((h, w), np.int32)
    n = 0
    for sy in range(h):
        for sx in range(w):
            if mask[sy, sx] and not lab[sy, sx]:
                n += 1
                st = [(sy, sx)]
                lab[sy, sx] = n
                while st:
                    y, x = st.pop()
                    for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                        yy, xx = y + dy, x + dx
                        if 0 <= yy < h and 0 <= xx < w and mask[yy, xx] and not lab[yy, xx]:
                            lab[yy, xx] = n
                            st.append((yy, xx))
    return lab, n


def erode(m, k=1):
    for _ in range(k):
        p = np.pad(m, 1)
        m = p[1:-1, 1:-1] & p[:-2, 1:-1] & p[2:, 1:-1] & p[1:-1, :-2] & p[1:-1, 2:]
    return m


def dilate(m, k=1):
    for _ in range(k):
        p = np.pad(m, 1)
        m = p[1:-1, 1:-1] | p[:-2, 1:-1] | p[2:, 1:-1] | p[1:-1, :-2] | p[1:-1, 2:]
    return m


def trace(mask):
    """Outer boundary of the biggest blob as pixel-corner points: directed edges with the filled cell on the right,
    chained end to end (the longest loop is the outline; any other loop is a hole of the blob)."""
    h, w = mask.shape
    p = np.pad(mask, 1)
    nxt = {}
    ys, xs = np.nonzero(mask)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if not p[y, x + 1]:                          # empty above: edge along the top, heading east
            nxt.setdefault((x, y), []).append((x + 1, y))
        if not p[y + 2, x + 1]:                      # empty below: along the bottom, heading west
            nxt.setdefault((x + 1, y + 1), []).append((x, y + 1))
        if not p[y + 1, x]:                          # empty left: down the left side, heading north
            nxt.setdefault((x, y + 1), []).append((x, y))
        if not p[y + 1, x + 2]:                      # empty right: down the right, heading south
            nxt.setdefault((x + 1, y), []).append((x + 1, y + 1))
    loops = []
    while nxt:
        start = next(iter(nxt))
        cur, loop = start, [start]
        while True:
            outs = nxt.get(cur)
            if not outs:
                break
            nx = outs.pop()
            if not outs:
                del nxt[cur]
            cur = nx
            if cur == start:
                break
            loop.append(cur)
        loops.append(loop)
    return max(loops, key=len)


def rdp(pts, eps):
    pts = np.array(pts, float)

    def rec(a, b):
        if b <= a + 1:
            return [a]
        p0, p1 = pts[a], pts[b]
        seg = p1 - p0
        L = np.hypot(*seg) or 1e-9
        d = np.abs(seg[0] * (pts[a + 1:b, 1] - p0[1]) - seg[1] * (pts[a + 1:b, 0] - p0[0])) / L
        i = int(d.argmax())
        if d[i] > eps:
            return rec(a, a + 1 + i) + rec(a + 1 + i, b)
        return [a]
    # split a closed loop at its two farthest points so the first/last are real corners
    i0 = 0
    j0 = int(np.hypot(*(pts - pts[0]).T).argmax())
    idx = rec(i0, j0) + rec(j0, len(pts) - 1) + [len(pts) - 1]
    out = [tuple(pts[i]) for i in idx]
    if np.hypot(*(np.array(out[0]) - np.array(out[-1]))) < 1e-6:
        out.pop()
    return out


def order_ccw(poly):
    a = np.array(poly)
    area = 0.5 * np.sum(a[:, 0] * np.roll(a[:, 1], -1) - np.roll(a[:, 0], -1) * a[:, 1])
    return poly if area > 0 else poly[::-1]       # y is down in the image: 'positive' here is clockwise on screen


def landmarks(L, mask, bbox):
    """brow / eye / nose / mouth rows of a painted face, as fractions of the bbox height (top = 0), from the board's
    own dark painted lines: the eyes are the darkest rows in the upper-middle, the mouth the darkest in the lower."""
    x0, y0, x1, y1 = bbox
    w, h = x1 - x0, y1 - y0
    cx0, cx1 = int(x0 + 0.22 * w), int(x0 + 0.78 * w)
    sub = L[y0:y1, cx0:cx1].astype(float)
    m = mask[y0:y1, cx0:cx1]
    k = np.ones(15) / 15
    bg = np.apply_along_axis(lambda r: np.convolve(r, k, mode='same'), 1, sub)
    dark = np.clip(bg - sub, 0, None) * m
    prof = dark.sum(1)
    prof = np.convolve(prof, np.ones(5) / 5, mode='same')
    ys = np.arange(len(prof)) / h

    def peak(lo, hi):
        sel = (ys >= lo) & (ys <= hi)
        return float(ys[sel][prof[sel].argmax()])
    eye = peak(0.22, 0.48)
    mouth = peak(0.60, 0.88)
    return dict(eye=round(eye, 3), mouth=round(mouth, 3))


def prep(name, src, outdir, debug):
    im = Image.open(src).convert('RGB')
    a = np.asarray(im).astype(float)
    L = a.mean(2)
    ground = OTHER.get(name, (None, 'black'))[1]
    if ground == 'gray':
        bgc = np.median(np.concatenate([a[:4].reshape(-1, 3), a[:, :4].reshape(-1, 3)]), 0)
        mask = np.abs(a - bgc).sum(2) > 55
    else:
        mask = L > 45
    # the board has thin white frame lines on its edges: drop what is thin (open), then keep the biggest blob
    mask = dilate(erode(mask, 2), 2)
    lab, n = components(mask)
    sizes = np.bincount(lab.ravel())[1:]
    big = lab == (1 + int(sizes.argmax()))
    # holes: dark regions inside the blob that the border background cannot reach (eye slits of a mask)
    filled = big.copy()
    bgm = ~big
    labb, nb = components(bgm)
    border = set(np.unique(np.concatenate([labb[0], labb[-1], labb[:, 0], labb[:, -1]])).tolist())
    holes_m = np.zeros_like(big)
    for i in range(1, nb + 1):
        if i not in border:
            holes_m |= labb == i
    solid = big | holes_m
    ys, xs = np.nonzero(solid)
    x0, x1, y0, y1 = int(xs.min()), int(xs.max()) + 1, int(ys.min()), int(ys.max()) + 1
    w, h = x1 - x0, y1 - y0
    inner = erode(solid, 2)                                   # 2 px in: the cut edge of the print never shows the black ground
    solid_in = erode(solid, 2)
    outline = rdp(trace(solid_in), 1.6)
    outline = order_ccw(outline)
    holes = []
    labh, nh = components(holes_m)
    for i in range(1, nh + 1):
        if (labh == i).sum() < 90:                          # a dark crease or eye line, not a cut-out
            continue
        hm = dilate(labh == i, 2)
        hp = order_ccw(rdp(trace(hm), 1.1))[::-1]
        if (max(p[1] for p in hp) - min(p[1] for p in hp)) / h >= 0.06:      # tall enough to be a cut-out, not a painted line
            holes.append(hp)

    def nrm(p):                                             # bbox-normalised: x -1..1 across, y 0..1 down
        return [round(((p[0] - x0) / w) * 2 - 1, 4), round((p[1] - y0) / h, 4)]
    kind = KIND.get(name, 'full')
    lm = landmarks(L, big, (x0, y0, x1, y1)) if kind in ('full', 'fox') else {}
    if name in OTHER:
        lm = dict(lm)

    # texture: the board, the cut edge and the ground replaced by the paper's own mean so no black fringe bleeds in
    paper = a[inner].mean(0)
    tex = a.copy()
    tex = paper + (tex - paper) * 1.35                      # the print under washi and lamp light needs more contrast than the board
    tex = np.clip(tex, 0, 255)
    tex[~inner] = paper
    edge = dilate(inner, 4) & ~inner
    tex = np.asarray(Image.fromarray(tex.astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.0)))
    # canvas: the bbox centred on a square, padded with paper, scaled to TEX px (lanczos): the plate's UV is exact
    side = max(w, h)
    cv = np.tile(paper, (side, side, 1))
    ox, oy = (side - w) // 2, (side - h) // 2
    cv[oy:oy + h, ox:ox + w] = tex[y0:y1, x0:x1]
    col = Image.fromarray(cv.astype(np.uint8)).resize((TEX, TEX), Image.LANCZOS)
    # ink mask: where the print is clearly darker than the paper around it (brows, eye lines, lips, slits' rims)
    Lc = cv.mean(2)
    loc = np.asarray(Image.fromarray(Lc.astype(np.uint8)).filter(ImageFilter.GaussianBlur(side / 14))).astype(float)
    ink = np.clip((loc - Lc - 16) / 26.0, 0, 1)
    msk = np.zeros((side, side))
    msk[oy:oy + h, ox:ox + w] = inner[y0:y1, x0:x1]
    ink *= erode(msk > 0.5, 3)
    ink = np.maximum(ink, 0.75 * (erode(msk > 0.5, 2) & ~erode(msk > 0.5, 6)))   # a drawn edge line round the plate: reads against the shell
    inkim = Image.fromarray((ink * 255).astype(np.uint8)).resize((TEX, TEX), Image.LANCZOS)
    glow_pts = None
    if name in OTHER:                                   # amber eyes: the board's orange pixels become a glow mask (lit from inside)
        r_, g_, b_ = cv[..., 0], cv[..., 1], cv[..., 2]
        amb = (r_ > 170) & (r_ - b_ > 110) & (g_ < r_ * 0.82)
        if amb.sum() > 20:
            glow_pts = np.argwhere(amb)
            gm = dilate(amb, 3)
            gimg = Image.fromarray((gm * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.5)).resize((TEX, TEX), Image.LANCZOS)
            os.makedirs(outdir, exist_ok=True)
            gimg.save(os.path.join(outdir, 'glow.png'), optimize=True)
    os.makedirs(outdir, exist_ok=True)
    col.save(os.path.join(outdir, 'color.png'), optimize=True)
    inkim.save(os.path.join(outdir, 'ink.png'), optimize=True)
    # the board's own shading as a relief hint, sampled on a coarse 24-wide grid (the plate reads it at its vertices)
    sm = np.asarray(Image.fromarray(Lc.astype(np.uint8)).filter(ImageFilter.GaussianBlur(side / 28)).resize(
        (24, 24), Image.BILINEAR)).astype(float)
    sm = (sm - sm[msk[::1, ::1][:1].mean() >= 0].mean()) / 255.0 if False else (sm - sm.mean()) / 255.0
    entry = dict(
        kind=kind, aspect=round(h / w, 4), outline=[nrm(p) for p in outline], holes=[[nrm(p) for p in hh] for hh in holes],
        landmarks=lm, paper=[round(float(c) / 255, 4) for c in paper], tex_square=side / w,
        shade=[[round(float(v), 3) for v in row] for row in sm],
        source=f'face board "{name}", front view, traced {len(outline)} points, {len(holes)} holes',
    )
    if debug:
        os.makedirs(debug, exist_ok=True)
        d = im.copy()
        from PIL import ImageDraw
        dr = ImageDraw.Draw(d)
        dr.polygon([tuple(p) for p in outline], outline=(255, 0, 0))
        for hh in holes:
            dr.polygon([tuple(p) for p in hh], outline=(0, 255, 0))
        for k, c in (('eye', (0, 160, 255)), ('mouth', (255, 0, 255))):
            if k in lm:
                yy = y0 + lm[k] * h
                dr.line([(x0, yy), (x1, yy)], fill=c)
        d.save(os.path.join(debug, name + '.png'))
    return entry


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--boards', default=os.path.join(REPO, 'output', 'boards'))
    ap.add_argument('--only')
    ap.add_argument('--debug')
    ap.add_argument('--merge', action='store_true', help='keep entries already in faces.json (landmarks you edited)')
    a = ap.parse_args()
    path = os.path.join(REPO, 'library', 'faces.json')
    data = json.load(open(path)) if os.path.exists(path) else {'_about': ''}
    for nm in (a.only.split(',') if a.only else FACES + list(OTHER)):
        src = os.path.join(a.boards, OTHER[nm][0] if nm in OTHER else f'faces__face-{nm}.png')
        e = prep(nm, src, os.path.join(REPO, 'assets', 'models', 'faces', 'face-' + nm), a.debug)
        old = data.get('face-' + nm, {})
        for k in ('fit', 'relief', 'landmarks_override', 'label'):       # hand-tuned numbers survive a re-trace
            if k in old:
                e[k] = old[k]
        data['face-' + nm] = e
        print(f'{nm:<12} {e["kind"]:<6} aspect {e["aspect"]:.2f}  outline {len(e["outline"])} pts  holes {len(e["holes"])}  '
              f'landmarks {e["landmarks"]}')
    json.dump(data, open(path, 'w'), indent=1)


if __name__ == '__main__':
    main()
