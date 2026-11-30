"""DOLL WEAR: hair and hoods for the doll head, from Mark's folded-paper boards (topknot-hair, braided-bun-hair,
ponytail-hair, tied-hood, hood). Folded-paper facets like the plates: a cap cut from the shell's rings, then layered
BLADES (kite-shaped folded strips: a base, a belly, a tip) laid over it row by row, a tied bundle with a fan of blades,
a braided bun, side locks and flowers; a cowl hood is the shell's rings widened over the shoulders with a peaked back,
pleats and a tied knot at the throat. Everything is placed from the shell's own rings (pc_head_socket), so a head sized
by the proportion canon (library/doll-heads.json) carries its hair and hood at the right size with no further numbers.

Data: library/doll-headwear.json (a style may carry "cap", "blades", "bundle", "bun", "locks", "flowers", "cowl").
"""
import math
import random

import bmesh
from mathutils import Matrix, Vector

N = 16


def _rings(sk):
    """Shell rings bottom to top as (z, rx, ry, cy) plus the apex."""
    r = [tuple(x[:4]) for x in sk['rings']]
    return sorted(r, key=lambda t: t[0]), tuple(sk['apex'])


def surf(sk, theta_deg, z, off=0.0):
    """A point on (or `off` outside) the shell at angle theta (0 = front, + = the figure's left... x = rx sin t) and height z, and
    its outward normal."""
    rings, apex = _rings(sk)
    t = math.radians(theta_deg)
    zs = [r[0] for r in rings]
    if z >= zs[-1]:
        k = min(1.0, (z - zs[-1]) / max(apex[2] - zs[-1], 1e-4))
        rx, ry, cy = rings[-1][1] * (1 - k), rings[-1][2] * (1 - k), rings[-1][3] + (apex[1] - rings[-1][3]) * k
    else:
        i = max(0, min(len(rings) - 2, next((j for j in range(len(rings) - 1) if zs[j + 1] >= z), len(rings) - 2)))
        a, b = rings[i], rings[i + 1]
        u = (z - a[0]) / max(b[0] - a[0], 1e-6)
        u = max(0.0, min(1.0, u))
        rx, ry, cy = (a[k] + (b[k] - a[k]) * u for k in (1, 2, 3))
    n = Vector((math.sin(t) / max(rx, 1e-3), -math.cos(t) / max(ry, 1e-3), 0.0)).normalized() if rx > 1e-3 else Vector((0, -1, 0))
    return Vector((rx * math.sin(t), cy - ry * math.cos(t), z)) + n * off, n


def blade(bm, base, direction, side, length, width, curl=0.0, belly=0.55):
    """One folded strip: base edge (width), belly (wider, pushed out by `curl`), a pointed tip. direction = unit, side = unit."""
    d, s = direction.normalized(), side.normalized()
    out = d.cross(s).normalized()
    if out.dot(base - Vector((0, 0.03, base.z))) < 0:
        out = -out
    b0 = base - s * width * 0.5
    b1 = base + s * width * 0.5
    m = base + d * length * 0.45 + out * curl * 0.5
    m0, m1 = m - s * width * belly, m + s * width * belly
    tip = base + d * length + out * curl
    t0, t1 = tip - s * width * 0.16, tip + s * width * 0.16          # a blunt tip (a folded point is never a pixel wide)
    vs = [bm.verts.new(p) for p in (b0, b1, m1, m0, t1, t0)]
    for f in ((0, 1, 2, 3), (3, 2, 4, 5)):
        try:
            bm.faces.new([vs[i] for i in f])
        except ValueError:
            pass


def cap(bm, sk, off, z_lo, window):
    z0, z1, hw = window
    rings, apex = _rings(sk)
    rr = [r for r in rings if r[0] > z_lo + 1e-6]
    low = [r for r in rings if r[0] <= z_lo + 1e-6]
    if low:
        a, b = low[-1], rr[0]
        t = (z_lo - a[0]) / (b[0] - a[0])
        rr = [tuple(a[k] + (b[k] - a[k]) * t for k in range(4))] + rr
        rr[0] = (z_lo,) + rr[0][1:]
    vs = []
    for z, rx, ry, cy in rr:
        vs.append([bm.verts.new(((rx + off) * math.sin(2 * math.pi * i / N), cy - (ry + off) * math.cos(2 * math.pi * i / N), z)) for i in range(N)])
    ap = bm.verts.new((apex[0], apex[1], apex[2] + off))
    quads = []
    for a, b in zip(vs, vs[1:]):
        for i in range(N):
            quads.append((a[i], a[(i + 1) % N], b[(i + 1) % N], b[i]))
    for i in range(N):
        quads.append((vs[-1][i], vs[-1][(i + 1) % N], ap))
    cyr = rings[3][3]
    for q in quads:
        c = sum((v.co for v in q), q[0].co * 0) / len(q)
        if c.y < cyr - 0.02 and z0 <= c.z <= z1 and abs(c.x) < hw:
            continue
        try:
            bm.faces.new(q)
        except ValueError:
            pass


