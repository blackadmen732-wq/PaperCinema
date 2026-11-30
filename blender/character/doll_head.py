"""DOLL HEAD (Mark, 29 Nov: "make the face with the right proportions, make the other side of the head hollow like a doll,
and put the head accessories on to cover the rest ... like switching masks on a face").

ONE base head, varied by data (library/doll-heads.json): a standard folded-paper SHELL, a thin one-sheet dome (open under
the jaw, nothing inside: hollow), with
  - a recessed FACE SOCKET in front, an authored frame: joint = the head bone, local frame = the rig's rest axes, landmarks
    brow centre, temples, chin (stored on the object as pc_head_socket, read by face_plate.measure_head);
  - a neck sleeve that runs down into the collar;
  - a back that is a clean paper shape (the monk shows it bare); headwear (hair, hood, kabuto, kasa, headband) covers the
    rest on the head's own sockets.
Faces are masks on the socket (blender/character/face_plate.py): one swap = one data change.

Parameters (a variant of doll-heads.json, or recipe params): size, skull_len, jaw_w, neck_len, recess.
"""
import json
import math
import os

import bmesh

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FILE = os.path.join(REPO, 'library', 'doll-heads.json')
N = 16                                            # sides of every ring: 22.5 degrees a facet; vertex 0 is the front

# the standard head, rest space (the rig faces -Y, the head bone's rest joint is at the neck top ~1.47 m). Each ring:
# (z, half-width, half-depth, centre y). The chin is at 1.508 m and the eye line 1.61 m: the rig's own (docs/AI-PARTS.md).
RINGS = [
    ('jaw',   1.512, 0.052, 0.066, 0.026),
    ('cheek', 1.552, 0.072, 0.083, 0.030),
    ('eye',   1.610, 0.082, 0.094, 0.032),
    ('brow',  1.655, 0.083, 0.095, 0.033),
    ('upper', 1.692, 0.072, 0.086, 0.035),
    ('crown', 1.722, 0.048, 0.062, 0.038),
]
APEX = (0.0, 0.040, 1.738)
CHIN_Z, BROW_Z = 1.508, 1.628                     # the socket's authored heights (the rig's eye line is 1.61 m)


def variants():
    return json.load(open(FILE))


