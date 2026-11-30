"""CLOTH MEASURE: how deep does each sleeve and hakama panel go into the body, and does a sleeve hide the face.

Mark's rig review (29 Nov): a raised sleeve covers the face, the arm can pass through the fabric, the hanging panels
must hold through a deep step, a crouch and a turn. The checks in production_bake.py only look at `tamoto_wide`
sleeves and the `hakama_apron`, so a generated sleeve (kojiro_sleeve_R_t1) was never measured. This measures the REAL
meshes, replayed from the bake (the same joints the render keys), on every frame and 4 sub-frames of the fastest moves.

  per panel (sleeve R, sleeve L, hakama R half, hakama L half), every vertex of the deformed paper against the body
  capsules (the person: body_capsules shrink 0.035, plus a foot capsule): the deepest, by body part;
  per sleeve: the share of the face's projected area it covers seen from the FILM's camera (a ray from the camera
  to every sample point of the face; a hit on the sleeve first = hidden), and the sleeve's depth into the head.

Run through film_modular (the scene, the actors and the bake are built there):
  blender -b -P blender/film_modular.py -- --film fight-bench --cloth-measure before [--measure-stills 10]
Writes output/cloth/<film>-<tag>.json (every sample) and prints the table. tools/cloth_qa.py is the pass/fail wrapper.
"""
import json
import math
import os

import bpy
import numpy as np
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

PARTS = ('head', 'chest', 'upperarm', 'forearm', 'thigh', 'shin', 'foot')
EXTRA = ('own-arm', 'arm')                     # arm: the arm's own depth into the body (not charged to the sleeve)
GROUP = {'head': 'head', 'chest': 'chest', 'shoulders': 'chest', 'belly': 'chest', 'hips': 'chest',
         'upperarm': 'upperarm', 'forearm': 'forearm', 'thigh': 'thigh', 'shin': 'shin', 'foot': 'foot'}
FOOT_R = 0.045


def group_of(cap_name):
    return GROUP[cap_name.split('.')[0]]


def classify(objs):
    """{'sleeve.R': [meshes], 'sleeve.L': [...], 'hakama': [...]} from the build's own tags."""
    out = {'sleeve.R': [], 'sleeve.L': [], 'hakama': []}
    for o in objs:
        if o.type != 'MESH':
            continue
        rc, sock = str(o.get('pc_recipe', '')), str(o.get('pc_socket', ''))
        if ('sleeve' in rc or 'tamoto' in rc) and sock.endswith(('.R', '.L')):
            out['sleeve.' + sock[-1]].append(o)
        elif 'hakama' in rc and 'apron' not in rc:
            out['hakama'].append(o)
        elif 'hakama' in rc:
            out['hakama'].append(o)
    return out


def world_verts(dg, ob):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    mw = np.array(ev.matrix_world)
    w = co.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3]
    tris = None
    ev.to_mesh_clear()
    return w


def world_mesh(dg, ob):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    me.calc_loop_triangles()
    n = len(me.vertices)
    co = np.empty(n * 3)
    me.vertices.foreach_get('co', co)
    mw = np.array(ev.matrix_world)
    w = co.reshape(n, 3) @ mw[:3, :3].T + mw[:3, 3]
    tris = [tuple(t.vertices) for t in me.loop_triangles]
    ev.to_mesh_clear()
    return w, tris


def depth_matrix(V, segs):
    """V (n,3) -> (names, D (n, ncap)): how far each vertex is inside each capsule (m; <= 0 = outside)."""
    cols = []
    for name, a, b, r in segs:
        a, b = np.array(a), np.array(b)
        ab = b - a
        t = np.clip(((V - a) @ ab) / max(ab @ ab, 1e-12), 0.0, 1.0)
        cols.append(r - np.linalg.norm(V - (a + t[:, None] * ab), axis=1))
    return [x[0] for x in segs], np.stack(cols, axis=1)


