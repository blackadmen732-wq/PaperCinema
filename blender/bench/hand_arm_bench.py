"""HAND + ARM BENCH: one complete Ronin right arm through open hand -> close on the sword -> twist the wrist ->
lift overhead -> fast cut -> release, SOLVED once (pose channels + the grip IK + the finger drive), BAKED into keys,
and REPLAYED (forward, then backward) with the numbers read from the replayed scene, never from the solve.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/bench/hand_arm_bench.py -- --out output/bench-hand [--recipe ronin-ai-hands] [--no-render]
        [--frames 1-130] [--stills 20,34,60,84,92,102] [--res 700x900] [--samples 24]

Ownership (the brief's point 4): before the grab the SWORD leads (it stands in the world and the wrist is solved to its
handle); at the grab frame the world pose is matched (position + angle error reported) and from then on the sword is
DERIVED from the final wrist transform: sword = rH_world @ HB.holder(); at the release the sword's world pose is held
and then falls, again with no jump. What is measured (every frame, from the replayed scene):
  grip gap / penetration (mm)   every finger + the thumb against the tsuka ellipse (the palm too)
  cuff seat                     hand surfaces crossing the cuff; palm vertices outside the cuff opening at its lip
  forearm vs sleeve             forearm triangles crossing the skinned sleeve below the intended overlap at the elbow
"""
import json
import math
import os
import sys

import bpy
from mathutils import Matrix, Quaternion, Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.abspath(__file__))
BL = os.path.dirname(HERE)
REPO = os.path.dirname(BL)
for p in ('character', 'world', 'props', ''):
    sys.path.insert(0, os.path.join(BL, p))
import modular_builder as MB      # noqa: E402
import hand_base as HB            # noqa: E402
import sword_draw as SD           # noqa: E402
import katana_real as KR          # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(k, d=None):
    return ARGV[ARGV.index('--' + k) + 1] if '--' + k in ARGV else d


OUT = os.path.abspath(arg('out', os.path.join(REPO, 'output', 'bench-hand')))
os.makedirs(OUT, exist_ok=True)
FPS, N = 30, 130
GRAB, TWIST0, TWIST1, LIFT1, CUT0, CUT1, REL = 34, 46, 62, 86, 92, 99, 104
RY, RZ, LT = 0.0165, 0.0128, 0.27
S = lambda t: t * t * (3 - 2 * t)      # noqa: E731
ARMK = SD.arm_keys('r')


def lerp_pose(a, b, t):
    return {k: a[k] + (b[k] - a[k]) * t for k in ARMK}


def build_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.render.fps = FPS
    rec = MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', arg('recipe', 'ronin-ai-hands') + '.json'))
    rec['parts'] = [e for e in rec['parts'] if MB.reg.PARTS[e['part']]['slot'] != 'accessory']
    ch = MB.build(rec, pose='neutral', name='bench')
    K = KR.build('KAT', sc.collection, blade_len=0.72, handle=LT, with_saya=False)
    sw = K['sword']
    sw.rotation_mode = 'QUATERNION'
    return sc, ch, sw


# ---------------------------------------------------------------- metrics, read from whatever is in the scene now
def bvh(ob, dg):
    """BVH of an object's evaluated mesh in WORLD space (BVHTree.FromObject is object-local)."""
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    vs = [ob.matrix_world @ v.co for v in me.vertices]
    tr = [tuple(p.vertices) for p in me.polygons]
    for p in me.polygons:
        if len(p.vertices) > 3:
            pass
    me.calc_loop_triangles()
    tr = [tuple(t.vertices) for t in me.loop_triangles]
    t = BVHTree.FromPolygons(vs, tr)
    e.to_mesh_clear()
    return t


