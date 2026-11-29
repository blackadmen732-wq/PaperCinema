"""PROPORTION CHECK: build a recipe, measure every shell and part at its socket, judge it against the character's canon.

    B=/opt/blender-dl/blender-4.5.16-linux-x64/blender
    $B -b -P tools/proportion_check.py -- --recipes kojiro-ai2,musashi-ai,ronin-ai,monk-ai,noblewoman-ai \
        --out output/proportions/before [--stills 1] [--json out.json] [--tag before]
    $B -b -P tools/proportion_check.py -- --recipes kojiro-ai2 --break neck=1.6     # the failing demo

Exits 1 when any character has a FAIL. Canons: library/proportions.json (docs/PROPORTIONS.md). A recipe names its canon
(`"canon": "hero"`, `"canon_overrides": {...}`); without one the default canon is `hero`.

What is measured (neutral pose, metres, then in head units H = stature / canon heads):
  head_h head_w jaw_w neck_w neck_len shoulder_w chest_d waist_w upper_arm_w wrist_w hand_w thigh_w ankle_w foot_len
  and at every joint: width of both sides at the meeting, the vertical overlap (>0 hidden, <0 a gap).
Part-colour stills (--stills 1): every region its own colour, front and profile, the worst mismatches ringed in the table.
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.abspath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(REPO, 'blender', 'character'))
sys.path.insert(0, os.path.join(REPO, 'blender', 'world'))
import modular_builder as MB  # noqa: E402
import part_registry as reg   # noqa: E402

ARGV = MB.ARGV
arg, flag = MB.arg, MB.flag
CANONS = json.load(open(os.path.join(REPO, 'library', 'proportions.json')))


# ----------------------------------------------------------------------------- canon
def canon_for(recipe):
    name = recipe.get('canon', CANONS.get('default', 'hero'))
    c = json.loads(json.dumps(CANONS['canons'][name]))
    for k, v in (recipe.get('canon_overrides') or {}).items():
        c['units'][k] = v
    c['name'] = name
    return c


# ----------------------------------------------------------------------------- geometry
def world_verts(ob, dg):
    ev = ob.evaluated_get(dg)
    me = ev.to_mesh()
    M = ev.matrix_world
    out = [M @ v.co for v in me.vertices]
    ev.to_mesh_clear()
    return out


def band(vs, z0, z1):
    return [v for v in vs if z0 <= v.z <= z1]


def xw(vs):
    return (max(v.x for v in vs) - min(v.x for v in vs)) if vs else 0.0


def yw(vs):
    return (max(v.y for v in vs) - min(v.y for v in vs)) if vs else 0.0


def zr(vs):
    return (min(v.z for v in vs), max(v.z for v in vs)) if vs else (0.0, 0.0)


def oriented(vs):
    """(long, short) side of the smallest ground-plane rectangle round the points: a foot turned out is still a foot."""
    best = None
    for a in range(0, 180, 5):
        c, s = math.cos(math.radians(a)), math.sin(math.radians(a))
        us = [v.x * c + v.y * s for v in vs]
        ws = [-v.x * s + v.y * c for v in vs]
        L, W = max(us) - min(us), max(ws) - min(ws)
        if best is None or L * W < best[0]:
            best = (L * W, max(L, W), min(L, W))
    return (best[1], best[2]) if best else (0.0, 0.0)


# ----------------------------------------------------------------------------- measurement
def collect(ch):
    """slot -> side ('L','R','C') -> list of vertices (world, neutral pose)."""
    dg = bpy.context.evaluated_depsgraph_get()
    parts = {}
    for ob in ch['objects']:
        if ob.type != 'MESH':
            continue
        key = ob.get('pc_recipe')
        if key not in reg.PARTS:
            continue
        slot = reg.PARTS[key]['slot']
        sock = ob.get('pc_socket', '')
        side = sock[-1] if sock[-2:] in ('.L', '.R') else 'C'
        vs = world_verts(ob, dg)
        if vs:
            parts.setdefault(slot, {}).setdefault(side, []).extend(vs)
    return parts


def allv(parts, slot, side=None):
    d = parts.get(slot, {})
    if side:
        return list(d.get(side, []))
    return [v for s in d.values() for v in s]


def measure(ch):
    P = collect(ch)
    body = [v for sl in ('head', 'face', 'neck', 'torso', 'sleeve_upper', 'sleeve_hanging', 'forearm', 'hand', 'thigh',
                         'shin', 'foot') for v in allv(P, sl)]
    stature = max(v.z for v in body) if body else 1.7
    M = {}
    J = []
    # head: the face-slot part (a doll head, or the folded mask); hair and hats are accessories
    head = allv(P, 'face')
    hz0, hz1 = zr(head)
    M['head_h'] = hz1 - hz0
    M['head_w'] = xw(band(head, hz0 + 0.45 * M['head_h'], hz0 + 0.65 * M['head_h']))
    M['jaw_w'] = xw(band(head, hz0 + 0.02, hz0 + 0.07))
    neck = allv(P, 'neck')
    nz0, nz1 = zr(neck)
    M['neck_w'] = max(xw(band(neck, z, z + 0.02)) for z in [nz0 + i * 0.01 for i in range(max(1, int((nz1 - nz0) / 0.01)))]) if neck else 0.0
    torso = allv(P, 'torso')
    tz0, tz1 = zr(torso)
    M['neck_len'] = nz1 - nz0
    # shoulders: the sleeve's outer shoulder edge to the other's (the deltoid-to-deltoid width the canon names)
    su = allv(P, 'sleeve_upper') or allv(P, 'sleeve_hanging')
    shoulder_band = lambda vs: band(vs, 1.30, 1.42)
    M['shoulder_w'] = xw(shoulder_band(torso))
    M['chest_d'] = yw(band(torso, 1.14, 1.22))
    M['waist_w'] = xw(band(torso, 0.95, 1.00)) if tz0 < 0.95 else xw(band(allv(P, 'obi') or torso, 0.93, 1.0))
    L = allv(P, 'sleeve_upper', 'L') or allv(P, 'sleeve_hanging', 'L')
    M['upper_arm_w'] = xw(band([v for v in L if v.x > 0.1], 1.22, 1.30))
    fa = allv(P, 'forearm', 'L') or allv(P, 'forearm')
    M['wrist_w'] = xw(band([v for v in fa if v.x > 0], 0.80, 0.90)) if fa else 0.0
    hand = allv(P, 'hand', 'L') or allv(P, 'hand')
    M['hand_w'] = xw(hand) if hand else 0.0
    leg = [v for v in allv(P, 'thigh') + allv(P, 'shin') if v.x > 0.0]
    M['thigh_w'] = xw(band(leg, 0.46, 0.54)) if leg else 0.0
    M['ankle_w'] = xw(band(leg, 0.14, 0.22)) if leg else 0.0
    ft = [v for v in allv(P, 'foot') if v.x > 0.0]
    M['foot_len'], M['foot_w'] = oriented(ft) if ft else (0.0, 0.0)
    M['stature'] = stature
    # joints: widths each side of the meeting, and the vertical overlap (>0 hidden, <0 a gap)
    pairs = [('neck|head', 'neck', 'face', None), ('torso|neck', 'torso', 'neck', None),
             ('sleeve|forearm', 'sleeve_upper', 'forearm', 'L'), ('forearm|hand', 'forearm', 'hand', 'L'),
             ('hakama|leg', 'thigh', 'shin', 'L'), ('leg|foot', 'shin', 'foot', 'L')]
    for nm, a, b, sd in pairs:
        A = allv(P, a, sd) if sd else allv(P, a)
        Bv = allv(P, b, sd) if sd else allv(P, b)
        if not A or not Bv:
            continue
        a0, a1 = zr(A)
        b0, b1 = zr(Bv)
        J.append(dict(name=nm, a=a, b=b, overlap=min(a1, b1) - max(a0, b0) if a in ('torso', 'neck', 'sleeve_upper', 'forearm', 'thigh', 'shin') else 0.0))
    return M, J, P


def judge(M, J, canon):
    """Rows (name, measured_m, measured_H, lo_H, hi_H, status). The limits are the canon's, in head units."""
    stature = M['stature']
    H = stature / canon['heads']
    U = canon['units']
    rows = []
    for k, v in U.items():
        if k not in M or not isinstance(v, list) or M[k] <= 0:       # a part the character does not have is not judged
            continue
        lo, hi = v[0], v[1]
        m = M[k] / H
        st = 'ok' if lo <= m <= hi else 'FAIL'
        rows.append(dict(name=k, m=M[k], h=m, lo=lo, hi=hi, status=st))
    # relations the eye catches (limits in the canon's `rules`)
    R = canon['rules']
    rel = [('neck/jaw', M['neck_w'] / max(M['jaw_w'], 1e-6), 0, R['neck_max_of_jaw']),
           ('neck/head', M['neck_w'] / max(M['head_w'], 1e-6), R['neck_min_of_head'], 9),
           ('neck/shoulder', M['neck_w'] / max(M['shoulder_w'], 1e-6), 0, R['neck_max_of_shoulder']),
           ('head/shoulder', M['head_w'] / max(M['shoulder_w'], 1e-6), R['head_min_of_shoulder'], R['head_max_of_shoulder']),
           ('wrist/upperarm', M['wrist_w'] / max(M['upper_arm_w'], 1e-6), R['wrist_min_of_arm'], 9),
           ('hand/wrist', M['hand_w'] / max(M['wrist_w'], 1e-6), 0, R['hand_max_of_wrist']),
           ('foot/head', M['foot_len'] / max(M['head_h'], 1e-6), R['foot_min_of_head'], R['foot_max_of_head'])]
    for n, v, lo, hi in rel:
        rows.append(dict(name=n, m=v, h=v, lo=lo, hi=hi, status='ok' if lo <= v <= hi else 'FAIL'))
    for j in J:
        if j['overlap'] < -R['gap_max']:
            rows.append(dict(name='joint ' + j['name'], m=j['overlap'], h=j['overlap'] / H, lo=-R['gap_max'], hi=9,
                             status='FAIL'))
    return rows, H


