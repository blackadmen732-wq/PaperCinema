"""BOARD STILLS: the proof for one generated look-board part, in Blender with the real generated body.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/board_stills.py -- --recipe library/character-recipes/ronin-ai-board.json \
        --parts strap_sandal_L_t1,strap_sandal_R_t1 --name strap-sandal [--pad 1.7] [--res 560] [--light cinematic]

Writes output/boards/3d/<name>-{alone-front,alone-q,on-front,on-q}.png and <name>.json (the box of the part in metres):
the part alone (everything else hidden), then on the body, from the front and from three-quarters, one camera
rule for all (distance from the part's own size), so every part is judged the same way.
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

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


def box(objs):
    lo, hi = Vector((9, 9, 9)), Vector((-9, -9, -9))
    dg = bpy.context.evaluated_depsgraph_get()
    for o in objs:
        ev = o.evaluated_get(dg)
        for v in ev.data.vertices:
            w = ev.matrix_world @ v.co
            lo = Vector(map(min, lo, w))
            hi = Vector(map(max, hi, w))
    return lo, hi


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    recipe = MB.load_recipe(os.path.abspath(arg('recipe')))
    ch = MB.build(recipe, pose=arg('pose', 'neutral'), pose_overrides=recipe.get('pose_overrides'))
    MB.studio(sc, arg('light', 'neutral'))
    r = int(arg('res', 560))
    MB.render_settings(sc, f'{r}x{r}', int(arg('samples', 32)))
    ids = arg('parts').split(',')
    name = arg('name', ids[0])
    outd = os.path.abspath(arg('outdir', 'output/boards/3d'))
    os.makedirs(outd, exist_ok=True)
    meshes = [o for o in ch['objects'] if o.type == 'MESH']
    mine = [o for o in meshes if o.get('pc_recipe') in ids]
    if not mine:
        raise SystemExit('no object of ' + str(ids))
    lo, hi = box(mine)
    c, ext = (lo + hi) / 2, max(hi.x - lo.x, hi.z - lo.z)
    lens, pad = 70, float(arg('pad', 1.7))
    pad_on = float(arg('pad_on', 1.15))
    d_alone = pad * ext * lens / 36.0
    d_on = pad_on * max(ext, 0.30) * lens / 36.0
    json.dump({'parts': ids, 'min': list(lo), 'max': list(hi), 'size_m': list(hi - lo)},
              open(os.path.join(outd, name + '.json'), 'w'), indent=1)
    print('[stills] %s box %.3f x %.3f x %.3f m, z %.3f..%.3f' % (name, *(hi - lo), lo.z, hi.z))
    allv = {o: o.hide_render for o in meshes}
    for mode in ('alone', 'on'):
        for o in meshes:
            o.hide_render = (o not in mine) if mode == 'alone' else allv[o]
        d = d_alone if mode == 'alone' else d_on
        for shot, ang in (('front', 0), ('q', 35)):
            a = math.radians(ang)
            MB.camera(sc, (c.x - math.sin(a) * d, c.y - math.cos(a) * d, c.z + 0.04 * ext), (c.x, c.y, c.z), lens)
            MB.render(sc, os.path.join(outd, f'{name}-{mode}-{shot}.png'))


main()
