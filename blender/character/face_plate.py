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
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
FACES_FILE = os.path.join(REPO, 'library', 'faces.json')
_DATA = {}

# relief in plate widths (W = the plate's width in metres). Every face may override any of these in faces.json
# ("relief": {...}); the numbers are the depth of the fold, in W, in front of the plate's flat.
RELIEF = dict(nose=0.105, nose_wing=0.045, brow=0.045, socket=0.032, cheek=0.035, mouth=0.014, chin=0.024,
              wrap=0.085, snout=0.17, board=0.010)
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
    heads = [o for o in ctx.objects if PARTS.get(o.get('pc_recipe', ''), {}).get('slot') == 'face']
    if not heads:
        return None
    bm = bmesh.new()
    zmin = 9.0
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
    out = dict(chin=lo, top=hi, x0=x0, x1=x1, cx=(x0 + x1) / 2, width=x1 - x0, bvh=bvh, head_top=max(allz),
               head_bottom=min(allz), faces=len(bm.faces))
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


def interior_points(e, aspect):
    """Rows of points where the folds are: brow, eye, nose bridge and tip, cheek, mouth, chin. Only inside the
    outline, away from its edge and from the holes, so no sliver triangles."""
    poly = e['outline']
    kind = e['kind']
    lm = landmarks(e)
    rows = {}
    if kind in ('full', 'fox'):
        ey, my, ny = lm['eye'], lm['mouth'], lm['nose']
        rows = {'brow': ey - 0.07, 'eye': ey, 'bridge': ey + 0.07, 'nose': ny, 'cheek': (ny + my) / 2,
                'mouth': my, 'chin': min(0.97, my + (1 - my) * 0.55)}
        cols = {'brow': (0, .22, .5, .8), 'eye': (0, .45, .75), 'bridge': (0, .12, .5, .8), 'nose': (0, .13, .55),
                'cheek': (.3, .72), 'mouth': (0, .3), 'chin': (0, .45)}
    else:
        rows = {'a': .25, 'b': .5, 'c': .75}
        cols = {'a': (0, .5), 'b': (0, .5, .85), 'c': (0, .5)}
    pts = []
    polys = [poly] + list(e['holes'])
    for name, y in rows.items():
        xa, xb = _hw(poly, y)
        hw = (xb - xa) / 2
        mid = (xa + xb) / 2
        for f in cols[name]:
            for s in ((1,) if f == 0 else (1, -1)):
                x = mid + s * f * hw
                if _inside(poly, x, y) and not any(_inside(h, x, y) for h in e['holes']) and \
                        _edge_dist(polys, x, y, 1.0 / max(aspect, 0.1) * 0 + 0.5) > 0.075:
                    pts.append((x, y, name))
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
        ridge = (1.0 - smooth(ax / (0.16 if yn < ny else 0.26))) * bridge * (1.0 - 0.7 * smooth((yn - ny) / 0.08))
        h += rel['nose'] * ridge
        h += rel['nose_wing'] * gauss(ax - 0.17, 0.10) * gauss(yn - ny, 0.05)
        h += rel['brow'] * gauss(yn - (ey - 0.065), 0.045) * smooth((ax - 0.04) / 0.2) * (1 - smooth((ax - 0.75) / 0.25))
        h -= rel['socket'] * gauss(ax - 0.42, 0.20) * gauss(yn - (ey + 0.02), 0.05)
        h += rel['cheek'] * gauss(ax - 0.5, 0.22) * gauss(yn - (ey + my) / 2 - 0.02, 0.12)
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


