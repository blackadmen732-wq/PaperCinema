"""FACE PROOF: the isolated plate as a wireframe (is the rest mesh clean?) and in neutral clay under side light (are the
folds there, or only the print?).

    $B -b -t 4 -P blender/character/face_proof.py -- --faces face-oval,face-square --recipe ronin-ai \
        --out output/boards/faces-proof [--res 420] [--tag before]

Writes <out>/<face>__<tag>__wire.png, __clay-front.png, __clay-three.png, __clay-low.png and prints, per face: the
modifier count, the vertex count, the longest edge and the x span of the rest mesh (a strip shows up there first).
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


def clay():
    m = bpy.data.materials.new('clay')
    m.use_nodes = True
    p = m.node_tree.nodes['Principled BSDF']
    p.inputs['Base Color'].default_value = (0.30, 0.29, 0.27, 1)
    p.inputs['Roughness'].default_value = 0.9
    return m


def main():
    out = arg('out', 'output/boards/faces-proof')
    res = int(arg('res', 420))
    tag = arg('tag', 'now')
    os.makedirs(out, exist_ok=True)
    for fid in arg('faces').split(','):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        scene = bpy.context.scene
        rec = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', arg('recipe', 'ronin-ai') + '.json'))
        rec['face'] = fid
        ch = MB.build(rec, pose='neutral', pose_overrides=rec.get('pose_overrides'))
        pl = next(o for o in ch['objects'] if o.get('pc_face'))
        me = pl.data
        vs = me.vertices
        el = max((vs[e.vertices[0]].co - vs[e.vertices[1]].co).length for e in me.edges)
        xs = [v.co.x for v in vs]
        print('PROOF %s modifiers=%d verts=%d tris=%d max_edge=%.4f x_span=%.4f' % (
            fid, len(pl.modifiers), len(vs), len(me.polygons), el, max(xs) - min(xs)))
        info = __import__('json').loads(pl['pc_face_info'])
        for o in ch['objects']:
            o.hide_render = o is not pl
        for L in [o for o in bpy.data.objects if o.type == 'LIGHT' and o.name.startswith('PC_lamp')]:
            L.hide_render = True
        MB.studio(scene, 'neutral')
        for o in list(bpy.data.objects):
            if o.type == 'LIGHT' and o.name == 'L':
                o.data.energy *= 0.0                     # a dim fill: the side key makes the folds
        bpy.data.worlds['PC_World'].node_tree.nodes['Background'].inputs[1].default_value = 0.10   # little ambient: the side key makes the folds
        S = bpy.data.lights.new('side', 'AREA')
        S.energy, S.size = float(arg('side', 90)), 0.8
        so = bpy.data.objects.new('side', S)
        so.location = (0.45, -0.55, info['eye_z'] + 0.30)
        tgt = Vector((info['cx'], -0.06, info['eye_z'] - 0.02))
        so.rotation_euler = (tgt - so.location).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(so)
        K = bpy.data.lights.new('key', 'AREA')
        K.energy, K.size = float(arg('key', 14)), 0.8
        ko = bpy.data.objects.new('key', K)
        ko.location = (-0.40, -0.55, info['eye_z'] + 0.25)
        ko.rotation_euler = (tgt - ko.location).to_track_quat('-Z', 'Y').to_euler()
        scene.collection.objects.link(ko)
        scene.view_settings.exposure = -0.5
        MB.render_settings(scene, f'{res}x{res}', int(arg('samples', 24)))
        cm = clay()
        orig = list(pl.data.materials)
        pl.data.materials.clear()
        pl.data.materials.append(cm)
        for nm, az, el_ in (('clay-front', 0, 0.0), ('clay-three', 40, 0.0), ('clay-low', 15, -0.22)):
            a = math.radians(az)
            d = 0.42
            MB.camera(scene, (tgt.x - math.sin(a) * d, tgt.y - math.cos(a) * d, tgt.z + el_ * d), tgt, 85)
            MB.render(scene, os.path.join(out, f'{fid}__{tag}__{nm}.png'))
        # wireframe: a copy with a wireframe modifier on a dark ground
        w = pl.copy()
        w.data = pl.data.copy()
        scene.collection.objects.link(w)
        wm = w.modifiers.new('wf', 'WIREFRAME')
        wm.thickness = 0.0007
        wm.use_even_offset = False
        w.data.materials.clear()
        w.data.materials.append(cm)
        pl.hide_render = True
        w.hide_render = False
        bpy.data.worlds['PC_World'].node_tree.nodes['Background'].inputs[0].default_value = (0.02, 0.02, 0.025, 1)
        a = 0
        MB.camera(scene, (tgt.x, tgt.y - 0.42, tgt.z), tgt, 85)
        MB.render(scene, os.path.join(out, f'{fid}__{tag}__wire.png'))


if __name__ == '__main__':
    main()