def hair(ctx, sk, style, rnd, mat_main, name):
    """cap + layered blades + bundle/bun/locks/flowers. Returns the main bmesh and a list of (name, bmesh, material)."""
    rng = random.Random(int(style.get('seed', 5)))
    bm = bmesh.new()
    extra = []
    cap(bm, sk, float(style.get('off', 0.007)), float(style['z_lo']), style['window'])
    z0, z1, hw = style['window']
    for row in style.get('blades', []):
        n = int(row['n'])
        th0, th1 = row.get('theta', [0, 360])
        for i in range(n):
            th = th0 + (th1 - th0) * (i + rng.uniform(-0.25, 0.25)) / max(n - (1 if th1 - th0 < 360 else 0), 1)
            z = row['z'] + rng.uniform(-0.004, 0.004)
            p, nrm = surf(sk, th, z, float(style.get('off', 0.007)) + float(row.get('lift', 0.004)))
            if row.get('skip_window', True) and abs(p.x) < hw and p.y < sk['rings'][3][3] - 0.02 and z0 <= z <= z1:
                continue
            L = rng.uniform(*row['len'])
            lean = float(row.get('lean', 0.3)) + rng.uniform(-0.1, 0.1)
            d = (Vector((0, 0, -1)) * (1 - lean) + nrm * lean + Vector((0, row.get('back', 0.0), 0)))
            t = Vector((math.cos(math.radians(th)), math.sin(math.radians(th)), 0))
            blade(bm, p, d, t, L, float(row['w']) * rng.uniform(0.85, 1.15), curl=float(row.get('curl', 0.01)))
    tail = style.get('bundle')
    if tail:
        base, nrm = surf(sk, float(tail.get('theta', 180)), float(tail['z']), float(style.get('off', 0.007)))
        axis = Vector(tail.get('axis', [0, 0.6, 0.8])).normalized()
        b2 = bmesh.new()
        r0, L = float(tail.get('radius', 0.026)), float(tail.get('length', 0.07))
        side = Vector((1, 0, 0))
        up2 = axis.cross(side).normalized()
        rings = []
        for u, rad in ((0.0, r0), (0.45, r0 * 1.15), (0.55, r0 * 0.75), (1.0, r0 * 0.9)):
            c = base + axis * (L * u)
            rings.append([bm_v for bm_v in [b2.verts.new(c + side * math.cos(2 * math.pi * k / 6) * rad + up2 * math.sin(2 * math.pi * k / 6) * rad) for k in range(6)]])
        for a, b in zip(rings, rings[1:]):
            for k in range(6):
                b2.faces.new((a[k], a[(k + 1) % 6], b[(k + 1) % 6], b[k]))
        b2.faces.new(rings[0][::-1])
        end = base + axis * L
        for k in range(int(tail.get('fan', 7))):
            ang = (k / max(int(tail.get('fan', 7)) - 1, 1) - 0.5) * math.radians(tail.get('spread', 75))
            dd = (axis * math.cos(ang) + side * math.sin(ang) + Vector((0, 0.15, 0.1)) * float(tail.get('flare', 0.4))).normalized()
            blade(b2, end - axis * 0.01, dd, up2.cross(dd) if abs(up2.cross(dd).length) > 0.1 else side, rng.uniform(*tail.get('fan_len', [0.05, 0.09])), float(tail.get('fan_w', 0.02)), curl=0.008)
        extra.append((name + '_tail', b2, tail.get('sheet', style['sheet'])))
    bun = style.get('bun_ball')
    if bun:
        b3 = bmesh.new()
        c0, _ = surf(sk, float(bun.get('theta', 180)), float(bun['z']), 0.0)
        c0 = c0 + Vector((0, float(bun.get('back', 0.03)), 0))
        R = float(bun.get('radius', 0.05))
        prof = [(-1.0, 0.0), (-0.7, 0.62), (-0.2, 0.95), (0.3, 1.0), (0.75, 0.7), (1.0, 0.0)]
        ringsb = []
        for u, rad in prof[1:-1]:
            ringsb.append([b3.verts.new(c0 + Vector((math.cos(2 * math.pi * k / 10) * R * rad, math.sin(2 * math.pi * k / 10) * R * rad * 0.8, u * R * 0.8))) for k in range(10)])
        bot = b3.verts.new(c0 + Vector((0, 0, -R * 0.8)))
        top = b3.verts.new(c0 + Vector((0, 0, R * 0.85)))
        for k in range(10):
            b3.faces.new((ringsb[0][k], ringsb[0][(k + 1) % 10], bot)[::-1])
            b3.faces.new((ringsb[-1][k], ringsb[-1][(k + 1) % 10], top))
        for a, b in zip(ringsb, ringsb[1:]):
            for k in range(10):
                b3.faces.new((a[k], a[(k + 1) % 10], b[(k + 1) % 10], b[k]))
        # the braid: a band of alternating diamonds round its belly
        for k in range(14):
            ang = 2 * math.pi * k / 14
            q = c0 + Vector((math.cos(ang) * R * 1.0, math.sin(ang) * R * 0.82, 0.0))
            dd = Vector((-math.sin(ang), math.cos(ang), 0)).normalized()
            blade(b3, q + Vector((0, 0, (-1) ** k * 0.008)), dd, Vector((0, 0, 1)), R * 0.5, R * 0.34, curl=0.006, belly=0.8)
        extra.append((name + '_bun', b3, style['sheet']))
    for lk in style.get('locks', []):
        b4 = bmesh.new()
        p, nrm = surf(sk, float(lk['theta']), float(lk['z']), float(style.get('off', 0.007)) + 0.003)
        t = Vector((math.cos(math.radians(lk['theta'])), math.sin(math.radians(lk['theta'])), 0))
        blade(b4, p, Vector((0, 0, -1)) * 0.9 + nrm * 0.18, t, float(lk['len']), float(lk['w']), curl=0.01, belly=0.5)
        extra.append((name + '_lock', b4, lk.get('sheet', style['sheet'])))
    for fl in style.get('flowers', []):
        b5 = bmesh.new()
        c, nrm = surf(sk, float(fl['theta']), float(fl['z']), float(style.get('off', 0.007)) + 0.018)
        for k in range(5):
            a = 2 * math.pi * k / 5
            side = Vector((math.cos(a), 0, math.sin(a)))
            blade(b5, c, side * 1.0 + nrm * 0.35, side.cross(nrm).normalized(), float(fl.get('r', 0.02)), float(fl.get('r', 0.02)) * 0.8, curl=0.003, belly=0.8)
        extra.append((name + '_flower', b5, fl.get('sheet', 'washi_crimson')))
    return bm, extra


