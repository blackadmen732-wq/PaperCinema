"""FACE PLATE: a shallow folded-paper face fitted to the FRONT of an existing head (Mark, 29 Nov).

    recipe:  "face": "face-oval"        (absent = faceless; optional "face_fit": {"width": 0.8, "lift": 0.004})
    data:    library/faces.json         (outline, holes, landmarks, relief: tools/face_prep.py traces them from the boards)
    paint:   assets/models/faces/<id>/  (color.png = the board projected from the front, ink.png = its dark lines,
                                         glow.png = lit eyes, when the face has them)

One module, no code per face. The plate is made of the same washi as everything else: a constrained-Delaunay
triangulation of the board's outline (holes cut out), vertices lifted by a few folds (brow, nose ridge, eye sockets,
cheek planes, chin; a snout for the fox), then laid on the head: sized from the head's own front-facing skin
(width at the eye line, chin, hairline), every vertex put just in front of the surface under it. The plate is a
rigid part on the head bone, so it follows every pose; the head underneath is untouched.
"""
import json
import math
import os

import bmesh
import bpy
import sys
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_mount  # noqa: E402
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FACES_FILE = os.path.join(REPO, 'library', 'faces.json')
_DATA = {}

# relief in plate widths (W = the plate's width in metres). Every face may override any of these in faces.json
# ("relief": {...}); the numbers are the depth of the fold, in W, in front of the plate's flat.
RELIEF = dict(nose=0.105, nose_wing=0.045, brow=0.045, socket=0.032, cheek=0.035, mouth=0.014, chin=0.024,
              wrap=0.085, snout=0.17, board=0.012, lid=0.020, lash=0.020, lipu=0.016, lipl=0.020)
SKIN_WORDS = ('natural', 'bleached', 'skin', 'paper')      # sheet names that are bare skin on a generated head


def faces():
    if not _DATA:
        _DATA.update(json.load(open(FACES_FILE)))
    return _DATA


def smooth(t):
    t = min(1.0, max(0.0, t))
    return t * t * (3.0 - 2.0 * t)


def gauss(d, s):
    return math.exp(-(d / s) ** 2)


# =========================================================================== the head
def measure_head(ctx):
    """The head's front-facing SKIN, in rest space: where the face window is. Returns a dict (metres) or None.
    The window is what the plate may cover: from the chin up to the hairline (or the crown, on a bald head), across
    the width at the eyes. `surface` is a BVH of the skin facets only, so hair in front never lifts the plate."""
    from part_registry import PARTS
    heads = [o for o in ctx.objects if PARTS.get(o.get('pc_recipe', ''), {}).get('slot') in ('face', 'head')]
    if not heads:
        return None
    sock = next((json.loads(o['pc_head_socket']) for o in heads if o.get('pc_head_socket')), None)    # a doll head states its socket
    bm = bmesh.new()
    zmin = 9.0
    hair_n = 0
    allz = []
    for o in heads:
        me = o.data
        skin_idx = {i for i, m in enumerate(me.materials) if m and any(k in m.name.lower() for k in SKIN_WORDS)
                    and 'sumi' not in m.name.lower()}
        b = bmesh.new()
        b.from_mesh(me)
        b.faces.ensure_lookup_table()
        for v in b.verts:
            allz.append(v.co.z)
        hair_n += sum(1 for f in b.faces if f.material_index not in skin_idx and f.normal.y < -0.2
                      and f.calc_center_median().z > min(v.co.z for v in b.verts) + 0.11)
        drop = [f for f in b.faces if f.material_index not in skin_idx or f.normal.y > -0.2]
        bmesh.ops.delete(b, geom=drop, context='FACES')
        tmp = bpy.data.meshes.new('_skin')
        b.to_mesh(tmp)
        b.free()
        bm.from_mesh(tmp)
        bpy.data.meshes.remove(tmp)
    if not bm.faces:
        return None
    zs = sorted(f.calc_center_median().z for f in bm.faces)
    xs = [f.calc_center_median() for f in bm.faces]
    lo, hi = zs[int(0.03 * len(zs))], zs[int(0.985 * len(zs))]
    # width at the eye line: the middle of the window, in the front half
    band = [c.x for c in xs if lo + 0.45 * (hi - lo) <= c.z <= lo + 0.65 * (hi - lo)]
    band.sort()
    x0, x1 = band[int(0.03 * len(band))], band[int(0.97 * len(band))]
    bvh = BVHTree.FromBMesh(bm)
    out = dict(socket=sock, chin=lo, top=hi, x0=x0, x1=x1, cx=(x0 + x1) / 2, width=x1 - x0, bvh=bvh, head_top=max(allz),
               head_bottom=min(allz), faces=len(bm.faces), hair_front=hair_n > 20)
    bm.free()
    return out


def front_y(bvh, x, z, around=0.010):
    """The foremost (most -Y) skin surface near (x, z): the plate floats above bumps, never inside them."""
    best = None
    for dx, dz in ((0, 0), (around, 0), (-around, 0), (0, around), (0, -around)):
        h = bvh.ray_cast(Vector((x + dx, -1.0, z + dz)), Vector((0, 1, 0)))
        if h[0] is not None and (best is None or h[0].y < best):
            best = h[0].y
    if best is None:
        near = bvh.find_nearest(Vector((x, -0.1, z)))
        best = near[0].y if near and near[0] is not None else None
    return best


# =========================================================================== the plate
def _hw(poly, y):
    """Half-width of the outline at row y (x in -1..1): for placing rows of interior points."""
    xs = []
    n = len(poly)
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        if (ya <= y < yb) or (yb <= y < ya):
            xs.append(xa + (y - ya) / (yb - ya) * (xb - xa))
    return (min(xs), max(xs)) if len(xs) >= 2 else (0.0, 0.0)


def _inside(poly, x, y):
    c = False
    n = len(poly)
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        if (ya > y) != (yb > y) and x < xa + (y - ya) / (yb - ya) * (xb - xa):
            c = not c
    return c


