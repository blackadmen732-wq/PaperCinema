"""CHECK_MOTION: does the RENDERED character do what the engine's skeleton did? No render needed.

  B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
  node tools/timeline.mjs film/sword-mocap.json
  nice $B -b -P blender/film_modular.py -- --film sword-mocap --check-motion
        [--freeze-frames 17,60,184] [--step 1] [--report output/sword-mocap.motion-check.json]

It runs INSIDE blender/film_modular.py (the --check-motion flag hands over to run() below right after
the cast, the swords, the camera and bake() exist), so it measures the film path itself and not a
copy of it. A copy is how the body-freeze bug lived for weeks: every review tool rendered one frame
at a time, and the bug only exists when Blender changes frame.

Three measurements, all on the EVALUATED scene - the deform armature and the deformed mesh, which is
what a render sees - never on the joint empties and never on the pose that was asked for:

  FREEZE   one frame baked and evaluated ALONE, against the same frame evaluated INSIDE a baked range
           that Blender steps through. Every vertex of every part must land in the same place.
           (Before the fix: 76 cm on the kimono, 128 cm on a sleeve - the skinned parts never moved.)
  FOLLOW   every deform bone against the engine's bone in the canonical timeline, every frame; the
           left and right hand against the sword's grip points; and how far a planted foot slides.
           (Before: left hand 37-43 cm off its grip, feet sliding 1.6-2.3 m, against 2-3 cm and
           ~0.2 m in the engine. The rig was solving its own, older, pose.)
  FRAMING  the tallest figure's height as a share of the frame, per shot, from the deformed mesh
           through the film's own camera. Reported here; tools/framing_check.mjs is the gate.

Exit 1 when FREEZE or FOLLOW fails. Tolerances are millimetres because both are exact by construction:
anything above them is a real fault, not noise.
"""
import json
import os
import statistics as st

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

FREEZE_TOL = 0.001          # 1 mm: the same frame, alone vs inside a range
FOLLOW_TOL = 0.005          # 5 mm: deform bone vs the engine's bone (0 expected; the stretch is the slack)
GRIP_SLACK = 0.005          # the rendered hand may be at most 5 mm further from its grip than the engine's


def _meshes(rig):
    return [o for o in rig.coll.objects if o.type == 'MESH']


def _snapshot(rigs):
    dg = bpy.context.evaluated_depsgraph_get()
    out = {}
    for aid, rig in rigs.items():
        for ob in _meshes(rig):
            ev = ob.evaluated_get(dg)
            me = ev.to_mesh()
            mw = ev.matrix_world
            out[(aid, ob.name)] = [mw @ v.co for v in me.vertices]
            ev.to_mesh_clear()
    return out


def _kind(ob):
    return 'rigid' if str(ob.get('pc_bind', 'rigid')) == 'rigid' else 'skinned'


def _bone_heads(rig):
    """World position of every deform bone's head, from the EVALUATED armature."""
    dg = bpy.context.evaluated_depsgraph_get()
    ev = rig.rig.evaluated_get(dg)
    mw = ev.matrix_world
    return {b.name: mw @ b.head for b in ev.pose.bones}