class Measure:
    def __init__(self, rigs, chars, bake, TL, cam, cd, sc, FPS, conv=None):
        self.conv = conv
        import body_capsules as BC
        self.rigs, self.chars, self.bake, self.TL, self.cam, self.cd, self.sc, self.fps = rigs, chars, bake, TL, cam, cd, sc, FPS
        self.caps = {a: BC.BodyCapsules(r, shrink=0.035) for a, r in rigs.items()}
        self.gar = {a: classify(c['objects']) for a, c in chars.items()}
        self.head = {a: next((o for o in c['objects'] if o.type == 'MESH' and 'head' in o.name.lower() and o.get('pc_socket') == 'face'), None)
                     for a, c in chars.items()}
        self.face = {a: self._face_tris(self.head[a]) for a in chars if self.head[a] is not None}
        self.rest = {}
        self.dbg_hits = {}
        self._rest_baseline()

    def _segs(self, aid):
        caps = self.caps[aid].update()
        J = self.rigs[aid].J
        segs = list(caps.segs)
        for sd, nm in (('r', 'R'), ('l', 'L')):
            segs.append(('foot.' + nm, J[sd + 'foot'].matrix_world.translation.copy(), J[sd + 'toe'].matrix_world.translation.copy(), FOOT_R))
        return [(n, np.array(a), np.array(b), r) for n, a, b, r in segs]

    def _panel_sets(self, aid, dg):
        """[(panel, vertices (n,3) world, tris, mask)] - the hakama split into its left and right halves."""
        out = []
        for panel, objs in self.gar[aid].items():
            if not objs:
                continue
            parts = [world_mesh(dg, ob) for ob in objs]
            V = np.vstack([p[0] for p in parts])
            if panel == 'hakama':
                Mi = np.array(self.rigs[aid].J['root'].matrix_world.inverted())
                loc = V @ Mi[:3, :3].T + Mi[:3, 3]
                for pn, mask in (('hakama.L', loc[:, 0] > 0), ('hakama.R', loc[:, 0] <= 0)):
                    out.append((pn, V, parts, mask))
            else:
                out.append((panel, V, parts, np.ones(len(V), bool)))
        return out

    def _rest_baseline(self):
        """The paper at REST (the standing pose) already overlaps the capsules by design: the sleeve is sewn into the
        shoulder, the hakama waist wraps the hips. What counts is how much deeper than at rest a vertex goes."""
        for aid, rig in self.rigs.items():
            rig.pose('standing')
            for e in rig.J.values():
                if 'pc_plate' in e:
                    e.rotation_euler = tuple(e['pc_rest_rot'])
            bpy.context.view_layer.update()
            rig.sync_bones()
            bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            segs = self._segs(aid)
            self.rest[aid] = {}
            for pn, V, parts, mask in self._panel_sets(aid, dg):
                names, D = depth_matrix(V, segs)
                self.rest[aid][pn] = np.maximum(D, 0.0)

    # -- the face: the front-facing triangles of the head mesh, in the head's own (rest) frame
    def _face_tris(self, ob):
        me = ob.data
        me.calc_loop_triangles()
        zs = [v.co.z for v in me.vertices]
        lo, hi = min(zs), max(zs)
        sel = []
        for t in me.loop_triangles:
            n = t.normal
            c = sum((me.vertices[i].co for i in t.vertices), Vector()) / 3.0
            # forward is -Y at rest (three.js +z -> Blender -y); the face is the front, below the crown, above the chin
            if n.y < -0.35 and lo + 0.04 * (hi - lo) < c.z < lo + 0.92 * (hi - lo):
                sel.append((t.vertices[:], t.area))
        return sel

    def pose(self, i, s):
        """Put every actor at bake frame i + s (s in [0, 1)): joints interpolated between frame i and i + 1."""
        for aid, rig in self.rigs.items():
            r = self.bake['actors'].get(aid)
            if not r or i >= len(r['J']) or r['J'][i] is None:
                continue
            A = r['J'][i]
            B = r['J'][i + 1] if (s > 0 and i + 1 < len(r['J']) and r['J'][i + 1] is not None) else A
            for n, a in A.items():
                b = B[n]
                e = rig.J[n]
                e.location = [a[k] + (b[k] - a[k]) * s for k in range(3)]
                e.rotation_euler = [a[3 + k] + (((b[3 + k] - a[3 + k] + math.pi) % (2 * math.pi)) - math.pi) * s for k in range(3)]
        bpy.context.view_layer.update()
        for rig in self.rigs.values():
            rig.sync_bones()
        bpy.context.view_layer.update()

    def camera_at(self, i, s):
        fr = self.TL['frames']
        c = fr[i].get('camera')
        if not c:
            return None
        c2 = fr[i + 1].get('camera') if (s > 0 and i + 1 < len(fr) and not fr[i + 1].get('cut')) else c
        v3, qcam = self.conv
        p0, p1 = v3(c['pos']), v3(c2['pos'])
        q0, q1 = qcam(c['rot']), qcam(c2['rot'])
        return p0.lerp(p1, s), q0.slerp(q1, s), c.get('focal_mm', 40) + (c2.get('focal_mm', 40) - c.get('focal_mm', 40)) * s

    def measure(self, i, s):
        """{actor: {panel: {part: depth m}, 'face': {sleeve.R: share, sleeve.L: share, 'any': share}}} at frame i, sub s."""
        self.pose(i, s)
        dg = bpy.context.evaluated_depsgraph_get()
        cam = self.camera_at(i, s)
        res = {}
        for aid in self.rigs:
            if (self.bake['actors'].get(aid) or {}).get('J', [None] * (i + 1))[i] is None:
                continue
            segs = self._segs(aid)
            out = {}
            sleeve_bvh = {}
            # the ARM's own depth into the body (the bake's arm.R/body check): fabric riding an arm that is itself in
            # the chest is the arm keep-out's business, not the cloth's, so a sleeve is charged only for what it adds
            arm_pen = {}
            J_ = self.rigs[aid].J
            for sd_, nm_ in (('r', 'R'), ('l', 'L')):
                ch_ = [np.array(J_[sd_ + j].matrix_world.translation) for j in ('S', 'E', 'H')]
                worst_ = 0.0
                for (p0, p1), rad in zip(zip(ch_, ch_[1:]), (0.035, 0.03)):
                    for t_ in (0.5, 0.75, 1.0):
                        pt = p0 + (p1 - p0) * t_
                        for cn_, a_, b_, r_ in segs:
                            if cn_.endswith(nm_) and group_of(cn_) in ('upperarm', 'forearm'):
                                continue
                            ab_ = b_ - a_
                            u_ = np.clip(((pt - a_) @ ab_) / max(ab_ @ ab_, 1e-12), 0, 1)
                            worst_ = max(worst_, r_ - np.linalg.norm(pt - (a_ + u_ * ab_)) + rad)
                arm_pen[nm_] = worst_
            for pn, V, parts, mask in self._panel_sets(aid, dg):
                names, D = depth_matrix(V, segs)
                E = D - self.rest[aid][pn]              # deeper than the paper's own rest overlap
                own = pn[-1]
                best = {p: -1.0 for p in PARTS}
                ownd = -1.0
                for k, cn in enumerate(names):
                    g = group_of(cn)
                    d = float(E[mask, k].max())
                    if pn.startswith('sleeve') and cn.endswith('.' + own) and g in ('upperarm', 'forearm'):
                        ownd = max(ownd, d)         # the arm the sleeve is on: fabric inside ITS OWN arm = the arm through the fabric
                        continue
                    if pn.startswith('hakama') and g in ('head', 'chest', 'upperarm', 'forearm'):
                        continue                    # the hakama is cut around the belly; arms are not its business
                    best[g] = max(best[g], d - (arm_pen[own] if pn.startswith('sleeve') and g in ('head', 'chest', 'thigh', 'shin') else 0.0))
                if pn.startswith('sleeve'):
                    best['own-arm'] = ownd
                    best['arm'] = arm_pen[own]
                out[pn] = {k: round(v, 4) for k, v in best.items()}
                if os.environ.get('CM_DEBUG') and max(best.values()) > float(os.environ['CM_DEBUG']):
                    k_ = np.unravel_index(np.argmax(np.where(mask[:, None], E, -9)), E.shape)
                    off = 0
                    for ob_, (w_, t_) in zip(self.gar[aid][pn if pn.startswith('sleeve') else 'hakama'], parts):
                        if off <= k_[0] < off + len(w_):
                            print('[dbg] f%d %s %s %s vtx %d cap %s now %.3f rest %.3f world %s restco %s' % (i + 1, aid, pn, ob_.name, k_[0] - off, names[k_[1]], D[k_], self.rest[aid][pn][k_], tuple(round(x, 3) for x in V[k_[0]]), tuple(round(c, 3) for c in (ob_.matrix_world @ ob_.data.vertices[k_[0] - off].co)) if len(ob_.data.vertices) > k_[0] - off else None))
                        off += len(w_)
                if pn.startswith('sleeve'):
                    vs, pl, off = [], [], 0
                    for w, tris in parts:
                        vs += [Vector(x) for x in w]
                        pl += [tuple(off + k for k in t) for t in tris]
                        off += len(w)
                    sleeve_bvh[pn] = BVHTree.FromPolygons(vs, pl)
                    if os.environ.get('CM_FACEDBG'):
                        self.named = getattr(self, 'named', {})
                        off = 0
                        for ob_, (w_, t_) in zip(self.gar[aid][pn], parts):
                            self.named[(aid, ob_.name)] = BVHTree.FromPolygons([Vector(x) for x in w_], t_)
            face = {'sleeve.R': 0.0, 'sleeve.L': 0.0, 'any': 0.0, 'excess': 0.0}
            if cam is not None and aid in self.face and self.face[aid]:
                face = self._face_cover(aid, dg, cam, sleeve_bvh)
            out['face'] = face
            if os.environ.get('CM_FACEDBG') and face['any'] > 0.3:
                print('[facedbg] f%d %s any %.2f hits %s' % (i + 1, aid, face['any'], {k: round(v, 5) for k, v in self.dbg_hits.items()}))
            self.dbg_hits = {}
            res[aid] = out
        return res

    def _face_cover(self, aid, dg, cam, bvhs):
        ob = self.head[aid]
        ev = ob.evaluated_get(dg)
        me = ev.to_mesh()
        mw = ev.matrix_world
        eye = cam[0]
        tot = 0.0
        hid = {'sleeve.R': 0.0, 'sleeve.L': 0.0, 'any': 0.0, 'excess': 0.0}
        J_ = self.rigs[aid].J
        arm_caps = []
        for sd_ in ('r', 'l'):
            S_, E_, H_ = (J_[sd_ + k].matrix_world.translation.copy() for k in ('S', 'E', 'H'))
            arm_caps += [(S_, E_, 0.036), (E_, H_, 0.026)]
        for k, (vi, area) in enumerate(self.face[aid]):
            if k % 2:                                  # every other triangle: the share, not the count, is the answer
                continue
            vs = [mw @ me.vertices[j].co for j in vi]
            c = (vs[0] + vs[1] + vs[2]) / 3.0
            n = (vs[1] - vs[0]).cross(vs[2] - vs[0])
            if n.length < 1e-12:
                continue
            area_w = n.length / 2.0
            n.normalize()
            d = c - eye
            dist = d.length
            d.normalize()
            facing = -n.dot(d)
            if facing <= 0.05:                         # turned away from the camera: not part of what the audience sees
                continue
            w = area_w * facing
            tot += w
            o = eye
            any_hit = False
            if os.environ.get('CM_FACEDBG'):
                for (a_, on_), bv_ in getattr(self, 'named', {}).items():
                    if a_ == aid and bv_.ray_cast(o, d, max(dist - 0.004, 0.0))[0] is not None:
                        self.dbg_hits[on_] = self.dbg_hits.get(on_, 0) + w
            for pn, bv in bvhs.items():
                hit = bv.ray_cast(o, d, max(dist - 0.004, 0.0))
                if hit[0] is not None:
                    hid[pn] += w
                    any_hit = True
            if any_hit:
                hid['any'] += w
                if not any(seg_dist(o, d, max(dist - 0.004, 0.0), a_, b_) < r_ for a_, b_, r_ in arm_caps):
                    hid['excess'] += w            # hidden by the sleeve and NOT by the bare arm behind it
        ev.to_mesh_clear()
        return {k: (round(v / tot, 4) if tot > 1e-9 else 0.0) for k, v in hid.items()} | {'visible_area_m2': round(tot, 6)}


