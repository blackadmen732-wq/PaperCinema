"""MAGNETS TEST: one stitch (sleeve opening -> cuff) + one rivet (cuff on the forearm shell) on a 2 s baked test.

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  $B -b -P blender/bench/magnets_test.py -- --magnets 0 --out output/m/before     # no magnets
  $B -b -P blender/bench/magnets_test.py -- --magnets 1 --out output/m/after      # stitch + rivet
  $B -b -P blender/bench/magnets_test.py -- --replay output/m/after               # a NEW process, frames out of order

The test (24 fps, 48 steps): arms hang -> overhead guard (jodan) with the forearm twisting -> a fast cut (6 frames,
twist reversing) -> settle. Keyed exactly like production_bake.apply (empties + deform bones, every frame).
Per frame AND per half frame (sub-frame), left and right apart, it measures:
  gap    the sleeve's edge ring against its paired cuff ring (mm: mean, max)
  pen    the deepest the sleeve's ring + falloff vertices sit INSIDE the forearm shell (mm)
  stretch the worst edge of the sleeve's falloff band against its rest length (ratio; the price of the stitch)
  wrist  the wrist cuff's mean radial distance to the forearm axis (mm; a rivet keeps it constant)
Replay: loads output/m/<tag>.blend, evaluates the frames in a shuffled order, compares to the dump (0.1 mm).
"""
import json
import math
import os
import random
import sys

import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, 'blender', 'character'))
sys.path.insert(0, os.path.join(REPO, 'blender', 'world'))
ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
sys.argv = [sys.argv[0], '--']                                    # modular_builder reads its own argv
import modular_builder as MB  # noqa: E402
import magnets as MG  # noqa: E402


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


OUT = os.path.join(REPO, arg('out', arg('replay', 'output/m/test')))
os.makedirs(os.path.dirname(OUT), exist_ok=True)
FPS, STEPS = 24, 48
KEYS = [(0, 'hang', 0.0), (10, 'hang', 0.0), (24, 'jodan', 1.2), (30, 'shomen-strike', -1.0), (40, 'shomen-strike', 0.0),
        (48, 'shomen-strike', 0.0)]
SIDES = (('R', 'r'), ('L', 'l'))


def pose_at(f):
    P = MB.POSES
    for (f0, n0, t0), (f1, n1, t1) in zip(KEYS, KEYS[1:]):
        if f0 <= f <= f1:
            u = 0 if f1 == f0 else (f - f0) / (f1 - f0)
            u = u * u * (3 - 2 * u)
            a = dict(MB.BASE); a.update(P.get(n0, {}) if n0 != 'hang' else {})
            b = dict(MB.BASE); b.update(P.get(n1, {}) if n1 != 'hang' else {})
            p = {k: a[k] + (b[k] - a[k]) * u for k in MB.BASE if isinstance(a[k], (int, float)) and isinstance(b[k], (int, float))}
            tw = t0 + (t1 - t0) * u
            p['rfy'], p['lfy'] = tw, -tw
            return p


def evaluated(ob, dg):
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    arr = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('co', arr)
    M = np.array(e.matrix_world)
    a = arr.reshape(-1, 3) @ M[:3, :3].T + M[:3, 3]
    nm = np.empty(len(me.vertices) * 3)
    me.vertices.foreach_get('normal', nm)
    e.to_mesh_clear()
    return a


def eval_at(f, sub=0.0):
    bpy.context.scene.frame_set(int(f), subframe=sub)
    return bpy.context.evaluated_depsgraph_get()


