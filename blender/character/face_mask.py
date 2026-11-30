"""FACE MASK: the doll's face as a WRAP MASK cut from a generated head (Mark, 30 Nov: "the face itself should cover the whole
thing ... we can do much better"). Not a plate: the front half of a sculpted head (musashi_head_t1, kojiro_head_t1, ...:
library/ai-parts.json), brow to chin and round to the ears and under the jaw, keeping its sculpt, its sheets and its
printed paint, fitted onto the doll shell so that its cut edge is a clean SEAM RING lying on the shell.

    recipe:  "mask": "musashi_head_t1", "expressions": ["calm","fierce","pain",...]   (blender/character/modular_builder.py)

EXPRESSIONS ARE SHAPE KEYS on that one mask (library/face-expressions.json "mask" blocks): brows, lids, cheeks, mouth and
jaw are moved by smooth fields; the seam ring is pinned (weight 0 at the seam, full only 6 rings in), so the join never
moves in any key. face_plate.set_face switches the keys in ONE step on a frame (constant interpolation, one key at 1.0).
The printed eyes and brows follow their vertices, so a squeezed lid squeezes the drawing with it.
"""
import json
import math
import os
from collections import deque

import bmesh
import bpy
import numpy as np
from mathutils import Vector

import face_plate as FP

SKIN = ('natural', 'bleached', 'skin', 'paper')


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3 - 2 * t)


def _skin(m):
    n = (m.name if m else '').lower()
    return any(k in n for k in SKIN) and 'sumi' not in n


def _components(bm):
    seen, comps = set(), []
    for f in bm.faces:
        if f in seen:
            continue
        comp, st = [], [f]
        seen.add(f)
        while st:
            g = st.pop()
            comp.append(g)
            for e in g.edges:
                for h in e.link_faces:
                    if h not in seen:
                        seen.add(h)
                        st.append(h)
        comps.append(comp)
    return comps


def _ink_faces(ob, bm, img_path):
    """3D z of every face whose printed-ink pixel is dark: where the brows, eyes and lips are on this head."""
    img = bpy.data.images.load(img_path, check_existing=True)
    w, h = img.size
    arr = np.array(img.pixels[:], dtype=np.float32).reshape(h, w, 4)[..., 0]
    uvl = bm.loops.layers.uv.active
    out = []
    for f in bm.faces:
        uv = sum((Vector(lp[uvl].uv) for lp in f.loops), Vector((0, 0))) / len(f.loops)
        x, y = int(max(0, min(w - 1, uv.x * (w - 1)))), int(max(0, min(h - 1, uv.y * (h - 1))))
        if arr[y, x] > 0.5:
            out.append(f.calc_center_median())
    return out