def build_part(ctx, P, rnd):
    """The doll head shell: one sheet of washi, hollow, with a recessed face socket and a neck sleeve."""
    from part_registry import skin_rings
    from mathutils import Vector
    v = dict(variants().get(P.get('variant', 'standard'), {}))
    v.update({k: P[k] for k in ('size', 'skull_len', 'jaw_w', 'neck_len', 'recess', 'sheet') if k in P and P[k] is not None})
    size, skull, jaw_w, neck_len = (float(v.get(k, d)) for k, d in (('size', 1.0), ('skull_len', 1.0), ('jaw_w', 1.0), ('neck_len', 0.11)))
    recess = float(v.get('recess', 0.005))
    cy0 = 0.030
    rings = []
    # neck sleeve: two rings, narrow, running down into the collar
    zn = CHIN_Z - neck_len
    for z, rx, ry, cy in ((zn, 0.044, 0.046, 0.016), (CHIN_Z - 0.012, 0.046, 0.049, 0.018)):
        rings.append((z, rx, ry, cy, 'neck'))
    for nm, z, rx, ry, cy in RINGS:
        rx = rx * size * (jaw_w if nm in ('jaw', 'cheek') else 1.0)
        ry = ry * size * skull
        zz = CHIN_Z + (z - CHIN_Z) * size
        rings.append((zz, rx, ry, cy0 + (cy - cy0) * skull + (cy0 - 0.030), nm))
    bm = bmesh.new()
    vs = []
    for z, rx, ry, cy, nm in rings:
        row = []
        for i in range(N):
            t = 2 * math.pi * i / N
            x, y = rx * math.sin(t), cy - ry * math.cos(t)
            if nm in ('jaw', 'cheek', 'eye', 'brow') and (i <= 2 or i >= N - 2):   # the face socket: the front five facets step back
                y += recess * (1.0 if i in (0, 1, N - 1) else 0.55)
            row.append(bm.verts.new((x, y, z)))
        vs.append(row)
    for a, b in zip(vs, vs[1:]):
        for i in range(N):
            j = (i + 1) % N
            bm.faces.new((a[i], a[j], b[j], b[i]))
    apex = bm.verts.new((APEX[0], cy0 + (APEX[1] - cy0) * skull, CHIN_Z + (APEX[2] - CHIN_Z) * size))
    for i in range(N):
        bm.faces.new((vs[-1][i], vs[-1][(i + 1) % N], apex))
    apex_co = tuple(apex.co)
    # NOT capped at the neck bottom: the shell is a hollow sheet, open under the collar
    mat = ctx.mat(v.get('sheet', 'washi_natural'), glow=ctx.lit(0.25))
    ob = ctx.add('doll_head', bm, [mat, ctx.mat('seam_shadow')], thickness=0.004)
    ob['pc_head_socket'] = json.dumps({'joint': 'head', 'frame': 'rest', 'cx': 0.0, 'chin_z': CHIN_Z, 'brow_z': BROW_Z,
                                  'temple_span': round(0.135 * size, 4), 'eye_z': 1.61, 'skin_width': round(0.164 * size, 4),
                                  'top': APEX[2], 'apex': list(apex_co), 'rings': [[round(z, 4), round(rx, 4), round(ry, 4), round(cy, 4), nm] for z, rx, ry, cy, nm in rings]})
    ob['pc_doll'] = P.get('variant', 'standard')
    if v.get('ears', True) and not P.get('covered'):
        # a small folded tab each side at the ear line (hidden: omitted when hair or a hood covers the head, so no tab ever
        # pokes through headwear; a bare shell (the monk) shows them)
        import doll_wear as DW
        from mathutils import Vector
        sk = json.loads(ob['pc_head_socket'])
        for side in (-1, 1):
            eb = bmesh.new()
            p0, nrm = DW.surf(sk, 112.0 * side, 1.600, -0.002)
            DW.blade(eb, p0, Vector((side * 0.9, 0.55, 0.0)), Vector((0, 0, 1)), float(v.get('ear_len', 0.03)), float(v.get('ear_h', 0.036)), curl=0.006, belly=0.85)
            eo = ctx.add('doll_ear', eb, [ctx.mat(v.get('sheet', 'washi_natural'))], thickness=0.0, rim_mat=False)
            eo['pc_open'] = 1
    ob['pc_open'] = 1
    return ob


# =========================================================================== headwear that mounts on the shell
WEAR = os.path.join(REPO, 'library', 'doll-headwear.json')


def _head_socket(ctx):
    for o in ctx.objects:
        if o.get('pc_head_socket'):
            return json.loads(o['pc_head_socket'])
    raise ValueError('doll headwear: build a doll_head first (slot head is built before hair and hats)')