def plate_bmesh(face_id, head, fit=None):
    """The plate laid on `head` (measure_head), as a bmesh in rest space with UVs. Returns (bmesh, info)."""
    e = faces()[face_id]
    fit = dict(e.get('fit') or {}, **(fit or {}))
    rel = dict(RELIEF, **(e.get('relief') or {}))
    aspect = e['aspect']
    # ---- size and place. The EYE LINE is the rig's own (docs/AI-PARTS.md: eyes at 1.61 m, chin about 0.10 m under them;
    # every generated head is fitted to that), moved by fit.dz. The width is a share of the head's skin width, kept to a
    # human face (0.115-0.15 m: a third of the shoulders), then made smaller if the chin would hang more than 8 mm
    # below the head's own cut, or the crown would be passed. The plate may rise over the hairline: hair in front
    # of it simply covers it.
    lm = landmarks(e)
    eye = lm.get('eye', 0.40)
    eye_z = head['head_bottom'] + float(fit.get('eye_above_bottom', 0.10)) + float(fit.get('dz', 0.0))
    W = min(max(float(fit.get('width', 0.85)) * head['width'], float(fit.get('min', 0.115))), float(fit.get('max', 0.15)))
    if 'width_m' in fit:
        W = float(fit['width_m'])
    W = min(W, (eye_z - (head['head_bottom'] - 0.008)) / ((1.0 - eye) * aspect))
    W = min(W, (head['head_top'] - 0.02 - eye_z) / (eye * aspect))
    H = W * aspect
    cx = head['cx'] + float(fit.get('dx', 0.0))
    chin = eye_z - (1.0 - eye) * H
    lift = float(fit.get('lift', 0.006))

    poly = [tuple(p) for p in e['outline']]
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
    f_out = ring(poly)
    f_holes = [ring(h, 0.25) for h in holes]
    interior = interior_points(e, aspect)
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
    out = []
    for vi_, v in enumerate(vo):
        xn = v.x * 2.0
        yn = v.y * 2.0 / aspect
        X = cx + xn * W / 2.0
        Zp = chin + (1.0 - yn) * H
        fy = front_y(head['bvh'], X, min(Zp, head['top'] - 0.004))
        if fy is None:
            fy = 0.0
        Y = fy - lift - height(e, rel, xn, yn) * W
        if on_edge[vi_]:
            Y -= float(fit.get('rim', 0.016)) * W                  # a turned-up paper rim: the edge catches light and casts a line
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
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for f in bm.faces:
        if f.normal.y > 0:              # the plate faces the viewer (-Y)
            f.normal_flip()
    info = dict(face=face_id, outline_n=[list(p) for p in poly], aspect=aspect, W_=W, H_=H, chin_=chin, skin_width=head['width'], skin_top=head['top'], width=W, height=H, cx=cx, chin=chin, eye_z=eye_z,
                tris=len(bm.faces), verts=len(bm.verts))
    return bm, info


# =========================================================================== material + part
def paint_material(m, face_id, ctx_glow=None):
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
    t.image = bpy.data.images.load(os.path.join(d, 'color.png'), check_existing=True)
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
    bm, info = plate_bmesh(face_id, head, P.get('fit'))
    blank_head_paint(ctx)
    recess_head(ctx, faces()[face_id], info)
    e = faces()[face_id]
    key = 'PC_face_%s%s' % (face_id, ctx.suffix)
    base = ctx.mat(P.get('sheet', 'washi_natural'), glow=ctx.lit(0.3))
    m = bpy.data.materials.get(key)
    if m is None:
        m = base.copy()
        m.name = key
        paint_material(m, face_id)
        d = os.path.join(REPO, 'assets', 'models', 'faces', face_id)
        ink = os.path.join(d, 'ink.png')
        glow = os.path.join(d, 'glow.png')
        pm.add_paint(m, ink=(bpy.data.images.load(ink, check_existing=True), tuple(P.get('ink_rgb', (0.02, 0.016, 0.014)))) if os.path.exists(ink) else None,
                     glow=(bpy.data.images.load(glow, check_existing=True), ctx.glow[0], float(P.get('glow_strength', 6.0))) if os.path.exists(glow) else None)
    ob = ctx.add('faceplate_' + face_id, bm, [m], thickness=0.0, rim_mat=False)   # one sheet: a solidify spiked at the sharp folds
    ob['pc_face'] = face_id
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
    W, H, cx, chin, asp = info['width'], info['height'], info['cx'], info['chin'], e['aspect']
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
            xn = (v.co.x - cx) / (W / 2.0)
            yn = 1.0 - (v.co.z - chin) / H
            inside = _inside(poly, xn * (1 - pad / (W / 2)), yn * (1 - 0)) or _inside(poly, xn, yn)
            if inside and v.co.y < 0.0 and abs(xn) < 1.08 and -0.04 < yn < 1.04:
                v.co.y += depth