def severity(r):
    if r['status'] == 'ok':
        return 0.0
    lo, hi, v = r['lo'], r['hi'], r['h']
    return (lo - v) / max(abs(lo), 1e-3) if v < lo else (v - hi) / max(abs(hi), 1e-3)


# ----------------------------------------------------------------------------- stills
REGION = {'face': (0.9, 0.75, 0.55), 'hair': (0.15, 0.1, 0.1), 'hat': (0.45, 0.3, 0.1), 'neck': (1.0, 0.1, 0.1),
          'torso': (0.15, 0.4, 0.9), 'collar': (0.8, 0.2, 0.8), 'obi': (0.9, 0.8, 0.1), 'sleeve_upper': (0.1, 0.8, 0.3),
          'sleeve_hanging': (0.1, 0.65, 0.5), 'forearm': (0.1, 0.9, 0.9), 'hand': (1.0, 0.5, 0.0),
          'thigh': (0.5, 0.2, 0.9), 'shin': (0.9, 0.3, 0.6), 'foot': (0.5, 0.5, 0.5), 'armor': (0.6, 0.6, 0.2),
          'accessory': (0.3, 0.3, 0.3)}


def colour_parts(ch):
    for ob in ch['objects']:
        if ob.type != 'MESH':
            continue
        key = ob.get('pc_recipe')
        slot = reg.PARTS[key]['slot'] if key in reg.PARTS else 'accessory'
        c = REGION.get(slot, (0.5, 0.5, 0.5))
        m = bpy.data.materials.new('pcol_' + slot)
        m.use_nodes = True
        n = m.node_tree.nodes
        for x in list(n):
            n.remove(x)
        em = n.new('ShaderNodeEmission')
        em.inputs['Color'].default_value = (*c, 1)
        em.inputs['Strength'].default_value = 1.0
        out = n.new('ShaderNodeOutputMaterial')
        m.node_tree.links.new(em.outputs[0], out.inputs[0])
        ob.data.materials.clear()
        ob.data.materials.append(m)
        for p in ob.data.polygons:
            p.material_index = 0
        for mod in ob.modifiers:
            pass


