"""Part-colour stills of the magnets test: B=.../blender; $B -b -P blender/bench/magnets_stills.py -- --tag after --frames 17,25,31
Sleeve red, cuff yellow, wrist cuff green, forearm blue, hand white, torso grey, rest dark. Workbench, real bodies."""
import os
import sys

import bpy
from mathutils import Vector

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
A = sys.argv[sys.argv.index('--') + 1:]
arg = lambda n, d=None: A[A.index('--' + n) + 1] if '--' + n in A else d
tag = arg('tag')
bpy.ops.wm.open_mainfile(filepath=os.path.join(REPO, 'output/m', tag + '.blend'))
sc = bpy.context.scene
COL = {'sleeve_R': (0.9, 0.15, 0.15), 'cuff_R': (1, 0.85, 0.1), 'wrist_R': (0.1, 0.9, 0.2), 'forearm_R': (0.15, 0.35, 1),
       'hand_R': (1, 1, 1), 'torso': (0.55, 0.55, 0.55), 'sleeve_L': (0.9, 0.15, 0.15), 'cuff_L': (1, 0.85, 0.1),
       'wrist_L': (0.1, 0.9, 0.2), 'forearm_L': (0.15, 0.35, 1), 'hand_L': (1, 1, 1)}
for ob in bpy.data.objects:
    if ob.type != 'MESH':
        continue
    c = next((v for k, v in COL.items() if k in ob.name), (0.25, 0.25, 0.28))
    ob.color = (*c, 1)
    ob.show_wire = False
    ob.hide_render = ob.name.startswith('wrist_') and False
sc.render.engine = 'BLENDER_WORKBENCH'
sh = sc.display.shading
sh.light, sh.color_type, sh.show_cavity = 'STUDIO', 'OBJECT', False
sc.render.resolution_x, sc.render.resolution_y = 700, 800
cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
sc.collection.objects.link(cam)
sc.camera = cam
side = arg('side', 'R')
sx = -1 if side == 'R' else 1
cam.location = Vector((sx * 1.7, -1.5, 1.7))
look = Vector((sx * 0.2, -0.05, 1.3))
cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()
cam.data.lens = 55
for f in map(int, arg('frames', '17,25,31').split(',')):
    sc.frame_set(f)
    sc.render.filepath = os.path.join(REPO, 'output/m', f'still_{tag}_{side}_{f}.png')
    bpy.ops.render.render(write_still=True)
