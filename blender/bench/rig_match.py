"""RIG MATCH: does Blender pose EVERY joint where the engine does? (30 Nov: it did not. The two-hand grip turns the left
arm after the keyed pose (engine/motion.js poseAll: solveArm + gripHand); the timeline carried the keyed channels, so
in every render the left hand floated off the handle: 23-25 cm from the engine's (median), up to 60 cm, on the anime
duel, with every other joint at 0.00 cm. Fixed by exporting the pose as solved (engine/figure.js solvedArms).)

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  $B -b --python-exit-code 1 -P blender/bench/rig_match.py -- --film anime-duel [--who target] [--frames 0-948]

Poses the shared rig (modular_builder.Rig) with the TIMELINE pose of each frame (what the bake uses) and compares every
joint with the engine's own world joint of the same frame (output/<film>.motion.json, figure.js through three.js):
the position of each joint, and the whole orientation of the hands and feet. legs_match.py is the same test for the
legs with the foot plan's details; this one covers the body. Exits 1 when a joint is more than 1 cm off or a hand or
foot more than 1 degree.
"""
import json
import math
import os
import statistics
import sys

import bpy
from mathutils import Quaternion, Vector

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
for d in ('blender', 'blender/character'):
    sys.path.insert(0, os.path.join(REPO, d))
import modular_builder as MB  # noqa: E402

ARGV = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []


def arg(n, d=None):
    return ARGV[ARGV.index('--' + n) + 1] if '--' + n in ARGV else d


FILM = arg('film', 'anime-duel')
T = json.load(open(os.path.join(REPO, 'output', FILM + '.timeline.json')))
M = json.load(open(os.path.join(REPO, 'output', FILM + '.motion.json')))
fr0, fr1 = (int(v) for v in arg('frames', '0-%d' % (len(T['frames']) - 1)).split('-'))
per = len(M['frames']) // max(1, len(T['frames']))       # motion samples per film frame
names = M['joints']
# engine joint (tools/export_motion.mjs JOINTS) -> Blender rig joint (modular_builder.Rig)
PAIRS = {'root': 'root', 'hips': 'hips', 'waist': 'torso', 'chest': 'upper', 'neck': 'neck', 'head': 'head',
         'clavicle.R': 'rC', 'shoulder.R': 'rS', 'elbow.R': 'rE', 'twist.R': 'rT', 'hand.R': 'rH',
         'clavicle.L': 'lC', 'shoulder.L': 'lS', 'elbow.L': 'lE', 'twist.L': 'lT', 'hand.L': 'lH',
         'thigh.R': 'rthigh', 'shin.R': 'rshin', 'foot.R': 'rfoot', 'thigh.L': 'lthigh', 'shin.L': 'lshin',
         'foot.L': 'lfoot', 'toe.R': 'rtoe', 'toe.L': 'ltoe'}
TURN = ('hand.R', 'hand.L', 'foot.R', 'foot.L')            # whole orientation compared (three.js -> Blender: w, x, -z, y)
coll = bpy.data.collections.new('RM')
bpy.context.scene.collection.children.link(coll)
rig = MB.Rig(coll, 'RM')
bad = False
for who in ([arg('who')] if arg('who') else [a['id'] for a in T['actors']]):
    err = {k: [] for k in PAIRS}
    ang = {k: [] for k in TURN}
    for f in range(fr0, fr1 + 1):
        act = T['frames'][f]['actors'].get(who)
        if not act or act.get('hidden') or not isinstance(act.get('pose'), dict):
            continue
        rig.pose(dict(act['pose']))
        bpy.context.view_layer.update()
        js = M['frames'][f * per]['cast'].get(who, {}).get('joints')
        if not js:
            continue
        for jn, bn in PAIRS.items():
            if jn not in names or bn not in rig.J:
                continue
            x, y, z, qx, qy, qz, qw = js[names.index(jn)][:7]
            err[jn].append((rig.J[bn].matrix_world.translation - Vector((x, -z, y))).length)
            if jn in ang:
                d = math.degrees(Quaternion((qw, qx, -qz, qy)).rotation_difference(rig.J[bn].matrix_world.to_quaternion()).angle)
                ang[jn].append(min(d, 360.0 - d))           # q and -q are one rotation
    print('[rig] %s %s frames %d-%d: Blender joint vs engine joint' % (FILM, who, fr0, fr1))
    for jn, e in err.items():
        if not e:
            continue
        a = ang.get(jn)
        print('  %-10s median %6.2f cm  worst %6.2f cm%s' % (jn, statistics.median(e) * 100, max(e) * 100,
              ('   orientation median %.2f deg, worst %.2f deg' % (statistics.median(a), max(a))) if a else ''))
        if max(e) > 0.01 or (a and max(a) > 1.0):
            bad = True
print('[rig] %s' % ('FAIL: a joint more than 1 cm or a hand/foot more than 1 deg from the engine' if bad
                    else 'PASS: every joint within 1 cm, every hand and foot within 1 deg'))
sys.exit(1 if bad else 0)
