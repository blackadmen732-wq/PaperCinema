"""FACE COMPARE: render each face plate alone and on real heads, front and three-quarter, same cameras and light.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    nice $B -b -t 2 -P blender/character/face_compare.py -- --faces face-oval,face-fox \
        --recipes ronin-ai,monk-ai --out output/boards/faces [--res 320] [--samples 20]
    python3 tools/face_sheet.py --out output/boards/compare-faces.png        # the sheet with the board crop beside

Writes <out>/<face>__alone.png and <out>/<face>__<recipe>__<front|three>.png, plus <face>__<recipe>.json (the fit).
Real bodies only: each character is built by modular_builder from its recipe with "face" set.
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


def plate_of(ch):
    return next((o for o in ch['objects'] if o.get('pc_face')), None)


def shoot(scene, target, dist, az_deg, lens, path, h_off=0.0):
    a = math.radians(az_deg)
    MB.camera(scene, (target.x - math.sin(a) * dist, target.y - math.cos(a) * dist, target.z + h_off), target, lens)
    MB.render(scene, path)


def main():
    out = arg('out', 'output/boards/faces')
    res = int(arg('res', 320))
    recipes = arg('recipes', 'ronin-ai,monk-ai').split(',')
    light = arg('light', 'neutral')
    os.makedirs(out, exist_ok=True)
    for fid in arg('faces').split(','):
        for ri, rn in enumerate(recipes):
            bpy.ops.wm.read_factory_settings(use_empty=True)
            scene = bpy.context.scene
            rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', rn + '.json'))
            rec['face'] = fid
            ch = MB.build(rec, pose='neutral', pose_overrides=rec.get('pose_overrides'))
            MB.studio(scene, light)
            if arg('side'):                   # a low key from the side: the rig review asked for side light so shell, plate and ears separate
                L = bpy.data.lights.new('side', 'AREA')
                L.energy, L.size, L.color = float(arg('side')), 1.2, (1.0, 0.93, 0.82)
                o_ = bpy.data.objects.new('side', L)
                o_.location = (1.6, -0.6, 1.75)
                o_.rotation_euler = (Vector((0.0, -0.05, 1.6)) - Vector(o_.location)).to_track_quat('-Z', 'Y').to_euler()
                scene.collection.objects.link(o_)
            MB.render_settings(scene, f'{res}x{res}', int(arg('samples', 20)))
            pl = plate_of(ch)
            info = json.loads(pl['pc_face_info'])
            json.dump(info, open(os.path.join(out, f'{fid}__{rn}.json'), 'w'))
            tgt = Vector((info['cx'], -0.06, info['eye_z'] - 0.02))
            dist = 0.62
            if ri == 0:                       # the plate alone: everything else hidden, same camera
                for o in ch['objects']:
                    o.hide_render = o is not pl
                shoot(scene, tgt, 0.40, 0, 85, os.path.join(out, f'{fid}__alone.png'))
                for o in ch['objects']:
                    o.hide_render = False
            shoot(scene, tgt, dist, 0, 85, os.path.join(out, f'{fid}__{rn}__front.png'))
            shoot(scene, tgt, dist, 38, 85, os.path.join(out, f'{fid}__{rn}__three.png'))


if __name__ == '__main__':
    main()
