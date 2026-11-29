"""REPLAY CHECK: does the baked playback show the same paper whatever order, and whichever process, the frames are visited?

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  node tools/timeline.mjs film/fight-bench.json
  $B -b --python-exit-code 1 -P blender/bench/replay_check.py -- [--film fight-bench] [--frames 100-300]
        [--recipes hero=kojiro-ai2,target=ronin-ai] [--tests 40] [--tol-mm 0.1] [--json out.json]

Acceptance test of the rigging review (P0, "key both rig paths and test playback"): direct and baked meshes agree within
0.1 mm at keyed samples, after FORWARD playback, after a BACKWARD jump, for an OUT-OF-ORDER frame, and for frames rendered
in a SEPARATE Blender process (split render chunks). production_bake.apply() calls rig.sync_bones() and rig.key_bones(f)
since 3aec003; this proves it:

  1. build the characters the way blender/film_modular.py does (MB.build of the recipe, cloth springs, body capsules)
  2. solve a stretch of the film with production_bake.solve (the real bake: keep-out, springs, ground)
  3. DIRECT POSE (the reference): for each test frame set every joint empty straight from the bake, sync_bones(), evaluate
     every mesh (rigid parts and skinned ones, sleeves and hakama included) in world space. Nothing is keyed yet
  4. key the whole stretch with production_bake.apply (the real keying), save the blend
  5. REPLAY in this process: (a) the whole stretch FORWARD, (b) a BACKWARD jump from the last frame to the first and down
     the frames in descending order, (c) a shuffled order; evaluate the same meshes at the test frames each time
  6. REPLAY in TWO FRESH Blender processes (python replay_check.py --child), each opens the saved blend, starts on a frame in the
     middle and visits its half of the test frames in a different shuffled order: what split render chunks do
  7. compare vertex by vertex with the direct pose; the worst distance per part and phase is printed (mm); exit 1 above --tol-mm

--no-key-bones turns rig.key_bones into a no-op (the bug the review described): the bench must then FAIL with metres.
"""
import json
import os
import random
import subprocess
import sys
import tempfile

import bpy
import numpy as np

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))      # blender/
REPO = os.path.dirname(HERE)
for d in ('character', 'world', '', 'props'):
    sys.path.insert(0, os.path.join(HERE, d) if d else HERE)

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


TOL = float(arg('tol-mm', '0.1')) / 1000.0


def snapshot(skip_hidden=True):
    """{'aid|object name': (n, 3) world positions} of every evaluated mesh of every PC_ character."""
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for o in bpy.data.objects:
        if o.type != 'MESH' or '_PC_' not in o.name or o.get('pc_socket') == 'hip_side.L':
            continue
        ev = o.evaluated_get(dg)
        me = ev.to_mesh()
        mw = np.array(ev.matrix_world)
        co = np.empty(len(me.vertices) * 3, dtype=np.float64)
        me.vertices.foreach_get('co', co)
        co = co.reshape(-1, 3)
        out[o.name] = co @ mw[:3, :3].T + mw[:3, 3]
        ev.to_mesh_clear()
    return out


def is_skinned(o):
    return any(m.type == 'ARMATURE' for m in o.modifiers)


def worst_of(ref, got, store, phase, frame):
    for name, r in ref.items():
        d = float(np.linalg.norm(r - got[name], axis=1).max()) if len(r) else 0.0
        k = (phase, name)
        if d > store.get(k, (-1, 0))[0]:
            store[k] = (d, frame)


# ====================================================================== CHILD: a fresh process, opens the saved blend
if arg('child'):
    ref = np.load(arg('child'), allow_pickle=False)
    meta = json.loads(str(ref['meta']))
    bpy.ops.wm.open_mainfile(filepath=meta['blend'])
    sc = bpy.context.scene
    store = {}
    for i in (meta['orders'][arg('chunk', '0')]):
        sc.frame_set(i + 1)
        bpy.context.view_layer.update()
        got = snapshot()
        worst_of({k.split('|', 1)[1]: ref[k] for k in ref.files if k.startswith('%d|' % i)}, got, store, 'child', i + meta['f0'])
    json.dump({'%s' % k[1]: v for k, v in store.items()}, open(arg('out'), 'w'))
    sys.exit(0)

