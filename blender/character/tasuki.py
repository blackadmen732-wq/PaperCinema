"""TASUKI: the sleeves tied back with a cord (30 Nov, the chief; Mark's rig review: a raised sleeve covers the face).

Samurai tied their sleeves back for fighting. Opt-in per recipe:   "tasuki": {}   (and the two accessory parts
tasuki_ring + tasuki_cross in `add`). A recipe without "tasuki" never gets here.

What it does, in the REST pose, after the build skinned the sleeves:
  1. every sleeve mesh (a part whose recipe name holds "sleeve" on a shoulder socket) is GATHERED toward the shoulder:
     below the cord (`drop` m under the shoulder) its length is compressed to `compress` of what it was and its width
     to `radius`, so the hanging bag of the generated sleeve becomes a short bunch on the upper arm;
  2. the sleeve is skinned again (the weights followed the old, long shape: a hem now at the upper arm must follow the
     upper arm, not the forearm);
  3. the cord ring is fitted to the gathered cloth, and the back cross is laid on the torso's real surface.
"""
import math

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

import part_registry as reg


def _sm(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def gather(rig, built, spec, skin_object):
    spec = spec if isinstance(spec, dict) else {}
    drop = float(spec.get('drop', 0.15))
    comp = float(spec.get('compress', 0.38))
    radius = float(spec.get('radius', 0.55))
    max_r = float(spec.get('max_r', 0.085))
    report = []
    for ob in built:
        rc = str(ob.get('pc_recipe', ''))
        sock = str(ob.get('pc_socket', ''))
        if ob.type != 'MESH' or 'sleeve' not in rc or not sock.endswith(('.L', '.R')) or '_band' in ob.name:
            continue
        side = sock[-1].lower()
        S = Vector(reg.REST[side + 'S'])
        zc = S.z - drop
        M = ob.matrix_world
        Mi = M.inverted()
        for v in ob.data.vertices:
            w = M @ v.co
            if w.z < zc:
                w.z = zc - (zc - w.z) * comp
            f = 1.0 - (1.0 - radius) * _sm((zc - (M @ v.co).z) / 0.10 + 0.25)    # starts just above the cord: the shoulder seam stays as it was
            dx, dy = (w.x - S.x) * f, (w.y - S.y) * f
            r = math.hypot(dx, dy)
            if r > max_r:                                  # a soft ceiling: the bunch is thick, not a bag
                k = max_r + (r - max_r) * 0.25
                dx, dy = dx * k / r, dy * k / r
            w.x, w.y = S.x + dx, S.y + dy
            v.co = Mi @ w
        ob.data.update()
        bind = str(ob.get('pc_bind', ''))
        bones = bind.split(':', 1)[1].split(',') if bind.startswith('skin:') else [side + 'S', side + 'T']
        old = {v.index: {ob.vertex_groups[g.group].name: g.weight for g in v.groups} for v in ob.data.vertices}
        ob.vertex_groups.clear()
        for m in [m for m in ob.modifiers if m.type == 'ARMATURE']:
            ob.modifiers.remove(m)
        skin_object(ob, rig.rig, bones)
        # the part above the cord did not move: it keeps the weights it was built with (the shoulder seam stays as it was)
        keep = [v.index for v in ob.data.vertices if (M @ v.co).z >= zc + 0.01]
        for i in keep:
            for gname, gw in old[i].items():
                g = ob.vertex_groups.get(gname) or ob.vertex_groups.new(name=gname)
                g.add([i], gw, 'REPLACE')
            for g in ob.vertex_groups:
                if g.name not in old[i]:
                    try:
                        g.remove([i])
                    except RuntimeError:
                        pass
        # the cord ring of this side: fitted to the gathered cloth at the cord
        rad = sorted(math.hypot((M @ v.co).x - S.x, (M @ v.co).y - S.y) for v in ob.data.vertices
                     if abs((M @ v.co).z - zc) < 0.03)
        ring_r = rad[int(len(rad) * 0.6)] if rad else 0.07          # the cloth's typical radius there, not a stray flap
        for r_ in built:
            if r_.get('pc_recipe') == 'tasuki_ring' and str(r_.get('pc_socket', '')).endswith(sock[-1]):
                for v in r_.data.vertices:
                    w = r_.matrix_world @ v.co
                    dx, dy = w.x - S.x, w.y - S.y
                    n = math.hypot(dx, dy) or 1.0
                    k = (ring_r + 0.004) / n
                    v.co = r_.matrix_world.inverted() @ Vector((S.x + dx * k, S.y + dy * k, w.z))
                r_.data.update()
        report.append(f'tasuki: {ob.name} gathered above z {zc:.2f}, cord ring r {ring_r * 100:.1f} cm')
    # the back cross hugs the torso's real back
    tor = [o for o in built if o.type == 'MESH' and str(o.get('pc_recipe', '')).endswith(('torso_t1', 'torso')) or 'torso' in str(o.get('pc_recipe', ''))]
    crosses = [o for o in built if o.get('pc_recipe') == 'tasuki_cross']
    if tor and crosses:
        verts, polys, off = [], [], 0
        for t in tor:
            me = t.data
            me.calc_loop_triangles()
            verts += [t.matrix_world @ v.co for v in me.vertices]
            polys += [tuple(off + i for i in tri.vertices) for tri in me.loop_triangles]
            off += len(me.vertices)
        bvh = BVHTree.FromPolygons(verts, polys)
        for c in crosses:
            Mc = c.matrix_world
            for v in c.data.vertices:
                w = Mc @ v.co
                hit = bvh.ray_cast(Vector((w.x, 0.6, w.z)), Vector((0, -1, 0)), 1.2)
                if hit[0] is not None:
                    w.y = hit[0].y + 0.004 + (0.003 if v.co.y > 0 else 0.0)
                    v.co = Mc.inverted() @ w
            c.data.update()
        report.append(f'tasuki: back cross laid on {len(tor)} torso piece(s)')
    return report
