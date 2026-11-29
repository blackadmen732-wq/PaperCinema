"""REPLAY CHECK: does the baked playback show the same paper whatever order the frames are visited in?

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  node tools/timeline.mjs film/fight-bench.json
  $B -b --python-exit-code 1 -P blender/bench/replay_check.py -- [--film fight-bench] [--frames 100-300]
        [--recipes hero=kojiro-ai2,target=ronin-ai] [--tests 40] [--tol-mm 5] [--json out.json]

An outside review claimed the bake keys the joint empties but not the deform bones, so skinned paper (kimono,
hakama, sleeves) drifts on playback: it stays in the LAST pose that was synced while the rigid parts follow the
keyed empties. production_bake.apply() calls rig.sync_bones() and rig.key_bones(f) since 3aec003. This proves it:

  1. build the characters the way blender/film_modular.py does (MB.build of the recipe, cloth springs, body capsules)
  2. solve a stretch of the film with production_bake.solve (the real bake: keep-out, springs, ground)
  3. REFERENCE: for each test frame set every joint empty straight from the bake, sync_bones(), evaluate every mesh
     (rigid parts and skinned ones, sleeves and hakama included) in world space. Nothing is keyed yet: this is the
     truth the playback has to reproduce
  4. key the whole stretch with production_bake.apply (the real keying)
  5. REPLAY: frame_set to the test frames OUT OF ORDER (backward, jumps, the last frame first), evaluate the same
     meshes, compare vertex by vertex with the reference
  6. print the worst vertex distance per part and per character (mm); exit 1 above --tol-mm (default 5)

--no-key-bones turns rig.key_bones into a no-op (the bug the review described): the bench must then FAIL with metres.
"""
import json
import math
import os
import random
import sys

import bpy
from mathutils import Vector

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
TL = json.load(open(os.path.join(REPO, 'output', FILM + '.timeline.json')))
FPS = TL['clock']['fps'] if isinstance(TL.get('clock'), dict) else 24
f0, f1 = (int(v) for v in arg('frames', '100-300').split('-'))
f1 = min(f1, len(TL['frames']) - 1)
sub = dict(TL, frames=TL['frames'][f0:f1 + 1])                           # the stretch, frame 0 of it = Blender frame 1
N = len(sub['frames'])
FILMJ = json.load(open(os.path.join(REPO, 'film', FILM + '.json')))
recipes = {}
for kv in (arg('recipes', '') or '').split(','):
    if '=' in kv:
        k, v = kv.split('=', 1)
        recipes[k] = v
if '--no-key-bones' in ARGV:
    MB.Rig.key_bones = lambda self, frame: None                         # the reviewer's claim, made true on purpose

bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = int(FPS)
sc.frame_start, sc.frame_end = 1, N

# ---------------------------------------------------------------- characters (as film_modular builds them)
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

# ---------------------------------------------------------------- the real bake
print('[replay] baking frames %d-%d (%d frames) through production_bake.solve' % (f0, f1, N))
BAKE = PB.solve(sub, PACT, FPS, checks=True)


def meshes(aid):
    return [o for o in chars[aid]['objects'] if o.type == 'MESH']


def is_skinned(o):
    return any(m.type == 'ARMATURE' for m in o.modifiers)


def snapshot():
    """{(aid, object name): [world vertex positions]} of every evaluated mesh."""
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for aid in rigs:
        for o in meshes(aid):
            ev = o.evaluated_get(dg)
            me = ev.to_mesh()
            mw = ev.matrix_world.copy()
            out[(aid, o.name)] = [tuple(mw @ v.co) for v in me.vertices]
            ev.to_mesh_clear()
    return out


# ---------------------------------------------------------------- which frames: strikes, and a shuffled order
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
order = sorted(want)
rng.shuffle(order)
order = [N - 1] + [i for i in order if i != N - 1]                       # the last frame first, then jumps in any order
print('[replay] %d test frames, visited in this order: %s' % (len(order), order[:12] + ['...']))

# ---------------------------------------------------------------- reference: joints from the bake, bones synced, nothing keyed
REF = {}
for i in order:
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

# ---------------------------------------------------------------- the real keying, then replay out of order
for i in range(N):
    sc.frame_set(i + 1)
    PB.apply(BAKE, i, PACT)
worst = {}                                  # (aid, object) -> (max distance m, frame)
for i in order:
    sc.frame_set(i + 1)
    bpy.context.view_layer.update()
    cur = snapshot()
    for key, ref in REF[i].items():
        got = cur[key]
        d = max((Vector(a) - Vector(b)).length for a, b in zip(ref, got)) if ref else 0.0
        if d > worst.get(key, (-1, 0))[0]:
            worst[key] = (d, i + f0)

# ---------------------------------------------------------------- report
bad = []
rows = []
for aid in rigs:
    for o in meshes(aid):
        d, fr = worst.get((aid, o.name), (0.0, 0))
        rows.append({'actor': aid, 'part': o.name, 'kind': 'skinned' if is_skinned(o) else 'rigid',
                     'max_mm': round(d * 1000, 3), 'frame': fr})
        if d > TOL:
            bad.append(rows[-1])
print('[replay] %s frames %d-%d: playback vs the pose each frame was baked with, max vertex distance per part (mm)' % (FILM, f0, f1))
for aid in rigs:
    mine = [r for r in rows if r['actor'] == aid]
    for kind in ('rigid', 'skinned'):
        ks = [r for r in mine if r['kind'] == kind]
        if ks:
            w = max(ks, key=lambda r: r['max_mm'])
            print('  %-8s %-8s %3d parts, worst %9.3f mm (%s, frame %d)' % (aid, kind, len(ks), w['max_mm'], w['part'], w['frame']))
    for r in sorted(mine, key=lambda r: -r['max_mm'])[:6]:
        print('      %-34s %-8s %9.3f mm  frame %d' % (r['part'][:34], r['kind'], r['max_mm'], r['frame']))
if arg('json'):
    json.dump({'film': FILM, 'frames': [f0, f1], 'tol_mm': TOL * 1000, 'parts': rows, 'tests': len(order)}, open(arg('json'), 'w'), indent=1)
print('[replay] %s' % ('FAIL: %d part(s) off by more than %.0f mm: %s' % (len(bad), TOL * 1000, sorted({r['part'] for r in bad})[:8])
                       if bad else 'PASS: every rigid and skinned part within %.0f mm of its baked pose' % (TOL * 1000)))
sys.exit(1 if bad else 0)