def _edge_dist(polys, x, y, ax):
    best = 9.0
    for poly in polys:
        n = len(poly)
        for i in range(n):
            ax_, ay_ = poly[i][0] * ax, poly[i][1]
            bx_, by_ = poly[(i + 1) % n][0] * ax, poly[(i + 1) % n][1]
            dx, dy = bx_ - ax_, by_ - ay_
            L = dx * dx + dy * dy or 1e-9
            t = max(0.0, min(1.0, ((x * ax - ax_) * dx + (y - ay_) * dy) / L))
            best = min(best, math.hypot(x * ax - ax_ - t * dx, y - ay_ - t * dy))
    return best


def landmarks(e):
    lm = dict(e.get('landmarks') or {})
    lm.update(e.get('landmarks_override') or {})
    if 'eye' in lm and 'mouth' in lm and 'nose' not in lm:
        lm['nose'] = lm['eye'] + 0.60 * (lm['mouth'] - lm['eye'])
    return lm


def interior_points(e, aspect, mount):
    """Where the folds are: the brow centre (a mount landmark, always a vertex), rows for brow, lids, eye, nose, cheek,
    lips and chin, then a coarse lattice between them. Only inside the outline, away from its edge and the holes."""
    poly = e['outline']
    kind = e['kind']
    lm = landmarks(e)
    holes = e['holes']
    polys = [poly] + list(holes)
    pts = [(mount['brow'][0], mount['brow'][1], 'mount')]

    def ok(x, y, edge=0.06):
        return _inside(poly, x, y) and not any(_inside(h, x, y) for h in holes) and _edge_dist(polys, x, y, 0.5) > edge

    def near(x, y, r=0.035):
        return any(math.hypot((x - q[0]) * 0.5, (y - q[1]) * aspect * 0.5) < r for q in pts)

    def row(y, xs_abs):
        for x0 in xs_abs:
            for s_ in ((1,) if x0 == 0 else (1, -1)):
                x = s_ * x0
                if ok(x, y) and not near(x, y):
                    pts.append((x, y, 'row'))
    if kind in ('full', 'fox'):
        ey, my, ny = lm['eye'], lm['mouth'], lm['nose']
        row(ey - 0.07, (0.0, 0.22, 0.45, 0.70))                # brow
        row(ey - 0.025, (0.28, 0.40, 0.52, 0.62))              # upper lid
        row(ey + 0.012, (0.28, 0.40, 0.52, 0.62))              # lower lid / slit
        row(ey + 0.07, (0.0, 0.12, 0.5, 0.8))                  # nose bridge
        row(ny, (0.0, 0.13, 0.26, 0.55))                       # nose tip and wings
        row((ny + my) / 2, (0.3, 0.55, 0.78))                  # cheeks
        row(my - 0.025, (0.0, 0.12, 0.24))                     # upper lip
        row(my + 0.028, (0.0, 0.14, 0.24))                     # lower lip
        row(min(0.97, my + (1 - my) * 0.55), (0.0, 0.3, 0.5))  # chin
    else:
        row(0.25, (0.0, 0.5))
        row(0.5, (0.0, 0.5, 0.85))
        row(0.75, (0.0, 0.5))
    yy = 0.06
    while yy < 0.97:                                           # a coarse lattice fills what the rows leave open
        for xx in [i * 0.2 for i in range(-5, 6)]:
            if ok(xx, yy, 0.07) and not near(xx, yy, 0.05):
                pts.append((xx, yy, 'lat'))
        yy += 0.09
    return pts


def height(e, rel, xn, yn, name=None):
    """The fold at a point of the plate, in plate widths, toward the viewer (+). A sampled smooth function: with the
    triangulation sparse, linear interpolation between samples IS the fold."""
    kind = e['kind']
    lm = landmarks(e)
    h = 0.0
    if kind in ('full', 'fox'):
        ey, my, ny = lm['eye'], lm['mouth'], lm['nose']
        ax = abs(xn)
        bridge = smooth((yn - (ey - 0.02)) / max(ny - ey + 0.02, 0.05))        # the nose rises from the eye line to its tip
        tip = smooth((yn - ny + 0.03) / 0.05)
        ridge = (1.0 - smooth(ax / (0.11 if yn < ny else 0.20))) * bridge * (1.0 - 0.7 * smooth((yn - ny) / 0.08))
        h += rel['nose'] * ridge
        h += rel['nose_wing'] * gauss(ax - 0.17, 0.10) * gauss(yn - ny, 0.05)
        h += rel['brow'] * gauss(yn - (ey - 0.065), 0.045) * smooth((ax - 0.04) / 0.2) * (1 - smooth((ax - 0.75) / 0.25))
        h -= rel['socket'] * gauss(ax - 0.42, 0.20) * gauss(yn - (ey + 0.02), 0.05)
        h += rel['cheek'] * gauss(ax - 0.5, 0.22) * gauss(yn - (ey + my) / 2 - 0.02, 0.12)
        h += rel['lid'] * gauss(ax - 0.40, 0.17) * gauss(yn - (ey - 0.022), 0.016)          # the lid folds over the eye
        h -= rel['lash'] * gauss(ax - 0.40, 0.16) * gauss(yn - (ey + 0.012), 0.010)         # the slit under it
        h += rel['lipu'] * gauss(xn, 0.22) * gauss(yn - (my - 0.018), 0.014)                # upper lip
        h -= rel['lipu'] * gauss(xn, 0.26) * gauss(yn - (my + 0.004), 0.008)                # the lip line
        h += rel['lipl'] * gauss(xn, 0.20) * gauss(yn - (my + 0.026), 0.016)                # lower lip
        h += rel['mouth'] * gauss(xn, 0.28) * gauss(yn - my, 0.04)
        h += rel['chin'] * gauss(xn, 0.3) * gauss(yn - min(0.97, my + (1 - my) * 0.6), 0.08)
        if kind == 'fox':
            h += rel['snout'] * smooth((yn - ey) / (ny - ey)) * (1.0 - smooth(ax / 0.7))
    else:
        h += rel['cheek'] * (1 - smooth(abs(xn) / 0.9)) * 0.6                    # a masks's ridge along its middle
    h -= rel['wrap'] * xn * xn                                                   # the plate wraps round the head
    h += rel['board'] * _shade(e, xn, yn)
    return h


