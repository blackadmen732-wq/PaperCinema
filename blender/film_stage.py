"""FILM_STAGE: the floor and the backdrop a film gets when it is rendered WITHOUT a set.

    import film_stage; film_stage.build(scene, TL, f0, f1)        # blender/film_modular.py does this

Without --set, blender/film_modular.py rendered the cast in a black void: nothing under the feet, so
no contact shadow, no horizon, and no way to read a step, a lunge or a planted foot - the figures
floated. A set (docs/SETS.md) is still the way to shoot a film; this is the neutral stage for
everything else: tools/shotsheet.sh without --set, a motion test, a check render.

It is deliberately plain and it lights nothing. Two objects:
  * a matte paper FLOOR, wide enough that its edge is never in shot, so the cast's own lamps and the
    studio key have something to fall on and feet have a shadow to stand in;
  * a BACKDROP ring far behind everything, a dark-to-horizon gradient that emits just enough to
    separate a dark silhouette from the background. It casts no shadow and takes no light.
Colours stay inside the Lantern Origami key (dark, cool ground against the warm paper).
--no-stage on film_modular.py turns it off.
"""
import math

import bmesh
import bpy

FLOOR_RADIUS = 60.0
WALL_RADIUS = 45.0
WALL_HEIGHT = 30.0


def _centre(TL, f0, f1):
    """Where the cast stands, on the ground, averaged over the frames being rendered (Blender coords)."""
    xs, ys = [], []
    for fr in TL['frames'][f0:f1 + 1:4] or TL['frames'][f0:f0 + 1]:
        for a in (fr.get('actors') or {}).values():
            r = a.get('root')
            if r and not a.get('hidden'):
                xs.append(r[0])
                ys.append(-r[2])                       # three.js (x, y, z) -> Blender (x, -z, y)
    return (sum(xs) / len(xs), sum(ys) / len(ys)) if xs else (0.0, 0.0)


def _floor_material():
    m = bpy.data.materials.new('PC_stage_floor')
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (0.115, 0.105, 0.10, 1)
    b.inputs['Roughness'].default_value = 0.92
    # a little tooth, in object space so it does not swim: enough for the floor to read as a surface
    # under a raking key, far too little to be a pattern
    tc = nt.nodes.new('ShaderNodeTexCoord')
    nz = nt.nodes.new('ShaderNodeTexNoise')
    nz.inputs['Scale'].default_value = 3.0
    nz.inputs['Detail'].default_value = 6.0
    bump = nt.nodes.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value = 0.08
    nt.links.new(tc.outputs['Object'], nz.inputs['Vector'])
    nt.links.new(nz.outputs['Fac'], bump.inputs['Height'])
    nt.links.new(bump.outputs['Normal'], b.inputs['Normal'])
    return m


def _wall_material():
    m = bpy.data.materials.new('PC_stage_backdrop')
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    em = nt.nodes.new('ShaderNodeEmission')
    tc = nt.nodes.new('ShaderNodeTexCoord')
    sep = nt.nodes.new('ShaderNodeSeparateXYZ')
    ramp = nt.nodes.new('ShaderNodeValToRGB')
    # generated z runs 0 (floor) -> 1 (top): a low warm horizon that falls away into night
    e = ramp.color_ramp.elements
    e[0].position, e[0].color = 0.0, (0.060, 0.046, 0.050, 1)
    e[1].position, e[1].color = 0.40, (0.006, 0.008, 0.016, 1)
    mid = ramp.color_ramp.elements.new(0.10)
    mid.color = (0.034, 0.032, 0.046, 1)
    em.inputs['Strength'].default_value = 1.0
    nt.links.new(tc.outputs['Generated'], sep.inputs['Vector'])
    nt.links.new(sep.outputs['Z'], ramp.inputs['Fac'])
    nt.links.new(ramp.outputs['Color'], em.inputs['Color'])
    nt.links.new(em.outputs['Emission'], out.inputs['Surface'])
    return m


def build(scene, TL, f0=0, f1=None):
    f1 = len(TL['frames']) - 1 if f1 is None else f1
    cx, cy = _centre(TL, f0, f1)
    coll = bpy.data.collections.new('PC_stage')
    scene.collection.children.link(coll)

    me = bpy.data.meshes.new('PC_stage_floor')
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=FLOOR_RADIUS)
    bm.to_mesh(me)
    bm.free()
    floor = bpy.data.objects.new('PC_stage_floor', me)
    floor.location = (cx, cy, 0.0)
    me.materials.append(_floor_material())
    coll.objects.link(floor)

    me = bpy.data.meshes.new('PC_stage_backdrop')
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=WALL_RADIUS, radius2=WALL_RADIUS,
                          depth=WALL_HEIGHT)
    bmesh.ops.translate(bm, vec=(0, 0, WALL_HEIGHT / 2 - 0.5), verts=bm.verts[:])
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])          # seen from inside
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    wall = bpy.data.objects.new('PC_stage_backdrop', me)
    wall.location = (cx, cy, 0.0)
    me.materials.append(_wall_material())
    wall.visible_shadow = False
    wall.visible_diffuse = False
    wall.visible_glossy = False
    coll.objects.link(wall)
    print('[stage] no set: paper floor r=%.0f m and a horizon backdrop, centred on the cast at (%.1f, %.1f)'
          % (FLOOR_RADIUS, cx, cy))
    return {'floor': floor, 'backdrop': wall, 'collection': coll}
