"""EXPRESSION SHEET: every expression mask of a recipe, same camera, one tile each.

    $B -b -t 4 -P blender/character/face_expr_sheet.py -- --recipe ronin-doll-expr --out output/boards/expr [--res 360]
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402
import face_plate as FP  # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


def main():
    out = arg('out', 'output/boards/expr')
    res = int(arg('res', 360))
    os.makedirs(out, exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', arg('recipe', 'ronin-doll-expr') + '.json'))
    ch = MB.build(rec, pose='neutral')
    MB.studio(scene, 'neutral')
    MB.render_settings(scene, f'{res}x{res}', int(arg('samples', 20)))
    L = bpy.data.lights.new('side', 'AREA')
    L.energy, L.size = float(arg('side', 50)), 1.2
    o_ = bpy.data.objects.new('side', L)
    o_.location = (1.6, -0.6, 1.9)
    o_.rotation_euler = (Vector((0.0, 0.0, 1.62)) - Vector(o_.location)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(o_)
    bpy.context.view_layer.update()
    cen = ch['joints']['head'].matrix_world @ Vector((0, 0.0, 0.0))
    cen = Vector((cen.x, cen.y, cen.z + 0.10))
    for nm in FP.faceplates(ch):
        FP.set_face(ch, nm)
        for view, az in (('front', 0), ('three', 35)):
            a = math.radians(az)
            MB.camera(scene, (cen.x - math.sin(a) * 0.62, cen.y - math.cos(a) * 0.62, cen.z), cen, 85)
            MB.render(scene, os.path.join(out, f'{nm}__{view}.png'))


if __name__ == '__main__':
    main()