def _shade(e, xn, yn):
    """The board's own soft shading as a hint of relief (dark = recessed), bilinear on the 24 x 24 grid."""
    g = e.get('shade')
    if not g:
        return 0.0
    n = len(g)
    s = e.get('tex_square', 1.0)
    u = 0.5 + xn * 0.5 / s
    v = 0.5 + (yn - 0.5) * e['aspect'] / s
    fx, fy = max(0.0, min(n - 1.001, u * n - 0.5)), max(0.0, min(n - 1.001, v * n - 0.5))
    ix, iy = int(fx), int(fy)
    tx, ty = fx - ix, fy - iy
    a = g[iy][ix] * (1 - tx) + g[iy][ix + 1] * tx
    b = g[iy + 1][ix] * (1 - tx) + g[iy + 1][ix + 1] * tx
    return (a * (1 - ty) + b * ty) * 4.0


def structured_grid(e, mount, aspect, poly):
    """A painted face wants folds you can read, and a random Delaunay diagonal reads as noise. So a whole face is a
    STRUCTURED grid: rows at the feature heights (brow, lid, eye, nose, lips, chin), columns as fractions of the local
    half-width, so the first and last column ARE the outline and the rows run through the eyes and the mouth. Mirrored
    diagonals keep it symmetric. The mount landmarks are grid vertices: brow centre (row brow, col 0), temples (row brow,
    outer columns), chin (the bottom apex)."""
    lm = landmarks(e)
    ey, my, ny = lm['eye'], lm['mouth'], lm['nose']
    yb = mount['brow'][1]
    yc = mount['chin'][1]
    ymin = min(p[1] for p in poly)
    cand = [ymin + 0.003, ymin + (yb - ymin) * 0.5, yb, ey - 0.028, ey, ey + 0.016, ey + 0.07, ny - 0.07, ny, (ny + my) / 2,
            my - 0.022, my, my + 0.03, (my + 0.03 + yc) / 2]
    top = ymin + 0.004
    while len(_hw(poly, top)) and _hw(poly, top)[1] - _hw(poly, top)[0] < 0.5 and top < yb - 0.05:
        top += 0.006                                         # the first row is the first one with a real width
    cand[0] = top
    ys = []
    for y in sorted(c for c in cand if ymin <= c < yc - 0.02):
        if ys and abs(y - yb) < 1e-9 and y - ys[-1] <= 0.016:
            ys.pop()
        if not ys or y - ys[-1] > 0.016 or abs(y - yb) < 1e-9:
            ys.append(y)
    us = (-1.0, -0.8, -0.6, -0.44, -0.3, -0.16, 0.0, 0.16, 0.3, 0.44, 0.6, 0.8, 1.0)
    vo, on_edge, rows = [], [], []
    for y in ys:
        xa, xb_ = _hw(poly, y)
        mid, hw = (xa + xb_) / 2, (xb_ - xa) / 2
        if abs(y - yb) < 1e-9:                              # the temples are the mount's own points, exactly
            xa, xb_ = mount['temple_l'][0], mount['temple_r'][0]
            mid, hw = (xa + xb_) / 2, (xb_ - xa) / 2
        idx = []
        for u in us:
            x_ = mid + u * hw
            if abs(y - yb) < 1e-9:                          # brow row: u = 0 is the brow centre itself, the ends the temples
                x_ = mount['brow'][0] + u * ((mount['brow'][0] - mount['temple_l'][0]) if u < 0 else (mount['temple_r'][0] - mount['brow'][0]))
            vo.append(Vector((x_ * 0.5, y * aspect * 0.5)))
            on_edge.append(abs(u) == 1.0 or y == ys[0])
            idx.append(len(vo) - 1)
        rows.append(idx)
    apex = len(vo)
    vo.append(Vector((mount['chin'][0] * 0.5, yc * aspect * 0.5)))
    on_edge.append(True)
    fo = []
    n = len(us)
    for r in range(len(rows) - 1):
        A, B = rows[r], rows[r + 1]
        for j in range(n - 1):
            if j < (n - 1) // 2:
                fo += [(A[j], B[j], B[j + 1]), (A[j], B[j + 1], A[j + 1])]
            else:
                fo += [(A[j], B[j], A[j + 1]), (A[j + 1], B[j], B[j + 1])]
    last = rows[-1]
    for j in range(n - 1):
        fo.append((last[j], apex, last[j + 1]))
    return vo, fo, on_edge, rows


def _insert_on_outline(poly, pt, tol=0.02):
    """Split the outline edge that passes through pt (a mount landmark) so pt IS an outline vertex."""
    n = len(poly)
    best, bi = 9.0, None
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        dx, dy = xb - xa, yb - ya
        L = dx * dx + dy * dy or 1e-9
        t = max(0.0, min(1.0, ((pt[0] - xa) * dx + (pt[1] - ya) * dy) / L))
        d = math.hypot(pt[0] - xa - t * dx, pt[1] - ya - t * dy)
        if d < best:
            best, bi = d, (i, t)
    i, t = bi
    if best > tol or t < 1e-4 or t > 1 - 1e-4:
        return poly
    return poly[:i + 1] + [tuple(pt)] + poly[i + 1:]


def _shell_at(sk, z):
    """The shell's ring (rx, ry, cy) at height z, interpolated like doll_wear.surf."""
    rings = sorted([tuple(r[:4]) for r in sk['rings']], key=lambda r: r[0])
    zs = [r[0] for r in rings]
    if z <= zs[0]:
        return rings[0][1:]
    if z >= zs[-1]:
        ap = sk['apex']
        k = min(1.0, (z - zs[-1]) / max(ap[2] - zs[-1], 1e-4))
        return rings[-1][1] * (1 - k) + 1e-4, rings[-1][2] * (1 - k) + 1e-4, rings[-1][3] + (ap[1] - rings[-1][3]) * k
    i = next(j for j in range(len(rings) - 1) if zs[j + 1] >= z)
    a, b = rings[i], rings[i + 1]
    u = (z - a[0]) / max(b[0] - a[0], 1e-6)
    return tuple(a[k] + (b[k] - a[k]) * u for k in (1, 2, 3))