def seg_dist(p0, d, L, a, b):
    """Smallest distance between the segment p0 + t d (t in [0, L], d unit) and the segment a-b."""
    u, v, w = d * L, b - a, p0 - a
    A, B, C, D, E = u.dot(u), u.dot(v), v.dot(v), u.dot(w), v.dot(w)
    den = A * C - B * B
    s_ = min(1.0, max(0.0, (B * E - C * D) / den)) if den > 1e-12 else 0.0
    t_ = (B * s_ + E) / C if C > 1e-12 else 0.0
    if t_ < 0.0:
        t_, s_ = 0.0, min(1.0, max(0.0, -D / A)) if A > 1e-12 else 0.0
    elif t_ > 1.0:
        t_, s_ = 1.0, min(1.0, max(0.0, (B - D) / A)) if A > 1e-12 else 0.0
    return (w + u * s_ - v * t_).length


def hand_speed(bake, aid):
    """Per bake frame, the faster hand's speed (m/frame) from the recorded capsule ends."""
    segs = bake['actors'][aid]['segs']
    n = len(segs)
    pos = []
    for s in segs:
        d = {x[0]: x for x in s} if s else {}
        pos.append([Vector(d['hand.r'][1]), Vector(d['hand.l'][1])] if 'hand.r' in d else None)
    sp = [0.0] * n
    for i in range(1, n - 1):
        if pos[i - 1] and pos[i + 1]:
            sp[i] = max((pos[i + 1][k] - pos[i - 1][k]).length / 2 for k in (0, 1))
    return sp


