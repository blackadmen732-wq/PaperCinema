"""Five characters, each hand in two states, one camera, one light, arms raised so both hands read.

    $B -b -P blender/character/hand_lineup.py -- --out output/hands/lineup [--recipes ronin-ai,...] [--samples 24]
Writes <out>-A.png (left open / right fist) and <out>-B.png (left fist / right open), plus <out>-gaps.json.
Each recipe gets hand_paper in place of its hand (the feminine variant on the noblewoman); nothing else changes.
"""
import json, math, os, sys
import bpy
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import modular_builder as MB  # noqa: E402
arg = MB.arg
NAMES = arg('recipes', 'ronin-ai,kojiro-ai2,noblewoman-ai,monk-ai,samurai-ai').split(',')
VAR = {'noblewoman-ai': 'feminine', 'samurai-ai': 'broad', 'monk-ai': 'slim'}
ARMS = dict(lsx=-1.15, lsz=-0.25, lex=-1.05, lwx=0.0, rsx=-1.15, rsz=0.25, rex=-1.05, rwx=0.0)


def build_all(lhand, rhand, gap=0.95):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    objs = []
    for i, nm in enumerate(NAMES):
        r = MB.load_recipe(os.path.join(MB.REPO, 'library', 'character-recipes', nm + '.json'))
        r['parts'] = [e for e in r['parts'] if MB.reg.PARTS[e['part']]['slot'] != 'hand']
        r['parts'].append({'part': 'hand_paper', 'params': {'variant': VAR.get(nm, 'standard')}})
        x = (i - (len(NAMES) - 1) / 2) * gap
        pose = dict(MB.BASE)
        pose.update(MB.POSES.get('neutral', {}))
        pose.update(ARMS)
        pose.update(lhand=lhand, rhand=rhand)
        ch = MB.build(r, pose=pose, location=(x, 0, 0), name=r.get('id', nm))
        objs += ch['objects']
    return sc, objs, gap


def main():
    out = os.path.abspath(arg('out', 'output/hands/lineup'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    for tag, (l, r) in (('A', ('open', 'fist')), ('B', ('fist', 'open'))):
        sc, objs, gap = build_all(l, r)
        MB.studio(sc, arg('light', 'neutral'))
        MB.render_settings(sc, arg('res', '1500x640'), int(arg('samples', 24)))
        n = len(NAMES)
        MB.camera(sc, (0, -4.6, 1.30), (0, 0, 1.30), 50)
        MB.render(sc, f'{out}-{tag}.png')


main()