class Meter:
    def __init__(self, ch, sword):
        self.ch, self.sw = ch, sword
        self.objs = {}
        for ob in ch['objects']:
            k = ob.get('pc_part', '')
            if k.startswith('hand_') and k.endswith('_R'):
                self.objs[k[5:-2]] = ob
            if k == 'wrist_cuff_R':
                self.objs['cuff'] = ob
            if ob.get('pc_recipe') == 'forearm_folded' and ob.get('pc_socket') == 'elbow.R':
                self.objs['forearm'] = ob
            if ob.get('pc_recipe', '').startswith('ronin_sleeve') and ob.get('pc_socket', '').endswith('.R'):
                self.objs['sleeve'] = ob
        self.local = {k: [v.co.copy() for v in o.data.vertices] for k, o in self.objs.items()}
        self.rig = ch['rig']
        self.cuff_r = self._cuff_profile()

    def _cuff_profile(self):
        from hand_base import data
        return data()['cuff']['rings']

    def grip(self):
        Wi = self.sw.matrix_world.inverted()
        res = {}
        for k, ob in self.objs.items():
            if not (k == 'palm' or k.startswith('finger') or k.startswith('thumb')):
                continue
            M = Wi @ ob.matrix_world
            d = []
            for v in self.local[k]:
                p = M @ v
                if p.x < -LT + 0.012 or p.x > -0.014:
                    continue
                rho = math.hypot(p.y, p.z)
                th = math.atan2(p.z, p.y)
                s = 1.0 / math.sqrt((math.cos(th) / RY) ** 2 + (math.sin(th) / RZ) ** 2)
                d.append(rho - s)
            res[k] = min(d) if d else None
        return res

    def gap_pen(self, g):
        digits = {}
        for k, v in g.items():
            if k == 'palm' or v is None:
                continue
            name = k.split('_')[1] if k.startswith('finger') else 'thumb'
            seg = int(k.split('_')[-1])
            if name == 'thumb' and seg == 0:
                continue                                    # the thumb's base only has to stay outside
            digits.setdefault(name, []).append(v)
        if not digits:
            return 0.0, 0.0, {}
        gap = max(max(0.0, min(v)) for v in digits.values()) * 1000
        pen = max([max(0.0, -v) for v in g.values() if v is not None] or [0.0]) * 1000
        return gap, pen, {k: round(max(0.0, min(v)) * 1000, 1) for k, v in digits.items()}

    def cuff_seat(self):
        """(a) hand surfaces crossing the cuff (triangle pairs); (b) the widest gap between the cuff's lip and the hand
        (mm: how far the hand has swung out of the cuff's opening); (c) how far the hand's wrist mount reaches up INTO the
        cuff past its lip (mm, along the forearm axis: positive = covered)."""
        dg = bpy.context.evaluated_depsgraph_get()
        cuff = self.objs['cuff']
        cb = bvh(cuff, dg)
        pairs = 0
        self.by_piece = {}
        for k, ob in self.objs.items():
            if k == 'palm' or k.startswith('finger') or k.startswith('thumb'):
                n_ = len(cb.overlap(bvh(ob, dg)))
                pairs += n_
                if n_:
                    self.by_piece[k] = n_
        pb = bvh(self.objs['palm'], dg)
        lip = [cuff.matrix_world @ v for v in self.local['cuff'][-10:]]
        gap = max(pb.find_nearest(v)[3] for v in lip) * 1000
        Tm = self.rig.J['rT'].matrix_world
        Tinv = Tm.inverted()
        zl = (Tinv @ lip[0]).z
        mount = [(Tinv @ (self.objs['palm'].matrix_world @ v)).z for v in self.local['palm'][:20]]
        cover = (min(mount) - zl) * 1000          # the lowest mount vertex above the lip = how deep the mount sits in the cuff
        return pairs, gap, cover

    def sleeve(self):
        """forearm triangles crossing the sleeve, and how far below the elbow (T frame) the lowest one is."""
        if 'sleeve' not in self.objs or 'forearm' not in self.objs:
            return None
        dg = bpy.context.evaluated_depsgraph_get()
        fa, sl = self.objs['forearm'], self.objs['sleeve']
        bf, bs = bvh(fa, dg), bvh(sl, dg)
        Tinv = self.rig.J['rT'].matrix_world.inverted()
        fe = fa.evaluated_get(dg)
        me = fe.to_mesh()
        pol = me.polygons
        low = 0.0
        n = 0
        tri = [[v for v in p.vertices] for p in me.polygons]
        for a, b in bf.overlap(bs):
            n += 1
            # BVHTree.FromObject indexes the triangles of the evaluated mesh; use polygon centre as a proxy
            if a < len(pol):
                c = Tinv @ (fa.matrix_world @ pol[a].center)
                low = min(low, c.z)
        fe.to_mesh_clear()
        return n, -low


