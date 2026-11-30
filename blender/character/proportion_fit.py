"""PROPORTION FIT: size the parts of a built character from its canon (docs/PROPORTIONS.md, library/proportions.json).

`measure(objs, DG())` reads the character's own widths and lengths; `judge` compares them with the canon in head units;
`fit(objs, recipe)` scales the MESH of the parts that are outside the canon (about their socket, never the object scale,
so the washi fibre stays world-size) and reports what it did. modular_builder.build calls `fit` after the parts are
placed and before they are bound; tools/proportion_check.py calls `measure` + `judge` on the finished character.

A recipe names its canon: "canon": "heavy", optional "canon_overrides": {"neck_w": [0.4, 0.6]},
and may switch the fit off with "canon_fit": false (the check still judges it).
"""
import json
import math
import os

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
import part_registry as reg   # noqa: E402

CANONS = json.load(open(os.path.join(REPO, 'library', 'proportions.json')))
CAP = (0.60, 1.35)            # one part is never rescaled by more than this: a wrong canon must not wreck a part
MARGIN = 0.06                 # land this far inside the limit, not on it


def canon_for(recipe):
    name = recipe.get('canon', CANONS.get('default', 'hero'))
    c = json.loads(json.dumps(CANONS['canons'][name]))
    for k, v in (recipe.get('canon_overrides') or {}).items():
        (c['rules'] if k in c['rules'] else c['units'])[k] = v        # a design choice, named in the recipe
    c['name'] = name
    c['rig_stature'] = CANONS['rig_stature']
    return c


# ----------------------------------------------------------------------------- geometry
def world_verts(ob, dg=None):
    if dg is not None:
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        M = ev.matrix_world
        out = [M @ v.co for v in me.vertices]
        ev.to_mesh_clear()
        return out
    M = ob.matrix_world
    return [M @ v.co for v in ob.data.vertices]


def band(vs, z0, z1):
    return [v for v in vs if z0 <= v.z <= z1]


def xw(vs):
    return (max(v.x for v in vs) - min(v.x for v in vs)) if vs else 0.0


def yw(vs):
    return (max(v.y for v in vs) - min(v.y for v in vs)) if vs else 0.0


def zr(vs):
    return (min(v.z for v in vs), max(v.z for v in vs)) if vs else (0.0, 0.0)


def oriented(vs):
    """(long, short) side of the smallest ground-plane rectangle round the points: a foot turned out is still a foot."""
    best = None
    for a in range(0, 180, 5):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        us = [v.x * c + v.y * s for v in vs]
        ws = [-v.x * s + v.y * c for v in vs]
        L, W = max(us) - min(us), max(ws) - min(ws)
        if best is None or L * W < best[0]:
            best = (L * W, max(L, W), min(L, W))
    return (best[1], best[2]) if best else (0.0, 0.0)


# ----------------------------------------------------------------------------- measurement
def slot_of(ob):
    key = ob.get('pc_recipe')
    return reg.PARTS[key]['slot'] if key in reg.PARTS else None


def side_of(ob):
    sock = ob.get('pc_socket', '')
    return sock[-1] if sock[-2:] in ('.L', '.R') else 'C'


def collect(objs, dg=None):
    parts = {}
    for ob in objs:
        if ob.type != 'MESH' or slot_of(ob) is None:
            continue
        vs = world_verts(ob, dg)
        if vs:
            parts.setdefault(slot_of(ob), {}).setdefault(side_of(ob), []).extend(vs)
    return parts


def allv(P, slot, side=None):
    d = P.get(slot, {})
    return list(d.get(side, [])) if side else [v for s in d.values() for v in s]