def run(G):
    """G = film_modular's globals. Returns the process exit code."""
    TL, FRAMES, rigs, swords = G['TL'], G['FRAMES'], G['rigs'], G['swords']
    bake, clear_bake, arg, v3, q3 = G['bake'], G['clear_bake'], G['arg'], G['v3'], G['q3']
    MB, sc, cam = G['MB'], G['sc'], G['cam']
    f0, f1 = G['f0'], G['f1']
    BI = G['BONE_INDEX']
    step = int(arg('step', 1))
    res = arg('res', '360x640').split('x')
    sc.render.resolution_x, sc.render.resolution_y = int(res[0]), int(res[1])
    report = {'film': G['FILM'], 'frames': [f0, f1]}
    fail = []

    # ------------------------------------------------------------------ FREEZE
    default = sorted({f0 + (f1 - f0) * k // 6 for k in (1, 3, 5)})
    probes = [int(x) for x in arg('freeze-frames', ','.join(str(x) for x in default)).split(',')]
    probes = [f for f in probes if f0 <= f <= f1]
    kinds = {(aid, ob.name): _kind(ob) for aid, rig in rigs.items() for ob in _meshes(rig)}
    freeze = []
    for f in probes:
        clear_bake()
        bake(f, f)
        sc.frame_set(f + 1)
        alone = _snapshot(rigs)
        clear_bake()
        a, b = max(f0, f - 3), min(f1, f + 3)
        bake(a, b)
        inside = far = None
        for i in range(a, b + 1):                         # step through it, as a render does
            sc.frame_set(i + 1)
            if i == a:
                far = _snapshot(rigs)
            if i == f:
                inside = _snapshot(rigs)
        sc.frame_set(b + 1)
        sc.frame_set(f + 1)                               # and come BACK to it, as a scrub does
        back = _snapshot(rigs)
        worst = {'rigid': 0.0, 'skinned': 0.0}
        moved = {'rigid': 0.0, 'skinned': 0.0}
        worst_ob = ('', 0.0)
        for key, vs in alone.items():
            if not vs:
                continue
            e = max(max((p - q).length for p, q in zip(vs, inside[key])),
                    max((p - q).length for p, q in zip(vs, back[key])))
            k = kinds[key]
            worst[k] = max(worst[k], e)
            if e > worst_ob[1]:
                worst_ob = (key[1], e)
            if a != f:
                moved[k] = max(moved[k], max((p - q).length for p, q in zip(far[key], inside[key])))
        row = {'frame': f, 'range': [a, b],
               'rigid_err_cm': round(worst['rigid'] * 100, 2), 'skinned_err_cm': round(worst['skinned'] * 100, 2),
               'rigid_moved_cm': round(moved['rigid'] * 100, 1), 'skinned_moved_cm': round(moved['skinned'] * 100, 1),
               'worst_part': worst_ob[0]}
        freeze.append(row)
        print('[check] FREEZE frame %d alone vs inside %d-%d: rigid %.2f cm, skinned %.2f cm off  '
              '(over those frames rigid parts travel %.1f cm, skinned %.1f cm)  worst: %s'
              % (f, a, b, row['rigid_err_cm'], row['skinned_err_cm'], row['rigid_moved_cm'],
                 row['skinned_moved_cm'], row['worst_part']))
        if max(worst.values()) > FREEZE_TOL:
            fail.append('FREEZE frame %d: %.1f cm (%s)' % (f, max(worst.values()) * 100, worst_ob[0]))
        # a body that does not move at all would also "match": the skin must travel when the rigid parts do
        if moved['rigid'] > 0.02 and moved['skinned'] < 0.1 * moved['rigid']:
            fail.append('FREEZE frame %d: rigid parts travel %.1f cm and the skin only %.1f cm'
                        % (f, moved['rigid'] * 100, moved['skinned'] * 100))
    report['freeze'] = freeze

    # ------------------------------------------------------------------ FOLLOW
    clear_bake()
    bake(f0, f1)
    actors = {a['id']: a for a in TL['actors']}
    stats = {aid: {'bone_err': [], 'bone_worst': ('', 0.0), 'l_gap': [], 'r_gap': [], 'l_gap_engine': [],
                   'r_gap_engine': [], 'slide': {'r': 0.0, 'l': 0.0}, 'slide_engine': {'r': 0.0, 'l': 0.0},
                   'planted': {'r': 0, 'l': 0}, 'height': {}} for aid in rigs}
    last = {aid: {} for aid in rigs}
    for i in range(f0, f1 + 1, step):
        sc.frame_set(i + 1)
        fr = FRAMES[i]
        for aid, rig in rigs.items():
            act = fr['actors'].get(aid)
            if not act or not act.get('bones'):
                continue
            S = stats[aid]
            heads = _bone_heads(rig)
            eng = {j: v3(act['bones'][BI[tb]][:3]) for j, tb in MB.TIMELINE_BONE.items()}
            for j, p in eng.items():
                e = (heads[j] - p).length
                S['bone_err'].append(e)
                if e > S['bone_worst'][1]:
                    S['bone_worst'] = (j, e)
            w = actors[aid].get('weapon') or {}
            if act.get('weapon') and aid in swords:
                W = act['weapon']
                pos, q = v3(W[:3]), q3(W[3:7])
                rg = pos + q @ Vector((w.get('grip', -0.06), 0, 0))
                lg = pos + q @ Vector((w.get('leftGrip', -0.27), 0, 0))
                S['r_gap'].append((heads['rH'] - rg).length)
                S['l_gap'].append((heads['lH'] - lg).length)
                S['r_gap_engine'].append((eng['rH'] - rg).length)
                S['l_gap_engine'].append((eng['lH'] - lg).length)
            # A foot is PLANTED when the engine's foot lock says so (pose._feet), else by the same rule
            # as tools/footslide.mjs: root on the ground and the foot joint low.
            feet = (act.get('pose') or {}).get('_feet') or {}
            for s in ('r', 'l'):
                on = bool(feet.get(s + 'c')) if feet else (eng['root'].z <= 0.03 and eng[s + 'foot'].z <= 0.12)
                cur = (on, heads[s + 'foot'].copy(), eng[s + 'foot'].copy())
                prev = last[aid].get(s)
                if on and prev and prev[0] and step == 1:
                    S['slide'][s] += (Vector((cur[1].x, cur[1].y, 0)) - Vector((prev[1].x, prev[1].y, 0))).length
                    S['slide_engine'][s] += (Vector((cur[2].x, cur[2].y, 0)) - Vector((prev[2].x, prev[2].y, 0))).length
                    S['planted'][s] += 1
                last[aid][s] = cur
        # FRAMING, on a coarser step: the deformed mesh through the film's camera
        if (i - f0) % max(step, 6) == 0:
            dg = bpy.context.evaluated_depsgraph_get()
            for aid, rig in rigs.items():
                ys = []
                for ob in _meshes(rig):
                    ev = ob.evaluated_get(dg)
                    me = ev.to_mesh()
                    mw = ev.matrix_world
                    for v in list(me.vertices)[::4]:
                        p = world_to_camera_view(sc, cam, mw @ v.co)
                        if p.z > 0:
                            ys.append(p.y)
                    ev.to_mesh_clear()
                if ys:
                    stats[aid]['height'].setdefault(fr.get('shot'), []).append(max(ys) - min(ys))

    report['actors'] = {}
    for aid, S in stats.items():
        if not S['bone_err']:
            continue
        r = {'bone_err_cm': {'median': round(st.median(S['bone_err']) * 100, 2), 'max': round(max(S['bone_err']) * 100, 2),
                             'worst_bone': S['bone_worst'][0]}}
        print('[check] FOLLOW %s: deform bones vs the engine skeleton: median %.2f cm, max %.2f cm (%s), %d samples'
              % (aid, r['bone_err_cm']['median'], r['bone_err_cm']['max'], S['bone_worst'][0], len(S['bone_err'])))
        if max(S['bone_err']) > FOLLOW_TOL:
            fail.append('FOLLOW %s: %s is %.1f cm from the engine bone' % (aid, S['bone_worst'][0], S['bone_worst'][1] * 100))
        for side, k in (('left', 'l_gap'), ('right', 'r_gap')):
            if not S[k]:
                continue
            m, mx = st.median(S[k]) * 100, max(S[k]) * 100
            em, emx = st.median(S[k + '_engine']) * 100, max(S[k + '_engine']) * 100
            r[side + '_hand_to_grip_cm'] = {'median': round(m, 1), 'max': round(mx, 1),
                                            'engine_median': round(em, 1), 'engine_max': round(emx, 1)}
            print('[check] FOLLOW %s: %s hand to its grip: median %.1f cm, max %.1f cm   (engine: %.1f / %.1f)'
                  % (aid, side, m, mx, em, emx))
            if m > em + GRIP_SLACK * 100 or mx > emx + GRIP_SLACK * 100:
                fail.append('FOLLOW %s: %s hand %.1f cm (max %.1f) from its grip; the engine holds %.1f (max %.1f)'
                            % (aid, side, m, mx, em, emx))
        if step == 1:
            r['planted_foot_slide_m'] = {s: round(S['slide'][s], 3) for s in ('r', 'l')}
            r['planted_foot_slide_engine_m'] = {s: round(S['slide_engine'][s], 3) for s in ('r', 'l')}
            print('[check] FOLLOW %s: planted-foot slide over the film: right %.2f m, left %.2f m   (engine: %.2f / %.2f; '
                  'planted %d / %d frames)' % (aid, S['slide']['r'], S['slide']['l'], S['slide_engine']['r'],
                                               S['slide_engine']['l'], S['planted']['r'], S['planted']['l']))
            for s in ('r', 'l'):
                if S['slide'][s] > S['slide_engine'][s] + 0.02:
                    fail.append('FOLLOW %s: planted %s foot slides %.2f m, the engine %.2f m'
                                % (aid, s, S['slide'][s], S['slide_engine'][s]))
        r['height_share'] = {str(k): round(st.median(v), 3) for k, v in S['height'].items()}
        report['actors'][aid] = r
    shots = sorted({k for S in stats.values() for k in S['height']}, key=str)
    for sh in shots:
        row = {aid: st.median(S['height'][sh]) for aid, S in stats.items() if sh in S['height']}
        print('[check] FRAMING shot %s: %s of the frame height (mesh, median)'
              % (sh, ', '.join('%s %.0f%%' % (a, h * 100) for a, h in row.items())))

    report['fail'] = fail
    out = arg('report', os.path.join(G['REPO'], 'output', G['FILM'] + '.motion-check.json'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    json.dump(report, open(out, 'w'), indent=1)
    for f in fail:
        print('[check] FAIL', f)
    print('[check] %s  (report: %s)' % ('FAIL: %d problem(s)' % len(fail) if fail else 'OK: the rendered rig follows the engine, and no part freezes', out))
    return 1 if fail else 0