def _wrap_sides(bm, uvl, out, vo, rows, sk, yc, aspect, fit):
    """THE MASK WRAPS THE FACE (Mark, 30 Nov: "the face itself should cover the whole thing"). From each side edge of the
    board's face, rows of sheet run on round the shell, along its own surface, to a seam behind the cheekbone (100 deg from
    the front by default); below the cheek the seam slopes in to the chin, so under the jaw the mask meets the shell at
    the jaw line. The extension carries the paper colour (its UVs are its row's edge UV) and comes down onto the
    shell, so in profile you see the mask's curved side, never a flat edge. Same geometry for every expression."""
    seam = float(fit.get('seam_deg', 100.0))
    K = int(fit.get('wrap_steps', 4))
    seam_off = float(fit.get('seam_off', 0.004))
    n = len(rows[0])
    ytop = vo[rows[0][0]].y * 2.0 / aspect
    chains = []
    uv_of = {}
    for lp_face in bm.faces:
        for lp in lp_face.loops:
            uv_of[lp.vert] = tuple(lp[uvl].uv)
    for row in rows:
        yn = vo[row[0]].y * 2.0 / aspect
        t_row = (yn - ytop) / max(yc - ytop, 1e-6)
        w = 1.0 if t_row < 0.55 else max(0.15, 1.0 - 0.85 * smooth((t_row - 0.55) / 0.45))
        pair = []
        for col in (0, n - 1):
            v = out[row[col]]
            z = v.co.z
            rx, ry, cy = _shell_at(sk, z)
            th0 = math.atan2(v.co.x / rx, (cy - v.co.y) / ry)
            sgn = 1.0 if th0 >= 0 else -1.0
            a0 = abs(math.degrees(th0))
            a1 = a0 + max(0.0, seam - a0) * w
            nrm = Vector((math.sin(th0) / rx, -math.cos(th0) / ry, 0.0)).normalized()
            ps = Vector((rx * math.sin(th0), cy - ry * math.cos(th0), z))
            off0 = max(0.003, (v.co - ps).dot(nrm))
            chain = [v]
            for k in range(1, K + 1):
                t = k / K
                a = math.radians(sgn * (a0 + (a1 - a0) * t))
                rx2, ry2, cy2 = rx, ry, cy
                n2 = Vector((math.sin(a) / rx2, -math.cos(a) / ry2, 0.0)).normalized()
                pt = Vector((rx2 * math.sin(a), cy2 - ry2 * math.cos(a), z)) + n2 * (off0 * (1 - t) + seam_off * t)
                nv = bm.verts.new(pt)
                uv_of[nv] = uv_of[v]
                chain.append(nv)
            pair.append(chain)
        chains.append(pair)
    for r in range(len(rows) - 1):
        for side in (0, 1):
            A, B = chains[r][side], chains[r + 1][side]
            for k in range(K):
                for tri in ((A[k], A[k + 1], B[k + 1]), (A[k], B[k + 1], B[k])):
                    try:
                        f = bm.faces.new(tri)
                    except ValueError:
                        continue
                    for lp in f.loops:
                        lp[uvl].uv = uv_of[lp.vert]


