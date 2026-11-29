"""FACE MOUNT: the authored mount frame of a face variant, in the face's own mesh space (pure python, no Blender).

A mount is four landmarks in the board's normalised plate space (x -1..1 across, y 0..1 down): the brow centre, the two
temples (the outline at the brow row) and the chin (the outline at x = 0, lowest). The head owns the matching socket
(blender/character/face_plate.py: measure_head): a joint, a local frame and the four target points. Placement is
    part_world = joint_world @ socket_local @ inverse(mesh_mount_local)
so every face variant puts its own brow, temples and chin on the head's, and swapping one face for another moves none of
them. Bounding-box placement is only the fallback for a face with no landmarks.
"""


def _hits_row(poly, y):
    xs = []
    n = len(poly)
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        if (ya <= y < yb) or (yb <= y < ya):
            xs.append(xa + (y - ya) / (yb - ya) * (xb - xa))
    return xs


def _chin(poly):
    """The outline's lowest point on the centre line (x = 0): the bottom of the plate where it is cut by the mirror."""
    best = None
    n = len(poly)
    for i in range(n):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % n]
        if (xa <= 0.0 <= xb) or (xb <= 0.0 <= xa):
            t = 0.0 if xa == xb else (0.0 - xa) / (xb - xa)
            y = ya + t * (yb - ya)
            if best is None or y > best:
                best = y
    return best if best is not None else max(p[1] for p in poly)


def mount_of(e):
    """The mount of a face entry of library/faces.json: its own `mount` if authored, else derived from the outline and
    the landmarks. Returns {brow, temple_l, temple_r, chin} as (x, y) in plate space."""
    if e.get('mount'):
        return {k: tuple(v) for k, v in e['mount'].items()}
    poly = [tuple(p) for p in e['outline']]
    lm = dict(e.get('landmarks') or {})
    lm.update(e.get('landmarks_override') or {})
    yb = lm['eye'] - 0.07 if 'eye' in lm else 0.30
    xs = _hits_row(poly, yb)
    xl, xr = (min(xs), max(xs)) if len(xs) >= 2 else (-0.9, 0.9)
    return {'brow': (0.0, yb), 'temple_l': (xl, yb), 'temple_r': (xr, yb), 'chin': (0.0, _chin(poly))}
