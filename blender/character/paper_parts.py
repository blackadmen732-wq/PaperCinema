"""PAPER PARTS: the simple board parts as FOLDED PAPER, procedural, zero credits (Mark, 29 Nov: "create the feet and
leg and multiple different accessories"; his boards show crisp folded paper: flat facets, sharp creases, layered
sheets).  ONE base per kind of thing, varied by DATA: library/paper-parts.json.

    base      what it makes                                     varied by
    sandal    sole + thong/straps + optional tabi sock         sole kind (flat|teeth|straw), layers, teeth, thong, laces
    boot      tabi boot: sock, shaft, crossing straps, knots   shaft height, straps, bows
    wrap      a tube with spiral bands, ragged ends, lacing    leg wrap, shin guard, bracer, forearm wrap
    guard     a plate (+ lapped plates) over a joint           knee guard, layered bracer plates
    ...       (band, skirt, hat, small: later in this file)

Each entry of library/paper-parts.json = {"base", "slot", "sockets", "bone", "params", "palette", "note"}; `register()`
turns it into an ordinary part of part_registry (a recipe names it like any other part: {"part": "sandal_waraji"}).
Geometry is built in the rig's REST world space around the part's socket, for the LEFT side and mirrored for the right
(so a pair part is one code path).  Paint is data: palette = {role: sheet | [sheet, [r,g,b]]}.

The look: low-poly shells, vertices nudged (`jitter`) so facets are irregular like real folds, quads split along a random
diagonal, flat shading, per-facet tone (pm.add_facet_attribute), thin sole/guard plates with a cut-paper edge.
"""
import json
import math
import os
import random

import bmesh
import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..', '..'))
PARTS_FILE = os.path.join(REPO, 'library', 'paper-parts.json')

BASES = {}


def base(name):
    def deco(fn):
        BASES[name] = fn
        return fn
    return deco


# =========================================================================== folding primitives
class Fold:
    """One mesh of one sheet colour, built for the LEFT side in local x (positive = outward) and mirrored for the right."""

    def __init__(self, ctx, jitter=0.0012, tri=0.7):
        self.ctx, self.rnd = ctx, ctx.rnd
        self.sg = ctx.side
        self.sx = ctx.socket.x + ctx.side * getattr(ctx, 'dx', 0.0)      # per-body fit: the leg is not always on the socket
        self.dy = getattr(ctx, 'dy', 0.0)
        self.bm = bmesh.new()
        self.jitter, self.tri = jitter, tri

    def P(self, lx, y, z):
        return (self.sx + self.sg * lx, y + self.dy, z)

    def v(self, p, jit=True):
        j = self.jitter if jit else 0.0
        r = self.rnd.uniform
        return self.bm.verts.new(self.P(p[0] + r(-j, j), p[1] + r(-j, j), p[2] + r(-j, j)))

    def f(self, vs):
        vs = list(vs) if self.sg > 0 else list(vs)[::-1]
        try:
            self.bm.faces.new(vs)
        except ValueError:
            pass

    def quad(self, a, b, c, d):
        """A quad as two triangles on a random diagonal (a crease you can point at), or kept flat-quad."""
        if self.rnd.random() < self.tri:
            if self.rnd.random() < 0.5:
                self.f((a, b, c)); self.f((a, c, d))
            else:
                self.f((a, b, d)); self.f((b, c, d))
        else:
            self.f((a, b, c, d))

    def rings(self, rings, close=True, cap0=False, cap1=False):
        """Bridge a list of rings (lists of local points) into a faceted tube; returns the vertex rings."""
        vs = [[self.v(p) for p in ring] for ring in rings]
        n = len(vs[0])
        for a, b in zip(vs, vs[1:]):
            for i in range(n if close else n - 1):
                j = (i + 1) % n
                self.quad(a[i], a[j], b[j], b[i])
        if cap0:
            self.fan(vs[0], flip=True)
        if cap1:
            self.fan(vs[-1])
        return vs

    def fan(self, ring, flip=False):
        c = self.v(tuple(sum(self.bm_local(v)[k] for v in ring) / len(ring) for k in range(3)), jit=False)
        n = len(ring)
        for i in range(n):
            a, b = ring[i], ring[(i + 1) % n]
            self.f((c, b, a) if flip else (c, a, b))

    def bm_local(self, v):
        return ((v.co.x - self.sx) * self.sg, v.co.y - self.dy, v.co.z)

    def orient_up(self):
        """Flip faces that point down: a strap lying over a foot must face up."""
        self.bm.normal_update()
        bad = [f for f in self.bm.faces if f.normal.z < 0]
        if bad:
            bmesh.ops.reverse_faces(self.bm, faces=bad)

    def orient_out(self, cx, cy):
        """Flip every face whose normal points toward the axis (cx, cy) (local x, y): a band must face OUT or it renders dark."""
        self.bm.normal_update()
        bad = []
        for f in self.bm.faces:
            c = f.calc_center_median()
            lx, ly = (c.x - self.sx) * self.sg, c.y - self.dy
            n = f.normal
            if ((lx - cx) * n.x * self.sg + (ly - cy) * n.y) < 0:
                bad.append(f)
        if bad:
            bmesh.ops.reverse_faces(self.bm, faces=bad)

    def point(self, lx, y, z):
        return self.v((lx, y, z), jit=False)

    def done(self, name, mats, thickness=0.0, closed=False, rim=True, to_camera=True):
        if closed and len(self.bm.faces):
            bmesh.ops.recalc_face_normals(self.bm, faces=self.bm.faces[:])
        if not len(self.bm.faces):
            self.bm.free()
            return None
        ob = self.ctx.add(f'{name}_{"L" if self.sg > 0 else "R"}', self.bm, mats, thickness=thickness,
                          rim_mat=rim, to_camera=to_camera)
        m = ob.modifiers.get('fold')
        if m is not None:
            m.use_even_offset = False              # even offset blows needle triangles (ribbon tips, knots) into spikes
        return ob


def sheet(ctx, P, role, default='washi_natural'):
    """The material for a role from the entry's palette: 'washi_natural' or ['washi_natural', [r, g, b]]."""
    spec = (P.get('palette') or {}).get(role, default)
    if isinstance(spec, (list, tuple)):
        return ctx.mat(spec[0], color=tuple(spec[1]) if len(spec) > 1 and spec[1] else None)
    return ctx.mat(spec)


def seam(ctx):
    return ctx.mat('seam_shadow')


def octagon(n, a, b, phase=0.0):
    return [(a * math.cos(2 * math.pi * i / n + phase), b * math.sin(2 * math.pi * i / n + phase)) for i in range(n)]


def section(c, a, b, phi, n=8, floor=None, phase=0.0, dx=0.0):
    """A ring of local points: centre c, in the plane spanned by local x and w = (0, cos phi, sin phi)
    (phi 0 = horizontal, 90 = vertical across the foot), half sizes a (x) and b (w). `floor` flattens the sole."""
    w = (0.0, math.cos(math.radians(phi)), math.sin(math.radians(phi)))
    out = []
    for (u, v) in octagon(n, a, b, phase):
        p = [c[0] + dx + u, c[1] + w[1] * v, c[2] + w[2] * v]
        if floor is not None and p[2] < floor:
            p[2] = floor
        out.append(tuple(p))
    return out


def lerp(a, b, t):
    return a + (b - a) * t


def path_frame(pts, i, hint=(0, 0, 1)):
    t = (Vector(pts[min(i + 1, len(pts) - 1)]) - Vector(pts[max(i - 1, 0)])).normalized()
    s = t.cross(Vector(hint))
    if s.length < 1e-4:
        s = t.cross(Vector((1, 0, 0)))
    s.normalize()
    return t, s, s.cross(t).normalized()


def pipe(F, pts, r, n=5, lump=0.0, cap=True, taper=0.0):
    """A faceted rope along a polyline (local points): `lump` swells every second ring (braid), `taper` thins the end."""
    rings = []
    m = len(pts)
    for i, p in enumerate(pts):
        t, s, u = path_frame(pts, i)
        rr = r * (1 + (lump if i % 2 else -lump * 0.5)) * (1 - taper * i / max(m - 1, 1))
        rings.append([tuple(Vector(p) + (s * math.cos(2 * math.pi * k / n + 0.4) + u * math.sin(2 * math.pi * k / n + 0.4)) * rr)
                      for k in range(n)])
    return F.rings(rings, cap0=cap, cap1=cap)


def ribbon(F, pts, width, hint=(0, 0, 1), flare=0.0, around=None):
    """A flat strip of paper along a polyline (local points), width across `hint`-perpendicular; `flare` widens the end."""
    left, right = [], []
    m = len(pts)
    for i, p in enumerate(pts):
        if around is not None:                         # a band on a limb: the width runs along the limb, normal = outward
            h = (p[0] - around[0], p[1] - around[1], 0.0)
        else:
            h = hint
        t, s, u = path_frame(pts, i, h)
        w = width * (1 + flare * i / max(m - 1, 1)) / 2
        left.append(F.v(tuple(Vector(p) + s * w)))
        right.append(F.v(tuple(Vector(p) - s * w)))
    for i in range(m - 1):
        F.quad(left[i], right[i], right[i + 1], left[i + 1])
    return left, right


def slab(F, outline, z0, z1, inset=0.004, flare=0.0, bevel=0.0):
    """A thick plate from a plan outline (local x, y): bottom at z0, top at z1 pulled in by `inset` (a lapped sheet edge)."""
    cx = sum(p[0] for p in outline) / len(outline)
    cy = sum(p[1] for p in outline) / len(outline)

    def shrink(p, k):
        d = Vector((p[0] - cx, p[1] - cy, 0))
        L = d.length or 1.0
        return (p[0] - d.x / L * k, p[1] - d.y / L * k)
    lo = [F.v((*shrink(p, -flare), z0)) for p in outline]
    if bevel:
        mid = [F.v((*shrink(p, 0.0), z1 - bevel)) for p in outline]
    hi = [F.v((*shrink(p, inset), z1)) for p in outline]
    n = len(outline)
    ring = [lo] + ([mid] if bevel else []) + [hi]
    for a, b in zip(ring, ring[1:]):
        for i in range(n):
            F.quad(a[i], a[(i + 1) % n], b[(i + 1) % n], b[i])
    F.fan(lo, flip=True)
    F.fan(hi)
    return lo, hi


