"""LINE-UP: several recipes standing side by side in one still (a cast board).

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P blender/character/lineup.py -- --recipes farmer,merchant,grey-ronin --out output/parts/lineup.png \
        [--res 1280x720] [--samples 48] [--light neutral|cinematic] [--gap 0.8] [--pose neutral] [--lens 60]

Every name is a library/character-recipes/<name>.json. Same pose, same light, same camera for all of them.
--face <name>[,<name>] adds a "face" cast option (see docs/PARTS.md "Faces apart"); not used here.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402

arg = MB.arg


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    names = [n for n in arg('recipes', '').split(',') if n]
    gap = float(arg('gap', 0.85))
    x0 = -gap * (len(names) - 1) / 2
    objs = []
    for i, n in enumerate(names):
        r = MB.load_recipe(os.path.join(REPO, 'library', 'character-recipes', n + '.json'))
        ch = MB.build(r, pose=arg('pose', 'neutral'), pose_overrides=r.get('pose_overrides'),
                      location=(x0 + i * gap, 0, 0), name=n.replace('-', '_'))
        objs += ch['objects']
    MB.studio(sc, arg('light', 'neutral'))
    MB.render_settings(sc, arg('res', '1280x720'), int(arg('samples', 48)))
    width = gap * len(names)
    dist = float(arg('dist', 0) or max(5.5, width * 1.9))
    MB.camera(sc, (0, -dist, 1.05), (0, 0, 0.95), float(arg('lens', 55)))
    out = os.path.abspath(arg('out', 'output/parts/lineup.png'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    MB.render(sc, out)
    print('wrote', out)


main()
