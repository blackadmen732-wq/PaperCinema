#!/usr/bin/env python3
"""FIGHT BENCH: a whole duel written as PHRASES (engine/fight.js, docs/FIGHT.md), Kojiro against Musashi, katana on
katana, on the Episode 1 beach's flat duel ground. The test of the fight layer: no hand-placed keys, every clash timed
and spaced from the measured moves (library/fight-reach.json), sections from the face-off to the last cut.

    python3 film/src/fight-bench.py           # writes film/fight-bench.json, compiles the fight (node tools/fight.mjs)
    node engine/validate.mjs film/fight-bench.json && node tools/footslide.mjs film/fight-bench.json
    node tools/timeline.mjs film/fight-bench.json && node tools/fight.mjs film/fight-bench.json --verify
    RENDER_CHUNK=25 tools/film.sh film/fight-bench.json --set ganryujima-beach --workers 2 --skip-audit --res 270x480

The camera beats follow the compiled plan: a wide two-shot for the face-offs, a cut on every exchange (from the side the
attacker comes from), a low angle for the bind, a slow push on the finish.
"""
import json
import math
import os
import subprocess

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(REPO, 'film', 'fight-bench.json')

A0, B0 = (-1.4, 0.0), (2.4, 0.0)          # 3.8 m apart on the levelled duel ground (film z 0, x -3 .. +4)


def face(a, b):
    return round(math.atan2(b[0] - a[0], b[1] - a[1]), 4)


PHRASES = [
    {'do': 'face-off', 'dur': 2.6, 'gap': 3.0, 'circle': 0.55, 'note': 'they circle: measuring the distance'},
    {'do': 'exchange', 'by': 'b', 'attack': 'kesa-giri', 'result': 'clash', 'note': 'Musashi tests him: a diagonal cut, blocked on the left'},
    {'do': 'exchange', 'by': 'a', 'attack': 'kiri-oroshi', 'result': 'clash', 'retreat': True, 'note': 'Kojiro answers from above; Musashi gives ground and takes it overhead'},
    {'do': 'exchange', 'by': 'b', 'attack': 'tsuki', 'result': 'miss', 'pause': 0.15, 'note': 'a thrust, slipped to the side'},
    {'do': 'pause', 'dur': 0.9},
    {'do': 'exchange', 'by': 'a', 'attack': 'gyaku-kesa', 'result': 'clash', 'note': 'from the other side: blocked on the right'},
    {'do': 'exchange', 'by': 'b', 'attack': 'rising-cut', 'result': 'clash', 'pause': 0.12, 'note': 'a rising cut, met low'},
    {'do': 'bind', 'dur': 1.8, 'winner': 'a', 'note': 'blades locked at the guards; Kojiro wins the push'},
    {'do': 'reset', 'dur': 1.0, 'gap': 3.2},
    {'do': 'face-off', 'dur': 1.6, 'gap': 3.0, 'circle': 0.15, 'note': 'stillness before the end'},
    {'do': 'finish', 'by': 'a', 'attack': 'kesa-giri', 'fall': 'kneel', 'zanshin': 1.6, 'note': 'the last cut'},
]

film = {
    'title': 'Fight bench: a duel written as phrases (the fight layer)',
    'page': 'engine/motion.html', 'fps': 30, 'width': 1080, 'height': 1920, 'format': 'vertical',
    'duration': 30.0, 'mode': 'dawn',
    'motion': {'overlap': True, 'lockFeet': True},
    'stage': {'mark': 'MARK_center', 'origin': True, 'turn': 0},
    'cast': {'hero': {'character': 'kojiro', 'face': 'eyes', 'recipe': 'kojiro-ai2'},
             'target': {'character': 'musashi', 'face': 'eyes', 'recipe': 'musashi-ai'}},
    'performances': {
        'hero': {'keys': [{'t': 0.0, 'pose': 'chudan', 'x': A0[0], 'z': A0[1], 'ry': face(A0, B0)}]},
        'target': {'keys': [{'t': 0.0, 'pose': 'chudan', 'x': B0[0], 'z': B0[1], 'ry': face(B0, A0)}]},
    },
    'fights': [{'id': 'bench', 'a': 'hero', 'b': 'target', 't': 0.6, 'phrases': PHRASES}],
    'paperSurface': {'angle': 36.0, 'ink': 0.85, 'width': 0.003, 'light': 0.55, 'mottle': 0.12, 'mottle_scale': 7.0, 'ao': 0.35},
    'wind': {'to': [0.15, -1.0], 'strength': 3.2, 'gust': 0.6, 'seed': 2},
    'cameraOpts': {'solver': 2, 'aperture': 4.0},
    # contactMinSpeed: blades resting together while the fighters recover are not clashes (the first verify found 7 such
    # touches at 0.06-1.26 m/s); every planned clash is inside its clashes window and counts whatever its speed
    'effects': {'dof': 4.0, 'motionBlur': 0.5, 'vignette': 0.3, 'postFx': True, 'hitStop': {'min': 2, 'max': 3}, 'contactMinSpeed': 2.0},
    'fade': {'in': 0, 'out': 0.0},
    'sounds': [], 'titles': [],
}
json.dump(film, open(OUT, 'w'), indent=1)
subprocess.run(['node', 'tools/fight.mjs', OUT], cwd=REPO, check=True)

# the camera from the compiled plan
film = json.load(open(OUT))
plan = film['fights'][0]['_plan']
end = film['fights'][0]['_end']
WIDE = {'rig': 'compose', 'subjects': ['hero', 'target'], 'elev': 4, 'size': 0.42, 'screen': [0.5, 0.55], 'fov': 34,
        'feel': 'dolly', 'guard': False}
cam = [dict(WIDE, t=0.0, az0=84, az1=96, note='WIDE: both fighters side-on, the gap between them')]
side = 1
for r in plan:
    if r['do'] in ('exchange', 'finish'):
        who = 'hero' if r['by'] == 'hero' else 'target'
        other = 'target' if who == 'hero' else 'hero'
        side = -side
        if r['do'] == 'finish':
            cam.append(dict(WIDE, t=round(r['t'] + 0.2, 3), cut=True, az0=64 * side, az1=58 * side, elev=2, size0=0.5, size1=0.62,
                            note='FINISH: a slow push as the last cut lands'))
        else:
            cam.append(dict(WIDE, t=round(r['t'] + 0.15, 3), cut=True, az0=(60 if who == 'hero' else 120) * side,
                            az1=(66 if who == 'hero' else 114) * side, size=0.5, note='EXCHANGE: %s attacks (%s)' % (who, r['attack'])))
    elif r['do'] == 'bind':
        cam.append(dict(WIDE, t=round(r['t'] + 0.2, 3), cut=True, az0=88, az1=92, elev=-6, size=0.62,
                        note='BIND: low, side-on, the locked blades in the middle'))
    elif r['do'] == 'face-off' and r['i'] > 0:
        cam.append(dict(WIDE, t=round(r['t'] + 0.1, 3), cut=True, az0=100, az1=80, size=0.38, note='FACE-OFF: wide again'))
film['camera'] = cam
film['duration'] = round(end + 0.8, 2)
json.dump(film, open(OUT, 'w'), indent=1)
print('-> %s: %.2f s, %d camera beats' % (OUT, film['duration'], len(cam)))