def foot_outline(L, W, heel=0.075, toe_y=None, n_side=3, tip=0.55):
    """The plan of a sole in local x, y (toe at -y): heel arc, straight-ish sides, a rounded toe. Counter-clockwise."""
    toe_y = -L + heel if toe_y is None else toe_y
    hw = W / 2
    pts = [(-hw * 0.62, heel), (0, heel + 0.006), (hw * 0.62, heel)]
    for k in range(1, n_side + 1):
        t = k / (n_side + 1)
        pts.append((hw * lerp(0.95, 1.0, math.sin(t * math.pi)), lerp(heel, toe_y + L * 0.22, t)))
    pts += [(hw * 0.80, toe_y + 0.040), (hw * 0.45, toe_y + 0.008), (0, toe_y), (-hw * tip, toe_y + 0.008),
            (-hw * 0.78, toe_y + 0.040)]
    for k in range(n_side, 0, -1):
        t = k / (n_side + 1)
        pts.append((-hw * lerp(0.95, 1.0, math.sin(t * math.pi)), lerp(heel, toe_y + L * 0.22, t)))
    # reorder so the outline runs round once: right side down, toe, left side up
    return pts


def plan(L, W, heel=0.075, toe_y=None):
    """A clean 14-point plan outline, heel (+y) to toe (-y), going round once."""
    toe_y = -L + heel if toe_y is None else toe_y
    hw = W / 2
    ym = lerp(heel, toe_y, 0.35)
    yb = lerp(heel, toe_y, 0.72)
    return [(-hw * 0.55, heel), (hw * 0.55, heel), (hw * 0.92, lerp(heel, ym, 0.4)), (hw * 1.0, ym), (hw * 1.0, yb),
            (hw * 0.78, toe_y + 0.020), (hw * 0.30, toe_y), (-hw * 0.30, toe_y), (-hw * 0.78, toe_y + 0.020),
            (-hw * 0.92, yb), (-hw * 0.92, ym), (-hw * 0.82, lerp(heel, ym, 0.4))]


# =========================================================================== the tabi sock (shared by sandal and boot)
def tabi_sock(F, ctx, P, z0, size=1.0, collar=0.075, toe_split=True):
    """The foot in a split-toe sock: a closed octagonal foot loft (heel, instep, ball), an eight-sided ankle tube
    standing on it, and two toe wedges.  Local frame: heel +y, toes -y; z0 = the sole top; `collar` = tube height."""
    s = size
    st = P.get('sock_stations') or STATIONS
    rings = [section((0, y, z0 + h * s / 2), a * s, h * s / 2, 90, 8, phase=math.pi / 8) for y, a, h in st]
    F.rings(rings, cap0=True, cap1=True)
    # the ankle tube: stands on the heel/instep, collar opening at the top
    top = z0 + st[1][2] * s + collar
    tube = [section((0, 0.026, lerp(z0 + 0.050 * s, top, k / 3)), lerp(0.047, 0.044, k / 3) * s, lerp(0.045, 0.042, k / 3) * s,
                    0, 8, phase=math.pi / 8) for k in range(4)]
    F.rings(tube)
    yb, ab, hb = st[-1][0], st[-1][1], st[-1][2]
    if toe_split:
        for sign, xr, zr, yt, zt in ((-1, 0.020, 0.016, -0.186, 0.40), (1, 0.027, 0.017, -0.176, 0.40)):
            cx = sign * 0.026 * s
            f0 = section((cx, yb + 0.012, z0 + zr * s * 1.05), xr * s, zr * s * 1.05, 90, 6, phase=math.pi / 6)
            f1 = section((cx, yb - 0.026, z0 + zr * s), xr * 0.95 * s, zr * s * 0.92, 90, 6, phase=math.pi / 6)
            vs = F.rings([f0, f1])
            apex = F.v((cx + sign * 0.002, yt, z0 + zr * s * zt), jit=False)
            for i in range(6):
                F.f((vs[1][i], vs[1][(i + 1) % 6], apex))
    else:
        f1 = section((0, yb - 0.040, z0 + 0.015), 0.040 * s, 0.015 * s, 90, 8)
        F.rings([rings[-1], f1], cap1=True)
    return F


STATIONS = [[0.072, 0.040, 0.072], [0.030, 0.050, 0.092], [-0.020, 0.052, 0.072], [-0.060, 0.052, 0.050], [-0.094, 0.050, 0.036]]


def sock_top(y, size=1.0):
    """Height of the sock's instep above the sole at local y (heel +y), interpolated from the loft stations."""
    st = STATIONS
    for (y0, _a0, h0), (y1, _a1, h1) in zip(st, st[1:]):
        if y1 <= y <= y0:
            return lerp(h1, h0, (y - y1) / (y0 - y1)) * size
    return (st[0][2] if y > st[0][0] else st[-1][2]) * size


def strap_path(zs, size, sgn, lift_on, y0=-0.094, x0=-0.022, xs=0.056, y1=-0.010, over=0.008, const=0.0):
    """A thong / strap from the post between the toes, over the instep, down to the side of the sole."""
    pts = []
    for i in range(7):
        t = i / 6
        y = lerp(y0, y1, t)
        x = lerp(x0, sgn * xs * size, t ** 0.8)
        top = sock_top(y, size) * (1.0 - 0.30 * abs(x) / (0.05 * size)) if lift_on else 0.0
        z = zs + top + over * (1 - t) + 0.001 + const
        if t > 0.75 and lift_on:
            z = lerp(z, zs + 0.004, (t - 0.75) / 0.25)
        pts.append((x, y, z))
    return pts


# =========================================================================== SANDAL
def sole_slabs(F, P, z0, L, W):
    """Layered paper soles: `layers` slabs, each a little smaller, the cut edge showing; returns the top z."""
    layers = int(P.get('layers', 2))
    th = float(P.get('thick', 0.016))
    z = z0
    for k in range(layers):
        inset = 0.0 + k * 0.004
        slab(F, plan(L - inset * 2, W - inset * 2, heel=0.075 - inset * 0.3), z, z + th / layers, inset=0.003, bevel=0.0)
        z += th / layers
    return z


