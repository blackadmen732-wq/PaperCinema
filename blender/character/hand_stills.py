"""Hand stills: the paper hand alone or on a real recipe, several states and views, close, one light.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/hand_stills.py -- --recipe hand-test --states open,relaxed,fist,sword-grip \
        --side l --out output/hands/alone [--views front,three-quarter,palm] [--variant slim] [--light neutral] \
        [--pose neutral] [--arm "rsx=-1.2,rex=-0.5"] [--res 900x900] [--samples 32]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402

arg, flag = MB.arg, MB.flag


def parse(kv):
    out = {}
    for it in (kv or '').split(','):
        if '=' in it:
            k, v = it.split('=')
            try:
                out[k] = float(v)
            except ValueError:
                out[k] = v
    return out


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    rname = arg('recipe', 'hand-test')
    p = os.path.join(MB.REPO, 'library', 'character-recipes', rname + '.json')
    recipe = MB.load_recipe(p)
    if arg('variant'):
        for e in recipe['parts']:
            if e['part'] == 'hand_paper':
                e.setdefault('params', {})['variant'] = arg('variant')
    side = arg('side', 'l')
    sg = 1 if side == 'l' else -1
    over = parse(arg('arm'))
    ch = MB.build(recipe, pose=arg('pose', 'neutral'), pose_overrides=over or recipe.get('pose_overrides'))
    rig = ch['rig']
    MB.studio(scene, arg('light', 'neutral'))
    MB.render_settings(scene, arg('res', '900x900'), int(arg('samples', 32)))
    out = arg('out', 'output/hands/still')
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    dist = float(arg('dist', 0.62))
    for st in arg('states', 'relaxed').split(','):
        try:
            st = float(st)
        except ValueError:
            pass
        pose = dict(MB.BASE)
        pose.update(MB.POSES.get(arg('pose', 'neutral'), {}))
        pose.update(over)
        pose[side + 'hand'] = st
        rig.pose(pose)
        bpy.context.view_layer.update()
        H = rig.J[side + 'H'].matrix_world
        centre = H @ Vector((0, 0, -0.085 * 1.0))
        for view in arg('views', 'front,three-quarter').split(','):
            # views are about the HAND: palm = looking at the palm side, back = at the back, edge = thumb side
            a = {'front': 0, 'three-quarter': 40, 'side': 90, 'palm': 0, 'back': 0}.get(view, 0)
            if view == 'palm':
                dirv = H.to_3x3() @ Vector((-sg, 0, 0))
            elif view == 'back':
                dirv = H.to_3x3() @ Vector((sg, 0, 0))
            elif view == 'edge':
                dirv = H.to_3x3() @ Vector((0, -1, 0))
            else:
                dirv = Vector((-math.sin(math.radians(a)), -math.cos(math.radians(a)), 0.15))
            cam = centre + dirv.normalized() * dist
            MB.camera(scene, cam, centre, float(arg('lens', 70)))
            MB.render(scene, f'{out}-{st}-{view}.png')


main()