# ---------------------------------------------------------------- the solve
def build_solver():
    sc, ch, sw = build_scene()
    rig = ch['rig']
    base = dict(MB.BASE)
    base.update(MB.POSES.get('neutral', {}))
    sword_world = {}
    # the sword stands in the world where a hand in a plausible guard would hold it: FK of a chuudan-ish arm through
    # the mount (so the target is reachable and is NOT the answer handed to the solver: the IK starts from the arm at rest)
    pg = dict(base, rsx=-0.95, rsz=0.22, rex=-1.15, rfy=0.35, rwx=0.1, rwz=0.1)
    rig.pose(pg)
    bpy.context.view_layer.update()
    S0 = rig.J['rH'].matrix_world @ HB.holder(-1)
    rig.pose(base)
    bpy.context.view_layer.update()
    return sc, ch, sw, rig, base, S0


def solve():
    sc, ch, sw, rig, base, S0 = build_solver()
    H = HB.holder(-1)
    rig.pose(dict(base, rhand=0.0))
    bpy.context.view_layer.update()
    rest_arm = {k: base[k] for k in ARMK}
    # the grip pose: IK to the handle, orientation weight high so the mount lands where the data says
    p = dict(base, rsx=-0.6, rex=-0.9)               # a guard-ish start: the elbow bent, the hand in front
    solved, res = SD.ik_arm(rig, p, S0, H, side='r', wr=0.5, full=True)
    grip_arm = {k: solved[k] for k in ARMK}
    rig.pose(dict(base, **grip_arm))
    bpy.context.view_layer.update()
    Sm = rig.J['rH'].matrix_world @ H
    print('[bench] IK to the handle (full frame): residual %.2f cm, mount-vs-world %.2f mm / %.2f deg'
          % (res * 100, (Sm.translation - S0.translation).length * 1000,
             math.degrees(Sm.to_quaternion().rotation_difference(S0.to_quaternion()).angle)))
    twist = dict(grip_arm, rfy=grip_arm['rfy'] + 0.9, rwz=grip_arm['rwz'] + 0.45, rwx=grip_arm['rwx'] - 0.25)
    over = dict(rsx=-2.6, rsy=0.0, rsz=0.28, rex=-0.9, rfy=0.5, rwx=0.0, rwz=0.2)
    over = {k: over.get(k, twist[k]) for k in ARMK}
    cut = dict(rsx=-0.75, rsy=0.0, rsz=0.18, rex=-0.30, rfy=0.0, rwx=0.55, rwz=-0.5)
    cut = {k: cut.get(k, over[k]) for k in ARMK}
    follow = dict(cut, rsx=-0.35, rex=-0.2, rwx=0.5, rwz=-0.35)

    def arm_at(f):
        if f <= 12:
            return rest_arm
        if f <= GRAB:
            return lerp_pose(rest_arm, grip_arm, S((f - 12) / (GRAB - 12)))
        if f <= TWIST0:
            return grip_arm
        if f <= TWIST1:
            return lerp_pose(grip_arm, twist, S((f - TWIST0) / (TWIST1 - TWIST0)))
        if f <= LIFT1:
            return lerp_pose(twist, over, S((f - TWIST1) / (LIFT1 - TWIST1)))
        if f <= CUT0:
            return over
        if f <= CUT1:
            return lerp_pose(over, cut, S((f - CUT0) / (CUT1 - CUT0)))
        return lerp_pose(cut, follow, S(min(1.0, (f - CUT1) / 14.0)))

    rec = {'J': [], 'sword': [], 'owner': [], 'g': []}
    sword_M = S0
    fall = None
    for f in range(1, N + 1):
        p = dict(base, **arm_at(f))
        # the hand state channel: open until the fingers close on the handle, explicit open again at the release
        reach = S(max(0.0, min(1.0, (f - 12) / (GRAB - 12))))
        if f < REL:
            g = S(max(0.0, (reach - 0.35) / 0.65))
            chn = -1
        else:
            g = 0.0
            chn = 0.0
        p['rhand'] = chn
        rig.pose(p)
        st = HB.blend_states(HB.resolve(0.0 if f < GRAB else 'relaxed'), HB.resolve('sword-grip'), g if f < REL else 0.0)
        if f >= REL:
            st = HB.blend_states(HB.resolve('sword-grip'), HB.resolve(0.0), S(min(1.0, (f - REL) / 6.0)))
        HB.apply(rig.J, 'r', -1, st)
        bpy.context.view_layer.update()
        hand = rig.J['rH'].matrix_world @ H
        if f < GRAB:
            owner, sword_M = 'world', S0
        elif f < REL + 3:
            owner, sword_M = 'wrist', hand                   # DERIVED from the final wrist transform
            last = hand.copy()
            rel_frame = f
        else:
            if fall is None:
                fall = {'t0': f, 'M': last.copy(), 'v': (hand.translation - prev_hand.translation) * FPS}
            t = (f - fall['t0']) / FPS
            sword_M = fall['M'].copy()
            sword_M.translation = fall['M'].translation + fall['v'] * t + Vector((0, 0, -0.5 * 9.8 * t * t))
            owner = 'world'
        prev_hand = hand.copy()
        rec['J'].append({n: [*e.location, *e.rotation_euler] for n, e in rig.J.items()})
        loc, rot, _ = sword_M.decompose()
        rec['sword'].append([*loc, *rot])
        rec['owner'].append(owner)
        # the match at the switch, from the solve
        if f == GRAB:
            rec['switch_grab'] = [((rig.J['rH'].matrix_world @ H).translation - S0.translation).length * 1000,
                                  math.degrees((rig.J['rH'].matrix_world @ H).to_quaternion().rotation_difference(S0.to_quaternion()).angle)]
    json.dump(rec, open(os.path.join(OUT, 'bake.json'), 'w'))
    return sc, ch, sw, rig, rec


