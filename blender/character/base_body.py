"""BASE BODY: the game-character body (docs/GAME-STANDARD.md, A): ONE low-poly skinned mesh on our skeleton, ONE UV atlas,
a diffuse map painted in our paper sheets and a tangent-space NORMAL map that carries the folds, pleats and stitches
(assets/models/base/<id>/diffuse.png + normal.png, painted by tools/base_body_atlas.py).

The mesh is five lofted tubes (torso+pelvis, two arms, two legs: 12 facets around, a few rings along) joined into ONE
object, one material slot, one weight set. The limbs start INSIDE the torso (overlap), they are not welded; nothing on
the surface is a seam because nothing on the surface is a separate part: the cuff, pleats, lapel and sash are in the maps.
Each tube is weighted only to its own bones (inverse distance to the bone segments, like modular_builder.skin_object),
so the body bends at the joints without a gap.

The head, the hair, the hands, the sleeves, the sash knot, the sandals and the weapons are NOT in the body: they are the
modular parts on their sockets (doll head + face mask, board parts), exactly as in a game character.
UV layout = tools/base_body_atlas.py ATLAS (u around each tube, v along it).
"""
import json
import math
import os

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
N = 12                                                       # facets around every tube
ATLAS = {'torso': (0.00, 0.40), 'armL': (0.40, 0.50), 'armR': (0.50, 0.60), 'legL': (0.60, 0.80), 'legR': (0.80, 1.00)}

# rings per tube: (z, half-width x, half-depth y, centre x, centre y); rest space, the rig faces -Y
TORSO = [(0.86, 0.150, 0.100, 0, 0.0), (0.96, 0.168, 0.110, 0, 0.0), (1.06, 0.150, 0.098, 0, 0.0),
         (1.18, 0.165, 0.104, 0, 0.0), (1.30, 0.190, 0.106, 0, 0.0), (1.38, 0.196, 0.092, 0, 0.0),
         (1.43, 0.100, 0.070, 0, 0.0), (1.48, 0.052, 0.052, 0, 0.0)]
ARM = [(1.41, 0.062), (1.34, 0.056), (1.22, 0.050), (1.09, 0.046), (0.95, 0.040), (0.82, 0.034)]       # (z, radius) at x = +-0.23
LEG = [(0.96, 0.098), (0.80, 0.100), (0.62, 0.100), (0.46, 0.104), (0.30, 0.108), (0.14, 0.112), (0.05, 0.114)]  # at x = +-0.10

BONES = {'torso': ['hips', 'torso', 'upper', 'neck'], 'armL': ['lC', 'lS', 'lT'], 'armR': ['rC', 'rS', 'rT'],
         'legL': ['lthigh', 'lshin', 'lfoot'], 'legR': ['rthigh', 'rshin', 'rfoot']}


def _rings(name):
    if name == 'torso':
        return [[(cx + hx * math.sin(2 * math.pi * i / N), cy - hy * math.cos(2 * math.pi * i / N), z) for i in range(N)]
                for z, hx, hy, cx, cy in TORSO]
    cx = {'armL': 0.23, 'armR': -0.23, 'legL': 0.10, 'legR': -0.10}[name]
    rows = ARM if name.startswith('arm') else LEG
    return [[(cx + r * math.sin(2 * math.pi * i / N), -r * math.cos(2 * math.pi * i / N), z) for i in range(N)] for z, r in rows]


def _seg(b):
    import part_registry as reg
    a = Vector(reg.REST[b])
    child = [k for k, p in reg.PARENT.items() if p == b and Vector(reg.REST[k]) != a]
    if b in getattr(reg, 'TAIL', {}):
        return a, Vector(reg.TAIL[b])
    return a, (Vector(reg.REST[child[0]]) if child else a + Vector((0, 0, 0.09)))


def _dist(p, a, b):
    ab = b - a
    t = max(0.0, min(1.0, (p - a).dot(ab) / max(ab.length_squared, 1e-9)))
    return (p - (a + ab * t)).length


