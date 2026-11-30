"""KATANA: the drawn sword, built in the timeline's weapon frame.

    import katana
    root = katana.build('KATANA_hero', blade_len=0.91, handle=0.33, demonic=False)

The weapon frame (tools/timeline.mjs, converted three.js -> Blender by film_modular.q3): the guard is
at the origin, the blade runs along +X, the handle along -X, the blade is thin in Y and its cutting
edge points to -Z (the back, the mune, to +Z).

What was wrong with the old one (film_modular.build_katana, 30 Nov review): three boxes. The blade
was a metallic 0.9 slab, and in a paper world lit by two lamps a mirror has nothing to mirror, so it
rendered as a dark stick; nothing about it said 'blade' and nothing made it read against a dark set.

This one is a folded-paper blade with the anatomy that makes a katana read at 40 pixels long:
  * a SHINOGI - the ridge line down each flat - so the blade is two planes a side, and one of them
    always catches whatever light there is;
  * a slight SORI (curve) and a real KISSAKI (the angled point), so the silhouette is a sword;
  * a HA, the edge bevel, made of light: a pale strip from ridge to edge that emits a little, amber
    for a human blade and crimson for a demonic one (AGENTS.md rule 4). It is the line the eye
    follows through a cut and it is why the blade is never lost against a dark background;
  * a TSUBA with corners, a HABAKI collar, and a wrapped TSUKA with a pommel.
Nothing here is metal. It is paper, like everything else on the stage.
"""
import math

import bmesh
import bpy

AMBER = (1.0, 0.62, 0.30)
CRIMSON = (1.0, 0.07, 0.04)


def _mat(name, rgb, rough=0.5, emit=None, strength=0.0, spec=0.5):
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get('Principled BSDF')
    b.inputs['Base Color'].default_value = (*rgb, 1)
    b.inputs['Roughness'].default_value = rough
    if 'Specular IOR Level' in b.inputs:
        b.inputs['Specular IOR Level'].default_value = spec
    if emit is not None:
        b.inputs['Emission Color'].default_value = (*emit, 1)
        b.inputs['Emission Strength'].default_value = strength
    return m


def _obj(name, bm, mats, coll, parent):
    me = bpy.data.meshes.new(name)
    bm.normal_update()
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(m)
    for p in me.polygons:
        p.use_smooth = False
    o = bpy.data.objects.new(name, me)
    coll.objects.link(o)
    o.parent = parent
    return o


