"""TRIM PART: copy a prepared part and delete the facets whose centre is below (or above) a height, when the raw
model is gone and a section's end must change (e.g. the ronin leg's black ankle wrap, cut from the figure, shows
behind a new sandal).

    $B -b -P tools/trim_part.py -- <from prepared dir> <to prepared dir> --below 0.19
"""
import os, shutil, sys
import bpy, bmesh
A = sys.argv[sys.argv.index('--') + 1:]
src, dst = os.path.abspath(A[0]), os.path.abspath(A[1])
below = float(A[A.index('--below') + 1]) if '--below' in A else None
above = float(A[A.index('--above') + 1]) if '--above' in A else None
os.makedirs(dst, exist_ok=True)
for f in os.listdir(src):
    if f != 'part.glb':
        shutil.copy(os.path.join(src, f), dst)
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.gltf(filepath=os.path.join(src, 'part.glb'))
for o in [o for o in bpy.data.objects if o.type == 'MESH']:
    bm = bmesh.new(); bm.from_mesh(o.data)
    mw = o.matrix_world
    kill = [f for f in bm.faces if (below is not None and (mw @ f.calc_center_median()).z < below)
            or (above is not None and (mw @ f.calc_center_median()).z > above)]
    n0 = len(bm.faces)
    bmesh.ops.delete(bm, geom=kill, context='FACES')
    loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS')
    bm.to_mesh(o.data); bm.free()
    print('[trim]', o.name, n0, '->', len(o.data.polygons))
bpy.ops.export_scene.gltf(filepath=os.path.join(dst, 'part.glb'), export_format='GLB', export_yup=True, use_selection=False,
                          export_texcoords=True, export_normals=True, export_materials='EXPORT')
print('[trim] wrote', dst)
