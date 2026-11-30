#!/usr/bin/env python3
"""BVH (standard humanoid) -> Paper Cinema motion: the same import as tools/mocap_cmu.py, a different reader.

    python3 tools/mocap_bvh.py clip.bvh --out library/mocap/walk.json [--rig mixamo|unreal|rigify|auto]
                               [--up y|z] [--start s] [--end s] [--fps 24] [--mirror]

A BVH from Mixamo, Rigify, an Unreal-mannequin export or the Quaternius / 100STYLE libraries (the names are in
library/humanoid-bonemap.json, documented in docs/GAME-STANDARD.md) is read, run through forward kinematics to
joint POSITIONS, laid into the 33 landmark slots tools/mocap.py solves (exactly as tools/mocap_cmu.py does for
ASF/AMC), anti-aliased, then handed to the SAME mocap.solve + mocap.post. There is no second solver: everything
after the landmarks (the channels, the contacts, the footslide / gait / motion checks) is shared.

BVH rotations compose in the order the CHANNELS line lists them: R = R(c1) @ R(c2) @ R(c3).
Left and right come from the NAMES (LeftArm / upperarm_l / upper_arm.L), never from the position. Units are
whatever the file uses (cm for Mixamo): solve() rescales by the measured leg.
"""
import argparse
import json
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mocap                  # noqa: E402  the proven solver
import mocap_cmu as cmu       # noqa: E402  the shared anti-alias step

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BONEMAP = os.path.join(REPO, 'library', 'humanoid-bonemap.json')
CORE = ['hips', 'torso', 'neck', 'head', 'lS', 'lE', 'lH', 'rS', 'rE', 'rH', 'lthigh', 'lshin', 'lfoot', 'rthigh',
        'rshin', 'rfoot']


def _rot(axis, a):
    c, s = math.cos(a), math.sin(a)
    if axis == 'X':
        return np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
    if axis == 'Y':
        return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])


# ----------------------------------------------------------------------------------------------- reader
def read_bvh(path):
    """-> dict(joints=[{name,parent,offset,channels,end}], data=(frames, channels) array, dt)."""
    tok = open(path, errors='replace').read().split()
    i, joints, stack, in_end = 0, [], [], False
    while i < len(tok):
        t = tok[i]
        if t in ('ROOT', 'JOINT'):
            joints.append(dict(name=tok[i + 1], parent=stack[-1] if stack else None, offset=None, channels=[], end=None))
            i += 2
        elif t == 'End':                       # End Site
            in_end = True
            i += 2
        elif t == '{':
            if not in_end:
                stack.append(len(joints) - 1)
            i += 1
        elif t == '}':
            if in_end:
                in_end = False
            else:
                stack.pop()
            i += 1
        elif t == 'OFFSET':
            v = np.array([float(x) for x in tok[i + 1:i + 4]])
            if in_end:
                joints[stack[-1]]['end'] = v
            else:
                joints[-1]['offset'] = v
            i += 4
        elif t == 'CHANNELS':
            n = int(tok[i + 1])
            joints[-1]['channels'] = tok[i + 2:i + 2 + n]
            i += 2 + n
        elif t == 'MOTION':
            break
        else:
            i += 1
    j = tok.index('MOTION')
    nf = int(tok[j + 2])
    dt = float(tok[j + 5])
    flat = np.array(tok[j + 6:], dtype=float)
    nch = sum(len(q['channels']) for q in joints)
    data = flat[:nf * nch].reshape(nf, nch)
    return dict(joints=joints, data=data, dt=dt)


def forward(bvh, frame):
    """world position and global rotation of every joint for one frame row."""
    pos, rots, k = [], [], 0
    for q in bvh['joints']:
        p = np.array(q['offset'], dtype=float)
        R = np.eye(3)
        for ch in q['channels']:
            v = frame[k]
            k += 1
            if ch.endswith('position'):
                p = p + v * np.eye(3)['XYZ'.index(ch[0])]
            else:
                R = R @ _rot(ch[0], math.radians(v))
        if q['parent'] is None:
            pos.append(p)
            rots.append(R)
        else:
            pp, pR = pos[q['parent']], rots[q['parent']]
            pos.append(pp + pR @ p)
            rots.append(pR @ R)
    return pos, rots


