"""HEAD VIEWS: front, three-quarter, profile and BACK of any recipe's head, one camera set, a side key.

    $B -b -t 4 -P blender/character/head_views.py -- --recipes ronin-doll,monk-doll --out output/boards/doll \
        [--pose neutral] [--hy 0.0 --hx 0.0] [--res 360] [--side 70]

Writes <out>/<recipe>__<front|three|side|back>.png. The cameras aim at the head bone's world position, so a held pose or a
turned head is framed the same way for every recipe.
"""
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


def main():
    out = arg('out', 'output/boards/doll')
    res = int(arg('res', 360))
    os.makedirs(out, exist_ok=True)
    for rn in arg('recipes').split(','):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', rn + '.json'))
        ov = dict(rec.get('pose_overrides') or {})
        if arg('hy'):
            ov['hy'] = float(arg('hy'))
        if arg('hx'):
            ov['hx'] = float(arg('hx'))
        pose = arg('pose', 'neutral')
        ch = MB.build(rec, pose=pose, pose_overrides=ov if pose == 'neutral' else None)
        MB.studio(scene, arg('light', 'neutral'))
        MB.render_settings(scene, f'{res}x{res}', int(arg('samples', 20)))
        L = bpy.data.lights.new('side', 'AREA')
        L.energy, L.size = float(arg('side', 70)), 1.2
        o_ = bpy.data.objects.new('side', L)
        o_.location = (1.6, -0.6, 1.9)
        o_.rotation_euler = (Vector((0.0, 0.0, 1.65)) - Vector(o_.location)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(o_)
        bpy.context.view_layer.update()
        hj = ch['joints']['head']
        cen = hj.matrix_world @ Vector((0, 0.0, 0.0))
        cen = Vector((cen.x, cen.y, cen.z + 0.14))
        d = float(arg('dist', 0.75))
        views = (('front', 0), ('three', 38), ('side', 90), ('back', 180))
        if arg('sweep'):
            views = ()
            for nm, o2 in (('yaw+60', {'hy': 1.047}), ('yaw-60', {'hy': -1.047}), ('nod-down', {'hx': 0.55}), ('nod-up', {'hx': -0.35}), ('strike', {'hx': 0.25, 'hy': 0.5, 'tx': 0.3})):
                ch['rig'].pose('neutral', **dict(ov, **o2))
                bpy.context.view_layer.update()
                hj = ch['joints']['head']
                cen = hj.matrix_world @ Vector((0, 0.0, 0.0))
                cen = Vector((cen.x, cen.y, cen.z + 0.14))
                a = math.radians(25)
                MB.camera(scene, (cen.x - math.sin(a) * d, cen.y - math.cos(a) * d, cen.z), cen, 80)
                MB.render(scene, os.path.join(out, f'{rn}__sweep-{nm}.png'))
        for nm, az in views:
            a = math.radians(az)
            MB.camera(scene, (cen.x - math.sin(a) * d, cen.y - math.cos(a) * d, cen.z), cen, 80)
            MB.render(scene, os.path.join(out, f'{rn}__{nm}.png'))


if __name__ == '__main__':
    main()
