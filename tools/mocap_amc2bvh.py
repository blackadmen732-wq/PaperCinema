#!/usr/bin/env python3
"""ASF/AMC -> BVH with Mixamo bone names: a TEST FIXTURE for tools/mocap_bvh.py (docs/GAME-STANDARD.md).

    python3 tools/mocap_amc2bvh.py assets/mocap/cmu/02_09.amc --out output/mocap/02_09-mixamo.bvh [--rig mixamo|unreal]

No licence-clean standard-humanoid file could be downloaded in the build container, so the bridge is proven by a
ROUND TRIP: the CMU swordplay, written as a BVH with the standard names, must come back through mocap_bvh.py as the
same channels as the direct mocap_cmu.py path. This is plumbing proof, not a compatibility proof: a real Mixamo /
Quaternius export still has to be imported and checked (the skill says the same). Output stays in output/ (not committed).
"""
import argparse
import math
import os
import sys

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mocap_cmu as cmu  # noqa: E402

NAMES = {
    'mixamo': {'root': 'mixamorig:Hips', 'lowerback': 'mixamorig:Spine', 'upperback': 'mixamorig:Spine1',
               'thorax': 'mixamorig:Spine2', 'lowerneck': 'mixamorig:Neck', 'head': 'mixamorig:Head',
               'lclavicle': 'mixamorig:LeftShoulder', 'lhumerus': 'mixamorig:LeftArm', 'lradius': 'mixamorig:LeftForeArm',
               'lwrist': 'mixamorig:LeftHand', 'lhand': 'mixamorig:LeftHandMiddle1', 'rclavicle': 'mixamorig:RightShoulder', 'rhumerus': 'mixamorig:RightArm',
               'rradius': 'mixamorig:RightForeArm', 'rwrist': 'mixamorig:RightHand', 'rhand': 'mixamorig:RightHandMiddle1', 'lfemur': 'mixamorig:LeftUpLeg',
               'ltibia': 'mixamorig:LeftLeg', 'lfoot': 'mixamorig:LeftFoot', 'ltoes': 'mixamorig:LeftToeBase',
               'rfemur': 'mixamorig:RightUpLeg', 'rtibia': 'mixamorig:RightLeg', 'rfoot': 'mixamorig:RightFoot',
               'rtoes': 'mixamorig:RightToeBase'},
    'unreal': {'root': 'pelvis', 'lowerback': 'spine_01', 'upperback': 'spine_02', 'thorax': 'spine_03',
               'lowerneck': 'neck_01', 'head': 'head', 'lclavicle': 'clavicle_l', 'lhumerus': 'upperarm_l',
               'lradius': 'lowerarm_l', 'lwrist': 'hand_l', 'lhand': 'middle_01_l', 'rclavicle': 'clavicle_r', 'rhumerus': 'upperarm_r',
               'rradius': 'lowerarm_r', 'rwrist': 'hand_r', 'rhand': 'middle_01_r', 'lfemur': 'thigh_l', 'ltibia': 'calf_l', 'lfoot': 'foot_l',
               'ltoes': 'ball_l', 'rfemur': 'thigh_r', 'rtibia': 'calf_r', 'rfoot': 'foot_r', 'rtoes': 'ball_r'}}


def euler_zxy(R):
    """R = Rz(a) @ Rx(b) @ Ry(c) -> degrees (a, b, c)."""
    b = math.asin(max(-1.0, min(1.0, R[2, 1])))
    if abs(R[2, 1]) < 0.99999:
        a = math.atan2(-R[0, 1], R[1, 1])
        c = math.atan2(-R[2, 0], R[2, 2])
    else:
        a, c = math.atan2(R[1, 0], R[0, 0]), 0.0
    return [math.degrees(a), math.degrees(b), math.degrees(c)]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('amc')
    ap.add_argument('--out', required=True)
    ap.add_argument('--rig', default='mixamo', choices=list(NAMES))
    ap.add_argument('--start', type=float, default=0.0)
    ap.add_argument('--end', type=float)
    ap.add_argument('--src-fps', type=int, default=120)
    a = ap.parse_args()
    bones = cmu.read_asf(os.path.join(os.path.dirname(a.amc), '02.asf'))
    frames = cmu.read_amc(a.amc)
    i0 = int(a.start * a.src_fps)
    i1 = len(frames) if a.end is None else min(len(frames), int(a.end * a.src_fps))
    names = NAMES[a.rig]
    nm = lambda b: names.get(b, 'x_' + b)
    kids = {}
    for b, d in bones.items():
        if 'parent' in d:
            kids.setdefault(d['parent'], []).append(b)
    order = []

    def walk(b):
        order.append(b)
        for k in kids.get(b, []):
            walk(k)
    walk('root')
    out = ['HIERARCHY']

    def emit(b, depth, parent_vec):
        pad = '  ' * depth
        out.append(f'{pad}{"ROOT" if b == "root" else "JOINT"} {nm(b)}')
        out.append(pad + '{')
        out.append(f'{pad}  OFFSET {parent_vec[0]:.6f} {parent_vec[1]:.6f} {parent_vec[2]:.6f}')
        out.append(f'{pad}  CHANNELS ' + ('6 Xposition Yposition Zposition Zrotation Xrotation Yrotation' if b == 'root'
                                          else '3 Zrotation Xrotation Yrotation'))
        vec = bones[b]['direction'] * bones[b]['length']
        if kids.get(b):
            for k in kids[b]:
                emit(k, depth + 1, vec)
        else:
            out.append(f'{pad}  End Site')
            out.append(pad + '  {')
            out.append(f'{pad}    OFFSET {vec[0]:.6f} {vec[1]:.6f} {vec[2]:.6f}')
            out.append(pad + '  }')
        out.append(pad + '}')
    emit('root', 0, np.zeros(3))
    out += ['MOTION', f'Frames: {i1 - i0}', f'Frame Time: {1.0 / a.src_fps:.8f}']
    for fi in range(i0, i1):
        pos, rots = cmu.forward(bones, frames[fi])
        row = []
        for b in order:
            if b == 'root':
                row += [float(x) for x in pos['root'][0]] + euler_zxy(rots['root'])
            else:
                row += euler_zxy(rots[bones[b]['parent']].T @ rots[b])
        out.append(' '.join(f'{v:.5f}' for v in row))
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    open(a.out, 'w').write('\n'.join(out) + '\n')
    print('wrote', a.out, i1 - i0, 'frames', len(order), 'joints')


if __name__ == '__main__':
    main()