def run(ctx):
    """ctx: dict(rigs, chars, bake, TL, cam, cd, sc, FPS, film, tag, out, stills, qa_mode)."""
    M = Measure(ctx['rigs'], ctx['chars'], ctx['bake'], ctx['TL'], ctx['cam'], ctx['cd'], ctx['sc'], ctx['FPS'], conv=ctx['conv'])
    TL, bake = ctx['TL'], ctx['bake']
    n = len(TL['frames'])
    fast = set()
    for aid in ctx['rigs']:
        sp = hand_speed(bake, aid)
        thr = sorted(sp)[int(len(sp) * 0.80)]
        fast |= {i for i, v in enumerate(sp) if v >= thr and v > 0.0}
    samples = []
    if ctx.get('reuse'):                               # --measure-from <json>: render the stills of a measure already made
        samples = json.load(open(ctx['reuse']))['samples']
        n = 0
    for i in range(n):
        subs = (0.0, 0.25, 0.5, 0.75) if i in fast and i + 1 < n and not TL['frames'][i + 1].get('cut') else (0.0,)
        for s in subs:
            r = M.measure(i, s)
            for aid, o in r.items():
                samples.append({'actor': aid, 'frame': i + 1, 'sub': s, **o})
        if i % 100 == 0:
            print('[measure] frame %d/%d, %d samples' % (i + 1, n, len(samples)), flush=True)
    out = ctx['out']
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, '%s-%s.json' % (ctx['film'], ctx['tag']))
    if not ctx.get('reuse'):
      json.dump({'film': ctx['film'], 'tag': ctx['tag'], 'fps': ctx['FPS'], 'fast_frames': len(fast), 'samples': samples}, open(path, 'w'))
    print('[measure] %d samples -> %s' % (len(samples), path))
    for line in table(samples):
        print(line)
    if ctx.get('stills'):
        if ctx.get('at'):                              # --measure-at 150,160,170: those frames, both actors, the film camera
            want = {int(x) for x in str(ctx['at']).split(',')}
            worst = [s for s in samples if s['frame'] in want and s['sub'] == 0.0]
        else:
            worst = pick_worst(samples, ctx['stills'])
        render_stills(M, ctx, worst)
    return samples


