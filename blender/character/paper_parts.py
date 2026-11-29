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
        # braid: a row of low ridges across the top (one flat sheet cannot read as straw)
        for k in range(int(P.get('ridges', 9))):
            y = lerp(0.062, -L + 0.095, k / max(int(P.get('ridges', 9)) - 1, 1))
            pipe(F, [(-W * 0.42, y, zs + 0.001), (-W * 0.15, y + 0.004, zs + 0.0035), (W * 0.15, y - 0.004, zs + 0.0035),
                     (W * 0.42, y, zs + 0.001)], 0.0045, n=4, lump=0.25)
        F.done('waraji_sole', sole_mat, closed=True, rim=False)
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
        F3 = Fold(ctx, jitter=0.0003, tri=0.2)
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
            pipe(F3, [on(ta, -1), on(tb, 1)], float(lc.get('r', 0.0032)), n=4)
            pipe(F3, [on(ta, 1), on(tb, -1)], float(lc.get('r', 0.0032)), n=4)
        put(F3, 'wrap_lacing', [sheet(ctx, P, 'lacing'), seam(ctx)], closed=True, rim=False)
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
        reg.part(pid, slot=e['slot'], socket=socks, bone=e.get('bone'), bones=None, rigid=True,
                 size=tuple(e.get('size', (0.85, 1.2))), layer=e.get('layer'),
                 material=next(iter(e.get('palette', {}).values()), 'washi_natural') if isinstance(
                     next(iter(e.get('palette', {}).values()), 'washi_natural'), str) else 'washi_natural',
                 tags=('fold',), **defaults)(_make())
        done.append(pid)
    return done
