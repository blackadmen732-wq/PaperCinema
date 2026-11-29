"""ONE WIND for every system (docs/WIND.md).

The film (or a set) carries  "wind": {"to": [x, z], "strength": m/s^2, "gust": 0..1, "seed": n}  in FILM coordinates
(x right, z toward the camera side; Blender y = -z). `wind_at(x, z, t)` is the push at a film-ground point and time
(seconds); at the origin it is exactly the function blender/character/cloth_springs.py uses for cloth tips, so cloth,
pines, banners, water and rain all breathe on one clock. Gust fronts TRAVEL along the wind (`front` m/s), so a gust
reaches the pines at the back of the beach after the sleeves at the front.

Pure python (math only): importable by Blender scripts, tests and node-free tools.
"""
import math

DEFAULT = {'to': [0.0, -1.0], 'strength': 3.0, 'gust': 0.5, 'seed': 0, 'front': 7.0}
_W = dict(DEFAULT)


def set_wind(W):
    """Install the film / set wind block as the default for wind_at()."""
    global _W
    _W = dict(DEFAULT, **(W or {}))
    return _W


def direction(W=None):
    W = W or _W
    x, z = float(W['to'][0]), float(W['to'][1])
    n = math.hypot(x, z) or 1.0
    return x / n, z / n


def wind_at(x, z, t, W=None):
    """Wind push (film x, film z) in m/s^2 at ground point (x, z), time t seconds."""
    W = W or _W
    dx, dz = direction(W)
    g = float(W.get('gust', 0.5))
    ph = float(W.get('seed', 0)) * 1.7
    te = t - (x * dx + z * dz) / float(W.get('front', 7.0)) if W.get('front', 7.0) else t   # gust front travel
    gust = 0.55 + 0.45 * math.sin(2 * math.pi * te / 4.3 + ph) * math.sin(2 * math.pi * te / 1.7 + 0.6 * ph)
    flutter = 0.12 * math.sin(2 * math.pi * te * 5.3 + ph) + 0.08 * math.sin(2 * math.pi * te * 8.9 + 2 * ph)
    side = 0.25 * math.sin(2 * math.pi * te / 2.9 + ph)
    k = float(W.get('strength', 3.0))
    m = (1 - g) + g * gust + flutter
    return ((dx * m - dz * side) * k, (dz * m + dx * side) * k)


def to_blender(v):
    """Film (x, z) vector -> Blender world (x, y)."""
    return (v[0], -v[1])


class Spring:
    """A damped oscillator driven by the wind: a pine's lean. State is a 2-vector (film x, z) in radians."""
    def __init__(self, freq=0.45, zeta=0.18, gain=0.0075, max_deg=7.0):
        self.w, self.z, self.gain, self.max = 2 * math.pi * freq, zeta, gain, math.radians(max_deg)
        self.p = [0.0, 0.0]
        self.v = [0.0, 0.0]

    def step(self, force, dt, sub=4):
        h = dt / sub
        for _ in range(sub):
            for i in (0, 1):
                a = self.w * self.w * (force[i] * self.gain - self.p[i]) - 2 * self.z * self.w * self.v[i]
                self.v[i] += a * h
                self.p[i] += self.v[i] * h
        n = math.hypot(*self.p)
        if n > self.max:
            self.p = [c * self.max / n for c in self.p]
        return tuple(self.p)


def apply_pine_sway(scene, W, fps=24, frames=(1, 240)):
    """Key every kit `pine` (root empty with kind 'pine', children `_trunk` + `_needles`) swaying in the wind:
    the trunk leans as a slow spring (0.45 Hz), the needle pads add a quicker spring (1.3 Hz) on top, each pine
    driven by wind_at() at ITS OWN position (gust fronts arrive in turn). Amplitude grows with height. Returns the
    number of pines keyed."""
    import bpy
    from mathutils import Vector, Quaternion
    set_wind(W)
    n = 0
    for root in [o for o in scene.objects if o.type == 'EMPTY' and o.get('kit') == 'pine']:
        kids = {c.name.rsplit('_', 1)[-1]: c for c in root.children}
        trunk, needles = kids.get('trunk'), kids.get('needles')
        if not trunk or not needles:
            continue
        wp = root.matrix_world.translation
        fx, fz = wp.x, -wp.y                                    # film coordinates
        h = max(trunk.dimensions.z, 3.0)
        s = h / 7.0
        slow, quick = Spring(0.45, 0.18, 0.016 * s, 9.0), Spring(1.3, 0.12, 0.005 * s, 4.0)
        inv = root.matrix_world.to_quaternion().inverted()
        for ob in (trunk, needles):
            ob.rotation_mode = 'QUATERNION'
        for f in range(frames[0], frames[1] + 1):
            t = (f - frames[0]) / fps
            F = wind_at(fx, fz, t)
            a = slow.step(F, 1.0 / fps)
            b = quick.step(F, 1.0 / fps)
            for ob, ang in ((trunk, a), (needles, (a[0] + b[0], a[1] + b[1]))):
                bw = Vector((ang[0], -ang[1], 0.0))             # lean vector in Blender world (x, y)
                axis = Vector((0, 0, 1)).cross(bw)              # +Z rotated toward the lean direction
                mag = bw.length
                q = Quaternion(axis.normalized(), mag) if mag > 1e-9 else Quaternion((1, 0, 0, 0))
                ob.rotation_quaternion = inv @ q @ root.matrix_world.to_quaternion()
                ob.keyframe_insert('rotation_quaternion', frame=f)
        n += 1
    return n