def badness(o, pen_tol=0.01, face_tol=0.15):
    pen = 0.0
    for p, v in o.items():
        if p.startswith(('sleeve', 'hakama')):
            pen = max(pen, max(x for k, x in v.items() if k != 'arm'))
    f = o['face']['excess'] if 'face' in o else 0.0
    return max(pen / pen_tol, f / face_tol), pen, f


def pick_worst(samples, k, gap=8):
    """The k worst: k - 3 by depth into the body, 3 by share of the face hidden (so a covered face is never outranked)."""
    pick = []

    def take(key, n):
        for o in sorted(samples, key=lambda o: -key(o)):
            if len([p for p in pick if p['_by'] == key.__name__]) >= n:
                break
            if all(not (p['actor'] == o['actor'] and abs(p['frame'] - o['frame']) < gap) for p in pick):
                pick.append(dict(o, _by=key.__name__))

    def depth(o):
        return badness(o)[1]

    def face(o):
        return o['face']['excess']
    take(face, 3)
    take(depth, k - 3)
    return sorted(pick, key=lambda o: -badness(o)[0])


def table(samples):
    L = []
    L.append('actor    panel       ' + ' '.join('%8s' % p for p in PARTS) + '  own-arm   frames>1cm')
    for aid in sorted({s['actor'] for s in samples}):
        for panel in ('sleeve.R', 'sleeve.L', 'hakama.R', 'hakama.L'):
            rows = [s[panel] for s in samples if s['actor'] == aid and panel in s]
            if not rows:
                continue
            w = {p: max(r.get(p, -1) for r in rows) for p in PARTS + ('own-arm',)}
            bad = len({s['frame'] for s in samples if s['actor'] == aid and panel in s and max(s[panel].values()) > 0.01})
            L.append('%-8s %-10s ' % (aid, panel) + ' '.join('%8.1f' % (max(w[p], -0.0) * 100 if w[p] > 0 else 0.0) for p in PARTS)
                     + '  %7.1f   %d' % (max(w['own-arm'], 0) * 100, bad))
        fr = [s['face'] for s in samples if s['actor'] == aid and 'face' in s]
        if fr:
            L.append('%-8s face hidden by: R max %.0f%% (%d frames >15%%), L max %.0f%% (%d frames >15%%), any max %.0f%%, excess max %.0f%% (%d frames >10%%)' % (
                aid, 100 * max(f['sleeve.R'] for f in fr), len({s['frame'] for s in samples if s['actor'] == aid and s['face']['sleeve.R'] > 0.15}),
                100 * max(f['sleeve.L'] for f in fr), len({s['frame'] for s in samples if s['actor'] == aid and s['face']['sleeve.L'] > 0.15}),
                100 * max(f['any'] for f in fr), 100 * max(f['excess'] for f in fr),
                len({s['frame'] for s in samples if s['actor'] == aid and s['face']['excess'] > 0.10})))
    L.append('face hidden = share of the face\'s visible area (film camera); excess = hidden by the sleeve and not by the bare arm')
    L.append('(cm into the person: capsules of the body under the clothes; frames>1cm counts distinct frames)')
    return L