@base('sandal')
def sandal(ctx, P, rnd):
    """Tabi-zori, waraji or geta: a sole (flat, straw or with two teeth), a thong, laces, optionally a tabi sock."""
    S = ctx.socket
    sg = ctx.side
    L, W = float(P.get('length', 0.265)), float(P.get('width', 0.105))
    kind = P.get('sole', 'flat')
    out = None
    z0 = 0.0
    sole_mat = [sheet(ctx, P, 'sole'), seam(ctx)]
    if kind == 'teeth':                                # geta: a long board on two blocks
        t = float(P.get('tooth_h', 0.050))
        board = Fold(ctx, jitter=0.0008, tri=0.4)
        top = z0 + t + float(P.get('thick', 0.016))
        slab(board, plan(L, W * 1.0), z0 + t, top, inset=0.004, bevel=0.0)
        board.done('geta_board', sole_mat, closed=True, rim=False)
        for k, (ty, tl) in enumerate(P.get('teeth', [[0.040, 0.040], [-0.105, 0.040]])):
            tooth = Fold(ctx, jitter=0.0008, tri=0.3)
            tw = W * 0.86
            slab(tooth, [(-tw / 2, ty + tl / 2), (tw / 2, ty + tl / 2), (tw / 2, ty - tl / 2), (-tw / 2, ty - tl / 2)],
                 z0, z0 + t + 0.004, inset=0.002, flare=0.001)
            tooth.done(f'geta_tooth{k}', [sheet(ctx, P, 'teeth'), seam(ctx)], closed=True, rim=False)
        zs = top
    elif kind == 'straw':                              # waraji: a braided straw mat, thin and rough
        F = Fold(ctx, jitter=0.0016, tri=0.8)
        zs = z0 + float(P.get('thick', 0.012))
        lo, hi = slab(F, plan(L, W), z0, zs, inset=0.004)
        F.done('waraji_sole', sole_mat, closed=True, rim=False)
        F = Fold(ctx, jitter=0.0016, tri=0.8)
        # braid: a row of low ridges across the top (one flat sheet cannot read as straw)
        for k in range(int(P.get('ridges', 9))):
            y = lerp(0.062, -L + 0.095, k / max(int(P.get('ridges', 9)) - 1, 1))
            pipe(F, [(-W * 0.42, y, zs + 0.001), (-W * 0.15, y + 0.004, zs + 0.0035), (W * 0.15, y - 0.004, zs + 0.0035),
                     (W * 0.42, y, zs + 0.001)], 0.0045, n=4, lump=0.25)
        F.done('waraji_braid', sole_mat, closed=False, rim=False)
    else:                                              # zori: a thick folded pad, layered
        F = Fold(ctx, jitter=0.0010, tri=0.5)
        zs = sole_slabs(F, P, z0, L, W)
        F.done('zori_sole', sole_mat, closed=True, rim=False)
    # ---- the tabi sock
    if P.get('sock', False):
        F = Fold(ctx, jitter=0.0012)
        tabi_sock(F, ctx, P, zs, size=float(P.get('sock_size', 1.0)), collar=float(P.get('sock_collar', 0.075)),
                  toe_split=bool(P.get('toe_split', True)))
        out = F.done('tabi', [sheet(ctx, P, 'sock'), seam(ctx)], closed=True, rim=False)
    # ---- the thong: a rope from the post between the big toe and the next, out over the foot to both sides of the sole
    th = P.get('thong', 'rope')
    if th:
        lift_on = bool(P.get('sock', False))
        ss = float(P.get('sock_size', 1.0))
        F = Fold(ctx, jitter=0.0006, tri=0.3)
        rr = float(P.get('thong_r', 0.0075))
        if th == 'arch':                               # geta: a wide flat band arching over the instep
            for sgn in (1, -1):
                pts = strap_path(zs, ss, sgn, lift_on, over=0.016, const=float(P.get('thong_over', 0.012)))
                ribbon(F, pts, float(P.get('thong_w', 0.022)), hint=(0, 0, 1))
            F.orient_up()
            F.done('geta_strap', [sheet(ctx, P, 'strap'), seam(ctx)], thickness=0.005)
        else:
            for sgn in (1, -1):
                pipe(F, strap_path(zs, ss, sgn, lift_on, over=rr * 0.9, const=float(P.get('thong_over', 0.0))), rr, n=5, lump=float(P.get('braid', 0.0)))
            F.done('thong', [sheet(ctx, P, 'strap'), seam(ctx)], closed=True, rim=False)
    rim = P.get('rim')
    if rim:                                            # a braided rope round the edge of the sole (waraji)
        F = Fold(ctx, jitter=0.0006, tri=0.3)
        o = plan(L, W)
        pts = [(p_[0] * 0.98, p_[1], zs + float(rim) * 0.2) for p_ in o] + [(o[0][0] * 0.98, o[0][1], zs + float(rim) * 0.2)]
        pipe(F, pts, float(rim), n=5, lump=0.35, cap=False)
        F.done('rim', [sheet(ctx, P, 'strap'), seam(ctx)], closed=False, rim=False)
    # ---- laces: braided cords crossing the instep and looping the ankle, over a cloth cuff (waraji)
    la = P.get('laces')
    if la:
        ss = float(P.get('sock_size', 1.0))
        zr = zs + float(la.get('ring', 0.115)) * ss
        F = Fold(ctx, jitter=0.0006, tri=0.3)
        rr = float(la.get('r', 0.0065))
        for sgn in (1, -1):
            pts = []
            for i in range(9):
                t = i / 8
                pts.append((lerp(sgn * 0.058, -sgn * 0.050, t) * ss, lerp(-0.034, 0.030, t),
                            lerp(zs + 0.004, zr, t) + 0.016 * ss * math.sin(math.pi * t) + 0.004))
            pipe(F, pts, rr, n=5, lump=float(la.get('braid', 0.35)))
        for k in range(int(la.get('loops', 2))):          # the ankle loops
            zz = zr + k * rr * 2.4
            pts = [((0.052 * ss + rr) * math.cos(a_), 0.026 + (0.050 * ss + rr) * math.sin(a_), zz + 0.0012 * (i % 2))
                   for i, a_ in enumerate([j * math.pi / 5 for j in range(11)])]
            pipe(F, pts, rr, n=5, lump=float(la.get('braid', 0.35)))
        F.done('laces', [sheet(ctx, P, 'laces'), seam(ctx)], closed=True, rim=False)
        if la.get('cuff', True):                       # the cloth cuff the cords tie over
            F = Fold(ctx, jitter=0.0010)
            rg = [section((0, 0.026, zr + 0.032 - k * 0.034 * ss), (0.050 + 0.004 * (k % 2)) * ss, (0.048 + 0.004 * (k % 2)) * ss, 0, 8,
                          phase=math.pi / 8) for k in range(2)]
            F.rings(rg)
            F.done('cuff', [sheet(ctx, P, 'cuff'), seam(ctx)], thickness=0.004)
    return out


# =========================================================================== BOOT
def bow(F, c, size, rot=0.0):
    """A small folded bow: two triangular wings and a knot, flat to the surface (outward along local x)."""
    cx, cy, cz = c
    s = size
    k = F.point(cx + s * 0.35, cy, cz)
    w = []
    for dy, dz in ((-s * 1.3, s * 0.9), (-s * 1.3, -s * 0.9), (s * 1.3, s * 0.9), (s * 1.3, -s * 0.9)):
        c_, sn = math.cos(rot), math.sin(rot)
        w.append(F.v((cx + s * 0.05, cy + dy * c_ - dz * sn, cz + dy * sn + dz * c_)))
    F.f((k, w[0], w[1]))
    F.f((k, w[3], w[2]))
    top = F.v((cx + s * 0.75, cy, cz + s * 0.35 * math.cos(rot)))
    F.f((w[0], top, w[1])); F.f((w[2], w[3], top))
    return k


@base('boot')
def boot(ctx, P, rnd):
    """Tabi boot: split-toe foot, an eight-sided shaft, straps crossing the shin, small bows. Shaft rides the shin bone."""
    S, sg = ctx.socket, ctx.side
    z0 = float(P.get('sole_thick', 0.010))
    # sole plate
    F = Fold(ctx, jitter=0.0006, tri=0.3)
    slab(F, plan(float(P.get('length', 0.265)), 0.100), 0.0, z0, inset=0.002)
    F.done('boot_sole', [sheet(ctx, P, 'sole'), seam(ctx)], closed=True, rim=False)
    # foot
    F = Fold(ctx, jitter=0.0012)
    tabi_sock(F, ctx, P, z0, size=float(P.get('foot_size', 1.0)), collar=0.055, toe_split=bool(P.get('toe_split', True)))
    foot = F.done('boot_foot', [sheet(ctx, P, 'upper'), seam(ctx)], closed=True, rim=False)
    # shaft
    h = float(P.get('shaft', 0.30))
    zb, zt = z0 + 0.050, z0 + 0.050 + h
    r0, r1 = float(P.get('r_ankle', 0.050)), float(P.get('r_top', 0.066))
    F = Fold(ctx, jitter=0.0011, tri=0.6)
    n = 8
    rings = []
    for k in range(5):
        t = k / 4
        rings.append(section((0, lerp(0.012, 0.004, t), lerp(zb - 0.01, zt, t)), lerp(r0 * 1.02, r1, t), lerp(r0 * 0.95, r1 * 0.96, t), 0, n))
    F.rings(rings)
    shaft = F.done('boot_shaft', [sheet(ctx, P, 'upper'), seam(ctx)], thickness=0.005)
    if shaft:
        shaft['pc_bone'] = ('l' if sg > 0 else 'r') + 'shin'
    # a thick cuff ring at the top (a second sheet folded over)
    F = Fold(ctx, jitter=0.0008)
    rg = [section((0, 0.004, zt - 0.028), r1 * 1.05, r1 * 1.0, 0, n), section((0, 0.004, zt + 0.003), r1 * 1.08, r1 * 1.03, 0, n)]
    F.rings(rg)
    cuff = F.done('boot_cuff', [sheet(ctx, P, 'trim'), seam(ctx)], thickness=0.005)
    if cuff:
        cuff['pc_bone'] = ('l' if sg > 0 else 'r') + 'shin'
    # crossing straps: spirals round the shaft, each with a bow at the front
    ns = int(P.get('straps', 3))
    F = Fold(ctx, jitter=0.0006, tri=0.2)
    FB = Fold(ctx, jitter=0.0004, tri=0.2)
    for k in range(ns):
        zs0 = zb + 0.02 + k * (h - 0.06) / max(ns, 1)
        for sgn in (1, -1):
            pts = []
            for i in range(11):
                a = sgn * (i / 10 - 0.5) * math.pi * 2.0 + math.pi * 1.5
                zz = zs0 + (i / 10) * 0.060
                t = (zz - zb) / h
                r = lerp(r0, r1, min(max(t, 0), 1)) + 0.005
                pts.append((r * math.cos(a), lerp(0.012, 0.004, min(max(t, 0), 1)) + r * math.sin(a) * 0.95, zz))
            ribbon(F, pts, float(P.get('strap_w', 0.020)), around=(0.0, lerp(0.012, 0.004, 0.5)))
        t = (zs0 + 0.030 - zb) / h
        bow(FB, (0, -(lerp(r0, r1, min(max(t, 0), 1)) + 0.0), zs0 + 0.030), 0.014, rot=0.0)
    F.orient_out(0.0, 0.008)
    for G, nm in ((F, 'boot_straps'), (FB, 'boot_bows')):
        ob = G.done(nm, [sheet(ctx, P, 'strap'), seam(ctx)], thickness=0.0035)
        if ob:
            ob['pc_bone'] = ('l' if sg > 0 else 'r') + 'shin'
    return foot


# =========================================================================== WRAP (tube with spiral bands)
def axis_rest(ctx, P):
    """The limb axis for a leg or arm part: from the socket going down by `length`, radius profile r0 -> r1."""
    return ctx.socket