def build_wear(ctx, P, rnd):
    """Headwear for the doll head, cut from the shell's own rings (library/doll-headwear.json): a sheet laid `off` metres
    off the shell from its lower edge `z_lo` to the crown, with the front opening (z0..z1, half-width hw) left open so the
    face mask shows, and an optional bun. It hides the shell's seams and its open back; the shell itself needs no fixing."""
    style = dict(json.load(open(WEAR))[P.get('style', 'hair')])
    style.update({k: v for k, v in P.items() if k in style})
    sk = _head_socket(ctx)
    if any(k in style for k in ('blades', 'bundle', 'bun_ball', 'cowl')):
        return _build_folded_wear(ctx, P, style, sk, rnd)
    off, z_lo = float(style['off']), float(style['z_lo'])
    z0, z1, hw = style['window']
    rings = [r for r in sk['rings'] if r[0] >= z_lo - 1e-6 or r[4] in ('jaw',)]
    low = [r for r in sk['rings'] if r[0] < z_lo - 1e-6]
    if low:                                       # a ring interpolated exactly at the lower edge
        a, b = low[-1], next(r for r in sk['rings'] if r[0] >= z_lo - 1e-6)
        t = (z_lo - a[0]) / (b[0] - a[0])
        rings = [[z_lo, a[1] + (b[1] - a[1]) * t, a[2] + (b[2] - a[2]) * t, a[3] + (b[3] - a[3]) * t, 'edge']] + \
                [r for r in rings if r[0] > z_lo + 1e-6]
    bm = bmesh.new()
    vs = []
    for z, rx, ry, cy, nm in rings:
        row = []
        for i in range(N):
            t = 2 * math.pi * i / N
            row.append(bm.verts.new(((rx + off) * math.sin(t), cy - (ry + off) * math.cos(t), z + (0.0 if nm != 'edge' else 0.0))))
        vs.append(row)
    ap = sk['apex']
    apex = bm.verts.new((ap[0], ap[1], ap[2] + off))
    quads = []
    for a, b in zip(vs, vs[1:]):
        for i in range(N):
            quads.append((a[i], a[(i + 1) % N], b[(i + 1) % N], b[i]))
    for i in range(N):
        quads.append((vs[-1][i], vs[-1][(i + 1) % N], apex))
    for q in quads:
        c = sum((v.co for v in q), q[0].co * 0) / len(q)
        front = c.y < (sk['rings'][3][3] - 0.02)
        if front and z0 <= c.z <= z1 and abs(c.x) < hw:
            continue                              # the opening: the face mask shows through it
        try:
            bm.faces.new(q)
        except ValueError:
            pass
    if style.get('bun'):                          # a rolled topknot rising from the crown, leaning forward
        from mathutils import Matrix
        from part_registry import skin_rings, poly_ring
        L = float(style['bun'])
        bm2 = bmesh.new()
        skin_rings(bm2, [poly_ring(6, 0.030, 0), poly_ring(6, 0.034, L * 0.55), poly_ring(6, 0.022, L)], cap_first=True, cap_last=True)
        bmesh.ops.rotate(bm2, verts=bm2.verts, cent=(0, 0, 0), matrix=Matrix.Rotation(-0.55, 3, 'X'))
        bmesh.ops.translate(bm2, vec=(0, ap[1] + 0.004, ap[2] - 0.012), verts=bm2.verts)
        ctx.add('doll_bun', bm2, [ctx.mat(style.get('bun_sheet', style['sheet']))], thickness=0.0)
    mat = ctx.mat(style['sheet'])
    ob = ctx.add('doll_' + P.get('style', 'hair'), bm, [mat, ctx.mat('seam_shadow')], thickness=0.004)
    ob['pc_open'] = 1
    return ob


def _build_folded_wear(ctx, P, style, sk, rnd):
    """Hair and hoods from Mark's boards (doll_wear.py): layered folded blades, a tied bundle, a braided bun, locks, flowers,
    a cowl with a knot. Each piece is its own sheet object on the same bone."""
    import doll_wear as DW
    name = 'doll_' + P.get('style', 'hair').replace('-', '_')
    if 'cowl' in style:
        bm, extra = DW.hood(ctx, sk, style, rnd, name)
    else:
        bm, extra = DW.hair(ctx, sk, style, rnd, None, name)
    ob = ctx.add(name, bm, [ctx.mat(style['sheet']), ctx.mat('seam_shadow')], thickness=0.0, rim_mat=False)
    ob['pc_open'] = 1
    for nm, b, sheet in extra:
        o = ctx.add(nm, b, [ctx.mat(sheet)], thickness=0.0, rim_mat=False)
        o['pc_open'] = 1
        o['pc_layered'] = 1
    ob['pc_layered'] = 1
    return ob
