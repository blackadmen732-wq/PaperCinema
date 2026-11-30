"""MAGNETS: how separate paper parts stay connected through any movement (docs/PUPPET-STANDARD.md section 3b).

Three kinds, all DATA on the part (`ob['pc_magnets']`, a JSON list), all evaluated by Blender's own depsgraph from the
keyed empties and deform bones. Nothing is baked into the mesh and no handler runs, so any frame, any order, any
fresh render process gives the same vertices (blender/bench/magnets_test.py proves it, 0.1 mm).

  SNAP    {"kind": "snap", "joint": "rH", "socket": [16 floats, row major], "mount": [16 floats]}
          part_world = joint_world @ socket_local @ inverse(mount_local). The part is parented to the joint with an
          identity parent-inverse and that matrix as its basis, so the lock is exact at every frame.
  RIVET   {"kind": "rivet", "target": "<object name>"}
          every vertex of the part is bound at the build pose to a triangle of the target (its 3 vertex ids, the
          barycentric foot point, and the offset in that triangle's own frame t1/t2/normal). A Geometry Nodes
          modifier reads the target's EVALUATED triangle each frame and rebuilds the vertex: a cuff ring on a
          forearm shell twists and bends with the shell, not only with the bone. (Surface Deform was tried first:
          on a 15-vertex shell it let a 61 mm ring breathe 43-61 mm; this keeps a rigid shell rigid to 0.00 mm.)
  STITCH  {"kind": "stitch", "to": "<object name>", "ring": [vertex ids], "pair": {vid: cuff vertex id},
           "weight": "pc_stitch"}
          the part's EDGE RING is pulled onto the partner's ring (paired vertices); the vertices behind it follow
          through a smooth falloff (their own pair is the nearest ring vertex); the rest of the part stays free.
          A Geometry Nodes modifier AFTER the armature: pos += w * (partner[pair_cuff] - self[pair_ring]).

    import magnets as MG
    cuff = MG.make_cuff('cuff_R', ring_world_points, axis, height, coll)       # a band whose top ring IS the mouth
    MG.rivet(cuff, forearm_obj)
    MG.stitch(sleeve_obj, cuff, ring_ids, ...)
The order matters only in one way: a stitch partner must not depend on the stitched part (the cuff rivets to the
forearm, never to the sleeve), or the depsgraph has a cycle.
"""
import json

import bmesh
import bpy
from mathutils import Matrix, Vector


# --------------------------------------------------------------------------- data on the part
def add_magnet(ob, spec):
    cur = json.loads(ob.get('pc_magnets', '[]'))
    cur.append(spec)
    ob['pc_magnets'] = json.dumps(cur)


def magnets_of(ob):
    return json.loads(ob.get('pc_magnets', '[]'))


# --------------------------------------------------------------------------- SNAP
def snap(part, joint, socket_local, mount_local=None):
    """Lock `part`'s authored mount frame to the socket frame on `joint` (an empty). Exact at every frame."""
    mount_local = mount_local or Matrix.Identity(4)
    part.parent = joint
    part.matrix_parent_inverse = Matrix.Identity(4)
    part.matrix_basis = socket_local @ mount_local.inverted()
    add_magnet(part, {'kind': 'snap', 'joint': joint.name, 'socket': [list(r) for r in socket_local],
                      'mount': [list(r) for r in mount_local]})
    return part