# ---------------------------------------------------------------- part-colour stills (workbench, flat, no blur)
COL = {'sleeve.R': (0.9, 0.12, 0.12, 1), 'sleeve.L': (0.15, 0.3, 0.95, 1), 'hakama': (0.1, 0.7, 0.2, 1),
       'head': (0.78, 0.62, 0.55, 1), 'face': (1.0, 0.9, 0.1, 1), 'body': (0.62, 0.62, 0.62, 1), 'hand': (0.85, 0.6, 0.35, 1),
       'sword': (0.1, 0.1, 0.1, 1)}


def colour_objects(M):
    bands = [(0.0, 0.0, 0.0, 0.0), (0.18, 0.0, 0.0, 0.0), (0.0, 0.18, 0.0, 0.0), (0.0, 0.0, 0.18, 0.0)]
    made = []
    for aid, ch in M.chars.items():
        g = M.gar[aid]
        tag = {}
        for panel, objs in g.items():
            for k, o in enumerate(objs):
                c = list(COL['hakama' if panel == 'hakama' else panel])
                if '_band' in o.name:
                    sh = 0.85 - 0.12 * int(o.name.rsplit('_band', 1)[1][:1] or 0)
                    c = [x * sh for x in c[:3]] + [1]
                tag[o.name] = tuple(c)
        for o in ch['objects']:
            if o.type != 'MESH':
                continue
            o.color = tag.get(o.name) or (COL['head'] if 'head' in o.name.lower() else COL['hand'] if o.name.startswith('hand') else COL['body'])
            o.hide_render = False
        # the face region, drawn on top as its own object so a still shows what is measured
        h = M.head.get(aid)
        if h is not None and M.face.get(aid):
            me = bpy.data.meshes.new('FACEREG')
            keep = M.face[aid]
            used = sorted({v for vi, _a in keep for v in vi})
            idx = {v: k for k, v in enumerate(used)}
            me.from_pydata([h.data.vertices[v].co.copy() for v in used], [], [tuple(idx[v] for v in vi) for vi, _a in keep])
            fo = bpy.data.objects.new('FACEREG_' + aid, me)
            bpy.context.scene.collection.objects.link(fo)
            fo.parent = h.parent
            fo.matrix_parent_inverse = h.matrix_parent_inverse
            fo.matrix_basis = h.matrix_basis
            fo.color = COL['face']
            made.append(fo)
    return made