def measure(objs, dg=None):
    """-> (measures in metres, joints, parts). Works on the placed (rest) or the posed character."""
    P = collect(objs, dg)
    M, J = {}, []
    head = allv(P, 'face')
    hz0, hz1 = zr(head)
    M['head_h'] = hz1 - hz0
    M['head_w'] = xw(band(head, hz0 + 0.45 * M['head_h'], hz0 + 0.65 * M['head_h']))
    M['jaw_w'] = xw(band(head, hz0 + 0.15 * M['head_h'], hz0 + 0.30 * M['head_h']))
    neck = allv(P, 'neck')
    nz0, nz1 = zr(neck)
    M['neck_w'] = max((xw(band(neck, z, z + 0.02)) for z in [nz0 + i * 0.01 for i in range(max(1, int((nz1 - nz0) / 0.01)))]),
                      default=0.0)
    M['neck_len'] = nz1 - nz0
    torso = allv(P, 'torso')
    tz0, tz1 = zr(torso)
    M['shoulder_w'] = xw(band(torso, 1.30, 1.42))
    M['chest_d'] = yw(band(torso, 1.14, 1.22))
    M['waist_w'] = xw(band(torso, 0.95, 1.00)) if tz0 < 0.95 else xw(band(allv(P, 'obi') or torso, 0.93, 1.0))
    L = allv(P, 'sleeve_upper', 'L') or allv(P, 'sleeve_hanging', 'L')
    M['upper_arm_w'] = xw(band([v for v in L if v.x > 0.1], 1.22, 1.30))
    fa = allv(P, 'forearm', 'L') or allv(P, 'forearm')
    M['wrist_w'] = xw(band([v for v in fa if v.x > 0], 0.80, 0.90)) if fa else 0.0
    hand = allv(P, 'hand', 'L') or allv(P, 'hand')
    M['hand_w'] = xw(hand) if hand else 0.0
    leg = [v for v in allv(P, 'thigh') + allv(P, 'shin') if v.x > 0.0]
    M['thigh_w'] = xw(band(leg, 0.46, 0.54)) if leg else 0.0
    M['ankle_w'] = xw(band(leg, 0.14, 0.22)) if leg else 0.0
    ft = [v for v in allv(P, 'foot') if v.x > 0.0]
    M['foot_len'], M['foot_w'] = oriented(ft) if ft else (0.0, 0.0)
    pairs = [('neck|head', 'neck', 'face', None), ('torso|neck', 'torso', 'neck', None),
             ('sleeve|forearm', 'sleeve_upper', 'forearm', 'L'), ('forearm|hand', 'forearm', 'hand', 'L'),
             ('leg|foot', 'shin', 'foot', 'L')]
    for nm, a, b, sd in pairs:
        A = allv(P, a, sd) if sd else allv(P, a)
        B = allv(P, b, sd) if sd else allv(P, b)
        if A and B:
            a0, a1 = zr(A)
            b0, b1 = zr(B)
            J.append(dict(name=nm, a=a, b=b, overlap=min(a1, b1) - max(a0, b0)))
    return M, J, P


def judge(M, J, canon):
    """Rows (name, metres, head units, lo, hi, status). Head unit H = rig stature / canon heads."""
    H = canon['rig_stature'] / canon['heads']
    rows = []
    for k, v in canon['units'].items():
        if k in M and M[k] > 0 and isinstance(v, list):
            m = M[k] / H
            rows.append(dict(name=k, m=M[k], h=m, lo=v[0], hi=v[1], status='ok' if v[0] <= m <= v[1] else 'FAIL'))
    R = canon['rules']
    d = lambda a, b: M[a] / max(M[b], 1e-6) if M.get(a, 0) > 0 and M.get(b, 0) > 0 else None
    rel = [('neck/jaw', d('neck_w', 'jaw_w'), 0, R['neck_max_of_jaw']),
           ('neck/head', d('neck_w', 'head_w'), R['neck_min_of_head'], 9),
           ('neck/shoulder', d('neck_w', 'shoulder_w'), 0, R['neck_max_of_shoulder']),
           ('head/shoulder', d('head_w', 'shoulder_w'), R['head_min_of_shoulder'], R['head_max_of_shoulder']),
           ('wrist/upperarm', d('wrist_w', 'upper_arm_w'), R['wrist_min_of_arm'], R['wrist_max_of_arm']),
           ('hand/wrist', d('hand_w', 'wrist_w'), 0, R['hand_max_of_wrist']),
           ('foot/head', d('foot_len', 'head_h'), R['foot_min_of_head'], R['foot_max_of_head'])]
    for n, v, lo, hi in rel:
        if v is not None:
            rows.append(dict(name=n, m=v, h=v, lo=lo, hi=hi, status='ok' if lo <= v <= hi else 'FAIL'))
    for j in J:
        if j['overlap'] < -R['gap_max']:
            rows.append(dict(name='joint ' + j['name'], m=j['overlap'], h=j['overlap'] / H, lo=-R['gap_max'], hi=9, status='FAIL'))
    return rows, H