# ---------------------------------------------------------------- key, replay, measure, render
def key_all(rig, sw, rec):
    for i in range(N):
        f = i + 1
        for n, v in rec['J'][i].items():
            e = rig.J[n]
            e.location = v[:3]
            e.rotation_euler = v[3:6]
            e.keyframe_insert('location', frame=f)
            e.keyframe_insert('rotation_euler', frame=f)
        bpy.context.view_layer.update()
        rig.sync_bones()
        rig.key_bones(f)
        s = rec['sword'][i]
        sw.location, sw.rotation_quaternion = s[:3], s[3:7]
        sw.keyframe_insert('location', frame=f)
        sw.keyframe_insert('rotation_quaternion', frame=f)
    for ob in list(rig.J.values()) + [rig.rig, sw]:
        ad = ob.animation_data
        if ad and ad.action:
            for fc in ad.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'LINEAR'


def measure(sc, M, f):
    sc.frame_set(f)
    bpy.context.view_layer.update()
    g = M.grip()
    gap, pen, per = M.gap_pen(g)
    pairs, clear, cover = M.cuff_seat()
    sl = M.sleeve() if f % 3 == 1 else None
    hand = M.rig.J['rH'].matrix_world
    return {'f': f, 'gap': gap, 'pen': pen, 'digits': per, 'cuff_pairs': pairs, 'cuff_by': dict(M.by_piece), 'lip_gap': clear, 'mount_cover': cover,
            'sleeve': sl, 'sword': [round(x, 5) for x in M.sw.matrix_world.translation],
            'rel': [round(x, 5) for x in (hand.inverted() @ M.sw.matrix_world).translation]}