def render_stills(M, ctx, worst):
    sc = ctx['sc']
    out = os.path.join(ctx['out'], '%s-%s-stills' % (ctx['film'], ctx['tag']))
    os.makedirs(out, exist_ok=True)
    colour_objects(M)
    sc.render.engine = 'BLENDER_WORKBENCH'
    sh = sc.display.shading
    sh.light, sh.color_type, sh.show_object_outline = 'STUDIO', 'OBJECT', True
    sh.show_cavity = False
    sc.render.use_motion_blur = False
    sc.display.render_aa = '8'
    sc.render.film_transparent = False
    sc.render.resolution_x, sc.render.resolution_y = 540, 960
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    w = bpy.data.worlds.new('mw') if not sc.world else sc.world
    sc.world = w
    w.use_nodes = False
    w.color = (0.16, 0.17, 0.2)
    cd = M.cd
    cd.dof.use_dof = False
    sc.camera = M.cam
    names = []
    for k, o in enumerate(worst):
        i, s, aid = o['frame'] - 1, o['sub'], o['actor']
        M.pose(i, s)
        b, pen, f = badness(o)
        base = '%02d_%s_f%03d%s' % (k + 1, aid, o['frame'], ('s%d' % int(s * 4)) if s else '')
        # (a) the film camera
        cam = M.camera_at(i, s)
        if cam is not None:
            M.cam.animation_data_clear()
            M.cam.location, M.cam.rotation_quaternion, cd.lens = cam
            sc.render.filepath = os.path.join(out, base + '_film.png')
            bpy.ops.render.render(write_still=True)
        # (b) a three-quarter on the actor: 40 deg round from the front, a little above, head and chest in frame
        J = M.rigs[aid].J
        head = J['head'].matrix_world.translation
        chest = J['upper'].matrix_world.translation
        tgt = (head + chest) / 2
        fwd = J['hips'].matrix_world.to_quaternion() @ Vector((0, -1, 0))
        fwd.z = 0
        fwd.normalize()
        d = Quaternion((0, 0, 1), math.radians(40)) @ fwd
        pos = tgt + d * 2.4 + Vector((0, 0, 0.35))
        M.cam.location = pos
        M.cam.rotation_quaternion = (tgt - pos).to_track_quat('-Z', 'Y')
        cd.lens = 45
        sc.render.filepath = os.path.join(out, base + '_3q.png')
        bpy.ops.render.render(write_still=True)
        names.append(base)
        print('[stills] %s: worst %.1f cm, face hidden %.0f%%' % (base, pen * 100, f * 100), flush=True)
    json.dump([{'name': n, **w_} for n, w_ in zip(names, worst)], open(os.path.join(out, 'worst.json'), 'w'))
    return out
