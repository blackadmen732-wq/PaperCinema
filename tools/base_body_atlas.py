#!/usr/bin/env python3
"""Paint the base body's UV atlas: a diffuse map in our paper sheets and a tangent-space NORMAL map with the folds.

    python3 tools/base_body_atlas.py [--out assets/models/base/ronin_base] [--size 1024]

The layout is the contract with blender/character/base_body.py (ATLAS below): one square atlas, five tubes side by
side (torso, left arm, right arm, left leg, right leg); u runs around the tube (0 = the front centre, 0.25 = the
wearer's left, 0.5 = the back), v runs from the tube's start to its end (v=0 at the BOTTOM of the image, Blender's
convention). Everything is procedural (numpy + PIL), so the maps are regenerated, not authored by hand: paper
fibre and a per-facet tone in the diffuse; knife pleats on the legs, the crossed lapel, the sash band, stitched
side seams and hem rolls in the height field the normal map is taken from.
Colours come from library/paper-materials/*.json (linear), so a recipe that changes a sheet changes the paper.
"""
import argparse
import json
import math
import os

import numpy as np
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# tube -> (u0, u1) in the atlas; N facets around, K rings along (blender/character/base_body.py builds exactly these)
ATLAS = {'torso': (0.00, 0.40), 'armL': (0.40, 0.50), 'armR': (0.50, 0.60), 'legL': (0.60, 0.80), 'legR': (0.80, 1.00)}
N_AROUND = 12


def sheet(name):
    c = json.load(open(os.path.join(REPO, 'library', 'paper-materials', name + '.json')))['color']
    lin = np.array(c, dtype=float)
    return np.where(lin <= 0.0031308, lin * 12.92, 1.055 * np.power(lin, 1 / 2.4) - 0.055)       # linear -> sRGB