# ------------------------------------------------------------------------------------- name -> our joint
def normalise(n):
    n = n.replace('mixamorig_', 'mixamorig:')
    return n


def resolve(bvh, rig='auto'):
    maps = json.load(open(BONEMAP))['maps']
    names = [normalise(q['name']) for q in bvh['joints']]
    best, best_n = None, -1
    for r, m in maps.items():
        if rig not in ('auto', r):
            continue
        n = sum(1 for k in m if k in names)
        if n > best_n:
            best, best_n = r, n
    m = maps[best]
    got = {}                                   # our joint -> joint index (first full-weight match)
    for idx, nm in enumerate(names):
        tgt = m.get(nm)
        if tgt is None:
            continue
        if isinstance(tgt, list):
            continue                           # blended extras (Spine2/spine_03): folded into `upper` by the solver
        got.setdefault(tgt, idx)
    missing = [c for c in CORE if c not in got]
    if missing:
        raise SystemExit(f'{best}: missing core joints {missing}. Found {sorted(got)}. '
                         f'Pass --rig, or add the names to library/humanoid-bonemap.json.')
    return best, got


def landmarks(bvh, got, pos, rots):
    """33 MediaPipe slots from the joint positions (the same layout tools/mocap_cmu.landmarks fills)."""
    P = np.zeros((33, 3))
    at = lambda j: pos[got[j]]
    P[mocap.LSH], P[mocap.RSH] = at('lS'), at('rS')
    P[mocap.LEL], P[mocap.REL] = at('lE'), at('rE')
    P[mocap.LWR], P[mocap.RWR] = at('lH'), at('rH')
    for h, ids in (('lH', (mocap.LPI, mocap.LIN)), ('rH', (mocap.RPI, mocap.RIN))):
        tip = _end_of(bvh, got[h], pos, rots)
        for i in ids:
            P[i] = tip
    P[mocap.LHIP], P[mocap.RHIP] = at('lthigh'), at('rthigh')
    P[mocap.LKN], P[mocap.RKN] = at('lshin'), at('rshin')
    P[mocap.LAN], P[mocap.RAN] = at('lfoot'), at('rfoot')
    for s, an, to, he in (('l', mocap.LAN, mocap.LTO, mocap.LHE), ('r', mocap.RAN, mocap.RTO, mocap.RHE)):
        P[to] = at(s + 'toe') if (s + 'toe') in got else _end_of(bvh, got[s + 'foot'], pos, rots)
        P[he] = P[an] - (P[to] - P[an]) * 0.45
    head_b = at('head')
    head_t = _end_of(bvh, got['head'], pos, rots)
    P[mocap.NOSE] = head_t
    ear = rots[got['head']] @ np.array([1.0, 0.0, 0.0])      # the head's own left/right axis (carries the head roll)
    side = P[mocap.LSH] - P[mocap.RSH]                         # ... with its sign taken from the names' left and right
    if np.dot(ear, side) < 0:
        ear = -ear
    half = 0.35 * np.linalg.norm(head_t - head_b)
    P[mocap.LEAR], P[mocap.REAR] = head_b + ear * half, head_b - ear * half
    for i in (1, 2, 3, 4, 5, 6, 9, 10):
        P[i] = head_t
    return P


def _end_of(bvh, idx, pos, rots):
    """The far end of a joint: its End Site, else its first child, else extend the bone from its parent."""
    q = bvh['joints'][idx]
    if q['end'] is not None:
        return pos[idx] + rots[idx] @ q['end']
    for k, c in enumerate(bvh['joints']):
        if c['parent'] == idx:
            return pos[k]
    par = q['parent']
    return pos[idx] + (pos[idx] - pos[par]) if par is not None else pos[idx]


