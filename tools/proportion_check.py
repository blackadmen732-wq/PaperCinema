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
import proportion_fit as PF  # noqa: E402
canon_for, judge = PF.canon_for, PF.judge


def measure(ch):
    return PF.measure(ch['objects'], bpy.context.evaluated_depsgraph_get())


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
    if flag('nofit'):
        r['canon_fit'] = False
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
    # measure at REST (every joint at zero, like the fit does before the pose), then pose again for the stills
    for e in ch['joints'].values():
        e.rotation_euler = (0, 0, 0)
    bpy.context.view_layer.update()
    ch['rig'].sync_bones()
    bpy.context.view_layer.update()
    M, J, P = measure(ch)
    rows, H = judge(M, J, canon)
    res = dict(id=cid, canon=canon['name'], H=H, stature=canon['rig_stature'], measures=M, joints=J, rows=rows)
    if stills:
        ch['rig'].pose('neutral', **(r.get('pose_overrides') or {}))
        bpy.context.view_layer.update()
        ch['rig'].sync_bones()
        bpy.context.view_layer.update()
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
