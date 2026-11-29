"""FACE BAKE TEST: replay the engine's per-frame poses (tools/face_test_frames.mjs) on a character with expression masks,
key every joint and the mask visibility on every frame, then prove it frame by frame.

    $B -b -t 4 -P blender/character/face_bake_test.py -- --recipe ronin-doll-expr --frames output/boards/face-test-frames.json \
        --out output/boards/face-bake [--sheet 6]

Checks (printed as BAKE ...): exactly one mask visible on every frame; the visible mask is the one the engine named; the
frames are read in a shuffled order as well (a bake must not depend on playback order); at each swap the head's yaw away
from the camera. Writes a contact sheet of frames around the swaps.
"""
import json
import math
import os
import random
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
    out = arg('out', 'output/boards/face-bake')
    os.makedirs(out, exist_ok=True)
    data = json.load(open(arg('frames', 'output/boards/face-test-frames.json')))
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', arg('recipe', 'ronin-doll-expr') + '.json'))
    ch = MB.build(rec, pose='neutral')
    rig = ch['rig']
    scene.render.fps = int(data['fps'])
    scene.frame_start, scene.frame_end = 0, data['frames'][-1]['f']
    expect, yaw = {}, {}
    for fr in data['frames']:
        f, p = fr['f'], dict(fr['pose'])
        face = p.pop('face', None)
        rig.pose(p)
        for j in rig.J.values():
            for prop in ('location', 'rotation_euler', 'scale'):
                j.keyframe_insert(prop, frame=f)
        rig.key_bones(f)
        if face:
            FP.set_face(ch, face, frame=f)
            expect[f] = face
        else:
            expect[f] = expect.get(f - 1)
        bpy.context.view_layer.update()
        yaw[f] = math.degrees((rig.J['head'].matrix_world.to_euler('XYZ')[2]))
    # prove it: in order, then shuffled
    fs = [fr['f'] for fr in data['frames']]
    bad, swaps = [], []
    for order in (fs, random.Random(7).sample(fs, len(fs))):
        for f in order:
            vis = FP.visible_masks(ch, f)
            if vis != [expect[f]]:
                bad.append((f, vis, expect[f]))
    prev = None
    for f in fs:
        if expect[f] != prev:
            swaps.append((f, prev, expect[f], yaw[f]))
            prev = expect[f]
    print('BAKE frames=%d  frames with not-exactly-one-correct-mask (in order + shuffled): %d' % (len(fs), len(bad)))
    for f, a, b, y in swaps:
        print('BAKE swap at frame %d: %s -> %s, head yaw %.0f deg (0 = facing the camera)' % (f, a, b, y))
    # contact sheet: around each swap and the ends
    MB.studio(scene, 'neutral')
    MB.render_settings(scene, '300x300', 16)
    L = bpy.data.lights.new('side', 'AREA')
    L.energy, L.size = 50, 1.2
    o_ = bpy.data.objects.new('side', L)
    o_.location = (1.6, -0.6, 1.9)
    o_.rotation_euler = (Vector((0.0, 0.0, 1.62)) - Vector(o_.location)).to_track_quat('-Z', 'Y').to_euler()
    scene.collection.objects.link(o_)
    pick = sorted({0, 12, 20} | {s[0] + d for s in swaps[1:] for d in (-2, -1, 0, 1, 3)} | {60, 72})
    for f in pick:
        scene.frame_set(f)
        bpy.context.view_layer.update()
        cen = rig.J['head'].matrix_world @ Vector((0, 0.0, 0.0))
        cen = Vector((cen.x, cen.y, cen.z + 0.10))
        MB.camera(scene, (cen.x, cen.y - 0.62, cen.z), cen, 85)
        MB.render(scene, os.path.join(out, 'f%03d.png' % f))
    json.dump({'pick': pick, 'swaps': swaps, 'bad': bad}, open(os.path.join(out, 'result.json'), 'w'))


if __name__ == '__main__':
    main()