def build_part(ctx, P, rnd):
    """The wrap mask on the doll shell: `head` = a generated head part id."""
    import part_registry as reg
    spec = reg.PARTS[P['head']]
    d = dict(spec['defaults'])
    ob = spec['fn'](ctx, d, rnd)                                  # the whole generated head, painted like in the duel
    me = ob.data
    skin_idx = {i for i, m in enumerate(me.materials) if _skin(m)}
    bm = bmesh.new()
    bm.from_mesh(me)
    uvl = bm.loops.layers.uv.active
    zs = [v.co.z for v in bm.verts]
    bottom = min(zs)
    sk = FP.measure_head(ctx)
    sock = sk['socket']
    chin_z, brow_z = sock['chin_z'], sock['brow_z']
    eye_t, top_t = sock['eye_z'], brow_z + float(P.get('above_brow', 0.045))
    # --- which faces are the mask: everything in front of the ears (any class: sideburns become cheek), above the neck, below the
    # brow. The features are found from the printed ink first (eyes + brows = the upper cluster, lips = the lower one).
    mid = [v.co for v in bm.verts if 1.58 <= v.co.z <= 1.68]
    cxh = sum(c.x for c in mid) / len(mid)
    cyh = sum(c.y for c in mid) / len(mid)
    zcut = bottom + float(P.get('neck_cut', 0.012))
    ear = math.radians(float(P.get('ear_deg', 104)))

    def theta(c):
        return math.atan2(c.x - cxh, cyh - c.y)
    inkz = []
    ipath = os.path.join(FP.REPO, d['prepared'], 'ink.png')
    if os.path.exists(ipath):
        pts = _ink_faces(ob, bm, ipath)
        inkz = sorted(c.z for c in pts if abs(theta(c)) < math.radians(60) and zcut + 0.01 < c.z < zcut + 0.17)
    if len(inkz) >= 6:
        gaps = sorted(range(len(inkz) - 1), key=lambda i: inkz[i + 1] - inkz[i], reverse=True)
        cut = inkz[gaps[0]] + (inkz[gaps[0] + 1] - inkz[gaps[0]]) / 2
        up = [z for z in inkz if z > cut]
        lo_ = [z for z in inkz if z <= cut]
        eye_s = sum(up) / len(up) - 0.004
        mouth_s = sum(lo_) / len(lo_)
    else:
        eye_s = zcut + 0.10
        mouth_s = zcut + 0.035
    ztop_src = eye_s + float(P.get('above_eye', 0.052))
    skin0 = next(iter(skin_idx))
    keep = set()
    central = sorted(math.hypot(f.calc_center_median().x - cxh, f.calc_center_median().y - cyh) for f in bm.faces
                     if f.material_index in skin_idx and abs(theta(f.calc_center_median())) < math.radians(35)
                     and zcut <= f.calc_center_median().z <= ztop_src)
    r_med = central[len(central) // 2] if central else 0.1
    r_max = r_med * float(P.get('hair_radius', 1.12))     # a hair VOLUME standing off the skull is not mask
    for f in bm.faces:
        c = f.calc_center_median()
        if abs(theta(c)) < ear and zcut <= c.z <= ztop_src and math.hypot(c.x - cxh, c.y - cyh) <= r_max:
            keep.add(f)
            if f.material_index not in skin_idx:
                f.material_index = skin0                 # a sideburn / brow-hair facet becomes cheek: the mask is skin
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in keep], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    comps = _components(bm)
    big = set(max(comps, key=len))
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in big], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    zlo = min(v.co.z for v in bm.verts)
    zhi = max(v.co.z for v in bm.verts)
    mouth_t = chin_z + 0.34 * (eye_t - chin_z)

    def fz(z):                                          # piecewise-linear z map: chin, mouth, eyes, top
        pts = [(zlo, chin_z), (mouth_s, mouth_t), (eye_s, eye_t), (zhi, top_t)]
        for (a, b), (a2, b2) in zip(pts, pts[1:]):
            if z <= a2:
                return b + (z - a) / max(a2 - a, 1e-6) * (b2 - b)
        return pts[-1][1]
    # --- the sculpt as RELIEF: polar coordinates about the source skull's axis; relief = how far a vertex sits outside the
    # local smooth surface of the mask (the nose, the brow ridge, the lips, the cheekbones, the sockets as negative relief)
    bm.verts.ensure_lookup_table()
    pol = []
    for v in bm.verts:
        x, y, z = v.co
        th = math.atan2(x - cxh, cyh - y)
        pol.append((th, math.hypot(x - cxh, y - cyh), z))
    rs = [p_[1] for p_ in pol]
    for _ in range(int(P.get('smooth_iters', 40))):
        rs = [(rs[i] + sum(rs[o.index] for o in (e.other_vert(v) for e in v.link_edges))) / (1 + len(v.link_edges))
              for i, v in enumerate(bm.verts)]
    boundary = {v for e in bm.edges if e.is_boundary for v in e.verts}
    dist = {v: 0 for v in boundary}
    dq = deque(boundary)
    while dq:
        v = dq.popleft()
        for e in v.link_edges:
            o = e.other_vert(v)
            if o not in dist:
                dist[o] = dist[v] + 1
                dq.append(o)
    seam_off = float(P.get('seam_off', 0.0035))
    dscale = float(P.get('depth', 0.75))
    for i, v in enumerate(bm.verts):
        th, r, z = pol[i]
        zt = fz(z)
        rx, ry, cy = FP._shell_at(sock, zt)
        relief = (r - rs[i])
        d_ = dist.get(v, 99)
        relief *= smooth(d_ / 3.0)                      # the seam ring lies ON the shell; the sculpt grows out from it
        surf = Vector((rx * math.sin(th), cy - ry * math.cos(th), zt))
        n = Vector((math.sin(th) / rx, -math.cos(th) / ry, 0.0)).normalized()
        v.co = surf + n * (seam_off + relief * dscale + 0.0015 * min(d_, 3))
    bm.normal_update()
    # --- back to the object, with shape keys for the expressions
    bm.to_mesh(me)
    me.update()
    base = [v.co.copy() for v in me.vertices]
    me.shade_flat()
    bm.verts.ensure_lookup_table()
    ring = {i: min(dist.get(bm.verts[i], 99), 99) for i in range(len(bm.verts))}
    sk_basis = ob.shape_key_add(name='calm', from_mix=False)
    exprs = FP.expressions()
    keys = list(P.get('expressions') or ['calm'])
    wire = {}
    for name in keys:
        if name == 'calm':
            continue
        spec_m = (exprs.get(name) or {}).get('mask')
        if not spec_m:
            continue
        kb = ob.shape_key_add(name=name, from_mix=False)
        for i, v in enumerate(me.vertices):
            pin = smooth(ring.get(i, 99) / 6.0)                # 0 on the seam ring, 1 six rings in: the join never moves
            kb.data[i].co = _deform(base[i], spec_m, pin, eye_t, mouth_t, chin_z)
        wire[name] = len(kb.data)
    bm.free()
    ob['pc_face'] = P['head']
    ob['pc_face_keys'] = json.dumps(['calm'] + [k for k in keys if k != 'calm' and k in wire])
    ob['pc_open'] = 1
    ob.name = 'facemask_' + P['head'] + ctx.suffix
    return ob