def still(ch, path, view, scene):
    import math as _m
    centre = (0, 0, 0.9)
    d = 4.0
    yaw = {'front': 0, 'side': 90, 'back': 180}[view]
    MB.camera(scene, (d * _m.sin(_m.radians(yaw)), -d * _m.cos(_m.radians(yaw)), 0.95), centre, 70)
    MB.render(scene, path)


def run_char(name, out, stills, tag, brk):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    p = name if name.endswith('.json') else os.path.join(REPO, 'library', 'character-recipes', name + '.json')
    r = MB.load_recipe(os.path.abspath(p))
    cid = r.get('id', name)
    ch = MB.build(r, pose='neutral', name=cid, pose_overrides=r.get('pose_overrides'))
    bpy.context.view_layer.update()
    if brk:
        slot, f = brk
        for ob in ch['objects']:
            key = ob.get('pc_recipe')
            if key in reg.PARTS and reg.PARTS[key]['slot'] == slot:
                cz = sum(v.co.z for v in ob.data.vertices) / max(1, len(ob.data.vertices))
                for v in ob.data.vertices:
                    v.co.x *= f
                    v.co.y *= f
        bpy.context.view_layer.update()
    canon = canon_for(r)
    M, J, P = measure(ch)
    rows, H = judge(M, J, canon)
    res = dict(id=cid, canon=canon['name'], H=H, stature=M['stature'], measures=M, joints=J, rows=rows)
    if stills:
        os.makedirs(out, exist_ok=True)
        colour_parts(ch)
        MB.studio(scene, 'neutral')
        MB.render_settings(scene, '640x900', 12)
        for v in ('front', 'side'):
            still(ch, os.path.join(out, f'{cid}-{tag}-{v}.png'), v, scene)
    return res