@base('wrap')
def wrap(ctx, P, rnd):
    """A folded tube round a limb with spiral bands, tie bands, lacing and ragged ends: leg wraps, shin guards, bracers,
    forearm wraps.  Everything is data: sides, rings, flute (alternate facets pushed in), crumple, ragged, spiral, bands, lacing, knot."""
    S, sg = ctx.socket, ctx.side
    L = float(P.get('length', 0.30))
    z_top = S.z + float(P.get('top', 0.0))
    z_bot = z_top - L
    r0, r1 = float(P.get('r_top', 0.075)), float(P.get('r_bot', 0.060))
    n = int(P.get('sides', 7))
    cy = float(P.get('y', 0.0))
    sq = float(P.get('squash', 0.95))
    bo = P.get('bone_override')

    def rad(t):
        return lerp(r0, r1, t) * (1 + float(P.get('belly', 0.0)) * math.sin(math.pi * t))

    def put(F, name, mats, **kw):
        ob = F.done(name, mats, **kw)
        if ob and bo:
            ob['pc_bone'] = ('l' if sg > 0 else 'r') + bo
        return ob
    F = Fold(ctx, jitter=float(P.get('jitter', 0.0012)), tri=float(P.get('tri', 0.7)))
    nr = int(P.get('rings', 5))
    rag, fl = float(P.get('ragged', 0.0)), float(P.get('flute', 0.0))
    rg = []
    for k in range(nr):
        t = k / (nr - 1)
        ring = section((0.0, cy, lerp(z_top, z_bot, t)), rad(t), rad(t) * sq, 0, n, phase=0.2)
        if fl:                                           # alternate facets pushed in: pleats you can point at
            ring = [(x * (1 - fl * ((i + k) % 2)), cy + (y - cy) * (1 - fl * ((i + k) % 2)), z) for i, (x, y, z) in enumerate(ring)]
        rg.append(ring)
    vs = F.rings(rg)
    if rag:
        for i, v in enumerate(vs[-1]):
            v.co.z -= rag * (0.4 + 0.6 * ((i * 7919) % 5) / 4)
        for i, v in enumerate(vs[0]):
            v.co.z += rag * 0.5 * (((i * 104729) % 3) / 2)
    out = put(F, 'wrap_tube', [sheet(ctx, P, 'body'), seam(ctx)], thickness=float(P.get('thick', 0.004)))
    ov = P.get('overlay')                                # a second, larger sheet lapped over part of the tube (layered bracer)
    if ov:
        F7 = Fold(ctx, jitter=float(P.get('jitter', 0.0012)), tri=0.5)
        t0, t1, g = float(ov.get('t0', 0.1)), float(ov.get('t1', 0.7)), float(ov.get('grow', 0.008))
        ro = []
        for k in range(3):
            t = lerp(t0, t1, k / 2)
            ring = section((0.0, cy, lerp(z_top, z_bot, t)), rad(t) + g, (rad(t) + g) * sq, 0, n, phase=0.2 + float(ov.get('turn', 0.3)))
            ro.append(ring)
        F7.rings(ro)
        put(F7, 'wrap_overlay', [sheet(ctx, P, 'overlay'), seam(ctx)][0:0] or 'overlay', thickness=0.004) if False else None
        ob7 = F7.done('wrap_overlay', [sheet(ctx, P, 'overlay'), seam(ctx)], thickness=0.004)
        if ob7 and bo:
            ob7['pc_bone'] = ('l' if sg > 0 else 'r') + bo
    sp = P.get('spiral')
    if sp:
        F2 = Fold(ctx, jitter=0.0005, tri=0.2)
        cnt = int(sp.get('bands', 2))
        steps = int(sp.get('steps', max(24, int(float(sp.get('turns', 2.0)) * n * 3))))
        for b_ in range(cnt):
            pts = []
            for i in range(steps + 1):
                t = lerp(sp.get('t0', 0.05), sp.get('t1', 0.95), i / steps)
                a = (i / steps) * math.pi * 2 * float(sp.get('turns', 2.0)) * (1 if sp.get('dir', 1) > 0 else -1) \
                    + b_ * (2 * math.pi / cnt) + math.pi * 1.5
                r = rad(t) + float(sp.get('lift', 0.005))
                pts.append((r * math.cos(a), cy + r * math.sin(a) * sq, lerp(z_top, z_bot, t)))
            ribbon(F2, pts, float(sp.get('width', 0.026)), flare=float(sp.get('flare', 0.0)), around=(0.0, cy))
        F2.orient_out(0.0, cy)
        put(F2, 'wrap_band', [sheet(ctx, P, 'band'), seam(ctx)], thickness=float(sp.get('thick', 0.003)))
    # tie bands: flat rings round the limb at t, optional bow at the front (the board's guards tie at the ankle)
    bands = P.get('bands')
    if bands:
        F5, F6 = Fold(ctx, jitter=0.0004, tri=0.2), Fold(ctx, jitter=0.0004, tri=0.2)
        for bd in bands:
            t, w = float(bd['t']), float(bd.get('w', 0.03))
            pts = []
            for i in range(n * 2 + 1):
                a = i / (n * 2) * math.pi * 2 + 0.2 + (math.pi / n) * 0
                r = rad(t) + float(bd.get('lift', 0.006))
                pts.append((r * math.cos(a), cy + r * math.sin(a) * sq, lerp(z_top, z_bot, t)))
            ribbon(F5, pts, w, around=(0.0, cy))
            if bd.get('bow'):
                r = rad(t) + 0.008
                bow(F6, (0.0, cy - r * sq, lerp(z_top, z_bot, t)), float(bd.get('bow_size', 0.022)))
                for sgn in (-1, 1):
                    ribbon(F6, [(sgn * 0.006, cy - r * sq - 0.004, lerp(z_top, z_bot, t) - 0.004),
                                (sgn * 0.016, cy - r * sq - 0.008, lerp(z_top, z_bot, t) - 0.030),
                                (sgn * 0.026, cy - r * sq - 0.004, lerp(z_top, z_bot, t) - 0.060)], 0.010, hint=(1, 0, 0))
        F5.orient_out(0.0, cy)
        put(F5, 'wrap_bands', [sheet(ctx, P, 'band'), seam(ctx)], thickness=0.004)
        put(F6, 'wrap_bow', [sheet(ctx, P, 'knot'), seam(ctx)], thickness=0.003)
    lc = P.get('lacing')
    if lc:
        F3, F3b = Fold(ctx, jitter=0.0003, tri=0.2), Fold(ctx, jitter=0.0003, tri=0.2)
        eye = int(lc.get('eyelets', 5))
        gap = float(lc.get('gap', 0.022))
        a_front = -math.pi / 2

        def on(t, side_):
            r = rad(t) + float(lc.get('lift', 0.006))
            a = a_front + side_ * gap / r
            return (r * math.cos(a), cy + r * math.sin(a) * sq, lerp(z_top, z_bot, t))
        t0, t1 = float(lc.get('t0', 0.10)), float(lc.get('t1', 0.90))
        for k in range(eye - 1):
            ta, tb = lerp(t0, t1, k / (eye - 1)), lerp(t0, t1, (k + 1) / (eye - 1))
            pipe(F3, [on(ta, -1), on(tb, 1)], float(lc.get('r', 0.0032)), n=4, cap=False)
            pipe(F3b, [on(ta, 1), on(tb, -1)], float(lc.get('r', 0.0032)), n=4, cap=False)
        put(F3, 'wrap_lacing', [sheet(ctx, P, 'lacing'), seam(ctx)], closed=False, rim=False)
        put(F3b, 'wrap_lacing2', [sheet(ctx, P, 'lacing'), seam(ctx)], closed=False, rim=False)
    kn = P.get('knot')
    if kn:
        F4 = Fold(ctx, jitter=0.0004, tri=0.2)
        t = float(kn.get('t', 0.5))
        r = rad(t) + 0.008
        c = (0.0, cy - r * sq, lerp(z_top, z_bot, t))
        bow(F4, c, float(kn.get('size', 0.014)))
        for sgn in (-1, 1):
            ribbon(F4, [(sgn * 0.004, c[1] - 0.004, c[2] - 0.004), (sgn * 0.010, c[1] - 0.006, c[2] - 0.026),
                        (sgn * 0.016, c[1] - 0.004, c[2] - float(kn.get('tail', 0.045)))], 0.007, hint=(1, 0, 0))
        put(F4, 'wrap_knot', [sheet(ctx, P, 'knot'), seam(ctx)], thickness=0.003)
    return out


# =========================================================================== GUARD (plates over a joint)
@base('guard')
def guard(ctx, P, rnd):
    """A faceted shield over a joint (knee guard, shin plate, bracer plate): a kite of rows and columns, domed at the middle,
    wings bent back round the limb, optional lapped plates above/below, and a strap round the limb with a square buckle."""
    S, sg = ctx.socket, ctx.side
    W, H = float(P.get('width', 0.115)), float(P.get('height', 0.13))
    r = float(P.get('limb_r', 0.070))              # radius of what it covers: the plate stands off by `stand`
    cy = float(P.get('y', 0.0)) - r - float(P.get('stand', 0.008))
    zc = S.z + float(P.get('top', 0.0)) - H / 2
    bo = P.get('bone_override')

    def put(F, name, mats, **kw):
        ob = F.done(name, mats, **kw)
        if ob and bo:
            ob['pc_bone'] = ('l' if sg > 0 else 'r') + bo
        return ob
    rows, cols = int(P.get('rows', 6)), int(P.get('cols', 5))
    dome = float(P.get('dome', 0.024))
    bend = float(P.get('bend', 0.9))                # radians the wings wrap round the limb
    peak = float(P.get('peak', 0.4))                # where the kite is widest (0 top .. 1 bottom)
    F = Fold(ctx, jitter=float(P.get('jitter', 0.0012)), tri=0.6)

    def width(t):
        k = (t / peak) if t < peak else ((1 - t) / (1 - peak))
        return W / 2 * (0.42 + 0.58 * k ** 0.8)
    grid = []
    for i in range(rows):
        t = i / (rows - 1)
        row = []
        for j in range(cols):
            u = j / (cols - 1) * 2 - 1
            lift = dome * (1 - abs(u) ** 1.6) * (1 - (2 * t - 1) ** 2 * 0.55)
            ang = u * bend * (width(t) / (W / 2))
            R = r + float(P.get('stand', 0.008))
            row.append((R * math.sin(ang), P.get('y', 0.0) - R * math.cos(ang) - lift, zc + H / 2 - t * H))
        grid.append(row)
    vs = [[F.v(p) for p in row] for row in grid]
    for a_, b_ in zip(vs, vs[1:]):
        for j in range(cols - 1):
            F.quad(a_[j], a_[j + 1], b_[j + 1], b_[j])
    ob = put(F, 'guard_plate', [sheet(ctx, P, 'plate'), seam(ctx)], thickness=float(P.get('thick', 0.006)))
    # a ridge cap: a narrow raised strip down the middle (the board's guard has a centre fold, and a rim)
    if P.get('rim', True):
        F2 = Fold(ctx, jitter=0.0006, tri=0.3)
        pts = []
        for i in range(rows):
            t = i / (rows - 1)
            R = r + float(P.get('stand', 0.008)) + 0.003
            pts.append((0.0, P.get('y', 0.0) - R - dome * (1 - (2 * t - 1) ** 2 * 0.55), zc + H / 2 - t * H))
        ribbon(F2, pts, float(P.get('rim_w', 0.014)), hint=(0, -1, 0))
        F2.orient_out(0.0, P.get('y', 0.0))
        put(F2, 'guard_ridge', [sheet(ctx, P, 'rim'), seam(ctx)], thickness=0.004)
    # strap round the limb at the side with a buckle
    if P.get('strap', True):
        F3 = Fold(ctx, jitter=0.0004, tri=0.2)
        for dz in P.get('strap_at', [0.0]):
            pts = []
            R = r + float(P.get('stand', 0.008)) + 0.004
            for i in range(17):
                a = i / 16 * math.pi * 2 + 0.3
                pts.append((R * math.cos(a), P.get('y', 0.0) + R * math.sin(a) * 0.96, zc + float(dz)))
            ribbon(F3, pts, float(P.get('strap_w', 0.022)), around=(0.0, P.get('y', 0.0)))
            xb = R * 1.0
            bk = Fold(ctx, jitter=0.0003, tri=0.2)
        F3.orient_out(0.0, P.get('y', 0.0))
        put(F3, 'guard_strap', [sheet(ctx, P, 'strap'), seam(ctx)], thickness=0.004)
        F4 = Fold(ctx, jitter=0.0003, tri=0.2)
        for dz in P.get('strap_at', [0.0]):
            R = r + float(P.get('stand', 0.008)) + 0.006
            bm_ = F4.bm
            cxs, cys, czs = R * math.cos(0.3), P.get('y', 0.0) + R * math.sin(0.3) * 0.96, zc + float(dz)
            q = [(cxs + 0.003, cys - 0.016, czs - 0.015), (cxs + 0.003, cys + 0.016, czs - 0.015),
                 (cxs + 0.003, cys + 0.016, czs + 0.015), (cxs + 0.003, cys - 0.016, czs + 0.015)]
            qq = [F4.v(p_, jit=False) for p_ in q]
            F4.f(qq)
        put(F4, 'guard_buckle', [sheet(ctx, P, 'buckle'), seam(ctx)], thickness=0.006)
    return ob