def material(ctx, path, strength=1.0):
    """Diffuse atlas -> Principled (paper: rough, a little sheen) mixed with a Translucent BSDF; normal atlas through a
    Normal Map node (tangent space of the atlas UV)."""
    nm = 'PC_Base_' + os.path.basename(path.rstrip('/')) + ctx.suffix
    m = bpy.data.materials.get(nm)
    if m:
        return m
    m = bpy.data.materials.new(nm)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new('ShaderNodeOutputMaterial')
    pr = nt.nodes.new('ShaderNodeBsdfPrincipled')
    tr = nt.nodes.new('ShaderNodeBsdfTranslucent')
    mix = nt.nodes.new('ShaderNodeMixShader')
    mix.inputs[0].default_value = 0.22
    d = nt.nodes.new('ShaderNodeTexImage')
    n = nt.nodes.new('ShaderNodeTexImage')
    nmap = nt.nodes.new('ShaderNodeNormalMap')
    uv = nt.nodes.new('ShaderNodeUVMap')
    uv.uv_map = 'atlas'
    nmap.uv_map = 'atlas'
    nmap.inputs['Strength'].default_value = strength
    d.image = bpy.data.images.load(os.path.join(path, 'diffuse.png'), check_existing=True)
    n.image = bpy.data.images.load(os.path.join(path, 'normal.png'), check_existing=True)
    n.image.colorspace_settings.name = 'Non-Color'
    d.interpolation = n.interpolation = 'Linear'
    for t in (d, n):
        nt.links.new(uv.outputs['UV'], t.inputs['Vector'])
    nt.links.new(d.outputs['Color'], pr.inputs['Base Color'])
    nt.links.new(d.outputs['Color'], tr.inputs['Color'])
    nt.links.new(n.outputs['Color'], nmap.inputs['Color'])
    nt.links.new(nmap.outputs['Normal'], pr.inputs['Normal'])
    pr.inputs['Roughness'].default_value = 0.82
    for k in ('Sheen Weight',):
        if k in pr.inputs:
            pr.inputs[k].default_value = 0.25
    nt.links.new(pr.outputs['BSDF'], mix.inputs[1])
    nt.links.new(tr.outputs['BSDF'], mix.inputs[2])
    nt.links.new(mix.outputs['Shader'], out.inputs['Surface'])
    m['pc_base_atlas'] = path
    return m


def build_part(ctx, P, rnd):
    """The base body: one skinned low-poly mesh with a UV atlas (diffuse in paper sheets + normal map of the folds)."""
    import part_registry as reg
    folder = os.path.join(REPO, P.get('atlas', 'assets/models/base/ronin_base'))
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('atlas')
    tube_layer = bm.verts.layers.int.new('tube')
    for name, (u0, u1) in ATLAS.items():
        rings = _rings(name)
        vs = [[bm.verts.new(p) for p in ring] for ring in rings]
        K = len(rings) - 1
        faces = []
        for k in range(K):
            for i in range(N):
                j = (i + 1) % N
                try:
                    f = bm.faces.new((vs[k][i], vs[k][j], vs[k + 1][j], vs[k + 1][i]))
                except ValueError:
                    continue
                faces.append((f, k, i))
        for f, k, i in faces:
            # corners of the quad in the order (k,i) (k,j) (k+1,j) (k+1,i): u at i/N and (i+1)/N, v at k/K and (k+1)/K
            cu = [i, i + 1, i + 1, i]
            cv = [k, k, k + 1, k + 1]
            for loop, uu, vv in zip(f.loops, cu, cv):
                loop[uvl].uv = (u0 + (u1 - u0) * uu / N, vv / K)
        # remember the tube for the weights by vertex position bookkeeping
        for ring in vs:
            for v in ring:
                v[tube_layer] = list(ATLAS).index(name)
    bm.verts.ensure_lookup_table()
    mat = material(ctx, folder, strength=float(P.get('normal_strength', 1.0)))
    tubes = [v[tube_layer] for v in bm.verts]
    ob = ctx.add('base_body', bm, [mat], thickness=0.0, rim_mat=False)
    # weights: each vertex only to its own tube's bones
    names = list(ATLAS)
    segs = {b: _seg(b) for bl in BONES.values() for b in bl}
    groups = {}
    for bl in BONES.values():
        for b in bl:
            groups[b] = ob.vertex_groups.get(b) or ob.vertex_groups.new(name=b)
    for v, t in zip(ob.data.vertices, tubes):
        p = v.co
        bl = BONES[names[t]]
        w = {b: 1.0 / (max(_dist(p, *segs[b]), 0.012) ** 3) for b in bl}
        top = sorted(w.items(), key=lambda kv: -kv[1])[:3]
        tot = sum(x for _, x in top)
        for b, x in top:
            groups[b].add([v.index], x / tot, 'REPLACE')
    ob['pc_base_body'] = json.dumps({'atlas': P.get('atlas', 'assets/models/base/ronin_base'), 'tubes': names, 'around': N})
    ob.data.polygons.foreach_set('use_smooth', [False] * len(ob.data.polygons))
    return ob