def mount_fit(mesh_lm, socket_lm):
    """THE MOUNT FORMAT. A part's authored mount is a set of NAMED LANDMARKS in its own mesh space
    (`"mount": {"landmarks": {"brow": [x,y,z], "chin": [..], ...}}`, or `{"frame": [16 floats, row major]}`); the rig's
    socket carries the same names in the joint's local space. Returns the 4x4 that takes mesh space to joint-local space,
    i.e. `socket_local @ inverse(mesh_mount_local)`: 1 landmark = a translation, 2 = + the axis between them (roll free,
    kept from the mesh), 3 or more = the least-squares rigid fit (Kabsch, no scale). part_world = joint_world @ result."""
    names = [k for k in mesh_lm if k in socket_lm]
    if not names:
        raise KeyError('mount: no landmark name shared by the part and the socket')
    A = [Vector(mesh_lm[k]) for k in names]
    B = [Vector(socket_lm[k]) for k in names]
    ca, cb = sum(A, Vector()) / len(A), sum(B, Vector()) / len(B)
    R = Matrix.Identity(3)
    if len(names) == 2:
        R = (A[1] - A[0]).rotation_difference(B[1] - B[0]).to_matrix()
    elif len(names) >= 3:
        H = Matrix(((0, 0, 0), (0, 0, 0), (0, 0, 0)))
        for a, b in zip(A, B):
            d_a, d_b = a - ca, b - cb
            for i in range(3):
                for j in range(3):
                    H[i][j] += d_a[i] * d_b[j]
        import numpy as np
        U, _, Vt = np.linalg.svd(np.array([list(r) for r in H]))
        D = np.diag([1, 1, np.sign(np.linalg.det(Vt.T @ U.T))])
        R = Matrix((Vt.T @ D @ U.T).tolist())
    M = R.to_4x4()
    M.translation = cb - R @ ca
    return M


def place_by_mount(ob, mount, socket_lm, joint_rest=None):
    """Bake the mount fit into `ob`'s mesh (the rest pose), for a part the builder has just made at its socket position.
    `mount` is the part's `{"landmarks": ...}` or `{"frame": ...}`; `socket_lm` the socket's landmarks in the joint's frame
    (`joint_rest` = the joint's rest world matrix, so the mesh ends up where `joint_world @ socket @ inv(mount)` puts it).
    The part is then parented to its joint like any rigid part: from there SNAP holds at every frame."""
    J = joint_rest or Matrix.Identity(4)
    if 'frame' in mount:
        mesh_to_joint = Matrix(mount['frame']).inverted()
    else:
        mesh_to_joint = mount_fit(mount['landmarks'], socket_lm)
    ob.data.transform(J @ mesh_to_joint)
    ob['pc_mount'] = json.dumps(mount)
    add_magnet(ob, {'kind': 'snap', 'mount': mount})
    return ob


