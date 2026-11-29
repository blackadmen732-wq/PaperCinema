"""FACE SWAP PROOF: one head, one held pose, two faces, the same three cameras; the mount landmarks compared in mm.

    $B -b -t 4 -P blender/character/face_swap.py -- --recipe ronin-ai --faces face-oval,face-square \
        --out output/boards/swap [--res 420] [--hy 0.3 --hx 0.08]

Writes <out>/<face>__<front|three|side>.png and prints, per landmark (brow, temple_l, temple_r, chin), the world x/z of
each face's mount vertex, the difference between the faces in mm, and the plate's measured vertex at that landmark.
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


def main():
    out = arg('out', 'output/boards/swap')
    res = int(arg('res', 420))
    os.makedirs(out, exist_ok=True)
    held = {'hy': float(arg('hy', 0.0)), 'hx': float(arg('hx', 0.0))}
    seen = {}
    for fid in arg('faces').split(','):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', arg('recipe', 'ronin-ai') + '.json'))
        rec['face'] = fid
        ov = dict(rec.get('pose_overrides') or {}, **held)
        ch = MB.build(rec, pose='neutral', pose_overrides=ov)
        pl = next(o for o in ch['objects'] if o.get('pc_face'))
        info = json.loads(pl['pc_face_info'])
        # the plate's own vertices at the landmarks (rest space: the plate is rigid on the head, so these ARE the mount)
        vs = [v.co for v in pl.data.vertices]
        meas = {}
        for k, (x, z) in info['landmarks'].items():
            v = min(vs, key=lambda c: (c.x - x) ** 2 + (c.z - z) ** 2)
            meas[k] = (round(v.x, 5), round(v.z, 5), round(math.hypot(v.x - x, v.z - z) * 1000, 3))
        seen[fid] = (info['landmarks'], meas, info)
        MB.studio(scene, 'neutral')
        MB.render_settings(scene, f'{res}x{res}', int(arg('samples', 20)))
        L = bpy.data.lights.new('side', 'AREA')
        L.energy, L.size = float(arg('side', 110)), 1.2
        o_ = bpy.data.objects.new('side', L)
        o_.location = (1.6, -0.6, 1.75)
        o_.rotation_euler = (Vector((0.0, -0.05, 1.6)) - Vector(o_.location)).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(o_)
        bpy.context.view_layer.update()
        hd = ch['joints']['head'].matrix_world
        tgt = hd @ Vector((info['cx'], -0.03, info['eye_z'] - 1.50 + 0.0)) if False else \
            ch['joints']['head'].matrix_world @ (Vector((info['cx'], -0.06, info['eye_z'] - 0.02)) - ch['joints']['head'].matrix_world.inverted().translation * 0
                                                 - Vector((0, 0, 0)))
        # the head joint's rest position: the held pose moves the head, so aim the cameras at the plate's world centre
        cen = sum((pl.matrix_world @ v for v in vs), Vector()) / len(vs)
        for nm, az in (('front', 0), ('three', 38), ('side', 90 + math.degrees(held['hy']))):
            a = math.radians(az)
            d = 0.62
            MB.camera(scene, (cen.x - math.sin(a) * d, cen.y - math.cos(a) * d, cen.z), cen, 85)
            MB.render(scene, os.path.join(out, f'{fid}__{nm}.png'))
    f0, f1 = list(seen)[:2]
    print('SWAP landmark            %-12s %-12s  diff_mm   (mesh vertex nearest the landmark: offset mm)' % (f0, f1))
    for k in seen[f0][0]:
        a, b = seen[f0][0][k], seen[f1][0][k]
        d = math.hypot(a[0] - b[0], a[1] - b[1]) * 1000
        print('SWAP %-10s x,z=(%.4f,%.4f) (%.4f,%.4f)  %.3f   %.3f / %.3f' % (k, a[0], a[1], b[0], b[1], d, seen[f0][1][k][2], seen[f1][1][k][2]))
    for f in seen:
        i = seen[f][2]
        print('SWAP', f, 'stretch', i['stretch'], 'temple_span', round(i['temple_span'], 4), 'tucked', i['tucked'])


if __name__ == '__main__':
    main()