# =========================================================================== more primitives
def bead(F, c, r, n=8, stretch=1.0):
    """A faceted bead: a low-poly ball (n sides, two latitude rings, two poles)."""
    cx, cy, cz = c
    rings = [section((cx, cy, cz + r * dz * stretch), r * rr, r * rr, 0, n, phase=0.2) for dz, rr in ((0.55, 0.83), (-0.0, 1.0), (-0.55, 0.83))]
    vs = F.rings(rings)
    top = F.v((cx, cy, cz + r * stretch), jit=False)
    bot = F.v((cx, cy, cz - r * stretch), jit=False)
    for i in range(n):
        F.f((vs[0][i], vs[0][(i + 1) % n], top))
        F.f((vs[-1][(i + 1) % n], vs[-1][i], bot))


def tassel(F, c, w, length, n=10, flute=0.30, neck=0.5):
    """A tassel: a gathered head and a fringe of tapered pleated blades hanging from it."""
    cx, cy, cz = c
    head = [section((cx, cy, cz), w * neck, w * neck, 0, n, phase=0.1),
            section((cx, cy, cz - length * 0.12), w * 1.05, w * 1.05, 0, n, phase=0.1)]
    F.rings(head, cap0=True)
    bot = section((cx, cy, cz - length), w * 1.25, w * 1.25, 0, n, phase=0.1)
    bot = [(x if i % 2 == 0 else cx + (x - cx) * (1 - flute), y if i % 2 == 0 else cy + (y - cy) * (1 - flute),
            z - (0.012 if i % 2 == 0 else 0.0)) for i, (x, y, z) in enumerate(bot)]
    mid = section((cx, cy, cz - length * 0.12), w * 1.05, w * 1.05, 0, n, phase=0.1)
    F.rings([mid, bot], cap1=True)


def loop_cord(F, c, rx, rz, r=0.004, n=10, tilt=0.0):
    """A closed faceted loop of cord standing in the x-z plane (a hanging loop, the eyes of a Chinese knot)."""
    pts = []
    for i in range(n + 1):
        a = i / n * math.pi * 2
        pts.append((c[0] + rx * math.cos(a), c[1] + tilt * math.sin(a), c[2] + rz * math.sin(a)))
    pipe(F, pts, r, n=4, cap=False)


def fold_bow(F, c, size, tails=2, tail_len=0.18, spread=0.35):
    """The big paper bow: two layered loops each side (a kite folded along its middle), a knot, and tails.
    Faces the viewer at -y (the figure's front)."""
    cx, cy, cz = c
    s = size
    for side in (-1, 1):
        for lyr, (ls, lz, dy) in enumerate(((1.0, 0.0, 0.0), (0.72, 0.30, -0.004))):
            o = F.v((cx + side * s * 0.15, cy + dy, cz), jit=False)
            tip = F.v((cx + side * s * 1.9 * ls, cy + dy - s * 0.12, cz + s * lz * 0.5), jit=True)
            up = F.v((cx + side * s * 1.1 * ls, cy + dy - s * 0.30, cz + s * 0.95 * ls), jit=True)
            dn = F.v((cx + side * s * 1.1 * ls, cy + dy - s * 0.30, cz - s * 0.95 * ls * 0.8), jit=True)
            mid = F.v((cx + side * s * 1.0 * ls, cy + dy - s * 0.46, cz + s * 0.05), jit=True)   # the fold
            for tri_ in ((o, up, mid), (up, tip, mid), (tip, dn, mid), (dn, o, mid)):
                F.f(tri_ if side > 0 else tri_[::-1])
    k = [F.v((cx + dx, cy - s * 0.22 - dy_, cz + dz), jit=False) for dx, dy_, dz in
         ((-s * 0.3, 0, s * 0.35), (s * 0.3, 0, s * 0.35), (s * 0.3, 0, -s * 0.35), (-s * 0.3, 0, -s * 0.35))]
    F.f(k)
    for i in range(tails):
        t = (i - (tails - 1) / 2) * spread
        ribbon(F, [(cx + t * s * 0.4, cy - s * 0.2, cz - s * 0.2), (cx + t * s * 1.3, cy - s * 0.30, cz - tail_len * 0.5),
                   (cx + t * s * 2.0, cy - s * 0.26, cz - tail_len)], s * 0.55, hint=(0, -1, 0), flare=0.5)


def revolve(F, prof, n, cx=0.0, cy=0.0, ryk=1.0, flute=0.0, phase=0.0, lift=0.0, close=True):
    """A faceted solid of revolution from a profile [(radius, z)...]; `flute` pushes alternate facets in, `lift`
    raises alternate facets (ribs).  Returns the vertex rings."""
    rings = []
    for k, (r, z) in enumerate(prof):
        ring = []
        for i in range(n):
            a = 2 * math.pi * i / n + phase
            odd = (i + (k % 2 if flute < 0 else 0)) % 2
            rr = r * (1 - abs(flute) * odd)
            ring.append((cx + rr * math.cos(a), cy + rr * math.sin(a) * ryk, z + lift * odd))
        rings.append(ring)
    return F.rings(rings, close=close)


def cone_panel(F, r_top, r_bot, z_top, z_bot, n, a0, a1, cy=0.0, ryk=1.0, flute=0.0, pull=0.0):
    """A sector of a cone between two angles (a plate hanging round the body)."""
    pts_t, pts_b = [], []
    for i in range(n + 1):
        a = lerp(a0, a1, i / n)
        f = 1 - flute * (i % 2)
        pts_t.append((r_top * f * math.cos(a), cy + r_top * f * math.sin(a) * ryk, z_top))
        pts_b.append((r_bot * f * math.cos(a), cy + r_bot * f * math.sin(a) * ryk, z_bot - pull * (i % 2)))
    vt = [F.v(p) for p in pts_t]
    vb = [F.v(p) for p in pts_b]
    for i in range(n):
        F.quad(vt[i], vt[i + 1], vb[i + 1], vb[i])
    return vt, vb


