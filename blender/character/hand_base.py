"""ONE paper hand, varied by data (library/hands.json): palm volume, 4 fingers x 3 segments, thumb = base + 2.

Why rigid pieces on joint empties and not finger bones: paper does not stretch. A skinned finger smears its
facets at a bend; a rigid segment keeps its creases and folds at the joint like a real origami finger. Every
segment is a closed faceted prism on its own empty (rig.J['lF1b'] ...), a child of the hand joint, so the bake
that already records and replays EVERY rig.J entry (production_bake.py) carries the fingers with no new code,
and scrubbing backward is exact. Skinned bones would need key_bones() for 30 more bones per actor.

Local hand frame (data file): l toward the thumb, p toward the palm side, d down the fingers, origin at the wrist
joint. world = socket + (-side*p, -l, -d)  (side +1 left, -1 right; the thumb is forward, -Y, on both).
"""
import json
import math
import os

import bmesh
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
_DATA = None

HEX = [(1.0, 0.0), (0.55, 1.0), (-0.55, 1.0), (-1.0, 0.0), (-0.55, -1.0), (0.55, -1.0)]
# ten sides: flats plus a ridge down the middle of the palm side and of the back, so the palm folds instead of lying flat
OCT = [(1.0, 0.35), (0.6, 0.95), (0.0, 1.22), (-0.6, 0.95), (-1.0, 0.35), (-1.0, -0.35), (-0.6, -0.95), (0.0, -1.15), (0.6, -0.95), (1.0, -0.35)]


def data():
    global _DATA
    if _DATA is None:
        with open(os.path.join(REPO, 'library', 'hands.json')) as fh:
            _DATA = json.load(fh)
    return _DATA


def variant(name):
    d = data()
    v = dict(d['variants']['standard'])
    v.update(d['variants'].get(name or 'standard', {}))
    return v


class Frame:
    """local (l, p, d) -> world, for one side, at one socket."""

    def __init__(self, socket, side):
        self.S, self.sg = Vector(socket), side

    def __call__(self, l, p, d):
        return Vector((self.S.x - self.sg * p, self.S.y - l, self.S.z - d))


def _ring(F, c, a1, a2, hw, ht, shape=HEX, hw2=None):
    """A ring of `shape` around local point c; a1 = width axis, a2 = thickness axis (local vectors)."""
    out = []
    for u, v in shape:
        w = hw if (hw2 is None or u >= 0) else hw2
        q = c + a1 * (u * w) + a2 * (v * ht)
        out.append(F(*q))
    return out