def plate_bmesh(face_id, head, fit=None, extra_relief=None):
    """The plate laid on `head` (measure_head), as a bmesh in rest space with UVs. Returns (bmesh, info).

    MOUNT (not a bounding box): the face's own mount (face_mount.mount_of: brow centre, two temples, chin, in its mesh
    space) is mapped onto the head's socket (head['socket']): the brow centre, the temple span and the chin of the head.
        world = socket_origin + (mesh - mesh_brow) * scale     (x: one scale from the temples; z: one from brow to chin)
    The vertical scale may stretch the board's proportions by `stretch_max` (default 14%); past that the chin is left
    where the stretch puts it and the report says so."""
    e = faces()[face_id]
    fit = dict(e.get('fit') or {}, **(fit or {}))
    rel = dict(RELIEF, **(e.get('relief') or {}), **(extra_relief or {}))
    aspect = e['aspect']
    mount = face_mount.mount_of(e)
    xb, yb = mount['brow']
    xtl, xtr = mount['temple_l'][0], mount['temple_r'][0]
    yc = mount['chin'][1]
    # ---- the head's socket: its brow centre, temple span and chin (the rig's own eye line is 1.61 m, docs/AI-PARTS.md)
    sock = head.get('socket')
    if sock:                                               # a doll head AUTHORS its socket: brow centre, temple span, chin
        brow_z = sock['brow_z'] + float(fit.get('dz', 0.0))
        chin_z = sock['chin_z'] - float(fit.get('chin_below_bottom', 0.0))
        T = float(fit.get('temple_span', sock['temple_span']))
        cx = sock['cx'] + float(fit.get('dx', 0.0))
        head['head_top'] = sock['top']
    else:
        brow_z = head['head_bottom'] + float(fit.get('brow_above_bottom', 0.118)) + float(fit.get('dz', 0.0))
        chin_z = head['head_bottom'] - float(fit.get('chin_below_bottom', 0.002))
        T = float(fit.get('temple_span', min(max(0.63 * head['width'], 0.105), 0.135)))
        cx = head['cx'] + float(fit.get('dx', 0.0))
    sx = T / (xtr - xtl)                                   # metres per plate x unit
    nat = 2.0 * sx * aspect                                # metres per plate y unit if the board's proportions were kept
    sz = (brow_z - chin_z) / (yc - yb)
    smax = float(fit.get('stretch_max', 0.14))
    stretch = sz / nat
    if abs(stretch - 1.0) > smax:
        sz = nat * (1.0 + math.copysign(smax, stretch - 1.0))
    top_room = (head['head_top'] - 0.02 - brow_z) / max(yb, 1e-3)
    sz = min(sz, top_room)
    W = 2.0 * sx
    H = sz
    lift = float(fit.get('lift', 0.006))
    tuck = float(fit.get('tuck', 0.004)) if head.get('hair_front') else 0.0

    def wx(xn):
        return cx + (xn - xb) * sx

    def wz(yn):
        return brow_z - (yn - yb) * sz

    poly = [tuple(p) for p in e['outline']]
    for k_ in ('temple_l', 'temple_r', 'chin'):
        poly = _insert_on_outline(poly, mount[k_])
    holes = [[tuple(p) for p in h] for h in e['holes']]
    # ---- triangulate: outline (split long edges) + holes + the interior rows
    verts, edges, faces_in, info_h = [], [], [], []

    def ring(pl, maxlen=0.30):
        idx = []
        n = len(pl)
        for i in range(n):
            (xa, ya), (xb, yb) = pl[i], pl[(i + 1) % n]
            d = math.hypot((xb - xa), (yb - ya) / max(aspect, 0.1) * 0 + (yb - ya) * aspect)
            k = max(1, int(math.ceil(d / maxlen)))
            for j in range(k):
                t = j / k
                verts.append((xa + (xb - xa) * t, ya + (yb - ya) * t))
                idx.append(len(verts) - 1)
        for i in range(len(idx)):
            edges.append((idx[i], idx[(i + 1) % len(idx)]))
        return idx
    grid_rows = None
    if e['kind'] == 'full' and not holes:
        vo, fo, on_edge, grid_rows = structured_grid(e, mount, aspect, poly)
    else:
        f_out = ring(poly)
        f_holes = [ring(h, 0.25) for h in holes]
        interior = interior_points(e, aspect, mount)
        for x, y, _n in interior:
            verts.append((x, y))
        vin = [Vector((x * 0.5, y * aspect * 0.5)) for x, y in verts]       # x: -.5..5, y scaled so the metric is square
        res = delaunay_2d_cdt([Vector((v.x, v.y)) for v in vin], edges, [f_out] + f_holes, 1, 1e-5)
        vo, _eo, fo = res[0], res[1], res[2]
        edge_idx = set(f_out) | {i for r_ in f_holes for i in r_}
        on_edge = [any(k in edge_idx for k in res[3][i]) for i in range(len(vo))]      # the plate's cut edge (and its cut-outs)
    # ---- lay it on the head
    bm = bmesh.new()
    uvl = bm.loops.layers.uv.new('UVMap')
    s = e.get('tex_square', 1.0)
    wrap = bool(head.get('socket')) and grid_rows is not None and bool(fit.get('wrap', True))
    side_ids = {r[0] for r in grid_rows} | {r[-1] for r in grid_rows} if wrap else set()
    out = []
    for vi_, v in enumerate(vo):
        xn = v.x * 2.0
        yn = v.y * 2.0 / aspect
        X = wx(xn)
        Zp = wz(yn)
        if head.get('socket'):                          # a doll shell: its own smooth surface, not its facet chords (no saw-tooth edge)
            rx_, ry_, cy_ = _shell_at(head['socket'], Zp)
            fy = cy_ - ry_ * math.sqrt(max(0.0, 1.0 - min(0.97, abs(X) / rx_) ** 2))
        else:
            fy = front_y(head['bvh'], X, min(Zp, head['top'] - 0.004))
        if fy is None:
            fy = 0.0
        Y = fy - lift - height(e, rel, xn, yn) * W
        top_row = set(grid_rows[0]) if grid_rows else set()
        if on_edge[vi_] and not (vi_ in side_ids and vi_ not in top_row):     # a wrapped side edge is no edge: it runs on round the head
            Y -= float(fit.get('rim', 0.016)) * W                  # a turned-up paper rim: the edge catches light and casts a line
            if tuck and yn <= yb + 0.02:                           # under the hair: the edge and the temple tabs go behind the shell
                Y = fy + tuck
        out.append(bm.verts.new((X, Y, Zp)))
        out[-1].co.y = Y
    bm.verts.ensure_lookup_table()
    for tri in fo:
        cxn = sum(vo[i].x for i in tri) / 3 * 2.0
        cyn = sum(vo[i].y for i in tri) / 3 * 2.0 / aspect
        if any(_inside(h, cxn, cyn) for h in holes):          # the cut-outs (eye slits of a mask): no sheet there
            continue
        try:
            f = bm.faces.new([out[i] for i in tri])
        except ValueError:
            continue
        for lp in f.loops:
            xn = lp.vert.co.x
            i = out.index(lp.vert) if False else None
        # UV by the vertex's plate coordinates (the board projected straight from the front)
        for lp, vi in zip(f.loops, tri):
            xn, yn = vo[vi].x * 2.0, vo[vi].y * 2.0 / aspect
            lp[uvl].uv = (0.5 + xn * 0.5 / s, 1.0 - (0.5 + (yn - 0.5) * aspect / s))
    if wrap:
        _wrap_sides(bm, uvl, out, vo, grid_rows, head['socket'], yc, aspect, fit)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    front = [f for f in bm.faces if abs(f.normal.x) < 0.6]
    if front and sum(f.normal.y for f in front) > 0:             # the whole sheet faces out: the front looks toward -Y
        for f in bm.faces:
            f.normal_flip()
    lmk = {k: [round(wx(v[0]), 5), round(wz(v[1]), 5)] for k, v in mount.items()}
    info = dict(face=face_id, skin_width=head['width'], width=W, height=H, cx=cx, chin=wz(yc), eye_z=wz(landmarks(e).get('eye', yb + 0.07)),
                brow_z=brow_z, sx=sx, sz=sz, xb=xb, yb=yb, stretch=round(sz / nat, 3), temple_span=T,
                landmarks=lmk, tucked=bool(tuck), tris=len(bm.faces), verts=len(bm.verts))
    return bm, info