# ------------------------------------------------------------------------------------------------ convert
def convert(path, rig='auto', up='y', fps_out=24, start=0.0, end=None, mirror=False):
    bvh = read_bvh(path)
    rig, got = resolve(bvh, rig)
    src_fps = 1.0 / bvh['dt']
    n = len(bvh['data'])
    i0 = int(start * src_fps)
    i1 = n if end is None else min(n, int(end * src_fps))
    step = max(1, round(src_fps / fps_out))
    picked = list(range(i0, i1, step))
    if len(picked) < 2:
        raise SystemExit(f'only {len(picked)} frames in that range')
    Pf = np.zeros((i1 - i0, 33, 3))
    for k, fi in enumerate(range(i0, i1)):
        pos, rots = forward(bvh, bvh['data'][fi])
        Pf[k] = landmarks(bvh, got, pos, rots)
    Pf = cmu.smooth_decimate(Pf, step)
    P = Pf[[fi - i0 for fi in picked]]
    if up == 'z':                                    # Z-up, -Y forward (Blender / Unreal exports) -> Y-up, +Z forward
        P = np.stack([P[..., 0], P[..., 2], -P[..., 1]], axis=-1)
    P = P * np.array([-1.0, 1.0, -1.0])              # Y-up, +Z forward (CMU, Mixamo) -> ours: -Z forward, left stays left
    if mirror:
        P[:, :, 0] *= -1.0
        P = mocap.swap(P, [(mocap.LSH, mocap.RSH), (mocap.LEL, mocap.REL), (mocap.LWR, mocap.RWR),
                           (mocap.LHIP, mocap.RHIP), (mocap.LKN, mocap.RKN), (mocap.LAN, mocap.RAN),
                           (mocap.LHE, mocap.RHE), (mocap.LTO, mocap.RTO), (mocap.LEAR, mocap.REAR)])
    pelvis = 0.5 * (P[:, mocap.LHIP] + P[:, mocap.RHIP])
    P = P - pelvis[:, None, :]
    t = np.arange(len(picked), dtype=float) / fps_out
    return t, P, pelvis, rig, src_fps


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('bvh')
    ap.add_argument('--out')
    ap.add_argument('--rig', default='auto', choices=['auto', 'mixamo', 'unreal', 'rigify', 'cgspeed'])
    ap.add_argument('--up', default='y', choices=['y', 'z'])
    ap.add_argument('--fps', type=int, default=24)
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--end', type=float)
    ap.add_argument('--mirror', action='store_true')
    ap.add_argument('--smooth', type=float, default=0.25)
    ap.add_argument('--source', default='', help='where the file came from + its licence (recorded in the clip)')
    ap.add_argument('--inspect', action='store_true')
    a = ap.parse_args()
    t, P, pelvis, rig, src_fps = convert(a.bvh, a.rig, a.up, a.fps, a.start, a.end, a.mirror)
    thigh = np.linalg.norm(P[:, mocap.LHIP] - P[:, mocap.LKN], axis=1)
    up = (0.5 * (P[:, mocap.LSH] + P[:, mocap.RSH]) - 0.5 * (P[:, mocap.LAN] + P[:, mocap.RAN]))[:, 1]
    print(f'rig {rig}: {len(t)} frames at {a.fps} fps = {t[-1]:.1f}s (source {src_fps:.0f} fps); thigh {thigh.mean():.3f} '
          f'wobble {thigh.std():.5f}; shoulders above ankles {up.mean():.3f}')
    if a.inspect:
        return
    ch, contacts, scale = mocap.solve(t, P, pelvis, {})
    ch = mocap.post(ch, t, window_s=float(a.smooth))
    keys = [{'t': round(float(t[i]), 3), **{k: round(float(v[i]), 3) for k, v in ch.items()}} for i in range(len(t))]
    out = a.out or os.path.join(REPO, 'library', 'mocap', os.path.splitext(os.path.basename(a.bvh))[0] + '.json')
    doc = {'_about': 'Retargeted from a standard-humanoid BVH by tools/mocap_bvh.py (names: library/humanoid-bonemap.json).',
           'source': {'file': os.path.basename(a.bvh), 'rig': rig, 'src_fps': round(src_fps, 2), 'credit': a.source,
                      'bonemap': 'library/humanoid-bonemap.json'},
           'fps': a.fps, 'duration': round(float(t[-1]), 3), 'scale': round(float(scale), 3), 'facing': 'auto',
           'channels': sorted(ch), 'keys': keys,
           'contacts': {k: (v.tolist() if hasattr(v, 'tolist') else v) for k, v in contacts.items()}
           if isinstance(contacts, dict) else (contacts.tolist() if hasattr(contacts, 'tolist') else contacts)}
    os.makedirs(os.path.dirname(os.path.abspath(out)), exist_ok=True)
    json.dump(doc, open(out, 'w'), indent=1)
    print(f'wrote {out} ({len(keys)} keys, scale {scale:.3f})')


if __name__ == '__main__':
    main()
