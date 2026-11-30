"""Cuff at the wrist limits: counts + a still per extreme pose.  $B -b -P blender/character/cuff_sweep.py -- --out output/hands/cuff [--render]"""
import math, os, sys
import bpy
from mathutils import Vector
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'bench'))
import modular_builder as MB
from mathutils.bvhtree import BVHTree
arg = MB.arg
def bvh(ob, dg):
    e = ob.evaluated_get(dg); me = e.to_mesh(); me.calc_loop_triangles()
    t = BVHTree.FromPolygons([ob.matrix_world @ v.co for v in me.vertices], [tuple(x.vertices) for x in me.loop_triangles]); e.to_mesh_clear(); return t
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', 'hand-test.json'))
ch = MB.build(rec, pose='neutral'); rig = ch['rig']
objs = {o.get('pc_part'): o for o in ch['objects']}
MB.studio(sc, 'neutral'); MB.render_settings(sc, '600x600', 12)
out = os.path.abspath(arg('out', 'output/hands/cuff')); os.makedirs(os.path.dirname(out), exist_ok=True)
for sd in 'rl':
    U = sd.upper()
    for wx in (-1.0, -0.9, -0.8, -0.7, -0.5, 0.0, 0.7, 0.9, 1.0, 1.1, 1.2, 1.4):
        for wz in (-0.6, 0.0, 0.6):
            rig.J[sd + 'H'].rotation_euler = (wx, -wz, 0.0)
            bpy.context.view_layer.update(); rig.sync_bones(); bpy.context.view_layer.update()
            dg = bpy.context.evaluated_depsgraph_get()
            cb = bvh(objs['wrist_cuff_' + U], dg)
            per = {k[5:-2]: len(cb.overlap(bvh(o, dg))) for k, o in objs.items() if k and k.startswith('hand_') and k.endswith('_' + U)}
            per = {k: v for k, v in per.items() if v}
            hand = sum(per.values())
            fa = len(cb.overlap(bvh(objs.get('forearm_' + U), dg))) if objs.get('forearm_' + U) else -1
            fb = bvh(objs['forearm_' + U], dg)
            hf = sum(len(fb.overlap(bvh(o, dg))) for k, o in objs.items() if k and k.startswith('hand_') and k.endswith('_' + U))
            print(f'SWEEP {sd} rwx {wx:+.1f} rwz {wz:+.1f}  hand {hand}  forearm {fa}  HAND-vs-FOREARM {hf} {per}', flush=True)
            if '--render' in sys.argv and (wx, wz) in ((-1.0, 0.0), (1.4, 0.0), (0.7, 0.6)) and sd == 'r':
                c = rig.J['rH'].matrix_world.translation
                MB.camera(sc, c + Vector((-0.5, -0.1, 0.1)), c, 70)
                MB.render(sc, f'{out}-{wx}-{wz}.png')
