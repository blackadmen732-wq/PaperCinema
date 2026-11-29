"""SEAM CHECK: do the paper pieces still meet at the joints, all the way round, in BAKED playback?

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  node tools/timeline.mjs film/fight-bench.json
  $B -b --python-exit-code 1 -P blender/bench/seam_check.py -- [--film fight-bench] [--frames 100-300]
        [--recipes hero=kojiro-ai2,target=ronin-ai,third=musashi-ai] [--json out.json] [--stills DIR] [--tol-mm 5]

An outside review (29 Nov) said blender/character/part_validator.py's joint_gap check takes the CLOSEST point between
two slots, so one touching edge passes while the other side of the seam opens. This measures the whole ring.

For each connection, LEFT and RIGHT separately (the inner piece, the outer piece, the joint axis):
  neck/face     neck column  | head            axis neck -> head
  shoulder/sleeve  torso     | sleeve          axis shoulder -> elbow
  wrist/hand    forearm      | hand            axis wrist(T) -> hand
  waist/hakama  torso        | hakama          axis hips -> chest
  knee          leg          | hakama          axis thigh -> shin  (the hakama hem over the leg)
  ankle/sandal  leg          | foot            axis shin -> foot
the ALLOWED OVERLAP REGION is the stretch of the joint axis where both pieces have paper at rest (measured within 22 cm
of the joint, on the neutral pose); the seam window is that region +- 15 mm (or the space between two pieces that
only abut). At every frame and SUB-frame under test (the fastest strike, deep step, crouch and head turn of the
bake, found by measuring the baked joints; plus every planned blade contact):
  COVERAGE   48 sight lines round the axis, every 2.5 mm along the window: a ray from outside to the axis. A sight line
             that hits NOTHING of the character is background showing through; the longest run of misses inside the
             window (not touching its ends) is the gap of that angle; the seam's gap is the worst angle. FAIL > --tol-mm
  OUTSIDE    triangles of the inner and outer piece that cut through each other with their centre farther than 15 mm
             outside the allowed overlap along the axis: counted (a sleeve poking through the chest, a head sunk in
             the neck below the collar)
Everything is measured on the EVALUATED meshes of the BAKED playback (production_bake.solve + apply, frame_set,
sub-frames interpolated between the keys exactly as a render does).
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # blender/
REPO = os.path.dirname(HERE)
for d in ('character', 'world', '', 'props'):
    sys.path.insert(0, os.path.join(HERE, d) if d else HERE)

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


import modular_builder as MB            # noqa: E402
import production_bake as PB            # noqa: E402
import body_capsules as BC              # noqa: E402
import cloth_springs as CS              # noqa: E402

FILM = arg('film', 'fight-bench')
TOL = float(arg('tol-mm', '5')) / 1000.0
NEAR, MARGIN, STEP, NTH, RBIG = 0.22, 0.015, 0.0025, 48, 0.40
TL = json.load(open(os.path.join(REPO, 'output', FILM + '.timeline.json')))
FPS = TL['clock']['fps'] if isinstance(TL.get('clock'), dict) else 24
f0, f1 = (int(v) for v in arg('frames', '100-300').split('-'))
f1 = min(f1, len(TL['frames']) - 1)
sub = dict(TL, frames=TL['frames'][f0:f1 + 1])
N = len(sub['frames'])
FILMJ = json.load(open(os.path.join(REPO, 'film', FILM + '.json')))
recipes = dict(kv.split('=', 1) for kv in (arg('recipes', '') or '').split(',') if '=' in kv)

# (name, side, inner socket, outer socket, axis from joint, axis to joint, centre joint)
SEAMS = [('neck/face', '', 'neck', 'face', 'neck', 'head', 'neck')]
for sd, S in (('r', 'R'), ('l', 'L')):
    SEAMS += [
        ('shoulder/sleeve', S, 'chest', 'shoulder.' + S, sd + 'S', sd + 'E', sd + 'S'),
        ('wrist/hand', S, 'elbow.' + S, 'hand.' + S, sd + 'T', sd + 'H', sd + 'H'),
        ('knee', S, 'knee.' + S, 'obi', sd + 'thigh', sd + 'shin', sd + 'shin'),
        ('ankle/sandal', S, 'knee.' + S, 'ankle.' + S, sd + 'shin', sd + 'foot', sd + 'foot'),
    ]
SEAMS.insert(1, ('waist/hakama', '', 'chest', 'obi', 'hips', 'upper', 'hips'))

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = int(FPS)
sc.frame_start, sc.frame_end = 1, N

rigs, chars, PACT = {}, {}, []
for aid in sub['frames'][0]['actors']:
    rid = recipes.get(aid) or (FILMJ.get('cast') or {}).get(aid, {}).get('recipe') or 'ronin-reference'
    ch = MB.build(MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', rid + '.json')), name='PC_' + aid)
    ch['objects'] = [o for o in ch['objects'] if o.get('pc_recipe') != 'katana_sheathed']
    ch['recipe'] = rid
    rigs[aid], chars[aid] = ch['rig'], ch
for aid, rig in rigs.items():
    ch = chars[aid]
    tam = {'rSleeve': [o for o in ch['objects'] if o.get('pc_recipe') == 'tamoto_wide' and o.get('pc_socket', '').endswith('.R')],
           'lSleeve': [o for o in ch['objects'] if o.get('pc_recipe') == 'tamoto_wide' and o.get('pc_socket', '').endswith('.L')]}
    springs = CS.ClothSprings(rig, BC.BodyCapsules(rig), fps=FPS, panels=tam, body=BC.BodyCapsules(rig, shrink=0.035))
    PACT.append(PB.Actor(aid, rig, ch['objects'], draw=None, springs=springs, caps=BC.BodyCapsules(rig)))

# ---- the allowed overlap, measured at rest (the neutral pose, before anything is baked)
def mesh_by_socket(aid):
    return {o.get('pc_socket'): o for o in chars[aid]['objects'] if o.type == 'MESH' and o.get('pc_socket') != 'hip_side.L'}


def world_verts(ob):
    ev = ob.evaluated_get(bpy.context.evaluated_depsgraph_get())
    me = ev.to_mesh()
    mw = ev.matrix_world.copy()
    out = [mw @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def frame_of(rig, a, b, c):
    pa, pb = rig.J[a].matrix_world.translation.copy(), rig.J[b].matrix_world.translation.copy()
    ax = pb - pa
    ax = ax.normalized() if ax.length > 1e-4 else Vector((0, 0, 1))
    return rig.J[c].matrix_world.translation.copy(), ax


WINDOW = {}                                  # (aid, seam index) -> (lo, hi): axial coordinate, metres from the centre joint
for aid, rig in rigs.items():
    rig.pose('neutral')
    bpy.context.view_layer.update()
    ms = mesh_by_socket(aid)
    for k, (name, side, ina, outa, ja, jb, jc) in enumerate(SEAMS):
        c, ax = frame_of(rig, ja, jb, jc)
        ext = []
        for sock in (ina, outa):
            ss = [(v - c).dot(ax) for v in world_verts(ms[sock]) if (v - c).length < NEAR]
            ext.append((min(ss), max(ss)) if ss else (0.0, 0.0))
        lo, hi = max(ext[0][0], ext[1][0]), min(ext[0][1], ext[1][1])
        if hi < lo:                           # they only abut: the space between them
            lo, hi = hi, lo
        if hi - lo > 0.08:                    # a part that runs far along the axis (the torso along the arm): the seam is
            mid = min(max(0.0, lo), hi) if not lo <= 0.0 <= hi else 0.0   # the stretch round the joint, +-40 mm
            lo, hi = max(lo, mid - 0.04), min(hi, mid + 0.04)
        WINDOW[(aid, k)] = (lo - MARGIN, hi + MARGIN, lo, hi)

print('[seam] baking frames %d-%d through production_bake.solve' % (f0, f1))
BAKE = PB.solve(sub, PACT, FPS, checks=True)
for i in range(N):
    sc.frame_set(i + 1)
    PB.apply(BAKE, i, PACT)

# ---- which frames: the fastest moves, measured on the bake
def jv(aid, i, name):
    v = BAKE['actors'][aid]['J'][i][name]
    return Vector(v[:3]), Vector(v[3:6])


def pick(aid):
    J = BAKE['actors'][aid]['J']
    ok = [i for i in range(1, N) if J[i] and J[i - 1]]
    def rate(i, names, rot=True):
        return sum(((jv(aid, i, n)[1] - jv(aid, i - 1, n)[1]).length if rot else (jv(aid, i, n)[0] - jv(aid, i - 1, n)[0]).length) for n in names)
    best = {
        'strike (shoulders+wrists)': max(ok, key=lambda i: rate(i, ('rS', 'lS', 'rH', 'lH', 'rE', 'lE'))),
        'step (thighs)': max(ok, key=lambda i: rate(i, ('rthigh', 'lthigh', 'rshin', 'lshin'))),
        'head turn': max(ok, key=lambda i: rate(i, ('head', 'neck'))),
        'crouch (lowest hips)': min(ok, key=lambda i: jv(aid, i, 'hips')[0].z),
        'torso twist': max(ok, key=lambda i: rate(i, ('torso', 'upper', 'hips'))),
        'foot travel': max(ok, key=lambda i: rate(i, ('rfoot', 'lfoot'), rot=False)),
    }
    for F in FILMJ.get('fights') or []:
        for r in F.get('_plan') or []:
            if r.get('contact') is not None:
                c = int(round(r['contact'] * FPS)) - f0
                if 1 <= c < N - 1:
                    best['blade contact t=%.2f' % r['contact']] = c
    return best


def bvh_of(objs):
    dg = bpy.context.evaluated_depsgraph_get()
    verts, polys = [], []
    for o in objs:
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        me.calc_loop_triangles()
        mw = ev.matrix_world.copy()
        base = len(verts)
        verts += [mw @ v.co for v in me.vertices]
        polys += [tuple(base + i for i in t.vertices) for t in me.loop_triangles]
        ev.to_mesh_clear()
    return BVHTree.FromPolygons(verts, polys), verts, polys


def seam_at(aid, k, whole, pair_cache):
    """-> (see-through gap, one-sided hole, intersections outside); each gap is (metres, angle deg, axial start m)"""
    name, side, ina, outa, ja, jb, jc = SEAMS[k]
    rig = rigs[aid]
    c, ax = frame_of(rig, ja, jb, jc)
    lo, hi, alo, ahi = WINDOW[(aid, k)]
    t = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
    b = ax.cross(t)
    n = max(2, int(round((hi - lo) / STEP)))
    # the sight lines pass through the CENTRE OF THE PAPER at each height, not through the joint axis: a thin ankle or a
    # sleeve hanging off the shoulder is not centred on its joint, and a chord through the bare axis would miss it
    # (a false see-through). The centre of a slab is the mean of the two pieces' vertices within it; an empty slab (the
    # gap itself) takes the nearest slab that has paper.
    tA_, vA_, _pA = pair_cache[ina]
    tB_, vB_, _pB = pair_cache[outa]
    acc = [[Vector(), 0] for _ in range(n + 1)]
    for v in vA_ + vB_:
        d = v - c
        if d.length > NEAR:
            continue
        sv = d.dot(ax)
        j = int(round((sv - lo) / (hi - lo) * n))
        for jj in (j - 1, j, j + 1):
            if 0 <= jj <= n:
                acc[jj][0] += d - ax * sv
                acc[jj][1] += 1
    cen = [(a_ / k_) if k_ else None for a_, k_ in acc]
    have = [j for j in range(n + 1) if cen[j] is not None]
    for j in range(n + 1):
        if cen[j] is None:
            cen[j] = cen[min(have, key=lambda q: abs(q - j))] if have else Vector()
    hole = (0.0, 0.0, 0.0)           # one-sided: the near wall open (you would see into the paper)
    thru = (0.0, 0.0, 0.0)           # the whole chord open: the BACKGROUND shows through
    for th in range(NTH):
        ang = 2 * math.pi * th / NTH
        u = t * math.cos(ang) + b * math.sin(ang)
        for kind in (0, 1):
            if kind == 1 and th >= NTH // 2:
                continue                                  # a chord is the same line from either end
            run, run_start = 0, None
            for j in range(n + 2):
                if j <= n:
                    s = lo + (hi - lo) * j / n
                    p = c + ax * s + cen[j]
                    h = whole.ray_cast(p + u * RBIG, -u, RBIG if kind == 0 else 2 * RBIG)[0]
                else:
                    h = True                              # the window ends: close the last run (not counted: it touches the end)
                if h is None:
                    if run == 0:
                        run_start = s
                    run += 1
                else:
                    if run and run_start > lo + 1e-9 and j <= n:      # began and ended inside the window
                        g = run * (hi - lo) / n
                        if kind == 0 and g > hole[0]:
                            hole = (g, math.degrees(ang), run_start)
                        if kind == 1 and g > thru[0]:
                            thru = (g, math.degrees(ang), run_start)
                    run = 0
    # the triangles of the two pieces cutting through each other, centre outside the allowed overlap
    tA, vA, pA = pair_cache[ina]
    tB, vB, pB = pair_cache[outa]
    outside, depth = 0, 0.0
    for ia, ib in tA.overlap(tB):
        ctr = sum((vA[i] for i in pA[ia]), Vector()) / 3.0
        s = (ctr - c).dot(ax)
        if s < alo - MARGIN or s > ahi + MARGIN:
            outside += 1
            depth = max(depth, alo - MARGIN - s, s - ahi - MARGIN)       # how far beyond the allowed overlap along the axis
    return thru, hole, (outside, depth)


results = {}
log = []
for aid in rigs:
    picks = pick(aid)
    tests = []                                  # (label, frame float)
    for lab, i in picks.items():
        for d in (-0.5, 0.0, 0.5):
            if 0 <= i + d <= N - 1:
                tests.append((lab, i + d))
    print('[seam] %s (%s): %d evaluations; fastest moves at frames %s' % (aid, chars[aid]['recipe'], len(tests),
          {k: v + f0 for k, v in picks.items()}))
    ms = mesh_by_socket(aid)
    stats = {k: {'gap': 0.0, 'ang': 0.0, 'ax': 0.0, 'frame': None, 'label': '', 'hole': 0.0, 'hole_frame': None, 'hole_ang': 0.0, 'hole_ax': 0.0, 'out_depth': 0.0, 'out': 0, 'out_frame': None} for k in range(len(SEAMS))}
    for lab, fl in tests:
        sc.frame_set(int(math.floor(fl)) + 1, subframe=fl - math.floor(fl))
        bpy.context.view_layer.update()
        whole, _, _ = bvh_of([o for o in chars[aid]['objects'] if o.type == 'MESH' and o.get('pc_socket') != 'hip_side.L'])
        cache = {sock: bvh_of([o]) for sock, o in ms.items()}
        for k in range(len(SEAMS)):
            (g, a, s_), (hg, ha, hs), (out, odepth) = seam_at(aid, k, whole, cache)
            st = stats[k]
            if g > st['gap']:
                st.update(gap=g, ang=a, ax=s_, frame=fl + f0, label=lab)
            if hg > st['hole']:
                st.update(hole=hg, hole_frame=fl + f0, hole_ang=ha, hole_ax=hs)
            if out > st['out']:
                st.update(out=out, out_frame=fl + f0, out_depth=odepth)
    results[aid] = stats

# ---- a still of each failing seam: Blender, the real bodies, a magenta world so background showing through cannot hide
def measure_at(aid, fi):
    sc.frame_set(fi + 1)
    bpy.context.view_layer.update()
    ms = mesh_by_socket(aid)
    whole, _, _ = bvh_of([o for o in chars[aid]['objects'] if o.type == 'MESH' and o.get('pc_socket') != 'hip_side.L'])
    return whole, {sock: bvh_of([o]) for sock, o in ms.items()}


def render_still(aid, k, fl, path, res=520, flat=False):
    """A render shows whole frames: take the whole frame next to the worst moment where the seam is widest."""
    name, side, ina, outa, ja, jb, jc = SEAMS[k]
    best = None
    for fi in sorted({int(math.floor(fl)), int(math.ceil(fl))}):
        whole, cache = measure_at(aid, fi)
        (g, a_, s_), _h, _o = seam_at(aid, k, whole, cache)
        if best is None or g > best[0]:
            best = (g, a_, s_, fi)
    gap, ang, axial, fi = best
    sc.frame_set(fi + 1)
    bpy.context.view_layer.update()
    print('[seam] still of %s %s %s at frame %d: see-through %.1f mm at %d deg' % (aid, name, side, fi + f0, gap * 1000, ang))
    c, ax = frame_of(rigs[aid], ja, jb, jc)
    t = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
    b = ax.cross(t)
    a = math.radians(ang)
    u = t * math.cos(a) + b * math.sin(a)
    for oid, ch in chars.items():                    # only this body is in the picture
        for o in ch['objects']:
            o.hide_render = oid != aid
    cam = bpy.data.objects.get('SEAMCAM') or bpy.data.objects.new('SEAMCAM', bpy.data.cameras.new('SEAMCAM'))
    if cam.name not in sc.collection.objects:
        sc.collection.objects.link(cam)
    cam.data.type = 'ORTHO'
    cam.data.ortho_scale = 0.34
    cam.data.clip_start, cam.data.clip_end = 0.8 - RBIG, 0.8 + RBIG      # exactly the chord the test cast: nothing nearer, nothing farther
    focus = c + ax * (axial + gap / 2)                  # the middle of the gap
    cam.location = focus + u * 0.8
    cam.rotation_euler = (focus - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.camera = cam
    sc.render.engine = 'CYCLES'
    sc.cycles.samples = 12
    sc.cycles.device = 'CPU'
    sc.render.resolution_x = sc.render.resolution_y = res
    sc.render.filepath = path
    sc.render.image_settings.file_format = 'PNG'
    w = bpy.data.worlds.get('SEAMW') or bpy.data.worlds.new('SEAMW')
    w.use_nodes = True
    w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.6
    sc.world = w
    sc.render.film_transparent = True
    sc.render.image_settings.color_mode = 'RGBA'
    sc.view_settings.view_transform = 'Standard'
    if 'SEAMSUN' not in bpy.data.objects:
        sun = bpy.data.objects.new('SEAMSUN', bpy.data.lights.new('SEAMSUN', 'SUN'))
        sc.collection.objects.link(sun)
        sun.data.energy = 3.0
        sun.rotation_euler = (math.radians(50), 0, math.radians(30))
    mat = bpy.data.materials.get('SEAMGREY') or bpy.data.materials.new('SEAMGREY')
    mat.diffuse_color = (0.55, 0.55, 0.5, 1)
    sc.render.use_motion_blur = False                                # no blur: the picture must show the frame itself
    sc.view_layers[0].material_override = mat
    saved = {}
    legend = {}
    if flat:
        # PART-COLOUR PASS: every part one flat emission colour, so the picture says which piece is which
        sc.view_layers[0].material_override = None
        import colorsys
        objs = [o for o in chars[aid]['objects'] if o.type == 'MESH' and o.get('pc_socket') != 'hip_side.L']
        for n_, o in enumerate(objs):
            col = colorsys.hsv_to_rgb(n_ / max(1, len(objs)), 0.85, 0.95)
            m = bpy.data.materials.new('SEAMFLAT_' + o.name)
            m.use_nodes = True
            nt = m.node_tree
            nt.nodes.clear()
            em = nt.nodes.new('ShaderNodeEmission')
            em.inputs['Color'].default_value = (col[0], col[1], col[2], 1.0)
            out_ = nt.nodes.new('ShaderNodeOutputMaterial')
            nt.links.new(em.outputs[0], out_.inputs[0])
            saved[o.name] = list(o.data.materials)
            o.data.materials.clear()
            o.data.materials.append(m)
            legend[o.get('pc_part') or o.name] = '#%02x%02x%02x' % tuple(int(v * 255) for v in col)
        sc.view_settings.view_transform = 'Standard'
        w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.0
    bpy.ops.render.render(write_still=True)
    img = bpy.data.images.load(path, check_existing=False)           # the background is MAGENTA: anything magenta is a hole
    import numpy as np
    px = np.array(img.pixels[:], dtype=np.float32).reshape(-1, 4)
    a_ = px[:, 3:4]
    px[:, :3] = px[:, :3] * a_ + np.array([1.0, 0.0, 1.0], dtype=np.float32) * (1 - a_)
    px[:, 3] = 1.0
    img.pixels = px.ravel().tolist()
    img.filepath_raw = path
    img.file_format = 'PNG'
    img.save()
    bpy.data.images.remove(img)
    for oname, mats in saved.items():
        o = bpy.data.objects[oname]
        o.data.materials.clear()
        for m in mats:
            o.data.materials.append(m)
    if flat:
        w.node_tree.nodes['Background'].inputs['Strength'].default_value = 0.6
    for ch in chars.values():
        for o in ch['objects']:
            o.hide_render = False
    return {'frame': fi + f0, 'opening_mm': round(gap * 1000, 1), 'angle_deg': round(ang), 'legend': legend}


# ---- report
rows, fails = [], []
for aid, stats in results.items():
    print('\n[seam] %s (%s): seam rings measured on baked playback (gap = longest run of background inside the window, mm)' % (aid, chars[aid]['recipe']))
    print('  %-16s %-2s %-10s %-7s %-10s %-8s %-28s %-9s %s' % ('seam', 'sd', 'overlap mm', 'window', 'through mm', 'hole mm', 'worst see-through moment', 'at deg', 'tris outside'))
    for k, (name, side, *_r) in enumerate(SEAMS):
        lo, hi, alo, ahi = WINDOW[(aid, k)]
        st = stats[k]
        row = {'actor': aid, 'recipe': chars[aid]['recipe'], 'seam': name, 'side': side, 'overlap_mm': round((ahi - alo) * 1000, 1),
               'window_mm': round((hi - lo) * 1000, 1), 'gap_mm': round(st['gap'] * 1000, 1), 'gap_deg': round(st['ang']),
               'gap_axial_mm': round(st['ax'] * 1000, 1), 'frame': st['frame'], 'hole_mm': round(st['hole'] * 1000, 1),
               'hole_frame': st['hole_frame'], 'hole_deg': round(st['hole_ang']), 'hole_axial_mm': round(st['hole_ax'] * 1000, 1), 'label': st['label'], 'outside': st['out'], 'outside_depth_mm': round(st['out_depth'] * 1000, 1),
               'inner_part': mesh_by_socket(aid)[SEAMS[k][2]].get('pc_part'), 'outer_part': mesh_by_socket(aid)[SEAMS[k][3]].get('pc_part'),
               'outside_frame': st['out_frame']}
        rows.append(row)
        bad = st['gap'] > TOL
        if bad:
            fails.append(row)
        print('  %-16s %-2s %-10s %-7s %-10s %-8s %-28s %-9s %s%s' % (name, side or '-', '%.0f' % row['overlap_mm'], '%.0f' % row['window_mm'],
              '%.1f' % row['gap_mm'], '%.1f' % row['hole_mm'], ('f%.1f %s' % (row['frame'], row['label'][:16])) if row['frame'] is not None else '-',
              row['gap_deg'] if row['frame'] is not None else '-', row['outside'], '   FAIL' if bad else ''))
if arg('stills'):
    os.makedirs(arg('stills'), exist_ok=True)
    for r in sorted(fails, key=lambda r: -r['gap_mm'])[:int(arg('max-stills', '8'))]:
        k = next(i for i, sm in enumerate(SEAMS) if sm[0] == r['seam'] and sm[1] == r['side'])
        path = os.path.join(arg('stills'), '%s_%s_%s%s.png' % (r['actor'], r['seam'].replace('/', '-'), r['side'] or 'x', ''))
        render_still(r['actor'], k, r['frame'] - f0, os.path.abspath(path))
        info = render_still(r['actor'], k, r['frame'] - f0, os.path.abspath(path.replace('.png', '_parts.png')), flat=True)
        print('[seam] stills -> %s (+ _parts.png, flat part colours: %s)' % (path, info['legend']))
if arg('json'):
    json.dump({'film': FILM, 'frames': [f0, f1], 'tol_mm': TOL * 1000, 'rows': rows}, open(arg('json'), 'w'), indent=1)
print()
for r in rows:
    if r['gap_mm'] > TOL * 1000:
        print('[seam] VIOLATION opening  actor=%s frame=%.1f side=%s seam=%s parts=%s|%s opening=%.1f mm (one-sided hole %.1f mm) at %d deg, moment: %s'
              % (r['actor'], r['frame'], r['side'] or '-', r['seam'], r['inner_part'], r['outer_part'], r['gap_mm'], r['hole_mm'], r['gap_deg'], r['label']))
    if r['outside'] and r['outside_depth_mm'] > 0:
        print('[seam] VIOLATION cut-through actor=%s frame=%.1f side=%s seam=%s parts=%s|%s %d triangles outside the allowed overlap, up to %.1f mm beyond it'
              % (r['actor'], r['outside_frame'] if r['outside_frame'] is not None else -1, r['side'] or '-', r['seam'], r['inner_part'], r['outer_part'], r['outside'], r['outside_depth_mm']))
print('\n[seam] %s' % ('FAIL: %d seam(s) with a gap wider than %.0f mm: %s' % (len(fails), TOL * 1000, ['%s %s %s %s mm' % (r['actor'], r['seam'], r['side'], r['gap_mm']) for r in fails])
                       if fails else 'PASS: every seam closed within %.0f mm all the way round' % (TOL * 1000)))
sys.exit(1 if fails else 0)