# ----------------------------------------------------------------------------- build
def build(magnets):
    r = MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', 'ronin-ai.json'))
    o = MB.build(r, pose='standing', name='MG')
    rig = o['rig']
    rig.pose(pose_at(0))
    bpy.context.view_layer.update()
    by = {ob.name: ob for ob in o['objects']}
    info = {}
    for S, s in SIDES:
        sl = by[f'ronin_sleeve_{S}_MG']
        fa = by[f'forearm_{S}_MG']
        J = o['joints']
        a, b = J[s + 'T'].matrix_world.translation.copy(), J[s + 'H'].matrix_world.translation.copy()
        L = (b - a).length
        ax = (b - a) / L
        M = sl.matrix_world
        co = evaluated(sl, bpy.context.evaluated_depsgraph_get())     # the SKINNED sleeve at the first pose
        t = (co - np.array(a)) @ np.array(ax) / L
        tmax = float(np.percentile(t, 99.5))
        ring_t, fall_t = 0.06, float(arg('fall', '0.28'))
        ring = [i for i in range(len(co)) if t[i] >= tmax - ring_t]
        # order the ring round the forearm axis
        u0 = Vector((0, 0, 1)) - ax * ax.z
        u0.normalize(); u1 = ax.cross(u0)
        ang = {i: math.atan2((Vector(co[i]) - a).dot(u1), (Vector(co[i]) - a).dot(u0)) for i in ring}
        ring.sort(key=lambda i: ang[i])
        pair = {v: k for k, v in enumerate(ring)}
        fall = [i for i in range(len(co)) if tmax - ring_t - fall_t <= t[i] < tmax - ring_t]
        rp = co[ring]
        near = {}
        for i in fall:
            dd = np.linalg.norm(rp - co[i], axis=1)
            ks = np.argsort(dd)[:MG.K]
            ww = 1.0 / np.maximum(dd[ks], 0.005) ** 2
            ww /= ww.sum()
            near[i] = [(ring[int(k)], float(x)) for k, x in zip(ks, ww)]
        fw = {}
        for i in fall:
            x = (t[i] - (tmax - ring_t - fall_t)) / fall_t
            fw[i] = x * x * (3 - 2 * x)
        info[S] = dict(ring=ring, fall=fall, n_ring=len(ring), tmax=tmax, ax=list(ax), L=L)
        coll = o['collection']
        cuff = MG.make_cuff(f'cuff_{S}_MG', [Vector(co[i]) for i in ring], ax, 0.05, coll)
        fp0 = evaluated(fa, bpy.context.evaluated_depsgraph_get())
        cs = [Vector(fp0[5 * k:5 * k + 5].mean(0)) for k in range(3)]       # the shell's three rings
        rs = [float(np.linalg.norm(fp0[5 * k:5 * k + 5] - np.array(cs[k]), axis=1).mean()) for k in range(3)]
        fax = (cs[2] - cs[0]).normalized()
        w0 = Vector(cs[1]).lerp(cs[2], 0.6)
        wr_r = 1.12 * (rs[1] + (rs[2] - rs[1]) * 0.6)
        v0 = fax.cross(Vector((1, 0, 0))).normalized(); v1 = fax.cross(v0)
        wr = [w0 + (v0 * math.cos(k * math.tau / 12) + v1 * math.sin(k * math.tau / 12)) * wr_r for k in range(12)]
        info[S]['wrist_r0_mm'] = wr_r * 1000
        wrist = MG.make_cuff(f'wrist_{S}_MG', wr, fax, 0.03, coll)
        for c in (cuff, wrist):
            if magnets:
                MG.rivet(c, fa)
            else:                                                 # BEFORE: the cuffs ride the bone only
                c.parent = o['joints'][s + 'T']
                c.matrix_parent_inverse = o['joints'][s + 'T'].matrix_world.inverted()
        if magnets:                                               # the stitch comes after the armature modifier
            MG.stitch(sl, cuff, ring, pair, fall, fw, near)
        info[S]['cuff'], info[S]['wrist'] = cuff.name, wrist.name
    return o, info


# ----------------------------------------------------------------------------- bake
def bake(o):
    rig = o['rig']
    for f in range(STEPS + 1):
        rig.pose(pose_at(f))
        bpy.context.view_layer.update()
        rig.sync_bones()
        for n, e in rig.J.items():
            e.keyframe_insert('location', frame=f + 1)
            e.keyframe_insert('rotation_euler', frame=f + 1)
        rig.key_bones(f + 1)
    bpy.context.scene.frame_start, bpy.context.scene.frame_end = 1, STEPS + 1