# =========================================================================== material + part
def paint_material(m, face_id, color_img=None):
    """washi + the board as paint: base colour x (board / paper mean) keeps the washi's fibre and facet tone, the board's
    own drawing (lids, lips, soft folds) shows on top; ink.png (its dark lines) is printed; glow.png lights the eyes."""
    e = faces()[face_id]
    d = os.path.join(REPO, 'assets', 'models', 'faces', face_id)
    nt = m.node_tree
    N, L = nt.nodes, nt.links
    p = next(n for n in N if n.type == 'BSDF_PRINCIPLED')
    uv = N.new('ShaderNodeUVMap')
    uv.uv_map = 'UVMap'
    t = N.new('ShaderNodeTexImage')
    t.image = color_img or bpy.data.images.load(os.path.join(d, 'color.png'), check_existing=True)
    t.interpolation = 'Linear'
    L.new(uv.outputs['UV'], t.inputs['Vector'])
    div = N.new('ShaderNodeVectorMath')
    div.operation = 'DIVIDE'
    L.new(t.outputs['Color'], div.inputs[0])
    div.inputs[1].default_value = tuple(max(c, 0.05) for c in e['paper'])
    mix = N.new('ShaderNodeMix')
    mix.data_type = 'RGBA'
    mix.blend_type = 'MULTIPLY'
    mix.inputs[0].default_value = 1.0
    bc = p.inputs['Base Color']
    if bc.links:
        L.new(bc.links[0].from_socket, mix.inputs[6])
    else:
        mix.inputs[6].default_value = bc.default_value
    L.new(div.outputs[0], mix.inputs[7])
    L.new(mix.outputs[2], bc)
    m['pc_paint'] = 1
    return m


def build_part(ctx, P, rnd):
    """A face plate on the head (slot faceplate): the board's face, folded, fitted to this head."""
    import paper_materials as pm
    face_id = P['face']
    head = measure_head(ctx)
    if head is None:
        raise ValueError('face %r: this recipe has no head part (slot face) to fit it to' % face_id)
    if head.get('socket') and P.get('covered') is not None:
        head['hair_front'] = bool(P['covered'])          # headwear covers the plate's top edge: tuck it
    expr = P.get('expr')
    imgs = paint_expression(face_id, expr) if expr and expr != 'calm' else None
    bm, info = plate_bmesh(face_id, head, P.get('fit'), extra_relief=imgs[2] if imgs else None)
    if not getattr(ctx, '_face_prepared', False):
        ctx._face_prepared = True
        blank_head_paint(ctx)
    if head.get('socket') and not getattr(ctx, '_shell_tinted', False):
        ctx._shell_tinted = True
        tint_shell(ctx)                                  # the shell is a slightly darker inner paper: the mask reads against it
    if not head.get('socket') and not getattr(ctx, '_face_recessed', False):
        ctx._face_recessed = True
        recess_head(ctx, faces()[face_id], info)       # a generated head is recessed and darkened behind the plate; a doll head's socket already is
    e = faces()[face_id]
    key = 'PC_face_%s%s%s' % (face_id, ('_' + expr) if expr else '', ctx.suffix)
    base = ctx.mat(P.get('sheet', 'washi_natural'), glow=ctx.lit(0.3))
    m = bpy.data.materials.get(key)
    if m is None:
        m = base.copy()
        m.name = key
        paint_material(m, face_id, imgs[0] if imgs else None)
        d = os.path.join(REPO, 'assets', 'models', 'faces', face_id)
        ink = os.path.join(d, 'ink.png')
        glow = os.path.join(d, 'glow.png')
        ink_img = imgs[1] if imgs else (bpy.data.images.load(ink, check_existing=True) if os.path.exists(ink) else None)
        pm.add_paint(m, ink=(ink_img, tuple(P.get('ink_rgb', (0.02, 0.016, 0.014)))) if ink_img else None,
                     glow=(bpy.data.images.load(glow, check_existing=True), ctx.glow[0], float(P.get('glow_strength', e.get('glow_strength', 6.0)))) if os.path.exists(glow) else None)
    ob = ctx.add('faceplate_' + face_id + ('_' + expr if expr else ''), bm, [m], thickness=0.0, rim_mat=False)   # one sheet: a solidify spiked at the sharp folds
    ob['pc_face'] = face_id
    ob['pc_expr'] = expr or 'calm'
    ob['pc_open'] = 1
    ob['pc_face_info'] = json.dumps({k: (round(v, 4) if isinstance(v, float) else v) for k, v in info.items()})
    return ob


def blank_head_paint(ctx):
    """A face is ASSIGNED: the head under the plate loses its own painted eyes and brows (their ink and glow masks are
    swapped for black), or they would peek out round a plate narrower than that head's face."""
    from part_registry import PARTS
    black = bpy.data.images.get('PC_face_black') or bpy.data.images.new('PC_face_black', 4, 4)
    black.pixels = [0.0, 0.0, 0.0, 1.0] * 16
    for o in ctx.objects:
        if PARTS.get(o.get('pc_recipe', ''), {}).get('slot') != 'face':
            continue
        for m in o.data.materials:
            if m and m.use_nodes and m.get('pc_paint'):
                for n in m.node_tree.nodes:
                    if n.type == 'TEX_IMAGE' and n.image and n.image.name.lower().startswith(('ink', 'glow')):
                        n.image = black


