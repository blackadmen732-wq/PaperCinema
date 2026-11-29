"""Fit the sword grip: find the handle line in the palm and the finger angles that close round it.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/hand_fit.py -- [--write] [--tsuka 0.0165,0.0128] [--xg -0.075]

The hand is solved as geometry (the real faceted pieces on their joint empties), not by eye: for every finger
segment the distance from its vertices to the handle (an ellipse tube, the tsuka of blender/props/katana_real.py)
is read, and the angles are searched until each phalange lies ON the handle (gap ~0) and nothing is inside it.
Result: library/hands.json  grip_socket (axis angle psi, grip point in the palm, handle ellipse) and
states['sword-grip'], plus a per-finger report in mm. The fit is done on the RIGHT hand; the left is its mirror
(the same joint frames, y/z angles x side), proved by blender/bench/hand_arm_bench.py.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402
import hand_base as HB        # noqa: E402

arg, flag = MB.arg, MB.flag
RY, RZ = [float(x) for x in arg('tsuka', '0.0165,0.0128').split(',')]
XG = float(arg('xg', -0.075))                     # where on the handle (from the guard) the hand's grip point sits
LT = float(arg('handle', 0.27))
FING = HB.FINGERS


def mside(sg):
    return Matrix(((0, -sg, 0), (-1, 0, 0), (0, 0, -1)))      # columns l, p, d -> joint frame, see hand_base.Frame


class Fit:
    def __init__(self, side='r'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', 'hand-test.json'))
        self.ch = MB.build(rec, pose='neutral')
        self.rig = self.ch['rig']
        self.J = self.rig.J
        self.s = side
        self.sg = -1 if side == 'r' else 1
        self.parts = {}
        for ob in self.ch['objects']:
            n = ob.get('pc_part', '')
            if n.startswith('hand_') and n.endswith('_' + side.upper()):
                self.parts[n[5:-2]] = ob
        self.verts = {k: [v.co.copy() for v in o.data.vertices] for k, o in self.parts.items()}
        self.base = dict(MB.BASE)
        self.set_state(HB.resolve('open'))
        self.Jinv = self.J[side + 'H'].matrix_world.inverted()

    def set_state(self, st):
        HB.apply(self.J, self.s, self.sg, st)
        bpy.context.view_layer.update()

    def handle_frame(self, psi, lg, pg, dg=0.045):
        sg = self.sg
        M = mside(sg)
        a = math.radians(psi)
        xl, yl = Vector((math.sin(a), 0, math.cos(a))), Vector((math.cos(a), 0, -math.sin(a)))
        zl = Vector((0, -sg, 0)) if False else None
        x, y = M @ xl, M @ yl
        z = x.cross(y)
        R = Matrix((x, y, z)).transposed()
        G = M @ Vector((lg, pg, dg))
        t = G - R @ Vector((XG, 0, 0))
        return R, t

    def dists(self, key, R, t):
        """Distance from every vertex of a piece to the handle surface (+ outside, - inside), in the joint frame."""
        ob = self.parts[key]
        W = self.Jinv @ ob.matrix_world
        Rt = R.transposed()
        out = []
        for v in self.verts[key]:
            p = Rt @ ((W @ v) - t)
            if p.x < -LT + 0.012 or p.x > -0.014:
                continue
            rho = math.hypot(p.y, p.z)
            th = math.atan2(p.z, p.y)
            s = 1.0 / math.sqrt((math.cos(th) / RY) ** 2 + (math.sin(th) / RZ) ** 2)
            out.append(rho - s)
        return out

    def seg_cost(self, key, R, t, w=1.0, contact=True):
        d = self.dists(key, R, t)
        if not d:
            return 0.0 if not contact else 4e-4 * w
        pen = max(0.0, -min(d) - 0.0004)
        gap = max(0.0, min(d)) if contact else 0.0
        return w * (gap * gap * 1.0 + pen * pen * 40.0)

    def finger_cost(self, i, R, t):
        c = 0.0
        for k, w in ((0, 1.0), (1, 1.0), (2, 0.6)):
            c += self.seg_cost(f'finger_{FING[i]}_{k}', R, t, w)
        return c

    def thumb_cost(self, R, t):
        return (self.seg_cost('thumb_0', R, t, 0.3, contact=False) + self.seg_cost('thumb_1', R, t, 1.0)
                + self.seg_cost('thumb_2', R, t, 0.8))

    # ---- a pattern search over one group of angles
    def search(self, getc, setx, x0, lo, hi, step=10.0, tol=0.4):
        x = list(x0)
        setx(x)
        best = getc()
        s = step
        while s > tol:
            moved = False
            for k in range(len(x)):
                for sgn in (1, -1):
                    y = list(x)
                    y[k] = max(lo[k], min(hi[k], y[k] + sgn * s))
                    if y[k] == x[k]:
                        continue
                    setx(y)
                    c = getc()
                    if c < best - 1e-12:
                        best, x, moved = c, y, True
            if not moved:
                s *= 0.5
        setx(x)
        return x, best

    def solve_fingers(self, R, t, start, fan=(0, 0, 0, 0)):
        out, total = {}, 0.0
        for i, f in enumerate(FING):
            st0 = start[f]

            def setx(x, i=i):
                self._x = x
                e = HB.euler_for(self.sg, {**start_full(start), f: [x[0], x[1], x[2], x[3]]})
                for suf in ('a', 'b', 'c'):
                    self.J[f'{self.s}F{i}{suf}'].rotation_euler = e[f'F{i}{suf}']
                bpy.context.view_layer.update()
            x, c = self.search(lambda i=i: self.finger_cost(i, R, t), setx, [fan[i], st0[1], st0[2], st0[3]], [fan[i], 0, 0, 0], [fan[i], 100, 115, 85])
            out[f] = [round(v, 1) for v in x]
            total += c
        return out, total

    def solve_thumb(self, R, t, start):
        st0 = [v for j in start['thumb'] for v in j]

        def setx(x):
            th = [x[0:3], x[3:6], x[6:9]]
            e = HB.euler_for(self.sg, {**start_full(start), 'thumb': th})
            for k in range(3):
                self.J[f'{self.s}Th{k}'].rotation_euler = e[f'Th{k}']
            bpy.context.view_layer.update()
        lo = [-70, -15, -70, -20, -10, -20, -20, -10, -20]
        hi = [45, 70, 70, 20, 75, 20, 20, 80, 20]
        import random
        rnd = random.Random(5)
        x, c = self.search(lambda: self.thumb_cost(R, t), setx, st0, lo, hi, step=12.0)
        for _ in range(40):
            s0 = [rnd.uniform(a, b) for a, b in zip(lo, hi)]
            x2, c2 = self.search(lambda: self.thumb_cost(R, t), setx, s0, lo, hi, step=14.0)
            if c2 < c:
                x, c = x2, c2
        setx(x)
        return [[round(v, 1) for v in x[0:3]], [round(v, 1) for v in x[3:6]], [round(v, 1) for v in x[6:9]]], c


def start_full(st):
    return {k: v for k, v in st.items()}


def main():
    F = Fit('r')
    start = HB.resolve('relaxed')
    best = None
    for psi in (52.0, 60.0, 66.0, 72.0, 78.0):
        for lg in (-0.044, -0.036, -0.028, -0.020, -0.012, -0.004):
            for pg in (0.026, 0.030, 0.036, 0.042):
              for f0 in (-8.0, 0.0, 8.0, 16.0):
                for f1 in (-5.0, 0.0, 5.0):
                    R, t = F.handle_frame(psi, lg, pg)
                    fan = [f0 + f1 * (i - 1.5) for i in range(4)]
                    fing, cf = F.solve_fingers(R, t, start, fan)
                    pal = F.seg_cost('palm', R, t, 0.5)
                    cost = cf + pal
                    if best is None or cost < best[0]:
                        best = (cost, psi, lg, pg, fing)
                        print(f'psi {psi:.0f} lg {lg:+.3f} pg {pg:.3f} fan {f0},{f1} cost {cost:.3e}', flush=True)
    cost, psi, lg, pg, fing = best
    print('BEST', best, flush=True)
    R, t = F.handle_frame(psi, lg, pg)
    st = dict(start)
    st.update(fing)
    thumb, ct = F.solve_thumb(R, t, st)
    st['thumb'] = thumb
    F.set_state(st)
    rep = {}
    for i, f in enumerate(FING):
        rep[f] = [round(min(F.dists(f'finger_{f}_{k}', R, t) or [9]) * 1000, 1) for k in range(3)]
    rep['thumb'] = [round(min(F.dists(f'thumb_{k}', R, t) or [9]) * 1000, 1) for k in range(3)]
    rep['palm'] = round(min(F.dists('palm', R, t) or [9]) * 1000, 1)
    print('GAP/PEN mm (min vertex distance per piece; + = gap, - = inside):', json.dumps(rep), flush=True)
    if flag('write'):
        p = os.path.join(MB.REPO, 'library', 'hands.json')
        D = json.load(open(p))
        D['states']['sword-grip'] = {'note': 'solved by blender/character/hand_fit.py against the tsuka ellipse', **{f: st[f] for f in FING}, 'thumb': st['thumb']}
        D['grip_socket'] = {'note': 'where the palm holds a handle, in the hand frame (l toward thumb, p palm side, d down the fingers): the handle line passes through `point`, running along `axis` (blade direction); psi = its angle from d toward l. Sword frame in the hand: x = axis, y = (cos psi, -sin psi) in (l, d), z = x cross y. The sword\'s own mount is tsuka.grip_x (guard-relative, default -0.075).',
                            'point': [lg, pg, 0.045], 'psi_deg': psi, 'axis': [round(math.sin(math.radians(psi)), 4), 0.0, round(math.cos(math.radians(psi)), 4)],
                            'grip_x': XG, 'tsuka_radii': [RY, RZ], 'fit_gap_mm': rep}
        json.dump(D, open(p, 'w'), indent=1)
        print('wrote library/hands.json')


main()