# --------------------------------------------------------------------------- the cuff band
def make_cuff(name, ring_world, axis, height, coll, shrink=0.0):
    """A thin open band: the top ring is `ring_world` (an ordered loop of world points), the bottom ring is the same
    loop moved `height` along `axis` and pulled `shrink` towards its centre. One quad per ring edge."""
    n = len(ring_world)
    c = sum(ring_world, Vector()) / n
    axis = Vector(axis).normalized()
    lower = [p + axis * height + (c - p).normalized() * shrink for p in ring_world]
    me = bpy.data.meshes.new(name)
    me.from_pydata([tuple(p) for p in ring_world] + [tuple(p) for p in lower], [],
                   [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
    me.update()
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


# --------------------------------------------------------------------------- GN helpers
def _attr(me, nm, dt, vals, flat=False):
    a = me.attributes.get(nm) or me.attributes.new(nm, dt, 'POINT')
    if flat:
        a.data.foreach_set('vector', [c for v in vals for c in v])
    else:
        a.data.foreach_set('value', vals)


def _new_group(name):
    g = bpy.data.node_groups.new(name, 'GeometryNodeTree')
    g.interface.new_socket('Geometry', in_out='INPUT', socket_type='NodeSocketGeometry')
    g.interface.new_socket('Geometry', in_out='OUTPUT', socket_type='NodeSocketGeometry')
    return g, g.nodes.new('NodeGroupInput'), g.nodes.new('NodeGroupOutput')


def _named(g, nm, dt):
    n = g.nodes.new('GeometryNodeInputNamedAttribute')
    n.data_type = dt
    n.inputs['Name'].default_value = nm
    return n.outputs['Attribute']


def _sample(g, geom, value, index):
    n = g.nodes.new('GeometryNodeSampleIndex')
    n.data_type, n.domain = 'FLOAT_VECTOR', 'POINT'
    g.links.new(geom, n.inputs['Geometry'])
    g.links.new(value, n.inputs['Value'])
    g.links.new(index, n.inputs['Index'])
    return n.outputs[0]


def _vm(g, op, a, b=None, scale=None):
    n = g.nodes.new('ShaderNodeVectorMath')
    n.operation = op
    g.links.new(a, n.inputs[0])
    if b is not None:
        g.links.new(b, n.inputs[1])
    if scale is not None:
        g.links.new(scale, n.inputs['Scale'])
    return n.outputs['Vector']


def _object_info(g, ob):
    oi = g.nodes.new('GeometryNodeObjectInfo')
    oi.transform_space = 'RELATIVE'
    oi.inputs['Object'].default_value = ob
    return oi.outputs['Geometry']


# --------------------------------------------------------------------------- RIVET
def _tri_frame(g, pa, pb, pc):
    e1, e2 = _vm(g, 'SUBTRACT', pb, pa), _vm(g, 'SUBTRACT', pc, pa)
    n = _vm(g, 'NORMALIZE', _vm(g, 'CROSS_PRODUCT', e1, e2))
    t1 = _vm(g, 'NORMALIZE', e1)
    return t1, _vm(g, 'CROSS_PRODUCT', n, t1), n


def _sep(g, v):
    s = g.nodes.new('ShaderNodeSeparateXYZ')
    g.links.new(v, s.inputs[0])
    return s.outputs['X'], s.outputs['Y'], s.outputs['Z']


def rivet(part, target, name='pc_rivet', verts=None):
    """Bind every vertex of `part` to the nearest triangle of `target` at the CURRENT pose (the rest pose of the
    pair) and rebuild it from that triangle's evaluated corners every frame. `part` has an identity transform."""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import closest_point_on_tri
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    te = target.evaluated_get(dg)
    tme = te.to_mesh()
    tw = te.matrix_world
    P = [tw @ v.co for v in tme.vertices]
    tme.calc_loop_triangles()
    tris = [(tuple(t.vertices), t.polygon_index) for t in tme.loop_triangles]
    polys = {}
    for k, (vs, pi) in enumerate(tris):
        polys.setdefault(pi, []).append(vs)
    bvh = BVHTree.FromPolygons([tuple(p) for p in P], [tuple(pl.vertices) for pl in tme.polygons])
    ia, ib, ic, bary, off = [], [], [], [], []
    pw = part.matrix_world
    sel = set(range(len(part.data.vertices))) if verts is None else set(verts)
    for v in part.data.vertices:
        p = pw @ v.co
        loc, nrm, pi, d = bvh.find_nearest(p)
        best = None
        for vs in polys[pi]:
            a, b, c = (P[i] for i in vs)
            q = closest_point_on_tri(p, a, b, c)
            dd = (p - q).length
            if best is None or dd < best[0]:
                best = (dd, vs)
        vs = best[1]
        a, b, c = (P[i] for i in vs)
        # barycentric of the point's projection on the triangle's plane (extrapolated: linear, so exact on motion)
        e1, e2 = b - a, c - a
        n = e1.cross(e2).normalized()
        t1 = e1.normalized()
        t2 = n.cross(t1)
        w = p - a
        d11, d12, d22 = e1.dot(e1), e1.dot(e2), e2.dot(e2)
        pe1, pe2 = (w - n * w.dot(n)).dot(e1), (w - n * w.dot(n)).dot(e2)
        den = d11 * d22 - d12 * d12
        u = (d22 * pe1 - d12 * pe2) / den
        vv = (d11 * pe2 - d12 * pe1) / den
        base = a * (1 - u - vv) + b * u + c * vv
        r = p - base
        ia.append(vs[0]); ib.append(vs[1]); ic.append(vs[2])
        bary.append((1 - u - vv, u, vv))
        off.append((r.dot(t1), r.dot(t2), r.dot(n)))
    te.to_mesh_clear()
    me = part.data
    key = name.replace(' ', '_')
    _attr(me, key + '_a', 'INT', ia); _attr(me, key + '_b', 'INT', ib); _attr(me, key + '_c', 'INT', ic)
    _attr(me, key + '_bary', 'FLOAT_VECTOR', bary, True); _attr(me, key + '_off', 'FLOAT_VECTOR', off, True)
    _attr(me, key + '_sel', 'BOOLEAN', [v.index in sel for v in me.vertices])
    g, gi, go = _new_group(name + '_' + part.name)
    pos = g.nodes.new('GeometryNodeInputPosition').outputs['Position']
    tg = _object_info(g, target)
    pa, pb, pc = (_sample(g, tg, pos, _named(g, key + '_' + k, 'INT')) for k in 'abc')
    b0, b1, b2 = _sep(g, _named(g, key + '_bary', 'FLOAT_VECTOR'))
    o0, o1, o2 = _sep(g, _named(g, key + '_off', 'FLOAT_VECTOR'))
    t1, t2, n = _tri_frame(g, pa, pb, pc)
    base = _vm(g, 'ADD', _vm(g, 'ADD', _vm(g, 'SCALE', pa, scale=b0), _vm(g, 'SCALE', pb, scale=b1)),
               _vm(g, 'SCALE', pc, scale=b2))
    res = _vm(g, 'ADD', _vm(g, 'ADD', base, _vm(g, 'SCALE', t1, scale=o0)),
              _vm(g, 'ADD', _vm(g, 'SCALE', t2, scale=o1), _vm(g, 'SCALE', n, scale=o2)))
    sp = g.nodes.new('GeometryNodeSetPosition')
    g.links.new(gi.outputs['Geometry'], sp.inputs['Geometry'])
    g.links.new(res, sp.inputs['Position'])
    g.links.new(_named(g, key + '_sel', 'BOOLEAN'), sp.inputs['Selection'])
    g.links.new(sp.outputs['Geometry'], go.inputs['Geometry'])
    mod = part.modifiers.new(name, 'NODES')
    mod.node_group = g
    add_magnet(part, {'kind': 'rivet', 'target': target.name, 'name': name, 'verts': None if verts is None else len(sel)})
    return mod


# --------------------------------------------------------------------------- STITCH
K = 4                                                              # ring vertices a band vertex follows (smooth)


def stitch(part, cuff, ring_ids, pair_cuff, falloff_ids, falloff_w, near_ring, name='pc_stitch'):
    """Hold the edge ring `ring_ids` of `part` to `cuff` (vertex pairs `pair_cuff[vid]`). `falloff_ids` get the weight
    `falloff_w[vid]` (0..1) and follow `near_ring[vid]`, the list of their K nearest ring vertices with weights
    [(ring vid, weight), ...] (inverse distance, summing to 1) - a smooth field, not a nearest-vertex step. The
    modifier sits AFTER the armature: pos += w * sum_k wk * (cuff[pair(rk)] - self[rk])."""
    me = part.data
    nv = len(me.vertices)
    w = [0.0] * nv
    rk = [[i] * K for i in range(nv)]
    ck = [[0] * K for _ in range(nv)]
    wk = [[1.0] + [0.0] * (K - 1) for _ in range(nv)]
    for v in ring_ids:
        w[v] = 1.0
        rk[v] = [v] * K
        ck[v] = [pair_cuff[v]] * K
    for v in falloff_ids:
        lst = near_ring[v]
        w[v] = falloff_w[v]
        rk[v] = [r for r, _ in lst] + [lst[0][0]] * (K - len(lst))
        ck[v] = [pair_cuff[r] for r in rk[v]]
        wk[v] = [x for _, x in lst] + [0.0] * (K - len(lst))
    _attr(me, 'pc_stitch', 'FLOAT', w)
    g, gi, go = _new_group(name + '_' + part.name)
    pos = g.nodes.new('GeometryNodeInputPosition').outputs['Position']
    cg = _object_info(g, cuff)
    wn = _named(g, 'pc_stitch', 'FLOAT')
    acc = None
    for k in range(K):
        _attr(me, f'pc_sr{k}', 'INT', [rk[i][k] for i in range(nv)])
        _attr(me, f'pc_sc{k}', 'INT', [ck[i][k] for i in range(nv)])
        _attr(me, f'pc_sw{k}', 'FLOAT', [wk[i][k] for i in range(nv)])
        d = _vm(g, 'SUBTRACT', _sample(g, cg, pos, _named(g, f'pc_sc{k}', 'INT')),
                _sample(g, gi.outputs['Geometry'], pos, _named(g, f'pc_sr{k}', 'INT')))
        d = _vm(g, 'SCALE', d, scale=_named(g, f'pc_sw{k}', 'FLOAT'))
        acc = d if acc is None else _vm(g, 'ADD', acc, d)
    sp = g.nodes.new('GeometryNodeSetPosition')
    g.links.new(gi.outputs['Geometry'], sp.inputs['Geometry'])
    g.links.new(_vm(g, 'SCALE', acc, scale=wn), sp.inputs['Offset'])
    g.links.new(sp.outputs['Geometry'], go.inputs['Geometry'])
    mod = part.modifiers.new(name, 'NODES')
    mod.node_group = g
    add_magnet(part, {'kind': 'stitch', 'to': cuff.name, 'ring': list(ring_ids),
                      'pair': {str(k): v for k, v in pair_cuff.items()}, 'falloff': len(falloff_ids), 'k': K})
    return mod


# --------------------------------------------------------------------------- RECIPE: the "magnets" key
import math  # noqa: E402


def _by_socket(objs, sock):
    for o in objs:
        if o.get('pc_socket') == sock and o.type == 'MESH' and not o.get('pc_magnet_cuff'):
            return o
    return None


PCT = 0.97


def _near_radius(ob, c, ax, half):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    mw = e.matrix_world
    rs = []
    for v in me.vertices:
        d = mw @ v.co - c
        a = d.dot(ax)
        r = (d - ax * a).length
        if abs(a) <= half and r < 0.11:                 # nearer than the other leg / the hakama
            rs.append(r)
    e.to_mesh_clear()
    rs.sort()
    return rs[min(len(rs) - 1, int(len(rs) * PCT))] if rs else None


def _axial_extent(ob, c, ax, near=0.22, rmax=0.11):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    mw = e.matrix_world
    ss = []
    for v in me.vertices:
        d = mw @ v.co - c
        if d.length < near and (d - ax * d.dot(ax)).length < rmax:
            ss.append(d.dot(ax))
    e.to_mesh_clear()
    return (min(ss), max(ss)) if ss else None


def apply_recipe(ch, specs):
    """ch = modular_builder.build() result. Each spec makes a COVER BAND over a seam, magnetised to both sides:
      {"id": "ankle", "kind": "cover", "sides": ["L", "R"], "from": "{s}shin", "to": "{s}foot", "t": 1.0,
       "upper": "knee.{S}", "lower": "ankle.{S}", "height": 0.09, "n": 14, "grow": 1.04, "min_r": 0.0}
    {s} is l/r, {S} L/R; from/to are joints (the seam axis), t the fraction along it, upper/lower the PART SOCKETS
    on each side. The top ring rivets to the upper part, the bottom ring to the lower part (both read their EVALUATED
    triangles), so the band follows both through every bend and fills the opening. Radius = the 90th percentile of the
    two parts' radius round the axis at the seam, times `grow` (or `min_r`). Returns the objects made."""
    made = []
    coll, J, objs = ch['collection'], ch['joints'], ch['objects']
    bpy.context.view_layer.update()
    for sp in specs:
        if sp.get('kind') == 'stitch':
            made += _apply_stitch(ch, sp)
            continue
        if sp.get('kind', 'cover') != 'cover':
            continue
        for S in sp.get('sides', ['']):
            s = S.lower()
            fmt = lambda x: x.replace('{s}', s).replace('{S}', S)
            ja, jb = J[fmt(sp['from'])], J[fmt(sp['to'])]
            a, b = ja.matrix_world.translation.copy(), jb.matrix_world.translation.copy()
            ax = (b - a).normalized()
            c = a + (b - a) * float(sp.get('t', 1.0)) + ax * float(sp.get('shift', 0.0))
            up, lo = _by_socket(objs, fmt(sp['upper'])), _by_socket(objs, fmt(sp['lower']))
            if not up or not lo:
                print(f'[magnets] {sp["id"]} {S}: no part on {fmt(sp["upper"])} / {fmt(sp["lower"])}')
                continue
            if sp.get('auto', True):
                # the seam window as the seam check finds it: where both parts have paper along the axis at rest
                # (or the space between them when they only abut), the band centred on it, a little taller than it
                ex = [_axial_extent(up, c, ax), _axial_extent(lo, c, ax)]
                if all(ex):
                    w0, w1 = max(ex[0][0], ex[1][0]), min(ex[0][1], ex[1][1])
                    if w1 < w0:
                        w0, w1 = w1, w0
                    c = c + ax * ((w0 + w1) / 2)
                    sp = dict(sp, height=max(float(sp.get('height', 0.0)), (w1 - w0) + float(sp.get('overlap', 0.05))))
            h, n = float(sp.get('height', 0.09)), int(sp.get('n', 14))
            rs = [r for r in (_near_radius(up, c, ax, h), _near_radius(lo, c, ax, h)) if r]
            print('[magnets] radius of the two parts at the seam (mm):', [round(x * 1000) for x in rs])
            r = max(max(rs) * float(sp.get('grow', 1.04)) if rs else 0.05, float(sp.get('min_r', 0.0)))
            u0 = ax.cross(Vector((1, 0, 0)) if abs(ax.x) < 0.9 else Vector((0, 1, 0))).normalized()
            u1 = ax.cross(u0)
            ring = lambda z: [c + ax * z + (u0 * math.cos(k * math.tau / n) + u1 * math.sin(k * math.tau / n)) * r for k in range(n)]
            top, bot = ring(-h / 2), ring(h / 2)
            me = bpy.data.meshes.new(f'{sp["id"]}_{S}')
            me.from_pydata([tuple(p) for p in top + bot], [], [(i, (i + 1) % n, n + (i + 1) % n, n + i) for i in range(n)])
            me.update()
            ob = bpy.data.objects.new(f'{sp["id"]}_{S}_cover', me)
            coll.objects.link(ob)
            ob['pc_recipe'] = 'magnet_cover'
            ob['pc_magnet_cuff'] = 1
            ob['pc_bind'] = 'magnets'
            mats = [m for m in lo.data.materials if m]
            if mats:
                ob.data.materials.append(mats[0])
            rivet(ob, up, name='pc_rv_top', verts=range(0, n))
            rivet(ob, lo, name='pc_rv_bot', verts=range(n, 2 * n))
            ch['objects'].append(ob)
            made.append(ob)
            print(f'[magnets] {sp["id"]} {S}: radius {r*1000:.0f} mm, height {h*1000:.0f} mm, top on {up.name}, bottom on {lo.name}')
    return made


def _eval_world(ob):
    dg = bpy.context.evaluated_depsgraph_get()
    e = ob.evaluated_get(dg)
    me = e.to_mesh()
    mw = e.matrix_world
    out = [mw @ v.co for v in me.vertices]
    e.to_mesh_clear()
    return out


def _apply_stitch(ch, sp):
    """STITCH an end ring of one part to a RIVETED ring on its neighbour:
      {"id": "shoulder", "kind": "stitch", "sides": ["L", "R"], "part": "shoulder.{S}", "to": "chest",
       "axis": ["{s}S", "{s}E"], "end": "min", "ring": 0.06, "fall": 0.28, "k": 4}
    `part` = the socket of the part whose end is stitched, `to` the socket of the neighbour it is sewn to, `axis` the two
    joints the part runs along (t = 0 at the first, 1 at the second; the end is the `min` or `max` side, `ring` the band
    of the part's length counted as the edge ring, `fall` the band behind it that follows). The ring is found by
    position (an AI mesh has no clean boundary loop): the vertices in the end band, ordered round the axis. The helper
    ring is a loop of vertices riveted to the neighbour at the build pose; the part's ring is stitched to it."""
    import numpy as np
    made = []
    coll, J, objs = ch['collection'], ch['joints'], ch['objects']
    for S in sp.get('sides', ['']):
        s = S.lower()
        fmt = lambda x: x.replace('{s}', s).replace('{S}', S)
        part, nb = _by_socket(objs, fmt(sp['part'])), _by_socket(objs, fmt(sp['to']))
        if not part or not nb or not len(part.data.vertices):
            print(f'[magnets] {sp["id"]} {S}: no part on {fmt(sp["part"])} / {fmt(sp["to"])}')
            continue
        a = J[fmt(sp['axis'][0])].matrix_world.translation.copy()
        b = J[fmt(sp['axis'][1])].matrix_world.translation.copy()
        L = (b - a).length
        ax = (b - a) / L
        co = _eval_world(part)
        t = np.array([(p - a).dot(ax) / L for p in co])
        ring_t, fall_t = float(sp.get('ring', 0.06)), float(sp.get('fall', 0.28))
        if sp.get('end', 'min') == 'min':
            e = float(np.percentile(t, 0.5))
            u = t - e
        else:
            e = float(np.percentile(t, 99.5))
            u = e - t
        ring = [i for i in range(len(co)) if u[i] <= ring_t]
        fall = [i for i in range(len(co)) if ring_t < u[i] <= ring_t + fall_t]
        if len(ring) < 3:
            print(f'[magnets] {sp["id"]} {S}: ring of {len(ring)} vertices, skipped')
            continue
        u0 = ax.cross(Vector((0, 1, 0)) if abs(ax.y) < 0.9 else Vector((1, 0, 0))).normalized()
        u1 = ax.cross(u0)
        ang = {i: math.atan2((co[i] - a).dot(u1), (co[i] - a).dot(u0)) for i in ring}
        ring.sort(key=lambda i: ang[i])
        pair = {v: k for k, v in enumerate(ring)}
        rp = np.array([list(co[i]) for i in ring])
        K_ = K
        near, fw = {}, {}
        for i in fall:
            d = np.linalg.norm(rp - np.array(list(co[i])), axis=1)
            ks = np.argsort(d)[:K_]
            w = 1.0 / np.maximum(d[ks], 0.005) ** 2
            near[i] = [(ring[int(k)], float(x)) for k, x in zip(ks, w / w.sum())]
            x = 1.0 - (u[i] - ring_t) / fall_t
            fw[i] = x * x * (3 - 2 * x)
        me = bpy.data.meshes.new(f'{sp["id"]}_{S}_seam')
        me.from_pydata([tuple(co[i]) for i in ring], [(k, (k + 1) % len(ring)) for k in range(len(ring))], [])
        helper = bpy.data.objects.new(f'{sp["id"]}_{S}_seam', me)
        coll.objects.link(helper)
        helper['pc_magnet_cuff'] = 1
        helper['pc_recipe'] = 'magnet_seam'
        helper.hide_render = True
        rivet(helper, nb, name='pc_rv_seam')
        stitch(part, helper, ring, pair, fall, fw, near, name='pc_stitch')
        ch['objects'].append(helper)
        made.append(helper)
        print(f'[magnets] {sp["id"]} {S}: stitched {len(ring)}-vertex ring (+{len(fall)} band) of {part.name} to {nb.name}')
    return made
