"""FOLD COMPARE: a folded board part (library/paper-parts.json) rendered ALONE and ON A REAL BODY, same lens and light.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/fold_compare.py -- --parts sandal_waraji,boot_tabi --body kojiro-ai2 \
        --out output/fold [--pose neutral] [--light neutral] [--res 360] [--samples 24] [--alone-only]

Per part writes <out>/<part>-alone-3q.png, -alone-side.png, <part>-<body>-front.png, -<body>-3q.png and a JSON with the
part's box in metres (a number, not an impression).  Sheet: python3 tools/fold_sheet.py (board crop | alone | on body).
--drop SLOT[,SLOT] drops slots of the body first (feet replace the foot section); default: the part's own slot unless 'armor'.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402
import part_registry as reg  # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


SURF = {'angle': 36.0, 'ink': 0.85, 'width': 0.003, 'light': 0.55, 'mottle': 0.12, 'mottle_scale': 7.0, 'ao': 0.35}
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))


def box(objs):
    lo, hi = Vector((9e9,) * 3), Vector((-9e9,) * 3)
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        if o.type != 'MESH' or o.get('pc_internal'):
            continue
        ev = o.evaluated_get(dg)
        for v in ev.data.vertices:
            w = ev.matrix_world @ v.co
            lo = Vector(map(min, lo, w)); hi = Vector(map(max, hi, w))
    return lo, hi


def shoot(sc, lo, hi, out, ang, lift, k, lens=70):
    c = (lo + hi) / 2
    size = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z)
    d = size * k
    a = math.radians(ang)
    MB.camera(sc, (c.x - math.sin(a) * d, c.y - math.cos(a) * d, c.z + lift * d), (c.x, c.y, c.z), lens)
    MB.render(sc, out)


def on_body(recipe, pids, label, sc, out, res, samples, pose):
    recipe.setdefault('surface', SURF)
    ch = MB.build(recipe, pose=pose, pose_overrides=recipe.get('pose_overrides'))
    MB.studio(sc, arg('light', 'neutral'))
    MB.render_settings(sc, f'{res}x{res}', samples)
    for pid in pids:
        mine = [o for o in ch['objects'] if o.get('pc_recipe') == pid]
        if not mine:
            print('[fold] %s: not in %s' % (pid, label))
            continue
        lo, hi = box(mine)
        pad = max(hi.x - lo.x, hi.y - lo.y, hi.z - lo.z) * 0.15
        lo2, hi2 = lo - Vector((pad, pad, pad)), hi + Vector((pad, pad, pad))
        print('[fold] %s on %s: %.3f x %.3f x %.3f m, z %.3f..%.3f' % (pid, label, *(hi - lo), lo.z, hi.z))
        shoot(sc, lo2, hi2, f'{out}/{pid}-{label}-front.png', 0, 0.12, 3.0)
        shoot(sc, lo2, hi2, f'{out}/{pid}-{label}-3q.png', 38, 0.22, 3.0)
    mod = [o for o in ch['objects']]
    lo, hi = box(mod)
    c = (lo + hi) / 2
    for nm, ang in (('full-front', 0), ('full-3q', 38)):
        shoot(sc, lo, hi, f'{out}/_{label}-{nm}.png', ang, 0.05, 2.4)


def main():
    parts = arg('parts').split(',') if arg('parts') else [e['part'] for e in json.load(open(arg('recipe')))['add']]
    out = arg('out', 'output/fold')
    res = int(arg('res', 360))
    samples = int(arg('samples', 24))
    body = arg('body', 'kojiro-ai2')
    pose = arg('pose', 'neutral')
    os.makedirs(out, exist_ok=True)
    report = {}
    for pid in parts:
        spec = reg.PARTS[pid]
        if '--no-alone' in ARGV:
            continue
        # ---- alone: just this part (left side), on the rig, no body
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        ent = {'part': pid, **({'params': json.loads(arg('params'))} if arg('params') else {})}
        if len(spec['socket']) > 1:
            ent['sockets'] = [spec['socket'][0]]
        ch = MB.build({'id': 'alone', 'parts': [ent], 'surface': SURF}, pose='neutral')
        MB.studio(sc, arg('light', 'neutral'))
        MB.render_settings(sc, f'{res}x{res}', samples)
        lo, hi = box(ch['objects'])
        report[pid] = {'min': list(lo), 'max': list(hi), 'size_m': list(hi - lo)}
        print('[fold] %s alone %.3f x %.3f x %.3f m, z %.3f..%.3f' % (pid, *(hi - lo), lo.z, hi.z))
        shoot(sc, lo, hi, f'{out}/{pid}-alone-3q.png', 38, 0.22, 2.7)
        shoot(sc, lo, hi, f'{out}/{pid}-alone-side.png', 90, 0.10, 2.7)
        if '--alone-only' in ARGV or '--no-alone' in ARGV:
            continue
        # ---- on a real body
        if arg('recipe'):
            continue                                   # a recipe is built once, after the loop
        bpy.ops.wm.read_factory_settings(use_empty=True)
        sc = bpy.context.scene
        tmp = {'id': body + '-' + pid, 'extends': os.path.join(REPO, 'library', 'character-recipes', body + '.json')}
        drop = arg('drop')
        if drop:
            tmp['drop'] = drop.split(',')
        tmp['add'] = [{'part': pid, **({'params': json.loads(arg('params'))} if arg('params') else {})}]
        tmp['surface'] = SURF
        tp = os.path.join(out, '_tmp-recipe.json')
        json.dump(tmp, open(tp, 'w'))
        on_body(MB.load_recipe(tp), [pid], body, sc, out, res, samples, pose)
    if arg('recipe'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        recipe = MB.load_recipe(os.path.abspath(arg('recipe')))
        on_body(recipe, parts, recipe['id'], bpy.context.scene, out, res, samples, pose)
    json.dump(report, open(f'{out}/boxes.json', 'w'), indent=1)


main()