def _bridge(bm, rings, cap_first=True, cap_last=True):
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vs[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    if cap_first:
        bm.faces.new(vs[0][::-1])
    if cap_last:
        bm.faces.new(vs[-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return bm


def _segment(F, A, e, a1, a2, L, hw, ht, taper, knuckle, tip=False):
    """One finger segment: starts at the joint A, runs L along e. A bulged start ring (the folded knuckle) and
    an overlap past the next joint keep the joint closed while it bends."""
    r = []
    kn = 1.0 + 0.16 * knuckle
    prof = [(-0.0035, 0.78 * kn), (0.0, kn), (0.38 * L, 1.0), (L, taper)]
    prof.append((L + (0.0045 if tip else 0.0035), 0.50 if tip else 0.78 * taper))
    for s, k in prof:
        r.append(_ring(F, A + e * s, a1, a2, hw * k, ht * k))
    return _bridge(bmesh.new(), r)


def _basis(e, pref=Vector((0, 1, 0))):
    """Width axis a1 and thickness axis a2 for a segment running along e (local coordinates)."""
    a2 = (pref - e * pref.dot(e)).normalized()
    a1 = a2.cross(e).normalized()
    return a1, a2


FINGERS = ('index', 'middle', 'ring', 'pinky')


def joint_names(side_letter):
    n = []
    for i in range(4):
        n += [f'{side_letter}F{i}{s}' for s in 'abc']
    n += [f'{side_letter}Th{k}' for k in range(3)]
    return n


def build(F, V):
    """Everything the hand is: [(piece name, joint suffix, bmesh, material tag)] and the joints it needs
    [(suffix, parent suffix or None, rest world position)]. F = Frame, V = variant dict."""
    D = data()
    sc, fl, pw, kn, tp = V['scale'], V['finger_len'], V['palm_w'], V['knuckle'], V['taper']
    pieces, joints = [], []
    # ---- the palm: wrist mount + volume, one closed octagonal tube
    rings = []
    ey, ex = Vector((1, 0, 0)), Vector((0, 1, 0))      # a1 = across (l), a2 = thickness (p)
    for i, (d, hwT, hwP, htp, htb) in enumerate(D['palm']):
        mount = d < D['mount']['d'][1] + 1e-9
        w = 1.0 if mount else pw
        s = 1.0 if mount else sc
        # thickness: palm side and back differ, so build the ring with the palm side from htp, the back from htb
        pts = []
        for u, v in OCT:
            q = Vector((u * (hwT if u >= 0 else hwP) * w * (s if not mount else 1.0),
                        v * (htp if v >= 0 else htb) * s, d * (1.0 if d < 0 else sc)))
            pts.append(F(*q))
        rings.append(pts)
    bm = _bridge(bmesh.new(), rings)
    pieces.append(('palm', None, bm, 'hand'))
    kd = D['knuckle_d'] * sc
    # ---- fingers: 3 rigid segments each, every one on its own joint
    for i, name in enumerate(D['finger_order']):
        fd = D['fingers'][name]
        l = fd['l'] * pw * sc
        A = Vector((l, 0.0, kd))
        e = Vector((0, 0, 1))
        a1, a2 = _basis(e)
        a1 = Vector((1, 0, 0))
        hw, ht = fd['hw'] * sc, fd['ht'] * sc
        for k, s in enumerate('abc'):
            L = fd['len'][k] * fl * sc
            suf = f'F{i}{s}'
            joints.append((suf, f'F{i}{"abc"[k - 1]}' if k else None, F(*A)))
            seg = _segment(F, A, e, a1, a2, L, hw, ht, tp, kn, tip=(k == 2))
            pieces.append((f'finger_{name}_{k}', suf, seg, 'hand'))
            A = A + e * L
            hw, ht = hw * tp, ht * tp
    # ---- thumb: the base (metacarpal, rotates across the palm) + two phalanges
    T = D['thumb']
    B = Vector((T['base'][0] * pw * sc, T['base'][1] * sc, T['base'][2] * sc))
    ang = math.radians(T['dir_deg'])
    e = Vector((math.sin(ang), T['lift'], math.cos(ang))).normalized()
    a1, a2 = _basis(e)
    hw, ht = T['hw'] * sc, T['ht'] * sc
    for k in range(3):
        L = T['len'][k] * fl * sc
        suf = f'Th{k}'
        joints.append((suf, f'Th{k - 1}' if k else None, F(*B)))
        seg = _segment(F, B, e, a1, a2, L, hw, ht, tp, kn, tip=(k == 2))
        pieces.append((f'thumb_{k}', suf, seg, 'hand'))
        B = B + e * L
        hw, ht = hw * tp, ht * tp
    return pieces, joints


def build_cuff(F, V, cuff_cfg=None):
    """The recessed paper cuff: a short tube anchored to the FOREARM (joint T), reaching from inside the sleeve end
    to below the wrist pivot, necking in toward the hand so the join never shows. Returns a bmesh in world rest."""
    D = data()
    cfg = dict(D['cuff'])
    cfg.update(cuff_cfg or {})
    rings = []
    weights = []
    for d, r, *w in cfg['rings']:
        rings.append([F(u * r * 1.0, v * r * 0.84, d) for u, v in OCT])
        weights += [w[0] if w else 0.0] * len(OCT)
    cfg['weights'] = weights
    bm = bmesh.new()
    vs = [[bm.verts.new(p) for p in r] for r in rings]
    n = len(vs[0])
    for a, b in zip(vs, vs[1:]):
        for i in range(n):
            j = (i + 1) % n
            bm.faces.new((a[i], a[j], b[j], b[i]))
    return bm, cfg


# ----------------------------------------------------------------------------- states (data -> joint angles)
def _lerp(a, b, t):
    return [x + (y - x) * t for x, y in zip(a, b)]


def resolve(spec):
    """A state spec -> {'index': [splay, a, b, c], ..., 'thumb': [[..],[..],[..]]} in degrees.
    spec: a state name | a number 0-1 (open -> fist) | {'state': name, 'curl': {finger: 0-1, 'thumb': 0-1, 'all': 0-1}}
    A per-finger curl override replaces that finger's pose by open + curl * (fist - open)."""
    S = data()['states']
    base = 'relaxed'
    over = {}
    if isinstance(spec, dict):
        base = spec.get('state', base)
        over = spec.get('curl', {}) or {}
    elif isinstance(spec, (int, float)):
        v = float(spec)
        if v < 0:                      # -1 = automatic: the base is relaxed (the sword code overrides it while holding)
            base = 'relaxed'
        elif v > 1.5:                  # 2 = the sword grip
            base = 'sword-grip'
        else:
            base, over = None, {'all': v}
    elif isinstance(spec, str):
        base = spec
    if base is None:
        st = {k: list(map(list, v)) if k == 'thumb' else list(v) for k, v in S['open'].items() if k != 'note'}
    else:
        if base not in S or base == 'note':
            raise KeyError(f'unknown hand state {base!r}; have {[k for k in S if k != "note"]}')
        st = {k: ([list(x) for x in v] if k == 'thumb' else list(v)) for k, v in S[base].items() if k != 'note'}
    O, Fi = S['open'], S['fist']
    if 'all' in over:
        for f in FINGERS + ('thumb',):
            over.setdefault(f, over['all'])
    for f, c in over.items():
        if f == 'all':
            continue
        c = max(0.0, min(1.0, float(c)))
        if f == 'thumb':
            st['thumb'] = [_lerp(O['thumb'][k], Fi['thumb'][k], c) for k in range(3)]
        elif f in FINGERS:
            st[f] = _lerp(O[f], Fi[f], c)
    return st


def blend_states(a, b, t):
    """Blend two resolved states (a -> b at t in 0-1)."""
    t = max(0.0, min(1.0, t))
    out = {}
    for f in FINGERS:
        out[f] = _lerp(a[f], b[f], t)
    out['thumb'] = [_lerp(a['thumb'][k], b['thumb'][k], t) for k in range(3)]
    return out


def euler_for(side, st):
    """{suffix: (ex, ey, ez)} radians for the joints in 'ZYX' mode (R = Rx Ry Rz). Curl is about the knuckle line
    (Y), toward the palm: +curl is -x for the left hand and +x for the right, so y-angles multiply by `side`;
    splay (about the palm normal, X) toward the thumb is -phi on both hands."""
    r = math.radians
    out = {}
    for i, f in enumerate(FINGERS):
        sp, a, b, c = st[f]
        out[f'F{i}a'] = (-r(sp), r(a) * side, 0.0)
        out[f'F{i}b'] = (0.0, r(b) * side, 0.0)
        out[f'F{i}c'] = (0.0, r(c) * side, 0.0)
    for k in range(3):
        adduct, curl, roll = st['thumb'][k]
        out[f'Th{k}'] = (-r(adduct), r(curl) * side, r(roll) * side)
    return out


def apply(J, side_letter, side, spec):
    """Pose one hand's finger empties (J = rig.J) from a state spec. Joints a rig lacks are skipped."""
    st = spec if (isinstance(spec, dict) and 'thumb' in spec and 'index' in spec) else resolve(spec)
    for suf, ang in euler_for(side, st).items():
        e = J.get(side_letter + suf)
        if e is not None:
            e.rotation_euler = ang
    return st


# ----------------------------------------------------------------------------- the grip mount (palm <-> handle)
def mside(side):
    """Hand-local (l, p, d) -> joint frame (world-aligned at rest), for side +1 (left) / -1 (right)."""
    return Matrix(((0, -side, 0), (-1, 0, 0), (0, 0, -1)))


def holder(side, grip_x=None):
    """The sword's frame (guard at x = 0, blade +x, edge -y) expressed in the hand JOINT's frame, from the fitted grip
    socket in library/hands.json: sword_world = hand_joint_world @ holder(side, grip_x). The handle line passes
    through the palm's grip point; grip_x is where on the handle (metres from the guard, negative) that point sits
    (front hand -0.075, rear hand about -0.19). The same mount serves both hands: the joint frames are world-aligned
    on both sides, so the left palm lands on the far side of the handle automatically."""
    g = data()['grip_socket']
    xg = g.get('grip_x', -0.075) if grip_x is None else grip_x
    a = math.radians(g['psi_deg'])
    M = mside(side)
    x, y = M @ Vector((math.sin(a), 0, math.cos(a))), M @ Vector((math.cos(a), 0, -math.sin(a)))
    R = Matrix((x, y, x.cross(y))).transposed()
    G = M @ Vector(g['point'])
    H = R.to_4x4()
    H.translation = G - R @ Vector((xg, 0, 0))
    return H