# ====================================================================== PARENT
sys.path.insert(0, HERE)
import modular_builder as MB            # noqa: E402
import production_bake as PB            # noqa: E402
import body_capsules as BC              # noqa: E402
import cloth_springs as CS              # noqa: E402

FILM = arg('film', 'fight-bench')
TL = json.load(open(os.path.join(REPO, 'output', FILM + '.timeline.json')))
FPS = TL['clock']['fps'] if isinstance(TL.get('clock'), dict) else 24
f0, f1 = (int(v) for v in arg('frames', '100-300').split('-'))
f1 = min(f1, len(TL['frames']) - 1)
sub = dict(TL, frames=TL['frames'][f0:f1 + 1])                           # the stretch, frame 0 of it = Blender frame 1
N = len(sub['frames'])
FILMJ = json.load(open(os.path.join(REPO, 'film', FILM + '.json')))
recipes = dict(kv.split('=', 1) for kv in (arg('recipes', '') or '').split(',') if '=' in kv)
if '--no-key-bones' in ARGV:
    MB.Rig.key_bones = lambda self, frame: None                         # the reviewer's claim, made true on purpose

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = int(FPS)
sc.frame_start, sc.frame_end = 1, N

rigs, chars, PACT = {}, {}, []
for aid in sub['frames'][0]['actors']:
    rid = recipes.get(aid) or (FILMJ.get('cast') or {}).get(aid, {}).get('recipe') or 'ronin-reference'
    recipe = MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', rid + '.json'))
    ch = MB.build(recipe, name='PC_' + aid)
    ch['objects'] = [o for o in ch['objects'] if o.get('pc_recipe') != 'katana_sheathed']
    rigs[aid], chars[aid] = ch['rig'], ch
    print('[replay] %s -> %s: %d parts' % (aid, rid, len(ch['objects'])))
for aid, rig in rigs.items():
    ch = chars[aid]
    tam = {'rSleeve': [o for o in ch['objects'] if o.get('pc_recipe') == 'tamoto_wide' and o.get('pc_socket', '').endswith('.R')],
           'lSleeve': [o for o in ch['objects'] if o.get('pc_recipe') == 'tamoto_wide' and o.get('pc_socket', '').endswith('.L')]}
    springs = CS.ClothSprings(rig, BC.BodyCapsules(rig), fps=FPS, panels=tam, body=BC.BodyCapsules(rig, shrink=0.035))
    PACT.append(PB.Actor(aid, rig, ch['objects'], draw=None, springs=springs, caps=BC.BodyCapsules(rig)))

print('[replay] baking frames %d-%d (%d frames) through production_bake.solve' % (f0, f1, N))
BAKE = PB.solve(sub, PACT, FPS, checks=True)

# ---- which frames: strikes, and shuffled orders
contacts = []
for F in FILMJ.get('fights') or []:
    for r in F.get('_plan') or []:
        if r.get('contact') is not None:
            contacts.append(int(round(r['contact'] * FPS)) - f0)