# =========================================================================== BAND (obi, collar, bandana, bows)
@base('band')
def band(ctx, P, rnd):
    """A band round the body: a faceted ring (one or two layers, optional open V front), a knot or bow, drape, frill, tassel.
    obi with a knot, big bow, collar, bandana, collar-band-tassel are all this base with different data."""
    S = ctx.socket
    bo = P.get('bone_override')
    cy = float(P.get('y', 0.0))
    z = S.z + float(P.get('z', 0.0))
    rx, ry = float(P.get('rx', 0.20)), float(P.get('ry', 0.14))
    h = float(P.get('h', 0.10))
    n = int(P.get('sides', 12))
    out = None

    def put(F, name, key, **kw):
        ob = F.done(name, [sheet(ctx, P, key), seam(ctx)], **kw)
        if ob and bo:
            ob['pc_bone'] = bo
        return ob
    F = Fold(ctx, jitter=float(P.get('jitter', 0.0012)), tri=float(P.get('tri', 0.5)))
    flare = float(P.get('flare', 0.0))
    gap = float(P.get('open', 0.0))                       # half-angle of the V gap at the front (collar)
    layers = P.get('layers') or [{'h': h, 'dz': 0.0, 'grow': 0.0}]
    for L_ in layers:
        zt = z + float(L_.get('dz', 0.0)) + float(L_.get('h', h)) / 2
        zb = zt - float(L_.get('h', h))
        g = float(L_.get('grow', 0.0))
        ring_t = []
        a_lo, a_hi = (-math.pi / 2 + gap, -math.pi / 2 + 2 * math.pi - gap) if gap else (0, 2 * math.pi)
        steps = n if not gap else max(4, int(n * (1 - gap / math.pi)))
        rt, rb = [], []
        for i in range(steps + (1 if gap else 0)):
            a = lerp(a_lo, a_hi, i / (steps if gap else n))
            if not gap and i == n:
                break
            odd = i % 2
            k = 1 - float(P.get('flute', 0.0)) * odd
            rt.append(((rx + g + flare) * k * math.cos(a), cy + (ry + g + flare) * k * math.sin(a), zt))
            rb.append(((rx + g) * k * math.cos(a), cy + (ry + g) * k * math.sin(a), zb))
        vt, vb = [F.v(p) for p in rt], [F.v(p) for p in rb]
        m = len(vt)
        for i in range(m if not gap else m - 1):
            j = (i + 1) % m
            F.quad(vt[i], vt[j], vb[j], vb[i])
    out = put(F, 'band_ring', 'band', thickness=float(P.get('thick', 0.005)))
    # frill: short jagged flaps hanging from the lower edge (collar-band-tassel)
    fr = P.get('frill')
    if fr:
        F2 = Fold(ctx, jitter=0.001, tri=0.3)
        m = int(fr.get('n', 18))
        zt = z - h / 2 + 0.004
        for i in range(m):
            a0, a1 = i / m * 2 * math.pi, (i + 1) / m * 2 * math.pi
            am = (a0 + a1) / 2
            g = float(fr.get('grow', 0.012))
            d = float(fr.get('len', 0.035)) * (0.75 + 0.5 * (((i * 7) % 5) / 4))
            p0 = F2.v(((rx + g) * math.cos(a0), cy + (ry + g) * math.sin(a0), zt))
            p1 = F2.v(((rx + g) * math.cos(a1), cy + (ry + g) * math.sin(a1), zt))
            pt = F2.v(((rx + g * 2) * math.cos(am), cy + (ry + g * 2) * math.sin(am), zt - d))
            F2.f((p0, p1, pt))
        put(F2, 'band_frill', 'frill', thickness=0.003)
    # lapels (collar): two panels crossing over the chest from the neck to the front centre
    lp = P.get('lapel')
    if lp:
        F3 = Fold(ctx, jitter=0.0008, tri=0.3)
        for k, sgn in enumerate((1, -1)):
            z0, lz = z + h / 2, float(lp.get('len', 0.20))
            pts = [(sgn * rx * 0.75, cy - ry * 0.55, z0 - 0.004 * k), (sgn * rx * 0.45, cy - ry * 1.05 - 0.004 * k, z0 - lz * 0.5),
                   (-sgn * rx * 0.10 + 0.0, cy - ry * 1.12 - 0.008 * k, z0 - lz)]
            ribbon(F3, pts, float(lp.get('w', 0.10)), hint=(0, -1, 0), flare=-0.5)
        F3.orient_out(0.0, cy)
        put(F3, 'band_lapel', 'lapel', thickness=0.004)
    # drape: a cloth triangle hanging from the front (bandana)
    dr = P.get('drape')
    if dr:
        F4 = Fold(ctx, jitter=float(dr.get('crumple', 0.004)), tri=0.9)
        L_ = float(dr.get('len', 0.16))
        rows = int(dr.get('rows', 4))
        grid = []
        for i in range(rows + 1):
            t = i / rows
            wide = lerp(1.0, 0.0, t ** 0.9)
            row = []
            for j in range(5):
                u = j / 4 * 2 - 1
                a = -math.pi / 2 + u * wide * float(dr.get('wrap', 1.1))
                r_ = 1.0 + 0.10 * t + 0.02 * (j % 2)
                row.append(((rx * r_) * math.cos(a), cy + (ry * r_) * math.sin(a) - 0.01 * t, z - h / 2 - t * L_))
            grid.append(row)
        vv = [[F4.v(p) for p in row] for row in grid]
        for a_, b_ in zip(vv, vv[1:]):
            for j in range(4):
                F4.quad(a_[j], a_[j + 1], b_[j + 1], b_[j])
        F4.orient_out(0.0, cy)
        put(F4, 'band_drape', 'drape', thickness=0.004)
    # the knot / bow
    kn = P.get('knot')
    if kn:
        F5 = Fold(ctx, jitter=0.0006, tri=0.3)
        side = float(kn.get('side', 0.0))             # -1 .. 1: where on the ring (0 front)
        ang = -math.pi / 2 + side * 1.3
        c = ((rx + 0.012) * math.cos(ang), cy + (ry + 0.012) * math.sin(ang), z + float(kn.get('dz', 0.0)))
        if kn.get('kind', 'knot') == 'bow':
            fold_bow(F5, c, float(kn.get('size', 0.05)), tails=int(kn.get('tails', 2)), tail_len=float(kn.get('tail', 0.20)))
        else:
            sz = float(kn.get('size', 0.04))
            bead(F5, c, sz * 0.62, n=6)                                    # the knot: a faceted lump
            for i in range(int(kn.get('tails', 4))):
                t = (i - (int(kn.get('tails', 4)) - 1) / 2)
                tl = float(kn.get('tail', 0.22)) * (1.0 if i % 2 == 0 else 0.72)
                ribbon(F5, [(c[0] + t * sz * 0.35, c[1] - 0.006, c[2] - sz * 0.3),
                            (c[0] + t * sz * 0.9, c[1] - 0.010, c[2] - tl * 0.55),
                            (c[0] + t * sz * 1.5, c[1] - 0.007, c[2] - tl)], sz * float(kn.get('tail_w', 1.25)), hint=(0, -1, 0), flare=0.35)
        put(F5, 'band_knot', 'knot', thickness=0.004)
    ts = P.get('tassel')
    if ts:
        F6 = Fold(ctx, jitter=0.0006, tri=0.3)
        c = (float(ts.get('x', 0.0)), cy - ry - 0.02, z + float(ts.get('dz', -0.03)))
        loop_cord(F6, (c[0], c[1], c[2] + 0.025), 0.022, 0.016, tilt=0.0)
        tassel(F6, (c[0], c[1], c[2] - 0.01), float(ts.get('w', 0.012)), float(ts.get('len', 0.09)))
        put(F6, 'band_tassel', 'tassel', closed=False, rim=False)
    return out