# ----------------------------------------------------------------------------- measure
def measure(o, info, frames):
    by = {ob.name: ob for ob in bpy.data.objects}
    rest = {}
    rows, dump = [], {}
    for fr in frames:
        f, sub = fr
        dg = eval_at(f, sub)
        for S, s in SIDES:
            I = info[S]
            sl = by[f'ronin_sleeve_{S}_MG']
            fa = by[f'forearm_{S}_MG']
            sp = evaluated(sl, dg)
            fp = evaluated(fa, dg)
            ring, fall = I['ring'], I['fall']
            cp = evaluated(by[I['cuff']], dg)
            top = cp[:len(ring)]
            gap = np.linalg.norm(sp[ring] - top, axis=1)
            wp = evaluated(by[I['wrist']], dg)
            # the reference ring: its rest position carried by the forearm's own frame (the forearm shell's 3 rings)
            rows.append(dict(f=f, sub=sub, side=S))
            row = rows[-1]
            # wrist ring radius about the forearm's axis (rivet check)
            ax = (fp[10:15].mean(0) - fp[0:5].mean(0))
            ax /= np.linalg.norm(ax)
            axc = fp[0:5].mean(0)
            if True:
                c0 = wp.mean(0)
                rr = wp - c0
                rr -= np.outer(rr @ ax, ax)
                row['wrist_r_mm'] = float(np.linalg.norm(rr, axis=1).mean() * 1000)
                row['gap_mean_mm'] = float(gap.mean() * 1000)
                row['gap_max_mm'] = float(gap.max() * 1000)
            # penetration of the sleeve's ring + falloff into the forearm shell (BVH nearest + side)
            me = bpy.data.meshes.new('t')
            me.from_pydata(fp.tolist(), [], [tuple(p.vertices) for p in fa.data.polygons])
            bvh = BVHTree.FromPolygons([tuple(v) for v in fp.tolist()], [tuple(p.vertices) for p in fa.data.polygons])
            bpy.data.meshes.remove(me)
            vs = ring + fall
            pen = 0.0
            sgn = []
            for i in vs:
                loc, nrm, idx, d = bvh.find_nearest(Vector(sp[i]))
                if loc is None:
                    continue
                sgn.append((Vector(sp[i]) - loc).dot(nrm) * 1.0)
            if 'sgn0' not in I and sgn:
                I['sgn0'] = 1.0 if np.median(sgn) >= 0 else -1.0
            if sgn:
                pen = max(0.0, max(-I.get('sgn0', 1.0) * x for x in sgn))
            row['pen_mm'] = pen * 1000
            # stretch of the sleeve's band edges vs the first measured frame
            if 'edges' not in I:
                bm = bmesh.new(); bm.from_mesh(sl.data)
                vset = set(vs)
                I['edges'] = [(e.verts[0].index, e.verts[1].index) for e in bm.edges
                              if e.verts[0].index in vset and e.verts[1].index in vset]
                bm.free()
                I['edge0'] = None
            E = np.array(I['edges'])
            el = np.linalg.norm(sp[E[:, 0]] - sp[E[:, 1]], axis=1)
            if I['edge0'] is None:
                I['edge0'] = el
                I['edge_ok'] = el >= 0.004                          # only edges 4 mm or longer at rest
                I['pen0'] = pen
            row['stretch_max'] = float((el[I['edge_ok']] / I['edge0'][I['edge_ok']]).max())
            row['pen_over_rest_mm'] = max(0.0, pen - I['pen0']) * 1000
            key = f'{S}_{f}_{sub}'
            dump[key] = np.concatenate([sp[ring + fall].ravel()] + [cp.ravel(), wp.ravel()])
    return rows, dump


def summarise(rows):
    out = {}
    for S, _ in SIDES:
        rs = [r for r in rows if r['side'] == S]
        out[S] = {k: dict(max=max(r[k] for r in rs if k in r), mean=sum(r[k] for r in rs if k in r) / max(1, sum(1 for r in rs if k in r)))
                  for k in ('gap_mean_mm', 'gap_max_mm', 'pen_mm', 'pen_over_rest_mm', 'stretch_max', 'wrist_r_mm') if any(k in r for r in rs)}
    return out


def frames_all():
    fr = []
    for f in range(1, STEPS + 2):
        fr.append((f, 0.0))
        if f <= STEPS:
            fr.append((f, 0.5))
    return fr


def main():
    if arg('replay'):
        bpy.ops.wm.open_mainfile(filepath=OUT + '.blend')
        meta = json.load(open(OUT + '.json'))
        ref = np.load(OUT + '.npz')
        info = meta['info']
        for S in info:
            info[S]['edge0'] = None
        fr = frames_all()
        random.Random(7).shuffle(fr)
        rows, dump = measure(None, info, fr)
        worst = 0.0
        for k in ref.files:
            worst = max(worst, float(np.abs(ref[k] - dump[k]).max()))
        print(f'REPLAY {len(fr)} evals in shuffled order, a fresh process: worst vertex difference {worst*1000:.4f} mm')
        sys.exit(0 if worst < 1e-4 else 1)
    magnets = int(arg('magnets', '1'))
    o, info = build(magnets)
    bake(o)
    rows, dump = measure(o, info, frames_all())
    for S in info:
        for k_ in ('edges', 'edge0', 'edge_ok', 'pen0', 'sgn0'):
            info[S].pop(k_, None)
    s = summarise(rows)
    print('SUMMARY', json.dumps(s, indent=1))
    json.dump(dict(rows=rows, summary=s, info=info), open(OUT + '.json', 'w'))
    np.savez(OUT + '.npz', **dump)
    bpy.ops.wm.save_as_mainfile(filepath=OUT + '.blend')


main()