def _g(x, s):
    return math.exp(-(x / s) ** 2)


def _deform(p, m, pin, eye_z, mouth_z, chin_z):
    """The shape key of one expression: smooth fields on the mask, scaled by `pin`. Units: metres, x right, z up."""
    x, y, z = p
    ax = abs(x)
    s = 1.0 if x >= 0 else -1.0
    dx = dy = dz = 0.0
    # brows: a band above the eye line, |x| out to ~0.065; inner end = x -> 0
    wb = _g(z - (eye_z + 0.022), 0.014) * smooth((0.075 - ax) / 0.03) * smooth((ax - 0.004) / 0.012)
    inner = 1.0 - min(ax / 0.06, 1.0)
    dz += wb * (float(m.get('brow_dy', 0.0)) + float(m.get('brow_tilt', 0.0)) * (inner - 0.4))
    dx += -s * wb * float(m.get('brow_in', 0.0))
    # lids: squash the eye band toward the eye line (open 1 = as sculpted, 0 = shut, >1 wider)
    op = float(m.get('lid_open', 1.0))
    wl = _g(z - eye_z, 0.011) * smooth((0.06 - ax) / 0.02) * smooth((ax - 0.012) / 0.01)
    dz += (op - 1.0) * (z - eye_z) * wl
    # cheeks rise (a squeezed or smiling face)
    wc = _g(z - (eye_z - 0.026), 0.016) * smooth((0.07 - ax) / 0.03)
    dz += wc * float(m.get('cheek_up', 0.0))
    # mouth: corners, an opening (the lower lip and jaw go down), a jaw drop
    wm = _g(z - mouth_z, 0.010) * smooth((0.05 - ax) / 0.02)
    dz += wm * float(m.get('mouth_corner', 0.0)) * (ax / 0.04 - 0.4)
    wj = smooth((mouth_z + 0.004 - z) / 0.018) * smooth((0.085 - ax) / 0.04)
    dz -= wj * float(m.get('jaw_drop', 0.0)) * smooth((z - chin_z + 0.003) / 0.016 + 0.2)
    dz -= wm * float(m.get('mouth_open', 0.0)) * (1.0 if z < mouth_z else 0.0)
    dy -= wb * float(m.get('brow_out', 0.0))
    return Vector((x + dx * pin, y + dy * pin, z + dz * pin))