def render_set(sc, ch, sw, frames, res, samples):
    import paper_materials  # noqa: F401
    MB.studio(sc, 'neutral')
    MB.render_settings(sc, res, samples)
    sc.render.use_motion_blur = False
    rig = ch['rig']
    floor = bpy.data.objects.new('F', bpy.data.meshes.new('F'))
    os.makedirs(os.path.join(OUT, 'stills'), exist_ok=True)
    for f in frames:
        sc.frame_set(f)
        bpy.context.view_layer.update()
        hand = rig.J['rH'].matrix_world.translation
        for view, ang in (('front', 0), ('three-quarter', 55)):
            a = math.radians(ang)
            d = 1.5 if f < 50 else 2.4
            centre = Vector((hand.x * 0.6, hand.y * 0.6, 1.05 if f < 50 else 1.3))
            cam = Vector((centre.x - math.sin(a) * d, centre.y - math.cos(a) * d, centre.z + 0.15))
            MB.camera(sc, cam, centre, 55)
            MB.render(sc, os.path.join(OUT, 'stills', f'f{f:03d}-{view}.png'))


def part_colours(sc, ch, sw):
    """Every part a flat, different colour (an Object Info colour through ONE override material)."""
    pal = {'palm': (0.9, 0.8, 0.2), 'cuff': (0.9, 0.1, 0.1), 'forearm': (0.1, 0.7, 0.9), 'sleeve': (0.2, 0.9, 0.3),
           'sword': (0.8, 0.8, 0.8), 'body': (0.5, 0.4, 0.7)}
    idx = 0
    for ob in sc.objects:
        if ob.type != 'MESH':
            continue
        k = ob.get('pc_part', '')
        if k.startswith('hand_finger'):
            c = [(1, 0.5, 0), (1, 0.3, 0.6), (0.6, 0.3, 1), (0.2, 0.4, 1)][['index', 'middle', 'ring', 'pinky'].index(k.split('_')[2])]
        elif k.startswith('hand_thumb'):
            c = (1, 0.1, 0.8)
        elif k.startswith('hand_palm'):
            c = pal['palm']
        elif k.startswith('wrist_cuff'):
            c = pal['cuff']
        elif ob.get('pc_recipe') == 'forearm_folded':
            c = pal['forearm']
        elif ob.get('pc_recipe', '').startswith('ronin_sleeve'):
            c = pal['sleeve']
        elif ob.parent is not None and ob.parent.name.startswith('KAT'):
            c = pal['sword']
        else:
            c = pal['body']
        ob.color = (*c, 1)
    m = bpy.data.materials.new('partcolour')
    m.use_nodes = True
    nt = m.node_tree
    for n in list(nt.nodes):
        nt.nodes.remove(n)
    oi, em, out = nt.nodes.new('ShaderNodeObjectInfo'), nt.nodes.new('ShaderNodeEmission'), nt.nodes.new('ShaderNodeOutputMaterial')
    nt.links.new(oi.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs[0], out.inputs[0])
    bpy.context.view_layer.material_override = m
    w = sc.world
    w.node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.02, 0.025, 1)