# ----------------------------------------------------------------------------- the fit
def _scale(ob, mat_world_about, sx, sy, sz):
    """Scale an object's MESH about a world point (axes x, y, z in world), object transform untouched."""
    p = mat_world_about
    M = Matrix.Translation(p) @ Matrix.Diagonal((sx, sy, sz, 1.0)) @ Matrix.Translation(-p)
    ob.data.transform(ob.matrix_world.inverted() @ M @ ob.matrix_world)
    ob.data.update()


def _taper_scale(ob, axis, f, z_full, z_fit):
    """Scale a mesh across (x, y about a vertical world axis) by a factor that runs from 1 at height z_full down to f at
    z_fit and below: a forearm keeps its width at the elbow, where it meets the sleeve, and is slimmed at the wrist.
    (A uniform x0.6 opened a 5.0 cm gap between the upper sleeve and the forearm at neutral: ronin-reference, and the
    eight characters built on it, failed the validator's joint_gap, 30 Nov.)"""
    Mw = ob.matrix_world
    Mi = Mw.inverted()
    span = max(1e-6, z_full - z_fit)
    for v in ob.data.vertices:
        w = Mw @ v.co
        t = max(0.0, min(1.0, (z_full - w.z) / span))
        k = 1.0 + (f - 1.0) * t
        v.co = Mi @ Vector((axis.x + (w.x - axis.x) * k, axis.y + (w.y - axis.y) * k, w.z))
    ob.data.update()


def _factor(v, lo, hi):
    """How much to scale v to be inside [lo, hi] with a margin; 1.0 when it already is."""
    if v <= 0:
        return 1.0
    if v > hi * 0.98:                     # trigger a little early: the check measures the POSED body, the fit the rest one
        return hi * (1 - MARGIN) / v
    if v < lo:
        return lo * (1 + MARGIN) / v
    return 1.0


def _cap(f):
    return max(CAP[0], min(CAP[1], f))


def DG():
    bpy.context.view_layer.update()
    return bpy.context.evaluated_depsgraph_get()


def fit(objs, recipe):
    """Scale the parts that are outside the canon. Returns report lines. Idempotent: a character already inside
    its canon is not touched."""
    if recipe.get('canon_fit', True) is False:
        return ['[fit] canon_fit off']
    canon = canon_for(recipe)
    U, R = canon['units'], canon['rules']
    H = canon['rig_stature'] / canon['heads']
    out = []
    for _pass in range(2):
        out += _fit_once(objs, recipe, canon, U, R, H)
    done = [l for l in out if 'inside' not in l]
    return done or ['[fit] already inside the canon']