def recess_head(ctx, e, info, depth=0.007, shade=0.86):
    """Behind the plate the head's own skin steps back `depth` (inside the plate's outline, a little beyond) and takes a
    slightly darker inner paper tone, so the plate's rim reads against a shell that is a separate layer (rig review 29 Nov:
    jaw edge lost, monk shell one pale surface)."""
    from part_registry import PARTS
    poly = [tuple(p) for p in e['outline']]
    sx, sz, cx, xb, yb, brow_z = info['sx'], info['sz'], info['cx'], info['xb'], info['yb'], info['brow_z']
    pad = 0.012
    for o in ctx.objects:
        if PARTS.get(o.get('pc_recipe', ''), {}).get('slot') != 'face':
            continue
        me = o.data
        skin = {i for i, m in enumerate(me.materials) if m and any(k in m.name.lower() for k in SKIN_WORDS)
                and 'sumi' not in m.name.lower()}
        tinted = {}
        for i in skin:                                         # a darker copy of each skin sheet, for this head only
            m = me.materials[i].copy()
            m.name = me.materials[i].name + '_inner'
            p = next((n for n in m.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if p is not None and not p.inputs['Base Color'].links:
                c = p.inputs['Base Color'].default_value
                p.inputs['Base Color'].default_value = (c[0] * shade, c[1] * shade * 0.97, c[2] * shade * 0.93, 1.0)
            elif p is not None:
                mix = m.node_tree.nodes.new('ShaderNodeMix')
                mix.data_type = 'RGBA'
                mix.blend_type = 'MULTIPLY'
                mix.inputs[0].default_value = 1.0
                mix.inputs[7].default_value = (shade, shade * 0.97, shade * 0.93, 1.0)
                src = p.inputs['Base Color'].links[0].from_socket
                m.node_tree.links.new(src, mix.inputs[6])
                m.node_tree.links.new(mix.outputs[2], p.inputs['Base Color'])
            tinted[i] = m
            me.materials[i] = m
        for v in me.vertices:
            xn = (v.co.x - cx) / sx + xb
            yn = yb + (brow_z - v.co.z) / sz
            if _inside(poly, xn, yn) and v.co.y < 0.0:
                v.co.y += depth


# =========================================================================== expression masks
EXPR_FILE = os.path.join(REPO, 'library', 'face-expressions.json')


def expressions():
    d = json.load(open(EXPR_FILE))
    return {k: v for k, v in d.items() if not k.startswith('_')}


def _disc_mask(shape, cx, cy, rx, ry):
    import numpy as np
    h, w = shape
    y0, y1 = max(0, int(cy - ry) - 2), min(h, int(cy + ry) + 3)
    x0, x1 = max(0, int(cx - rx) - 2), min(w, int(cx + rx) + 3)
    yy, xx = np.mgrid[y0:y1, x0:x1]
    m = np.zeros(shape, bool)
    m[y0:y1, x0:x1] = ((xx - cx) / max(rx, 0.5)) ** 2 + ((yy - cy) / max(ry, 0.5)) ** 2 <= 1.0
    return m


def _curve_mask(shape, pts, width_px):
    import numpy as np
    m = np.zeros(shape, bool)
    for (x, y) in pts:
        m |= _disc_mask(shape, x, y, width_px, width_px)
    return m


def paint_expression(face_id, expr):
    """The expression's drawing on the face: returns (color, ink) as bpy images, drawn from the board's own color.png and
    ink.png at build time (nothing is stored). Eyes are covered with the paper beside them and redrawn, brows and the mouth
    are strokes, an open mouth a dark opening. All in plate units, so one definition fits every face."""
    import numpy as np
    e = faces()[face_id]
    spec = expressions()[expr]
    d = os.path.join(REPO, 'assets', 'models', 'faces', face_id)
    ci = bpy.data.images.load(os.path.join(d, 'color.png'), check_existing=True)
    ii = bpy.data.images.load(os.path.join(d, 'ink.png'), check_existing=True)
    w, h = ci.size
    col = np.array(ci.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1].copy()       # top-down rows
    ink = np.array(ii.pixels[:], dtype=np.float32).reshape(h, w, 4)[::-1, :, 0].copy()
    s = e.get('tex_square', 1.0)
    lm = landmarks(e)
    ey, my = lm.get('eye', 0.4), lm.get('mouth', 0.75)
    asp = e['aspect']
    ux, uy = w * 0.5 / s, h * asp / s                      # pixels per plate unit, x and y

    def P(xn, yn):
        return w * (0.5 + xn * 0.5 / s), h * (0.5 + (yn - 0.5) * asp / s)

    paper = np.array([*e['paper'], 1.0], dtype=np.float32)
    dark = np.array([0.05, 0.04, 0.035, 1.0], dtype=np.float32)

    def paint(mask, rgba, inkv):
        col[mask] = rgba
        ink[mask] = inkv
    wr = max(2.0, 0.006 * ux)
    ey_ = spec.get('eyes')
    if ey_ is not None:
        op = float(ey_.get('open', 1.0))
        for sgn in (-1, 1):
            cx, cy = P(sgn * 0.40, ey)
            rx, ry = 0.20 * ux, 0.040 * uy
            patch = _disc_mask(col.shape[:2], cx, cy - 0.01 * uy, rx * 1.15, ry * 1.9)
            sample = col[int(cy + 0.09 * uy), int(cx)]                                    # the paper just under the eye
            if op < 1.0:
                paint(patch, sample, 0.0)
                lid_y = cy - ry * 0.95 + op * ry * 1.9
                pts = [(cx + t * rx * 1.05, lid_y + (1 - t * t) * (0.012 * uy) * (1 if op > 0 else -1) + (t * t) * 0.004 * uy) for t in np.linspace(-1, 1, 40)]
                paint(_curve_mask(col.shape[:2], pts, wr * 1.1), dark, 1.0)
                if ey_.get('wrinkle'):
                    for k in (-1, 1):
                        pts2 = [(cx + sgn * (rx * 1.0 + t * 0.07 * ux), cy + k * (0.03 + t * 0.035) * uy) for t in np.linspace(0, 1, 14)]
                        paint(_curve_mask(col.shape[:2], pts2, wr * 0.7), dark, 0.8)
            else:                                                                           # wide: white, iris, outline
                paint(patch, sample, 0.0)
                big = _disc_mask(col.shape[:2], cx, cy, rx * 0.95, ry * op * 1.35)
                paint(big, np.array([0.93, 0.92, 0.88, 1.0], np.float32), 0.0)
                paint(_disc_mask(col.shape[:2], cx, cy, rx * 0.42, ry * op * 1.25), dark, 1.0)
                ring = big & ~_disc_mask(col.shape[:2], cx, cy, rx * 0.88, ry * op * 1.25)
                paint(ring, dark, 1.0)
    br = spec.get('brows')
    if br is not None:
        tilt, raise_, bw = float(br.get('tilt', 0.0)), float(br.get('raise', 0.0)), float(br.get('width', 0.012))
        for sgn in (-1, 1):
            yo = ey - 0.075 - raise_
            pts = []
            for t in np.linspace(0, 1, 36):
                x = sgn * (0.64 - 0.52 * t)
                y = yo + tilt * t - 0.010 * math.sin(math.pi * t)
                pts.append(P(x, y))
            paint(_curve_mask(col.shape[:2], pts, max(2.0, bw * uy)), dark, 1.0)
    mo = spec.get('mouth')
    if mo is not None:
        wd, cv, op = float(mo.get('width', 0.2)), float(mo.get('curve', 0.0)), float(mo.get('open', 0.0))
        cx, cy = P(0.0, my)
        if op > 0:
            paint(_disc_mask(col.shape[:2], cx, cy + 0.01 * uy, wd * ux * 0.8, op * uy), dark, 1.0)
        else:
            # cover the board's lips line with the line we want
            pts = []
            for t in np.linspace(-1, 1, 40):
                pts.append(P(t * wd, my + cv * (t * t - 0.3)))
            paint(_curve_mask(col.shape[:2], pts, max(2.0, 0.007 * uy)), dark, 1.0)
    key = f'PC_face_{face_id}_{expr}'
    out = []
    for nm, arr in ((key + '_color', np.dstack([col[..., :3], np.ones((h, w), np.float32)])), (key + '_ink', np.dstack([ink, ink, ink, np.ones((h, w), np.float32)]))):
        im = bpy.data.images.get(nm) or bpy.data.images.new(nm, w, h)
        im.pixels = arr[::-1].reshape(-1).tolist()
        im.pack()
        out.append(im)
    return out[0], out[1], spec.get('relief') or {}


def faceplates(ch):
    """The expression faces of a built character: {expression: object}. Plates: one object each. A wrap mask (face_mask.py):
    ONE object whose shape keys are the expressions, so every key maps to it."""
    out = {}
    for o in ch['objects']:
        if o.get('pc_face_keys'):
            for k in json.loads(o['pc_face_keys']):
                out[k] = o
        elif o.get('pc_face'):
            out[o.get('pc_expr', 'calm')] = o
    return out


def _mask_object(ch):
    return next((o for o in ch['objects'] if o.get('pc_face_keys')), None)


def set_face(ch, name, frame=None):
    """ONE face on: the plate named `name` is shown and the rest hidden, or, on a wrap mask, the shape key `name` is 1.0 and
    the rest 0. With `frame` the swap is KEYED as a STEP (constant interpolation: never a crossfade), so a bake replays it
    on any frame in any order."""
    plates = faceplates(ch)
    if name not in plates:
        raise KeyError('face %r: this character has masks %s' % (name, sorted(plates)))
    mo = _mask_object(ch)
    if mo is not None:
        for kb in mo.data.shape_keys.key_blocks[1:]:
            kb.value = 1.0 if kb.name == name else 0.0
            if frame is not None:
                kb.keyframe_insert('value', frame=frame)
        if frame is not None:
            ad = mo.data.shape_keys.animation_data
            for fc in ad.action.fcurves:
                for kp in fc.keyframe_points:
                    kp.interpolation = 'CONSTANT'
        return name
    for k, o in plates.items():
        hide = k != name
        o.hide_render = hide
        o.hide_viewport = hide
        if frame is not None:
            for prop in ('hide_render', 'hide_viewport'):
                o.keyframe_insert(prop, frame=frame)
                fc = o.animation_data.action.fcurves.find(prop)
                if fc:
                    for kp in fc.keyframe_points:
                        kp.interpolation = 'CONSTANT'
    return name


def visible_masks(ch, frame):
    """The faces showing on `frame` (evaluated, so it proves the keys): exactly one. A mask: the keys at 1.0 (the rest key,
    'calm', is the basis: shown when no other key is on)."""
    bpy.context.scene.frame_set(frame)
    mo = _mask_object(ch)
    if mo is not None:
        kbs = mo.data.shape_keys.key_blocks
        on = [kb.name for kb in kbs[1:] if kb.value > 0.5]
        return on if on else [kbs[0].name]
    dg = bpy.context.evaluated_depsgraph_get()
    return [k for k, o in faceplates(ch).items() if not o.evaluated_get(dg).hide_render]


def tint_shell(ctx, shade=0.88):
    """A darker copy of the doll shell's skin sheet (and its ears), so the wrapped mask separates from the shell at its seam."""
    from part_registry import PARTS
    for o in ctx.objects:
        if PARTS.get(o.get('pc_recipe', ''), {}).get('slot') != 'head':
            continue
        me = o.data
        for i, m in enumerate(list(me.materials)):
            if not m or 'seam' in m.name.lower() or not any(k in m.name.lower() for k in SKIN_WORDS):
                continue
            c = m.copy()
            c.name = m.name + '_shell'
            p = next((n for n in c.node_tree.nodes if n.type == 'BSDF_PRINCIPLED'), None)
            if p is not None and not p.inputs['Base Color'].links:
                b = p.inputs['Base Color'].default_value
                p.inputs['Base Color'].default_value = (b[0] * shade, b[1] * shade * 0.97, b[2] * shade * 0.93, 1.0)
            elif p is not None:
                mix = c.node_tree.nodes.new('ShaderNodeMix')
                mix.data_type = 'RGBA'
                mix.blend_type = 'MULTIPLY'
                mix.inputs[0].default_value = 1.0
                mix.inputs[7].default_value = (shade, shade * 0.97, shade * 0.93, 1.0)
                src = p.inputs['Base Color'].links[0].from_socket
                c.node_tree.links.new(src, mix.inputs[6])
                c.node_tree.links.new(mix.outputs[2], p.inputs['Base Color'])
            me.materials[i] = c