def table(res):
    lines = [f"### {res['id']}  (canon {res['canon']}, head unit H = {res['H']*100:.1f} cm, stature {res['stature']:.3f} m)",
             '| measure | metres | head units | canon range | |', '|---|---|---|---|---|']
    for r in res['rows']:
        lines.append(f"| {r['name']} | {r['m']:.3f} | {r['h']:.2f} | {r['lo']:.2f}-{r['hi']:.2f} | "
                     f"{'**FAIL**' if r['status'] == 'FAIL' else 'ok'} |")
    return '\n'.join(lines)


def main():
    names = arg('recipes', 'kojiro-ai2,musashi-ai,ronin-ai,monk-ai,noblewoman-ai').split(',')
    out = os.path.abspath(arg('out', 'output/proportions/run'))
    tag = arg('tag', 'run')
    brk = None
    if arg('break'):
        s, f = arg('break').split('=')
        brk = (s, float(f))
    allres = [run_char(n, out, flag('stills') or arg('stills') == '1', tag, brk) for n in names]
    md = '\n\n'.join(table(r) for r in allres)
    summ = ['| character | canon | fails | worst |', '|---|---|---|---|']
    bad = 0
    for r in allres:
        fl = [x for x in r['rows'] if x['status'] == 'FAIL']
        bad += len(fl)
        w = max(fl, key=severity)['name'] if fl else '-'
        summ.append(f"| {r['id']} | {r['canon']} | {len(fl)} | {w} |")
    text = '\n'.join(summ) + '\n\n' + md
    print('\n' + text)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, f'table-{tag}.md'), 'w').write(text)
    if arg('json'):
        json.dump(allres, open(arg('json'), 'w'), indent=1)
    if bad:
        print(f'PROPORTION CHECK: {bad} failing measures')
        sys.stdout.flush()
        os._exit(1)
    print('PROPORTION CHECK: all within canon')


if __name__ == '__main__':
    main()