def _fit_once(objs, recipe, canon, U, R, H):
    out = []
    by = lambda slot: [o for o in objs if o.type == 'MESH' and slot_of(o) == slot]
    bpy.context.view_layer.update()

    # 1. the head: uniform, about the chin (the neck's top), so the face socket does not move
    heads = by('face')
    if heads:
        M, _, P = measure(objs, DG())
        wmax = min(U['head_w'][1], R['head_max_of_shoulder'] * M['shoulder_w'] / H) if M['shoulder_w'] else U['head_w'][1]
        wlo = min(U['head_w'][0], wmax)
        fh = max(0.85, _cap(_factor(M['head_h'] / H, *U['head_h'])))                 # height: shrink at most 15%
        fxy = _cap(min(_factor(M['head_w'] / H, wlo, wmax), _factor(M['jaw_w'] / H, *U['jaw_w'])
                       if M['jaw_w'] else 1.0))                                       # width: a flared head is squeezed
        if fxy >= 1 and fh >= 1:
            fxy = fh = max(fxy, fh)
        elif fxy >= 1:
            fxy = 1.0
        if abs(fxy - 1) > 0.005 or abs(fh - 1) > 0.005:
            hv = allv(P, 'face')
            z0 = min(v.z for v in hv)
            low = [v for v in hv if v.z < z0 + 0.03]
            pivot = Vector((sum(v.x for v in low) / len(low), sum(v.y for v in low) / len(low), z0))
            for o in heads + by('hair'):
                _scale(o, pivot, fxy, fxy, fh)
            out.append(f'[fit] head x{fxy:.3f} across, x{fh:.3f} high (was width {M["head_w"]/H:.2f} H, height {M["head_h"]/H:.2f} H)')

    # 2. the neck column and the collar that wraps it: width only, about the neck's axis
    necks = by('neck')
    if necks:
        M, _, P = measure(objs, DG())
        lo = max(U['neck_w'][0], R['neck_min_of_head'] * M['head_w'] / H)
        hi = min(U['neck_w'][1], R['neck_max_of_jaw'] * M['jaw_w'] / H if M['jaw_w'] else 9)
        hi = max(hi, lo)
        f = _cap(_factor(M['neck_w'] / H, lo, hi))
        if abs(f - 1) > 0.005:
            nv = allv(P, 'neck')
            axis = Vector((sum(v.x for v in nv) / len(nv), sum(v.y for v in nv) / len(nv), 0))
            for o in necks + by('collar'):
                _scale(o, axis, f, f, 1.0)
            out.append(f'[fit] neck and collar x{f:.3f} across (neck {M["neck_w"]/H:.2f} H, wanted {lo:.2f}-{hi:.2f})')

    # 3. the forearm shell may not be wider than its sleeve (the wrist cuff taller than the arm it comes out of)
    fas = by('forearm')
    if fas and (by('sleeve_upper') or by('sleeve_hanging')):
        M, _, P = measure(objs, DG())
        top = R['wrist_max_of_arm']
        if M['upper_arm_w'] > 0 and M['wrist_w'] / M['upper_arm_w'] > top * 0.98:
            f = _cap(top * (1 - MARGIN) * M['upper_arm_w'] / M['wrist_w'])
            for side in ('L', 'R'):
                fv = allv(P, 'forearm', side)
                if not fv:
                    continue
                axis = Vector((sum(v.x for v in fv) / len(fv), sum(v.y for v in fv) / len(fv), 0))
                # TAPERED: full width at the forearm's top (the elbow, under the upper sleeve), the fit from the wrist band
                # (0.90 m at rest, where the canon measures the wrist) down; the hand takes the wrist's factor
                z_top = max(v.z for v in fv)
                for o in [o for o in fas if side_of(o) == side]:
                    _taper_scale(o, axis, f, z_top, 0.90)
                for o in [o for o in by('hand') if side_of(o) == side]:
                    _scale(o, axis, f, f, 1.0)
            out.append(f'[fit] forearm (tapered from the elbow) and hand x{f:.3f} across (wrist {M["wrist_w"]/M["upper_arm_w"]:.2f} of the upper arm)')

    # 4. the feet: uniform about the ankle socket
    feet = by('foot')
    if feet:
        M, _, P = measure(objs, DG())
        f = _factor(M['foot_len'] / H, *U['foot_len'])             # the length is the canon; the width follows its shape
        f = _cap(f)
        if abs(f - 1) > 0.005:
            for o in feet:
                sock = reg.SOCKETS.get(o.get('pc_socket'))
                pv = Vector(sock['pos']) if sock else Vector((0, 0, 0.02))
                _scale(o, pv, f, f, f)
            out.append(f'[fit] feet x{f:.3f} (length {M["foot_len"]/H:.2f} H, width {M["foot_w"]/H:.2f} H)')
    bpy.context.view_layer.update()
    return out