# =========================================================================== SKIRT (pleated, wrapped, ragged, plates)
@base('skirt')
def skirt(ctx, P, rnd):
    """A skirt hanging from the waist: faceted cone with pleats (flute), front overlap flaps, a ragged hem and patches, or rows
    of lapped plates (kusazuri).  Waist and hem rings are data; skinned like the hakama (hips + thighs)."""
    S = ctx.socket
    z_top = S.z + float(P.get('top', 0.0))
    z_bot = z_top - float(P.get('length', 0.45))
    rt = (float(P.get('rx_top', 0.19)), float(P.get('ry_top', 0.14)))
    rb = (float(P.get('rx_bot', 0.30)), float(P.get('ry_bot', 0.25)))
    cy = float(P.get('y', 0.0))
    n = int(P.get('sides', 24))
    kind = P.get('kind', 'pleated')
    bo = P.get('bone_override')

    def put(F, name, key, **kw):
        ob = F.done(name, [sheet(ctx, P, key), seam(ctx)], **kw)
        if ob and bo:
            ob['pc_bone'] = bo
        return ob
    out = None
    if kind in ('pleated', 'wrap', 'ragged'):
        F = Fold(ctx, jitter=float(P.get('jitter', 0.0012)), tri=float(P.get('tri', 0.5)))
        nr = int(P.get('rings', 4))
        fl = float(P.get('flute', 0.10))
        rings = []
        for k in range(nr):
            t = k / (nr - 1)
            rx_, ry_ = lerp(rt[0], rb[0], t), lerp(rt[1], rb[1], t)
            kk = fl * (0.3 + 0.7 * t)                     # pleats deepen towards the hem
            ring = []
            for i in range(n):
                a = 2 * math.pi * i / n + 0.05
                odd = i % 2
                rr = 1 - kk * odd
                ring.append((rx_ * rr * math.cos(a), cy + ry_ * rr * math.sin(a), lerp(z_top, z_bot, t)))
            rings.append(ring)
        vs = F.rings(rings)
        rag = float(P.get('ragged', 0.0))
        if rag:
            for i, v in enumerate(vs[-1]):
                v.co.z -= rag * (((i * 7919) % 7) / 6.0) * (1.4 if i % 3 == 0 else 0.5)
        out = put(F, 'skirt_body', 'body', thickness=float(P.get('thick', 0.005)))
        if kind == 'ragged':
            # a second shorter layer, torn, and a stitched patch
            F2 = Fold(ctx, jitter=0.003, tri=0.8)
            vs2 = []
            for k in range(3):
                t = k / 2
                rx_, ry_ = lerp(rt[0], rb[0], 0.15 + 0.65 * t) * 1.04, lerp(rt[1], rb[1], 0.15 + 0.65 * t) * 1.04
                vs2.append([(rx_ * math.cos(2 * math.pi * i / 16), cy + ry_ * math.sin(2 * math.pi * i / 16) - 0.004,
                             lerp(z_top - 0.05, z_bot + 0.10, 0.15 + 0.65 * t)) for i in range(16)])
            v2 = F2.rings(vs2)
            for i, v in enumerate(v2[-1]):
                v.co.z -= 0.05 * (((i * 31) % 5) / 4)
            F2.orient_out(0.0, cy)
            put(F2, 'skirt_layer', 'layer', thickness=0.004)
            pa = P.get('patch')
            if pa:
                F3 = Fold(ctx, jitter=0.0012, tri=0.3)
                ax, az = float(pa.get('x', -0.16)), z_top - float(pa.get('dz', 0.18))
                w = float(pa.get('w', 0.09))
                yy = cy - lerp(rt[1], rb[1], 0.4) * 1.12
                q = [F3.v((ax - w / 2, yy, az + w / 2)), F3.v((ax + w / 2, yy, az + w / 2)), F3.v((ax + w / 2, yy, az - w / 2)),
                     F3.v((ax - w / 2, yy, az - w / 2))]
                F3.f(q[::-1])
                put(F3, 'skirt_patch', 'patch', thickness=0.004)
        if kind in ('wrap', 'pleated') and P.get('flap', True):
            # the front overlap: a big folded flap from the waist at one side down across the front to the opposite hem
            F4 = Fold(ctx, jitter=0.0008, tri=0.4)
            fw = float(P.get('flap_w', 0.5))
            dirn = 1 if kind == 'wrap' else -1
            a_top, a_bot = -math.pi / 2 - dirn * 0.55, -math.pi / 2 + dirn * 0.85
            def at(rx_, ry_, a, z_):
                return (rx_ * 1.03 * math.cos(a), cy + ry_ * 1.03 * math.sin(a) - 0.006, z_)
            pl = [F4.v(at(rt[0], rt[1], a_top, z_top)), F4.v(at(rt[0], rt[1], a_top + dirn * 0.75, z_top + 0.0)),
                  F4.v(at(rb[0], rb[1], a_bot, z_bot + 0.02)), F4.v(at(rb[0], rb[1], a_bot - dirn * fw * 0.9, z_bot + 0.00))]
            F4.f(pl if dirn > 0 else pl[::-1])
            F4.orient_out(0.0, cy)
            put(F4, 'skirt_flap', 'flap', thickness=0.004)
        kn = P.get('knot')
        if kn:
            F5 = Fold(ctx, jitter=0.0006, tri=0.3)
            sd = float(kn.get('side', 0.7))
            a = -math.pi / 2 + sd * 1.0
            c = (rt[0] * 1.06 * math.cos(a), cy + rt[1] * 1.06 * math.sin(a), z_top - 0.02)
            bead(F5, c, float(kn.get('size', 0.026)), n=6)
            for i, tl in enumerate((0.26, 0.20)):
                ribbon(F5, [(c[0] + (i - 0.5) * 0.01, c[1] - 0.008, c[2] - 0.01), (c[0] + (i - 0.5) * 0.03, c[1] - 0.012, c[2] - tl * 0.5),
                            (c[0] + (i - 0.5) * 0.05, c[1] - 0.010, c[2] - tl)], 0.03, hint=(0, -1, 0), flare=0.3)
            put(F5, 'skirt_knot', 'knot', thickness=0.004)
        # the waistband
        F6 = Fold(ctx, jitter=0.0008, tri=0.4)
        bh = float(P.get('band_h', 0.04))
        wr = [section((0, cy, z_top + bh * (1 - k)), rt[0] * 1.02, rt[1] * 1.02, 0, n, phase=0.05) for k in range(2)]
        F6.rings(wr)
        put(F6, 'skirt_waist', 'waist', thickness=0.004)
    elif kind == 'plates':
        rows = P.get('rows') or [{'n': 12, 'len': 0.16, 'w': 0.10, 'dz': 0.0}, {'n': 12, 'len': 0.17, 'w': 0.11, 'dz': -0.09}]
        F = Fold(ctx, jitter=0.0008, tri=0.3)
        for ri, row in enumerate(rows):
            m = int(row['n'])
            zt = z_top + float(row.get('dz', 0.0)) - 0.03
            ln = float(row['len'])
            t = (z_top - zt) / max(z_top - z_bot, 0.01)
            for i in range(m):
                a = 2 * math.pi * (i + (0.5 if ri % 2 else 0.0)) / m
                rx_, ry_ = lerp(rt[0], rb[0], t), lerp(rt[1], rb[1], t)
                rx2, ry2 = lerp(rt[0], rb[0], t + ln / max(z_top - z_bot, 0.01)), lerp(rt[1], rb[1], t + ln / max(z_top - z_bot, 0.01))
                hw = float(row['w']) / 2
                da = hw / ((rx_ + ry_) / 2)
                p = [F.v((rx_ * math.cos(a - da), cy + ry_ * math.sin(a - da), zt)), F.v((rx_ * math.cos(a + da), cy + ry_ * math.sin(a + da), zt)),
                     F.v((rx2 * 1.08 * math.cos(a + da * 0.8), cy + ry2 * 1.08 * math.sin(a + da * 0.8), zt - ln)),
                     F.v((rx2 * 1.08 * math.cos(a - da * 0.8), cy + ry2 * 1.08 * math.sin(a - da * 0.8), zt - ln))]
                F.f(p)
                tip = F.v((rx2 * 1.10 * math.cos(a), cy + ry2 * 1.10 * math.sin(a), zt - ln - 0.012))
                F.f((p[3], p[2], tip))
        out = put(F, 'skirt_plates', 'plate', thickness=float(P.get('thick', 0.004)))
        F6 = Fold(ctx, jitter=0.0008, tri=0.4)
        bh = float(P.get('band_h', 0.05))
        wr = [section((0, cy, z_top + bh * (1 - k)), rt[0] * 1.03, rt[1] * 1.03, 0, n, phase=0.05) for k in range(2)]
        F6.rings(wr)
        put(F6, 'skirt_waist', 'waist', thickness=0.004)
        Fb = Fold(ctx, jitter=0.0004, tri=0.2)
        for sgn in (-1, 1):
            a = -math.pi / 2 + sgn * 0.55
            bow(Fb, (rt[0] * 1.08 * math.cos(a), cy + rt[1] * 1.08 * math.sin(a), z_top + bh * 0.4), 0.020)
        put(Fb, 'skirt_bows', 'knot', thickness=0.003)
    return out


# =========================================================================== HAT (kasa, woven kasa, jingasa)
@base('hat')
def hat(ctx, P, rnd):
    """A hat built as a faceted solid of revolution: cone or dome profile, ribs, a woven weave, a brim, lapped neck plates, a chin cord."""
    S = ctx.socket
    bo = P.get('bone_override')
    z0 = S.z + float(P.get('z', 0.0))
    R = float(P.get('radius', 0.30))
    Hh = float(P.get('height', 0.12))
    n = int(P.get('sides', 20))
    cy = float(P.get('y', 0.0))

    def put(F, name, key, **kw):
        ob = F.done(name, [sheet(ctx, P, key), seam(ctx)], **kw)
        if ob and bo:
            ob['pc_bone'] = bo
        return ob
    kind = P.get('kind', 'cone')
    F = Fold(ctx, jitter=float(P.get('jitter', 0.001)), tri=float(P.get('tri', 0.3)))
    if kind == 'cone':
        rows = int(P.get('rows', 4))
        prof = [(R * (1 - k / rows) + 0.002, z0 + Hh * (k / rows) ** 0.9) for k in range(rows + 1)]
        prof[-1] = (0.004, z0 + Hh)
    else:                                         # dome
        top = P.get('dome') or [[0.0, 1.0], [0.07, 0.96], [0.12, 0.80], [0.15, 0.55], [0.16, 0.30], [0.17, 0.0]]
        prof = [(float(r) * R / 0.17 if False else float(r), z0 + float(zz) * Hh) for r, zz in reversed(top)]
        prof = [(r, z) for r, z in prof]
    weave = float(P.get('weave', 0.0))
    vs = revolve(F, prof, n, cx=0.0, cy=cy, flute=float(P.get('flute', 0.0)), lift=float(P.get('rib', 0.0)))
    if weave:                                     # a woven look: alternate quads of the cone pushed out (a checker of strips)
        for k, ring in enumerate(vs[1:-1], start=1):
            for i, v in enumerate(ring):
                if (i + k) % 2:
                    v.co.z += weave
                    d = Vector((v.co.x, v.co.y - cy, 0)).normalized() * weave * 0.8
                    v.co.x += d.x * 0.5
                    v.co.y += d.y * 0.5
    out = put(F, 'hat_body', 'body', thickness=float(P.get('thick', 0.004)))
    if P.get('rim', True):                        # the brim edge: a thin ring sheet under the cone
        F2 = Fold(ctx, jitter=0.0008, tri=0.3)
        rg = [section((0.0, cy, z0), R, R, 0, n, phase=0.0), section((0.0, cy, z0 - 0.006), R * 0.985, R * 0.985, 0, n, phase=0.0)]
        F2.rings(rg)
        put(F2, 'hat_rim', 'rim', thickness=0.0035)
    tiers = P.get('tiers')
    if tiers:                                     # lapped neck plates: rows of partial rings hanging round the back and sides
        for ti, tr in enumerate(tiers):
            F3 = Fold(ctx, jitter=0.001, tri=0.3)
            a0, a1 = math.radians(float(tr.get('a0', -150))), math.radians(float(tr.get('a1', 150)))
            rr = float(tr['r'])
            for i in range(int(tr.get('n', 8))):
                am0 = lerp(a0, a1, i / int(tr.get('n', 8)))
                am1 = lerp(a0, a1, (i + 1) / int(tr.get('n', 8)))
                zt, zb = z0 + float(tr['z']), z0 + float(tr['z']) - float(tr.get('h', 0.045))
                ang = lambda a: (math.sin(a), math.cos(a))        # 0 = back (+y)
                x0, y0 = ang(am0); x1, y1 = ang(am1)
                F3.f([F3.v((rr * x0, cy + rr * y0, zt)), F3.v((rr * x1, cy + rr * y1, zt)),
                      F3.v((rr * 1.07 * x1, cy + rr * 1.07 * y1, zb)), F3.v((rr * 1.07 * x0, cy + rr * 1.07 * y0, zb))][::-1])
            F3.orient_out(0.0, cy)
            put(F3, 'hat_tier%d' % ti, 'plate', thickness=0.004)
    ch = P.get('cord')
    if ch:                                        # a chin cord from the brim sides, down under the chin, with a knot and tails
        F4 = Fold(ctx, jitter=0.0004, tri=0.2)
        w_ = float(ch.get('w', R * 0.62))
        for sgn in (-1, 1):
            pipe(F4, [(sgn * w_, cy + 0.0, z0 - 0.006), (sgn * w_ * 0.95, cy - 0.05, z0 - 0.10), (sgn * w_ * 0.45, cy - 0.10, z0 - 0.18),
                      (sgn * 0.02, cy - 0.12, z0 - 0.21)], 0.0035, n=4)
        c = (0.0, cy - 0.125, z0 - 0.215)
        bead(F4, c, 0.013, n=6)
        for sgn in (-1, 1):
            ribbon(F4, [(c[0] + sgn * 0.004, c[1] - 0.004, c[2] - 0.005), (c[0] + sgn * 0.012, c[1] - 0.006, c[2] - 0.06),
                        (c[0] + sgn * 0.018, c[1] - 0.004, c[2] - float(ch.get('tail', 0.12)))], 0.012, hint=(0, -1, 0), flare=0.3)
        put(F4, 'hat_cord', 'cord', closed=False, rim=False)
    fin = P.get('crest')
    if fin:                                       # a standing crest fin on top of the dome
        F5 = Fold(ctx, jitter=0.0004, tri=0.2)
        h_ = float(fin.get('h', 0.06))
        zt = z0 + Hh * float(fin.get('at', 1.0))
        a_ = [F5.v((0.0, cy - 0.05, zt - 0.01)), F5.v((0.0, cy + 0.03, zt - 0.01)), F5.v((0.0, cy - 0.01, zt + h_))]
        F5.f(a_)
        put(F5, 'hat_crest', 'rim', thickness=0.006)
    return out