def noise(rng, h, w, cell):
    g = rng.random((h // cell + 2, w // cell + 2))
    img = Image.fromarray((g * 255).astype(np.uint8)).resize((w, h), Image.BICUBIC)
    return np.asarray(img, dtype=float) / 255.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--out', default=os.path.join(REPO, 'assets', 'models', 'base', 'ronin_base'))
    ap.add_argument('--size', type=int, default=1024)
    ap.add_argument('--robe', default='washi_natural')
    ap.add_argument('--trousers', default='washi_natural')
    ap.add_argument('--lining', default='washi_bleached')
    ap.add_argument('--sash', default='washi_sumi')
    a = ap.parse_args()
    S = a.size
    rng = np.random.default_rng(7)
    col = np.zeros((S, S, 3))
    H = np.zeros((S, S))
    X = (np.arange(S)[None, :] + 0.5) / S                      # u
    Y = 1.0 - (np.arange(S)[:, None] + 0.5) / S                # v, 0 at the bottom of the image
    robe, trou, lin, sash = sheet(a.robe), sheet(a.trousers), sheet(a.lining), sheet(a.sash)

    def region(name):
        u0, u1 = ATLAS[name]
        m = (X >= u0) & (X < u1)
        return m, np.clip((X - u0) / (u1 - u0), 0, 1) + 0 * Y, Y + 0 * X

    def groove(d, w, depth):          # a V groove in the height field, `d` = distance to the line (in u or v units)
        return -depth * np.clip(1.0 - np.abs(d) / w, 0, 1)

    def ridge(d, w, h):
        return h * np.clip(1.0 - np.abs(d) / w, 0, 1)

    # ---- facet tone: one random tone per facet cell, so the paper reads as folded planes, not a gradient
    for nm, (u0, u1) in ATLAS.items():
        m = (X >= u0) & (X < u1)
        K = 8 if nm == 'torso' else 6
        fu = np.floor(((X - u0) / (u1 - u0)) * N_AROUND) / N_AROUND + 0 * Y
        fv = np.floor(Y * K) / K + 0 * X
        r = np.random.default_rng(int(u0 * 100)).random((N_AROUND + 1, K + 1))
        tone = r[np.clip((fu * N_AROUND).astype(int), 0, N_AROUND), np.clip((fv * K).astype(int), 0, K)]
        base = {'torso': robe, 'armL': robe, 'armR': robe, 'legL': trou, 'legR': trou}[nm]
        c = base[None, None, :] * (0.94 + 0.12 * tone[..., None])
        col = np.where(m[..., None], c, col)

    # ---- torso: the lapel (left over right), lining strip, the sash band
    m, u, v = region('torso')
    # v = 0 at the pelvis bottom (z 0.86), 1 at the neck (z 1.48)
    uf = np.where(u > 0.5, u - 1.0, u)                                   # signed distance round the front, -0.5..0.5
    lap_v = np.where(uf <= 0, 0.97 + uf * 1.15, 0.97)                    # slopes down toward the wearer's right (negative uf)
    d_lap = (v - lap_v)
    strip = (np.abs(d_lap) < 0.035) & (uf < 0.02) & (uf > -0.40)
    col = np.where((m & strip)[..., None], (lin * 0.96)[None, None, :], col)
    H += np.where(m, ridge(d_lap, 0.012, 0.9) * (uf < 0.02) * (uf > -0.40), 0)
    edge = (np.abs(d_lap - 0.035) < 0.004) & (uf < 0.02) & (uf > -0.40)          # the lapel's cut edge, a thin dark line
    col = np.where((m & edge)[..., None], (robe * 0.55)[None, None, :], col)
    H += np.where(m, groove(np.abs(d_lap) - 0.035, 0.008, 0.6) * (uf < 0.02) * (uf > -0.40), 0)
    band = (v > 0.15) & (v < 0.30)                                       # z ~0.95-1.04: the sash
    col = np.where((m & band)[..., None], (sash * 1.0)[None, None, :], col)
    H += np.where(m, ridge(v - 0.30, 0.012, 0.8) + ridge(v - 0.15, 0.012, 0.8), 0)
    # stitched side seams (dotted) at u = 0.25, 0.75 and the back centre 0.5
    for su in (0.25, 0.75, 0.5):
        du = (u - su) * 1.0
        dots = (np.sin(v * 190.0) > 0.55)
        H += np.where(m & (v > 0.31), ridge(du, 0.010, 0.55) * dots, 0)
        col = np.where((m & (np.abs(du) < 0.006) & dots & (v > 0.31))[..., None], (robe * 0.72)[None, None, :], col)
    # ---- arms: a cuff band and one fold line
    for nm in ('armL', 'armR'):
        m, u, v = region(nm)
        cuff = v < 0.10
        col = np.where((m & cuff)[..., None], (lin)[None, None, :], col)
        H += np.where(m, ridge(v - 0.10, 0.012, 0.7), 0)
        H += np.where(m, groove(u - 0.5, 0.05, 0.4), 0)
        dots = (np.sin(v * 160.0) > 0.55)
        H += np.where(m, ridge(u - 0.0, 0.012, 0.5) * dots, 0)
    # ---- legs: knife pleats and a hem roll
    for nm in ('legL', 'legR'):
        m, u, v = region(nm)
        for k in range(6):
            pu = (k + 0.5) / 6
            H += np.where(m, groove(u - pu, 0.045, 0.9) + ridge(u - (pu + 1 / 12), 0.03, 0.25), 0)
        hem = v < 0.12
        col = np.where((m & hem)[..., None], (lin * 0.98)[None, None, :], col)
        H += np.where(m, ridge(v - 0.12, 0.014, 0.9), 0)
        dots = (np.sin(v * 150.0) > 0.55)
        H += np.where(m, ridge(u - 0.0, 0.01, 0.4) * dots, 0)

    # ---- paper fibre: fine value noise on both maps
    fib = noise(rng, S, S, 3) * 0.6 + noise(rng, S, S, 9) * 0.4
    col = np.clip(col * (0.965 + 0.07 * fib[..., None]), 0, 1)
    H += (fib - 0.5) * 0.10
    # ---- height field -> tangent-space normal (OpenGL: +G = up in v), strength 3
    gy, gx = np.gradient(H, edge_order=1)
    gy = -gy                                                          # image rows run down, v runs up
    k = 5.0
    nrm = np.stack([-gx * k * S / 64.0, -gy * k * S / 64.0, np.ones_like(H)], axis=-1)
    nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
    os.makedirs(a.out, exist_ok=True)
    Image.fromarray((col * 255).astype(np.uint8)).save(os.path.join(a.out, 'diffuse.png'))
    Image.fromarray(((nrm * 0.5 + 0.5) * 255).astype(np.uint8)).save(os.path.join(a.out, 'normal.png'))
    json.dump({'atlas': ATLAS, 'around': N_AROUND, 'sheets': {'robe': a.robe, 'trousers': a.trousers, 'lining': a.lining,
               'sash': a.sash}, 'size': S, 'note': 'regenerate: python3 tools/base_body_atlas.py'},
              open(os.path.join(a.out, 'atlas.json'), 'w'), indent=1)
    print('wrote', a.out, S, 'px')


if __name__ == '__main__':
    main()