def main():
    sc, ch, sw, rig, rec = solve()
    M = Meter(ch, sw)
    key_all(rig, sw, rec)
    fr = list(range(1, N + 1))
    fwd = {f: measure(sc, M, f) for f in fr}
    bwd = {f: measure(sc, M, f) for f in reversed(fr)}
    # replay agreement: scrubbing backward must give the very same numbers and the very same sword
    max_sw = max((Vector(fwd[f]['sword']) - Vector(bwd[f]['sword'])).length * 1000 for f in fr)
    max_gap = max(abs(fwd[f]['gap'] - bwd[f]['gap']) for f in fr)
    hold = [f for f in fr if GRAB + 2 <= f <= REL]
    gaps = [(fwd[f]['gap'], f) for f in hold]
    pens = [(fwd[f]['pen'], f) for f in hold]
    gaps_l = [fwd[f]['lip_gap'] for f in fr]
    cover = [fwd[f]['mount_cover'] for f in fr]
    sl_far = [fwd[f]['sleeve'] for f in fr if fwd[f]['sleeve']]
    # the sword-in-hand error while owned by the wrist: its frame in the hand must equal the mount
    H = HB.holder(-1)
    mount_err = 0.0
    for f in hold:
        rel = Vector(fwd[f]['rel'])
        mount_err = max(mount_err, (rel - H.translation).length * 1000)
    # one number at the hand-over frames
    def jump(f):
        return (Vector(fwd[f]['sword']) - Vector(fwd[f - 1]['sword'])).length * 1000
    summary = {
        'frames': N, 'hold_frames': [hold[0], hold[-1]],
        'grip_gap_mm_max': round(max(gaps)[0], 2), 'grip_gap_at': max(gaps)[1],
        'grip_penetration_mm_max': round(max(pens)[0], 2), 'grip_pen_at': max(pens)[1],
        'digits_gap_mm_at_grab+4': fwd[GRAB + 4]['digits'],
        'mount_vs_hand_err_mm': round(mount_err, 3),
        'switch_world_to_wrist': [round(x, 2) for x in rec.get('switch_grab', [])],
        'sword_turn_deg_at_grab': round(math.degrees(Quaternion(rec['sword'][GRAB - 1][3:7]).rotation_difference(Quaternion(rec['sword'][GRAB - 2][3:7])).angle), 3),
        'sword_jump_mm_at_grab': round(jump(GRAB), 2), 'sword_jump_mm_at_grab+1': round(jump(GRAB + 1), 2),
        'sword_step_mm_before_release': round(jump(REL + 2), 2), 'sword_step_mm_after_release': round(jump(REL + 4), 2),
        'sword_velocity_change_at_release_mm_per_frame': round(abs(jump(REL + 4) - jump(REL + 3)), 2),
        'cuff_overlap_pairs_max': max(fwd[f]['cuff_pairs'] for f in fr),
        'cuff_lip_gap_mm_max': round(max(gaps_l), 2), 'cuff_mount_cover_mm_min': round(min(cover), 2),
        'forearm_sleeve_overlap_pairs_max': max([s[0] for s in sl_far] or [0]),
        'forearm_sleeve_lowest_overlap_below_elbow_m': round(max([s[1] for s in sl_far] or [0]), 3),
        'replay_backward_max_sword_diff_mm': round(max_sw, 4), 'replay_backward_max_gap_diff_mm': round(max_gap, 4),
    }
    # the cuff at the ENGINE'S wrist limits (static: the arm at rest, the wrist swept): worst case, not a film pose
    sweep = []
    sc.frame_set(1)
    for wx in (-1.0, -0.5, 0.0, 0.7, 1.4):
        for wz in (-0.6, 0.0, 0.6):
            rig.J['rH'].rotation_euler = (wx, -wz, 0.0)
            bpy.context.view_layer.update()
            pairs_, gap_, cov_ = M.cuff_seat()
            sweep.append({'rwx': wx, 'rwz': wz, 'pairs': pairs_, 'cover_mm': round(cov_, 1), 'by': dict(M.by_piece)})
    summary['cuff_at_wrist_limits'] = sweep
    json.dump({'summary': summary, 'frames': [fwd[f] for f in fr]}, open(os.path.join(OUT, 'metrics.json'), 'w'), indent=1)
    for k, v in summary.items():
        print('[bench] %s: %s' % (k, v))
    if '--no-render' not in ARGV:
        stills = [int(x) for x in arg('stills', '20,34,60,84,92,102').split(',')]
        render_set(sc, ch, sw, stills, arg('res', '700x900'), int(arg('samples', 24)))
        part_colours(sc, ch, sw)
        os.makedirs(os.path.join(OUT, 'parts'), exist_ok=True)
        for f in stills:
            sc.frame_set(f)
            hand = rig.J['rH'].matrix_world.translation
            for view, ang in (('front', 0), ('three-quarter', 55)):
                a = math.radians(ang)
                d = 1.5 if f < 50 else 2.4
                centre = Vector((hand.x * 0.6, hand.y * 0.6, 1.05 if f < 50 else 1.3))
                MB.camera(sc, Vector((centre.x - math.sin(a) * d, centre.y - math.cos(a) * d, centre.z + 0.15)), centre, 55)
                MB.render(sc, os.path.join(OUT, 'parts', f'f{f:03d}-{view}.png'))


main()