want = {0, N - 1, N // 2}
for c in contacts:
    for d in (-6, -3, 0, 2, 5):
        if 0 <= c + d < N:
            want.add(c + d)
rng = random.Random(7)
while len(want) < int(arg('tests', '40')):
    want.add(rng.randrange(N))
tests = sorted(want)
shuffled = tests[:]
rng.shuffle(shuffled)
shuffled = [N - 1] + [i for i in shuffled if i != N - 1]
print('[replay] %d test frames; shuffled order starts %s' % (len(tests), shuffled[:10]))

# ---- the DIRECT POSE: joints from the bake, bones synced, nothing keyed
REF = {}
for i in tests:
    for aid, rig in rigs.items():
        r = BAKE['actors'].get(aid)
        if not r or r['J'][i] is None:
            continue
        for n, v in r['J'][i].items():
            e = rig.J[n]
            e.location = v[:3]
            e.rotation_euler = v[3:6]
        bpy.context.view_layer.update()
        rig.sync_bones()
    bpy.context.view_layer.update()
    REF[i] = snapshot()

# ---- the real keying
for i in range(N):
    sc.frame_set(i + 1)
    PB.apply(BAKE, i, PACT)

store = {}
tset = set(tests)


def visit(order, phase, only_tests=True):
    for i in order:
        sc.frame_set(i + 1)
        if only_tests and i not in tset:
            continue
        bpy.context.view_layer.update()
        worst_of(REF[i], snapshot(), store, phase, i + f0)


visit(range(N), 'forward playback')                                    # frame 1, 2, 3 ... as a render of the whole stretch
visit([0] + list(range(N - 1, -1, -1)), 'backward jump')               # to the start, then every frame downwards
visit(shuffled, 'out of order')                                        # the last frame first, then jumps
# ---- two fresh Blender processes: split render chunks
tmp = tempfile.mkdtemp(prefix='replay_')
blend = os.path.join(tmp, 'baked.blend')
bpy.ops.wm.save_as_mainfile(filepath=blend, copy=True)
half = len(shuffled) // 2
rng2 = random.Random(11)
chunks = {'0': shuffled[:half], '1': shuffled[half:]}
for k in chunks:
    rng2.shuffle(chunks[k])
npz = {'%d|%s' % (i, name): a for i, snap in REF.items() for name, a in snap.items()}
npz['meta'] = np.array(json.dumps({'blend': blend, 'orders': chunks, 'f0': f0}))
np.savez(os.path.join(tmp, 'ref.npz'), **npz)
child_ok = True
for k in chunks:
    outp = os.path.join(tmp, 'child%s.json' % k)
    cmd = [bpy.app.binary_path, '-b', '--python-exit-code', '1', '-P', os.path.abspath(__file__), '--', '--child',
           os.path.join(tmp, 'ref.npz'), '--chunk', k, '--out', outp]
    rc = subprocess.run(cmd, capture_output=True, text=True)
    if rc.returncode != 0 or not os.path.exists(outp):
        child_ok = False
        print('[replay] CHILD %s FAILED (rc %d): %s' % (k, rc.returncode, (rc.stdout + rc.stderr).strip()[-300:]))
        continue
    for name, (d, fr) in ((n, v) for n, v in json.load(open(outp)).items()):
        key = ('separate process (split chunks)', name)
        if d > store.get(key, (-1, 0))[0]:
            store[key] = (d, fr)

# ---- report
PHASES = ['forward playback', 'backward jump', 'out of order', 'separate process (split chunks)']
objs = {o.name: o for o in bpy.data.objects if o.type == 'MESH' and '_PC_' in o.name}
rows, bad = [], []
for ph in PHASES:
    for name in sorted(n for (p_, n) in store if p_ == ph):
        d, fr = store[(ph, name)]
        o = objs[name]
        rows.append({'phase': ph, 'part': name, 'kind': 'skinned' if is_skinned(o) else 'rigid', 'max_mm': round(d * 1000, 4), 'frame': fr})
        if d > TOL:
            bad.append(rows[-1])
print('[replay] %s frames %d-%d: playback vs the direct pose, max vertex distance (mm), tolerance %.2f mm' % (FILM, f0, f1, TOL * 1000))
for ph in PHASES:
    for kind in ('rigid', 'skinned'):
        ks = [r for r in rows if r['phase'] == ph and r['kind'] == kind]
        if ks:
            w = max(ks, key=lambda r: r['max_mm'])
            print('  %-32s %-8s %3d parts, worst %10.4f mm (%s, frame %d)' % (ph, kind, len(ks), w['max_mm'], w['part'], w['frame']))
if arg('json'):
    json.dump({'film': FILM, 'frames': [f0, f1], 'tol_mm': TOL * 1000, 'tests': len(tests), 'parts': rows}, open(arg('json'), 'w'), indent=1)
ok = not bad and child_ok
print('[replay] %s' % ('PASS: every rigid and skinned part within %.2f mm of the direct pose after forward playback, a backward jump, '
                       'an out-of-order frame and two fresh Blender processes' % (TOL * 1000) if ok else
                       'FAIL: %d part/phase(s) off by more than %.2f mm%s: %s' % (len(bad), TOL * 1000, '' if child_ok else ' (a child process failed)',
                                                                                 sorted({(r['phase'], r['part']) for r in bad})[:6])))
sys.exit(0 if ok else 1)