def build(name, blade_len=0.91, handle=0.33, *, demonic=False, edge_glow=None, coll=None,
          width=0.034, thick=0.009, sori=0.018):
    """Returns the root empty (rotation_mode QUATERNION). Key its location and rotation_quaternion."""
    coll = coll or bpy.context.scene.collection
    root = bpy.data.objects.new(name, None)
    root.rotation_mode = 'QUATERNION'
    coll.objects.link(root)
    glow = CRIMSON if demonic else AMBER
    if edge_glow is None:
        edge_glow = 5.0 if demonic else 1.6
    ji = _mat(name + '_ji', (0.34, 0.37, 0.42), rough=0.34, spec=0.8)            # the flat above the ridge
    ha = _mat(name + '_ha', (0.90, 0.91, 0.93), rough=0.30, spec=0.9,
              emit=tuple(0.55 + 0.45 * c for c in glow) if not demonic else glow, strength=edge_glow)
    dark = _mat(name + '_dark', (0.030, 0.030, 0.036), rough=0.55)
    wrap = _mat(name + '_wrap', (0.055, 0.050, 0.060), rough=0.8)
    cord = _mat(name + '_cord', (0.42, 0.030, 0.024), rough=0.7)                 # red lives on the cords
    brass = _mat(name + '_brass', (0.55, 0.40, 0.16), rough=0.45, spec=0.7)

    # ---- the blade: stations along X, each a five-point section (mune, ridge L, edge, ridge R)
    n = 9
    kiss = 0.065                                           # length of the point
    sec = []
    for i in range(n + 1):
        t = i / n
        x = 0.012 + (blade_len - 0.012 - kiss) * t
        up = sori * (t * t)                                # the curve lifts the back toward the tip
        w = width * (1.0 - 0.22 * t)
        th = thick * (1.0 - 0.30 * t)
        sec.append((x, up, w, th))
    bm = bmesh.new()
    rows = []
    for x, up, w, th in sec:
        rows.append([bm.verts.new((x, 0.0, up + w * 0.5)),                 # mune (back)
                     bm.verts.new((x, th * 0.5, up + w * 0.12)),           # shinogi, one side
                     bm.verts.new((x, 0.0, up - w * 0.5)),                 # ha (edge)
                     bm.verts.new((x, -th * 0.5, up + w * 0.12))])         # shinogi, other side
    for a, b in zip(rows, rows[1:]):
        for k, mi in ((0, 0), (1, 1), (2, 1), (3, 0)):     # mune->ridge = ji ; ridge->edge = ha
            f = bm.faces.new((a[k], a[(k + 1) % 4], b[(k + 1) % 4], b[k]))
            f.material_index = mi
    # kissaki: the point rises to the back line, the edge sweeps up to meet it
    x, up, w, th = sec[-1]
    tip = bm.verts.new((blade_len, 0.0, up + w * 0.5 + sori * 0.18))
    last = rows[-1]
    for k, mi in ((0, 0), (1, 1), (2, 1), (3, 0)):
        f = bm.faces.new((last[k], last[(k + 1) % 4], tip))
        f.material_index = mi
    bm.faces.new(rows[0][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    _obj(name + '_blade', bm, [ji, ha], coll, root)

    # ---- habaki (collar), tsuba (guard), tsuka (handle), kashira (pommel)
    def block(cx, lx, ly, lz, cz=0.0, rot=0.0):
        b = bmesh.new()
        bmesh.ops.create_cube(b, size=1.0)
        bmesh.ops.scale(b, vec=(lx, ly, lz), verts=b.verts[:])
        if rot:
            from mathutils import Matrix
            bmesh.ops.rotate(b, verts=b.verts[:], cent=(0, 0, 0), matrix=Matrix.Rotation(rot, 3, 'X'))
        bmesh.ops.translate(b, vec=(cx, 0, cz), verts=b.verts[:])
        return b

    _obj(name + '_habaki', block(0.018, 0.030, thick * 1.5, width * 1.08), [brass], coll, root)
    # tsuba: an octagon plate, not a square - a square guard is what made it read as a box on a stick
    b = bmesh.new()
    r = 0.043
    ring0 = [b.verts.new((-0.004, r * math.cos(math.pi / 8 + k * math.pi / 4) * 0.86, r * math.sin(math.pi / 8 + k * math.pi / 4))) for k in range(8)]
    ring1 = [b.verts.new((0.004, v.co.y, v.co.z)) for v in ring0]
    b.faces.new(ring0[::-1])
    b.faces.new(ring1)
    for k in range(8):
        b.faces.new((ring0[k], ring0[(k + 1) % 8], ring1[(k + 1) % 8], ring1[k]))
    _obj(name + '_tsuba', b, [dark], coll, root)
    # tsuka: an octagonal grip, slightly waisted, with the wrap's diamonds as raised red crossings
    b = bmesh.new()
    rings = []
    for x, s in ((-0.006, 1.0), (-handle * 0.5, 0.90), (-handle + 0.012, 1.0)):
        rings.append([b.verts.new((x, 0.0125 * s * math.cos(k * math.pi / 3 + math.pi / 6) * 1.0,
                                   0.019 * s * math.sin(k * math.pi / 3 + math.pi / 6))) for k in range(6)])
    for a, c in zip(rings, rings[1:]):
        for k in range(6):
            b.faces.new((a[k], a[(k + 1) % 6], c[(k + 1) % 6], c[k]))
    b.faces.new(rings[0][::-1])
    b.faces.new(rings[-1])
    bmesh.ops.recalc_face_normals(b, faces=b.faces[:])
    _obj(name + '_tsuka', b, [wrap], coll, root)
    nw = max(4, int(handle / 0.045))
    for k in range(nw):
        x = -0.03 - (handle - 0.06) * (k + 0.5) / nw
        _obj(name + f'_ito{k}', block(x, 0.011, 0.0275, 0.030, rot=0.6 if k % 2 else -0.6), [cord], coll, root)
    _obj(name + '_kashira', block(-handle + 0.004, 0.018, 0.029, 0.042), [brass], coll, root)
    return root