def hood(ctx, sk, style, rnd, name):
    """A cowl: the shell's rings widened, a peaked back, pleats below the jaw, a skirt over the shoulders, a knot at the throat."""
    rng = random.Random(int(style.get('seed', 3)))
    c = style['cowl']
    off = float(c.get('off', 0.02))
    rings, apex = _rings(sk)
    bm = bmesh.new()
    z0, z1, hw = style['window']
    skirt = c.get('skirt', [])                         # [z, rx, ry, cy] rings below the shell's neck: the drape over the shoulders
    seq = [tuple(s) for s in skirt] + [r for r in rings if r[0] >= float(style['z_lo'])]
    seq = sorted(seq, key=lambda r: r[0])
    vs = []
    for ri, (z, rx, ry, cy) in enumerate(seq):
        row = []
        sk_ = 1.0 if z > rings[0][0] else 0.0
        for i in range(N):
            t = 2 * math.pi * i / N
            pl = float(c.get('pleat', 0.006)) * (1 if i % 2 else -1) * (0.0 if sk_ else 1.0) * rng.uniform(0.6, 1.2)
            extra_r = off if z > rings[0][0] else 0.0
            rxx, ryy = rx + extra_r + pl, ry + extra_r + pl
            # the back of the cowl is fuller and the lower edge hangs lower at the back
            back = 0.5 * (1 - math.cos(t)) if z < 1.52 else 0.0
            zz = z - back * float(c.get('back_drop', 0.025)) * (1 if sk_ == 0.0 else 0)
            row.append(bm.verts.new((rxx * math.sin(t), cy - ryy * math.cos(t) + back * 0.01, zz)))
        vs.append(row)
    ap = bm.verts.new((apex[0], apex[1] + float(c.get('peak_back', 0.05)), apex[2] + float(c.get('peak_up', 0.035))))
    quads = []
    for a, b in zip(vs, vs[1:]):
        for i in range(N):
            quads.append((a[i], a[(i + 1) % N], b[(i + 1) % N], b[i]))
    for i in range(N):
        quads.append((vs[-1][i], vs[-1][(i + 1) % N], ap))
    cyr = rings[3][3]
    for q in quads:
        cc = sum((v.co for v in q), q[0].co * 0) / len(q)
        zc, hz = (z0 + z1) / 2, (z1 - z0) / 2
        if cc.y < cyr - 0.02 and ((cc.x / hw) ** 2 + ((cc.z - zc) / hz) ** 2) < 1.0:
            continue                                  # the face opening: an arch, not a letter-box
        try:
            bm.faces.new(q)
        except ValueError:
            pass
    extra = []
    if c.get('knot'):
        kb = bmesh.new()
        kz = float(c.get('knot_z', 1.43))
        p, nrm = surf(sk, 0.0, kz, 0.0)
        p = Vector((0, p.y - float(c.get('knot_out', 0.075)), kz))
        for s in (-1, 1):                             # two loops
            blade(kb, p, Vector((s * 0.8, -0.2, 0.25)), Vector((0, 0, 1)), 0.05, 0.028, curl=0.006, belly=0.9)
        for s in (-1, 1):                             # two tails
            blade(kb, p, Vector((s * 0.25, -0.12, -1.0)), Vector((1, 0, 0)), 0.085, 0.022, curl=0.008, belly=0.6)
        extra.append((name + '_knot', kb, c.get('knot_sheet', style['sheet'])))
    return bm, extra