# =========================================================================== SMALL (beads, tassel, pouch)
@base('beads')
def beads(ctx, P, rnd):
    """A loop of faceted beads (prayer beads) hanging from the socket, with an optional bow and two tassels."""
    S = ctx.socket
    bo = P.get('bone_override')
    R = float(P.get('radius', 0.08))
    cnt = int(P.get('count', 18))
    r = float(P.get('bead', 0.011))
    z = S.z + float(P.get('z', 0.0))
    cy = float(P.get('y', 0.0))
    plane = P.get('plane', 'xz')
    F = Fold(ctx, jitter=0.0005, tri=0.4)
    for i in range(cnt):
        a = 2 * math.pi * i / cnt + math.pi / 2
        if plane == 'xz':                         # hanging in front, facing the viewer
            c = (R * math.cos(a), cy, z + R * math.sin(a) * 1.15)
        else:
            c = (R * math.cos(a), cy + R * math.sin(a), z)
        bead(F, c, r * (1.25 if i % 6 == 0 else 1.0), n=8)
    zb = z - R * 1.15
    # the knot / bow under the ring with two tassels
    F2 = Fold(ctx, jitter=0.0005, tri=0.3)
    fold_bow(F2, (0.0, cy, zb - r * 2), r * 1.4, tails=0)
    for sgn in (-1, 1):
        tassel(F2, (sgn * 0.016, cy - 0.004, zb - r * 3.0), 0.009, float(P.get('tassel', 0.075)), n=8)
    ob = F.done('beads', [sheet(ctx, P, 'bead'), seam(ctx)], closed=False, rim=False)
    F2.done('beads_tassel', [sheet(ctx, P, 'tassel'), seam(ctx)], closed=False, rim=False)
    if ob and bo:
        ob['pc_bone'] = bo
    return ob


@base('tassel')
def tassel_base(ctx, P, rnd):
    """A hanging ornament: a cord loop with a double-coin knot, a faceted bead, a fringed tassel."""
    S = ctx.socket
    bo = P.get('bone_override')
    cy = float(P.get('y', 0.0))
    z = S.z + float(P.get('z', 0.0))
    F = Fold(ctx, jitter=0.0004, tri=0.3)
    loop_cord(F, (0.0, cy, z + 0.20 * float(P.get('sz', 1.0))), 0.020, 0.052 * float(P.get('sz', 1.0)), r=0.0045, n=12)
    kz = z + 0.10 * float(P.get('sz', 1.0))
    for sgn in (-1, 1):
        loop_cord(F, (sgn * 0.030, cy, kz), 0.026, 0.017, r=0.0045, n=10)
    bead(F, (0.0, cy, z + 0.035 * float(P.get('sz', 1.0))), 0.017, n=8)
    tassel(F, (0.0, cy, z + 0.012), 0.016, 0.16 * float(P.get('sz', 1.0)), n=12)
    ob = F.done('tassel', [sheet(ctx, P, 'cord'), seam(ctx)], closed=False, rim=False)
    if ob and bo:
        ob['pc_bone'] = bo
    return ob


@base('pouch')
def pouch(ctx, P, rnd):
    """A folded pouch: a box with a front flap, a clasp tab and two belt loops."""
    S = ctx.socket
    bo = P.get('bone_override')
    w, d, h = float(P.get('w', 0.10)), float(P.get('d', 0.05)), float(P.get('h', 0.10))
    cx, cy, cz = float(P.get('x', 0.0)), float(P.get('y', 0.0)), S.z + float(P.get('z', 0.0))
    F = Fold(ctx, jitter=0.0012, tri=0.2)
    # body: a box, front panel slightly bellied
    p = {}
    for nm, (x, y, z_) in {'a': (-w / 2, -d / 2, 0), 'b': (w / 2, -d / 2, 0), 'c': (w / 2, d / 2, 0), 'd': (-w / 2, d / 2, 0),
                           'e': (-w / 2 * 0.92, -d / 2 * 0.9, h), 'f': (w / 2 * 0.92, -d / 2 * 0.9, h),
                           'g': (w / 2 * 0.92, d / 2 * 0.9, h), 'i': (-w / 2 * 0.92, d / 2 * 0.9, h)}.items():
        p[nm] = F.v((cx + x, cy + y, cz - h / 2 + z_))
    for f_ in (('a', 'b', 'f', 'e'), ('b', 'c', 'g', 'f'), ('c', 'd', 'i', 'g'), ('d', 'a', 'e', 'i'), ('d', 'c', 'b', 'a'), ('e', 'f', 'g', 'i')):
        F.f([p[k] for k in f_])
    ob = F.done('pouch_body', [sheet(ctx, P, 'body'), seam(ctx)], closed=True, rim=False)
    F2 = Fold(ctx, jitter=0.001, tri=0.3)
    # flap: folds over the top and hangs down the front, pointed
    top_y0, top_y1 = cy + d / 2 * 0.9, cy - d / 2 * 0.9 - 0.006
    zt = cz + h / 2
    fz = float(P.get('flap', 0.62)) * h
    pts = [F2.v((cx - w / 2 * 0.96, top_y0, zt + 0.004)), F2.v((cx + w / 2 * 0.96, top_y0, zt + 0.004)),
           F2.v((cx + w / 2 * 0.96, top_y1, zt + 0.004)), F2.v((cx + w / 2 * 0.98, top_y1 - 0.008, zt - fz * 0.7)),
           F2.v((cx, top_y1 - 0.010, zt - fz)), F2.v((cx - w / 2 * 0.98, top_y1 - 0.008, zt - fz * 0.7)), F2.v((cx - w / 2 * 0.96, top_y1, zt + 0.004))]
    F2.f(pts)
    tab = [F2.v((cx - w * 0.10, top_y1 - 0.011, zt - fz * 0.95)), F2.v((cx + w * 0.10, top_y1 - 0.011, zt - fz * 0.95)),
           F2.v((cx + w * 0.10, top_y1 - 0.011, zt - fz * 0.55)), F2.v((cx - w * 0.10, top_y1 - 0.011, zt - fz * 0.55))]
    F2.f(tab[::-1])
    F2.done('pouch_flap', [sheet(ctx, P, 'flap'), seam(ctx)], thickness=0.004)
    F3 = Fold(ctx, jitter=0.0006, tri=0.2)
    for sgn in (-1, 1):
        ribbon(F3, [(cx + sgn * w * 0.30, cy + d / 2 * 0.9, zt - 0.02), (cx + sgn * w * 0.30, cy + d / 2 * 0.9 + 0.02, zt + 0.04),
                    (cx + sgn * w * 0.30, cy + d / 2 * 0.9 + 0.006, zt + 0.07)], w * 0.14, hint=(1, 0, 0))
    F3.done('pouch_loops', [sheet(ctx, P, 'loop'), seam(ctx)], thickness=0.004)
    if ob and bo:
        ob['pc_bone'] = bo
    return ob


# =========================================================================== registration from library/paper-parts.json
def register(path=PARTS_FILE):
    """Register every entry of library/paper-parts.json as a part of part_registry; returns the ids."""
    import part_registry as reg
    if not os.path.exists(path):
        return []
    done = []
    for pid, e in json.load(open(path)).items():
        if pid.startswith('_') or not isinstance(e, dict):
            continue
        fn = BASES[e['base']]
        socks = e['sockets'] if isinstance(e['sockets'], list) else [e['sockets']]
        defaults = dict(e.get('params', {}))
        defaults['palette'] = e.get('palette', {})
        if e.get('bone_override'):
            defaults['bone_override'] = e['bone_override']

        def _make(fn=fn, e=e):
            def _built(ctx, P, rnd):
                ctx.dx, ctx.dy = float(P.get('dx', 0.0)), float(P.get('dy', 0.0))
                try:
                    return fn(ctx, P, rnd)
                finally:
                    ctx.dx = ctx.dy = 0.0
            _built.__doc__ = e.get('label', e['base'])
            return _built
        bind = e.get('bind') or {}
        reg.part(pid, slot=e['slot'], socket=socks, bone=e.get('bone'), bones=bind.get('bones'), rigid=bind.get('rigid', True),
                 size=tuple(e.get('size', (0.85, 1.2))), layer=e.get('layer'),
                 material=next(iter(e.get('palette', {}).values()), 'washi_natural') if isinstance(
                     next(iter(e.get('palette', {}).values()), 'washi_natural'), str) else 'washi_natural',
                 tags=('fold',), **defaults)(_make())
        done.append(pid)
    return done
